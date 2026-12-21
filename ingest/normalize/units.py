"""Deterministic value parsers. Each returns None when it cannot parse; never guesses."""
from __future__ import annotations

import re

NUM = r"[-+]?\d[\d,]*(?:\.\d+)?"
RANGE_RE = re.compile(rf"({NUM})\s*(?:–|-|—|to)\s*\+?({NUM})")
_NUM_RE = re.compile(NUM)


def _to_float(token: str) -> float:
    return float(token.replace(",", "").replace("+", ""))


def first_number(text: str) -> float | None:
    m = _NUM_RE.search(text or "")
    return _to_float(m.group(0)) if m else None


def first_int(text: str) -> int | None:
    v = first_number(text)
    return int(v) if v is not None else None


def parse_range(text: str) -> tuple[float, float] | None:
    m = RANGE_RE.search(text or "")
    if not m:
        return None
    lo, hi = _to_float(m.group(1)), _to_float(m.group(2))
    return (min(lo, hi), max(lo, hi))


def parse_bool(text: str) -> bool | None:
    t = (text or "").strip().lower()
    if t in {"yes", "y", "true", "✓", "supported"}:
        return True
    if t in {"no", "n", "false", "-", "not supported"}:
        return False
    return None


def parse_dimensions(text: str) -> tuple[float, float, float] | None:
    nums = [_to_float(t) for t in _NUM_RE.findall(text or "")]
    return (nums[0], nums[1], nums[2]) if len(nums) >= 3 else None


def parse_weight_g(text: str) -> float | None:
    v = first_number(text)
    if v is None:
        return None
    return v * 1000 if re.search(r"\bkg\b", text, re.I) else v


def parse_storage_gb(text: str) -> float | None:
    v = first_number(text)
    if v is None:
        return None
    return v * 1024 if re.search(r"\bTB\b", text, re.I) else v


def parse_basis(text: str) -> str:
    t = (text or "").lower()
    if "sparse" in t:
        return "sparse"
    if "dense" in t:
        return "dense"
    return "unknown"
