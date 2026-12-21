# Catalog Evaluation Report (`output/catalog.xlsx` vs Datasheets)

**Evaluated:** 2026-12-21  
**Catalog inspected:** `/Users/aldrinjerry/Downloads/rf-build/output/catalog.xlsx` (read via Python stdlib `zipfile` + `xml.etree.ElementTree`; sheets: `Catalog` 20 data rows × 67 cols, `Sources` 466 data rows × 10 cols, `Audit` 20 data rows × 13 cols)  
**Datasheets inspected:** `/Users/aldrinjerry/Downloads/Fde_Rapidflare/data/datasheets/*.pdf` (read via `pdfplumber` 0.11.9; all 14 sampled PDFs have 0 embedded images and 0 hyperlinks)  
**Contracts checked:** `config/alias_map.csv`, `config/validation_rules.yaml`, `PLAN.md`

---

## Sampling Method

Per `PLAN.md`, the 4 golden products are:
1. `nvidia-jetson-orin-nano-8gb` (module w/ Super mode)
2. `aetina-aib-mn33-s1` (active partner carrier system)
3. `neousys-nru-120s` (EOL partner carrier system)
4. `nvidia-jetson-orin-nano-super-developer-kit` (selected dev kit from the 3 `dev_kit` products; `../rf-test` has no golden JSONs authored yet)

From the remaining 16 products (sorted by `product_id`), 10 random products were drawn with `random.Random(42).sample(remaining, 10)`:
- `ai-blox-blox-mx1010-1`
- `nvidia-igx-orin-700`
- `nvidia-igx-t5000`
- `nvidia-igx-thor-developer-kit-mini`
- `nvidia-jetson-agx-orin-32gb`
- `nvidia-jetson-agx-xavier-32gb`
- `nvidia-jetson-t4000`
- `nvidia-jetson-tx2`
- `nvidia-jetson-xavier-nx-16gb`
- `vecow-eac-2100`

*(Not in sample — 6 products: `nvidia-jetson-agx-orin-64gb`, `nvidia-jetson-agx-orin-industrial`, `nvidia-jetson-agx-thor-t5000`, `nvidia-jetson-nano`, `nvidia-jetson-orin-nx-16gb`, `seeed-studio-recomputer-industrial-j2012`.)*

---

## Executive Summary

| Check | Result (14 Sampled Products) |
| :--- | :--- |
| Wrong scalar/table values contradicting PDF table | **0 / 241** mapped non-rule rows; **0 / 54** range & thermal assertions failed |
| Total PDF table data rows checked | **334** (`241` mapped + `79` in `extra_specs_json` + `14` silently dropped `Compute Platforms` rows) |
| Per-PDF reconciliation (`Catalog` vs `Audit`, all 20 PDFs) | **PASS** (`20` Catalog rows = `20` Audit rows, exact 1:1 `product_id` match) |
| Thermal separation (`ttp_max_c` vs `junction_max_c`) | **PASS** (0 conflations; `nvidia-jetson-t4000` keeps both `75` and `115` distinct) |
| No `memory_gb` vs `storage_gb` false flag | **PASS** (`neousys-nru-120s` correctly has `32` GB / `32` GB, `status=OK`) |
| Wrong / inconsistent foreign-key slug | **1 finding** (`aetina-aib-mn33-s1`: `compatible_modules = jetson-orin-nx-8gb`) |
| Missed canonical field mapping (in table, landed in `extra_specs_json`) | **1 core-adjacent field** (`aetina-aib-mn33-s1`: `poe_budget_w` blank despite `PoE Total Power Budget (W): 30 W`), plus Super-mode FP32 on 3 products |
| Silently dropped PDF table row | **14 / 14 products** (`Compute Platforms` missing from `Catalog`, `extra_specs_json`, and `Sources`) |
| Unsupported/misleading provenance or axis assumptions | **Rule provenance** on 10 NVIDIA products; **unlabeled `L×W×H` axis order** on 5 products; **collapsed/missing `Sources` rows**; **0 / 466 `Sources.unit` populated** |
| Validation-rule mismatch (valid PDF values not flagged) | **4 products** outside `config/validation_rules.yaml` `memory_type_allowlist` (`LPDDR5X`, `LPDDR4`) with no `validation_notes` |
| Prose-only specs not captured (coverage gaps, not wrong values) | **5+ products** (notably `nvidia-igx-orin-700`, `nvidia-igx-t5000`, `nvidia-igx-thor-developer-kit-mini`) |

