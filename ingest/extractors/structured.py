"""Deterministic pdfplumber extraction for ``Spec type | Attribute | Value`` tables."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pdfplumber

EXTRACTOR_VERSION = "2"
HEADER_TOKEN = "Spec type"
_MIN_COLUMNS = 3
_EXTRACTION_METHOD = "structured_table"


def _normalize_cell(cell: str | None) -> str:
    """Collapse internal whitespace and line breaks inside a table cell."""
    return " ".join((cell or "").split())


def _extract_first_nonempty_line(page: pdfplumber.page.Page) -> str:
    text = page.extract_text() or ""
    return next((line.strip() for line in text.splitlines() if line.strip()), "")


def _format_drop_warnings(
    dropped_short_rows: int,
    dropped_extra_cells: int,
    dropped_blank_labels: int,
) -> list[str]:
    warnings: list[str] = []
    if dropped_short_rows:
        warnings.append(f"dropped {dropped_short_rows} row(s) with fewer than {_MIN_COLUMNS} cells")
    if dropped_extra_cells:
        warnings.append(f"dropped extra cell(s) past column {_MIN_COLUMNS} on {dropped_extra_cells} row(s)")
    if dropped_blank_labels:
        warnings.append(f"dropped {dropped_blank_labels} row(s) with blank attribute label")
    return warnings


def extract_pdf(path: Path) -> dict:
    """Return raw extraction for one PDF: rows, page count, title line, and structural warnings."""
    rows: list[dict] = []
    dropped_short_rows = 0
    dropped_extra_cells = 0
    dropped_blank_labels = 0

    with pdfplumber.open(path) as pdf:
        page_count = len(pdf.pages)
        title = _extract_first_nonempty_line(pdf.pages[0]) if page_count else ""
        for page_number, page in enumerate(pdf.pages, start=1):
            for table in page.extract_tables():
                for table_row in table:
                    if not table_row or len(table_row) < _MIN_COLUMNS:
                        dropped_short_rows += 1
                        continue
                    if len(table_row) > _MIN_COLUMNS and any(
                        _normalize_cell(cell) for cell in table_row[_MIN_COLUMNS:]
                    ):
                        dropped_extra_cells += 1
                    section, raw_label, raw_value = (
                        _normalize_cell(cell) for cell in table_row[:_MIN_COLUMNS]
                    )
                    if section == HEADER_TOKEN:
                        continue
                    if not raw_label:
                        if section or raw_value:
                            dropped_blank_labels += 1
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

    warnings = _format_drop_warnings(dropped_short_rows, dropped_extra_cells, dropped_blank_labels)
    return {"page_count": page_count, "title": title, "rows": rows, "warnings": warnings}


if __name__ == "__main__":
    try:
        payload = {"ok": True, **extract_pdf(Path(sys.argv[1]))}
    except Exception as exc:  # isolate single-PDF failures for the parent coordinator
        payload = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    print(json.dumps(payload))
