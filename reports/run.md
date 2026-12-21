# Pipeline & Test Run Report

- **Date:** 2026-12-21
- **Working repo:** `/Users/aldrinjerry/Downloads/rf-build` (branch `build`, commit `a02f375`)
- **Python / pytest:** `/Users/aldrinjerry/Downloads/Fde_Rapidflare/.venv/bin/python` (Python 3.12.2), `/Users/aldrinjerry/Downloads/Fde_Rapidflare/.venv/bin/pytest` (pytest 9.2.0)
- **Input:** `/Users/aldrinjerry/Downloads/Fde_Rapidflare/data/datasheets` (20 PDFs)
- **Output:** `/Users/aldrinjerry/Downloads/rf-build/output/catalog.xlsx` (also wrote `output/run_report.md` and `output/unmapped_labels.csv` alongside it)
- **Code/config/`STATUS.md` edits:** None

---

## 1. Exact Command Outputs & Errors

### `ingest`

Command (cwd `/Users/aldrinjerry/Downloads/rf-build`):
```bash
/Users/aldrinjerry/Downloads/Fde_Rapidflare/.venv/bin/python -m ingest \
  --input /Users/aldrinjerry/Downloads/Fde_Rapidflare/data/datasheets \
  --out /Users/aldrinjerry/Downloads/rf-build/output/catalog.xlsx
```

- **Exit code:** `0`
- **Exact output:**
```text
discovered=20 products=20 failed=0 reconciliation=PASS
```
- **Ingestion errors (`Audit.error_message`):** None (0 of 20 rows non-empty)
- **Ingestion warnings (`Audit.warnings`):** None (0 of 20 rows non-empty)

### `pytest` in `/Users/aldrinjerry/Downloads/rf-build`

Command (cwd `/Users/aldrinjerry/Downloads/rf-build`):
```bash
/Users/aldrinjerry/Downloads/Fde_Rapidflare/.venv/bin/pytest
```

- **Exit code:** `5` (pytest exit code for no tests collected)
- **Exact output:**
```text
============================= test session starts ==============================
platform darwin -- Python 3.12.2, pytest-9.2.0, pluggy-1.7.0
rootdir: /Users/aldrinjerry/Downloads/rf-build
configfile: pyproject.toml
collecting ... 
collected 0 items                                                              

=============================== warnings summary ===============================
../Fde_Rapidflare/.venv/lib/python3.12/site-packages/_pytest/config/__init__.py:1810
  /Users/aldrinjerry/Downloads/Fde_Rapidflare/.venv/lib/python3.12/site-packages/_pytest/config/__init__.py:1810: PytestConfigWarning: No files were found in testpaths; consider removing or adjusting your testpaths configuration. Searching recursively from the current directory instead.
    self.args, self.args_source = self._decide_args(

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
============================== 1 warning in 0.01s ==============================
```

### `/Users/aldrinjerry/Downloads/rf-test` Check

- Branch/commit: `8038cc8 (HEAD -> tests, review, main) Wave 1: scaffold and contracts`
- Contents: `PLAN.md`, `STATUS.md`, `pyproject.toml`, `requirements.txt`, `config/` (`alias_map.csv`, `ignore_labels.csv`, `validation_rules.yaml`), `ingest/` (`__init__.py`, `__main__.py`, `records.py`)
- **Result:** No `tests/` directory and no test files exist in either `/Users/aldrinjerry/Downloads/rf-build` or `/Users/aldrinjerry/Downloads/rf-test` (`pyproject.toml` sets `testpaths = ["tests"]`).

---

## 2. Audit Counts (`catalog.xlsx` → `Audit` sheet)

### Summary

| Metric | Count |
|---|---:|
| PDFs discovered (`Audit` rows) | 20 |
| Total pages (`page_count` sum) | 25 |
| Products written (`Catalog` rows) | 20 |
| Reconciliation | `PASS` |
| `status = OK` | 2 |
| `status = NEEDS_REVIEW` | 13 |
| `status = PARTIAL` | 5 |
| `status = FAILED` | 0 |
| `cache_hit = No` (fresh extractions) | 20 |
| `cache_hit = Yes` | 0 |
| `extraction_method = structured_table` | 20 |
| `warnings` non-empty | 0 |
| `error_message` non-empty | 0 |

### Row & Field Accounting

| Metric | Count | Notes |
|---|---:|---|
| `Audit.raw_rows_count` sum | 466 | Total raw rows extracted across 20 PDFs |
| `Audit.mapped_fields_count` sum | 339 | Mapped to canonical fields (`Sources`, `confidence=high`, `structured_table`) |
| `Audit.unmapped_labels_count` sum | 107 | Preserved as `extra_specs:*` (`Sources`, `confidence=review`, `structured_table`) |
| Ignored raw rows | 20 | `466 - 339 - 107`; skipped via `labels.is_ignored(...)` |
| `Sources` sheet total rows | 466 | `446` `structured_table` + `15` `rule:title_names_nvidia` + `5` `rule:manufacturer_row_implies_partner_system` |
| `Sources.confidence = high` | 359 | `339` mapped + `20` rule-derived |
| `Sources.confidence = review` | 107 | All `107` unmapped `extra_specs:*` rows |

