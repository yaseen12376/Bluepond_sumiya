"""Deterministic table rows from a document's own text lines (estimate and invoice line items).

Digital PDFs carry their tables as text: each row line reads `code | description | qty | unit | $price | $total`
(estimates add `| dep % | $depreciation | $acv`). Reading those lines exactly is more reliable than asking a vision
model to transcribe twenty-odd rows: every value comes from one cited line, so it is verified by construction, and
each row is checked qty x unit price = total. The model's rows stay the fallback for scans and photos, where the
OCR lines are not clean enough to parse (`use_layout` decides per document).
"""
from __future__ import annotations

import re
from decimal import Decimal

from app.money import q as money_q
from app.vision import grounding as g
from app.vision.document import DocContent

KINDS = {"estimate", "invoice"}
SEP = " | "
CODE = re.compile(r"^(?:[A-Z]{1,3}-?\d{1,3}|\d{1,3})$")
QTY = re.compile(r"^\d[\d,]*(?:\.\d+)?$")
UNIT = re.compile(r"^[A-Za-z][A-Za-z./-]{0,11}$")
MONEY = re.compile(r"^\(?-?\$?\s?\d[\d,]*(?:\.\d{1,2})?\)?$")
PCT = re.compile(r"^\d{1,3}(?:\.\d+)?\s?%$")
CONTINUATION_MAX = 48  # a wrapped description tail ("ft)", "INV-A)") is short and has no column separators


def _d(s: str) -> str:
    v = g.to_decimal(s)
    return f"{v:.2f}" if v is not None and "." in s else str(v)


def parse_cells(cells: list[str]) -> dict | None:
    """One table row, or None. Layout: code | description | qty | unit | price | total [| dep % | depreciation | acv]."""
    if len(cells) < 6:
        return None
    code, desc, qty, unit, price, total = cells[:6]
    if not (CODE.match(code) and desc and QTY.match(qty) and UNIT.match(unit) and MONEY.match(price) and MONEY.match(total)):
        return None
    row = {"code": code, "description": desc, "qty": _d(qty), "unit": unit, "unit_price": _d(price), "total": _d(total)}
    if len(cells) >= 9 and PCT.match(cells[6]) and MONEY.match(cells[7]) and MONEY.match(cells[8]):
        dep = _d(cells[7]).lstrip("-")  # a deduction is kept as its magnitude, whether printed "(120.00)" or "120.00"
        row.update(dep_pct=cells[6].replace("%", "").strip(), depreciation=dep, acv=_d(cells[8]))
    return row


def arith_ok(row: dict) -> bool:
    q, p, t = (g.to_decimal(row.get(k)) for k in ("qty", "unit_price", "total"))
    if q is None or p is None or t is None:
        return False
    return abs(money_q(q * p) - t) <= max(Decimal("0.01"), abs(t) * Decimal("0.001"))


def _wraps(prev, first, ln) -> bool:
    """A wrapped cell sits directly under the line above (within ~1.3 line heights), indented past the row's code column."""
    h = max(prev.bbox[3] - prev.bbox[1], 1e-4)
    return ln.page == prev.page and -0.2 * h <= ln.bbox[1] - prev.bbox[3] <= 1.3 * h and ln.bbox[0] > first.bbox[0] + 0.015


def parse(doc: DocContent, pages: set[int] | None = None) -> list[dict]:
    """Rows in reading order: {"values": {...}, "lines": [line ids]}. Wrapped description lines are joined back.
    `pages`: only these pages' lines (the text-layer pages)."""
    rows: list[dict] = []
    last: dict | None = None
    prev = None
    for ln in doc.lines:
        if pages is not None and ln.page not in pages:
            last = None
            continue
        text = ln.text.strip()
        cells = [c.strip() for c in text.split(SEP)]
        row = parse_cells(cells)
        if row:
            last = {"values": row, "lines": [ln.id], "first": ln}
            rows.append(last)
        elif last and text and SEP not in text and len(text) <= CONTINUATION_MAX and _wraps(prev, last["first"], ln) \
                and not re.match(r"(?i)(page\s*\d|continued|sub-?total|total)", text):
            last["values"]["description"] = f"{last['values']['description']} {text}"
            last["lines"].append(ln.id)
        else:
            last = None
        prev = ln
    return rows


def use_layout(rows: list[dict]) -> bool:
    """Trust the text-layer rows when there are some and nearly all of them check out arithmetically."""
    ok = sum(1 for r in rows if arith_ok(r["values"]))
    return bool(rows) and ok >= max(1, 0.8 * len(rows))


def grounded_rows(doc: DocContent, cols: list[str]) -> list[dict] | None:
    """Rows in the shape `extract.ground` produces, or None when the text layer has no usable table.
    Decided page by page (it used to give up on the whole document when any page was OCR'd): OCR pages are left out,
    since their lines are not clean ` | ` cells (vision/rows.py reads them from the OCR word boxes)."""
    text_pages = {p.number for p in doc.pages if p.source == "text"}
    if not text_pages:
        return None
    rows = parse(doc, text_pages)
    if not use_layout(rows):
        return None
    lmap = doc.line_map()
    out = []
    for i, r in enumerate(rows, 1):
        v, lines = r["values"], r["lines"]
        cells = {c: {"value": v.get(c) or None,
                     "check": {"status": "verified" if v.get(c) else "missing", "match": 1.0 if v.get(c) else None, "lines": lines}}
                 for c in cols}
        ok = arith_ok(v)
        q, p = g.to_decimal(v.get("qty")), g.to_decimal(v.get("unit_price"))
        calc = money_q(q * p) if q is not None and p is not None else None
        out.append({"row": i, "lines": lines, "refs": g._union([lmap[x] for x in lines if x in lmap]), "cells": cells,
                    "arith": {"calc": str(calc), "ok": ok} if calc is not None else {}, "confidence": 1.0 if ok else 0.6,
                    "review": not ok, "method": "layout"})
    return out
