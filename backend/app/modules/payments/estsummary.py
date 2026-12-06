"""An estimate's summary fields come from its summary block only (summary-v1, 6 Dec 2026; switch SUMMARY_BLOCK).

The reader may take an estimate's depreciation, ACV, line item total or tax from a room's "Totals:" row, or its O&P from
a recap row (CLM-90017: four fields from p21 "Totals: Bridal Shop Floor | 11,396.41 | 28,670.12 | 183,417.27", O&P
from p29 "O&P Items Subtotal | 254,319.29 | 78.16%"; CLM-90013 and CLM-90016 the same way). Those rows are a part of
the estimate (services/terms.py). This rule, run where the fields are read (facts.doc_fields / facts.fields):

1. a summary field that cites a line of the summary block, or no room-totals or recap row, is left as read;
2. one that cites only such rows (and none of the summary block) is rejected, and:
   - re-picked from the summary block when it prints the field's label (status "relocated": the value is on the page,
     not where the model cited it); O&P as Overhead + Profit, and depreciation as recoverable + non-recoverable, when
     the summary prints only those (status "computed", both lines cited);
   - else, when the summary block is found and does not print the field: no value (status "missing"), for a person;
   - else (no summary block found): kept as read but marked "conflict", for a person.
A person's correction or accept always wins: the rule never touches a field a person has decided. Nothing is written:
the stored reading stays as it is (machine_value), the view carries what was rejected and why (`summary_pick`).
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from decimal import Decimal

from app.modules.payments import terms

VERSION = "summary-v1"


def on() -> bool:
    """SUMMARY_BLOCK=on (backend/.env): read at call time, off by default, pinned off in tests/conftest.py."""
    return os.environ.get("SUMMARY_BLOCK", "off").strip().lower() in ("on", "1", "true", "yes")


@dataclass
class Item:
    key: str
    value: Decimal
    label: str
    page: int
    line: str
    text: str
    bbox: list | None = None

    def ref(self, document_id: str | None) -> dict:
        r = {"page": self.page, "lines": [self.line], "document_id": document_id}
        if self.bbox:
            r["bbox"] = self.bbox
        return r


@dataclass
class Summary:
    """The summary block(s) of one estimate: the line ids in them and the labelled amounts they print."""
    lines: set[str] = field(default_factory=set)
    items: dict[str, list[Item]] = field(default_factory=dict)
    pages: list[int] = field(default_factory=list)
    order: list[Item] = field(default_factory=list)  # every item in printed order (op_base reads what O&P follows)

    @property
    def found(self) -> bool:
        return bool(self.items)

    def _got(self, key: str) -> list[Item]:
        got = self.items.get(key) or []
        if key == "sales_tax" and len({i.value for i in got}) > 1:
            # "Material Sales Tax" beside "Cleaning Total Tax" (CLM-90013): the sales tax is the one named so
            named = [i for i in got if re.search(r"(?i)sales\s+tax", i.label)]
            if len({i.value for i in named}) == 1:
                return named
        return got

    def one(self, key: str) -> Item | None:
        """The block's value for a key; None when not printed, or printed with different values (several coverages:
        which one the field means is for a person)."""
        got = self._got(key)
        if not got or len({i.value for i in got}) > 1:
            return None
        return got[0]

    def ambiguous(self, key: str) -> bool:
        return len({i.value for i in self._got(key)}) > 1

    def block_ref(self, document_id: str | None) -> list[dict]:
        """The summary block's lines on its first page, as a source: where a value that is not printed would be."""
        if not self.pages:
            return []
        page = self.pages[0]
        ids = sorted((i.line for v in self.items.values() for i in v if i.page == page),
                     key=lambda x: int(re.sub(r"\D", "", x.split(":L")[-1]) or 0))
        return [{"page": page, "lines": ids, "document_id": document_id}] if ids else []


def _lines_of(p) -> list[dict]:
    return (p.get("lines") if isinstance(p, dict) else p.lines) or []


def _number_of(p) -> int:
    return p.get("number") if isinstance(p, dict) else p.number


def read_summary(pages) -> Summary:
    """The summary block: from a heading such as "Summary for Dwelling" to the end of its page (or the next recap or
    summary heading). Each line whose first cell is a summary label and that prints an amount is an item. `pages`: page
    rows (or {"number", "lines"} dicts) in order."""
    s = Summary()
    for p in pages:
        inside = False
        for ln in _lines_of(p):
            text = ln.get("text") or ""
            first = terms.cells(text)[0]
            if terms.SUMMARY_HEAD.match(first):
                inside = True
                s.pages.append(_number_of(p))
                continue
            if not inside:
                continue
            if terms.RECAP_HEAD.match(first):
                inside = False
                continue
            s.lines.add(ln.get("id"))
            key = terms.summary_key(first)
            amts = terms.amounts(" | ".join(terms.cells(text)[1:]) or text)
            if key is None or not amts:
                continue
            v = amts[-1]
            if key in terms.DEDUCTIONS:
                v = abs(v)
            it = Item(key, v, first, _number_of(p), ln.get("id"), text, ln.get("bbox"))
            s.items.setdefault(key, []).append(it)
            s.order.append(it)
    return s


