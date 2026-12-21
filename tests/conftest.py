"""Shared pytest helpers for golden fixture verification and resilience tests."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET
import zipfile

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = REPO_ROOT / "config"
GOLDEN_DIR = Path(__file__).resolve().parent / "golden"
DATASHEETS_ENV_VAR = "RAPIDFLARE_DATASHEETS_DIR"

_XLSX_NS = {"main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
_REL_NS = {"rel": "http://schemas.openxmlformats.org/package/2006/relationships"}


def get_datasheets_dir() -> Path:
    """Resolve the datasheets directory without hardcoding machine-specific paths."""
    override = os.environ.get(DATASHEETS_ENV_VAR)
    if override is not None:
        return Path(override)
    return REPO_ROOT / "data" / "datasheets"


def require_datasheet(filename: str) -> Path:
    """Return path to a PDF datasheet, or skip cleanly when PDFs are absent."""
    datasheets_dir = get_datasheets_dir()
    pdf_path = datasheets_dir / filename
    if not pdf_path.is_file():
        pytest.skip(
            f"PDF datasheet absent: {filename} not found in {datasheets_dir}. "
            f"Place PDFs in data/datasheets/ or set {DATASHEETS_ENV_VAR}."
        )
    return pdf_path


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def collapse_ws(text: str | None) -> str:
    """Collapse internal line wraps and repeated whitespace to single spaces."""
    if not text:
        return ""
    return " ".join(text.split())


def load_golden_fixtures() -> list[dict[str, Any]]:
    """Load all hand-verified golden JSON fixtures sorted by filename."""
    fixtures: list[dict[str, Any]] = []
    for path in sorted(GOLDEN_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        data["_fixture_path"] = path
        fixtures.append(data)
    return fixtures


def _col_index(cell_ref: str) -> int:
    """Convert an Excel cell reference like 'AB12' to a 0-based column index."""
    idx = 0
    for ch in cell_ref:
        if ch.isalpha():
            idx = idx * 26 + (ord(ch.upper()) - ord("A") + 1)
        else:
            break
    return max(idx - 1, 0)


def read_xlsx_sheets(xlsx_path: Path) -> dict[str, list[dict[str, str]]]:
    """Read an .xlsx workbook into {sheet_name: [row_dict, ...]} using stdlib only."""
    with zipfile.ZipFile(xlsx_path) as zf:
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            sst_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in sst_root.findall("main:si", _XLSX_NS):
                parts = [t.text or "" for t in si.findall(".//main:t", _XLSX_NS)]
                shared_strings.append("".join(parts))

        rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        rel_targets = {
            rel.attrib["Id"]: rel.attrib["Target"].lstrip("/")
            for rel in rels_root.findall("rel:Relationship", _REL_NS)
        }

        wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
        sheets: dict[str, list[dict[str, str]]] = {}
        rid_attr = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"

        for sheet_el in wb_root.findall(".//main:sheets/main:sheet", _XLSX_NS):
            name = sheet_el.attrib["name"]
            rid = sheet_el.attrib[rid_attr]
            target = rel_targets[rid]
            if not target.startswith("xl/"):
                target = f"xl/{target}"

            ws_root = ET.fromstring(zf.read(target))
            raw_rows: list[list[str]] = []
            for row_el in ws_root.findall(".//main:sheetData/main:row", _XLSX_NS):
                cells: dict[int, str] = {}
                max_col = -1
                for cell_el in row_el.findall("main:c", _XLSX_NS):
                    col = _col_index(cell_el.attrib.get("r", "A1"))
                    max_col = max(max_col, col)
                    ctype = cell_el.attrib.get("t", "")
                    if ctype == "inlineStr":
                        parts = [t.text or "" for t in cell_el.findall(".//main:t", _XLSX_NS)]
                        value = "".join(parts)
                    else:
                        v_el = cell_el.find("main:v", _XLSX_NS)
                        raw_val = v_el.text if v_el is not None and v_el.text is not None else ""
                        if ctype == "s" and raw_val != "":
                            value = shared_strings[int(raw_val)]
                        elif ctype == "b":
                            value = "true" if raw_val == "1" else "false"
                        else:
                            value = raw_val
                    cells[col] = value
                if max_col >= 0:
                    raw_rows.append([cells.get(i, "") for i in range(max_col + 1)])

            if not raw_rows:
                sheets[name] = []
                continue

            headers = raw_rows[0]
            rows: list[dict[str, str]] = []
            for row in raw_rows[1:]:
                padded = row + [""] * (len(headers) - len(row))
                rows.append({headers[i]: padded[i] for i in range(len(headers))})
            sheets[name] = rows

    return sheets
