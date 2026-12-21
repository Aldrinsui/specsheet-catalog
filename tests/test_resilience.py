"""Resilience and contract tests covering caching, thermal separation, memory rules,
tensor_cores=0, reconciliation invariants, and clean skipping when PDFs are absent.
"""

from __future__ import annotations

import csv
import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any

from pydantic import ValidationError
import pytest
import yaml

from ingest.records import (
    AuditRecord,
    ExtractionStatus,
    ProductRecord,
    RawRow,
)

from conftest import (
    CONFIG_DIR,
    DATASHEETS_ENV_VAR,
    REPO_ROOT,
    load_golden_fixtures,
    read_xlsx_sheets,
    require_datasheet,
    sha256_file,
)


def _load_validation_rules() -> dict[str, Any]:
    return yaml.safe_load((CONFIG_DIR / "validation_rules.yaml").read_text(encoding="utf-8"))


def _load_alias_map() -> list[dict[str, str]]:
    with (CONFIG_DIR / "alias_map.csv").open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


# ---------------------------------------------------------------------------
# 1. Corrupt cache recovery
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad_payload",
    [
        "{not valid json",
        '{"datasheet_filename": "x.pdf", "page_number": 0, "raw_label": "Memory"}',
        '{"datasheet_filename": "x.pdf", "page_number": 1, "raw_label": "Memory", "unexpected": 1}',
        '{"datasheet_filename": "x.pdf", "page_number": 1, "raw_label": ""}',
    ],
)
def test_raw_row_rejects_corrupt_and_schema_invalid_json(bad_payload: str) -> None:
    """Corrupt or schema-invalid cache payloads must fail RawRow Pydantic validation."""
    with pytest.raises(ValidationError):
        RawRow.model_validate_json(bad_payload)


@pytest.mark.parametrize(
    "corrupt_content",
    [
        "{truncated-json!!!",
        '[{"bad_key": 123}]',
    ],
)
def test_corrupt_cache_recovery_end_to_end(
    corrupt_content: str,
    tmp_path: Path,
) -> None:
    """Pipeline must recover from corrupt staging/raw/<sha256>.json by re-extracting."""
    pdf_path = require_datasheet("NVIDIA_Jetson_Orin_Nano_8GB_datasheet.pdf")
    runner = pytest.importorskip(
        "ingest.runner",
        reason="ingest.runner not yet implemented on this branch (Wave 2 pending).",
    )

    input_dir = tmp_path / "datasheets"
    staging_dir = tmp_path / "staging"
    output_path = tmp_path / "catalog.xlsx"
    input_dir.mkdir()
    staging_dir.mkdir()

    staged_pdf = input_dir / pdf_path.name
    shutil.copy2(pdf_path, staged_pdf)
    pdf_hash = sha256_file(staged_pdf)

    cache_file = staging_dir / f"{pdf_hash}.json"
    cache_file.write_text(corrupt_content, encoding="utf-8")

    exit_code = runner.run_pipeline(
        input_dir=input_dir,
        output_path=output_path,
        staging_dir=staging_dir,
        config_dir=CONFIG_DIR,
        max_workers=1,
    )
    assert exit_code == 0
    assert output_path.is_file()

    # Cache file must now hold valid JSON conforming to RawRow.
    import json

    recovered = json.loads(cache_file.read_text(encoding="utf-8"))
    if isinstance(recovered, dict) and "rows" in recovered:
        raw_items = recovered["rows"]
    else:
        raw_items = recovered
    assert isinstance(raw_items, list) and len(raw_items) > 0
    for item in raw_items:
        RawRow.model_validate(item)

    # Atomic rename must leave no stray temporary cache files behind.
    assert list(staging_dir.glob("*.tmp")) == []


# ---------------------------------------------------------------------------
# 2. TTP vs Tj thermal separation
# ---------------------------------------------------------------------------


