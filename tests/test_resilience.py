"""Pipeline guarantees: reconciliation, isolation, cache repair, provenance, and the no-AI rule."""
import ast
import shutil
from pathlib import Path

from ingest.runner import run_pipeline
from tests.conftest import CONFIG, DATA, needs_pdfs

ROOT = Path(__file__).resolve().parents[1]
BANNED = ("anthropic", "openai", "google.generativeai", "langchain", "llama_index", "tesseract", "ocr", "transformers", "torch")


@needs_pdfs
def test_reconciliation_every_pdf_accounted_for(built_catalog):
    assert built_catalog["code"] == 0
    assert len(built_catalog["audit"]) == len(list(DATA.glob("*.pdf")))
    products = {r["product_id"] for r in built_catalog["catalog"]}
    failed = sum(1 for a in built_catalog["audit"] if a["status"] == "FAILED")
    assert len(products) + failed == len(built_catalog["audit"])


@needs_pdfs
def test_every_product_has_source_rows(built_catalog):
    products = {r["product_id"] for r in built_catalog["catalog"]}
    sourced = {r["product_id"] for r in built_catalog["sources"]}
    assert products - sourced == set()


@needs_pdfs
def test_ttp_never_merges_with_junction(built_catalog):
    row = next(r for r in built_catalog["catalog"] if r["product_id"] == "nvidia-jetson-agx-thor-t5000")
    assert row["junction_max_c"] == 115
    assert row["ttp_max_c"] == 80
    ttp_src = [s for s in built_catalog["sources"] if s["product_id"] == "nvidia-jetson-agx-thor-t5000"
               and s["field"] == "ttp_max_c"]
    assert ttp_src and "TTP" in ttp_src[0]["raw_label"]


@needs_pdfs
def test_bad_pdf_is_isolated_and_batch_completes(tmp_path):
    inp = tmp_path / "in"
    inp.mkdir()
    shutil.copy(DATA / "NVIDIA_Jetson_Orin_Nano_8GB_datasheet.pdf", inp)
    (inp / "corrupt_datasheet.pdf").write_bytes(b"%PDF-1.4 truncated garbage")
    code = run_pipeline(inp, tmp_path / "out" / "catalog.xlsx", tmp_path / "staging", CONFIG, max_workers=2)
    assert code == 0
    from openpyxl import load_workbook
    ws = load_workbook(tmp_path / "out" / "catalog.xlsx", read_only=True)["Audit"]
    rows = {r[0]: r for r in ws.iter_rows(min_row=2, values_only=True)}
    assert rows["corrupt_datasheet.pdf"][0] is not None
    status_col = list(ws.iter_rows(min_row=1, max_row=1, values_only=True))[0].index("status")
    assert rows["corrupt_datasheet.pdf"][status_col] == "FAILED"
    assert rows["NVIDIA_Jetson_Orin_Nano_8GB_datasheet.pdf"][status_col] != "FAILED"


@needs_pdfs
def test_corrupt_cache_is_deleted_and_reextracted(tmp_path):
    inp = tmp_path / "in"
    inp.mkdir()
    shutil.copy(DATA / "NVIDIA_Jetson_Orin_Nano_8GB_datasheet.pdf", inp)
    staging = tmp_path / "staging"
    run_pipeline(inp, tmp_path / "out" / "a.xlsx", staging, CONFIG, max_workers=1)
    cache_file = next(staging.glob("*.json"))
    cache_file.write_text("{not json", encoding="utf-8")
    run_pipeline(inp, tmp_path / "out" / "b.xlsx", staging, CONFIG, max_workers=1)
    assert "Cache hits: 0" in (tmp_path / "out" / "run_report.md").read_text(encoding="utf-8")
    assert cache_file.read_text(encoding="utf-8").startswith("{")  # re-written, valid again


