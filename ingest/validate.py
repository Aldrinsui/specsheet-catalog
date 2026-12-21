"""Deterministic QA. Sets a per-product status; never edits values, only flags them."""
from __future__ import annotations

from ingest.records import ExtractionStatus, ProductRecord

_STATUS_SEVERITY = {
    ExtractionStatus.OK: 0,
    ExtractionStatus.PARTIAL: 1,
    ExtractionStatus.NEEDS_REVIEW: 2,
    ExtractionStatus.FAILED: 3,
}


def validate_product(
    record: ProductRecord, rules: dict
) -> tuple[ExtractionStatus, list[str], list[str]]:
    """Return ``(status, validation_notes, missing_core_fields)`` for ``record``."""
    notes: list[str] = []
    status = ExtractionStatus.OK

    def escalate(target_status: ExtractionStatus) -> None:
        nonlocal status
        if _STATUS_SEVERITY[target_status] > _STATUS_SEVERITY[status]:
            status = target_status

    # Numeric bounds from validation_rules.yaml
    for field_name, bounds in (rules.get("numeric_ranges") or {}).items():
        value = getattr(record, field_name, None)
        if value is None or "min" not in bounds:
            continue
        if not (bounds["min"] <= value <= bounds["max"]):
            notes.append(f"{field_name}={value} outside [{bounds['min']}, {bounds['max']}]")
            escalate(ExtractionStatus.NEEDS_REVIEW)

    # Discrete memory sizes
    allowed_memory_gb = (
        rules.get("numeric_ranges", {}).get("memory_gb") or {}
    ).get("allowed_discrete_gb")
    if allowed_memory_gb and record.memory_gb is not None and record.memory_gb not in allowed_memory_gb:
        notes.append(f"memory_gb={record.memory_gb} not in allowed sizes {allowed_memory_gb}")
        escalate(ExtractionStatus.NEEDS_REVIEW)

    # Memory type allowlist (never compared against storage_gb)
    memory_type_allowlist = rules.get("memory_type_allowlist") or []
    if record.memory_type and memory_type_allowlist and record.memory_type not in memory_type_allowlist:
        notes.append(f"memory_type '{record.memory_type}' not in allowlist")
        escalate(ExtractionStatus.NEEDS_REVIEW)

    # Thermal sanity check on modules: Tj >= T_op_max when both exist
    if (
        (rules.get("thermal_rules") or {}).get("require_junction_gte_temp_op_max_on_modules")
        and record.product_type.value == "module"
        and record.junction_max_c is not None
        and record.temp_op_max_c is not None
        and record.junction_max_c < record.temp_op_max_c
    ):
        notes.append(
            f"junction_max_c={record.junction_max_c} < temp_op_max_c={record.temp_op_max_c}"
        )
        escalate(ExtractionStatus.NEEDS_REVIEW)

    # TOPS without a sparse/dense basis is not comparable across products
    if (
        rules.get("flag_rules", {}).get("flag_missing_ai_tops_basis")
        and record.ai_tops_int8_base is not None
        and record.ai_tops_basis.value == "unknown"
    ):
        notes.append("ai_tops_int8_base has no sparse/dense basis")
        escalate(ExtractionStatus.NEEDS_REVIEW)

    # Missing core fields downgrade status to PARTIAL (never overrides NEEDS_REVIEW)
    core_fields = (rules.get("core_fields_by_product_type") or {}).get(record.product_type.value, [])
    missing_core_fields = [
        field_name for field_name in core_fields if getattr(record, field_name, None) in (None, "", [])
    ]
    if missing_core_fields:
        escalate(ExtractionStatus.PARTIAL)

    return status, notes, missing_core_fields