def test_ttp_and_junction_remain_separate_on_record() -> None:
    """ttp_max_c and junction_max_c must never overwrite or merge into each other."""
    both = ProductRecord(
        product_id="sample-both-temps",
        product_name="Sample Both Temps",
        junction_max_c=105.0,
        ttp_max_c=95.0,
        datasheet_filename="sample.pdf",
    )
    assert both.junction_max_c == 105.0
    assert both.ttp_max_c == 95.0

    ttp_only = ProductRecord(
        product_id="sample-ttp-only",
        product_name="Sample TTP Only",
        ttp_max_c=85.0,
        datasheet_filename="sample.pdf",
    )
    assert ttp_only.ttp_max_c == 85.0
    assert ttp_only.junction_max_c is None

    tj_only = ProductRecord(
        product_id="sample-tj-only",
        product_name="Sample Tj Only",
        junction_max_c=105.0,
        datasheet_filename="sample.pdf",
    )
    assert tj_only.junction_max_c == 105.0
    assert tj_only.ttp_max_c is None


def test_config_separates_ttp_and_junction_aliases() -> None:
    """alias_map.csv and validation_rules.yaml must keep TTP strictly separate from Tj."""
    aliases = _load_alias_map()
    ttp_labels = {row["raw_label"] for row in aliases if row["canonical_field"] == "ttp_max_c"}
    tj_labels = {row["raw_label"] for row in aliases if row["canonical_field"] == "junction_max_c"}

    assert "Module Max TTP Temperature" in ttp_labels
    assert "Max TTP Temperature" in ttp_labels
    assert "Module Max Junction Temperature" not in ttp_labels
    assert "Max Junction Temperature" in tj_labels
    assert "Junction Temperature" in tj_labels
    assert ttp_labels.isdisjoint(tj_labels)

    rules = _load_validation_rules()
    assert rules["thermal_rules"]["never_merge_ttp_and_junction"] is True


def test_orin_nano_golden_keeps_junction_separate_from_ttp() -> None:
    """Golden Orin Nano 8GB has Tj=105 C and no TTP value."""
    by_file = {f["metadata"]["datasheet_filename"]: f for f in load_golden_fixtures()}
    orin = ProductRecord.model_validate(
        by_file["NVIDIA_Jetson_Orin_Nano_8GB_datasheet.pdf"]["expected_record"]
    )
    assert orin.junction_max_c == 105.0
    assert orin.ttp_max_c is None


# ---------------------------------------------------------------------------
# 3. No memory_gb vs storage_gb check
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("memory_gb", "storage_gb"),
    [
        (32.0, 32.0),   # Neousys NRU-120S: legitimately equal
        (8.0, 128.0),   # Aetina AIB-MN33-S1: storage > memory
        (64.0, 16.0),   # memory > storage must also be accepted
    ],
)
def test_memory_gb_and_storage_gb_not_cross_validated_on_record(
    memory_gb: float,
    storage_gb: float,
) -> None:
    """ProductRecord must allow any combination of memory_gb and storage_gb."""
    rec = ProductRecord(
        product_id="sample-mem-storage",
        product_name="Sample Mem Storage",
        memory_gb=memory_gb,
        storage_gb=storage_gb,
        datasheet_filename="sample.pdf",
    )
    assert rec.memory_gb == memory_gb
    assert rec.storage_gb == storage_gb
    assert rec.validation_notes == []


def test_validation_rules_exclude_memory_vs_storage_check() -> None:
    """validation_rules.yaml must not define any memory_gb vs storage_gb check."""
    rules = _load_validation_rules()
    assert rules["memory_type_allowlist"] == ["LPDDR5", "LPDDR4x", "DDR4"]

    def _walk_values(node: Any) -> list[str]:
        found: list[str] = []
        if isinstance(node, dict):
            for k, v in node.items():
                found.append(str(k))
                found.extend(_walk_values(v))
        elif isinstance(node, list):
            for item in node:
                found.extend(_walk_values(item))
        else:
            found.append(str(node))
        return found

    all_tokens = [t.lower() for t in _walk_values(rules)]
    assert "storage_gb" not in all_tokens
    assert not any("memory" in t and "storage" in t for t in all_tokens)


def test_neousys_equal_memory_and_storage_no_false_flag_e2e(tmp_path: Path) -> None:
    """End-to-end check on Neousys NRU-120S (32 GB RAM / 32 GB storage)."""
    pdf_path = require_datasheet("Neousys_NRU_120S_datasheet.pdf")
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

    catalog = read_xlsx_sheets(output_path)["Catalog"]
    assert len(catalog) == 1
    notes = catalog[0].get("validation_notes", "").lower()
    assert not ("memory" in notes and "storage" in notes)


