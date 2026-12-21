"""Label lookup backed by ``alias_map.csv`` and ``ignore_labels.csv``."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AliasEntry:
    """Mapping from a raw datasheet label to a canonical schema field."""

    canonical_field: str
    unit: str
    note: str


@dataclass
class LabelMap:
    """In-memory alias and boilerplate-label tables for one config directory."""

    aliases: dict[str, AliasEntry]
    ignored: set[str]

    def lookup(self, raw_label: str) -> AliasEntry | None:
        """Return the alias entry for ``raw_label``, or ``None`` if unmapped."""
        return self.aliases.get(raw_label)

    def is_ignored(self, raw_label: str) -> bool:
        """Return whether ``raw_label`` is configured as boilerplate to skip."""
        return raw_label in self.ignored


def load_label_map(config_dir: Path) -> LabelMap:
    """Load alias and ignored-label CSV files from ``config_dir``."""
    aliases: dict[str, AliasEntry] = {}
    with (config_dir / "alias_map.csv").open(newline="", encoding="utf-8") as csv_file:
        for row in csv.DictReader(csv_file):
            raw_label = row["raw_label"].strip()
            aliases[raw_label] = AliasEntry(
                canonical_field=row["canonical_field"].strip(),
                unit=row.get("unit", "") or "",
                note=row.get("note", "") or "",
            )

    with (config_dir / "ignore_labels.csv").open(newline="", encoding="utf-8") as csv_file:
        ignored = {row["raw_label"].strip() for row in csv.DictReader(csv_file)}

    return LabelMap(aliases=aliases, ignored=ignored)
