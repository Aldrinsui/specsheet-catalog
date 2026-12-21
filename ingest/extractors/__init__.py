"""Deterministic PDF extractors returning typed RawRow records."""

from ingest.extractors.structured import (
    StructuredExtractionResult,
    extract_structured_rows,
)

__all__ = [
    "StructuredExtractionResult",
    "extract_structured_rows",
]
