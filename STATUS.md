# Project Status

> Single writer: **Lead / Integrator**. Specialists report outcomes and blockers; Lead updates this file.

| Wave | Role | Task | State | Blockers |
| :--- | :--- | :--- | :--- | :--- |
| 1 | Lead / Integrator | Repo scaffold (`PLAN.md`, `STATUS.md`, `requirements.txt`, `pyproject.toml`, `.gitignore`, `ingest/__init__.py`, `ingest/__main__.py`) | done | None |
| 1 | Schema & Contracts | Publish `ingest/records.py` (Pydantic v2 contracts) | done | None |
| 1 | Schema & Contracts | Publish `config/alias_map.csv`, `config/ignore_labels.csv`, `config/validation_rules.yaml` | done | None |
| 2 | Pipeline | `ingest/discover.py`, `ingest/extractors/structured.py`, `ingest/stage.py` | done | None (subprocess `--timeout`, dropped-row warnings, `EXTRACTOR_VERSION` cache key, case-insensitive `.pdf`) |
| 2 | Pipeline | `ingest/normalize/`, `ingest/validate.py` | done | None (dispatch handlers, N/A overwrite guard, M3 unit fixes, module thermal rule) |
| 2 | Pipeline | `ingest/export.py`, `ingest/runner.py`, initial run producing `output/` | done | 20/20 products, 0 failed, `product_id` collision check, cross-field overwrite warnings, atomic export, reconciliation PASS |
| 3 | Lead + Schema + Pipeline | Real-data tuning (top unmapped labels, core `NEEDS_REVIEW` rows, `Sources.unit` populated) | done | Remaining unmapped labels kept in `Sources` as `extra_specs` by design; TOPS basis missing on most NVIDIA datasheets (flagged `NEEDS_REVIEW`, not guessed) |
| 4 | Tests & QA | Hand-verified golden JSONs (visually checked against rendered PDF pages) + resilience tests (`tests/`) | done | 33/33 tests pass (21 pass, 12 PDF-dependent skip cleanly when PDFs are absent); GitHub Actions CI configured |
| 4 | Demo & Docs | Catalog tools (`lookup_spec`, `compare`, `filter`), 5 demo queries (`demo/demo_queries.md`), `demo/demo_pack.md`, `README.md` | done | Deterministic tools + live Gemini run against `output/catalog.xlsx` verified |
| 5 | Lead / Integrator | Mechanical no-AI/OCR check, clean rerun, reconciliation check, final gate | done | None |
