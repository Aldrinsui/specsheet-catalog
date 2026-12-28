# Rapidflare FDE Demo: Datasheet Catalog & Agent for NVIDIA Marketplace

[![CI](https://github.com/Aldrinsui/specsheet-catalog/actions/workflows/ci.yml/badge.svg)](https://github.com/Aldrinsui/specsheet-catalog/actions/workflows/ci.yml)

A deterministic PDF-to-Excel pipeline for 20 NVIDIA Jetson, IGX, and partner-system datasheets, plus a read-only catalog tool layer for a Sales-facing agent. Every extracted value is traced to its datasheet filename and page. Missing fields are shown as “not in datasheet” instead of being guessed. The `ingest/` package contains no LLM, AI, or OCR imports.

**Deliverables**

*   [Excel catalog](output/catalog.xlsx)
*   [Demo pack](demo/demo_pack.md)
*   [Five demo queries](demo/demo_queries.md)
*   [Agent system prompt](demo/agent_setup.md)
*   [Live agent transcripts](demo/transcripts/)

## Quickstart

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt pytest openpyxl

# Put the vendor PDFs in data/datasheets/ (git-ignored, not committed)
python -m ingest --input data/datasheets --out output/catalog.xlsx --workers 4 --timeout 30

# Run tests: 33 pass with the PDFs present; 21 pass and 12 skip without them
pytest

# Regenerate demo/demo_queries.md from the catalog tools
python -m demo.run_queries
```

## Pipeline architecture

```sql
Datasheet PDFs
   │
   ▼
discover.py (SHA-256 per file)
   │
   ▼
Raw cache hit?  ── yes ──▶ staging/raw/<sha256>_v<version>.json
   │ no                          │
   ▼                             │
Subprocess per PDF (--workers, --timeout)
   │                             │
   ▼                             │
stage.py (atomic write) ─────────┘
   │
   ▼
normalize/ (aliases, units, rules)  ── reruns on every build
   │
   ▼
validate.py (validation_rules.yaml) ─▶ OK / PARTIAL / NEEDS_REVIEW / FAILED
   │
   ▼
Reconcile: every PDF is a product or FAILED
   │
   ▼
export.py ─▶ catalog.xlsx (Catalog, Sources, Audit)
          ─▶ unmapped_labels.csv, run_report.md
   │
   ▼
demo/tools.py (lookup_spec, compare, filter)
   │
   ▼
LLM agent (writes the sentence; numbers and citations come from the tools)
```

*   **Per-PDF isolation.** Each cache miss runs in its own subprocess with a timeout. A failure or timeout is recorded as FAILED in the Audit sheet, so one bad PDF never stalls the batch.
*   **Reconciliation.** Every discovered PDF must map to exactly one product, or be recorded as FAILED. A `product_id` collision fails the run and names both filenames.

## Catalog format and why

`output/catalog.xlsx` has three sheets.

*   **Catalog** (20 product rows, 67 columns). One wide row per product: a module, developer kit, or partner carrier system. Numeric, filterable columns include `ai_tops_int8_base`, `ai_tops_int8_super`, `power_min_w`, `power_max_w`, `junction_max_c`, `ttp_max_c`, and `memory_gb`. Raw companion columns (`power_raw`, `ai_tops_raw`, `temp_op_raw`, `dimensions_raw`) make values easy to check by eye.
*   **Sources** (466 provenance rows). One row per extracted or rule-derived value, with `product_id`, `field`, `raw_label`, `raw_value`, `normalized_value`, `unit`, `datasheet_filename`, `page_number`, `extraction_method`, and `confidence`. Unmapped labels are kept here as `extra_specs:<label>`.
*   **Audit** (20 PDF rows). SHA-256, cache hit or miss, page count, mapped and unmapped counts, missing core fields, warnings, and status.

**Why this shape:**

*   Sales reps can filter and compare products in Excel on the Catalog sheet without dozens of sparse vendor-specific columns.
*   The agent joins one provenance table (Sources) to cite a datasheet and page for every answer.
*   Three missing-value states stop guessing: “not in datasheet” (searched for and absent), blank (not applicable to that product type), and NEEDS\_REVIEW (ambiguous or unstated, such as a TOPS basis that the datasheet doesn’t give).

## Design tradeoffs

| Decision | Chosen | Alternative | Why |
| --- | --- | --- | --- |
| Workbook shape | Wide Catalog (1 row per product), long Sources, Audit | One 100+ column sheet, or a database only | Easy to filter in Excel. Rare specs live in Sources instead of sparse columns. |
| Base vs Super mode | Separate columns (`ai_tops_int8_base`, `ai_tops_int8_super`, `power_super_max_w`) | One row per (product, power mode) | Keeps one product to one row for side-by-side comparison. Harder for cross-mode queries. |
| Cache boundary | Raw extraction only, in `staging/raw/<sha256>_v<version>.json` | Cache normalized records | Normalization, rules, and aliases rerun from the cache without re-parsing PDFs. Bumping the extractor version invalidates stale extractions. |
| Extraction | Deterministic pdfplumber table parser | LLM or OCR extraction | No hallucination risk, reproducible, MIT-licensed. Assumes the datasheets expose structured tables. |
| Guardrails | Enforced in code (`include_eol=False`, “not in datasheet”) plus the prompt | Prompt instructions only | Prompt wording can drift. Code guarantees the EOL filter and the refusals. |
| Missing values | “not in datasheet” / blank / NEEDS\_REVIEW | Backfill or LLM guesses | Never invents a spec, and shows uncertainty on the call. |

## Known limits

These are not handled, and each one is flagged rather than guessed.

1. Scanned or image-only PDFs. Not extracted. None of the 20 datasheets needs OCR.
2. Multi-SKU comparison matrices and non-standard layouts. The parser expects three-column Spec type | Attribute | Value tables. Other layouts produce dropped-row warnings in Audit and drop the product to PARTIAL or FAILED.
3. TOPS basis. 13 of 20 products don’t state sparse or dense for INT8 TOPS. They are flagged NEEDS_REVIEW.

## Where extraction falls short on these 20 datasheets

*   **Prose-only specs.** Values that appear only in the page-one summary are not parsed. Example: the IGX Orin 700’s “up to 125 W without dGPU”.
*   **Unstated TOPS basis.** Covered above.
*   **Partner compatibility.** The Aetina lists Jetson Orin NX 8GB, which has no datasheet in this batch, so the link stays unresolved (`jetson-orin-nx-8gb`) rather than being matched to the 16 GB module.

## Where an LLM would help (outside `ingest/`)

*   **Onboarding a new vendor.** An offline assistant clusters `output/unmapped_labels.csv` and drafts `config/alias_map.csv` rows for a person to approve before the deterministic pipeline runs.
*   **Prose and non-standard tables.** Proposes candidate values from prose (such as the 125 W figure) into a human-verified override file. The pipeline itself stays deterministic.
*   **Customer answers.** `demo/tools.py` supplies the numbers and citations. The LLM writes the sentence.

## Catalog review: findings and next changes

**Findings**

*   **Status is honest.** 2 OK, 5 PARTIAL, 13 NEEDS\_REVIEW, 0 FAILED. The NEEDS\_REVIEW rows come from the unstated TOPS basis. PARTIAL comes from missing specs, such as the AI Blox MX1010-1, which omits memory and TOPS.
*   **Thermal values stay separate.** `ttp_max_c` and `junction_max_c` are never merged. Example: Jetson AGX Thor T5000, TTP 80 °C and junction 115 °C.
*   **Frequently unmapped labels.** Compute Module Families (20 of 20 products), NVDLA Engines (10 of 20), and Max FP32 TFLOPS, Super mode (4 of 20) stay in Sources as `extra_specs:*` and in `output/unmapped_labels.csv`.

**What I would change next**

*   **Layout registry.** Put extractors in `ingest/extractors/` for 3-column spec tables, 2-column key-value tables, and multi-SKU matrices, so a new vendor layout doesn’t mean editing `structured.py`.
*   **Power modes.** If products gain three or more power profiles (for example 15 W, 25 W, MAXN, Super), move them to a child sheet keyed by (product\_id, mode). The Base and Super column pairs won’t scale past two.
*   **Promote fields to columns.** Move Max FP32 TFLOPS, Super mode, and NVDLA Engines into the main record if customers need to filter on them.

## Scaling and concurrency

**Ingestion**

*   **Today.** `ingest/runner.py` hashes files, checks the staging cache, runs cache misses in per-PDF subprocesses through a thread pool, and keeps a single writer for `staging/raw/` and the workbook.
*   **500+ PDFs on one machine.** Raise `--workers` to the CPU count (PDF parsing is CPU-bound) and tune `--timeout` for long datasheets. Hung or crashed files are isolated as FAILED or TIMEOUT in Audit.
*   **5,000+ PDFs.** Replace the local pool and staging folder with a distributed queue (for example Celery, Cloud Tasks, or AWS Batch) and object storage keyed by `<sha256>_v<version>`. Keep pdfplumber for vector tables. Add a separate OCR worker queue only for scanned vendor PDFs.

**Serving**

*   **Today.** `demo/tools.py` loads `output/catalog.xlsx` into memory with openpyxl. That works for one demo user, not for concurrent traffic.
*   **For concurrent users.** Keep the workbook as the Sales deliverable. Load Catalog and Sources into SQLite (WAL) or Postgres with indexes on `product_id`, `product_type`, `lifecycle_status`, and the numeric columns. Stateless API workers (for example FastAPI behind a load balancer) then serve lookup, compare, and filter calls without parsing `.xlsx` on each request.
*   **Atomic publishing.** Build the next snapshot in staging, check reconciliation and tests, then switch a version pointer so readers never see a half-written catalog.
*   **LLM traffic.** Rate-limit the model calls. Cache tool outputs keyed by (catalog version, tool, arguments).

## Results on the 20 datasheets

*   **Reconciliation:** 20 PDFs discovered, 20 products written, 0 failed. PASS.
*   **Status:** 2 OK, 5 PARTIAL, 13 NEEDS\_REVIEW.
*   **Tests:** 33 pass with the PDFs; 21 pass and 12 skip without. They cover four golden products (values checked against the datasheet text layer), reconciliation, collision detection, per-file timeout, cache repair and versioning, dropped-row and duplicate-field warnings, the N/A overwrite guard, the module thermal rule, Sources unit provenance, an AST check for AI imports, and unit parsers.
*   **Demo:** deterministic tool outputs are in [demo/demo\_queries.md](demo/demo_queries.md) and [demo/demo\_pack.md](demo/demo_pack.md). Live transcripts are in [demo/transcripts/](demo/transcripts/): `demo/live_agent.py` binds the model (openai/gpt-oss-120b via Groq, run 2026-12-24 to 2026-12-25) to `demo/tools.py`, and each answer requires tool calls first.

## Repository layout

```
config/    alias_map.csv · ignore_labels.csv · validation_rules.yaml
ingest/    extraction, staging cache, normalization, validation, Excel export
tests/     hand-checked golden JSON · resilience tests · unit tests
demo/      tools.py · run_queries.py · live_agent.py · demo_queries.md · demo_pack.md · agent_setup.md · transcripts/
output/    catalog.xlsx · unmapped_labels.csv · run_report.md
```

## License

Pipeline dependencies are permissively licensed: pdfplumber (MIT), pydantic (MIT), xlsxwriter (BSD-2-Clause), and PyYAML (MIT). PyMuPDF is not a dependency. It is AGPL-licensed and is noted only as a possible future speed-up.