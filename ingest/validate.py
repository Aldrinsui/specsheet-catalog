"""Deterministic QA. Sets a per-product status; never edits values, only flags them."""
from __future__ import annotations

from ingest.records import ExtractionStatus, ProductRecord

_SEVERITY = {
    ExtractionStatus.OK: 0,
    ExtractionStatus.PARTIAL: 1,
    ExtractionStatus.NEEDS_REVIEW: 2,
    ExtractionStatus.FAILED: 3,
}


def validate_product(record: ProductRecord, rules: dict) -> tuple[ExtractionStatus, list[str], list[str]]:
    """Return (status, validation_notes, missing_core_fields)."""
    notes: list[str] = []
    status = ExtractionStatus.OK

    def escalate(to: ExtractionStatus) -> None:
        nonlocal status
        if _SEVERITY[to] > _SEVERITY[status]:
            status = to

    # Numeric ranges from validation_rules.yaml
    for field, bounds in (rules.get("numeric_ranges") or {}).items():
        value = getattr(record, field, None)
        if value is None or "min" not in bounds:
            continue
        if not (bounds["min"] <= value <= bounds["max"]):
            notes.append(f"{field}={value} outside [{bounds['min']}, {bounds['max']}]")
            escalate(ExtractionStatus.NEEDS_REVIEW)

    # Discrete memory sizes
    allowed = (rules.get("numeric_ranges", {}).get("memory_gb") or {}).get("allowed_discrete_gb")
    if allowed and record.memory_gb is not None and record.memory_gb not in allowed:
        notes.append(f"memory_gb={record.memory_gb} not in allowed sizes {allowed}")
        escalate(ExtractionStatus.NEEDS_REVIEW)

    # Memory type allowlist (never compared against storage_gb)
    allowlist = rules.get("memory_type_allowlist") or []
    if record.memory_type and allowlist and record.memory_type not in allowlist:
        notes.append(f"memory_type '{record.memory_type}' not in allowlist")
        escalate(ExtractionStatus.NEEDS_REVIEW)

    # TOPS without a sparse/dense basis is not comparable
    if rules.get("flag_rules", {}).get("flag_missing_ai_tops_basis") and record.ai_tops_int8_base is not None \
            and record.ai_tops_basis.value == "unknown":
        notes.append("ai_tops_int8_base has no sparse/dense basis")
        escalate(ExtractionStatus.NEEDS_REVIEW)

    # Core fields by product type
    core = (rules.get("core_fields_by_product_type") or {}).get(record.product_type.value, [])
    missing = [f for f in core if getattr(record, f, None) in (None, "", [])]
    if missing:
        escalate(ExtractionStatus.PARTIAL)

    return status, notes, missing
