"""Raw-only cache: staging/raw/<sha256>_v<version>.json. Atomic writes; corrupt/stale files are deleted."""
from __future__ import annotations

import os
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ingest.extractors.structured import EXTRACTOR_VERSION
from ingest.records import RawRow


class RawBundle(BaseModel):
    """Cached raw extraction output for a single datasheet PDF."""

    model_config = ConfigDict(extra="forbid")

    datasheet_filename: str
    sha256: str
    extractor_version: str = EXTRACTOR_VERSION
    page_count: int = Field(ge=0)
    title: str = ""
    rows: list[RawRow]
    warnings: list[str] = Field(default_factory=list)


def _cache_path(staging_dir: Path, sha256: str, extractor_version: str = EXTRACTOR_VERSION) -> Path:
    return staging_dir / f"{sha256}_v{extractor_version}.json"


def write_raw(staging_dir: Path, bundle: RawBundle) -> None:
    """Write ``bundle`` atomically via a sibling temp file and ``os.replace``."""
    staging_dir.mkdir(parents=True, exist_ok=True)
    cache_path = _cache_path(staging_dir, bundle.sha256, bundle.extractor_version)
    temp_path = cache_path.with_suffix(".json.tmp")
    temp_path.write_text(bundle.model_dump_json(indent=1), encoding="utf-8")
    os.replace(temp_path, cache_path)


def read_raw(
    staging_dir: Path,
    sha256: str,
    extractor_version: str = EXTRACTOR_VERSION,
) -> RawBundle | None:
    """Load a cached bundle matching ``sha256`` and ``extractor_version``, or delete stale/corrupt files."""
    cache_path = _cache_path(staging_dir, sha256, extractor_version)
    if not cache_path.exists():
        return None
    try:
        bundle = RawBundle.model_validate_json(cache_path.read_text(encoding="utf-8"))
    except (ValidationError, ValueError, OSError):
        # Corrupt cache entry: remove it so the caller re-extracts the PDF.
        cache_path.unlink(missing_ok=True)
        return None
    if bundle.sha256 != sha256 or bundle.extractor_version != extractor_version:
        cache_path.unlink(missing_ok=True)
        return None
    return bundle
