# Review Findings: `main..build` vs `PLAN.md` Hard Constraints

- **Diff reviewed:** `git diff main..build` in `/Users/aldrinjerry/Downloads/rf-review` (commits `8104599`, `a02f375`; 19 files, 848 insertions / 94 deletions).
- **Inspected tree:** `/Users/aldrinjerry/Downloads/rf-build` (code, config, `output/catalog.xlsx`, `output/run_report.md`, `output/unmapped_labels.csv`, and `staging/raw/`).
- **Cross-checked against:** 20 datasheet PDFs under `/Users/aldrinjerry/Downloads/Fde_Rapidflare/data/datasheets/` (read-only).
- **Note:** No code, config, or `STATUS.md` files were modified. Working tree in `/Users/aldrinjerry/Downloads/rf-build` has unstaged edits to `output/catalog.xlsx` and `output/run_report.md` (`Cache hits: 0` locally vs `Cache hits: 20` on committed `build:output/run_report.md`).

---

## Executive Summary (4 Focus Areas & Hard Constraints)

| Area / Constraint | Status | Summary |
| :--- | :--- | :--- |
| **LLM / AI / OCR imports in `ingest/`** (Constraint #1) | **PASS** | Zero matches for `anthropic`, `openai`, `google.generativeai`, `langchain`, `llama_index`, `ocr`, `tesseract`, `camelot`. AST import scan confirms only Python stdlib + `pdfplumber`, `pydantic`, `xlsxwriter`, `yaml`. |
| **TTP / junction merges** (Constraint #3) | **PASS (with gap)** | `ttp_max_c` and `junction_max_c` are kept strictly separate in `config/alias_map.csv`, `ingest/normalize/fields.py`, and `output/catalog.xlsx` (e.g., `nvidia-jetson-agx-thor-t5000`: TTP `80`, Tj `115`; `nvidia-jetson-t4000`: TTP `75`, Tj `115`). However, `thermal_rules` in `config/validation_rules.yaml` is never enforced by `ingest/validate.py` (see M2). |
| **No invented specs** (Constraint #2) | **PASS (Low note)** | Absent values are left `None` rather than guessed; `NVIDIA_Jetson_Nano` / `TX2` `tensor_cores=0` matches PDFs. Blank Excel cells have no documented family rule (see L1). |
| **Memory validation** (Constraint #4) | **Drift** | No `memory_gb` vs `storage_gb` check exists (good). However, `config/validation_rules.yaml` widens `memory_type_allowlist` with `LPDDR5X` and `LPDDR4` beyond `PLAN.md` (see M1). |
| **Raw-only SHA-256 cache** (Constraint #5) | **Issues** | Stores raw `RawRow` JSON only and uses `os.replace`, but lacks extractor/schema versioning, `bundle.sha256` verification, fresh-filename handling, unique temp files, and safe `OSError` handling (see H1, M6). |
| **EOL guardrail** (Constraint #6) | **Partial (Wave 4 pending)** | `neousys-nru-120s` is marked `EOL` via `eol_policy.known_eol_product_ids` (and the PDF itself states `EOL`). `demo/` `include_eol=False` is Wave 4. Override emits no `Sources` provenance row (see H6). |
| **Per-PDF reconciliation** (Constraint #7) | **Issues** | Passes on the current 20/20 PDFs (0 failed), but collision checks, `structured.py` row/column filtering, hard worker crashes, and `unmapped` mutation on failed normalization have silent-drop / integrity gaps (see H2, H3, M4, M5). |
| **Golden fixtures & gitignored PDFs** (Constraint #8) | **PASS (Wave 4 pending)** | No `.pdf` or `staging/` files are tracked on `build`; both are in `.gitignore`. `tests/` is Wave 4. |
| **Scope discipline** (Constraint #9) | **PASS** | No `camelot`, no multi-SKU extractor, no empty code stubs (only empty package `__init__.py` files). |

---

## Findings (Ranked by Severity)

### High

#### H1 — Cache staleness: missing extractor/schema version, unchecked `sha256`, and stale cached `datasheet_filename` / `product_id`
- **Area:** Cache staleness (Constraint #5) / Silent corruption
- **Locations:**
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/stage.py:13-20` (`RawBundle`)
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/stage.py:35-43` (`read_raw`)
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/runner.py:38-43`, `130-136`, `156`, `161-164`
- **Details:**
  1. `RawBundle` stores no `extractor_version` or schema version, and `run_pipeline()` has no invalidation or `--no-cache` option. Any change to `extract_pdf()` (e.g., table settings, header logic, title extraction) silently reuses stale `staging/raw/<sha256>.json` files indefinitely.
  2. `read_raw(staging_dir, sha)` never verifies `bundle.sha256 == sha`.
  3. On a cache hit, `_build()` uses `bundle.datasheet_filename` (`runner.py:38, 42`) instead of the discovered `p.name`, while `AuditRecord` uses `p.name` (`runner.py:156`). If a PDF is renamed or copied with identical bytes, `Catalog`/`Sources` report the **old** filename and `product_id`, diverging from `Audit`. If both the original and copy are in `input_dir`, two `ProductRecord` rows receive the exact same `product_id` while reconciliation still reports `PASS`.
- **Evidence:** Committed `build:output/run_report.md:4` shows `Cache hits: 20 | fresh extractions: 0`, confirming cached bundles are reused as-is.

#### H2 — Reconciliation check ignores `product_id` collisions and filename/hash coverage; `next(...)` cross-contaminates `extraction_status`
- **Area:** Silent data drops / Per-PDF reconciliation (Constraint #7)
- **Locations:**
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/runner.py:32-34` (`_product_id`)
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/runner.py:179-182` (`reconciliation`)
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/runner.py:192-193`
- **Details:**
  - `_product_id()` normalizes both `_` and `-` to `-` and uses `.replace("_datasheet", "")` (not `.removesuffix`). Distinct filenames such as `a_b.pdf` and `a-b.pdf` (or duplicate-content PDFs hitting H1) collide on the same `product_id`.
  - `ok_products = len(products) + failed == len(pdfs)` checks only aggregate counts — it does not verify `product_id` uniqueness, or that `Audit` covers the exact set of discovered filenames and SHA-256 hashes (`ok_audit = len(audits) == len(pdfs)` is tautological from the loop).
  - Line 193 runs `next(a.status for a in audits if prod.product_id in a.product_ids)`, so a colliding second product silently inherits the first product's `extraction_status` (and the loop is redundant for unique IDs because line 111 already assigned `product.extraction_status`).

#### H3 — `extract_pdf()` silently drops short rows, blank-label rows, and columns beyond index 2
- **Area:** Silent data drops (Constraint #7)
- **Locations:**
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/extractors/structured.py:25-29`
- **Details:**
  - Lines 25-26: `if not cells or len(cells) < 3: continue` silently discards 2-column tables (e.g., `Attribute | Value`) or malformed rows with zero warning or counter in `Audit`.
  - Line 27: `section, label, value = (_clean(c) for c in cells[:3])` silently drops any 4th+ columns (e.g., units, footnotes, or multi-SKU columns).
  - Lines 28-29: `if section == HEADER_TOKEN or not label: continue` silently drops continuation rows whose label cell is empty when `pdfplumber` splits a wrapped cell across rows, and compares `section == "Spec type"` case-sensitively.
- **Current-data impact:** All 20 current PDFs use 3-column tables, and only the repeated `"Spec type"` header row per page was skipped (0 real rows dropped today). Future or partner-variant PDFs will drop rows/columns silently.

#### H4 — Unparsed values in `apply_field()` silently overwrite earlier valid values with `None`
- **Area:** Silent data drops
- **Locations:**
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/normalize/fields.py:49-62` (`INT_FIELDS`, `FLOAT_FIELDS`)
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/normalize/fields.py:86-97` (`storage_gb`, `memory_bw_gbps`, `hdmi`, `displayport`)
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/normalize/fields.py:98-101` (`dimensions_raw`)
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/normalize/fields.py:105-108` (`weight_g`)
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/runner.py:74-82`, `108-110`
- **Details:**
  - Only `memory_gb` guards `if v is None: return None` (`fields.py:55-56`). For all other `INT_FIELDS`, `FLOAT_FIELDS`, `storage_gb`, `memory_bw_gbps`, `hdmi`, `displayport`, and `weight_g`, `_set(record, canonical, v)` executes even when `v is None`.
  - When a second row for the same canonical field fails to parse (e.g., `"N/A"` or `"See footnote"`), it erases the earlier valid value **and** returns `None`, so `runner.py:74-79` never emits the `"duplicate field ... overwrote earlier value"` warning. Furthermore, `runner.py:108-110` only escalates `OK -> PARTIAL` on `parse_failures`, not `NEEDS_REVIEW`.
  - `dimensions_raw` (`fields.py:100`) likewise overwrites `record["dimensions_raw"]` even when `dims is None`.
- **Verified repro:** `apply_field({"ethernet_ports": 4}, "ethernet_ports", "N/A")` returns `None` and mutates dict to `{"ethernet_ports": None}`; `apply_field({"storage_gb": 128.0}, "storage_gb", "N/A")` mutates dict to `{"storage_gb": None}`.

#### H5 — Cross-field overwrite between `power_raw`/`power_max_w` (and `temp_op_raw`/`temp_op_{min,max}_c`) bypasses duplicate warnings
- **Area:** Silent data drops / Silent overwrite
- **Locations:**
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/normalize/fields.py:23-28`, `43-47`
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/runner.py:80-82`
- **Details:**
  - `power_raw` writes `record["power_max_w"] = rng[1]` unconditionally; `temp_op_raw` writes both `temp_op_min_c` and `temp_op_max_c`. If a PDF contains both `Power Envelope` (`power_raw`) and `Max Power Consumption` / `TDP` (`power_max_w`), whichever row appears last silently overwrites `power_max_w`.
  - Because `assigned` tracks `entry.canonical_field` (`"power_raw"` vs `"power_max_w"`), `runner.py:80-81` does **not** emit a duplicate-field warning.
- **Verified repro:** Applying `power_max_w="60 W"` then `power_raw="15–40 W"` silently replaces `power_max_w` with `40.0` while leaving `power_raw="15–40 W"`.

#### H6 — Duplicate unmapped labels silently overwrite in `extra_specs_json`; `eol_ids` override emits no `Sources` provenance
- **Area:** Silent data drops / Provenance & EOL guardrail (Constraint #6)
- **Locations:**
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/runner.py:64`
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/runner.py:101-102`
- **Details:**
  - Line 64 (`extra[row.raw_label] = row.raw_value`) silently discards earlier values when the same unmapped label appears more than once in a PDF, with no warning in `Audit.warnings`. (The earlier row remains in `Sources`, but disappears from `Catalog.extra_specs_json`.)
  - Lines 101-102 (`if pid in eol_ids: rec["lifecycle_status"] = "EOL"`) silently overwrite any PDF-derived `lifecycle_status` without appending a `ValueRecord` (`rule:eol_policy`) or warning — unlike the two rules directly above (`runner.py:88-100`). Currently masked because `Neousys_NRU_120S_datasheet.pdf` also reports `EOL`.

#### H7 — `output/run_report.md` drops all `validation_notes`, hiding why 13/20 products are `NEEDS_REVIEW`
- **Area:** Silent data drops (QA reporting)
- **Locations:**
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/export.py:70`
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/runner.py:172-176`
- **Details:** `write_run_report()` populates the `notes` column solely from `a.warnings` and `a.error_message`, never from `product.validation_notes` (which `AuditRecord` never receives).
- **Evidence:** On committed `build:output/run_report.md`, all **13** `NEEDS_REVIEW` rows (and all 20 rows total) show `-` in `notes`, even though `output/catalog.xlsx` `Catalog.validation_notes` contains `"ai_tops_int8_base has no sparse/dense basis"` on all 13.

---

### Medium

#### M1 — `config/validation_rules.yaml` widens `memory_type_allowlist` beyond `PLAN.md` Constraint #4
- **Area:** Hard Constraint #4 / Frozen `config/` ownership
- **Locations:**
  - `/Users/aldrinjerry/Downloads/rf-build/config/validation_rules.yaml:4-9`
  - `/Users/aldrinjerry/Downloads/rf-build/PLAN.md:10`, `21`
- **Details:** `PLAN.md` Constraint #4 specifies the allowlist `(LPDDR5, LPDDR4x, DDR4)` and freezes `config/` before Wave 2. The `build` diff adds `LPDDR5X` (line 6) and `LPDDR4` (line 7) without updating `PLAN.md`.
- **Real-data context:** Verified against the PDFs that 4 datasheets genuinely list `LPDDR5X` (`IGX T5000`, `IGX Thor Developer Kit Mini`, `Jetson AGX Thor T5000`, `Jetson T4000`) and 2 list `LPDDR4` (`Jetson Nano`, `Jetson TX2`). Reconcile `PLAN.md` and `validation_rules.yaml` explicitly rather than allowing silent drift.

#### M2 — `thermal_rules` in `config/validation_rules.yaml` are never enforced by `ingest/validate.py`
- **Area:** Thermal separation (Constraint #3) / Dead validation config
- **Locations:**
  - `/Users/aldrinjerry/Downloads/rf-build/config/validation_rules.yaml:48-51`
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/validate.py:14-57`
- **Details:** Neither `thermal_rules.never_merge_ttp_and_junction: true` nor `thermal_rules.require_junction_gte_temp_op_max_on_modules: true` is read anywhere in `ingest/`. No module currently has both `junction_max_c` and `temp_op_max_c` populated (and TTP/junction are not merged anywhere in code or output), so this does not fail on current data, but the rule is silently inactive.

#### M3 — Silent unit, sign, ambiguity, and single-value parsing bugs in `units.py` and `fields.py`
- **Area:** Silent data corruption / drops
- **Locations:**
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/normalize/units.py:7`, `20-22`, `25-30`, `33-39`, `42-44`, `47-51`, `54-58`, `61-67`
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/normalize/fields.py:38-42`, `57-58`, `66-82`
- **Details (all verified directly against module functions):**
  - `RANGE_RE` (`units.py:7`) omits Unicode minus `−` (`U+2212`) and `~` (e.g., `Seeed` prose uses `-20~60C`): `parse_range("−25–60 °C")` silently drops the minus sign and returns `(25.0, 60.0)`.
  - `parse_storage_gb` (`units.py:54-58`) and `memory_gb` (`fields.py:57-58`) convert only `TB` -> `GB`; `"512 MB"` silently becomes `512.0` GB (1024× too large).
  - `parse_weight_g` (`units.py:47-51`) converts only `kg` -> `g`; `"2.2 lb"` silently becomes `2.2` g.
  - `first_int` (`units.py:20-22`) silently truncates floats via `int(v)` and extracts the *first* number (`"USB 3.0 (2 ports)"` -> `3`).
  - `parse_dimensions` (`units.py:42-44`) grabs any 3 numbers regardless of separator or unit (`"115 x 41 mm (weight 700 g)"` -> `(115.0, 41.0, 700.0)`).
  - `parse_basis` (`units.py:61-67`) checks `"sparse"` before `"dense"` without ambiguity/negation handling (`"not sparse (dense)"` and `"dense / sparse"` both return `"sparse"`).
  - `parse_bool` (`units.py:33-39`) requires exact whole-string matches (`"Yes (HDMI 2.0)"` -> `None`, dropped).
  - Range-routed fields (`power_raw`, `power_super_min_w`, `power_input_v_min`, `temp_op_raw` at `fields.py:38-42`) drop single non-range values (`"30 W"`, `"19 V"` -> `None`).
  - `product_type` / `lifecycle_status` / `ai_tops_basis` (`fields.py:66-82`) return `"unknown"` / `"Unknown"` instead of `None` on unrecognized text, so unrecognized values overwrite earlier valid values, skip `parse_failures` / warnings, and land in `Sources` with `Confidence.HIGH`.

#### M4 — Unhandled `ProcessPoolExecutor` crashes abort the batch without `FAILED` `AuditRecord`s
- **Area:** Per-PDF isolation (Constraint #7)
- **Locations:**
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/runner.py:138-149`
- **Details:** `_extract_worker` catches `Exception`, but `list(pool.map(_extract_worker, ...))` does not catch worker crashes (`BrokenProcessPool` from segfault/OOM) or invalid `max_workers <= 0` (`ValueError`), which would terminate the pipeline before writing `Audit` or outputs.

#### M5 — `unmapped` dict is mutated before `ProductRecord(...)` validation can fail
- **Area:** Silent report pollution on `FAILED` PDFs
- **Locations:**
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/runner.py:65-69`, `106`, `162-169`
- **Details:** If `_build()` raises `ValidationError` or `ValueError` (e.g., `temp_op_min_c >= temp_op_max_c`), the PDF is correctly recorded as `FAILED` in `Audit`, but unmapped labels collected before the exception remain in the shared `unmapped` dict, polluting `output/unmapped_labels.csv` and `output/run_report.md`.

#### M6 — Cache write/read hygiene: fixed `.json.tmp` path, no `fsync`, and silent `OSError` deletion
- **Area:** Cache staleness / Atomicity (Constraint #5)
- **Locations:**
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/stage.py:27-32` (`write_raw`)
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/stage.py:41-42` (`read_raw`)
- **Details:**
  - `write_raw()` writes to a fixed filename `target.with_suffix(".json.tmp")` without `fsync` before `os.replace()`. Safe under the current single-writer parent loop (`runner.py:148`), but unsafe if two pipeline runs ever share `staging_dir`.
  - `read_raw()` catches `OSError` alongside `ValidationError`/`ValueError` and unlinks the cache file silently without logging a warning or incrementing an audit counter (transient permission errors would trigger silent deletion).

#### M7 — Rule-based fills assign `Confidence.HIGH` using overly broad heuristics
- **Area:** Silent misclassification
- **Locations:**
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/runner.py:88-100`
- **Details:**
  - Lines 88-94 infer `product_type = "carrier_system"` whenever a `manufacturer` row exists and `product_type` is absent/`"unknown"` — this would misclassify an NVIDIA module/dev-kit PDF that has a `Manufacturer` row and an unrecognized `Device Type`.
  - Lines 95-100 infer `manufacturer = "NVIDIA"` if `"JETSON"` or `"IGX"` appears anywhere in `bundle.title.upper()` — this would misattribute a partner system mentioning `"Jetson"` in its title if its `Manufacturer` row is missing or unparsed.

#### M8 — `discover()` is non-recursive and case-sensitive (`*.pdf`)
- **Area:** Silent data drops (Constraint #7)
- **Locations:**
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/discover.py:9`
- **Details:** `input_dir.glob("*.pdf")` silently skips PDFs inside subdirectories and files ending in `.PDF` on case-sensitive filesystems, with no discovery warning or `Audit` entry.

#### M9 — `compatible_modules` provenance mismatch between `Catalog` and `Sources` (and `Compute Module Families` unmapped)
- **Area:** Provenance consistency / Data completeness
- **Locations:**
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/runner.py:185-191`
  - `/Users/aldrinjerry/Downloads/rf-build/config/alias_map.csv:9`, `97`
  - `/Users/aldrinjerry/Downloads/rf-build/output/unmapped_labels.csv:2`
- **Details:**
  - `runner.py:185-191` resolves `prod.compatible_modules` slugs (e.g., to `nvidia-jetson-agx-xavier-32gb` / `nvidia-jetson-xavier-nx-16gb`) **after** `ValueRecord` creation, so `Sources.normalized_value` keeps raw text (`"Jetson AGX Xavier 32GB"`) while `Catalog` stores resolved/slugified IDs (`aetina-aib-mn33-s1` stays `"jetson-orin-nx-8gb"`, which has no matching module in the 20-PDF set).
  - `Compute Module Families` is the #1 unmapped label (20/20 PDFs); `alias_map.csv:9` maps only singular `Compute Module Family` -> `product_line`. As a result, `ai-blox-blox-mx1010-1` and `vecow-eac-2100` report `missing_core_fields = compatible_modules` (do not blindly alias family -> `compatible_modules` without confirming semantics, since family is coarser than SKU).

---

### Low

#### L1 — Absent values exported as blank `""` with no documented family rule
- **Area:** Constraint #2
- **Locations:** `/Users/aldrinjerry/Downloads/rf-build/ingest/export.py:23`
- **Details:** Constraint #2 allows `"Blank"` by explicit family rule; keeping numeric Excel columns empty (`""`) preserves spreadsheet typing, but no family rule documenting blank = `"not in datasheet"` is present in `config/` or `Catalog`.

#### L2 — `config/alias_map.csv` `unit` column is empty across all 97 mappings
- **Area:** Provenance completeness
- **Locations:** `/Users/aldrinjerry/Downloads/rf-build/config/alias_map.csv:1-98`
- **Details:** The diff changed header `notes` -> `unit,note`, but every `unit` cell is blank (`,,`). Verified `0/466` `Sources` rows in `output/catalog.xlsx` have a non-empty `unit`.

#### L3 — Dead code, unused imports, ignored-row accounting gap, and CRLF churn
- **Locations:**
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/normalize/fields.py:15`, `19`, `83-85`, `90-93` — `memory_type` is in `TEXT_FIELDS` and `memory_bw_gbps` is in `FLOAT_FIELDS`, making the `elif` branches at lines 83-85 (`.strip()`) and 90-93 unreachable dead code.
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/runner.py:6`, `83`, `192-193`, `197` — unused `defaultdict` import; `mapped_fields_count` counts mapped *rows* rather than distinct fields; redundant `extraction_status` reassignment loop at lines 192-193; no-op dict comprehension copy at line 197.
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/stage.py:4` — unused `json` import.
  - `/Users/aldrinjerry/Downloads/rf-build/config/ignore_labels.csv:10` & `/Users/aldrinjerry/Downloads/rf-build/ingest/runner.py:53-54`, `174` — ignored rows (`Compute Platforms`, 1 per PDF across all 20 PDFs) are counted in `raw_rows_count` with no `ignored_count` field in `Audit`, so `raw_rows_count != mapped_fields_count + unmapped_labels_count` on every row.
  - `/Users/aldrinjerry/Downloads/rf-build/config/alias_map.csv` and `config/ignore_labels.csv` were converted from LF to CRLF line endings.

#### L4 — Minor robustness gaps in `structured.py`, `labels.py`, and `export.py`
- **Locations:**
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/extractors/structured.py:20` — `pdf.pages[0]` raises `IndexError` on a 0-page PDF (caught and marked `FAILED` by `_extract_worker`).
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/normalize/labels.py:21-25`, `29-35` — `lookup()` and `is_ignored()` are case-sensitive exact matches, and `load_label_map()` silently overwrites duplicate `raw_label` rows (0 duplicates currently).
  - `/Users/aldrinjerry/Downloads/rf-build/ingest/export.py:28-41`, `72-75` — `write_workbook()` / `write_unmapped()` / `write_run_report()` write directly rather than atomically; Markdown table cells in `run_report.md` do not escape `|`.

#### L5 — Non-table page-1 prose specs are outside `structured.py` scope (known gap)
- **Locations:** `/Users/aldrinjerry/Downloads/rf-build/ingest/extractors/structured.py:23`
- **Details:** Table-only extraction misses specs that appear only in page-1 prose on at least 3 PDFs:
  - `NVIDIA_IGX_Orin_700_datasheet.pdf`: `"up to 125 W without dGPU"` (`power_max_w` is blank / listed as missing core field).
  - `NVIDIA_IGX_T5000_datasheet.pdf` and `NVIDIA_IGX_Thor_Developer_Kit_Mini_datasheet.pdf`: `"2070 FP4 TFLOPS (sparse)"` (FP4 sparsity basis absent from table).
  - Correct not to guess them; document as known gaps so consumers do not assume those facts are absent from the source PDFs.

---

## Clean Checks (No Bug Found)
- **No LLM / AI / OCR / `camelot` in `ingest/`** (Constraint #1): verified by grep and full AST import listing.
- **`tensor_cores: ge=0` change** (`ingest/records.py:101`): valid real-data fix — `NVIDIA_Jetson_Nano_datasheet.pdf` and `NVIDIA_Jetson_TX2_datasheet.pdf` both explicitly report `Tensor Cores = 0`.
- **TTP vs junction separation in data** (Constraint #3): verified all 20 rows in `output/catalog.xlsx`; `ttp_max_c` and `junction_max_c` are never merged.
- **PDFs and `staging/` untracked** (Constraint #8): `git ls-tree -r --name-only build` contains zero `.pdf` files and nothing under `staging/`.