### `missing_core_fields` Counts (7 of 20 PDFs)

| Missing Core Field | PDF Count |
|---|---:|
| `ai_tops_int8_base` | 4 |
| `compatible_modules` | 2 |
| `power_max_w` | 1 |
| *(none)* | 13 |

### `Catalog.validation_notes` (13 of 20 Products)

All 13 `NEEDS_REVIEW` products carry the same note:
- `ai_tops_int8_base has no sparse/dense basis` (13 products: `Aetina_AIB_MN33_S1_datasheet.pdf`, `NVIDIA_IGX_Orin_700_datasheet.pdf`, `NVIDIA_Jetson_AGX_Orin_64GB_datasheet.pdf`, `NVIDIA_Jetson_AGX_Orin_Industrial_datasheet.pdf`, `NVIDIA_Jetson_AGX_Thor_T5000_datasheet.pdf`, `NVIDIA_Jetson_AGX_Xavier_32GB_datasheet.pdf`, `NVIDIA_Jetson_Orin_NX_16GB_datasheet.pdf`, `NVIDIA_Jetson_Orin_Nano_8GB_datasheet.pdf`, `NVIDIA_Jetson_Orin_Nano_Super_Developer_Kit_datasheet.pdf`, `NVIDIA_Jetson_T4000_datasheet.pdf`, `NVIDIA_Jetson_Xavier_NX_16GB_datasheet.pdf`, `Seeed_Studio_reComputer_Industrial_J2012_datasheet.pdf`, `Vecow_EAC_2100_datasheet.pdf`)

### Per-PDF Audit Table

| Datasheet | Pages | Status | Raw Rows | Mapped | Unmapped | Missing Core Fields | Warnings / Error |
|---|---:|---|---:|---:|---:|---|---|
| `AI_Blox_Blox_MX1010_1_datasheet.pdf` | 2 | PARTIAL | 34 | 21 | 12 | `compatible_modules` | - |
| `Aetina_AIB_MN33_S1_datasheet.pdf` | 2 | NEEDS_REVIEW | 46 | 31 | 14 | - | - |
| `NVIDIA_IGX_Orin_700_datasheet.pdf` | 1 | NEEDS_REVIEW | 10 | 8 | 1 | `power_max_w` | - |
| `NVIDIA_IGX_T5000_datasheet.pdf` | 1 | PARTIAL | 12 | 10 | 1 | `ai_tops_int8_base` | - |
| `NVIDIA_IGX_Thor_Developer_Kit_Mini_datasheet.pdf` | 1 | PARTIAL | 15 | 12 | 2 | `ai_tops_int8_base` | - |
| `NVIDIA_Jetson_AGX_Orin_32GB_datasheet.pdf` | 1 | OK | 19 | 16 | 2 | - | - |
| `NVIDIA_Jetson_AGX_Orin_64GB_datasheet.pdf` | 1 | NEEDS_REVIEW | 16 | 13 | 2 | - | - |
| `NVIDIA_Jetson_AGX_Orin_Industrial_datasheet.pdf` | 1 | NEEDS_REVIEW | 16 | 13 | 2 | - | - |
| `NVIDIA_Jetson_AGX_Thor_T5000_datasheet.pdf` | 1 | NEEDS_REVIEW | 15 | 13 | 1 | - | - |
| `NVIDIA_Jetson_AGX_Xavier_32GB_datasheet.pdf` | 1 | NEEDS_REVIEW | 16 | 13 | 2 | - | - |
| `NVIDIA_Jetson_Nano_datasheet.pdf` | 1 | PARTIAL | 14 | 11 | 2 | `ai_tops_int8_base` | - |
| `NVIDIA_Jetson_Orin_NX_16GB_datasheet.pdf` | 1 | NEEDS_REVIEW | 20 | 16 | 3 | - | - |
| `NVIDIA_Jetson_Orin_Nano_8GB_datasheet.pdf` | 1 | NEEDS_REVIEW | 19 | 15 | 3 | - | - |
| `NVIDIA_Jetson_Orin_Nano_Super_Developer_Kit_datasheet.pdf` | 1 | NEEDS_REVIEW | 21 | 17 | 3 | - | - |
| `NVIDIA_Jetson_T4000_datasheet.pdf` | 1 | NEEDS_REVIEW | 15 | 13 | 1 | - | - |
| `NVIDIA_Jetson_TX2_datasheet.pdf` | 1 | PARTIAL | 16 | 13 | 2 | `ai_tops_int8_base` | - |
| `NVIDIA_Jetson_Xavier_NX_16GB_datasheet.pdf` | 1 | NEEDS_REVIEW | 16 | 13 | 2 | - | - |
| `Neousys_NRU_120S_datasheet.pdf` | 2 | OK | 52 | 32 | 19 | - | - |
| `Seeed_Studio_reComputer_Industrial_J2012_datasheet.pdf` | 2 | NEEDS_REVIEW | 51 | 32 | 18 | - | - |
| `Vecow_EAC_2100_datasheet.pdf` | 2 | NEEDS_REVIEW | 43 | 27 | 15 | `compatible_modules` | - |

