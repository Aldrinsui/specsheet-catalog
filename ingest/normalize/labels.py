"""Label lookup: alias_map.csv (canonical field) plus ignore_labels.csv (boilerplate)."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AliasEntry:
    canonical_field: str
    unit: str
    note: str


@dataclass
class LabelMap:
    aliases: dict[str, AliasEntry]
    ignored: set[str]

    def lookup(self, raw_label: str) -> AliasEntry | None:
        return self.aliases.get(raw_label)

    def is_ignored(self, raw_label: str) -> bool:
        return raw_label in self.ignored


def load_label_map(config_dir: Path) -> LabelMap:
    with (config_dir / "alias_map.csv").open(newline="", encoding="utf-8") as fh:
        aliases = {
            r["raw_label"].strip(): AliasEntry(r["canonical_field"].strip(), r.get("unit", "") or "", r.get("note", "") or "")
            for r in csv.DictReader(fh)
        }
    with (config_dir / "ignore_labels.csv").open(newline="", encoding="utf-8") as fh:
        ignored = {r["raw_label"].strip() for r in csv.DictReader(fh)}
    return LabelMap(aliases=aliases, ignored=ignored)