def test_no_ai_or_ocr_imports_in_ingest():
    offenders = []
    for py in (ROOT / "ingest").rglob("*.py"):
        tree = ast.parse(py.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            for n in names:
                if any(b in n.lower() for b in BANNED):
                    offenders.append(f"{py.relative_to(ROOT)}: {n}")
    assert offenders == []


def test_unparsed_value_never_overwrites_valid_field():
    from ingest.normalize.fields import apply_field

    record: dict = {}
    assert apply_field(record, "ethernet_ports", "4") == "4"
    assert apply_field(record, "ethernet_ports", "N/A") is None
    assert record["ethernet_ports"] == 4

    assert apply_field(record, "storage_gb", "128 GB") == "128.0"
    assert apply_field(record, "storage_gb", "N/A") is None
    assert record["storage_gb"] == 128.0

    assert apply_field(record, "weight_g", "164 g") == "164.0"
    assert apply_field(record, "weight_g", "TBD") is None
    assert record["weight_g"] == 164.0

    assert apply_field(record, "dimensions_raw", "128 x 96.75 x 27.44 mm") == "128.0x96.75x27.44"
    assert apply_field(record, "dimensions_raw", "N/A") is None
    assert record["dimensions_raw"] == "128 x 96.75 x 27.44 mm"
    assert record["length_mm"] == 128.0


def test_cache_extractor_version_invalidates_stale_bundle(tmp_path):
    from ingest.records import RawRow
    from ingest.stage import RawBundle, read_raw, write_raw

    bundle = RawBundle(
        datasheet_filename="sample.pdf",
        sha256="abc123",
        extractor_version="1",
        page_count=1,
        title="Sample",
        rows=[RawRow(datasheet_filename="sample.pdf", page_number=1, raw_label="Memory", raw_value="8 GB")],
    )
    write_raw(tmp_path, bundle)
    assert read_raw(tmp_path, "abc123", extractor_version="1") is not None
    assert read_raw(tmp_path, "abc123", extractor_version="2") is None


@needs_pdfs
def test_sources_unit_populated_from_alias_map(built_catalog):
    by_field = {
        s["field"]: s["unit"]
        for s in built_catalog["sources"]
        if s["product_id"] == "aetina-aib-mn33-s1" and s["confidence"] == "high"
    }
    assert by_field.get("memory_gb") == "GB"
    assert by_field.get("power_max_w") == "W"
    assert by_field.get("poe_budget_w") == "W"
    assert by_field.get("temp_op_max_c") == "°C"
    assert by_field.get("weight_g") == "g"


@needs_pdfs
def test_product_id_collision_fails_run_and_records_both_filenames(tmp_path):
    inp = tmp_path / "in"
    inp.mkdir()
    src = DATA / "NVIDIA_Jetson_Orin_Nano_8GB_datasheet.pdf"
    shutil.copy(src, inp / "a_b.pdf")
    shutil.copy(src, inp / "a-b.pdf")

    out = tmp_path / "out" / "catalog.xlsx"
    code = run_pipeline(inp, out, tmp_path / "staging", CONFIG, max_workers=2)
    assert code == 1

    from openpyxl import load_workbook
    wb = load_workbook(out, read_only=True)
    assert list(wb["Catalog"].iter_rows(min_row=2, values_only=True)) == []
    audit_ws = wb["Audit"]
    headers = list(next(audit_ws.iter_rows(min_row=1, max_row=1, values_only=True)))
    rows = {r[headers.index("datasheet_filename")]: dict(zip(headers, r))
            for r in audit_ws.iter_rows(min_row=2, values_only=True)}
    for fname in ("a_b.pdf", "a-b.pdf"):
        assert rows[fname]["status"] == "FAILED"
        assert "a_b.pdf" in rows[fname]["error_message"]
        assert "a-b.pdf" in rows[fname]["error_message"]


@needs_pdfs
def test_per_file_timeout_marks_failed_with_timeout(tmp_path):
    inp = tmp_path / "in"
    inp.mkdir()
    shutil.copy(DATA / "NVIDIA_Jetson_Orin_Nano_8GB_datasheet.pdf", inp / "slow_datasheet.pdf")

    out = tmp_path / "out" / "catalog.xlsx"
    code = run_pipeline(inp, out, tmp_path / "staging", CONFIG, max_workers=1, timeout_s=0.005)
    assert code == 0

    from openpyxl import load_workbook
    audit_ws = load_workbook(out, read_only=True)["Audit"]
    headers = list(next(audit_ws.iter_rows(min_row=1, max_row=1, values_only=True)))
    row = dict(zip(headers, next(audit_ws.iter_rows(min_row=2, values_only=True))))
    assert row["status"] == "FAILED"
    assert "TIMEOUT" in row["error_message"]


def test_dropped_rows_and_extra_cells_emit_warnings(tmp_path, monkeypatch):
    from ingest.extractors import structured
    from ingest.normalize.labels import load_label_map
    from ingest.records import RawRow
    from ingest.runner import _build_product, _load_validation_rules
    from ingest.stage import RawBundle

    class _FakePage:
        def extract_text(self):
            return "Fake Product"

        def extract_tables(self):
            return [[
                ["Spec type", "Attribute", "Value"],
                ["I/O", "ShortRow"],
                ["I/O", "Ethernet Ports", "4", "extra note"],
                ["I/O", "", "continuation value"],
            ]]

    class _FakePDF:
        pages = [_FakePage()]

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    monkeypatch.setattr(structured.pdfplumber, "open", lambda _p: _FakePDF())
    extracted = structured.extract_pdf(tmp_path / "fake.pdf")
    assert any("fewer than 3 cells" in w for w in extracted["warnings"])
    assert any("past column 3" in w for w in extracted["warnings"])
    assert any("blank attribute label" in w for w in extracted["warnings"])

    rules, eol_ids = _load_validation_rules(CONFIG)
    bundle = RawBundle(
        datasheet_filename="fake.pdf",
        sha256="deadbeef",
        page_count=extracted["page_count"],
        title=extracted["title"],
        rows=[RawRow(datasheet_filename="fake.pdf", **r) for r in extracted["rows"]],
        warnings=extracted["warnings"],
    )
    built = _build_product(bundle, load_label_map(CONFIG), rules, eol_ids)
    assert built.warnings == extracted["warnings"]


def test_cross_field_power_overwrite_emits_duplicate_warning():
    from ingest.normalize.labels import load_label_map
    from ingest.records import RawRow
    from ingest.runner import _build_product, _load_validation_rules
    from ingest.stage import RawBundle

    rules, eol_ids = _load_validation_rules(CONFIG)
    bundle = RawBundle(
        datasheet_filename="test_device.pdf",
        sha256="0000",
        page_count=1,
        title="Test Device",
        rows=[
            RawRow(datasheet_filename="test_device.pdf", page_number=1, raw_label="Power Envelope", raw_value="15–40 W"),
            RawRow(datasheet_filename="test_device.pdf", page_number=1, raw_label="Max Power Consumption", raw_value="60 W"),
        ],
    )
    built = _build_product(bundle, load_label_map(CONFIG), rules, eol_ids)
    assert any("duplicate field power_max_w" in w for w in built.warnings)
    assert built.product.power_max_w == 60.0


def test_thermal_rule_flags_module_when_junction_below_temp_op_max(tmp_path):
    from ingest.discover import discover
    from ingest.records import ExtractionStatus, ProductRecord, ProductType
    from ingest.runner import _load_validation_rules
    from ingest.validate import validate_product

    rules, _ = _load_validation_rules(CONFIG)
    mod = ProductRecord(
        product_id="bad-thermal-mod",
        product_name="Bad Thermal Mod",
        manufacturer="NVIDIA",
        product_type=ProductType.MODULE,
        ai_tops_int8_base=40.0,
        memory_gb=8.0,
        memory_type="LPDDR5",
        power_max_w=15.0,
        junction_max_c=70.0,
        temp_op_max_c=85.0,
        datasheet_filename="bad.pdf",
    )
    status, notes, _ = validate_product(mod, rules)
    assert status == ExtractionStatus.NEEDS_REVIEW
    assert any("junction_max_c" in n for n in notes)

    (tmp_path / "UPPER.PDF").write_bytes(b"%PDF")
    assert [p.name for p in discover(tmp_path)] == ["UPPER.PDF"]
