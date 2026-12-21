"""Hand-verified golden tests for the 4 stratified datasheets."""

from __future__ import annotations

from pathlib import Path
import shutil
from typing import Any

import pdfplumber
import pytest

from ingest.records import (
    ExtractionStatus,
    LifecycleStatus,
    ProductRecord,
    ProductType,
    RawRow,
)

from conftest import (
    CONFIG_DIR,
    collapse_ws,
    load_golden_fixtures,
    read_xlsx_sheets,
    require_datasheet,
    sha256_file,
)

GOLDEN_FIXTURES = load_golden_fixtures()
GOLDEN_IDS = [f["metadata"]["datasheet_filename"] for f in GOLDEN_FIXTURES]


def _normalize_excel_compare(expected: Any, actual_raw: str) -> bool:
    if isinstance(expected, bool):
        return actual_raw.strip().lower() in ({"true", "1", "yes"} if expected else {"false", "0", "no"})
    if isinstance(expected, (int, float)):
        if actual_raw.strip() == "":
            return False
        return abs(float(actual_raw) - float(expected)) <= 1e-6
    return collapse_ws(actual_raw).lower() == collapse_ws(str(expected)).lower()


def test_golden_fixture_count_and_schemas() -> None:
    """All 4 hand-verified golden fixtures must validate against Wave 1 Pydantic contracts."""
    assert len(GOLDEN_FIXTURES) == 4

    for fixture in GOLDEN_FIXTURES:
        meta = fixture["metadata"]
        record = ProductRecord.model_validate(fixture["expected_record"])
        raw_rows = [RawRow.model_validate(r) for r in fixture["expected_raw_rows"]]

        assert meta["datasheet_filename"] == record.datasheet_filename
        assert len(meta["sha256"]) == 64
        assert meta["page_count"] >= 1
        assert len(raw_rows) == meta["expected_raw_rows_count"]
        assert all(r.datasheet_filename == meta["datasheet_filename"] for r in raw_rows)

        # Ensure fields documented as absent are genuinely empty in expected_record.
        rec_dump = record.model_dump()
        for field in fixture["expected_absent_fields"]:
            assert rec_dump[field] in (None, "", []), (
                f"{meta['datasheet_filename']}: field {field!r} listed as absent "
                f"but has value {rec_dump[field]!r}"
            )


def test_golden_stratification_invariants() -> None:
    """Golden set covers module (Super mode), Active carrier, EOL carrier, and dev kit."""
    by_file = {
        f["metadata"]["datasheet_filename"]: ProductRecord.model_validate(f["expected_record"])
        for f in GOLDEN_FIXTURES
    }

    orin = by_file["NVIDIA_Jetson_Orin_Nano_8GB_datasheet.pdf"]
    assert orin.product_type == ProductType.MODULE
    assert orin.ai_tops_int8_base == 40.0
    assert orin.ai_tops_int8_super == 67.0
    assert orin.power_min_w == 7.0
    assert orin.power_max_w == 15.0
    assert orin.power_super_min_w == 7.0
    assert orin.power_super_max_w == 25.0
    assert orin.junction_max_c == 105.0
    assert orin.ttp_max_c is None

    aetina = by_file["Aetina_AIB_MN33_S1_datasheet.pdf"]
    assert aetina.product_type == ProductType.CARRIER_SYSTEM
    assert aetina.lifecycle_status == LifecycleStatus.ACTIVE
    assert aetina.memory_gb == 8.0
    assert aetina.storage_gb == 128.0
    assert aetina.poe_budget_w == 30.0

    neousys = by_file["Neousys_NRU_120S_datasheet.pdf"]
    assert neousys.product_type == ProductType.CARRIER_SYSTEM
    assert neousys.lifecycle_status == LifecycleStatus.EOL
    assert neousys.memory_gb == 32.0
    assert neousys.storage_gb == 32.0
    assert neousys.ai_tops_basis.value == "dense"

    igx = by_file["NVIDIA_IGX_Thor_Developer_Kit_Mini_datasheet.pdf"]
    assert igx.product_type == ProductType.DEV_KIT
    assert igx.ai_tops_int8_base is None
    assert igx.ai_fp4_tflops == 2070.0
    assert igx.memory_type == "LPDDR5X"


