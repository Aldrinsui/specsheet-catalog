# Rapidflare FDE Demo: Datasheet Catalog & Agent for NVIDIA Marketplace

Deterministic PDF-to-Excel ingestion pipeline for 20 NVIDIA Jetson, IGX, and partner-system datasheets, paired with a read-only catalog tool layer for a Sales-facing agent. **Zero LLM, AI, or OCR imports exist inside `ingest/`.**

---

## Quickstart

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt pytest openpyxl

# Place vendor PDFs in data/datasheets/ (git-ignored)
python -m ingest --input data/datasheets --out output/catalog.xlsx --workers 4

# Run tests (27 total: golden, resilience, and parser unit tests; PDF tests skip cleanly if absent)
python -m pytest

# Regenerate demo/demo_queries.md directly from the deterministic catalog tools
python -m demo.run_queries
```

---

## Pipeline Architecture

```mermaid
flowchart TD
    PDFs["Datasheet PDFs (data/datasheets/)"] --> Discover["discover.py (SHA-256 per PDF)"]
    Discover --> CacheCheck{"staging/raw/sha256_v1.json exists?"}
    CacheCheck -- "Cache hit" --> Cache["RawBundle Cache (raw rows + extractor_version)"]
    CacheCheck -- "Cache miss" --> Pool["ProcessPoolExecutor (--workers N)"]
    Pool --> Extract["extractors/structured.py (pdfplumber tables)"]
    Extract --> AtomicWrite["stage.py (single-writer temp + os.replace)"]
    AtomicWrite --> Cache

    Cache --> Normalize["normalize/ (labels, units, fields, rules)"]
    Normalize --> Validate["validate.py (validation_rules.yaml)"]
    Validate --> Reconcile{"Per-PDF Reconciliation: products + FAILED == PDFs"}
    Reconcile --> Export["export.py"]

    Export --> Xlsx["output/catalog.xlsx (Catalog, Sources, Audit)"]
    Export --> Unmapped["output/unmapped_labels.csv"]
    Export --> Report["output/run_report.md"]

    Xlsx --> Tools["demo/tools.py (lookup_spec, compare, filter)"]
    Tools --> Agent["LLM Agent (phrasing only; EOL excluded by default)"]
```

- **Per-PDF isolation**: worker exceptions are caught per file and recorded as `FAILED` in `Audit` so one bad PDF never aborts the batch.
- **Reconciliation invariant**: every discovered PDF must map to a `ProductRecord` (or `FAILED` in `Audit`) with zero silent drops.

---

## Design Tradeoffs

| Decision | Chosen Approach | Alternative | Why / Tradeoff |
| :--- | :--- | :--- | :--- |
| **Workbook shape** | Wide `Catalog` (1 row/product) + long `Sources` + `Audit` | Single 100+ col sheet or relational DB only | Wide `Catalog` is easy for Sales reps to filter in Excel; rare specs live in `Sources` (`extra_specs:<label>`) instead of sparse columns. |
| **Base vs. Super mode** | Separate columns (`ai_tops_int8_base`, `ai_tops_int8_super`, `power_super_max_w`) | One row per `(product, power_mode)` | Keeps 1 product = 1 row for side-by-side comparison; slightly harder for cross-mode SQL queries. |
| **Cache boundary** | Cache only raw `RawBundle` JSON in `staging/raw/<sha256>_v<version>.json` | Cache normalized `ProductRecord`s | Normalization, rules, and `alias_map.csv` always rerun from raw cache in ~2s without re-parsing PDFs, while bumping `EXTRACTOR_VERSION` invalidates stale extractions. |
| **Extraction engine** | Deterministic `pdfplumber` table parser (no OCR/LLM) | LLM extraction or OCR on every page | Zero hallucination risk, reproducible, MIT-licensed; assumes datasheets expose structured tables. |
| **Safety guardrails** | Enforced in code (`include_eol=False`, `"not in datasheet"`) + prompt | System prompt instructions alone | Prompt wording can drift; enforcing EOL filtering and missing-value refusals in `demo/tools.py` guarantees deterministic behavior. |
| **Missing values** | Distinguishes `"not in datasheet"` vs blank (N/A) vs `NEEDS_REVIEW` | Backfilling or LLM guessing | Never invents specs; exposes uncertainty honestly on the Sales call (e.g., unstated TOPS sparse/dense basis). |

---

## Scaling & Concurrency Path

### 1. Ingestion Concurrency (PDF Batch Build)
- **Current behavior**: `ingest/runner.py` hashes files sequentially in `discover()`, checks `staging/raw/` for hits, fans out cache misses across `ProcessPoolExecutor(max_workers=max_workers)`, and keeps the parent process as the **single writer** to `staging/raw/<sha256>.json` (`os.replace`) and `output/catalog.xlsx`.
- **At 500+ PDFs (single machine)**:
  - Increase `--workers` to match CPU cores (PDF parsing is CPU-bound in `pdfminer.six`).
  - **Add a per-file subprocess timeout** (not yet implemented) so a pathological PDF cannot hang a pool worker indefinitely.
  - **Version the cache key** (`<sha256>` + `extractor_version`) so edits to `structured.py` invalidate stale raw bundles automatically.
  - **Handle `BrokenProcessPool`**: catch worker crashes (OOM/segfault) in the coordinator and record `FAILED` in `Audit` instead of aborting the batch.
- **At 5,000+ PDFs (multi-node)**:
  - Replace `ProcessPoolExecutor` + local `staging/raw/` with a distributed worker queue (e.g., Celery, Cloud Tasks, or AWS Batch) and object storage (`s3://bucket/raw/<sha256>/<extractor_version>.json`) with unique temp keys before promotion.
  - Keep `pdfplumber` for dense vector tables; optionally add a fast text pre-pass or OCR worker queue only for scanned vendor PDFs *(note: PyMuPDF is AGPL-licensed and is not a dependency here)*.

