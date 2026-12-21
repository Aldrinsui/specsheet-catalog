"""Apply one raw row to a product's canonical fields. Returns the normalized string for Sources."""
from __future__ import annotations

import re

from ingest.normalize import units as u

INT_FIELDS = {
    "cpu_cores", "gpu_cuda_cores", "tensor_cores", "ethernet_ports", "poe_ports", "usb_ports",
    "can_ports", "serial_ports", "digital_io_channels", "m2_slots", "mpcie_slots",
    "mipi_camera_inputs", "gmsl_camera_inputs",
}
FLOAT_FIELDS = {
    "ai_tops_int8_base", "ai_tops_int8_super", "ai_fp4_tflops", "fp32_tflops", "memory_gb",
    "memory_bw_gbps", "memory_bw_super_gbps", "power_max_w", "poe_budget_w", "junction_max_c", "ttp_max_c",
    "temp_op_min_c", "temp_op_max_c",
}
TEXT_FIELDS = {
    "product_name", "manufacturer", "product_line", "gpu_architecture", "memory_type", "form_factor",
    "ethernet_max_speed", "poe_standard", "wifi_bt", "cellular", "ip_rating", "humidity_rating",
    "cooling", "jetpack_version", "certifications",
}
RANGE_TARGETS = {
    "power_raw": ("power_min_w", "power_max_w"),
    "power_super_min_w": ("power_super_min_w", "power_super_max_w"),
    "power_input_v_min": ("power_input_v_min", "power_input_v_max"),
    "temp_op_raw": ("temp_op_min_c", "temp_op_max_c"),
}
RANGE_FIELD_NAMES = set(RANGE_TARGETS)

_TB_RE = re.compile(r"\bTB\b", re.I)
_LIST_SPLIT_RE = re.compile(r"[,;]")
_SLUG_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_GB_PER_TB = 1024


def _apply_range_field(record: dict, canonical: str, raw_value: str) -> str | None:
    min_field, max_field = RANGE_TARGETS[canonical]
    parsed_range = u.parse_range(raw_value)
    if parsed_range is None:
        return None
    record[min_field], record[max_field] = parsed_range
    if canonical in {"power_raw", "temp_op_raw"}:
        record[canonical] = raw_value
    if canonical == "power_raw":
        record["power_max_w"] = parsed_range[1]  # envelope upper bound is the max power
    return f"{parsed_range[0]}..{parsed_range[1]}"


def _apply_float_field(record: dict, canonical: str, raw_value: str) -> str | None:
    value = u.first_number(raw_value)
    if value is None:
        return None
    if canonical == "memory_gb" and _TB_RE.search(raw_value):
        value = value * _GB_PER_TB
    if canonical == "ai_tops_int8_base":
        record["ai_tops_raw"] = raw_value
    record[canonical] = value
    return str(value)


def _classify_product_type(raw_value: str) -> str:
    lowered = raw_value.lower()
    if "developer" in lowered or "dev kit" in lowered or "board kit" in lowered:
        return "dev_kit"
    if "module" in lowered:
        return "module"
    if "carrier" in lowered or "system" in lowered:
        return "carrier_system"
    return "unknown"


def _classify_lifecycle_status(raw_value: str) -> str:
    lowered = raw_value.lower()
    if "eol" in lowered or "end of life" in lowered or "discontinued" in lowered:
        return "EOL"
    if "active" in lowered:
        return "Active"
    return "Unknown"


def _apply_compatible_modules(record: dict, raw_value: str) -> str:
    """Store slugified module IDs on ``record`` and return trimmed display names."""
    parts = [part.strip() for part in _LIST_SPLIT_RE.split(raw_value) if part.strip()]
    record["compatible_modules"] = [
        _SLUG_NON_ALNUM_RE.sub("-", part.lower()).strip("-") for part in parts
    ]
    return ", ".join(parts)


def apply_field(record: dict, canonical: str, raw_value: str) -> str | None:
    """Write normalized value(s) into ``record``; return the string stored, or ``None`` if unparsed."""
    if canonical in RANGE_FIELD_NAMES:
        return _apply_range_field(record, canonical, raw_value)
    if canonical in INT_FIELDS:
        value = u.first_int(raw_value)
        if value is None:
            return None
        record[canonical] = value
        return str(value)
    if canonical in FLOAT_FIELDS:
        return _apply_float_field(record, canonical, raw_value)
    if canonical in TEXT_FIELDS:
        if not raw_value.strip():
            return None
        record[canonical] = raw_value
        return raw_value
    if canonical == "product_type":
        kind = _classify_product_type(raw_value)
        if kind == "unknown":
            return None
        record["product_type"] = kind
        return kind
    if canonical == "lifecycle_status":
        status = _classify_lifecycle_status(raw_value)
        if status == "Unknown":
            return None
        record["lifecycle_status"] = status
        return status
    if canonical == "ai_tops_basis":
        basis = u.parse_basis(raw_value)
        if basis == "unknown":
            return None
        record["ai_tops_basis"] = basis
        return basis
    if canonical == "storage_gb":
        value = u.parse_storage_gb(raw_value)
        if value is None:
            return None
        record["storage_gb"] = value
        return str(value)
    if canonical in {"hdmi", "displayport"}:
        value = u.parse_bool(raw_value)
        if value is None:
            return None
        record[canonical] = value
        return str(value)
    if canonical == "dimensions_raw":
        dimensions = u.parse_dimensions(raw_value)
        if dimensions is None:
            return None
        record["dimensions_raw"] = raw_value
        record["length_mm"], record["width_mm"], record["height_mm"] = dimensions
        return f"{dimensions[0]}x{dimensions[1]}x{dimensions[2]}"
    if canonical == "weight_g":
        value = u.parse_weight_g(raw_value)
        if value is None:
            return None
        record["weight_g"] = value
        return str(value)
    if canonical == "compatible_modules":
        return _apply_compatible_modules(record, raw_value)
    return None