Overall, **no numeric or string extraction value in the 14 sampled `Catalog` rows contradicts its source PDF table**, and no absent spec was fabricated into a wrong value. The defects below are slug consistency, dropped/unmapped fields, validation-rule drift, provenance fidelity, and table-only coverage gaps.

---

## Detailed Findings

### 1. Inconsistent / Dangling `compatible_modules` Slug (Medium)
- **`aetina-aib-mn33-s1`** (`Aetina_AIB_MN33_S1_datasheet.pdf`, p2 table: `Compatibility | Compute Modules | Jetson Orin NX 8GB`):
  - `Catalog.compatible_modules` is **`jetson-orin-nx-8gb`**.
  - Compare with `neousys-nru-120s`, which normalizes `Jetson AGX Xavier 32GB` to **`nvidia-jetson-agx-xavier-32gb`** (matching `Catalog.product_id`).
  - `jetson-orin-nx-8gb` both drops the `nvidia-` prefix convention and has **no matching `product_id`** anywhere in `Catalog` (the only Orin NX module in the 20 datasheets is `nvidia-jetson-orin-nx-16gb`). The hardware reference itself is **supported by the PDF** (not invented), but the slug format is inconsistent and cannot join cleanly.
- *Contrast (good behavior):* `vecow-eac-2100` leaves `compatible_modules` blank (`Audit.missing_core_fields = compatible_modules`) because its table lists only `Compute Module Families: Jetson Xavier NX` (with `Memory: 8 GB`), avoiding a false link to `nvidia-jetson-xavier-nx-16gb`.

### 2. Missed Canonical Mapping: `poe_budget_w` (Medium)
- **`aetina-aib-mn33-s1`** (`Aetina_AIB_MN33_S1_datasheet.pdf`, p1 table: `Power | PoE Total Power Budget (W) | 30 W`):
  - `Catalog.poe_budget_w` is **blank**.
  - The value was placed into `extra_specs_json["PoE Total Power Budget (W)"] = "30 W"` (`Sources.confidence = review`).
  - Cause: `config/alias_map.csv` maps `PoE Total Power Budget` (without `(W)`), missing the exact label `PoE Total Power Budget (W)`.
- *Schema gap (Low, golden products):* `Max FP32 TFLOPS, Super mode` has no canonical column in `ProductRecord`, so `2.1 TFLOPS` (`nvidia-jetson-orin-nano-8gb`, `nvidia-jetson-orin-nano-super-developer-kit`) and `2.4 TFLOPS` (`aetina-aib-mn33-s1`) land in `extra_specs_json` (`conf=review`).

### 3. Silently Dropped PDF Table Row: `Compute Platforms` (Medium)
- **All 14 sampled products** have a table row `Compatibility | Compute Platforms | NVIDIA Jetson` (or `NVIDIA IGX`).
- On every single product, this row is **absent from `Catalog`, `extra_specs_json`, and `Sources`**, and is not listed in `config/ignore_labels.csv`.
- Consequently, `Audit.raw_rows_count != mapped_fields_count + unmapped_labels_count` by exactly **1** on all 14 sampled rows (e.g., `nvidia-jetson-orin-nano-8gb`: `19 != 15 + 3`; `aetina-aib-mn33-s1`: `46 != 31 + 14`).

### 4. Unsupported / Misleading Provenance Claims & Axis Assumptions (Low–Medium)
- **Misleading `manufacturer` rule citation (10 sampled NVIDIA products):**
  - Affected: `nvidia-jetson-orin-nano-8gb`, `nvidia-jetson-orin-nano-super-developer-kit`, `nvidia-igx-orin-700`, `nvidia-igx-t5000`, `nvidia-igx-thor-developer-kit-mini`, `nvidia-jetson-agx-orin-32gb`, `nvidia-jetson-agx-xavier-32gb`, `nvidia-jetson-t4000`, `nvidia-jetson-tx2`, `nvidia-jetson-xavier-nx-16gb`.
  - None of these PDFs has a `Manufacturer` table row, and **none of their page-1 titles contains `"NVIDIA"`** (e.g., `Jetson Orin Nano 8GB`, `IGX T5000`, `Jetson TX2`). Yet `Sources` cites `raw_label='(rule)'`, `method='rule:title_names_nvidia'`, `raw_value=<title>`. The `NVIDIA` value **is** supported by the filename (`NVIDIA_*.pdf`) and the table row `Compute Platforms: NVIDIA Jetson` / `NVIDIA IGX`, so the `Catalog` value is correct, but the provenance rule name and `raw_value` do not substantiate it (compounded by `Compute Platforms` being dropped from `Sources`).
