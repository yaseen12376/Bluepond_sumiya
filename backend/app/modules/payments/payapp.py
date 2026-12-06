"""Pay applications and billing corrections are understood (payapp-v1, 6 Dec 2026; switch PAY_APPS).

An AIA G702/G703 pay application ("Application and Certificate for Payment" with its "Continuation Sheet") bills by
trade category: each G703 line is a category of the estimate's "Recap by Category" (to the cent on CLM-90017's BluSky
invoice 285990-172), and O&P and tax are lines of their own. Its lines were compared with the estimate's single line
items ("Clean the walls and ceiling - Light"), so 12 of them, $127,920.20, were flagged "not in the estimate". With the
switch on (services/terms.py names the labels and columns):

1. Billing corrections: lines that net to zero to the cent (a run of up to six neighbouring lines with a negative one
   among them, or a negative line and the line it reverses) bill nothing. They are shown as a billing correction, never
   as leakage. This holds for every invoice, not only pay applications.
2. On a pay application, each category line is matched with the estimate's category recap: same category (a name cut
   short by its column counts) and the same amount within the invoice checks' tolerance. Billed above the category's
   total is a "price" flag for the difference; a category the recap names under another word ("SUPERVISION" for
   "LABOR ONLY") is matched by its amount only when that amount is the recap's alone. A line no category matches goes
   through the usual line-item checks.
3. The pay application's O&P and tax lines are checked against the estimate's summary (Overhead, Profit, the tax).
4. The G702 arithmetic is checked (contract sum to date = original + change orders; earned less retainage = completed
   and stored - retainage; current payment due = earned less retainage - previous certificates; balance to finish =
   contract sum to date - earned less retainage), and the original contract sum against the estimate's RCV.

The amount billed on a G703 line is its "total completed and stored to date" (column G), read from the printed line
when its columns add up (G = D + E + F); otherwise the reader's total. Nothing is written: the rules read the page
text the app already holds.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from decimal import Decimal

from app.modules.payments import estsummary, terms

VERSION = "payapp-v1"
TOLERANCE = Decimal("1.00")  # the invoice checks' tolerance (rules/financial.py TOLERANCE)
ZERO = Decimal("0.01")  # lines "net to zero": within a cent
WINDOW = 6  # a correction's lines are neighbours: at most this many in a run
D0 = Decimal("0")


def on() -> bool:
    """PAY_APPS=on (backend/.env): read at call time, off by default, pinned off in tests/conftest.py."""
    return os.environ.get("PAY_APPS", "off").strip().lower() in ("on", "1", "true", "yes")


def _m(v: Decimal | None) -> str | None:
    return None if v is None else format(v.quantize(Decimal("0.01")), "f")


def _lines(p) -> list[dict]:
    return (p.get("lines") if isinstance(p, dict) else p.lines) or []


def _num(p) -> int:
    return p.get("number") if isinstance(p, dict) else p.number


# ---------------------------------------------------------------- reading a pay application
ITEM = re.compile(r"^\s*(\d{1,4})\.?\s+(\S.*?)\s*$")
ITEM_ONLY = re.compile(r"^\s*(\d{1,4})\.?\s*$")  # column A alone: "4" or "4."
PCT = re.compile(r"^-?\d{1,3}(?:\.\d+)?\s*%$")


@dataclass
class G703Row:
    item: int
    description: str
    page: int
    line: str
    text: str
    bbox: list | None
    cols: dict = field(default_factory=dict)
    checked: bool = False  # its columns add up: G = D + E + F (and H = C - G when printed)

    @property
    def completed(self) -> Decimal | None:
        return self.cols.get("completed")

    def ref(self, document_id: str | None) -> dict:
        r = {"page": self.page, "lines": [self.line], "document_id": document_id}
        if self.bbox:
            r["bbox"] = self.bbox
        return r


def parse_g703(text: str) -> tuple[int, str, dict, bool] | None:
    """One continuation-sheet line: (item no., description of work, columns, columns add up). "4 ACOUSTICAL
    TREATMENTS | 3,717.12 | 0.00 | 3,717.12 | 0.00 | 3,717.12 | 100.00% | 0.00" -> scheduled 3,717.12, previous 0.00,
    this period 3,717.12, stored 0.00, completed 3,717.12, 100.00 %, balance 0.00."""
    cs = terms.cells(text)
    if len(cs) >= 5 and ITEM_ONLY.match(cs[0]) and terms.to_amount(cs[1]) is None:
        # the form's columns A (item no.) and B (description of work) printed as two cells
        m = ITEM.match(f"{ITEM_ONLY.match(cs[0]).group(1)} {cs[1]}")
        cs = [m.group(0)] + cs[2:] if m else cs
    m = ITEM.match(cs[0]) if cs else None
    if not m or len(cs) < 4:
        return None
    rest = cs[1:]
    pi = next((i for i, c in enumerate(rest) if PCT.match(c)), None)
    before = [terms.to_amount(c) for c in (rest[:pi] if pi is not None else rest)]
    after = [terms.to_amount(c) for c in rest[pi + 1:]] if pi is not None else []
    if any(a is None for a in before) or len(before) < 2:
        return None
    cols: dict = {}
    if len(before) >= 5:
        cols.update(zip(("scheduled", "previous", "this_period", "stored", "completed"), before[:5]))
        extra = before[5:] + [a for a in after if a is not None]
    else:  # fewer columns printed: the first is the scheduled value, the last the total to date
        cols.update(scheduled=before[0], completed=before[-1])
        extra = [a for a in after if a is not None]
    if pi is not None:
        cols["pct"] = rest[pi]
    if extra:
        cols["balance"] = extra[0]
    if len(extra) > 1:
        cols["retainage"] = extra[1]
    ok = len(before) >= 5 and abs(cols["previous"] + cols["this_period"] + cols["stored"] - cols["completed"]) <= ZERO
    if ok and cols.get("balance") is not None:
        ok = abs(cols["scheduled"] - cols["completed"] - cols["balance"]) <= ZERO
    return int(m.group(1)), m.group(2), cols, ok


@dataclass
class PayApp:
    g702: dict[str, estsummary.Item] = field(default_factory=dict)
    rows: list[G703Row] = field(default_factory=list)
    grand: G703Row | None = None
    titles: int = 0

    def row_of(self, line_ids: list[str]) -> G703Row | None:
        ids = set(line_ids)
        return next((r for r in self.rows if r.line in ids), None)


def read(pages) -> PayApp | None:
    """The pay application in these pages, or None when they are not one: a G702 or G703 title with three G702 lines
    or a continuation sheet's column heading, or five G702 lines without a title."""
    pa = PayApp()
    header = False
    for p in pages:
        for ln in _lines(p):
            text = ln.get("text") or ""
            if terms.PAY_APP_TITLES.search(text):
                pa.titles += 1
            if len(terms.G703_HEADER.findall(text)) >= 3:
                header = True
                continue
            k = terms.g702_key(text)
            if k and k not in pa.g702:
                amts = terms.amounts(text)
                if amts:
                    pa.g702[k] = estsummary.Item(k, amts[-1], terms.G702_LABEL[k], _num(p), ln.get("id"), text, ln.get("bbox"))
                continue
            if not header:
                continue
            first = terms.cells(text)[0]
            if re.match(r"(?i)^\s*grand\s+totals?\b|^\s*totals?\s*$", first):
                cells = [c for c in terms.cells(text)[1:] if c.strip()]
                vals = [terms.to_amount(c) for c in cells]
                # two numbers run together in one cell ("10,769.683,302.30") would shift every column: not read
                if len(vals) >= 5 and all(v is not None for v in vals):
                    pa.grand = G703Row(0, first, _num(p), ln.get("id"), text, ln.get("bbox"),
                                       dict(zip(("scheduled", "previous", "this_period", "stored", "completed"), vals[:5])))
                continue
            got = parse_g703(text)
            if got:
                item, desc, cols, ok = got
                pa.rows.append(G703Row(item, desc, _num(p), ln.get("id"), text, ln.get("bbox"), cols, ok))
    is_one = (pa.titles and (len(pa.g702) >= 3 or (header and pa.rows))) or len(pa.g702) >= 5
    return pa if is_one else None


