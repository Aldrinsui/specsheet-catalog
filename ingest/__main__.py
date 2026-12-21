"""CLI entry point for the deterministic ingestion pipeline.

Usage:
    python -m ingest --input data/datasheets --out output/catalog.xlsx
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ingest",
        description="Convert datasheet PDFs into a normalized Excel catalog (no LLM calls).",
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data/datasheets"),
        help="Directory containing manufacturer datasheet PDFs.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("output/catalog.xlsx"),
        help="Output Excel workbook path.",
    )
    parser.add_argument(
        "--staging",
        type=Path,
        default=Path("staging/raw"),
        help="Directory for SHA-256 keyed raw extraction JSON cache.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("config"),
        help="Directory containing alias_map.csv, ignore_labels.csv, and validation_rules.yaml.",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=4,
        help="Maximum worker processes for parallel PDF parsing.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="Per-PDF extraction subprocess timeout in seconds.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        from ingest.runner import run_pipeline
    except ImportError as exc:
        print(
            f"Pipeline runner not yet implemented (Wave 2 pending): {exc}",
            file=sys.stderr,
        )
        return 1

    return run_pipeline(
        input_dir=args.input,
        output_path=args.out,
        staging_dir=args.staging,
        config_dir=args.config,
        max_workers=args.workers,
        timeout_s=args.timeout,
    )


if __name__ == "__main__":
    raise SystemExit(main())
