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
