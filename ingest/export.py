"""Write the three-sheet workbook plus the unmapped-label CSV and run report."""
from __future__ import annotations

import csv
from pathlib import Path

import xlsxwriter

from ingest.records import AuditRecord, ProductRecord, ValueRecord


def _write_sheet(wb, name: str, headers: list[str], rows: list[dict]) -> None:
    ws = wb.add_worksheet(name)
    bold = wb.add_format({"bold": True, "bg_color": "#DDEBF7", "border": 1})
    for col, h in enumerate(headers):
        ws.write(0, col, h, bold)
        ws.set_column(col, col, max(12, min(40, len(h) + 4)))
    for r, row in enumerate(rows, start=1):
        for c, h in enumerate(headers):
            val = row.get(h, "")
            if isinstance(val, bool):
                val = "Yes" if val else "No"
            ws.write(r, c, "" if val is None else val)
    ws.freeze_panes(1, 0)
    ws.autofilter(0, 0, max(len(rows), 1), len(headers) - 1)


def write_workbook(path: Path, products: list[ProductRecord], sources: list[ValueRecord], audits: list[AuditRecord]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = xlsxwriter.Workbook(str(path))
    _write_sheet(wb, "Catalog", list(ProductRecord.model_fields), [p.to_excel_row() for p in products])
    _write_sheet(wb, "Sources", list(ValueRecord.model_fields), [s.model_dump(mode="json") for s in sources])
    audit_rows = []
    for a in audits:
        d = a.model_dump(mode="json")
        d["product_ids"] = ", ".join(a.product_ids)
        d["missing_core_fields"] = ", ".join(a.missing_core_fields)
        d["warnings"] = "; ".join(a.warnings)
        audit_rows.append(d)
    _write_sheet(wb, "Audit", list(AuditRecord.model_fields), audit_rows)
    wb.close()


def write_unmapped(path: Path, unmapped: dict[str, dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ranked = sorted(unmapped.items(), key=lambda kv: (-kv[1]["occurrence_count"], kv[0]))
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["raw_label", "occurrence_count", "product_count", "sample_value", "sample_pdf", "page"])
        for label, d in ranked:
            w.writerow([label, d["occurrence_count"], len(d["products"]), d["sample_value"], d["sample_pdf"], d["page"]])


def write_run_report(path: Path, summary: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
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
    for a in summary["audits"]:
        notes = "; ".join(a.warnings + ([a.error_message] if a.error_message else []))
        lines.append(
            f"| {a.datasheet_filename} | {a.status.value} | {', '.join(a.product_ids) or '-'} | "
            f"{a.raw_rows_count} | {a.mapped_fields_count} | {a.unmapped_labels_count} | "
            f"{', '.join(a.missing_core_fields) or '-'} | {notes or '-'} |"
        )
    lines += ["", "## Top unmapped labels", "", "| label | occurrences | products |", "|---|---|---|"]
    for label, d in sorted(summary["unmapped"].items(), key=lambda kv: -kv[1]["occurrence_count"])[:15]:
        lines.append(f"| {label} | {d['occurrence_count']} | {len(d['products'])} |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
