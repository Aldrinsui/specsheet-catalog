from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "datasheets"
CONFIG = ROOT / "config"


def pdfs_present() -> bool:
    return DATA.is_dir() and any(DATA.glob("*.pdf"))


needs_pdfs = pytest.mark.skipif(
    not pdfs_present(),
    reason="datasheet PDFs not in data/datasheets/ (vendor copyrighted, git-ignored); skipping cleanly",
)


@pytest.fixture(scope="session")
def built_catalog(tmp_path_factory):
    """Run the full pipeline once into a temp dir and return the parsed Catalog/Sources/Audit sheets."""
    from openpyxl import load_workbook
    from ingest.runner import run_pipeline

    out = tmp_path_factory.mktemp("out")
    code = run_pipeline(DATA, out / "catalog.xlsx", out / "staging", CONFIG, max_workers=2)
    wb = load_workbook(out / "catalog.xlsx", read_only=True)
    def rows(name):
        ws = wb[name]
        it = ws.iter_rows(values_only=True)
        header = next(it)
        return [dict(zip(header, r)) for r in it]
    return {"code": code, "out": out, "catalog": rows("Catalog"), "sources": rows("Sources"), "audit": rows("Audit")}