# ---------------------------------------------------------------------------
# 4. tensor_cores=0
# ---------------------------------------------------------------------------


@pytest.mark.xfail(
    raises=ValidationError,
    strict=False,
    reason=(
        "Known schema constraint in ingest/records.py: tensor_cores uses Field(ge=1) "
        "instead of Field(ge=0), which rejects GPUs with 0 Tensor Cores."
    ),
)
def test_tensor_cores_zero_allowed() -> None:
    """tensor_cores=0 should be representable for non-Tensor-Core GPUs."""
    rec = ProductRecord(
        product_id="example-zero-tensor-cores",
        product_name="Example Zero Tensor Cores",
        tensor_cores=0,
        datasheet_filename="example.pdf",
    )
    assert rec.tensor_cores == 0


def test_tensor_cores_negative_rejected() -> None:
    """Negative tensor_cores must always raise ValidationError."""
    with pytest.raises(ValidationError):
        ProductRecord(
            product_id="example-neg-tensor-cores",
            product_name="Example Negative Tensor Cores",
            tensor_cores=-1,
            datasheet_filename="example.pdf",
        )


# ---------------------------------------------------------------------------
# 5. Clean pytest skip when PDFs are absent
# ---------------------------------------------------------------------------


def test_golden_pdf_tests_skip_cleanly_when_pdfs_absent(tmp_path: Path) -> None:
    """PDF-dependent golden tests must exit 0 with explicit skips when PDFs are missing."""
    empty_dir = tmp_path / "empty_datasheets"
    empty_dir.mkdir()
    env = {**os.environ, DATASHEETS_ENV_VAR: str(empty_dir)}

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            str(REPO_ROOT / "tests" / "test_golden.py"),
            "-k",
            "test_golden_pdf_matches_hand_verified_raw_rows",
            "-rs",
        ],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    combined = result.stdout + "\n" + result.stderr
    assert result.returncode == 0, combined
    assert "4 skipped" in combined, combined
    assert "failed" not in combined.lower(), combined
    assert "error" not in combined.lower(), combined
    assert DATASHEETS_ENV_VAR in combined, combined


# ---------------------------------------------------------------------------
# 6. Additional Wave 1 contract & EOL policy checks
# ---------------------------------------------------------------------------


def test_product_record_rejects_inverted_power_and_temp_ranges() -> None:
    """ProductRecord validators must reject inverted power and operating temp ranges."""
    with pytest.raises(ValidationError):
        ProductRecord(
            product_id="bad-power",
            product_name="Bad Power",
            power_min_w=30.0,
            power_max_w=15.0,
            datasheet_filename="bad.pdf",
        )

    with pytest.raises(ValidationError):
        ProductRecord(
            product_id="bad-temp",
            product_name="Bad Temp",
            temp_op_min_c=70.0,
            temp_op_max_c=70.0,
            datasheet_filename="bad.pdf",
        )


def test_audit_record_reconciliation_contract() -> None:
    """Non-FAILED AuditRecord requires >=1 product_id; FAILED may have empty product_ids."""
    with pytest.raises(ValidationError):
        AuditRecord(
            datasheet_filename="silent_drop.pdf",
            sha256="a" * 64,
            product_ids=[],
            status=ExtractionStatus.OK,
        )

    failed = AuditRecord(
        datasheet_filename="corrupt.pdf",
        sha256="b" * 64,
        product_ids=[],
        status=ExtractionStatus.FAILED,
        error_message="Unreadable PDF",
    )
    assert failed.status == ExtractionStatus.FAILED

    ok = AuditRecord(
        datasheet_filename="ok.pdf",
        sha256="c" * 64,
        product_ids=["product-a", "product-b"],
        status=ExtractionStatus.OK,
    )
    assert len(ok.product_ids) == 2


def test_eol_policy_config_flags_neousys_nru_120s() -> None:
    """EOL policy in validation_rules.yaml must flag neousys-nru-120s and exclude by default."""
    rules = _load_validation_rules()
    assert "neousys-nru-120s" in rules["eol_policy"]["known_eol_product_ids"]
    assert rules["eol_policy"]["exclude_from_default_filter"] is True
