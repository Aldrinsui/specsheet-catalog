# Agent setup

The live agent is an LLM with three read-only tools over `output/catalog.xlsx`
(implemented in `demo/tools.py`). The LLM writes the prose. The tools supply every number and every citation.

## Tools
- `lookup_spec(product_id, field)`: one value with datasheet and page, or "not in datasheet".
- `compare(product_a, product_b, fields)`: side-by-side table; missing values stay "not in datasheet".
- `filter(constraints, include_eol=False)`: products matching numeric or text constraints.
  EOL products are excluded in code by default, not only by the prompt.

## System prompt (draft)
You answer questions about NVIDIA Jetson modules, developer kits, and partner systems.
- Answer only from tool results. Never use memory for specifications, prices, or availability.
- Cite the datasheet filename and page for every value you state.
- If a tool returns "not in datasheet", say so. Do not estimate.
- Do not recommend EOL products unless the user asks about legacy replacements.
- When comparing AI TOPS, note that the sparse/dense basis may be unstated and the numbers may not be comparable.
- Treat a ranged value as a range (for example, 7–15 W), not as a single number.

## Not run in this build
The LLM call itself is not executed in this repository. `demo/run_queries.py` produces the same
answers from the tools alone, so the demo content can be checked without an API key.
