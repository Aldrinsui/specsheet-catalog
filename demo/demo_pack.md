# Demo Pack: NVIDIA Marketplace Catalog Agent

**For:** Sales rep, before the Thursday demo call  
**Catalog:** [`output/catalog.xlsx`](../output/catalog.xlsx) (`Catalog`, `Sources`, and `Audit` sheets — format explained in [README.md](../README.md))  
**Agent Prompt:** [`demo/agent_setup.md`](agent_setup.md) · **Deterministic Tool Output:** [`demo/demo_queries.md`](demo_queries.md)

---

## What the Agent Does
Answers engineering and sales questions across **20 NVIDIA Jetson modules, IGX platforms, developer kits, and partner carrier systems** directly from the manufacturer datasheets. Every value carries its exact `(datasheet_filename, p. N)` citation, end-of-life products are filtered out by default, and any unstated spec returns `"Not in datasheet"` instead of guessing.

---

## Demo Queries & Verified Agent Answers

### 1. Spec Lookup
**Query:** *What is the memory bandwidth of the Jetson Orin Nano 8GB?*  
**Answer:**
- **Standard mode:** `68 GB/s` (`NVIDIA_Jetson_Orin_Nano_8GB_datasheet.pdf`, p. 1)
- **Super mode:** `102 GB/s` (`NVIDIA_Jetson_Orin_Nano_8GB_datasheet.pdf`, p. 1)

### 2. Side-by-Side Compare (Module vs. Partner Carrier System)
**Query:** *Jetson Orin NX 16GB module vs Aetina AIB-MN33-S1 carrier: which has more I/O?*  
**Answer:** The **Aetina AIB-MN33-S1** carrier lists all board-level I/O interfaces (`3` Ethernet ports up to `1GbE` including `2` `802.3af` PoE ports with `30 W` budget, `4` USB, `2` MIPI camera inputs, `1` CAN, `1` serial COM, `7` Digital I/O, `3` M.2 slots, HDMI, Wi-Fi/BT, `5G` cellular, SIM slot — `Aetina_AIB_MN33_S1_datasheet.pdf`, p. 1–2). The **Jetson Orin NX 16GB** is a `260-pin SO-DIMM` module (`NVIDIA_Jetson_Orin_NX_16GB_datasheet.pdf`, p. 1) and board-level I/O ports are not listed in its datasheet. *(Note: the Aetina lists `Jetson Orin NX 8GB` under Compute Modules, p. 2.)*

### 3. Multi-Constraint Filter (Power Envelope + TOPS + Basis Caveat)
**Query:** *Products at or under 15 W with at least 40 TOPS*  
**Answer:** Two products operate at `7–15 W` in standard mode with `40 TOPS` base / `67 TOPS` Super mode (`7–25 W`):
- **Jetson Orin Nano 8GB** (`module`, `NVIDIA_Jetson_Orin_Nano_8GB_datasheet.pdf`, p. 1)
- **Jetson Orin Nano Super Developer Kit** (`dev_kit`, `NVIDIA_Jetson_Orin_Nano_Super_Developer_Kit_datasheet.pdf`, p. 1)  
*(Caveat: `ai_tops_basis` — sparse vs. dense — is unstated on both datasheets, so TOPS figures may not be directly comparable across other products.)*

### 4. Use-Case Recommendation (EOL Guardrail Enforced)
**Query:** *Fanless system for a warehouse camera, not end of life*  
**Answer:** Excludes EOL systems (`Neousys NRU-120S` and `Seeed Studio reComputer Industrial J2012`) automatically, returning two non-EOL candidates:
- **Vecow EAC-2100** (`Active`, primary multi-camera match): fanless, `4` GMSL camera inputs, `4` `1GbE` (`2` `802.3at` PoE), `-20 °C to 65 °C`, `9–50 V`, `21 TOPS` (`ai_tops_basis` unstated) (`Vecow_EAC_2100_datasheet.pdf`, p. 1–2).
- **AI Blox Blox - MX1010-1** (`Unknown`, IP67 option): fanless, `IP67`, `-25 °C to 60 °C`, `1` `1GbE` (`PoE: Yes`), `0.236 TFLOPS FP32`; dedicated camera inputs, AI TOPS, and RAM are not listed (`AI_Blox_Blox_MX1010_1_datasheet.pdf`, p. 1–2).

### 5. Grounded Refusal (Absent Commercial & Technical Specs)
- **Query:** *What is the price and lead time for the Orin Nano 8GB?*  
  **Answer:** `Not in datasheet — this is not listed in the attached product catalog.` *(Zero web-search or price estimation.)*
- **Query:** *How much memory does the AI Blox MX1010 have?*  
  **Answer:** `Not in datasheet — this is not listed in the attached product catalog.` *(Storage is `16 GB` on p. 1, but RAM is omitted.)*

### Bonus Live-Call Differentiator (Thermal Separation vs. Generic Chatbot)
**Query:** *What is the max temperature of the Jetson AGX Thor T5000?*  
**Why show this:** Generic chatbots often merge thermal limits. Our catalog and agent keep them strictly separate: `Module Max TTP Temperature = 80 °C` (`ttp_max_c`) vs. `Module Max Junction Temperature = 115 °C` (`junction_max_c`) (`NVIDIA_Jetson_AGX_Thor_T5000_datasheet.pdf`, p. 1).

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