---

## 3. Unmapped Labels (`output/unmapped_labels.csv`: 25 unique, 107 occurrences)

### Top 15 (matching `output/run_report.md`)

| Rank | Raw Label | Occurrences | Products | Sample Value | Sample PDF (Page) |
|---:|---|---:|---:|---|---|
| 1 | `Compute Module Families` | 20 | 20 | `Jetson Nano` | `AI_Blox_Blox_MX1010_1_datasheet.pdf` (p2) |
| 2 | `NVDLA Engines` | 10 | 10 | `2` | `NVIDIA_Jetson_AGX_Orin_32GB_datasheet.pdf` (p1) |
| 3 | `CAN Bus` | 5 | 5 | `Yes` | `AI_Blox_Blox_MX1010_1_datasheet.pdf` (p1) |
| 4 | `M.2 Slot` | 5 | 5 | `Yes` | `AI_Blox_Blox_MX1010_1_datasheet.pdf` (p1) |
| 5 | `Partner Programs` | 5 | 5 | `NVIDIA Jetson Partner Network` | `AI_Blox_Blox_MX1010_1_datasheet.pdf` (p1) |
| 6 | `PoE` | 5 | 5 | `Yes` | `AI_Blox_Blox_MX1010_1_datasheet.pdf` (p1) |
| 7 | `SIM Slot` | 5 | 5 | `Yes` | `AI_Blox_Blox_MX1010_1_datasheet.pdf` (p1) |
| 8 | `Shock Rating` | 5 | 5 | `EN 60068-2-6/EN 60068-2-27` | `AI_Blox_Blox_MX1010_1_datasheet.pdf` (p1) |
| 9 | `Vibration Rating` | 5 | 5 | `EN 60068-2-6/EN 60068-2-27` | `AI_Blox_Blox_MX1010_1_datasheet.pdf` (p1) |
| 10 | `Digital IO` | 4 | 4 | `Yes` | `AI_Blox_Blox_MX1010_1_datasheet.pdf` (p1) |
| 11 | `M.2 Slots (Key / Size)` | 4 | 4 | `B-key 3052, E-key 2230, M-key 2242` | `Aetina_AIB_MN33_S1_datasheet.pdf` (p1) |
| 12 | `Marketplace Listings` | 4 | 4 | `NVIDIA Jetson Marketplace` | `AI_Blox_Blox_MX1010_1_datasheet.pdf` (p1) |
| 13 | `Max FP32 TFLOPS, Super mode` | 4 | 4 | `2.4 TFLOPS` | `Aetina_AIB_MN33_S1_datasheet.pdf` (p2) |
| 14 | `Operating Temp Condition` | 4 | 4 | `Depends on power mode` | `Aetina_AIB_MN33_S1_datasheet.pdf` (p1) |
| 15 | `Serial COM` | 4 | 4 | `Yes` | `Aetina_AIB_MN33_S1_datasheet.pdf` (p1) |

### Remaining 10 Unmapped Labels

| Rank | Raw Label | Occurrences | Products | Sample Value | Sample PDF (Page) |
|---:|---|---:|---:|---|---|
| 16 | `Mounting Type` | 3 | 3 | `Wall mount` | `Neousys_NRU_120S_datasheet.pdf` (p2) |
| 17 | `mPCIe` | 3 | 3 | `Yes` | `AI_Blox_Blox_MX1010_1_datasheet.pdf` (p1) |
| 18 | `Digital Input Channels` | 2 | 2 | `3` | `Neousys_NRU_120S_datasheet.pdf` (p1) |
| 19 | `Digital Output Channels` | 2 | 2 | `4` | `Neousys_NRU_120S_datasheet.pdf` (p1) |
| 20 | `PCIe Max Generation` | 2 | 2 | `3` | `Neousys_NRU_120S_datasheet.pdf` (p1) |
| 21 | `SD/TF Card` | 2 | 2 | `Yes` | `AI_Blox_Blox_MX1010_1_datasheet.pdf` (p1) |
| 22 | `2.5" Drive Bays` | 1 | 1 | `2` | `Neousys_NRU_120S_datasheet.pdf` (p1) |
| 23 | `Application Domains` | 1 | 1 | `railway` | `Vecow_EAC_2100_datasheet.pdf` (p2) |
| 24 | `PoE Total Power Budget (W)` | 1 | 1 | `30 W` | `Aetina_AIB_MN33_S1_datasheet.pdf` (p1) |
| 25 | `SFP/QSFP Ports` | 1 | 1 | `1` | `NVIDIA_IGX_Thor_Developer_Kit_Mini_datasheet.pdf` (p1) |

---

## 4. Workspace Side-Effects Note

- Running `ingest` in `/Users/aldrinjerry/Downloads/rf-build` updated the tracked output artifacts `output/catalog.xlsx` (32,265 → 32,271 bytes) and `output/run_report.md` (1-line diff: `Cache hits: 20 | fresh extractions: 0` → `Cache hits: 0 | fresh extractions: 20`). `output/unmapped_labels.csv` was unchanged.
- No code, config, or `STATUS.md` files were modified in any repository.
