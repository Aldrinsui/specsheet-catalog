"""Structured table extractor built on pdfplumber (no AI libraries)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pdfplumber

from ingest.records import RawRow

_THREE_COL_HEADERS = {
    ("spec type", "attribute", "value"),
    ("category", "attribute", "value"),
    ("section", "attribute", "value"),
}
_TWO_COL_HEADERS = {
    ("attribute", "value"),
    ("parameter", "value"),
    ("specification", "value"),
}


@dataclass(frozen=True)
class StructuredExtractionResult:
    """Output of structured table extraction for a single datasheet PDF."""

    rows: list[RawRow]
    page_count: int
    table_rows_count: int
    extraction_method: str = "structured_table"
    warnings: list[str] = field(default_factory=list)


def _clean_cell(value: Any) -> str:
    """Collapse internal line wraps and repeated whitespace into single spaces."""
    if value is None:
        return ""
    return " ".join(str(value).split())


def _is_header_row(cells: list[str]) -> bool:
    """Return True when a row matches a known table column header."""
    lowered = tuple(cell.lower() for cell in cells)
    if len(lowered) == 3 and lowered in _THREE_COL_HEADERS:
        return True
    if len(lowered) == 2 and lowered in _TWO_COL_HEADERS:
        return True
    return False


def _extract_page_header_rows(
    page: pdfplumber.page.Page,
    datasheet_filename: str,
    table_top: float,
) -> list[RawRow]:
    """Extract page-1 product title and summary text appearing above the first spec table."""
    if table_top <= 0:
        return []

    crop_box = (0, 0, page.width, min(table_top, page.height))
    header_text = page.crop(crop_box).extract_text() or ""
    lines = [
        cleaned
        for raw_line in header_text.splitlines()
        if (cleaned := _clean_cell(raw_line)) and cleaned.lower() != "specifications"
    ]
    if not lines:
        return []

    rows = [
        RawRow(
            datasheet_filename=datasheet_filename,
            page_number=1,
            section="Header",
            raw_label="Product Name",
            raw_value=lines[0],
            extraction_method="page_header",
        )
    ]
    if len(lines) > 1:
        rows.append(
            RawRow(
                datasheet_filename=datasheet_filename,
                page_number=1,
                section="Header",
                raw_label="Summary",
                raw_value=" ".join(lines[1:]),
                extraction_method="page_header",
            )
        )
    return rows


def extract_structured_rows(
    pdf_path: Path,
    *,
    datasheet_filename: str | None = None,
    include_page_header: bool = True,
) -> StructuredExtractionResult:
    """Extract raw specification rows from structured tables in ``pdf_path``."""
    resolved_path = Path(pdf_path)
    filename = (datasheet_filename or resolved_path.name).strip()
    if not filename:
        raise ValueError("datasheet_filename must be non-empty")

    table_rows: list[RawRow] = []
    header_rows: list[RawRow] = []
    warnings: list[str] = []

    with pdfplumber.open(resolved_path) as pdf:
        page_count = len(pdf.pages)
        for page_number, page in enumerate(pdf.pages, start=1):
            found_tables = page.find_tables()
            if page_number == 1 and include_page_header and found_tables:
                first_top = min(table.bbox[1] for table in found_tables)
                header_rows = _extract_page_header_rows(page, filename, first_top)

            if not found_tables:
                warnings.append(f"p{page_number}: no structured tables detected")
                continue

            for table_index, table in enumerate(found_tables, start=1):
                raw_table = table.extract() or []
                last_section = ""
                for row_index, raw_cells in enumerate(raw_table, start=1):
                    cells = [_clean_cell(cell) for cell in raw_cells]
                    if not any(cells):
                        continue
                    if _is_header_row(cells):
                        continue

                    if len(cells) == 3:
                        section, raw_label, raw_value = cells
                        if not section and last_section and raw_label:
                            section = last_section
                        elif section:
                            last_section = section
                    elif len(cells) == 2:
                        section = ""
                        raw_label, raw_value = cells
                    elif len(cells) > 3:
                        section, raw_label = cells[0], cells[1]
                        raw_value = " ".join(cell for cell in cells[2:] if cell)
                        if not section and last_section and raw_label:
                            section = last_section
                        elif section:
                            last_section = section
                        warnings.append(
                            f"p{page_number} table {table_index} row {row_index}: "
                            f"expected 2-3 columns, got {len(cells)}; joined trailing cells"
                        )
                    else:
                        warnings.append(
                            f"p{page_number} table {table_index} row {row_index}: "
                            f"skipped single-column row {cells[0]!r}"
                        )
                        continue

                    if not raw_label:
                        if raw_value:
                            warnings.append(
                                f"p{page_number} table {table_index} row {row_index}: "
                                f"skipped row with empty label and value {raw_value!r}"
                            )
                        continue

                    table_rows.append(
                        RawRow(
                            datasheet_filename=filename,
                            page_number=page_number,
                            section=section,
                            raw_label=raw_label,
                            raw_value=raw_value,
                            extraction_method="structured_table",
                        )
                    )

    if not table_rows:
        warnings.append("no structured table rows extracted")
        return StructuredExtractionResult(
            rows=[],
            page_count=page_count,
            table_rows_count=0,
            extraction_method="structured_table",
            warnings=warnings,
        )

    combined_rows = [*header_rows, *table_rows]
    return StructuredExtractionResult(
        rows=combined_rows,
        page_count=page_count,
        table_rows_count=len(table_rows),
        extraction_method="structured_table",
        warnings=warnings,
    )