@pytest.mark.parametrize("fixture", GOLDEN_FIXTURES, ids=GOLDEN_IDS)
def test_golden_pdf_matches_hand_verified_raw_rows(fixture: dict[str, Any]) -> None:
    """Verify every hand-verified row directly against pdfplumber extraction from the PDF."""
    meta = fixture["metadata"]
    pdf_path = require_datasheet(meta["datasheet_filename"])

    assert sha256_file(pdf_path) == meta["sha256"]

    extracted: list[tuple[int, str, str, str]] = []
    with pdfplumber.open(pdf_path) as pdf:
        assert len(pdf.pages) == meta["page_count"]
        for page_num, page in enumerate(pdf.pages, start=1):
            for table in page.extract_tables():
                if not table:
                    continue
                for row in table[1:]:
                    section, raw_label, raw_value = (collapse_ws(c) for c in row[:3])
                    extracted.append((page_num, section, raw_label, raw_value))

    expected = [
        (
            r["page_number"],
            collapse_ws(r["section"]),
            collapse_ws(r["raw_label"]),
            collapse_ws(r["raw_value"]),
        )
        for r in fixture["expected_raw_rows"]
    ]

    assert len(extracted) == meta["expected_raw_rows_count"]
    assert extracted == expected


@pytest.mark.parametrize("fixture", GOLDEN_FIXTURES, ids=GOLDEN_IDS)
def test_golden_pipeline_output_matches_hand_verified(
    fixture: dict[str, Any],
    tmp_path: Path,
) -> None:
    """End-to-end check once Wave 2 ingest.runner is present; skips cleanly otherwise."""
    meta = fixture["metadata"]
    pdf_path = require_datasheet(meta["datasheet_filename"])
    runner = pytest.importorskip(
        "ingest.runner",
        reason="ingest.runner not yet implemented on this branch (Wave 2 pending).",
    )

    input_dir = tmp_path / "datasheets"
    staging_dir = tmp_path / "staging"
    output_path = tmp_path / "catalog.xlsx"
    input_dir.mkdir()
    shutil.copy2(pdf_path, input_dir / pdf_path.name)

    exit_code = runner.run_pipeline(
        input_dir=input_dir,
        output_path=output_path,
        staging_dir=staging_dir,
        config_dir=CONFIG_DIR,
        max_workers=1,
    )
    assert exit_code == 0
    assert output_path.is_file()

    sheets = read_xlsx_sheets(output_path)
    assert {"Catalog", "Sources", "Audit"}.issubset(sheets.keys())

    # Per-PDF reconciliation invariant
    audit_rows = sheets["Audit"]
    assert len(audit_rows) == 1
    audit = audit_rows[0]
    assert audit["datasheet_filename"] == meta["datasheet_filename"]
    assert audit["sha256"] == meta["sha256"]
    assert audit["status"] != ExtractionStatus.FAILED.value
    assert audit["product_ids"].strip() != ""

    # Sources provenance rows present for this PDF
    source_rows = [
        r for r in sheets["Sources"] if r.get("datasheet_filename") == meta["datasheet_filename"]
    ]
    assert len(source_rows) > 0

    # Catalog values match hand-verified golden specs (and absent fields stay blank)
    catalog_rows = sheets["Catalog"]
    assert len(catalog_rows) == 1
    actual = catalog_rows[0]
    expected = fixture["expected_record"]

    for field in fixture["e2e_checks"]["exact_fields"]:
        assert _normalize_excel_compare(expected[field], actual.get(field, "")), (
            f"{meta['datasheet_filename']} field {field!r}: "
            f"expected {expected[field]!r}, got {actual.get(field, '')!r}"
        )

    for field in fixture["expected_absent_fields"]:
        assert actual.get(field, "").strip() == "", (
            f"{meta['datasheet_filename']} absent field {field!r} "
            f"should be blank, got {actual.get(field, '')!r}"
        )

    compat_actual = actual.get("compatible_modules", "").lower()
    for token in fixture["e2e_checks"]["compatible_module_tokens"]:
        assert token in compat_actual, (
            f"{meta['datasheet_filename']} compatible_modules missing token {token!r}: "
            f"got {compat_actual!r}"
        )
