"""Orchestrates discover -> cache/extract -> normalize -> validate -> export with per-PDF isolation."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import ValidationError

from ingest.discover import discover, sha256_file
from ingest.export import write_run_report, write_unmapped, write_workbook
from ingest.extractors.structured import EXTRACTOR_VERSION
from ingest.normalize.fields import apply_field, target_fields_for
from ingest.normalize.labels import LabelMap, load_label_map
from ingest.records import (
    AuditRecord,
    Confidence,
    ExtractionStatus,
    ProductRecord,
    RawRow,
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
    local_unmapped: dict[str, dict]


@dataclass
class _BuildState:
    record: dict
    values: list[ValueRecord]
    warnings: list[str]
    extra_specs: dict[str, str]
    pages: set[int]
    assigned_targets: dict[str, str]
    local_unmapped: dict[str, dict]
    mapped_count: int = 0
    unmapped_count: int = 0
    parse_failures: int = 0


def _extract_worker(path_str: str, timeout_s: float = 30.0) -> dict:
    """Run single-PDF extraction in an isolated subprocess with a hard timeout."""
    repo_root = str(Path(__file__).resolve().parents[1])
    existing_pp = os.environ.get("PYTHONPATH", "")
    env = {
        **os.environ,
        "PYTHONPATH": f"{repo_root}{os.pathsep}{existing_pp}" if existing_pp else repo_root,
    }
    try:
        completed = subprocess.run(
            [sys.executable, "-m", "ingest.extractors.structured", path_str],
            capture_output=True,
            text=True,
            timeout=timeout_s,
            env=env,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"TIMEOUT after {timeout_s}s"}
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or f"exit {completed.returncode}").strip()
        return {"ok": False, "error": detail.splitlines()[-1]}
    try:
        return json.loads(completed.stdout)
    except ValueError as exc:
        return {"ok": False, "error": f"Invalid extractor output: {exc}"}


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


def _merge_unmapped(target: dict[str, dict], local: dict[str, dict]) -> None:
    for raw_label, stats in local.items():
        dest = target.setdefault(
            raw_label,
            {
                "occurrence_count": 0,
                "products": set(),
                "sample_value": stats["sample_value"],
                "sample_pdf": stats["sample_pdf"],
                "page": stats["page"],
            },
        )
        dest["occurrence_count"] += stats["occurrence_count"]
        dest["products"].update(stats["products"])


def _apply_inferred_fields(
    record: dict,
    assigned_targets: dict[str, str],
    title: str,
    filename: str,
    product_id: str,
    eol_ids: set[str],
) -> list[ValueRecord]:
    """Apply deterministic fallback rules and record provenance with ``rule:*`` methods."""
    inferred_values: list[ValueRecord] = []

    # Partner systems omit a Device Type row but list a Manufacturer.
    if "product_type" not in record or record.get("product_type") in (None, "unknown"):
        if "manufacturer" in assigned_targets:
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

    if "manufacturer" not in assigned_targets and any(
        token in title.upper() for token in _NVIDIA_TITLE_TOKENS
    ):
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

    if product_id in eol_ids and record.get("lifecycle_status") != "EOL":
        record["lifecycle_status"] = "EOL"
        inferred_values.append(
            ValueRecord(
                product_id=product_id,
                field="lifecycle_status",
                raw_label="(rule)",
                raw_value="",
                normalized_value="EOL",
                confidence=Confidence.HIGH,
                datasheet_filename=filename,
                page_number=1,
                extraction_method="rule:eol_policy",
            )
        )

    return inferred_values


def _process_raw_row(
    row: RawRow,
    labels: LabelMap,
    product_id: str,
    filename: str,
    state: _BuildState,
) -> None:
    """Normalize one raw row into ``state`` and track provenance, unmapped labels, and overwrites."""
    if labels.is_ignored(row.raw_label):
        return
    state.pages.add(row.page_number)
    entry = labels.lookup(row.raw_label)
    common_provenance = dict(
        product_id=product_id,
        raw_label=row.raw_label,
        raw_value=row.raw_value,
        datasheet_filename=filename,
        page_number=row.page_number,
        extraction_method=row.extraction_method,
    )
    if entry is None:
        state.unmapped_count += 1
        state.extra_specs[row.raw_label] = row.raw_value
        _record_unmapped(
            state.local_unmapped, row.raw_label, row.raw_value, filename, row.page_number, product_id
        )
        state.values.append(
            ValueRecord(field=f"extra_specs:{row.raw_label}", confidence=Confidence.REVIEW, **common_provenance)
        )
        return

    normalized = apply_field(state.record, entry.canonical_field, row.raw_value)
    if normalized is None:
        state.parse_failures += 1
        state.warnings.append(f"unparsed {row.raw_label}='{row.raw_value}' (p{row.page_number})")
        state.values.append(
            ValueRecord(
                field=entry.canonical_field,
                unit=entry.unit,
                confidence=Confidence.REVIEW,
                **common_provenance,
            )
        )
        return

    # Track every mutated target field so cross-field writes (e.g. power_raw vs power_max_w) warn too.
    for target in target_fields_for(entry.canonical_field):
        if target in state.assigned_targets:
            previous_label = state.assigned_targets[target]
            state.warnings.append(
                f"duplicate field {target}: '{row.raw_label}' overwrote earlier '{previous_label}'"
            )
        state.assigned_targets[target] = row.raw_label

    state.mapped_count += 1
    state.values.append(
        ValueRecord(
            field=entry.canonical_field,
            normalized_value=normalized,
            unit=entry.unit,
            **common_provenance,
        )
    )


def _build_product(
    bundle: RawBundle,
    labels: LabelMap,
    rules: dict,
    eol_ids: set[str],
) -> _BuildResult:
    product_id = _product_id(bundle.datasheet_filename)
    state = _BuildState(
        record={
            "product_id": product_id,
            "product_name": bundle.title or product_id,
            "datasheet_filename": bundle.datasheet_filename,
        },
        values=[],
        warnings=list(bundle.warnings),
        extra_specs={},
        pages=set(),
        assigned_targets={},
        local_unmapped={},
    )
    for row in bundle.rows:
        _process_raw_row(row, labels, product_id, bundle.datasheet_filename, state)

    state.values.extend(
        _apply_inferred_fields(
            state.record,
            state.assigned_targets,
            bundle.title,
            bundle.datasheet_filename,
            product_id,
            eol_ids,
        )
    )
    state.record["extra_specs_json"] = json.dumps(state.extra_specs, sort_keys=True)
    state.record["source_pages"] = ", ".join(f"p{page}" for page in sorted(state.pages))

    product = ProductRecord(**state.record)
    status, notes, missing_core_fields = validate_product(product, rules)
    if state.parse_failures and status == ExtractionStatus.OK:
        status = ExtractionStatus.PARTIAL
    product.extraction_status = status
    product.validation_notes = notes
    return _BuildResult(
        product=product,
        values=state.values,
        status=status,
        missing_core_fields=missing_core_fields,
        mapped_count=state.mapped_count,
        unmapped_count=state.unmapped_count,
        warnings=state.warnings,
        local_unmapped=state.local_unmapped,
    )


def _load_or_extract_bundles(
    pdfs: list[Path],
    hashes: dict[Path, str],
    staging_dir: Path,
    max_workers: int,
    timeout_s: float,
) -> tuple[dict[Path, RawBundle], dict[Path, str], set[Path]]:
    """Read cached bundles from ``staging_dir`` and extract misses in parallel subprocesses."""
    bundles: dict[Path, RawBundle] = {}
    errors: dict[Path, str] = {}
    misses: list[Path] = []
    for pdf_path in pdfs:
        cached = read_raw(staging_dir, hashes[pdf_path], extractor_version=EXTRACTOR_VERSION)
        if cached is not None:
            bundles[pdf_path] = cached
        else:
            misses.append(pdf_path)

    if misses:
        worker_count = max(1, min(max_workers, len(misses)))
        with ThreadPoolExecutor(max_workers=worker_count) as pool:
            futures = [pool.submit(_extract_worker, str(pdf_path), timeout_s) for pdf_path in misses]
            results = [future.result() for future in futures]
        for pdf_path, result in zip(misses, results):
            if not result.get("ok"):
                errors[pdf_path] = result.get("error", "extraction failed")
                continue
            bundle = RawBundle(
                datasheet_filename=pdf_path.name,
                sha256=hashes[pdf_path],
                extractor_version=EXTRACTOR_VERSION,
                page_count=result["page_count"],
                title=result["title"],
                rows=[{**row, "datasheet_filename": pdf_path.name} for row in result["rows"]],
                warnings=result.get("warnings", []),
            )
            # Single writer: only the coordinator process writes to the staging cache.
            write_raw(staging_dir, bundle)
            bundles[pdf_path] = bundle

    return bundles, errors, set(misses)


def _detect_product_id_collisions(
    products: list[ProductRecord],
    sources: list[ValueRecord],
    audits: list[AuditRecord],
) -> bool:
    """Fail colliding ``product_id``s and record all colliding filenames on their ``Audit`` rows."""
    by_id: dict[str, list[AuditRecord]] = {}
    for audit in audits:
        for pid in audit.product_ids:
            by_id.setdefault(pid, []).append(audit)

    colliding_ids = {pid for pid, group in by_id.items() if len(group) > 1}
    if not colliding_ids:
        return False

    for pid in sorted(colliding_ids):
        group = by_id[pid]
        filenames = ", ".join(sorted(audit.datasheet_filename for audit in group))
        message = f"product_id collision '{pid}': {filenames}"
        for audit in group:
            audit.status = ExtractionStatus.FAILED
            audit.error_message = message
            audit.product_ids = []

    products[:] = [product for product in products if product.product_id not in colliding_ids]
    sources[:] = [value for value in sources if value.product_id not in colliding_ids]
    return True


def _check_reconciliation(
    pdf_count: int,
    products: list[ProductRecord],
    audits: list[AuditRecord],
    has_collisions: bool,
) -> tuple[int, str]:
    """Verify every discovered PDF produced either a unique product or a FAILED audit row."""
    failed_count = sum(1 for audit in audits if audit.status == ExtractionStatus.FAILED)
    if has_collisions:
        return failed_count, "FAIL"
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
    timeout_s: float = 30.0,
) -> int:
    """Run the full deterministic PDF-to-Excel ingestion pipeline and return exit code."""
    pdfs = discover(input_dir)
    if not pdfs:
        print(f"No PDFs found in {input_dir}", file=sys.stderr)
        return 1

    labels = load_label_map(config_dir)
    rules, eol_ids = _load_validation_rules(config_dir)

    hashes = {pdf_path: sha256_file(pdf_path) for pdf_path in pdfs}
    bundles, errors, miss_paths = _load_or_extract_bundles(
        pdfs, hashes, staging_dir, max_workers, timeout_s
    )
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
        # Ensure cache hits also use the discovered filename rather than a stale cached name.
        if bundle.datasheet_filename != pdf_path.name:
            bundle = bundle.model_copy(
                update={
                    "datasheet_filename": pdf_path.name,
                    "rows": [
                        row.model_copy(update={"datasheet_filename": pdf_path.name})
                        for row in bundle.rows
                    ],
                }
            )
        try:
            built = _build_product(bundle, labels, rules, eol_ids)
        except (ValidationError, ValueError) as exc:
            audits.append(
                AuditRecord(
                    status=ExtractionStatus.FAILED,
                    page_count=bundle.page_count,
                    error_message=f"normalization: {exc}",
                    raw_rows_count=len(bundle.rows),
                    warnings=list(bundle.warnings),
                    **common_audit,
                )
            )
            continue
        _merge_unmapped(unmapped, built.local_unmapped)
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

    has_collisions = _detect_product_id_collisions(products, sources, audits)
    failed_count, reconciliation = _check_reconciliation(len(pdfs), products, audits, has_collisions)
    _resolve_compatible_modules(products)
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
