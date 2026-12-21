"""Deterministic value parsers. Each returns None when it cannot parse; never guesses."""
from __future__ import annotations

import re

NUM = r"[-+]?\d[\d,]*(?:\.\d+)?"
RANGE_RE = re.compile(rf"({NUM})\s*(?:–|-|—|to)\s*\+?({NUM})")
_NUM_RE = re.compile(NUM)
_KG_RE = re.compile(r"\bkg\b", re.I)
_TB_RE = re.compile(r"\bTB\b", re.I)

_GRAMS_PER_KG = 1000
_GB_PER_TB = 1024

_TRUE_TOKENS = {"yes", "y", "true", "✓", "supported"}
_FALSE_TOKENS = {"no", "n", "false", "-", "not supported"}


def _to_float(token: str) -> float:
    return float(token.replace(",", "").replace("+", ""))


def first_number(text: str) -> float | None:
    """Extract the first signed or comma-grouped number in ``text``."""
    match = _NUM_RE.search(text or "")
    return _to_float(match.group(0)) if match else None


def first_int(text: str) -> int | None:
    """Extract the first number in ``text`` truncated to ``int``."""
    value = first_number(text)
    return int(value) if value is not None else None


def parse_range(text: str) -> tuple[float, float] | None:
    """Parse a two-endpoint range (dash, en/em dash, or ``to``) sorted as ``(min, max)``."""
    match = RANGE_RE.search(text or "")
    if not match:
        return None
    low, high = _to_float(match.group(1)), _to_float(match.group(2))
    return (min(low, high), max(low, high))


def parse_bool(text: str) -> bool | None:
    """Parse an explicit boolean token; return ``None`` for ambiguous text."""
    normalized = (text or "").strip().lower()
    if normalized in _TRUE_TOKENS:
        return True
    if normalized in _FALSE_TOKENS:
        return False
    return None


def parse_dimensions(text: str) -> tuple[float, float, float] | None:
    """Return the first three numeric measurements in ``text`` (handles ``×`` or ``x``)."""
    numbers = [_to_float(token) for token in _NUM_RE.findall(text or "")]
    return (numbers[0], numbers[1], numbers[2]) if len(numbers) >= 3 else None


def parse_weight_g(text: str) -> float | None:
    """Parse weight in grams, converting ``kg`` values by 1,000."""
    value = first_number(text)
    if value is None:
        return None
    return value * _GRAMS_PER_KG if _KG_RE.search(text) else value


def parse_storage_gb(text: str) -> float | None:
    """Parse storage capacity in GB, converting ``TB`` values by 1,024."""
    value = first_number(text)
    if value is None:
        return None
    return value * _GB_PER_TB if _TB_RE.search(text) else value


def parse_basis(text: str) -> str:
    """Classify AI TOPS basis as ``sparse``, ``dense``, or ``unknown``."""
    lowered = (text or "").lower()
    if "sparse" in lowered:
        return "sparse"
    if "dense" in lowered:
        return "dense"
    return "unknown"
