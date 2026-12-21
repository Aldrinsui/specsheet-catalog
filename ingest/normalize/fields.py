"""Apply one raw row to a product's canonical fields. Returns the normalized string for Sources."""
from __future__ import annotations

import re
from collections.abc import Callable

from ingest.normalize import units as u

INT_FIELDS = frozenset({
    "cpu_cores", "gpu_cuda_cores", "tensor_cores", "ethernet_ports", "poe_ports", "usb_ports",
    "can_ports", "serial_ports", "digital_io_channels", "m2_slots", "mpcie_slots",
    "mipi_camera_inputs", "gmsl_camera_inputs",
})
FLOAT_FIELDS = frozenset({
    "ai_tops_int8_base", "ai_tops_int8_super", "ai_fp4_tflops", "fp32_tflops", "memory_gb",
    "memory_bw_gbps", "memory_bw_super_gbps", "power_max_w", "poe_budget_w", "junction_max_c", "ttp_max_c",
    "temp_op_min_c", "temp_op_max_c",
})
TEXT_FIELDS = frozenset({
    "product_name", "manufacturer", "product_line", "gpu_architecture", "memory_type", "form_factor",
    "ethernet_max_speed", "poe_standard", "wifi_bt", "cellular", "ip_rating", "humidity_rating",
    "cooling", "jetpack_version", "certifications",
})
RANGE_TARGETS = {
    "power_raw": ("power_min_w", "power_max_w"),
    "power_super_min_w": ("power_super_min_w", "power_super_max_w"),
    "power_input_v_min": ("power_input_v_min", "power_input_v_max"),
    "temp_op_raw": ("temp_op_min_c", "temp_op_max_c"),
}
_SINGLE_RANGE_FALLBACKS = {"power_raw", "power_super_min_w", "power_input_v_min"}

_LIST_SPLIT_RE = re.compile(r"[,;]")
_SLUG_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def target_fields_for(canonical: str) -> tuple[str, ...]:
    """Return all ``ProductRecord`` fields mutated when applying ``canonical``."""
    if canonical in RANGE_TARGETS:
        low_field, high_field = RANGE_TARGETS[canonical]
        extra = (canonical,) if canonical in {"power_raw", "temp_op_raw"} else ()
        return (low_field, high_field, *extra)
    if canonical == "ai_tops_int8_base":
        return ("ai_tops_int8_base", "ai_tops_raw")
    if canonical == "dimensions_raw":
        return ("dimensions_raw", "length_mm", "width_mm", "height_mm")
    return (canonical,)


def _apply_range_field(record: dict, canonical: str, raw_value: str) -> str | None:
    min_field, max_field = RANGE_TARGETS[canonical]
    parsed_range = u.parse_range(raw_value)
    if parsed_range is not None:
        record[min_field], record[max_field] = parsed_range
        if canonical in {"power_raw", "temp_op_raw"}:
            record[canonical] = raw_value
        return f"{parsed_range[0]}..{parsed_range[1]}"

    if canonical not in _SINGLE_RANGE_FALLBACKS:
        return None
    single = u.first_number(raw_value)
    if single is None:
        return None
    if canonical == "power_input_v_min":
        record[min_field], record[max_field] = single, single
    else:
        record[max_field] = single
        if canonical == "power_raw":
            record[canonical] = raw_value
    return str(single)


def _apply_int_field(record: dict, canonical: str, raw_value: str) -> str | None:
    value = u.first_int(raw_value)
    if value is None:
        return None
    record[canonical] = value
    return str(value)


def _apply_float_field(record: dict, canonical: str, raw_value: str) -> str | None:
    value = u.parse_capacity_gb(raw_value) if canonical == "memory_gb" else u.first_number(raw_value)
    if value is None:
        return None
    if canonical == "ai_tops_int8_base":
        record["ai_tops_raw"] = raw_value
    record[canonical] = value
    return str(value)


