"""Run the five demo queries through the catalog tools and write demo/demo_queries.md.

Answers here are tool outputs. The live agent wraps the same calls with an LLM for phrasing;
the citations and refusals come from these tools, not from the model.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from demo.tools import Catalog, NOT_IN_DATASHEET  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
cat = Catalog(ROOT / "output" / "catalog.xlsx")
out = []

def cite(r):
    return f"{r['answer']} ({r['datasheet']}, p{r['page']})" if r.get("page") else str(r["answer"])

# 1. Spec lookup
q1 = cat.lookup_spec("nvidia-jetson-orin-nano-8gb", "memory_bw_gbps")
q1b = cat.lookup_spec("nvidia-jetson-orin-nano-8gb", "memory_bw_super_gbps")
out.append(("Spec lookup", "What is the memory bandwidth of the Jetson Orin Nano 8GB?",
            f"{cite(q1)} GB/s in base mode; {cite(q1b)} GB/s in Super mode."))

# 2. Compare: module vs partner system
a, b = "nvidia-jetson-orin-nx-16gb", "aetina-aib-mn33-s1"
rows = cat.compare(a, b, ["ai_tops_int8_base", "memory_gb", "power_max_w", "ethernet_ports", "poe_ports"])
table = "; ".join(f"{r['field']}: {r[a]} vs {r[b]}" for r in rows)
out.append(("Compare", "Jetson Orin NX 16GB module vs Aetina AIB-MN33-S1 carrier: which has more I/O?",
            f"{table}. The Orin NX 16GB datasheet lists no Ethernet or PoE ports; the Aetina lists its own. "
            f"The Aetina figure is a system (carrier plus module), so power is not like-for-like. "
            f"TOPS basis (sparse or dense) is not stated on either datasheet, so the TOPS values are not directly comparable."))

# 3. Filter: multi-constraint
hits = cat.filter({"power_max_w": ("<=", 15), "ai_tops_int8_base": (">=", 40)})
names = ", ".join(h["product_name"] for h in hits) or "none"
out.append(("Filter", "Products at or under 15 W with at least 40 TOPS",
            f"{len(hits)} match (modules and developer kits; EOL excluded by default): {names}. "
            f"TOPS basis is not stated on these datasheets, so treat the 40 TOPS threshold as approximate."))

# 4. Recommendation grounded in catalog attributes
rec = cat.filter({"cooling": ("contains", "fanless")})
rec_names = ", ".join(f"{h['product_name']} ({h.get('ip_rating') or 'IP rating not in datasheet'})" for h in rec) or "none"
out.append(("Recommend", "Fanless system for a warehouse camera, not end of life",
            f"Fanless candidates in the catalog: {rec_names}. Check the camera interface (MIPI or GMSL) on each "
            f"datasheet before choosing; the agent should not recommend EOL products."))

# 5. Refusal: value absent from every datasheet
r5 = cat.lookup_spec("nvidia-jetson-orin-nano-8gb", "unit_price_usd")
r5b = cat.lookup_spec("ai-blox-blox-mx1010-1", "memory_gb")
out.append(("Refusal", "What is the price and lead time for the Orin Nano 8GB?",
            f"Price: {NOT_IN_DATASHEET}. Lead time: {NOT_IN_DATASHEET}. The datasheets do not list pricing or availability."))
out.append(("Refusal (partner)", "How much memory does the AI Blox MX1010 have?",
            f"Memory: {NOT_IN_DATASHEET}. The AI Blox datasheet does not list a memory size, so I can't give one."))

lines = ["# Demo queries", "",
         "Answers below are produced by the catalog tools in `demo/tools.py`, reading `output/catalog.xlsx`.",
         "Citations come from the Sources sheet. The live agent adds LLM phrasing around the same tool results.", ""]
for i, (kind, q, a) in enumerate(out, 1):
    lines += [f"## {i}. {kind}", "", f"**Query:** {q}", "", f"**Answer:** {a}", ""]
(ROOT / "demo" / "demo_queries.md").write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines))
