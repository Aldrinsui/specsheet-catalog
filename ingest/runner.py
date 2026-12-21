"""Orchestrates discover -> cache/extract -> normalize -> validate -> export with per-PDF isolation."""
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import ValidationError

from ingest.discover import discover, sha256_file
from ingest.export import write_run_report, write_unmapped, write_workbook
from ingest.extractors.structured import EXTRACTOR_VERSION, extract_pdf
from ingest.normalize.fields import apply_field
from ingest.normalize.labels import LabelMap, load_label_map
from ingest.records import (
    AuditRecord,
    Confidence,
    ExtractionStatus,
    ProductRecord,
    ValueRecord,
)
from ingest.stage import RawBundle, read_raw, write_raw
from ingest.validate import validate_product

_NVIDIA_TITLE_TOKENS = ("JETSON", "IGX")


@dataclass
class _BuildResult:
    product: ProductRecord
    values: list[ValueRecord]
    status: ExtractionStatus
    missing_core_fields: list[str]
    mapped_count: int
    unmapped_count: int
    warnings: list[str]


def _extract_worker(path_str: str) -> dict:
    """Process-pool worker wrapper that isolates per-PDF extraction errors."""
    try:
        return {"ok": True, **extract_pdf(Path(path_str))}
    except Exception as exc:  # one bad PDF never stops the batch
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


def _product_id(filename: str) -> str:
    stem = Path(filename).stem
    return stem.replace("_datasheet", "").lower().replace("_", "-")


def _load_validation_rules(config_dir: Path) -> tuple[dict, set[str]]:
    rules = yaml.safe_load((config_dir / "validation_rules.yaml").read_text(encoding="utf-8")) or {}
    eol_ids = set((rules.get("eol_policy") or {}).get("known_eol_product_ids") or [])
    return rules, eol_ids


def _record_unmapped(
    unmapped: dict[str, dict],
    raw_label: str,
    raw_value: str,
    filename: str,
    page_number: int,
    product_id: str,
) -> None:
    stats = unmapped.setdefault(
        raw_label,
        {
            "occurrence_count": 0,
            "products": set(),
            "sample_value": raw_value,
            "sample_pdf": filename,
            "page": page_number,
        },
    )
    stats["occurrence_count"] += 1
    stats["products"].add(product_id)


def _apply_inferred_fields(
    record: dict,
    assigned_fields: dict[str, str],
    title: str,
    filename: str,
    product_id: str,
    eol_ids: set[str],
) -> list[ValueRecord]:
    """Apply deterministic fallback rules and record provenance with ``rule:*`` methods."""
    inferred_values: list[ValueRecord] = []

    # Partner systems omit a Device Type row but list a Manufacturer.
    if "product_type" not in record or record.get("product_type") in (None, "unknown"):
        if "manufacturer" in assigned_fields:
            record["product_type"] = "carrier_system"
            inferred_values.append(
                ValueRecord(
                    product_id=product_id,
                    field="product_type",
                    raw_label="(rule)",
                    raw_value="",
                    normalized_value="carrier_system",
                    confidence=Confidence.HIGH,
                    datasheet_filename=filename,
                    page_number=1,
                    extraction_method="rule:manufacturer_row_implies_partner_system",
                )
            )

    if "manufacturer" not in assigned_fields and any(token in title.upper() for token in _NVIDIA_TITLE_TOKENS):
        record["manufacturer"] = "NVIDIA"
        inferred_values.append(
            ValueRecord(
                product_id=product_id,
                field="manufacturer",
                raw_label="(rule)",
                raw_value=title,
                normalized_value="NVIDIA",
                confidence=Confidence.HIGH,
                datasheet_filename=filename,
                page_number=1,
                extraction_method="rule:title_names_nvidia",
            )
        )

    if product_id in eol_ids:
        record["lifecycle_status"] = "EOL"

    return inferred_values