# ---------------------------------------------------------------- the estimate's category recap
@dataclass
class Category:
    name: str
    amount: Decimal
    page: int
    line: str
    text: str
    bbox: list | None

    def ref(self, document_id: str | None) -> dict:
        r = {"page": self.page, "lines": [self.line], "document_id": document_id}
        if self.bbox:
            r["bbox"] = self.bbox
        return r


def read_recap(pages) -> list[Category]:
    """The estimate's "Recap by Category" rows (name, amount, page): a category's line items total with its share of
    the estimate. Subtotals, O&P, tax and the total are not categories."""
    out: list[Category] = []
    for p in pages:
        inside = False
        for ln in _lines(p):
            text = ln.get("text") or ""
            first = terms.cells(text)[0]
            if terms.RECAP_CATEGORY_HEAD.match(first):
                inside = True
                continue
            if not inside:
                continue
            if terms.RECAP_HEAD.match(first) or terms.SUMMARY_HEAD.match(first) or terms.RECAP_TOTAL.match(first):
                inside = not terms.RECAP_TOTAL.match(first) and bool(terms.RECAP_CATEGORY_HEAD.match(first))
                continue
            if terms.RECAP_SECTION.match(first) or terms.RECAP_SUBTOTAL.match(first) or terms.summary_key(first):
                continue
            if not terms.share_line(text):
                continue
            amts = terms.amounts(" | ".join(terms.cells(text)[1:]))
            if amts:
                out.append(Category(first, amts[0], _num(p), ln.get("id"), text, ln.get("bbox")))
    return out


