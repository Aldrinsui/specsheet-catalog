"""Orchestrates discover -> cache/extract -> normalize -> validate -> export with per-PDF isolation."""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import yaml
from pydantic import ValidationError

from ingest.discover import discover, sha256_file
from ingest.export import write_run_report, write_unmapped, write_workbook
from ingest.extractors.structured import extract_pdf
from ingest.normalize.fields import apply_field
from ingest.normalize.labels import LabelMap, load_label_map
from ingest.records import (
    AuditRecord, Confidence, ExtractionStatus, ProductRecord, ValueRecord,
)
from ingest.stage import RawBundle, read_raw, write_raw
from ingest.validate import validate_product


def _extract_worker(path_str: str) -> dict:
    try:
        return {"ok": True, **extract_pdf(Path(path_str))}
    except Exception as exc:  # one bad PDF never stops the batch
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


def _product_id(filename: str) -> str:
    stem = Path(filename).stem
    return stem.replace("_datasheet", "").lower().replace("_", "-")


def _build(bundle: RawBundle, labels: LabelMap, rules: dict, eol_ids: set[str], unmapped: dict):
    pid = _product_id(bundle.datasheet_filename)
    rec: dict = {
        "product_id": pid,
        "product_name": bundle.title or pid,
        "datasheet_filename": bundle.datasheet_filename,
    }
    values: list[ValueRecord] = []
    warnings: list[str] = []
    extra: dict[str, str] = {}
    pages: set[int] = set()
    mapped = unmapped_n = 0
    assigned: dict[str, str] = {}
    parse_failures = 0

    for row in bundle.rows:
        if labels.is_ignored(row.raw_label):
            continue
        pages.add(row.page_number)
        entry = labels.lookup(row.raw_label)
        common = dict(
            product_id=pid, raw_label=row.raw_label, raw_value=row.raw_value,
            datasheet_filename=bundle.datasheet_filename, page_number=row.page_number,
            extraction_method=row.extraction_method,
        )
        if entry is None:
            unmapped_n += 1
            extra[row.raw_label] = row.raw_value
            u = unmapped.setdefault(row.raw_label, {"occurrence_count": 0, "products": set(),
                                                    "sample_value": row.raw_value,
                                                    "sample_pdf": bundle.datasheet_filename, "page": row.page_number})
            u["occurrence_count"] += 1
            u["products"].add(pid)
            values.append(ValueRecord(field=f"extra_specs:{row.raw_label}", confidence=Confidence.REVIEW, **common))
            continue

        normalized = apply_field(rec, entry.canonical_field, row.raw_value)
        if normalized is None:
            parse_failures += 1
            warnings.append(f"unparsed {row.raw_label}='{row.raw_value}' (p{row.page_number})")
            values.append(ValueRecord(field=entry.canonical_field, unit=entry.unit,
                                      confidence=Confidence.REVIEW, **common))
            continue
        if entry.canonical_field in assigned:
            warnings.append(f"duplicate field {entry.canonical_field}: '{row.raw_label}' overwrote earlier value")
        assigned[entry.canonical_field] = row.raw_label
        mapped += 1
        values.append(ValueRecord(field=entry.canonical_field, normalized_value=normalized,
                                  unit=entry.unit, **common))

    # Rule-based fills, each recorded in Sources with method 'rule:*' so they stay traceable
    if "product_type" not in rec or rec.get("product_type") in (None, "unknown"):
        if "manufacturer" in assigned:  # partner systems have no Device Type row but list a Manufacturer
            rec["product_type"] = "carrier_system"
            values.append(ValueRecord(product_id=pid, field="product_type", raw_label="(rule)", raw_value="",
                                      normalized_value="carrier_system", confidence=Confidence.HIGH,
                                      datasheet_filename=bundle.datasheet_filename, page_number=1,
                                      extraction_method="rule:manufacturer_row_implies_partner_system"))
    if "manufacturer" not in assigned and any(b in bundle.title.upper() for b in ("JETSON", "IGX")):
        rec["manufacturer"] = "NVIDIA"
        values.append(ValueRecord(product_id=pid, field="manufacturer", raw_label="(rule)", raw_value=bundle.title,
                                  normalized_value="NVIDIA", confidence=Confidence.HIGH,
                                  datasheet_filename=bundle.datasheet_filename, page_number=1,
                                  extraction_method="rule:title_names_nvidia"))
    if pid in eol_ids:
        rec["lifecycle_status"] = "EOL"
    rec["extra_specs_json"] = json.dumps(extra, sort_keys=True)
    rec["source_pages"] = ", ".join(f"p{p}" for p in sorted(pages))

    product = ProductRecord(**rec)
    status, notes, missing = validate_product(product, rules)
    if parse_failures:
        if status == ExtractionStatus.OK:
            status = ExtractionStatus.PARTIAL
    product.extraction_status = status
    product.validation_notes = notes
    return product, values, status, missing, mapped, unmapped_n, warnings


