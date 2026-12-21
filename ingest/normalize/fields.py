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


def _set(record: dict, name: str, value) -> None:
    record[name] = value


def apply_field(record: dict, canonical: str, raw_value: str) -> str | None:
    """Write normalized value(s) into record. Return the string stored, or None if unparsed."""
    if canonical in RANGE_FIELD_NAMES:
        lo_name, hi_name = RANGE_TARGETS[canonical]
        rng = u.parse_range(raw_value)
        if rng is None:
            return None
        record[lo_name], record[hi_name] = rng
        if canonical in {"power_raw", "temp_op_raw"}:
            record[canonical] = raw_value
        if canonical == "power_raw":
            record["power_max_w"] = rng[1]  # envelope upper bound is the max power
        return f"{rng[0]}..{rng[1]}"
    if canonical in INT_FIELDS:
        v = u.first_int(raw_value)
        _set(record, canonical, v)
        return None if v is None else str(v)
    if canonical in FLOAT_FIELDS:
        v = u.first_number(raw_value)
        if canonical == "memory_gb" and v is None:
            return None
        if canonical == "memory_gb" and re.search(r"\bTB\b", raw_value, re.I):
            v = v * 1024
        if canonical == "ai_tops_int8_base":
            record["ai_tops_raw"] = raw_value
        _set(record, canonical, v)
        return None if v is None else str(v)
    if canonical in TEXT_FIELDS:
        _set(record, canonical, raw_value)
        return raw_value
    if canonical == "product_type":
        t = raw_value.lower()
        kind = "dev_kit" if ("developer" in t or "dev kit" in t or "board kit" in t) else \
               "module" if "module" in t else \
               "carrier_system" if ("carrier" in t or "system" in t) else "unknown"
        _set(record, "product_type", kind)
        return kind
    if canonical == "lifecycle_status":
        t = raw_value.lower()
        status = "EOL" if ("eol" in t or "end of life" in t or "discontinued" in t) else \
                 "Active" if "active" in t else "Unknown"
        _set(record, "lifecycle_status", status)
        return status
    if canonical == "ai_tops_basis":
        basis = u.parse_basis(raw_value)
        _set(record, "ai_tops_basis", basis)
        return basis
    if canonical == "memory_type":
        _set(record, "memory_type", raw_value.strip())
        return raw_value
    if canonical == "storage_gb":
        v = u.parse_storage_gb(raw_value)
        _set(record, "storage_gb", v)
        return None if v is None else str(v)
    if canonical == "memory_bw_gbps":
        v = u.first_number(raw_value)
        _set(record, "memory_bw_gbps", v)
        return None if v is None else str(v)
    if canonical == "hdmi" or canonical == "displayport":
        v = u.parse_bool(raw_value)
        _set(record, canonical, v)
        return None if v is None else str(v)
    if canonical == "dimensions_raw":
        dims = u.parse_dimensions(raw_value)
        record["dimensions_raw"] = raw_value
        if dims is None:
            return None
        record["length_mm"], record["width_mm"], record["height_mm"] = dims
        return f"{dims[0]}x{dims[1]}x{dims[2]}"
    if canonical == "weight_g":
        v = u.parse_weight_g(raw_value)
        _set(record, "weight_g", v)
        return None if v is None else str(v)
    if canonical == "compatible_modules":
        parts = [p.strip() for p in re.split(r"[,;]", raw_value) if p.strip()]
        record["compatible_modules"] = [re.sub(r"[^a-z0-9]+", "-", p.lower()).strip("-") for p in parts]
        return ", ".join(parts)
    return None