# ---------------------------------------------------------------- billing corrections (every invoice)
def corrections(lines: list[dict]) -> list[list[int]]:
    """Groups of an invoice's lines (indexes into `lines`, in order) that net to zero: a run of 2 to WINDOW neighbouring
    lines with a negative amount among them, smallest run first; else a negative line and one earlier or later line of
    the same amount. Lines with no amount are skipped."""
    amt = [l.get("total") for l in lines]
    used: set[int] = set()
    groups: list[list[int]] = []
    for j, a in enumerate(amt):
        if a is None or a >= 0 or j in used:
            continue
        best = None
        for w in range(2, WINDOW + 1):
            for start in range(j - w + 1, j + 1):  # runs that end at the negative line come first
                idx = list(range(start, start + w))
                if start < 0 or idx[-1] >= len(amt) or any(i in used or amt[i] is None for i in idx):
                    continue
                if abs(sum((amt[i] for i in idx), D0)) <= ZERO:
                    best = idx
                    break
            if best:
                break
        if best is None:
            best = next(([i, j] for i in range(len(amt)) if i != j and i not in used and amt[i] is not None
                         and abs(amt[i] + a) <= ZERO), None)
        if best:
            groups.append(sorted(best))
            used |= set(best)
    return groups


# ---------------------------------------------------------------- one invoice against the estimate
def _cited(l: dict) -> list[str]:
    return [i for r in l.get("refs") or [] for i in (r.get("lines") or [])]


