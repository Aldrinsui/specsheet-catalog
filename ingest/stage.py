"""Raw-only cache: staging/raw/<sha256>.json. Atomic writes; corrupt files are deleted."""
from __future__ import annotations

import json
import os
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ingest.records import RawRow


class RawBundle(BaseModel):
    model_config = ConfigDict(extra="forbid")

    datasheet_filename: str
    sha256: str
    page_count: int = Field(ge=0)
    title: str = ""
    rows: list[RawRow]


def _path(staging_dir: Path, sha: str) -> Path:
    return staging_dir / f"{sha}.json"


def write_raw(staging_dir: Path, bundle: RawBundle) -> None:
    staging_dir.mkdir(parents=True, exist_ok=True)
    target = _path(staging_dir, bundle.sha256)
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(bundle.model_dump_json(indent=1), encoding="utf-8")
    os.replace(tmp, target)


def read_raw(staging_dir: Path, sha: str) -> RawBundle | None:
    target = _path(staging_dir, sha)
    if not target.exists():
        return None
    try:
        return RawBundle.model_validate_json(target.read_text(encoding="utf-8"))
    except (ValidationError, ValueError, OSError):
        target.unlink(missing_ok=True)  # corrupt cache: delete, caller re-extracts
        return None