- **Unlabeled `Dimensions` axis order assumed as `L × W × H` (5 sampled products):**
  - `aetina-aib-mn33-s1` (`128 × 96.75 × 27.44 mm`), `neousys-nru-120s` (`173 × 230 × 66 mm`), `ai-blox-blox-mx1010-1` (`115 × 41 × 227.2 mm`), `nvidia-igx-thor-developer-kit-mini` (`243.19 × 112.4 × 56.88 mm`), `vecow-eac-2100` (`106.2 × 150 × 62 mm`).
  - None of the 5 PDFs specifies axis labels (`L × W × H` vs `W × D × H`). Notably, `ai-blox-blox-mx1010-1` assigns `height_mm = 227.2` (largest dimension) and `width_mm = 41` (smallest), while `neousys-nru-120s` and `vecow-eac-2100` have `width_mm > length_mm` (`230 > 173`, `150 > 106.2`). Numeric values match the source strings positionally and `dimensions_raw` preserves the original text, so this is an unsupported axis-label assumption rather than a transcription error.
- **Datasheet-level `form_factor` quirk faithfully copied (2 sampled dev kits):**
  - `nvidia-jetson-orin-nano-super-developer-kit`: `form_factor = '260-pin SO-DIMM (69.6x45mm)'`
  - `nvidia-igx-thor-developer-kit-mini`: `form_factor = '699-pin B2B (100x87mm)'`
  - Both match the PDF table rows verbatim (not extraction errors), though they describe the embedded **module** form factor rather than the developer kit enclosure (for `nvidia-igx-thor-developer-kit-mini`, enclosure size is in `dimensions_raw = '243.19 × 112.4 × 56.88 mm'`).

### 5. Validation-Rule Drift: `memory_type` Allowlist Not Enforced / Outdated (Low–Medium)
`config/validation_rules.yaml` defines `memory_type_allowlist: [LPDDR5, LPDDR4x, DDR4]`. Four sampled products have values matching their PDF tables verbatim that fall **outside** this allowlist, with **no warning** in `Catalog.validation_notes` or `Audit.warnings`:
- `nvidia-igx-t5000`: `LPDDR5X` (`validation_notes=''`, `extraction_status='PARTIAL'`)
- `nvidia-igx-thor-developer-kit-mini`: `LPDDR5X` (`validation_notes=''`, `extraction_status='PARTIAL'`)
- `nvidia-jetson-t4000`: `LPDDR5X` (`validation_notes='ai_tops_int8_base has no sparse/dense basis'`)
- `nvidia-jetson-tx2`: `LPDDR4` (`validation_notes=''`, `extraction_status='PARTIAL'`)

These values are **supported by the datasheets** (not wrong data), but the catalog's validation output does not match `config/validation_rules.yaml`.

### 6. `Sources` Sheet Provenance & `Catalog` Type Consistency Defects (Low)
- **Collapsed multi-field provenance (missing `Sources.field` rows):**
  - `power_min_w` and `power_max_w` have no `Sources` rows; both are collapsed under `field='power_raw'` (`norm='<min>..<max>'`) on **9** sampled products (`nvidia-jetson-orin-nano-8gb`, `nvidia-jetson-orin-nano-super-developer-kit`, `nvidia-igx-t5000`, `nvidia-igx-thor-developer-kit-mini`, `nvidia-jetson-agx-orin-32gb`, `nvidia-jetson-agx-xavier-32gb`, `nvidia-jetson-t4000`, `nvidia-jetson-tx2`, `nvidia-jetson-xavier-nx-16gb`).
  - `power_super_max_w` has no `Sources` row; bundled under `field='power_super_min_w'` on **3** sampled products (`nvidia-jetson-orin-nano-8gb`, `nvidia-jetson-orin-nano-super-developer-kit`, `nvidia-jetson-agx-orin-32gb`).
  - `power_input_v_max` has no `Sources` row; bundled under `field='power_input_v_min'` on **4** sampled products (`aetina-aib-mn33-s1`, `neousys-nru-120s`, `ai-blox-blox-mx1010-1`, `vecow-eac-2100`).
  - `length_mm`, `width_mm`, `height_mm` have no `Sources` rows; bundled under `field='dimensions_raw'` on **5** sampled products (`aetina-aib-mn33-s1`, `neousys-nru-120s`, `ai-blox-blox-mx1010-1`, `nvidia-igx-thor-developer-kit-mini`, `vecow-eac-2100`).
  - `product_name` has no `Sources` row on any of the 14 sampled products (all 14 match PDF page-1 line 1 verbatim).