# ---------------------------------------------------------------- op-base-v1 (7 Dec 2026): what O&P is printed on
OP_BASE_VERSION = "op-base-v1"
OP_ROWS = ("overhead", "profit", "overhead_profit")
BASE_ROWS = ("line_item_total", "subtotal")


def op_base(summary: Summary, document_id: str | None = None) -> dict | None:
    """The amount the estimate's summary prints its O&P on: the last "Line Item Total" or "Subtotal" row printed before
    the first Overhead / Profit / O&P row. CLM-90013 prints Line Item Total 74,684.58, Material Sales Tax 1,393.83,
    Subtotal 76,078.41, then Overhead 7,608.14 and Profit 7,608.14: 10 % + 10 % of the subtotal, tax included.
    CLM-90017 prints Overhead and Profit straight after its Line Item Total, and its tax after them.

    A Subtotal is the base only when it ties out: the Line Item Total printed before it plus the rows printed between
    them (the tax) equals it, to the cent. None when the block prints no O&P row, no base row before it, or a base,
    line item total or O&P amount that differs between coverages (which one applies is for a person). Returns
    {version, key, label, value (Decimal), refs, line_item_total (Decimal), added [{label, value, refs}], ok, note};
    ok False (with the note) when a Subtotal is printed but does not tie out."""
    if not summary.found or any(summary.ambiguous(k) for k in (*BASE_ROWS, *OP_ROWS)):
        return None
    head: list[Item] = []
    for it in summary.order:
        if it.key in OP_ROWS:
            break
        head.append(it)
    else:
        return None  # no O&P row in the block
    at = next((i for i in range(len(head) - 1, -1, -1) if head[i].key in BASE_ROWS), None)
    if at is None:
        return None
    base = head[at]
    out = {"version": OP_BASE_VERSION, "key": base.key, "label": base.label, "value": base.value,
           "refs": [base.ref(document_id)], "line_item_total": base.value if base.key == "line_item_total" else None,
           "added": [], "ok": True, "note": None}
    if base.key == "line_item_total":
        return out
    lit = next((i for i in range(at - 1, -1, -1) if head[i].key == "line_item_total"), None)
    if lit is None:
        return {**out, "ok": False, "note": f"“{base.label}” {_money(base.value)} is printed before the O&P, with no "
                                            "line item total before it to show what it adds"}
    added = head[lit + 1:at]
    total = head[lit].value + sum((i.value for i in added), Decimal("0"))
    out.update(line_item_total=head[lit].value,
               added=[{"label": i.label, "value": i.value, "refs": [i.ref(document_id)]} for i in added])
    if abs(total - base.value) > Decimal("0.01"):
        out.update(ok=False, note=f"“{base.label}” {_money(base.value)} is not “{head[lit].label}” "
                                  f"{_money(head[lit].value)}" + "".join(f" + “{i.label}” {_money(i.value)}" for i in added)
                                  + f" (= {_money(total)})")
    return out


def summary_of(db, doc) -> Summary | None:
    """The summary block of one estimate document (cached like apply()); None when SUMMARY_BLOCK is off or the document
    is not an estimate."""
    if not on() or doc is None or doc.effective_type != "estimate":
        return None
    from app.services.docs import pages_of

    return _parsed(doc, pages_of(db, doc))[0]


def _money(v: Decimal | None) -> str | None:
    return None if v is None else format(v.quantize(Decimal("0.01")), "f")


def _same(a, b: Decimal | None) -> bool:
    from app.vision.grounding import to_decimal

    x = to_decimal(a)
    return x is not None and b is not None and abs(abs(x) - abs(b)) <= Decimal("0.01")