def _build_product(
    bundle: RawBundle,
    labels: LabelMap,
    rules: dict,
    eol_ids: set[str],
    unmapped: dict[str, dict],
) -> _BuildResult:
    product_id = _product_id(bundle.datasheet_filename)
    record: dict = {
        "product_id": product_id,
        "product_name": bundle.title or product_id,
        "datasheet_filename": bundle.datasheet_filename,
    }
    values: list[ValueRecord] = []
    warnings: list[str] = []
    extra_specs: dict[str, str] = {}
    pages: set[int] = set()
    assigned_fields: dict[str, str] = {}
    mapped_count = 0
    unmapped_count = 0
    parse_failures = 0

    for row in bundle.rows:
        if labels.is_ignored(row.raw_label):
            continue
        pages.add(row.page_number)
        entry = labels.lookup(row.raw_label)
        common_provenance = dict(
            product_id=product_id,
            raw_label=row.raw_label,
            raw_value=row.raw_value,
            datasheet_filename=bundle.datasheet_filename,
            page_number=row.page_number,
            extraction_method=row.extraction_method,
        )
        if entry is None:
            unmapped_count += 1
            extra_specs[row.raw_label] = row.raw_value
            _record_unmapped(
                unmapped,
                row.raw_label,
                row.raw_value,
                bundle.datasheet_filename,
                row.page_number,
                product_id,
            )
            values.append(
                ValueRecord(
                    field=f"extra_specs:{row.raw_label}",
                    confidence=Confidence.REVIEW,
                    **common_provenance,
                )
            )
            continue

        normalized = apply_field(record, entry.canonical_field, row.raw_value)
        if normalized is None:
            parse_failures += 1
            warnings.append(f"unparsed {row.raw_label}='{row.raw_value}' (p{row.page_number})")
            values.append(
                ValueRecord(
                    field=entry.canonical_field,
                    unit=entry.unit,
                    confidence=Confidence.REVIEW,
                    **common_provenance,
                )
            )
            continue
        if entry.canonical_field in assigned_fields:
            warnings.append(
                f"duplicate field {entry.canonical_field}: '{row.raw_label}' overwrote earlier value"
            )
        assigned_fields[entry.canonical_field] = row.raw_label
        mapped_count += 1
        values.append(
            ValueRecord(
                field=entry.canonical_field,
                normalized_value=normalized,
                unit=entry.unit,
                **common_provenance,
            )
        )

    values.extend(
        _apply_inferred_fields(
            record,
            assigned_fields,
            bundle.title,
            bundle.datasheet_filename,
            product_id,
            eol_ids,
        )
    )
    record["extra_specs_json"] = json.dumps(extra_specs, sort_keys=True)
    record["source_pages"] = ", ".join(f"p{page}" for page in sorted(pages))

    product = ProductRecord(**record)
    status, notes, missing_core_fields = validate_product(product, rules)
    if parse_failures and status == ExtractionStatus.OK:
        status = ExtractionStatus.PARTIAL
    product.extraction_status = status
    product.validation_notes = notes
    return _BuildResult(
        product=product,
        values=values,
        status=status,
        missing_core_fields=missing_core_fields,
        mapped_count=mapped_count,
        unmapped_count=unmapped_count,
        warnings=warnings,
    )


def _load_or_extract_bundles(
    pdfs: list[Path],
    hashes: dict[Path, str],
    staging_dir: Path,
    max_workers: int,
) -> tuple[dict[Path, RawBundle], dict[Path, str], set[Path]]:
    """Read cached bundles from ``staging_dir`` and extract misses in parallel."""
    bundles: dict[Path, RawBundle] = {}
    errors: dict[Path, str] = {}
    misses: list[Path] = []
    for pdf_path in pdfs:
        cached = read_raw(staging_dir, hashes[pdf_path])
        if cached is not None:
            bundles[pdf_path] = cached
        else:
            misses.append(pdf_path)

    if misses:
        with ProcessPoolExecutor(max_workers=max_workers) as pool:
            results = list(pool.map(_extract_worker, [str(pdf_path) for pdf_path in misses]))
        for pdf_path, result in zip(misses, results):
            if not result["ok"]:
                errors[pdf_path] = result["error"]
                continue
            bundle = RawBundle(
                datasheet_filename=pdf_path.name,
                sha256=hashes[pdf_path],
                extractor_version=EXTRACTOR_VERSION,
                page_count=result["page_count"],
                title=result["title"],
                rows=[{**row, "datasheet_filename": pdf_path.name} for row in result["rows"]],
            )
            # Single writer: only the parent process touches the staging cache.
            write_raw(staging_dir, bundle)
            bundles[pdf_path] = bundle

    return bundles, errors, set(misses)


