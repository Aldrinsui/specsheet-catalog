# Pipeline Architecture

[← Back to README](../README.md) · [Open full-size SVG](pipeline-architecture.svg)

![NVIDIA Marketplace Datasheet Pipeline Architecture](pipeline-architecture.svg)

## Stage-by-Stage Responsibilities

| Stage | Modules | What it does | Invariant / Guardrail |
| :--- | :--- | :--- | :--- |
| **1. Discover & Isolate** | `ingest/discover.py`, `ingest/runner.py`, `ingest/extractors/structured.py` | Discovers vendor PDFs, hashes each file (`SHA-256`), checks `product_id` uniqueness, and parses cache misses in isolated OS subprocesses (`--workers`, `--timeout`) using `pdfplumber`. | Zero LLM, AI, or OCR imports in `ingest/` (enforced by AST test & CI). Timeouts or bad PDFs record `FAILED` in `Audit` without stalling the batch. |
| **2. Raw Cache** | `ingest/stage.py` | Stores extracted `RawBundle` JSON under `staging/raw/<sha256>_v2.json` keyed by file hash + `EXTRACTOR_VERSION = "2"`. | Coordinator is the single writer using atomic `os.replace`. Corrupt cache JSON is deleted and re-extracted; bumping `EXTRACTOR_VERSION` invalidates stale caches. |
| **3. Normalize & Rules** | `ingest/normalize/labels.py`, `units.py`, `fields.py`, `ingest/records.py` | Maps labels via `config/alias_map.csv`, parses ranges/units, keeps Base vs. Super mode separate, keeps `ttp_max_c` and `junction_max_c` separate, and retains unmapped labels as `extra_specs`. | `N/A` or unparseable duplicate labels never overwrite valid extracted values; cross-field duplicates emit `Audit` warnings. |
| **4. Validate & Export** | `ingest/validate.py`, `ingest/export.py` | Validates records against `config/validation_rules.yaml`, verifies 100% PDF-to-product reconciliation, and exports `output/catalog.xlsx` (`Catalog`, `Sources`, `Audit`), `output/run_report.md`, and `output/unmapped_labels.csv`. | Every cell in `Catalog` has provenance (`datasheet_filename`, `page_number`, `unit`, `confidence`) in `Sources`. |
| **5. Read-Only Serving** | `demo/tools.py`, `demo/live_agent.py`, `demo/agent_setup.md` | Exposes `lookup_spec`, `compare`, and `filter` over `output/catalog.xlsx` to `openai/gpt-oss-120b` (via Groq). | Excludes `EOL` products by default in code (`include_eol=False`) and returns `"not in datasheet"` for missing attributes. |