- **`Sources.unit` is completely empty:** `0 / 466` rows across the entire `Sources` sheet populate `unit` (even for `W`, `V`, `GB`, `°C`, `g`, `mm`, `TOPS`, `TFLOPS`).
- **Boolean string vs `True` mismatch:** `hdmi` and `displayport` are stored as Excel string `'Yes'` (`t='s'`, sharedString index 75) in `Catalog` (5 cells across 4 sampled products: `aetina-aib-mn33-s1`, `neousys-nru-120s`, `ai-blox-blox-mx1010-1`, `vecow-eac-2100`), whereas `Sources.normalized_value` stores `'True'`.
- **`ai_tops_raw` omits mode/basis context:** e.g., `nvidia-jetson-orin-nano-8gb` stores `'40 TOPS'` (omitting Super mode `'67 TOPS'`), and `nvidia-jetson-agx-orin-32gb` stores `'200 TOPS'` (omitting `'sparse, Base'` and Super mode `'241 TOPS'`), though those values are captured in `ai_tops_int8_super` and `ai_tops_basis`.
- **`ai_tops_basis = 'unknown'` on non-INT8 products:** Default `'unknown'` appears on `ai-blox-blox-mx1010-1` and `nvidia-jetson-tx2` (no INT8 TOPS) and on `nvidia-igx-t5000` and `nvidia-igx-thor-developer-kit-mini` (FP4-only; prose specifies `(sparse)` for FP4, which has no dedicated basis column).
- **`temp_op_raw` blank on all 5 sampled products with `temp_op_min_c`/`temp_op_max_c`:** Expected given separate min/max rows in partner/dev-kit PDFs (`aetina-aib-mn33-s1`, `neousys-nru-120s`, `nvidia-jetson-orin-nano-super-developer-kit`, `ai-blox-blox-mx1010-1`, `vecow-eac-2100`).

### 7. Prose-Only Specs Not Captured (Table-Only Coverage Gaps, Not Wrong Values)
The extractor reads only structured PDF tables, leaving page-1 summary-prose facts blank in `Catalog`:
- **`nvidia-igx-orin-700`**: prose states `MicroATX` (`form_factor` blank), `dual 100Gb/s ConnectX-7` (`ethernet_max_speed` blank), `64GB LPDDR5 with ECC` (ECC omitted), `up to 125 W without dGPU` (`power_max_w` blank; flagged in `Audit.missing_core_fields`), `10-year lifecycle (until 2033)` (`lifecycle_status = Unknown`).
- **`nvidia-igx-t5000`**: prose states `P/N 900-23834-0080-000`, `2070 FP4 TFLOPS (sparse)` (basis dropped), `14-core Neoverse-V3AE`, `4x 25GbE` (`ethernet_ports`/`ethernet_max_speed` blank).
- **`nvidia-igx-thor-developer-kit-mini`**: prose states `built on the IGX T5000 module`, `2070 FP4 TFLOPS (sparse)` (basis dropped), `QSFP28 4x25GbE, 5GbE RJ45`, `Wi-Fi 6E` (`wifi_bt` blank), `safety MCU`.
- **`nvidia-jetson-tx2`**: prose states `1.33 TFLOPS FP16` (no FP16 schema column), `dual-Denver + 4-core Cortex-A57`.
- **`nvidia-jetson-orin-nano-super-developer-kit`**: prose states `$249`, `compatible with all Orin NX/Orin Nano modules`.
- **`nvidia-jetson-orin-nano-8gb` / `nvidia-jetson-agx-orin-32gb` / `nvidia-jetson-agx-xavier-32gb` / `nvidia-jetson-xavier-nx-16gb`**: CPU microarchitecture names (`Cortex-A78AE`, `Carmel`) appear only in prose.

