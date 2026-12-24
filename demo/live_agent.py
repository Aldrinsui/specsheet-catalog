"""Run the 5 demo queries through a live Gemini model bound to demo/tools.py."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from google import genai
from google.genai import types

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from demo.tools import Catalog  # noqa: E402

cat = Catalog(ROOT / "output" / "catalog.xlsx")
_BASE_SYSTEM = (ROOT / "demo" / "agent_setup.md").read_text(encoding="utf-8")
SYSTEM = (
    _BASE_SYSTEM
    + "\n\nTOOL-CALLING REQUIREMENT:\n"
    "- Always call `lookup_spec`, `compare`, or `filter_products` before answering.\n"
    "- Never answer any specification, comparison, recommendation, or refusal from memory.\n"
    "- Valid product_id slugs follow lowercase hyphenated names (e.g. `nvidia-jetson-orin-nano-8gb`, "
    "`nvidia-jetson-orin-nx-16gb`, `aetina-aib-mn33-s1`). Use `filter_products()` to discover IDs if unsure.\n"
)
LOG: list[dict] = []


def _log(tool: str, args: dict, result):
    LOG.append({"tool": tool, "args": args, "result": result})
    return result


def lookup_spec(product_id: str, field: str) -> dict:
    """Return one catalog value with its datasheet and page, or 'not in datasheet'.

    product_id: e.g. 'nvidia-jetson-orin-nano-8gb'.
    field: canonical Catalog column name, e.g. 'memory_bw_gbps', 'memory_bw_super_gbps',
    'ai_tops_int8_base', 'ai_tops_basis', 'ip_rating', 'cooling', 'gmsl_camera_inputs',
    'mipi_camera_inputs', 'poe_ports', 'ethernet_ports', 'power_max_w'.
    """
    return _log(
        "lookup_spec",
        {"product_id": product_id, "field": field},
        cat.lookup_spec(product_id, field),
    )


def compare(product_a: str, product_b: str, fields: list[str]) -> list[dict]:
    """Compare two products side-by-side on a list of canonical catalog fields."""
    return _log(
        "compare",
        {"product_a": product_a, "product_b": product_b, "fields": fields},
        cat.compare(product_a, product_b, fields),
    )


def filter_products(
    max_power_w: float | None = None,
    min_ai_tops: float | None = None,
    cooling: str | None = None,
    include_eol: bool = False,
) -> list[dict]:
    """Find products matching max power (W), min INT8 TOPS, and/or cooling substring (e.g. 'fanless').

    EOL products are excluded unless include_eol=True. Call with no arguments to list all non-EOL products.
    """
    constraints: dict = {}
    if max_power_w is not None:
        constraints["power_max_w"] = ("<=", max_power_w)
    if min_ai_tops is not None:
        constraints["ai_tops_int8_base"] = (">=", min_ai_tops)
    if cooling is not None:
        constraints["cooling"] = ("contains", cooling)
    hits = cat.filter(constraints, include_eol=include_eol)
    return _log(
        "filter_products",
        {
            "max_power_w": max_power_w,
            "min_ai_tops": min_ai_tops,
            "cooling": cooling,
            "include_eol": include_eol,
        },
        [
            {
                "product_id": h["product_id"],
                "product_name": h["product_name"],
                "product_type": h["product_type"],
                "lifecycle_status": h["lifecycle_status"],
                "datasheet": h["datasheet_filename"],
                "pages": h["source_pages"],
            }
            for h in hits
        ],
    )


QUERIES = [
    "What is the memory bandwidth of the Jetson Orin Nano 8GB?",
    "Jetson Orin NX 16GB module vs Aetina AIB-MN33-S1 carrier: which has more I/O?",
    "Products at or under 15 W with at least 40 TOPS",
    "Fanless system for a warehouse camera, not end of life",
    "What is the price and lead time for the Orin Nano 8GB?",
]


def main() -> None:
    if not os.environ.get("GEMINI_API_KEY"):
        raise SystemExit("GEMINI_API_KEY is not set. Export it in your shell before running.")
    model = os.environ.get("GEMINI_MODEL")
    if not model:
        raise SystemExit("GEMINI_MODEL is not set. Export a current Flash model name from Google AI Studio.")

    client = genai.Client()  # reads GEMINI_API_KEY from the environment
    out_dir = ROOT / "demo" / "transcripts"
    out_dir.mkdir(parents=True, exist_ok=True)

    for i, query in enumerate(QUERIES, 1):
        LOG.clear()
        resp = client.models.generate_content(
            model=model,
            contents=query,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM,
                tools=[lookup_spec, compare, filter_products],
                temperature=0,
            ),
        )
        lines = [f"# Query {i}", "", f"**Query:** {query}", f"**Model:** {model}", "", "## Tool calls"]
        for call in LOG:
            lines.append(
                f"- `{call['tool']}` {json.dumps(call['args'])} -> {json.dumps(call['result'], default=str)}"
            )
        lines += ["", "## Answer", "", resp.text or "(no text returned)", ""]
        (out_dir / f"query_{i}.md").write_text("\n".join(lines), encoding="utf-8")
        print(f"query {i}: {len(LOG)} tool call(s) written")


if __name__ == "__main__":
    main()
