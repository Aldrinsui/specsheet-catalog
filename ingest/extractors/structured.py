"""pdfplumber table extraction of the Spec type | Attribute | Value layout (deterministic)."""
from __future__ import annotations

from pathlib import Path

import pdfplumber

HEADER_TOKEN = "Spec type"


def _clean(cell: str | None) -> str:
    return " ".join((cell or "").split())


def extract_pdf(path: Path) -> dict:
    """Return raw extraction for one PDF: rows plus page count and title line."""
    rows: list[dict] = []
    with pdfplumber.open(path) as pdf:
        page_count = len(pdf.pages)
        first_text = pdf.pages[0].extract_text() or ""
        title = next((ln.strip() for ln in first_text.splitlines() if ln.strip()), "")
        for page_no, page in enumerate(pdf.pages, start=1):
            for table in page.extract_tables():
                for cells in table:
                    if not cells or len(cells) < 3:
                        continue
                    section, label, value = (_clean(c) for c in cells[:3])
                    if section == HEADER_TOKEN or not label:
                        continue
                    rows.append(
                        {
                            "page_number": page_no,
                            "section": section,
                            "raw_label": label,
                            "raw_value": value,
                            "extraction_method": "structured_table",
                        }
                    )
    return {"page_count": page_count, "title": title, "rows": rows}