*(Also note: `nvidia-jetson-orin-nano-8gb` prose omits sparse/dense basis too, so `ai_tops_basis = 'unknown'` and `NEEDS_REVIEW` are completely correct.)*

---

## Per-Product Verification Matrix (14 Sampled Products)

| Group | `product_id` | Pages | Table Rows (`mapped`/`extra`/`dropped`) | `Catalog` Status | Table Values Accurate? | Key Issues / Notes |
| :--- | :--- | :---: | :---: | :--- | :---: | :--- |
| Golden | `nvidia-jetson-orin-nano-8gb` | 1 | 19 (`15`/`3`/`1`) | `NEEDS_REVIEW` | Yes | `ai_tops_basis=unknown` correctly flagged (absent in PDF & prose); `Max FP32 TFLOPS, Super mode` in `extra_specs_json`; `Compute Platforms` dropped; `rule:title_names_nvidia` citation mismatch; collapsed range `Sources`. |
| Golden | `aetina-aib-mn33-s1` | 2 | 46 (`31`/`14`/`1`) | `NEEDS_REVIEW` | Yes | **`compatible_modules=jetson-orin-nx-8gb` inconsistent/dangling slug**; **`poe_budget_w` blank (30 W in `extra_specs_json`)**; `ai_tops_basis=unknown` correctly flagged; `Max FP32 TFLOPS, Super mode` in `extra_specs_json`; `Compute Platforms` dropped; unlabeled `Dimensions` axes; `hdmi='Yes'` vs `'True'`. |
| Golden | `neousys-nru-120s` | 2 | 52 (`32`/`19`/`1`) | `OK` | Yes | `lifecycle_status=EOL`, `ai_tops_basis=dense`, `memory_gb=32`/`storage_gb=32` (not falsely flagged), `compatible_modules=nvidia-jetson-agx-xavier-32gb` all exact. Minor: `Compute Platforms` dropped; unlabeled `Dimensions` axes; `displayport='Yes'` vs `'True'`; collapsed `power_input_v_max`/`dimensions`. |
| Golden | `nvidia-jetson-orin-nano-super-developer-kit` | 1 | 21 (`17`/`3`/`1`) | `NEEDS_REVIEW` | Yes | `ai_tops_basis=unknown` correctly flagged; `form_factor` copies module SO-DIMM string from PDF table; `Max FP32 TFLOPS, Super mode` in `extra_specs_json`; `Compute Platforms` dropped; `rule:title_names_nvidia` citation mismatch; prose price/module compatibility omitted. |
| Random | `ai-blox-blox-mx1010-1` | 2 | 34 (`21`/`12`/`1`) | `PARTIAL` | Yes | `compatible_modules` rightly blank (only family in PDF); `Compute Platforms` dropped; unlabeled `Dimensions` (`115×41×227.2 mm`); `hdmi='Yes'` vs `'True'`; `ai_tops_basis=unknown` default despite no INT8 TOPS. |
| Random | `nvidia-igx-orin-700` | 1 | 10 (`8`/`1`/`1`) | `NEEDS_REVIEW` | Yes | `missing_core_fields=power_max_w` (prose has `125 W without dGPU`); `MicroATX`, `dual 100Gb/s ConnectX-7`, `10-year lifecycle` only in prose; `Compute Platforms` dropped; `rule:title_names_nvidia` citation mismatch. |
| Random | `nvidia-igx-t5000` | 1 | 12 (`10`/`1`/`1`) | `PARTIAL` | Yes | **`memory_type=LPDDR5X` not flagged** vs allowlist; prose-only `sparse` (FP4), `4x 25GbE`, `P/N`; `Compute Platforms` dropped; `rule:title_names_nvidia` citation mismatch. |
| Random | `nvidia-igx-thor-developer-kit-mini` | 1 | 15 (`12`/`2`/`1`) | `PARTIAL` | Yes | **`memory_type=LPDDR5X` not flagged** vs allowlist; `form_factor` copies module B2B string from PDF table; prose-only `Wi-Fi 6E`, `QSFP28 4x25GbE`, `sparse` (FP4); `Compute Platforms` dropped; unlabeled `Dimensions` axes; `rule:title_names_nvidia` citation mismatch. |
| Random | `nvidia-jetson-agx-orin-32gb` | 1 | 19 (`16`/`2`/`1`) | `OK` | Yes | `ttp_max_c=80` kept separate from `junction_max_c` (blank); `ai_tops_basis=sparse` exact; `Compute Platforms` dropped; `rule:title_names_nvidia` citation mismatch; `ai_tops_raw` omits super/basis; collapsed range `Sources`. |
| Random | `nvidia-jetson-agx-xavier-32gb` | 1 | 16 (`13`/`2`/`1`) | `NEEDS_REVIEW` | Yes | `ttp_max_c=80` separate from `junction_max_c`; `ai_tops_basis=unknown` correctly flagged; `Compute Platforms` dropped; `rule:title_names_nvidia` citation mismatch. |
| Random | `nvidia-jetson-t4000` | 1 | 15 (`13`/`1`/`1`) | `NEEDS_REVIEW` | Yes | **`memory_type=LPDDR5X` not flagged** vs allowlist; both `ttp_max_c=75` and `junction_max_c=115` preserved separately; `Compute Platforms` dropped; `rule:title_names_nvidia` citation mismatch. |
| Random | `nvidia-jetson-tx2` | 1 | 16 (`13`/`2`/`1`) | `PARTIAL` | Yes | **`memory_type=LPDDR4` not flagged** vs allowlist; `lifecycle_status=EOL` and `ttp_max_c=80` exact; prose `1.33 TFLOPS FP16` has no column; `Compute Platforms` dropped; `rule:title_names_nvidia` citation mismatch. |
| Random | `nvidia-jetson-xavier-nx-16gb` | 1 | 16 (`13`/`2`/`1`) | `NEEDS_REVIEW` | Yes | `junction_max_c=90` separate from `ttp_max_c`; `ai_tops_basis=unknown` correctly flagged; `Compute Platforms` dropped; `rule:title_names_nvidia` citation mismatch. |
| Random | `vecow-eac-2100` | 2 | 43 (`27`/`15`/`1`) | `NEEDS_REVIEW` | Yes | `compatible_modules` rightly blank (only family in PDF, 8 GB vs 16 GB SKU in catalog); `Compute Platforms` dropped; unlabeled `Dimensions` axes (`106.2×150×62 mm`); `hdmi`/`displayport='Yes'` vs `'True'`. |

