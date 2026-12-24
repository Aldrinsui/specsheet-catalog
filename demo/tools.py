"""Read-only catalog tools for the agent. Deterministic: no LLM, no network.

Every value returned carries its datasheet and page from the Sources sheet.
Anything the catalog does not contain returns NOT_IN_DATASHEET, never a guess.
"""
from __future__ import annotations

import operator
from pathlib import Path

from openpyxl import load_workbook

NOT_IN_DATASHEET = "not in datasheet"
_OPS = {"<=": operator.le, "<": operator.lt, ">=": operator.ge, ">": operator.gt, "==": operator.eq}


class Catalog:
    def __init__(self, workbook: Path):
        wb = load_workbook(workbook, read_only=True)
        self.products = self._rows(wb["Catalog"])
        self.sources = self._rows(wb["Sources"])
        self._by_id = {p["product_id"]: p for p in self.products}
        self._src = {}
        for s in self.sources:
            if s["confidence"] == "high" and s["normalized_value"] not in ("", None):
                self._src.setdefault((s["product_id"], s["field"]), s)

    @staticmethod
    def _rows(ws):
        it = ws.iter_rows(values_only=True)
        header = next(it)
        return [dict(zip(header, r)) for r in it]

    def product(self, product_id: str) -> dict | None:
        return self._by_id.get(product_id)

    def lookup_spec(self, product_id: str, field: str) -> dict:
        p = self.product(product_id)
        if p is None:
            return {"answer": NOT_IN_DATASHEET, "reason": f"unknown product '{product_id}'"}
        value = p.get(field)
        if value in (None, ""):
            return {"answer": NOT_IN_DATASHEET, "product": p["product_name"], "field": field}
        src = self._src.get((product_id, field), {})
        if not src and field in {"power_min_w", "power_max_w"}:
            src = self._src.get((product_id, "power_raw"), {})
        elif not src and field in {"temp_op_min_c", "temp_op_max_c"}:
            src = self._src.get((product_id, "temp_op_raw"), {})
        elif not src and field in {"length_mm", "width_mm", "height_mm"}:
            src = self._src.get((product_id, "dimensions_raw"), {})
        return {"answer": value, "unit": src.get("unit", ""), "product": p["product_name"], "field": field,
                "datasheet": src.get("datasheet_filename", p["datasheet_filename"]),
                "page": src.get("page_number", "")}

    def compare(self, a: str, b: str, fields: list[str]) -> list[dict]:
        out = []
        for f in fields:
            out.append({"field": f,
                        a: self.lookup_spec(a, f).get("answer", NOT_IN_DATASHEET),
                        b: self.lookup_spec(b, f).get("answer", NOT_IN_DATASHEET)})
        return out

    def filter(self, constraints: dict, include_eol: bool = False) -> list[dict]:
        """constraints: {field: (op, value)} with op in <=,<,>=,>,== or ('contains', text)."""
        hits = []
        for p in self.products:
            if not include_eol and p.get("lifecycle_status") == "EOL":
                continue
            ok = True
            for field, (op, val) in constraints.items():
                actual = p.get(field)
                if actual in (None, ""):
                    ok = False
                    break
                if op == "contains":
                    ok = str(val).lower() in str(actual).lower()
                else:
                    try:
                        ok = _OPS[op](float(actual), float(val))
                    except (TypeError, ValueError):
                        ok = False
                if not ok:
                    break
            if ok:
                hits.append(p)
        return hits
