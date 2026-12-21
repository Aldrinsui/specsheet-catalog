"""Raw-only cache: staging/raw/<sha256>.json. Atomic writes; corrupt files are deleted."""
from __future__ import annotations

import os
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ingest.records import RawRow


class RawBundle(BaseModel):
    """Cached raw extraction output for a single datasheet PDF."""

    model_config = ConfigDict(extra="forbid")

    datasheet_filename: str
    sha256: str
    page_count: int = Field(ge=0)
    title: str = ""
    rows: list[RawRow]


def _cache_path(staging_dir: Path, sha256: str) -> Path:
    return staging_dir / f"{sha256}.json"


def write_raw(staging_dir: Path, bundle: RawBundle) -> None:
    """Write ``bundle`` atomically via a sibling temp file and ``os.replace``."""
    staging_dir.mkdir(parents=True, exist_ok=True)
    cache_path = _cache_path(staging_dir, bundle.sha256)
    temp_path = cache_path.with_suffix(".json.tmp")
    temp_path.write_text(bundle.model_dump_json(indent=1), encoding="utf-8")
    os.replace(temp_path, cache_path)


def read_raw(staging_dir: Path, sha256: str) -> RawBundle | None:
    """Load a cached bundle, or delete corrupt cache files and return ``None``."""
    cache_path = _cache_path(staging_dir, sha256)
    if not cache_path.exists():
        return None
    try:
        return RawBundle.model_validate_json(cache_path.read_text(encoding="utf-8"))
    except (ValidationError, ValueError, OSError):
        # Corrupt cache entry: remove it so the caller re-extracts the PDF.
        cache_path.unlink(missing_ok=True)
        return None
