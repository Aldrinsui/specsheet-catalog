"""Write the three-sheet workbook plus the unmapped-label CSV and run report."""
from __future__ import annotations

import csv
import os
from pathlib import Path
from typing import Any

import xlsxwriter

from ingest.records import AuditRecord, ProductRecord, ValueRecord

_HEADER_STYLE = {"bold": True, "bg_color": "#DDEBF7", "border": 1}
_MIN_COL_WIDTH = 12
_MAX_COL_WIDTH = 40
_TOP_UNMAPPED_LIMIT = 15


def _format_cell_value(value: Any) -> Any:
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return "" if value is None else value


def _md_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ")


def _format_audit_row(audit: AuditRecord) -> dict[str, Any]:
    row = audit.model_dump(mode="json")
    row["product_ids"] = ", ".join(audit.product_ids)
    row["missing_core_fields"] = ", ".join(audit.missing_core_fields)
    row["warnings"] = "; ".join(audit.warnings)
    return row


def _write_sheet(
    workbook: xlsxwriter.Workbook,
    sheet_name: str,
    headers: list[str],
    rows: list[dict[str, Any]],
) -> None:
    worksheet = workbook.add_worksheet(sheet_name)
    header_format = workbook.add_format(_HEADER_STYLE)
    for col_idx, header in enumerate(headers):
        worksheet.write(0, col_idx, header, header_format)
        col_width = max(_MIN_COL_WIDTH, min(_MAX_COL_WIDTH, len(header) + 4))
        worksheet.set_column(col_idx, col_idx, col_width)
    for row_idx, row in enumerate(rows, start=1):
        for col_idx, header in enumerate(headers):
            worksheet.write(row_idx, col_idx, _format_cell_value(row.get(header, "")))
    worksheet.freeze_panes(1, 0)
    worksheet.autofilter(0, 0, max(len(rows), 1), len(headers) - 1)


def write_workbook(
    path: Path,
    products: list[ProductRecord],
    sources: list[ValueRecord],
    audits: list[AuditRecord],
) -> None:
    """Write the ``Catalog``, ``Sources``, and ``Audit`` sheets atomically to ``path``."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(f"{path.name}.tmp")
    workbook = xlsxwriter.Workbook(str(temp_path))
    _write_sheet(
        workbook,
        "Catalog",
        list(ProductRecord.model_fields),
        [product.to_excel_row() for product in products],
    )
    _write_sheet(
        workbook,
        "Sources",
        list(ValueRecord.model_fields),
        [source.model_dump(mode="json") for source in sources],
    )
    _write_sheet(
        workbook,
        "Audit",
        list(AuditRecord.model_fields),
        [_format_audit_row(audit) for audit in audits],
    )
    workbook.close()
    os.replace(temp_path, path)


def write_unmapped(path: Path, unmapped: dict[str, dict]) -> None:
    """Write unmapped labels atomically sorted by descending occurrence count, then label."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(f"{path.name}.tmp")
    ranked = sorted(unmapped.items(), key=lambda item: (-item[1]["occurrence_count"], item[0]))
    with temp_path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(["raw_label", "occurrence_count", "product_count", "sample_value", "sample_pdf", "page"])
        for raw_label, stats in ranked:
            writer.writerow(
                [
                    raw_label,
                    stats["occurrence_count"],
                    len(stats["products"]),
                    stats["sample_value"],
                    stats["sample_pdf"],
                    stats["page"],
                ]
            )
    os.replace(temp_path, path)


def write_run_report(path: Path, summary: dict) -> None:
    """Write a markdown summary report atomically of run counts, PDF statuses, and top unmapped labels."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(f"{path.name}.tmp")
    lines = [
        "# Run report",
        "",
        f"- PDFs discovered: {summary['discovered']}",
        f"- Cache hits: {summary['cache_hits']}  |  fresh extractions: {summary['fresh']}",
        f"- Products written: {summary['products']}  |  FAILED PDFs: {summary['failed']}",
        f"- Reconciliation: {summary['reconciliation']}",
        "",
        "## Status per PDF",
        "",
        "| datasheet | status | product_id | raw rows | mapped | unmapped labels | missing core fields | notes |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for audit in summary["audits"]:
        notes = "; ".join(audit.warnings + ([audit.error_message] if audit.error_message else []))
        lines.append(
            f"| {_md_cell(audit.datasheet_filename)} | {audit.status.value} | "
            f"{_md_cell(', '.join(audit.product_ids) or '-')} | "
            f"{audit.raw_rows_count} | {audit.mapped_fields_count} | {audit.unmapped_labels_count} | "
            f"{_md_cell(', '.join(audit.missing_core_fields) or '-')} | {_md_cell(notes or '-')} |"
        )
    lines += ["", "## Top unmapped labels", "", "| label | occurrences | products |", "|---|---|---|"]
    top_unmapped = sorted(
        summary["unmapped"].items(),
        key=lambda item: -item[1]["occurrence_count"],
    )[:_TOP_UNMAPPED_LIMIT]
    for raw_label, stats in top_unmapped:
        lines.append(f"| {_md_cell(raw_label)} | {stats['occurrence_count']} | {len(stats['products'])} |")
    temp_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(temp_path, path)
