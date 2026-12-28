# Demo Pack: NVIDIA Marketplace Catalog Agent

**For:** Sales rep, before the Thursday demo call

**Catalog:** `output/catalog.xlsx` (sheets: Catalog, Sources, Audit). The format is explained in `README.md`.

**Demo queries and full answers:** `demo/demo_queries.md`
**Live agent transcripts:** `demo/transcripts/` (model: openai/gpt-oss-120b via Groq, run 2026-12-24)

## What the agent does

It answers questions about 20 NVIDIA Jetson modules, IGX platforms, developer kits, and partner carrier systems, using only their datasheets. Every value comes with the datasheet filename and page. End-of-life products are excluded by default. If a value isn't in a datasheet, the agent says "not in datasheet" and doesn't estimate.

## The five demo queries

1. **Spec lookup:** Orin Nano 8GB memory bandwidth. 68 GB/s in base mode and 102 GB/s in Super mode (`NVIDIA_Jetson_Orin_Nano_8GB_datasheet.pdf`, p. 1).

2. **Comparison:** Orin NX 16GB module vs Aetina AIB-MN33-S1 carrier.
   - Ethernet ports: not in datasheet (module) vs 3 (carrier)
   - PoE ports: not in datasheet (module) vs 2 (carrier)
   - Note: the Aetina figure is for the whole system, and neither datasheet states the TOPS basis.

3. **Filter:** products at or under 15 W with at least 40 TOPS. Two match: the Orin Nano 8GB and its developer kit. The TOPS threshold is approximate because the basis isn't stated.

4. **Recommendation:** fanless systems for a warehouse camera. The Vecow EAC-2100 fits. Its operating temperature depends on power mode, and the agent states this. The Neousys NRU-120S is end of life and is excluded by default.

5. **Refusal:** price and lead time for the Orin Nano 8GB, and memory size for the AI Blox MX1010. Both return "not in datasheet."

## Questions for the prospect

- Which products do your applications engineers get asked about most, and which questions repeat?
- Do your datasheets state sparse or dense for INT8 TOPS? Most NVIDIA modules in this set don't.
- Some datasheets list both a thermal transfer plate (TTP) temperature and a junction (Tj) temperature. Which one should customers quote for thermal design? The Thor T5000 lists 80 °C TTP and 115 °C junction.
- Should end-of-life products stay hidden by default, or be shown with an EOL flag?
- Who owns datasheet updates when new partner systems arrive, and how often do specs change?
- Pricing and lead time aren't in the datasheets. Which system should the agent query if you want commercial answers?

## Assumptions

- Values come only from the 20 datasheets. Missing values stay "not in datasheet" and are not filled from outside sources.
- Manufacturer is set to NVIDIA for Jetson and IGX titles that have no Manufacturer row. Carrier systems are classed as such when they list a Manufacturer. Both rules are recorded in the Sources sheet.
- For modules that give only a power envelope, the upper bound is used as the maximum power.
- Thermal transfer plate (TTP) and junction temperatures are kept separate, never merged.
- memory_type is checked against LPDDR4, LPDDR4x, LPDDR5, LPDDR5X, and DDR4. Other values are flagged for review.

## Limits

- Golden values were checked against the datasheet text layer. A visual check against the rendered pages is not recorded.
- Some specs, such as NVDLA engines and CAN bus, are kept as extra specs and don't have their own columns.
- The live agent is not a production system. The transcripts show a single run.