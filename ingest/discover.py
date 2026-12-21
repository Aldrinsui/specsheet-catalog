"""Find datasheet PDFs and compute SHA-256 hashes for the raw extraction cache."""
from __future__ import annotations

import hashlib
from pathlib import Path

_HASH_CHUNK_BYTES = 1 << 16  # 64 KiB streaming read size


def discover(input_dir: Path) -> list[Path]:
    """Return sorted PDF files directly inside ``input_dir`` (case-insensitive extension)."""
    if not input_dir.is_dir():
        return []
    return sorted(
        path for path in input_dir.iterdir() if path.is_file() and path.suffix.lower() == ".pdf"
    )


def sha256_file(path: Path) -> str:
    """Return the hex SHA-256 digest of ``path`` by streaming in fixed chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as pdf_file:
        for chunk in iter(lambda: pdf_file.read(_HASH_CHUNK_BYTES), b""):
            digest.update(chunk)
    return digest.hexdigest()
