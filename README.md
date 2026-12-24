# Rapidflare FDE Demo: Datasheet Catalog & Agent for NVIDIA Marketplace

[![CI](https://github.com/Aldrinsui/specsheet-catalog/actions/workflows/ci.yml/badge.svg)](https://github.com/Aldrinsui/specsheet-catalog/actions/workflows/ci.yml)

Deterministic PDF-to-Excel ingestion pipeline for 20 NVIDIA Jetson, IGX, and partner-system datasheets, paired with a read-only catalog tool layer for a Sales-facing agent. Built for a pre-sales engineering evaluation on NVIDIA Marketplace: every extracted specification is traced back to its exact datasheet filename and page, missing fields stay `"not in datasheet"` instead of being guessed, and **zero LLM, AI, or OCR imports exist inside `ingest/`**.

**Deliverables:** [Excel Catalog](output/catalog.xlsx) · [Demo Pack](demo/demo_pack.md) · [5 Demo Queries](demo/demo_queries.md) · [Agent System Prompt](demo/agent_setup.md)

---

## Quickstart

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt pytest openpyxl

# Place vendor PDFs in data/datasheets/ (git-ignored)
python -m ingest --input data/datasheets --out output/catalog.xlsx --workers 4 --timeout 30

# Run tests (33 pass with PDFs; 21 pass and 12 skip without)
pytest

# Regenerate demo/demo_queries.md directly from the deterministic catalog tools
python -m demo.run_queries
```

---

## Pipeline Architecture

```mermaid
flowchart LR
    subgraph S1["1. Extract & Cache"]
        direction TB
        PDFs["Datasheet PDFs"] --> Discover["discover.py (SHA-256)"]
        Discover --> Hit{"Raw cache hit?"}
        Hit -- "Miss" --> Pool["Subprocess pool (--workers, --timeout)"]
        Pool --> Stage["stage.py (atomic write)"]
        Hit -- "Hit" --> Cache["staging/raw (sha256_v2.json)"]
        Stage --> Cache
    end

    subgraph S2["2. Normalize & Validate"]
        direction TB
        Normalize["normalize/ (labels, units, rules)"] --> Validate["validate.py (validation_rules.yaml)"]
        Validate --> Reconcile{"Reconcile (100% PDFs)"}
    end

    subgraph S3["3. Export & Agent"]
        direction TB
        Export["export.py"] --> Xlsx["catalog.xlsx (Catalog, Sources, Audit)"]
        Export --> Reports["unmapped_labels.csv + run_report.md"]
        Xlsx --> Tools["demo/tools.py (lookup, compare, filter)"]
        Tools --> Agent["LLM Agent (phrasing only)"]
    end

    Cache --> Normalize
    Reconcile --> Export
```

- **Per-PDF isolation**: each cache miss runs in an isolated subprocess with a timeout (`--timeout`); failures or timeouts are recorded as `FAILED` in `Audit` so one bad PDF never stalls or aborts the batch.
- **Reconciliation invariant**: every discovered PDF must map to a unique `ProductRecord` (or `FAILED` in `Audit`), and `product_id` collisions fail the run with both filenames recorded.

---

## Catalog Format & Why I Chose It

[`output/catalog.xlsx`](output/catalog.xlsx) contains three sheets:

1. **`Catalog`** *(20 product rows × 67 columns)*: one wide row per product (module, developer kit, or partner carrier system) with numeric, filterable columns (`ai_tops_int8_base`, `ai_tops_int8_super`, `power_min_w`, `power_max_w`, `junction_max_c`, `ttp_max_c`, `memory_gb`, etc.) plus compact raw companion columns (`power_raw`, `ai_tops_raw`, `temp_op_raw`, `dimensions_raw`) for quick human skimming.
2. **`Sources`** *(466 provenance rows)*: long table recording one row per extracted or rule-derived value (`product_id`, `field`, `raw_label`, `raw_value`, `normalized_value`, `unit`, `datasheet_filename`, `page_number`, `extraction_method`, `confidence`). Unmapped attributes are preserved here as `extra_specs:<label>` (`confidence=review`).
3. **`Audit`** *(20 PDF rows)*: per-PDF SHA-256 hash, cache hit/miss, page count, mapped/unmapped counts, missing core fields, extraction warnings, and status (`OK`, `PARTIAL`, `NEEDS_REVIEW`, `FAILED`).

**Why this shape:**
- Sales reps can filter and compare SKUs in Excel immediately on `Catalog`, without 40+ sparse vendor-specific columns cluttering the sheet.
- The agent gets a single provenance table (`Sources`) to join for exact datasheet + page citations on every answer.
- Three distinct missing-value states prevent guessing: `"not in datasheet"` (searched and absent), blank (not applicable to that product family), and `NEEDS_REVIEW` (ambiguous or unstated spec such as missing TOPS sparse/dense basis).

---

## Design Tradeoffs

| Decision | Chosen Approach | Alternative | Why / Tradeoff |
| :--- | :--- | :--- | :--- |
| **Workbook shape** | Wide `Catalog` (1 row/product) + long `Sources` + `Audit` | Single 100+ col sheet or relational DB only | Wide `Catalog` is easy for Sales reps to filter in Excel; rare specs live in `Sources` (`extra_specs:<label>`) instead of sparse columns. |
| **Base vs. Super mode** | Separate columns (`ai_tops_int8_base`, `ai_tops_int8_super`, `power_super_max_w`) | One row per `(product, power_mode)` | Keeps 1 product = 1 row for side-by-side comparison; slightly harder for cross-mode SQL queries. |
| **Cache boundary** | Cache only raw `RawBundle` JSON in `staging/raw/<sha256>_v<version>.json` | Cache normalized `ProductRecord`s | Normalization, rules, and `alias_map.csv` always rerun from raw cache in ~2s without re-parsing PDFs, while bumping `EXTRACTOR_VERSION` invalidates stale extractions. |
| **Extraction engine** | Deterministic `pdfplumber` table parser (no OCR/LLM) | LLM extraction or OCR on every page | Zero hallucination risk, reproducible, MIT-licensed; assumes datasheets expose structured tables. |
| **Safety guardrails** | Enforced in code (`include_eol=False`, `"not in datasheet"`) + prompt | System prompt instructions alone | Prompt wording can drift; enforcing EOL filtering and missing-value refusals in `demo/tools.py` guarantees deterministic behavior. |
| **Missing values** | Distinguishes `"not in datasheet"` vs blank vs `NEEDS_REVIEW` | Backfilling or LLM guessing | Never invents specs; exposes uncertainty honestly on the Sales call (e.g., unstated TOPS sparse/dense basis). |

---

## Where Extraction Falls Short & Where an LLM Helps

- **What fell short on these 20 datasheets**:
  - **Table-only scope misses page-1 prose**: summary bullets are not parsed, so specs that appear only in prose stay blank (e.g., `nvidia-igx-orin-700` `"up to 125 W without dGPU"`, `nvidia-igx-t5000` and `nvidia-igx-thor-developer-kit-mini` `"2070 FP4 TFLOPS (sparse)"`).
  - **Unstated TOPS basis**: 13/20 products omit `sparse` vs. `dense` for INT8 TOPS and are flagged `NEEDS_REVIEW` rather than guessed.
  - **No OCR**: scanned or image-only PDFs are not extracted.
- **What breaks if datasheets arrive in a different layout**:
  - `ingest/extractors/structured.py` expects 3-column `Spec type | Attribute | Value` tables. Two-column `Attribute | Value` tables, multi-SKU side-by-side comparison matrices, nested headers, or free-form marketing sheets will emit row-drop warnings in `Audit` and downgrade to `PARTIAL` or `FAILED`.
- **Where an LLM would help (strictly *outside* `ingest/`)**:
  - **Offline onboarding assistant**: clustering `output/unmapped_labels.csv` from a new vendor and drafting candidate `config/alias_map.csv` rows for human approval before running the deterministic pipeline.
  - **Prose / non-standard table triage**: proposing candidate extractions from prose paragraphs (like `125 W without dGPU`) into a human-verified override file, keeping the PDF-to-Excel pipeline deterministic and auditable.
  - **Customer query phrasing**: `demo/tools.py` supplies exact numbers and citations; the LLM formats natural-language answers and follow-up questions.

---

## Catalog Review & What I Would Change

Reviewing the generated [`output/catalog.xlsx`](output/catalog.xlsx) across all 20 products highlighted several real-world findings and structural improvements:

- **Findings from the 20-datasheet catalog**:
  - **Status distribution is honest, not broken**: `2 OK`, `5 PARTIAL`, `13 NEEDS_REVIEW`, `0 FAILED` — the `NEEDS_REVIEW` rows reflect NVIDIA datasheets omitting sparse vs. dense basis, and `PARTIAL` reflects missing specs in the PDFs (e.g., `AI Blox MX1010-1` omits memory and TOPS).
  - **Thermal separation**: `Module Max TTP Temperature` (`ttp_max_c`) and `Module Max Junction Temperature` (`junction_max_c`) remain strictly separate (e.g., `Jetson AGX Thor T5000`: TTP `80 °C`, Tj `115 °C`).
  - **Dangling partner slug**: `Aetina AIB-MN33-S1` lists `Jetson Orin NX 8GB`, which has no module PDF in this 20-file batch, so the slug stays unresolved (`jetson-orin-nx-8gb`) rather than falsely linking to `nvidia-jetson-orin-nx-16gb`.
  - **High-frequency `extra_specs`**: `Compute Module Families` (20/20), `NVDLA Engines` (10/20), and `Max FP32 TFLOPS, Super mode` (4/20) remain in `Sources` (`extra_specs:*`) and `output/unmapped_labels.csv`.
- **What I would change structurally next**:
  1. **Add an extractor strategy registry (`ingest/extractors/`)**: route 3-column spec tables, 2-column key-value tables, and multi-SKU comparison matrices to layout-specific deterministic extractors so onboarding a new vendor doesn't require modifying `structured.py`.
  2. **Normalize power modes into a child sheet (`ProductModes`) at scale**: if products add 3+ power profiles (`15W`, `25W`, `MAXN`, `Super`), Base/Super column pairs won't scale cleanly; a child table keyed by `(product_id, mode)` keeps `Catalog` flat while supporting arbitrary modes.
  3. **Promote `Max FP32 TFLOPS, Super mode` and `NVDLA Engines`** to first-class `ProductRecord` columns if customer filtering requires them.

---

## Scaling & Concurrency Path

### 1. Ingestion Concurrency (PDF Batch Build)
- **Current behavior**: `ingest/runner.py` hashes files sequentially in `discover()`, checks `staging/raw/<sha256>_v<version>.json` for hits, runs cache misses in isolated OS subprocesses (`ThreadPoolExecutor(max_workers)` calling `subprocess.run(..., timeout=timeout_s)`), and keeps the coordinator as the **single writer** to `staging/raw/` (`os.replace`) and `output/catalog.xlsx`.
- **At 500+ PDFs (single machine)**:
  - Increase `--workers` to match CPU cores (PDF parsing is CPU-bound in `pdfminer.six`) and tune `--timeout` for larger multi-page datasheets.
  - Because each extraction runs in a dedicated subprocess with timeout and `EXTRACTOR_VERSION` cache keying, a hung or crashed PDF is isolated (`FAILED` / `TIMEOUT` in `Audit`) without stalling or breaking sibling files.
- **At 5,000+ PDFs (multi-node)**:
  - Replace the local worker pool + local `staging/raw/` with a distributed worker queue (e.g., Celery, Cloud Tasks, or AWS Batch) and object storage (`s3://bucket/raw/<sha256>_v<version>.json`) with unique temp keys before promotion.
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
- **Validation status**: 2 `OK`, 5 `PARTIAL`, 13 `NEEDS_REVIEW`.
- **Test suite**: 33 pass with PDFs; 21 pass and 12 skip without, covering 4 golden products (transcribed from datasheet text layer), resilience checks (reconciliation, `product_id` collision detection, subprocess per-file timeout, isolation, cache repair, versioned cache invalidation, dropped-row warnings, N/A overwrite guard, cross-field duplicate warnings, module thermal rule, `Sources.unit` provenance, AST no-AI import check), and unit parsers.
- **Demo**: deterministic catalog tool outputs live in [`demo/demo_queries.md`](demo/demo_queries.md) and [`demo/demo_pack.md`](demo/demo_pack.md), and live tool-calling transcripts (`demo/live_agent.py` bound to `demo/tools.py`, model `openai/gpt-oss-120b` via Groq, run `2026-12-24`) are committed in [`demo/transcripts/`](demo/transcripts/query_1.md) (requiring tool calls before answering).

---

## Repository Layout

```text
config/       alias_map.csv · ignore_labels.csv · validation_rules.yaml
ingest/       deterministic extraction, staging cache, normalization, validation, Excel export
tests/        hand-verified golden JSONs · resilience tests · unit tests
demo/         tools.py · run_queries.py · live_agent.py · demo_queries.md · demo_pack.md · agent_setup.md · transcripts/
output/       catalog.xlsx · unmapped_labels.csv · run_report.md
```

## License

Pipeline dependencies use permissive/MIT licenses: `pdfplumber` (MIT), `pydantic` (MIT), `xlsxwriter` (BSD-2-Clause), and `PyYAML` (MIT).
