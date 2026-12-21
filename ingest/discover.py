"""Find datasheet PDFs and hash them. Hash keys the raw extraction cache."""
from __future__ import annotations

import hashlib
from pathlib import Path


def discover(input_dir: Path) -> list[Path]:
    return sorted(p for p in input_dir.glob("*.pdf") if p.is_file())


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()
