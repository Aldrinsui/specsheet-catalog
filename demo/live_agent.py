"""Run the 5 demo queries through a live LLM (Groq or Gemini) bound to demo/tools.py."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from demo.tools import Catalog  # noqa: E402

cat = Catalog(ROOT / "output" / "catalog.xlsx")
SYSTEM = (
    "You are Rapidflare's technical product assistant for NVIDIA Marketplace "
    "(NVIDIA Jetson modules, IGX systems, developer kits, and partner carrier systems).\n\n"
    "RULES:\n"
    "1. TOOL-FIRST: Always call `lookup_spec`, `compare`, or `filter_products` before answering. "
    "Answer the user's question directly — NEVER ask the user to restate their question or say you are waiting.\n"
    "2. ZERO EXTRAPOLATION: State ONLY exact numbers, units, and labels returned by the tools. "
    "Never invent or expand details from memory (never add USB 2.0/3.0, 10/100/1000 Mbps, M.2 key types, "
    "or stock/availability unless a tool returned them; always say 'Super mode', NEVER 'super-resolution').\n"
    "3. MISSING VALUES vs FULL REFUSAL: If a single cell in a comparison or filter result is 'not in datasheet', "
    "state 'not in datasheet' for that cell and still report the values that ARE present. Only give a pure "
    "'Not in datasheet' refusal when the asked attribute itself (such as price or lead time) has no catalog data.\n"
    "4. CITATIONS: Cite the PDF filename and exact per-field page returned by the tool (e.g. `(NVIDIA_Jetson_Orin_Nano_8GB_datasheet.pdf, p. 1)`). "
    "Use the per-field `<product_id>_page` values from `compare` — NEVER invent or guess page ranges like `p. 1-2`. "
    "If a tool returns `'page': 'page not recorded'` (or no page number), write `(datasheet.pdf, page not recorded)` — NEVER print a blank `p. `. "
    "NEVER cite tool names like `[compare, p. 1]` or `[lookup_spec, p. 1]`.\n"
    "5. EOL GUARDRAIL: Never recommend products with `lifecycle_status = EOL` (such as Neousys NRU-120S or Seeed J2012).\n"
    "6. TOPS BASIS & THERMAL: Whenever mentioning AI TOPS, you MUST query `ai_tops_basis` via a tool first and "
    "report its exact returned value (`sparse`, `dense`, or `unknown`); NEVER guess `sparse` or `dense` if you "
    "did not query `ai_tops_basis` or if it returned `unknown`. Keep `ttp_max_c` and `junction_max_c` separate. "
    "Report ranges as ranges (e.g. `7–15 W`). Whenever a tool returns `operating_temp_condition` "
    "or `<product>_operating_temp_condition` (e.g. `Depends on power mode`), state that caveat explicitly alongside the temperature.\n"
    "7. EXACT FIELD NAMES (never invent `io`, `max_power_w`, or `ai_tops`):\n"
    "   - Compute: `ai_tops_int8_base`, `ai_tops_int8_super` (Super mode), `ai_tops_basis`, `ai_fp4_tflops`, `fp32_tflops`, "
    "`cpu_cores`, `gpu_cuda_cores`, `tensor_cores`, `gpu_architecture`\n"
    "   - Memory/Storage: `memory_gb`, `memory_type`, `memory_bw_gbps` (Standard), `memory_bw_super_gbps` (Super mode), `storage_gb`\n"
    "   - Power: `power_min_w`, `power_max_w`, `power_raw`, `power_super_min_w`, `power_super_max_w`, `poe_budget_w`\n"
    "   - Thermal: `cooling`, `temp_op_min_c`, `temp_op_max_c`, `ttp_max_c`, `junction_max_c`\n"
    "   - I/O & Cameras: `ethernet_ports`, `ethernet_max_speed`, `poe_ports`, `poe_standard`, `usb_ports`, "
    "`can_ports`, `serial_ports`, `digital_io_channels`, `m2_slots`, `mpcie_slots`, `hdmi`, `displayport`, "
    "`mipi_camera_inputs`, `gmsl_camera_inputs`, `wifi_bt`, `cellular`\n"
    "   - Identity/Mechanical: `product_type`, `lifecycle_status`, `form_factor`, `weight_g`, `dimensions_raw`, `ip_rating`\n"
    "8. For memory bandwidth questions, always report BOTH Standard (`memory_bw_gbps`) and Super mode "
    "(`memory_bw_super_gbps` / `super_mode_memory_bw_gbps`) when present.\n"
)
LOG: list[dict] = []
_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
_MAX_RETRIES = 4


def _log(tool: str, args: dict, result):
    LOG.append({"tool": tool, "args": args, "result": result})
    return result


def _operating_temp_condition(product_id: str) -> dict | None:
    prod = cat.product(product_id)
    if not prod or not prod.get("extra_specs_json"):
        return None
    try:
        extras = json.loads(prod["extra_specs_json"])
    except (TypeError, ValueError):
        return None
    cond = extras.get("Operating Temp Condition")
    if not cond:
        return None
    page: int | str = "page not recorded"
    for s in cat.sources:
        if s.get("product_id") == product_id and s.get("field") == "extra_specs:Operating Temp Condition":
            if s.get("page_number") not in (None, ""):
                page = s["page_number"]
            break
    return {"value": cond, "page": page}


def _lookup_spec_data(product_id: str, field: str, *, include_related: bool = True) -> dict:
    res = dict(cat.lookup_spec(product_id, field))
    if "page" in res and res["page"] in (None, ""):
        res["page"] = "page not recorded"
    if field in {"temp_op_min_c", "temp_op_max_c", "temp_op_raw"}:
        cond = _operating_temp_condition(product_id)
        if cond:
            res["operating_temp_condition"] = cond["value"]
            res["operating_temp_condition_page"] = cond["page"]
    elif include_related and field == "memory_bw_gbps":
        sup = _lookup_spec_data(product_id, "memory_bw_super_gbps", include_related=False)
        if sup.get("answer") != "not in datasheet":
            res["super_mode_memory_bw_gbps"] = sup["answer"]
            res["super_mode_unit"] = sup.get("unit", "GB/s")
            res["super_mode_page"] = sup.get("page", "page not recorded")
    elif include_related and field in {"ai_tops_int8_base", "ai_tops_int8_super"}:
        basis = _lookup_spec_data(product_id, "ai_tops_basis", include_related=False)
        if basis.get("answer") != "not in datasheet":
            res["ai_tops_basis"] = basis["answer"]
            res["ai_tops_basis_page"] = basis.get("page", "page not recorded")
    return res


def lookup_spec(product_id: str, field: str) -> dict:
    """Return one catalog value with its datasheet and page, or 'not in datasheet'."""
    return _log(
        "lookup_spec",
        {"product_id": product_id, "field": field},
        _lookup_spec_data(product_id, field),
    )


def compare(product_a: str, product_b: str, fields: list[str]) -> dict:
    """Compare two products side-by-side on a list of canonical catalog fields, with per-field pages."""
    rows = []
    for f in fields:
        ra = _lookup_spec_data(product_a, f, include_related=False)
        rb = _lookup_spec_data(product_b, f, include_related=False)
        row = {
            "field": f,
            product_a: ra.get("answer", "not in datasheet"),
            product_b: rb.get("answer", "not in datasheet"),
        }
        if "page" in ra:
            row[f"{product_a}_page"] = ra["page"]
        if "operating_temp_condition" in ra:
            row[f"{product_a}_operating_temp_condition"] = ra["operating_temp_condition"]
        if "page" in rb:
            row[f"{product_b}_page"] = rb["page"]
        if "operating_temp_condition" in rb:
            row[f"{product_b}_operating_temp_condition"] = rb["operating_temp_condition"]
        rows.append(row)
    sources = {}
    has_temp_field = any(f in {"temp_op_min_c", "temp_op_max_c", "temp_op_raw"} for f in fields)
    for pid in (product_a, product_b):
        prod = cat.product(pid)
        if prod:
            info: dict = {
                "product_name": prod["product_name"],
                "datasheet": prod["datasheet_filename"],
            }
            if has_temp_field:
                cond = _operating_temp_condition(pid)
                if cond:
                    info["operating_temp_condition"] = cond
            sources[pid] = info
    return _log(
        "compare",
        {"product_a": product_a, "product_b": product_b, "fields": fields},
        {"comparison": rows, "sources": sources},
    )


def filter_products(
    max_power_w: float | None = None,
    min_ai_tops: float | None = None,
    cooling: str | None = None,
    include_eol: bool = False,
) -> list[dict]:
    """Find products matching max power (W), min INT8 TOPS, and/or cooling substring (e.g. 'fanless')."""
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


_TOOL_REGISTRY = {
    "lookup_spec": lookup_spec,
    "compare": compare,
    "filter_products": filter_products,
}

_OPENAI_TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "lookup_spec",
            "description": "Return one catalog value with its datasheet and page, or 'not in datasheet'.",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {"type": "string", "description": "Catalog slug, e.g. nvidia-jetson-orin-nano-8gb."},
                    "field": {"type": "string", "description": "Canonical column name, e.g. memory_bw_gbps."},
                },
                "required": ["product_id", "field"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compare",
            "description": "Compare two products side-by-side on a list of canonical catalog fields.",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_a": {"type": "string"},
                    "product_b": {"type": "string"},
                    "fields": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["product_a", "product_b", "fields"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "filter_products",
            "description": "Filter non-EOL products by max power (W), min INT8 TOPS, and/or cooling substring.",
            "parameters": {
                "type": "object",
                "properties": {
                    "max_power_w": {"type": ["number", "null"]},
                    "min_ai_tops": {"type": ["number", "null"]},
                    "cooling": {"type": ["string", "null"]},
                    "include_eol": {"type": "boolean", "default": False},
                },
            },
        },
    },
]

QUERIES = [
    "What is the memory bandwidth of the Jetson Orin Nano 8GB?",
    "Jetson Orin NX 16GB module vs Aetina AIB-MN33-S1 carrier: which has more I/O?",
    "Products at or under 15 W with at least 40 TOPS",
    "Fanless system for a warehouse camera, not end of life",
    "What is the price and lead time for the Orin Nano 8GB?",
]


def _run_gemini_query(client, model: str, query: str) -> str:
    from google.genai import errors, types

    config = types.GenerateContentConfig(
        system_instruction=SYSTEM,
        tools=[lookup_spec, compare, filter_products],
        temperature=0,
    )
    for attempt in range(_MAX_RETRIES + 1):
        try:
            LOG.clear()
            resp = client.models.generate_content(model=model, contents=query, config=config)
            return resp.text or "(no text returned)"
        except errors.APIError as exc:
            code = getattr(exc, "code", None)
            if code not in _RETRYABLE_STATUS_CODES or attempt == _MAX_RETRIES:
                raise
            delay = 3 * (2**attempt)
            print(f"transient HTTP {code}; retrying in {delay}s...", file=sys.stderr)
            time.sleep(delay)
    return "(no text returned)"


def _groq_call_with_retry(client, **kwargs):
    import groq

    for attempt in range(_MAX_RETRIES + 1):
        try:
            return client.chat.completions.create(**kwargs)
        except groq.NotFoundError:
            available = [m.id for m in (client.models.list().data or [])]
            raise SystemExit(
                f"Groq model '{kwargs.get('model')}' is not available for this key. "
                f"Export GROQ_MODEL to one of: {available}"
            )
        except groq.APIStatusError as exc:
            if exc.status_code not in _RETRYABLE_STATUS_CODES or attempt == _MAX_RETRIES:
                raise
            delay = 3 * (2**attempt)
            print(f"transient HTTP {exc.status_code}; retrying in {delay}s...", file=sys.stderr)
            time.sleep(delay)


def _run_groq_query(client, model: str, query: str) -> str:
    messages: list[dict] = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": query},
    ]
    LOG.clear()
    for round_idx in range(8):
        resp = _groq_call_with_retry(
            client,
            model=model,
            messages=messages,
            tools=_OPENAI_TOOL_SCHEMAS,
            tool_choice="required" if round_idx == 0 else "auto",
            temperature=0,
        )
        msg = resp.choices[0].message
        tool_calls = msg.tool_calls or []
        if not tool_calls:
            return msg.content or "(no text returned)"

        messages.append(
            {
                "role": "assistant",
                "content": msg.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                    }
                    for tc in tool_calls
                ],
            }
        )
        for tc in tool_calls:
            fn = _TOOL_REGISTRY.get(tc.function.name)
            args = json.loads(tc.function.arguments or "{}")
            result = fn(**args) if fn else {"error": f"unknown tool {tc.function.name}"}
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "name": tc.function.name,
                    "content": json.dumps(result, default=str),
                }
            )
    return "(stopped after max tool rounds)"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run demo queries against Groq or Gemini.")
    parser.add_argument(
        "--queries",
        type=int,
        nargs="+",
        default=list(range(1, len(QUERIES) + 1)),
        help="1-based query numbers to run (default: 1 2 3 4 5).",
    )
    args = parser.parse_args()

    use_groq = bool(os.environ.get("GROQ_API_KEY")) and (
        os.environ.get("LLM_PROVIDER", "").lower() != "gemini"
    )
    if use_groq:
        import groq

        model = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")
        client = groq.Groq()  # reads GROQ_API_KEY
        runner = lambda q: _run_groq_query(client, model, q)
    elif os.environ.get("GEMINI_API_KEY"):
        from google import genai

        model = os.environ.get("GEMINI_MODEL", "")
        if not model:
            raise SystemExit("GEMINI_MODEL is not set. Export a Flash model name from Google AI Studio.")
        client = genai.Client()  # reads GEMINI_API_KEY
        runner = lambda q: _run_gemini_query(client, model, q)
    else:
        raise SystemExit("Set GROQ_API_KEY or GEMINI_API_KEY in your shell before running.")

    out_dir = ROOT / "demo" / "transcripts"
    out_dir.mkdir(parents=True, exist_ok=True)
    selected = [i for i in args.queries if 1 <= i <= len(QUERIES)]
    for pos, i in enumerate(selected):
        query = QUERIES[i - 1]
        answer = runner(query)
        lines = [f"# Query {i}", "", f"**Query:** {query}", f"**Model:** {model}", "", "## Tool calls"]
        for call in LOG:
            lines.append(
                f"- `{call['tool']}` {json.dumps(call['args'])} -> {json.dumps(call['result'], default=str)}"
            )
        lines += ["", "## Answer", "", answer, ""]
        (out_dir / f"query_{i}.md").write_text("\n".join(lines), encoding="utf-8")
        print(f"query {i}: {len(LOG)} tool call(s) written")
        if pos + 1 < len(selected):
            time.sleep(8.0 if use_groq else 1.0)


if __name__ == "__main__":
    main()
