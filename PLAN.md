# Execution Plan: Rapidflare FDE Pre-Sales Demo (NVIDIA Marketplace)

## Objective
Build a deterministic Python ingestion pipeline (PDFs in -> Excel catalog out, zero LLM/AI calls inside `ingest/`), a tool-based AI agent demo over the generated catalog, hand-verified golden tests, and Sales/reviewer documentation for NVIDIA Marketplace's 20 Jetson & partner system datasheets.

## Hard Constraints
1. **Zero AI/OCR in `ingest/`**: Only `pdfplumber`, `pydantic`, `xlsxwriter`, `pyyaml`, and Python stdlib. Mechanically verified in Wave 5 by grep for `anthropic`, `openai`, `google.generativeai`, `langchain`, `llama_index`, `ocr`, and `tesseract` under `ingest/`.
2. **No invented specs**: Values absent from a datasheet must be reported as `"not in datasheet"` (or `N/A` / `Not Found` / `Blank` by explicit family rule).
3. **Thermal separation**: `"Module Max TTP Temperature"` is a Thermal Transfer Plate reference (`ttp_max_c`), kept strictly separate from silicon junction temperature (`junction_max_c`). Never merge them.
4. **Memory validation**: Do **not** validate `memory_gb` against `storage_gb`. Validate `memory_type` against the allowlist (`LPDDR5`, `LPDDR4x`, `DDR4`).
5. **Raw-only SHA-256 cache**: Cache only raw `RawRow` extractions in `staging/raw/<sha256>.json` (atomic write: temp file + rename). Normalization always reruns from cache on every execution.
6. **EOL guardrail**: Flag EOL products (e.g., Neousys NRU-120S) with `lifecycle_status = EOL`. Enforce `include_eol=False` by default in `filter()` tool code, plus reinforce in the agent system prompt.
7. **Per-PDF reconciliation invariant**: Every discovered PDF must map either to one or more `ProductRecord` rows or to a `FAILED` entry in `Audit` (zero silent drops). Supports future multi-SKU PDFs without breaking count checks.
8. **Hand-verified golden fixtures**: Golden expected JSONs must be hand-checked directly against the PDFs—never bootstrapped solely from pipeline output. PDFs remain git-ignored; tests skip cleanly with a clear message if PDFs are absent.
9. **Scope discipline**: Working slice first. No `camelot`, no empty stubs, no multi-SKU extractor unless a real PDF requires it.

## Team & Exclusive File Ownership (5 Roles)
| Role | Exclusive Ownership | Responsibilities |
| :--- | :--- | :--- |
| **Lead / Integrator** | `PLAN.md`, `STATUS.md`, `requirements.txt`, `pyproject.toml`, `.gitignore`, `ingest/__init__.py`, `ingest/__main__.py` | Repo scaffold, single writer for `STATUS.md`, integration run on all 20 PDFs, mechanical no-AI grep gate |
| **Schema & Contracts** | `ingest/records.py`, `config/` (`alias_map.csv`, `ignore_labels.csv`, `validation_rules.yaml`) | Pydantic v2 models, alias/ignore maps, validation rules. Frozen before Wave 2 |
| **Pipeline (Extract + Normalize + Export)** | `ingest/discover.py`, `ingest/extractors/structured.py`, `ingest/stage.py`, `ingest/normalize/`, `ingest/validate.py`, `ingest/export.py`, `ingest/runner.py`, `output/` | SHA-256 discovery, atomic raw staging, `pdfplumber` extraction, normalization, `unmapped_labels.csv`, validation, `catalog.xlsx` (`Catalog`, `Sources`, `Audit`), `run_report.md`, per-PDF reconciliation |
| **Tests & QA** | `tests/` | Stratified golden set (Orin Nano 8GB w/ Super mode, Aetina AIB-MN33-S1, Neousys NRU-120S EOL, 1 dev kit), resilience checks, clean skip when PDFs absent |
| **Demo & Docs** | `demo/`, `README.md` | Read-only tools (`lookup_spec`, `compare`, `filter(include_eol=False)`), system prompt, 5 demo queries (`demo/demo_queries.md`), `demo/demo_pack.md`, `README.md` |

## Execution Waves
- **Wave 1 — Scaffold & Contracts (Current):** Lead scaffolds repo files; Schema & Contracts publishes `ingest/records.py` and `config/*`. Gate: imports & YAML/CSV validation pass.
- **Wave 2 — Build & First Run:** Pipeline Agent builds `ingest/` end-to-end and runs `python -m ingest --input data/datasheets --out output/catalog.xlsx`.
- **Wave 3 — Real-Data Tuning (Fixed 20-min Timebox):** Fix the **top 15 unmapped labels** from `output/unmapped_labels.csv` and any `NEEDS_REVIEW` rows affecting **core fields** (identity, compute, memory, power, thermal). Document everything else as known gaps in `README.md`. Re-run to freeze `output/catalog.xlsx`.
- **Wave 4 — Parallel Finish:** Tests & QA writes hand-verified golden JSONs + resilience tests; Demo & Docs implements the 3 tools, runs the 5 demo queries against frozen `output/catalog.xlsx`, and completes `demo/demo_pack.md` and `README.md`.
- **Wave 5 — Final Gate (Lead):**
  1. Mechanical grep check confirming zero AI/OCR imports in `ingest/`.
  2. Clean rerun of `python -m ingest --input data/datasheets --out output/catalog.xlsx`.
  3. Per-PDF reconciliation check (`Audit` covers 100% of discovered PDFs; each PDF maps to ≥1 product or `FAILED`).
  4. `pytest` passes (or skips PDF-dependent golden tests cleanly when PDFs are absent).
  5. Verify all 5 demo queries cite `Sources` and refusal returns `"not in datasheet."`
