"""Deterministic pdfplumber extraction for ``Spec type | Attribute | Value`` tables."""
from __future__ import annotations

from pathlib import Path

import pdfplumber

EXTRACTOR_VERSION = "1"
HEADER_TOKEN = "Spec type"
_MIN_COLUMNS = 3
_EXTRACTION_METHOD = "structured_table"


def _normalize_cell(cell: str | None) -> str:
    """Collapse internal whitespace and line breaks inside a table cell."""
    return " ".join((cell or "").split())


def _extract_first_nonempty_line(page: pdfplumber.page.Page) -> str:
    text = page.extract_text() or ""
    return next((line.strip() for line in text.splitlines() if line.strip()), "")


def extract_pdf(path: Path) -> dict:
    """Return raw extraction for one PDF: rows plus page count and title line."""
    rows: list[dict] = []
    with pdfplumber.open(path) as pdf:
        page_count = len(pdf.pages)
        title = _extract_first_nonempty_line(pdf.pages[0])
        for page_number, page in enumerate(pdf.pages, start=1):
            for table in page.extract_tables():
                for table_row in table:
                    if not table_row or len(table_row) < _MIN_COLUMNS:
                        continue
                    section, raw_label, raw_value = (
                        _normalize_cell(cell) for cell in table_row[:_MIN_COLUMNS]
                    )
                    # Skip repeated table headers and rows without an attribute label.
                    if section == HEADER_TOKEN or not raw_label:
                        continue
                    rows.append(
                        {
                            "page_number": page_number,
                            "section": section,
                            "raw_label": raw_label,
                            "raw_value": raw_value,
                            "extraction_method": _EXTRACTION_METHOD,
                        }
                    )
    return {"page_count": page_count, "title": title, "rows": rows}