def run_pipeline(input_dir: Path, output_path: Path, staging_dir: Path, config_dir: Path, max_workers: int) -> int:
    pdfs = discover(input_dir)
    if not pdfs:
        print(f"No PDFs found in {input_dir}", file=sys.stderr)
        return 1

    labels = load_label_map(config_dir)
    rules = yaml.safe_load((config_dir / "validation_rules.yaml").read_text(encoding="utf-8")) or {}
    eol_ids = set((rules.get("eol_policy") or {}).get("known_eol_product_ids") or [])

    hashes = {p: sha256_file(p) for p in pdfs}
    bundles: dict[Path, RawBundle] = {}
    errors: dict[Path, str] = {}
    misses: list[Path] = []
    for p in pdfs:
        cached = read_raw(staging_dir, hashes[p])
        if cached is not None:
            bundles[p] = cached
        else:
            misses.append(p)
    cache_hits = len(bundles)

    if misses:
        with ProcessPoolExecutor(max_workers=max_workers) as pool:
            results = list(pool.map(_extract_worker, [str(p) for p in misses]))
        for p, res in zip(misses, results):
            if not res["ok"]:
                errors[p] = res["error"]
                continue
            bundle = RawBundle(datasheet_filename=p.name, sha256=hashes[p], page_count=res["page_count"],
                               title=res["title"],
                               rows=[{**r, "datasheet_filename": p.name} for r in res["rows"]])
            write_raw(staging_dir, bundle)  # single writer: only the parent process touches the cache
            bundles[p] = bundle

    unmapped: dict[str, dict] = {}
    products: list[ProductRecord] = []
    sources: list[ValueRecord] = []
    audits: list[AuditRecord] = []
    for p in pdfs:
        common = dict(datasheet_filename=p.name, sha256=hashes[p], cache_hit=p not in misses)
        if p in errors or p not in bundles:
            audits.append(AuditRecord(status=ExtractionStatus.FAILED, error_message=errors.get(p, "no output"),
                                      **common))
            continue
        bundle = bundles[p]
        try:
            product, values, status, missing, mapped, unmapped_n, warnings = _build(
                bundle, labels, rules, eol_ids, unmapped)
        except (ValidationError, ValueError) as exc:
            audits.append(AuditRecord(status=ExtractionStatus.FAILED, page_count=bundle.page_count,
                                      error_message=f"normalization: {exc}", raw_rows_count=len(bundle.rows),
                                      **common))
            continue
        products.append(product)
        sources.extend(values)
        audits.append(AuditRecord(
            status=status, page_count=bundle.page_count, product_ids=[product.product_id],
            raw_rows_count=len(bundle.rows), mapped_fields_count=mapped, unmapped_labels_count=unmapped_n,
            missing_core_fields=missing, warnings=warnings, **common,
        ))

    # Reconciliation: no silent drops
    failed = sum(1 for a in audits if a.status == ExtractionStatus.FAILED)
    ok_audit = len(audits) == len(pdfs)
    ok_products = len(products) + failed == len(pdfs) and all(a.product_ids for a in audits if a.status != ExtractionStatus.FAILED)
    reconciliation = "PASS" if (ok_audit and ok_products) else "FAIL"

    # Resolve partner compatibility slugs (e.g. jetson-orin-nx-16gb) to product_id where a product exists
    known_ids = {p.product_id for p in products}
    for prod in products:
        resolved = []
        for slug in prod.compatible_modules:
            cand = f"nvidia-{slug}" if not slug.startswith("nvidia-") else slug
            resolved.append(cand if cand in known_ids else slug)
        prod.compatible_modules = resolved
    for prod in products:
        prod.extraction_status = next(a.status for a in audits if prod.product_id in a.product_ids)

    write_workbook(output_path, products, sources, audits)
    out_dir = output_path.parent
    unmapped_for_csv = {k: {**v, "products": v["products"]} for k, v in unmapped.items()}
    write_unmapped(out_dir / "unmapped_labels.csv", unmapped_for_csv)
    write_run_report(out_dir / "run_report.md", {
        "discovered": len(pdfs), "cache_hits": cache_hits, "fresh": len(misses) - len(errors),
        "products": len(products), "failed": failed, "reconciliation": reconciliation,
        "audits": audits, "unmapped": unmapped,
    })
    print(f"discovered={len(pdfs)} products={len(products)} failed={failed} reconciliation={reconciliation}")
    return 0 if reconciliation == "PASS" else 1