def decide(key: str, f: dict, text_of: dict[str, str], summary: Summary, document_id: str | None) -> dict | None:
    """What the rule does with one summary field (a facts.output_view dict): None (leave it), or the replacement view.
    `text_of`: line id -> printed text of the estimate's pages."""
    if f.get("corrected_value") not in (None, "") or f.get("review_status") in ("accepted", "corrected", "rejected"):
        return None  # a person decided this field
    if f.get("value") in (None, ""):
        return None
    cited = [i for r in f.get("refs") or [] for i in (r.get("lines") or [])]
    if not cited:
        return None
    if any(i in summary.lines for i in cited):
        return None  # read from the summary block
    why = [terms.part_row(text_of.get(i)) for i in cited]
    if not all(why):
        return None  # cites a line that is neither a part's totals row nor a recap row: not this rule's business
    kind = "part_total" if "part_total" in why else "recap_share"
    first = next((r for r in f.get("refs") or [] if r.get("lines")), {})
    src = {"page": first.get("page"), "text": text_of.get(cited[0], "")}
    where = ("a room's or area's totals row" if kind == "part_total" else "a recap row (a subtotal with its share of the "
             "estimate)")
    pick = {"version": VERSION, "read": f.get("value"), "read_refs": f.get("refs") or [], "rejected": kind,
            "source": src}
    out = {**f, "summary_pick": pick}

    item = summary.one(key)
    if item is not None:
        if _same(f.get("value"), item.value):
            return None  # the same value is printed in the summary: nothing to change
        pick.update(outcome="summary", label=item.label, page=item.page,
                    note=f"Read from the estimate's summary (page {item.page}, “{item.label}”). The reader "
                         f"had taken {f.get('value')} from {where} on page {src['page']}.")
        return {**out, "value": _money(item.value), "refs": [item.ref(document_id)], "page": item.page,
                "check": {**(f.get("check") or {}), "status": "relocated", "summary": pick["note"]}}

    parts = {"overhead_profit": ("overhead", "profit"), "depreciation": ("rec_depreciation", "nonrec_depreciation")}.get(key)
    if parts and not summary.ambiguous(key):
        a, b = (summary.one(k) for k in parts)
        if a is not None and b is not None:
            total = abs(a.value) + abs(b.value) if key == "depreciation" else a.value + b.value
            if _same(f.get("value"), total):
                return None
            pick.update(outcome="computed", label=f"{a.label} + {b.label}", page=a.page,
                        note=f"Added up from the estimate's summary (page {a.page}): “{a.label}” "
                             f"{_money(a.value)} + “{b.label}” {_money(b.value)}. The reader had taken "
                             f"{f.get('value')} from {where} on page {src['page']}.")
            return {**out, "value": _money(total), "refs": [a.ref(document_id), b.ref(document_id)], "page": a.page,
                    "check": {**(f.get("check") or {}), "status": "computed", "summary": pick["note"]}}
        one = [x for x in (a, b) if x is not None]
        rcv, acv = summary.one("rcv"), summary.one("acv")
        if key == "depreciation" and len(one) == 1 and rcv is not None and acv is not None \
                and abs(rcv.value - abs(one[0].value) - acv.value) <= Decimal("0.01"):
            x = one[0]  # the only depreciation printed, and RCV - it = ACV: it is the whole depreciation
            if _same(f.get("value"), abs(x.value)):
                return None
            pick.update(outcome="summary", label=x.label, page=x.page,
                        note=f"Read from the estimate's summary (page {x.page}, “{x.label}”: replacement cost "
                             f"{_money(rcv.value)} less it is the actual cash value {_money(acv.value)}). The reader "
                             f"had taken {f.get('value')} from {where} on page {src['page']}.")
            return {**out, "value": _money(abs(x.value)), "page": x.page,
                    "refs": [x.ref(document_id), rcv.ref(document_id), acv.ref(document_id)],
                    "check": {**(f.get("check") or {}), "status": "relocated", "summary": pick["note"]}}

    if summary.found:
        page = summary.pages[0] if summary.pages else None
        two = summary.ambiguous(key)
        pick.update(outcome="ambiguous" if two else "not_printed", page=page,
                    note=(f"The estimate's summary prints more than one value for this field "
                          f"({', '.join(_money(i.value) or '' for i in summary._got(key))}); the reader had taken "
                          f"{f.get('value')} from {where} on page {src['page']}. A person picks the value."
                          if two else
                          f"The estimate's summary (page {page}) does not print this value. The reader had taken "
                          f"{f.get('value')} from {where} on page {src['page']}, which is not the estimate's own "
                          "figure. Left for a person."))
        refs = summary.block_ref(document_id)
        return {**out, "value": None, "needs_review": True, "refs": refs, "page": page if refs else None,
                "check": {**(f.get("check") or {}), "status": "conflict" if two else "missing", "summary": pick["note"]}}

    pick.update(outcome="no_summary",
                note=f"Read from {where} on page {src['page']}, and no summary block was found to read the estimate's "
                     "own figure from. A person checks it.")
    return {**out, "needs_review": True,
            "check": {**(f.get("check") or {}), "status": "conflict", "summary": pick["note"]}}


# one parse per document and page set: the screens read the fields many times a request
_CACHE: dict[tuple, tuple[Summary, dict[str, str]]] = {}
_CACHE_MAX = 64


def _parsed(doc, pages) -> tuple[Summary, dict[str, str]]:
    sig = (doc.id, tuple((_number_of(p), len(_lines_of(p))) for p in pages))
    got = _CACHE.get(sig)
    if got is None:
        text = {ln.get("id"): ln.get("text") or "" for p in pages for ln in _lines_of(p)}
        got = (read_summary(pages), text)
        if len(_CACHE) >= _CACHE_MAX:
            _CACHE.clear()
        _CACHE[sig] = got
    return got


def apply(db, doc, fields: dict[str, dict]) -> dict[str, dict]:
    """The fields of one estimate document with the rule applied (a new dict; the input is not changed). Only the
    summary fields are looked at, and only when SUMMARY_BLOCK is on."""
    if not on() or doc is None or doc.effective_type != "estimate":
        return fields
    keys = [k for k in terms.SUMMARY_FIELDS if k in fields and (fields[k] or {}).get("refs")]
    if not keys:
        return fields
    from app.services.docs import pages_of

    summary, text = _parsed(doc, pages_of(db, doc))
    out = dict(fields)
    for k in keys:
        new = decide(k, fields[k], text, summary, doc.id)
        if new is not None:
            out[k] = new
    return out