def review(inv: dict, est_pages, est_doc_id: str | None) -> dict:
    """What this module decides for one invoice (financial.invoices() entry): {"lines": {row: decision}, "pay_app":
    the card the screens show, or None}. A decision: {"status": "correction" | "match" | "over", ...}. Lines without a
    decision go through the usual checks. `est_pages`: the current estimate's pages (None: no estimate)."""
    lines = inv["lines"]
    decided: dict[int, dict] = {}
    pages = inv.get("page_rows")
    pa = read(pages) if pages else None

    def billed_of(l):  # on a pay application: the printed "completed to date" of its row when the columns add up
        row = pa.row_of(_cited(l)) if pa is not None else None
        return row.completed if row is not None and row.checked else l.get("total")

    groups = corrections([{**l, "total": billed_of(l)} for l in lines])
    corr_view = []
    for gi, g in enumerate(groups):
        ls = [lines[i] for i in g]
        view = {"rows": [l["row"] for l in ls], "descriptions": [l.get("description") for l in ls],
                "amounts": [_m(billed_of(l)) for l in ls], "net": _m(sum((billed_of(l) for l in ls), D0)),
                "refs": [r for l in ls for r in l.get("refs") or []]}
        corr_view.append(view)
        for l in ls:
            decided[l["row"]] = {"status": "correction", "group": gi, "rows": view["rows"], "net": view["net"]}

    if pa is None:
        return {"lines": decided, "pay_app": None,
                "corrections": corr_view} if corr_view else {"lines": decided, "pay_app": None, "corrections": []}

    did = inv["document"].id
    recap = read_recap(est_pages) if est_pages else []
    summary = estsummary.read_summary(est_pages) if est_pages else estsummary.Summary()

    # each stored line with its G703 row (by the printed line it cites) and the amount billed to date
    todo = []
    for l in lines:
        if l["row"] in decided:
            continue
        row = pa.row_of(_cited(l))
        billed = billed_of(l)
        desc = row.description if row is not None else (l.get("description") or "")
        if terms.summary_key(desc) or billed is None:
            continue
        todo.append((l, row, desc, billed))

    free = list(range(len(recap)))
    rows_view = []

    def take(l, row, cat_i, how, billed, status):
        c = recap[cat_i]
        free.remove(cat_i)
        d = {"status": status, "how": how, "billed": _m(billed), "category": c.name, "allowed": _m(c.amount),
             "page": c.page, "estimate_refs": [c.ref(est_doc_id)],
             "billed_refs": [row.ref(did)] if row is not None else l.get("refs") or [],
             "difference": _m(billed - c.amount),
             # billed read from the printed line whose columns add up (else the reader's total)
             "printed": True if row is not None and row.checked else None}
        decided[l["row"]] = d
        rows_view.append({"row": l["row"], "description": l.get("description"), **d})

    left = []
    for l, row, desc, billed in todo:  # 1. same category, same amount
        hit = next((i for i in free if terms.same_category(desc, recap[i].name)
                    and abs(billed - recap[i].amount) <= TOLERANCE), None)
        if hit is not None:
            take(l, row, hit, "category", billed, "match")
        else:
            left.append((l, row, desc, billed))
    left2 = []
    for l, row, desc, billed in left:  # 2. same category, another amount: above it is a variance, below it is billed so far
        hit = next((i for i in free if terms.same_category(desc, recap[i].name)), None)
        if hit is not None:
            take(l, row, hit, "category", billed, "over" if billed > recap[hit].amount + TOLERANCE else "match")
        else:
            left2.append((l, row, desc, billed))
    for l, row, desc, billed in left2:  # 3. the same amount, the recap's alone, under another name
        same = [i for i in free if abs(billed - recap[i].amount) <= TOLERANCE]
        rivals = [x for x in left2 if x[3] is not None and abs(x[3] - billed) <= TOLERANCE]
        if len(same) == 1 and len(rivals) == 1:
            take(l, row, same[0], "category_amount", billed, "match")

    # O&P and tax lines against the estimate's summary (the reader sets them aside as summary rows: read from the page)
    summ = []
    for row in pa.rows:
        k = terms.summary_key(row.description)
        if k not in ("overhead", "profit", "overhead_profit", "sales_tax"):
            continue
        item = summary.one(k)
        billed = row.completed
        st = ("unable" if item is None or billed is None else
              "over" if billed > item.value + TOLERANCE else "match")
        summ.append({"key": k, "item": row.item, "description": row.description, "billed": _m(billed),
                     "allowed": _m(item.value) if item else None, "label": item.label if item else None,
                     "page": item.page if item else None, "status": st,
                     "difference": _m(billed - item.value) if item and billed is not None else None,
                     "billed_refs": [row.ref(did)], "estimate_refs": [item.ref(est_doc_id)] if item else []})

    # G702 arithmetic and the contract sum against the estimate's RCV
    g = {k: v.value for k, v in pa.g702.items()}
    checks = []

    def arith(label, computed, key, parts):
        if computed is None or key not in g:
            return
        checks.append({"label": label, "computed": _m(computed), "printed": _m(g[key]),
                       "ok": abs(computed - g[key]) <= TOLERANCE,
                       "refs": [pa.g702[k].ref(did) for k in (*parts, key) if k in pa.g702]})

    def get(*ks):
        return None if any(k not in g for k in ks) else [g[k] for k in ks]

    if (v := get("original_contract_sum", "change_orders")):
        arith("Contract sum to date = original contract sum + change orders", v[0] + v[1], "contract_sum_to_date",
              ("original_contract_sum", "change_orders"))
    if (v := get("completed_stored", "retainage")):
        arith("Total earned less retainage = completed and stored to date - retainage", v[0] - v[1],
              "earned_less_retainage", ("completed_stored", "retainage"))
    if (v := get("earned_less_retainage", "previous_certificates")):
        arith("Current payment due = earned less retainage - previous certificates", v[0] - v[1], "current_payment_due",
              ("earned_less_retainage", "previous_certificates"))
    if (v := get("contract_sum_to_date", "earned_less_retainage")):
        arith("Balance to finish = contract sum to date - earned less retainage", v[0] - v[1], "balance_to_finish",
              ("contract_sum_to_date", "earned_less_retainage"))
    if pa.grand is not None and pa.grand.completed is not None and "completed_stored" in g:
        checks.append({"label": "Completed and stored to date = the continuation sheet's grand total",
                       "computed": _m(pa.grand.completed), "printed": _m(g["completed_stored"]),
                       "ok": abs(pa.grand.completed - g["completed_stored"]) <= TOLERANCE,
                       "refs": [pa.grand.ref(did), pa.g702["completed_stored"].ref(did)]})
    rcv = summary.one("rcv")
    contract = None
    if "original_contract_sum" in g and rcv is not None:
        contract = {"contract_sum": _m(g["original_contract_sum"]), "rcv": _m(rcv.value), "rcv_page": rcv.page,
                    "ok": abs(g["original_contract_sum"] - rcv.value) <= TOLERANCE,
                    "refs": [pa.g702["original_contract_sum"].ref(did), rcv.ref(est_doc_id)]}

    cats = [d for d in rows_view]
    card = {"version": VERSION, "rows": len(pa.rows), "recap_categories": len(recap),
            "recap_page": recap[0].page if recap else None,
            "categories": cats, "matched": sum(d["status"] == "match" for d in cats),
            "over": sum(d["status"] == "over" for d in cats),
            "unmatched": [{"row": l["row"], "description": l.get("description"), "billed": _m(b)}
                          for l, _, _, b in todo if l["row"] not in decided],
            "summary_lines": summ, "g702": [{"key": k, "label": terms.G702_LABEL[k], "value": _m(v.value),
                                              "refs": [v.ref(did)]} for k, v in pa.g702.items()],
            "g702_checks": checks, "contract_vs_rcv": contract, "corrections": corr_view}
    return {"lines": decided, "pay_app": card, "corrections": corr_view}
