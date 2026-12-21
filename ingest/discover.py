"""Deterministic PDF discovery and SHA-256 content hashing."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path

_HASH_CHUNK_SIZE = 65536


@dataclass(frozen=True)
class DiscoveredPDF:
    """Metadata for a single discovered datasheet PDF."""

    path: Path
    filename: str
    sha256: str
    size_bytes: int


def compute_sha256(path: Path, chunk_size: int = _HASH_CHUNK_SIZE) -> str:
    """Compute the lowercase SHA-256 hex digest for a file without loading it all into memory."""
    if chunk_size <= 0:
        raise ValueError(f"chunk_size must be positive, got {chunk_size}")
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def discover_pdfs(input_dir: Path, *, recursive: bool = False) -> list[DiscoveredPDF]:
    """Discover PDF files under ``input_dir`` sorted deterministically by name.

    Matches ``.pdf`` case-insensitively and ignores macOS AppleDouble sidecar files (``._*``).
    """
    resolved_dir = Path(input_dir).resolve()
    if not resolved_dir.exists():
        raise FileNotFoundError(f"Input directory does not exist: {resolved_dir}")
    if not resolved_dir.is_dir():
        raise NotADirectoryError(f"Input path is not a directory: {resolved_dir}")

    candidates = resolved_dir.rglob("*") if recursive else resolved_dir.iterdir()
    pdf_paths = [
        path.resolve()
        for path in candidates
        if path.is_file()
        and path.suffix.lower() == ".pdf"
        and not path.name.startswith("._")
    ]
    pdf_paths.sort(
        key=lambda p: (
            p.relative_to(resolved_dir).as_posix().lower(),
            p.relative_to(resolved_dir).as_posix(),
        )
    )

    discovered: list[DiscoveredPDF] = []
    for pdf_path in pdf_paths:
        discovered.append(
            DiscoveredPDF(
                path=pdf_path,
                filename=pdf_path.name,
                sha256=compute_sha256(pdf_path),
                size_bytes=pdf_path.stat().st_size,
            )
        )
    return discovered
