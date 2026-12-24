# Demo Pack: NVIDIA Marketplace Catalog Agent

**For:** Sales rep, before the Thursday demo call  
**Catalog:** [`output/catalog.xlsx`](../output/catalog.xlsx) (`Catalog`, `Sources`, and `Audit` sheets — format explained in [README.md](../README.md))  
**Tool Queries:** [`demo/demo_queries.md`](demo_queries.md) · **Live Tool-Calling Transcripts:** [`demo/transcripts/`](transcripts/query_1.md) (`openai/gpt-oss-120b`, `2026-12-24`)

---

## What the Catalog Tools Do
The catalog tools in [`demo/tools.py`](tools.py) query **20 NVIDIA Jetson modules, IGX platforms, developer kits, and partner carrier systems** directly from `output/catalog.xlsx`. Every returned value carries its `(datasheet_filename, p. N)` citation, end-of-life products are excluded in code by default (`include_eol=False`), and any absent spec returns `"not in datasheet"`.

---

## Five Demo Queries (Catalog Tool Outputs)

Full deterministic outputs live in [`demo/demo_queries.md`](demo_queries.md):

1. **Spec lookup** — *What is the memory bandwidth of the Jetson Orin Nano 8GB?*  
   `68` GB/s in base mode and `102` GB/s in Super mode (`NVIDIA_Jetson_Orin_Nano_8GB_datasheet.pdf`, p. 1).
2. **Compare** — *Jetson Orin NX 16GB module vs Aetina AIB-MN33-S1 carrier: which has more I/O?*  
   `ai_tops_int8_base`: `100` vs `70`; `memory_gb`: `16` vs `8`; `power_max_w`: `25` vs `78`; `ethernet_ports`: `not in datasheet` vs `3`; `poe_ports`: `not in datasheet` vs `2` (noting module vs system power and unstated TOPS basis).
3. **Filter** — *Products at or under 15 W with at least 40 TOPS*  
   `2` match (EOL excluded by default): `Jetson Orin Nano 8GB` and `Jetson Orin Nano Super Developer Kit` (noting unstated TOPS basis).
4. **Recommend** — *Fanless system for a warehouse camera, not end of life*  
   Excludes EOL products (`Neousys NRU-120S`, `Seeed Studio reComputer Industrial J2012`); returns `Blox - MX1010-1` (`IP67`) and `EAC-2100` (IP rating `not in datasheet`).
5. **Refusal** — *Price and lead time for the Orin Nano 8GB* & *How much memory does the AI Blox MX1010 have?*  
   Both return `"not in datasheet"`.

---

## Questions to Ask the Prospect
- Which products do your applications engineers get asked about most, and which questions repeat?
- Do your datasheets state sparse or dense for INT8 TOPS? Most NVIDIA modules omit that basis in the spec table.
- Both Thermal Transfer Plate (TTP) temperature and silicon junction temperature (Tj) appear on some datasheets — which limit should customers quote for thermal design?
- Should end-of-life products (e.g., `Neousys NRU-120S`, `Seeed J2012`, `Jetson TX2`) stay hidden by default or be surfaced with a legacy/EOL badge?
- Who owns datasheet updates when new partner systems arrive, and how frequently do specs change?
- Pricing and lead time are absent from datasheets — which ERP/CRM or distributor feed should the agent query if you want commercial answers in production?

## Assumptions Made
- Values come strictly from the 20 attached datasheets; absent fields remain `"not in datasheet"` rather than backfilled externally.
- Deterministic provenance rules set `manufacturer = NVIDIA` on Jetson/IGX titles lacking a `Manufacturer` row, `product_type = carrier_system` on partner systems with a `Manufacturer` row, and `lifecycle_status = EOL` per `validation_rules.yaml` — all logged in `Sources` (`rule:*`).
- For modules listing only a power envelope, the upper bound maps to `power_max_w` (while preserving `power_raw`).
- `ttp_max_c` and `junction_max_c` are kept strictly separate.
- `memory_type` is validated against `LPDDR4`, `LPDDR4x`, `LPDDR5`, `LPDDR5X`, and `DDR4`.
