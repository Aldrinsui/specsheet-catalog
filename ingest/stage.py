"""Raw-only SHA-256 staging cache with atomic write-and-replace."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import re
import tempfile

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from ingest.records import RawRow

logger = logging.getLogger(__name__)

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _normalize_sha256(value: str) -> str:
    digest = value.strip().lower()
    if not _SHA256_RE.match(digest):
        raise ValueError(f"Invalid SHA-256 hex digest: {value!r}")
    return digest


class RawCacheEntry(BaseModel):
    """Cached raw extraction payload stored at ``staging/raw/<sha256>.json``.

    Stores only raw extracted rows and raw PDF metadata so normalization always
    reruns fresh from cache on every pipeline execution.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    sha256: str = Field(..., min_length=64, max_length=64)
    datasheet_filename: str = Field(..., min_length=1)
    page_count: int = Field(default=0, ge=0)
    extraction_method: str = Field(default="structured_table")
    warnings: list[str] = Field(default_factory=list)
    raw_rows: list[RawRow] = Field(default_factory=list)

    @field_validator("sha256")
    @classmethod
    def _validate_sha256(cls, value: str) -> str:
        return _normalize_sha256(value)


def cache_path_for(staging_dir: Path, sha256: str) -> Path:
    """Return the staging JSON path for a validated SHA-256 digest."""
    digest = _normalize_sha256(sha256)
    return Path(staging_dir) / f"{digest}.json"


def rebind_datasheet_filename(entry: RawCacheEntry, datasheet_filename: str) -> RawCacheEntry:
    """Return a copy of ``entry`` with ``datasheet_filename`` updated on entry and rows.

    Ensures deduplicated cache hits (identical PDF bytes under a different filename)
    retain accurate per-PDF provenance.
    """
    filename = datasheet_filename.strip()
    if not filename:
        raise ValueError("datasheet_filename must be non-empty")
    if entry.datasheet_filename == filename and all(
        row.datasheet_filename == filename for row in entry.raw_rows
    ):
        return entry
    updated_rows = [
        row
        if row.datasheet_filename == filename
        else row.model_copy(update={"datasheet_filename": filename})
        for row in entry.raw_rows
    ]
    return entry.model_copy(
        update={
            "datasheet_filename": filename,
            "raw_rows": updated_rows,
        }
    )


def load_raw_cache(
    staging_dir: Path,
    sha256: str,
    *,
    datasheet_filename: str | None = None,
) -> RawCacheEntry | None:
    """Load and validate a cached raw extraction, returning ``None`` on miss or corruption."""
    digest = _normalize_sha256(sha256)
    target = cache_path_for(staging_dir, digest)
    if not target.is_file():
        return None

    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
        entry = RawCacheEntry.model_validate(payload)
    except (json.JSONDecodeError, UnicodeDecodeError, ValidationError) as exc:
        logger.warning("Ignoring invalid raw cache file %s: %s", target, exc)
        return None

    if entry.sha256 != digest:
        logger.warning(
            "Ignoring raw cache file %s: digest mismatch (expected %s, got %s)",
            target,
            digest,
            entry.sha256,
        )
        return None

    if datasheet_filename is not None:
        entry = rebind_datasheet_filename(entry, datasheet_filename)
    return entry


def save_raw_cache(staging_dir: Path, entry: RawCacheEntry) -> Path:
    """Atomically write ``entry`` as JSON to ``staging_dir/<sha256>.json``."""
    dest_dir = Path(staging_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = cache_path_for(dest_dir, entry.sha256)
    serialized = json.dumps(entry.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n"

    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=dest_dir,
            prefix=f".{entry.sha256}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            handle.write(serialized)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise

    return target
