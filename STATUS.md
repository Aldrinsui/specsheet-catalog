# Project Status

> Single writer: **Lead / Integrator**. Specialists report outcomes and blockers; Lead updates this file.

| Wave | Role | Task | State | Blockers |
| :--- | :--- | :--- | :--- | :--- |
| 1 | Lead / Integrator | Repo scaffold (`PLAN.md`, `STATUS.md`, `requirements.txt`, `pyproject.toml`, `.gitignore`, `ingest/__init__.py`, `ingest/__main__.py`) | done | None |
| 1 | Schema & Contracts | Publish `ingest/records.py` (Pydantic v2 contracts) | done | None |
| 1 | Schema & Contracts | Publish `config/alias_map.csv`, `config/ignore_labels.csv`, `config/validation_rules.yaml` | done | None |
| 2 | Pipeline | `ingest/discover.py`, `ingest/extractors/structured.py`, `ingest/stage.py` | done | None |
| 2 | Pipeline | `ingest/normalize/`, `ingest/validate.py` | done | None |
| 2 | Pipeline | `ingest/export.py`, `ingest/runner.py`, initial run producing `output/` | done | 20/20 products, 0 failed, reconciliation PASS |
| 3 | Lead + Schema + Pipeline | Real-data tuning (top unmapped labels, core NEEDS_REVIEW rows) | done | Remaining unmapped labels kept in Sources as extra_specs (by design); TOPS basis missing on most NVIDIA datasheets (reported, not guessed) |
| 4 | Tests & QA | Hand-verified golden JSONs + resilience tests (`tests/`) | todo | Needs 20 PDFs for hand verification |
| 4 | Demo & Docs | Catalog tools (`lookup_spec`, `compare`, `filter`), 5 demo queries, `demo/demo_pack.md`, `README.md` | todo | Blocked on frozen `output/catalog.xlsx` |
| 5 | Lead / Integrator | Mechanical no-AI/OCR grep, clean rerun, reconciliation check, final gate | todo | Blocked on Wave 4 |