---

## Recommended Fixes (for Pipeline / Schema Owners — Not Applied)

1. Add `PoE Total Power Budget (W)` → `poe_budget_w` to `config/alias_map.csv` (fixes `aetina-aib-mn33-s1`).
2. Align `compatible_modules` slugging with `product_id` conventions (either prefix `nvidia-` consistently, e.g., `nvidia-jetson-orin-nx-8gb`, and mark external/absent SKUs explicitly in `validation_notes`).
3. Map or explicitly ignore `Compute Platforms` (and add it to `Sources` so `raw_rows_count == mapped + unmapped + ignored` reconciles cleanly).
4. Reconcile `config/validation_rules.yaml` `memory_type_allowlist` with `validate.py` (`LPDDR5X` and `LPDDR4` should either be added to the allowlist or flagged in `validation_notes`).
5. Fix `manufacturer` rule provenance to cite the actual evidence (filename and/or `Compute Platforms` row) instead of `rule:title_names_nvidia` with a title lacking `"NVIDIA"`.
6. Emit per-field `Sources` rows for split range/dimension fields (`power_min_w`, `power_max_w`, `power_super_max_w`, `power_input_v_max`, `length_mm`, `width_mm`, `height_mm`) and `product_name`, populate `Sources.unit`, and align `hdmi`/`displayport` representation (`'Yes'` vs `True`).
7. Decide whether to extract targeted prose-only fields (notably `nvidia-igx-orin-700` power `125 W`, `nvidia-igx-t5000` / `nvidia-igx-thor-developer-kit-mini` FP4 `(sparse)` basis and Wi-Fi 6E / Ethernet) or document them as known table-only gaps.
