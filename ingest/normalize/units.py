"""Deterministic value parsers. Each returns None when it cannot parse; never guesses."""
from __future__ import annotations

import re

NUM = r"[−+-]?\d[\d,]*(?:\.\d+)?"
RANGE_RE = re.compile(rf"({NUM})\s*(?:–|-|—|~|to)\s*\+?({NUM})")
_NUM_RE = re.compile(NUM)
_INT_RE = re.compile(r"(?<!\.)\b([−+-]?\d[\d,]*)\b(?!\.\d)")
_DIMS_RE = re.compile(rf"({NUM})\s*[×xX*]\s*({NUM})\s*[×xX*]\s*({NUM})")
_KG_RE = re.compile(r"\bkg\b", re.I)
_LB_RE = re.compile(r"\b(?:lbs?|pounds?)\b", re.I)
_OZ_RE = re.compile(r"\boz\b", re.I)
_TB_RE = re.compile(r"\bTB\b", re.I)
_MB_RE = re.compile(r"\bMB\b", re.I)

_GRAMS_PER_KG = 1000.0
_GRAMS_PER_LB = 453.59237
_GRAMS_PER_OZ = 28.349523125
_GB_PER_TB = 1024.0

_TRUE_TOKENS = {"yes", "y", "true", "✓", "supported"}
_FALSE_TOKENS = {"no", "n", "false", "-", "not supported"}
_TRUE_PREFIX_RE = re.compile(r"^(?:yes|true|supported)\s*(?:[,(]|$)", re.I)
_FALSE_PREFIX_RE = re.compile(r"^(?:no|false|not supported)\s*(?:[,(]|$)", re.I)


def _to_float(token: str) -> float:
    return float(token.replace("−", "-").replace(",", "").replace("+", ""))


def first_number(text: str) -> float | None:
    """Extract the first signed or comma-grouped number in ``text``."""
    match = _NUM_RE.search(text or "")
    return _to_float(match.group(0)) if match else None


def first_int(text: str) -> int | None:
    """Extract the first whole integer token in ``text`` without truncating decimals."""
    match = _INT_RE.search(text or "")
    return int(_to_float(match.group(1))) if match else None


def parse_range(text: str) -> tuple[float, float] | None:
    """Parse a two-endpoint range (dash, en/em dash, ``~``, or ``to``) sorted as ``(min, max)``."""
    match = RANGE_RE.search(text or "")
    if not match:
        return None
    low, high = _to_float(match.group(1)), _to_float(match.group(2))
    return (min(low, high), max(low, high))


def parse_bool(text: str) -> bool | None:
    """Parse an explicit boolean token or qualified ``Yes (...)`` / ``No (...)`` prefix."""
    normalized = (text or "").strip().lower()
    if normalized in _TRUE_TOKENS or _TRUE_PREFIX_RE.match(normalized):
        return True
    if normalized in _FALSE_TOKENS or _FALSE_PREFIX_RE.match(normalized):
        return False
    return None


def parse_dimensions(text: str) -> tuple[float, float, float] | None:
    """Return three axis measurements separated by ``×``, ``x``, or ``*``."""
    match = _DIMS_RE.search(text or "")
    if not match:
        return None
    return (_to_float(match.group(1)), _to_float(match.group(2)), _to_float(match.group(3)))


def parse_weight_g(text: str) -> float | None:
    """Parse weight in grams, converting ``kg``, ``lb``, and ``oz`` values."""
    value = first_number(text)
    if value is None:
        return None
    if _KG_RE.search(text):
        return value * _GRAMS_PER_KG
    if _LB_RE.search(text):
        return round(value * _GRAMS_PER_LB, 2)
    if _OZ_RE.search(text):
        return round(value * _GRAMS_PER_OZ, 2)
    return value


def parse_capacity_gb(text: str) -> float | None:
    """Parse memory or storage capacity in GB, converting ``TB`` and ``MB``."""
    value = first_number(text)
    if value is None:
        return None
    if _TB_RE.search(text):
        return value * _GB_PER_TB
    if _MB_RE.search(text):
        return value / _GB_PER_TB
    return value


def parse_storage_gb(text: str) -> float | None:
    """Parse storage capacity in GB (alias for :func:`parse_capacity_gb`)."""
    return parse_capacity_gb(text)


def parse_basis(text: str) -> str:
    """Classify AI TOPS basis as ``sparse``, ``dense``, or ``unknown`` (never guesses on ambiguity)."""
    lowered = (text or "").lower()
    has_sparse = "sparse" in lowered
    has_dense = "dense" in lowered
    if has_sparse and has_dense:
        return "unknown"
    if has_sparse:
        return "sparse"
    if has_dense:
        return "dense"
    return "unknown"
