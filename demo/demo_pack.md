# Demo Pack: NVIDIA Marketplace catalog agent

**For:** Sales rep, before the Thursday call  
**Catalog:** [`output/catalog.xlsx`](../output/catalog.xlsx) (sheets: `Catalog`, `Sources`, `Audit`). Format is described in [README.md](../README.md).

## What the agent does
It answers questions about 20 NVIDIA Jetson modules, developer kits, and partner systems from the datasheets.
Each value comes with its datasheet filename and page. If a value is not in a datasheet, the agent says so.

## Five demo queries
Full queries and answers are in [`demo/demo_queries.md`](demo_queries.md).

1. **Spec lookup:** Orin Nano 8GB memory bandwidth, 68 GB/s base and 102 GB/s Super mode, with page citation.
2. **Compare:** Orin NX 16GB module vs Aetina AIB-MN33-S1 carrier. Ports and power, with the basis caveat.
3. **Filter:** products at or under 15 W with at least 40 TOPS. Returns the Orin Nano 8GB and its developer kit.
4. **Recommend:** fanless candidates. End-of-life products are excluded automatically.
5. **Refusal:** price and lead time return "not in datasheet". The AI Blox memory query does too.

## Questions to ask the prospect
- Which products do your applications engineers get asked about most, and which questions repeat?
- Do your datasheets state sparse or dense for INT8 TOPS? Our extraction could not find that basis on most NVIDIA modules.
- The Thermal Transfer Plate (TTP) temperature and the junction temperature are both on some datasheets. Which one should customers quote for thermal design?
- Do you want end-of-life products (for example, Neousys NRU-120S) hidden, or listed with a flag?
- Who will update the catalog when new datasheets arrive, and how often?
- Pricing and lead time are not in the datasheets. Where should the agent get them, if you want it to answer those?

## Assumptions
- Values are taken from the datasheets only. Nothing was filled in from outside sources.
- A rule set the manufacturer to NVIDIA for Jetson and IGX titles, and the product type to carrier system for partner
  products that list a manufacturer. These rules are recorded in Sources, so they can be audited.
- "Max Power Consumption" is treated as the maximum power. For modules with only a power envelope, the upper bound
  of the envelope is used.
- TTP (Thermal Transfer Plate) is kept separate from junction temperature and not treated as a typo.
- Memory type must be one of LPDDR4, LPDDR4x, LPDDR5, LPDDR5X, or DDR4. Other values are flagged for review.
- 20 datasheets were processed. Results will change if the datasheet set changes.
