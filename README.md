# Rapidflare FDE demo: datasheet catalog and agent for NVIDIA Marketplace

Deterministic PDF-to-Excel ingestion for 20 NVIDIA Jetson and partner-system datasheets,
plus a read-only catalog agent. **The ingestion pipeline contains no LLM, AI, or OCR calls.**

## Run it

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt pytest
# put the datasheet PDFs in data/datasheets/ (not committed; vendor copyrighted)
python -m ingest --input data/datasheets --out output/catalog.xlsx
pytest                      # golden + resilience + unit tests; PDF-dependent tests skip if PDFs are absent
python demo/run_queries.py  # regenerates demo/demo_queries.md from the catalog tools
```

## Workflow

```
 datasheet PDFs
      │
      ▼
 discover (SHA-256 each file)
      │
      ├── cache hit ──────────────┐
      │                           │
      ▼ cache miss                │
 pdfplumber table extraction      │
      │                           │
      ▼                           │
 staging/raw/<sha256>.json ◄──────┘   raw rows only; cached indefinitely
      │
      ▼
 normalize (alias_map.csv, units, rules)   reruns on every build
      │
      ▼
 validate (validation_rules.yaml) → OK / PARTIAL / NEEDS_REVIEW / FAILED
      │
      ▼
 output/catalog.xlsx   (Catalog · Sources · Audit)
 output/unmapped_labels.csv   output/run_report.md
      │
      ▼
 demo/tools.py   lookup_spec · compare · filter (EOL excluded by default)
      │
      ▼
 LLM agent (phrasing only; numbers and citations come from the tools)
```

Each PDF is isolated: a bad file is recorded as FAILED in the Audit sheet and the batch continues.
A run passes reconciliation when every PDF has an Audit row and every PDF is either a product or FAILED.

## Catalog format

- **Catalog**: one row per product (module, developer kit, or partner system). Numeric columns are
  filterable, for example `ai_tops_int8_base`, `power_min_w`, `power_max_w`, `junction_max_c`, `ttp_max_c`.
  Raw strings are kept only where they help a human skim: `power_raw`, `ai_tops_raw`, `temp_op_raw`, `dimensions_raw`.
- **Sources**: one row per extracted value, with `datasheet_filename`, `page_number`, `raw_label`, `raw_value`,
  `normalized_value`, `unit`, `extraction_method`, and `confidence`. Unmapped labels appear here as
  `extra_specs:<label>` so nothing is dropped.
- **Audit**: one row per PDF with status, page count, row counts, missing core fields, and warnings.

**Why this shape.** A wide Catalog sheet is easy for a Sales rep to filter. Provenance in a separate long
Sources sheet keeps Catalog readable and gives the agent one table to join. Rare attributes stay in Sources
instead of becoming near-empty columns.

**Base vs Super mode.** Super-mode values are separate columns (`ai_tops_int8_super`, `power_super_max_w`)
rather than one row per power mode. That keeps one product = one row, which is easier to scan. The
alternative, one row per product per power mode, is more faithful for queries that mix modes but doubles the
row count and makes comparisons harder to read.

**Three states for missing values.** `not in datasheet` means the value was searched for and not found. Blank
means the field does not apply to that product type. The agent is instructed to say "not in datasheet" rather
than estimate.

## Results on the 20 datasheets

- 20 products extracted, 0 failed, reconciliation PASS.
- Status: 2 OK, 5 PARTIAL, 13 NEEDS_REVIEW.
- 24 tests pass: 4 golden products, resilience (reconciliation, isolation, cache repair, provenance,
  no-AI import check), and parser unit tests.

## Known failure modes

These are things the pipeline cannot resolve on its own. Each is flagged rather than guessed.

1. **TOPS basis.** Most NVIDIA datasheets do not state sparse or dense for INT8 TOPS. Those products are
   NEEDS_REVIEW. Comparing TOPS across basis values is unsafe.
2. **Mislabeled units.** `Max FP4 AI Performance (TFLOPS)` is FP4 throughput. It is kept separate from INT8 TOPS.
3. **Thermal labels.** "Module Max TTP Temperature" is kept separate from junction temperature. TTP can be a
   thermal transfer plate reference, not silicon junction. The prospect should confirm the definition.
4. **Missing data.** AI Blox omits memory and AI TOPS, so those fields stay "not in datasheet". Some modules
   publish only junction and TTP limits, not an operating temperature range.
5. **Label variety.** A new vendor may use labels not in `alias_map.csv`. These go to `unmapped_labels.csv`
   ranked by frequency and are kept in Sources. Adding a row to the alias map fixes the mapping without a code change.
6. **Layout changes.** Extraction depends on the `Spec type | Attribute | Value` table layout. A different layout
   will produce fewer rows and a PARTIAL or FAILED status, and will show up in the run report.
7. **Partner compatibility.** Compatibility slugs are resolved to product IDs only when a product in the batch
   matches. Unmatched slugs stay as slugs.

## Not handled

- **Per-file timeout.** A hung PDF is not killed. The run waits for it. A subprocess-based timeout is the next fix.
- **OCR.** Scanned or image-only PDFs are not extracted. None of the 20 datasheets needs it.
- **Multi-SKU PDFs.** Each PDF is assumed to describe one product. The reconciliation rule supports more, but the
  extractor does not split a multi-product datasheet yet.
- **Price and availability.** Not in the datasheets, so not in the catalog.

## Scaling path

- **500+ PDFs:** the same design runs on one machine. Raise `--workers`. Normalization is fast because it reruns
  from the raw cache.
- **Speed:** PyMuPDF's text extraction is faster than pdfplumber's. Its table detector was slower on these
  vector-heavy datasheets, so pdfplumber handles tables here. PyMuPDF could serve as the fast first pass at larger scale.
- **Concurrent users:** the catalog is read-only, so it can be loaded once into memory or SQLite and served from
  stateless workers. LLM calls need rate limiting and caching. Publish new catalog versions atomically.

## License

The pipeline uses pdfplumber (MIT) and pydantic, xlsxwriter, and PyYAML (permissive). PyMuPDF is not a dependency.
It is AGPL-licensed, so it is noted here only as a possible future speed-up.

## Layout

```
config/       alias_map.csv · ignore_labels.csv · validation_rules.yaml
ingest/       pipeline (no AI or OCR imports; enforced by a test)
tests/        golden JSON (hand-transcribed from datasheet text) · resilience · unit tests
demo/         tools.py · run_queries.py · demo_queries.md · demo_pack.md · agent_setup.md
output/       catalog.xlsx · unmapped_labels.csv · run_report.md
```