def _check_reconciliation(
    pdf_count: int,
    products: list[ProductRecord],
    audits: list[AuditRecord],
) -> tuple[int, str]:
    """Verify every discovered PDF produced either a product or a FAILED audit row."""
    failed_count = sum(1 for audit in audits if audit.status == ExtractionStatus.FAILED)
    audits_complete = len(audits) == pdf_count
    products_complete = (
        len(products) + failed_count == pdf_count
        and all(audit.product_ids for audit in audits if audit.status != ExtractionStatus.FAILED)
    )
    return failed_count, "PASS" if (audits_complete and products_complete) else "FAIL"


def _resolve_compatible_modules(products: list[ProductRecord]) -> None:
    """Resolve partner compatibility slugs (e.g. ``jetson-orin-nx-16gb``) to known ``product_id``s."""
    known_ids = {product.product_id for product in products}
    for product in products:
        resolved: list[str] = []
        for slug in product.compatible_modules:
            candidate_id = f"nvidia-{slug}" if not slug.startswith("nvidia-") else slug
            resolved.append(candidate_id if candidate_id in known_ids else slug)
        product.compatible_modules = resolved


def run_pipeline(
    input_dir: Path,
    output_path: Path,
    staging_dir: Path,
    config_dir: Path,
    max_workers: int,
) -> int:
    """Run the full deterministic PDF-to-Excel ingestion pipeline and return exit code."""
    pdfs = discover(input_dir)
    if not pdfs:
        print(f"No PDFs found in {input_dir}", file=sys.stderr)
        return 1

    labels = load_label_map(config_dir)
    rules, eol_ids = _load_validation_rules(config_dir)

    hashes = {pdf_path: sha256_file(pdf_path) for pdf_path in pdfs}
    bundles, errors, miss_paths = _load_or_extract_bundles(pdfs, hashes, staging_dir, max_workers)
    cache_hits = len(pdfs) - len(miss_paths)

    unmapped: dict[str, dict] = {}
    products: list[ProductRecord] = []
    sources: list[ValueRecord] = []
    audits: list[AuditRecord] = []
    for pdf_path in pdfs:
        common_audit = dict(
            datasheet_filename=pdf_path.name,
            sha256=hashes[pdf_path],
            cache_hit=pdf_path not in miss_paths,
        )
        if pdf_path in errors or pdf_path not in bundles:
            audits.append(
                AuditRecord(
                    status=ExtractionStatus.FAILED,
                    error_message=errors.get(pdf_path, "no output"),
                    **common_audit,
                )
            )
            continue
        bundle = bundles[pdf_path]
        try:
            built = _build_product(bundle, labels, rules, eol_ids, unmapped)
        except (ValidationError, ValueError) as exc:
            audits.append(
                AuditRecord(
                    status=ExtractionStatus.FAILED,
                    page_count=bundle.page_count,
                    error_message=f"normalization: {exc}",
                    raw_rows_count=len(bundle.rows),
                    **common_audit,
                )
            )
            continue
        products.append(built.product)
        sources.extend(built.values)
        audits.append(
            AuditRecord(
                status=built.status,
                page_count=bundle.page_count,
                product_ids=[built.product.product_id],
                raw_rows_count=len(bundle.rows),
                mapped_fields_count=built.mapped_count,
                unmapped_labels_count=built.unmapped_count,
                missing_core_fields=built.missing_core_fields,
                warnings=built.warnings,
                **common_audit,
            )
        )

    failed_count, reconciliation = _check_reconciliation(len(pdfs), products, audits)
    _resolve_compatible_modules(products)
    # Keep each product's status aligned with its matching audit entry.
    for product in products:
        product.extraction_status = next(
            audit.status for audit in audits if product.product_id in audit.product_ids
        )

    write_workbook(output_path, products, sources, audits)
    out_dir = output_path.parent
    write_unmapped(out_dir / "unmapped_labels.csv", unmapped)
    write_run_report(
        out_dir / "run_report.md",
        {
            "discovered": len(pdfs),
            "cache_hits": cache_hits,
            "fresh": len(miss_paths) - len(errors),
            "products": len(products),
            "failed": failed_count,
            "reconciliation": reconciliation,
            "audits": audits,
            "unmapped": unmapped,
        },
    )
    print(f"discovered={len(pdfs)} products={len(products)} failed={failed_count} reconciliation={reconciliation}")
    return 0 if reconciliation == "PASS" else 1