### 2. Serving Concurrency (Concurrent Agent & UI Traffic)
- **Current behavior**: `demo/tools.py` loads `output/catalog.xlsx` into memory per `Catalog(workbook)` instance via `openpyxl` (`read_only=True`). This works for single-user demos, not high-concurrency API traffic.
- **What to switch for concurrent users**:
  - **Excel → SQLite (WAL) or Postgres**: keep `catalog.xlsx` as the Sales deliverable, and export/load `Catalog` and `Sources` into an indexed relational store (`product_id`, `product_type`, `lifecycle_status`, numeric compute/power/thermal columns). Stateless API workers can then serve concurrent `lookup_spec`, `compare`, and `filter` calls without re-parsing `.xlsx`.
  - **Atomic catalog publishing**: build the next catalog snapshot in staging, verify reconciliation + tests pass, and swap a version pointer / database alias atomically so live readers never see half-written state.
  - **LLM & API concurrency**: run stateless web workers (`FastAPI`/`uvicorn`) behind rate limiting, cache deterministic tool outputs by `(catalog_version, tool_name, args)`, and cache frequent LLM phrasing responses where citations match.

---

## Results on the 20 Datasheets

- **Reconciliation**: 20 PDFs discovered → 20 products written, 0 failed (`PASS`).
- **Validation status**: 2 `OK`, 5 `PARTIAL`, 13 `NEEDS_REVIEW` (primarily NVIDIA datasheets that omit sparse vs. dense INT8 TOPS basis).
- **Test suite**: 27/27 tests passing with PDFs present (17 pass, 10 PDF-dependent tests skip cleanly when absent), covering 4 visually verified golden PDFs, resilience (reconciliation, isolation, cache repair, versioned cache invalidation, N/A overwrite guard, `Sources.unit` provenance, AST no-AI import check), and unit parsers.
- **Demo**: `demo/demo_queries.md` is generated deterministically from `demo/tools.py` over `output/catalog.xlsx`; the live LLM phrasing call has not been run here (no API key configured).

---

## Known Failure Modes & Current Gaps

- **Unstated TOPS basis**: 13 products are flagged `NEEDS_REVIEW` because the datasheets do not specify `sparse` vs. `dense`.
- **Thermal separation**: `Module Max TTP Temperature` (`ttp_max_c`) and `Module Max Junction Temperature` (`junction_max_c`) are kept strictly separate (e.g., AGX Thor T5000 has TTP `80 °C` and Tj `115 °C`).
- **Unmapped labels**: rare or partner-specific attributes (e.g., `NVDLA Engines`, `CAN Bus`, `SIM Slot`) stay in `Sources` (`extra_specs:<label>`) and `output/unmapped_labels.csv` rather than being dropped.
- **Per-file timeout**: not yet implemented; a hung PDF will wait on the worker pool.
- **Table-only extraction & single-SKU assumption**: prose-only specs and scanned/OCR-only PDFs are not extracted, and each PDF is assumed to describe one primary SKU.
- **No pricing or lead time**: absent from datasheets; tools return `"not in datasheet"`.

---

## Repository Layout

```text
config/       alias_map.csv · ignore_labels.csv · validation_rules.yaml
ingest/       deterministic extraction, staging cache, normalization, validation, Excel export
tests/        hand-verified golden JSONs · resilience tests · unit tests
demo/         tools.py · run_queries.py · demo_queries.md · demo_pack.md · agent_setup.md
output/       catalog.xlsx · unmapped_labels.csv · run_report.md
reports/      run.md · bugs.md · eval.md
```

## License

Pipeline dependencies use permissive/MIT licenses: `pdfplumber` (MIT), `pydantic` (MIT), `xlsxwriter` (BSD-2-Clause), and `PyYAML` (MIT).
