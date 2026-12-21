# Demo queries

Answers below are produced by the catalog tools in `demo/tools.py`, reading `output/catalog.xlsx`.
Citations come from the Sources sheet. The live agent adds LLM phrasing around the same tool results.

## 1. Spec lookup

**Query:** What is the memory bandwidth of the Jetson Orin Nano 8GB?

**Answer:** 68 (NVIDIA_Jetson_Orin_Nano_8GB_datasheet.pdf, p1) GB/s in base mode; 102 (NVIDIA_Jetson_Orin_Nano_8GB_datasheet.pdf, p1) GB/s in Super mode.

## 2. Compare

**Query:** Jetson Orin NX 16GB module vs Aetina AIB-MN33-S1 carrier: which has more I/O?

**Answer:** ai_tops_int8_base: 100 vs 70; memory_gb: 16 vs 8; power_max_w: 25 vs 78; ethernet_ports: not in datasheet vs 3; poe_ports: not in datasheet vs 2. The Orin NX 16GB datasheet lists no Ethernet or PoE ports; the Aetina lists its own. The Aetina figure is a system (carrier plus module), so power is not like-for-like. TOPS basis (sparse or dense) is not stated on either datasheet, so the TOPS values are not directly comparable.

## 3. Filter

**Query:** Products at or under 15 W with at least 40 TOPS

**Answer:** 2 match (modules and developer kits; EOL excluded by default): Jetson Orin Nano 8GB, Jetson Orin Nano Super Developer Kit. TOPS basis is not stated on these datasheets, so treat the 40 TOPS threshold as approximate.

## 4. Recommend

**Query:** Fanless system for a warehouse camera, not end of life

**Answer:** Fanless candidates in the catalog: Blox - MX1010-1 (IP67), EAC-2100 (IP rating not in datasheet). Check the camera interface (MIPI or GMSL) on each datasheet before choosing; the agent should not recommend EOL products.

## 5. Refusal

**Query:** What is the price and lead time for the Orin Nano 8GB?

**Answer:** Price: not in datasheet. Lead time: not in datasheet. The datasheets do not list pricing or availability.

## 6. Refusal (partner)

**Query:** How much memory does the AI Blox MX1010 have?

**Answer:** Memory: not in datasheet. The AI Blox datasheet does not list a memory size, so I can't give one.