def _apply_text_field(record: dict, canonical: str, raw_value: str) -> str | None:
    if not raw_value.strip():
        return None
    record[canonical] = raw_value
    return raw_value


def _apply_product_type(record: dict, _canonical: str, raw_value: str) -> str | None:
    lowered = raw_value.lower()
    if "developer" in lowered or "dev kit" in lowered or "board kit" in lowered:
        kind = "dev_kit"
    elif "module" in lowered:
        kind = "module"
    elif "carrier" in lowered or "system" in lowered:
        kind = "carrier_system"
    else:
        return None
    record["product_type"] = kind
    return kind


def _apply_lifecycle_status(record: dict, _canonical: str, raw_value: str) -> str | None:
    lowered = raw_value.lower()
    if "eol" in lowered or "end of life" in lowered or "discontinued" in lowered:
        status = "EOL"
    elif "active" in lowered:
        status = "Active"
    else:
        return None
    record["lifecycle_status"] = status
    return status


def _apply_ai_tops_basis(record: dict, _canonical: str, raw_value: str) -> str | None:
    basis = u.parse_basis(raw_value)
    if basis == "unknown":
        return None
    record["ai_tops_basis"] = basis
    return basis


def _apply_storage_gb(record: dict, _canonical: str, raw_value: str) -> str | None:
    value = u.parse_storage_gb(raw_value)
    if value is None:
        return None
    record["storage_gb"] = value
    return str(value)


def _apply_bool_field(record: dict, canonical: str, raw_value: str) -> str | None:
    value = u.parse_bool(raw_value)
    if value is None:
        return None
    record[canonical] = value
    return str(value)


def _apply_dimensions(record: dict, _canonical: str, raw_value: str) -> str | None:
    dimensions = u.parse_dimensions(raw_value)
    if dimensions is None:
        return None
    record["dimensions_raw"] = raw_value
    record["length_mm"], record["width_mm"], record["height_mm"] = dimensions
    return f"{dimensions[0]}x{dimensions[1]}x{dimensions[2]}"


def _apply_weight_g(record: dict, _canonical: str, raw_value: str) -> str | None:
    value = u.parse_weight_g(raw_value)
    if value is None:
        return None
    record["weight_g"] = value
    return str(value)


def _apply_compatible_modules(record: dict, _canonical: str, raw_value: str) -> str:
    """Store slugified module IDs on ``record`` and return trimmed display names."""
    parts = [part.strip() for part in _LIST_SPLIT_RE.split(raw_value) if part.strip()]
    record["compatible_modules"] = [
        _SLUG_NON_ALNUM_RE.sub("-", part.lower()).strip("-") for part in parts
    ]
    return ", ".join(parts)


_Handler = Callable[[dict, str, str], str | None]
_SPECIAL_HANDLERS: dict[str, _Handler] = {
    "product_type": _apply_product_type,
    "lifecycle_status": _apply_lifecycle_status,
    "ai_tops_basis": _apply_ai_tops_basis,
    "storage_gb": _apply_storage_gb,
    "hdmi": _apply_bool_field,
    "displayport": _apply_bool_field,
    "dimensions_raw": _apply_dimensions,
    "weight_g": _apply_weight_g,
    "compatible_modules": _apply_compatible_modules,
}


def apply_field(record: dict, canonical: str, raw_value: str) -> str | None:
    """Write normalized value(s) into ``record``; return the string stored, or ``None`` if unparsed."""
    if canonical in RANGE_TARGETS:
        return _apply_range_field(record, canonical, raw_value)
    if canonical in INT_FIELDS:
        return _apply_int_field(record, canonical, raw_value)
    if canonical in FLOAT_FIELDS:
        return _apply_float_field(record, canonical, raw_value)
    if canonical in TEXT_FIELDS:
        return _apply_text_field(record, canonical, raw_value)
    handler = _SPECIAL_HANDLERS.get(canonical)
    return handler(record, canonical, raw_value) if handler else None
