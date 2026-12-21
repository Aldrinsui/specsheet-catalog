"""Golden regression: values transcribed from datasheet text, compared to the built catalog."""
import json
from pathlib import Path

import pytest

from tests.conftest import needs_pdfs

GOLDEN = sorted((Path(__file__).parent / "golden").glob("*.json"))


def _norm(v):
    if v in ("", None):
        return None
    if v == "Yes":  # exporter writes booleans as Yes/No
        return True
    if v == "No":
        return False
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


@needs_pdfs
@pytest.mark.parametrize("path", GOLDEN, ids=lambda p: p.stem)
def test_golden_product(built_catalog, path):
    golden = json.loads(path.read_text(encoding="utf-8"))
    row = next((r for r in built_catalog["catalog"] if r["product_id"] == golden["product_id"]), None)
    assert row is not None, f"{golden['product_id']} missing from Catalog"
    mismatches = []
    for field, expected in golden["expected"].items():
        actual = _norm(row.get(field))
        exp = _norm(expected)
        if isinstance(exp, float) and isinstance(actual, (int, float)):
            ok = abs(actual - exp) < 1e-6
        else:
            ok = actual == exp
        if not ok:
            mismatches.append(f"{field}: expected {exp!r}, got {actual!r}")
    assert not mismatches, "\n".join(mismatches)
