"""Table rows read by rules from word positions (rows-v1, 14 Nov 2026).

Estimates, invoices and ledgers print their line items as columns under a header row (DESCRIPTION, QTY, UNIT,
PRICE / RATE / UNIT COST, REMOVE, REPLACE, TAX, O&P, RCV / TOTAL / AMOUNT, AGE/LIFE, DEP %, DEPREC., ACV). On a
digital page every value is printed text, so reading it by its x-position is exact, and a 4 GB GPU need not
re-type hundreds of rows (CLM-90009: about 1,800 rows in its estimates and invoice ledger).

- Columns come from the header's words (a header may span two lines, e.g. UNIT over PRICE; two labels printed with no
  gap, "QUANTITYUNIT PRICE", are split). Each value goes to the column whose region holds it; two placements are tried
  (word centres, right edges) and the one whose rows check out wins. A page without a header continues the previous
  page's columns. On a scanned page the OCR's phrases are split into words first, so scans are read the same way.
- A wrapped description (the next line, directly below, text only) joins its row. A text-only line after a gap is a
  room or section heading and fills the `room` cell of the rows under it ("CONTINUED - Kitchen" continues Kitchen).
- Checks: qty x price (+ tax + O&P) = total (Xactimate's remove + replace is the price), RCV - depreciation = ACV,
  each room or section subtotal, and the grand total. A row checks out when its arithmetic holds, or when it has
  none (a lump sum) and the subtotal it belongs to adds up. Below the grand total, single amounts are the summary
  (RCV, less depreciation, net claim), not rows; of several grand-total lines the first that adds up is kept.
- A second candidate is PyMuPDF's find_tables (ruling lines first, then text alignment), for pages the words do not
  reconcile; the candidate with more rows that check out wins, page by page.
- Every row cites its line ids. Pages whose rows do not all check out, or that still hold a line shaped like a row (two
  or more amounts, not a total) that no reading took, are left to the model (`pages_open`, `strays`): a page is never
  "done" with rows silently missing. The model then gets those pages as column-aligned text with the header repeated
  (`aligned_lines`), without the rows already checked.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from app.money import q as money_q
from app.vision import grounding as g
from app.vision.document import DocContent, Line
from app.vision.document import Page as VPage

VERSION = "rows-v1"
KINDS = {"estimate", "invoice"}

# header wording -> column. Two-word labels first, so "UNIT PRICE" is not read as UNIT + PRICE.
_LABELS: list[tuple[str, str]] = [
    (r"item\s+description|line\s+item|description\s+of\s+work", "description"),
    (r"unit\s+price|unit\s+cost|unit\s+rate|price\s+each|rate\s*/\s*unit", "unit_price"),
    (r"line\s+total|total\s+amount|ext(?:ended|\.)?\s+(?:price|amount|total)|total\s+price|total\s*\(rcv\)|amount\s+due", "total"),
    (r"dep(?:rec(?:iation)?)?\.?\s*%|%\s*dep(?:rec)?\.?", "dep_pct"),
    (r"age\s*/\s*life|age\s+life", "age_life"),
    (r"o\s*&\s*p|oh\s*&\s*p|overhead\s*(?:&|and)\s*profit", "op"),
    (r"sales\s+tax", "tax"),
    (r"description|desc\.?|activity|service", "description"),
    (r"qty\.?|quantity|quant\.?", "qty"),
    (r"hours|hrs\.?|days", "hours"),
    (r"unit|uom|u/m", "unit"),
    (r"price|rate|cost|each", "unit_price"),
    (r"remove", "remove"),
    (r"replace", "replace"),
    (r"tax", "tax"),
    (r"rcv|total|amount|extension|ext\.?|charge", "total"),
    (r"deprec\.?|depreciation|dep\.", "depreciation"),
    (r"acv", "acv"),
    (r"cond\.?|condition", "cond"),
    (r"age|life", "age_life"),
    (r"date", "date"),
    (r"item\s*#?|code|line\s*#|no\.|#", "code"),
]
_LABEL_RX = [(re.compile(rf"(?i)^(?:{p})$"), c) for p, c in _LABELS]
NUMERIC_COLS = {"qty", "hours", "unit_price", "remove", "replace", "tax", "op", "total", "dep_pct", "depreciation", "acv"}
MONEY_COLS = {"unit_price", "remove", "replace", "tax", "op", "total", "depreciation", "acv"}
SUMMED = ("tax", "op", "total", "depreciation", "acv")

NUM = re.compile(r"^[<(]?-?\$?\s?\d[\d,]*(?:\.\d+)?[>)]?%?$")
PCT = re.compile(r"^\d{1,3}(?:\.\d+)?\s?%$")
AGE = re.compile(r"^\d{1,3}\s?/\s?\d{1,3}(?:\s?yrs?\.?)?$", re.I)
DATE = re.compile(r"^\d{1,2}/\d{1,2}/\d{2,4}$")
LINE_NO = re.compile(r"^\d{1,4}\.$")
CODE = re.compile(r"^(?:[A-Z]{1,3}-?\d{1,4}|\d{1,4})$")
UNIT = re.compile(r"^[A-Za-z][A-Za-z./-]{0,9}$")
SECTION_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9 &/,'.#-]*$")  # a room or section name: no brackets, no amounts
TOTAL_RX = re.compile(r"(?i)\b(totals?|sub-?totals?|grand\s+total|balance\s+due|amount\s+due|total\s+due|page\s+total|"
                      r"line\s+item\s+totals?)\b")
GRAND_RX = re.compile(r"(?i)(line\s+item\s+totals?|grand\s+total|invoice\s+total|total\s+due|balance\s+due|amount\s+due|"
                      r"estimate\s+total|^total\s*(rcv)?\s*:?$)")
CONTINUED = re.compile(r"(?i)^\s*(?:continued\s*[-:–]\s*|cont(?:inued|'d)\.?\s+)|\s*[-–(]\s*continued\)?\s*$")
WRAP_GAP = 1.35  # a wrapped line sits within this many line heights of the line above
SECTION_MAX = 60


@dataclass
class Tok:
    x0: float
    x1: float
    text: str
    conf: float | None = None

    @property
    def xc(self) -> float:
        return (self.x0 + self.x1) / 2


@dataclass
class Col:
    name: str
    x0: float
    x1: float


@dataclass
class Model:
    """A table's columns: header labels with their x-spans, left to right."""
    cols: list[Col]
    page: int
    header_lines: list[str]
    header_text: str

    @property
    def numeric(self) -> list[Col]:
        return [c for c in self.cols if c.name in NUMERIC_COLS]

    def bounds(self) -> list[tuple[Col, float, float]]:
        """Each column's region: from the midpoint with its left neighbour to the midpoint with its right one."""
        out = []
        for i, c in enumerate(self.cols):
            lo = -1.0 if i == 0 else (self.cols[i - 1].x1 + c.x0) / 2
            hi = 2.0 if i == len(self.cols) - 1 else (c.x1 + self.cols[i + 1].x0) / 2
            out.append((c, lo, hi))
        return out


@dataclass
class Result:
    rows: list[dict] = field(default_factory=list)
    pages_done: set[int] = field(default_factory=set)  # table pages whose rows all check out
    pages_open: set[int] = field(default_factory=set)  # table pages left to the model
    row_lines: set[str] = field(default_factory=set)  # line ids of rows read here (not resent for fields)
    totals: dict = field(default_factory=dict)  # printed grand totals by column, with their line
    subtotals: list[dict] = field(default_factory=list)
    models: dict[int, Model] = field(default_factory=dict)
    method: dict[int, str] = field(default_factory=dict)  # page -> "words" | "find_tables"
    found: dict[int, int] = field(default_factory=dict)  # page -> rows seen by rules, checked or not (sizes model calls)
    strays: dict[int, list[str]] = field(default_factory=dict)  # page -> lines shaped like rows that no reading took

    def summary(self) -> dict:
        ok = sum(1 for r in self.rows if not r["review"])
        return {"version": VERSION, "rows": len(self.rows), "rows_ok": ok, "pages_done": sorted(self.pages_done),
                "pages_open": sorted(self.pages_open), "unread_lines": sum(len(v) for v in self.strays.values()),
                "subtotals": len(self.subtotals),
                "subtotals_ok": sum(1 for s in self.subtotals if s.get("ok")),
                "grand_total_ok": self.totals.get("ok"), "methods": sorted(set(self.method.values()))}


# ---------------------------------------------------------------- tokens
def dep_kind(s: str | None) -> str | None:
    """Xactimate prints recoverable depreciation in parentheses and non-recoverable in angle brackets (PRD v2.1 §11.8):
    'recoverable' | 'non_recoverable', or None when the amount carries neither mark (the type is then not verified)."""
    t = (s or "").strip().replace("$", "").replace(" ", "")
    if t.startswith("(") and t.endswith(")"):
        return "recoverable"
    if t.startswith("<") and t.endswith(">"):
        return "non_recoverable"
    return None


def dec(s: str | None) -> Decimal | None:
    """'$1,234.56' -> 1234.56; '(12.34)' (recoverable) and '<12.34>' (Xactimate's non-recoverable) are both deductions,
    so both come back negative; the magnitude is the caller's choice (`dep_kind` tells which of the two it was, PRD v2.1
    §11.8). The sign is kept here."""
    if s is None:
        return None
    t = s.strip().replace("$", "").replace(",", "").replace(" ", "")
    neg = t.startswith("(") and t.endswith(")") or t.startswith("<") and t.endswith(">") or t.startswith("-")
    t = t.strip("()<>%-")
    if not t:
        return None
    try:
        v = Decimal(t)
    except InvalidOperation:
        return None
    return -v if neg else v


def _tokens_from_text(line: Line) -> list[Tok]:
    """No stored word positions (a page ingested before rows-v1): cells spread over the line box by their length."""
    cells = [c for c in line.text.split(" | ")]
    total = sum(len(c) + 3 for c in cells) or 1
    x0, x1 = line.bbox[0], line.bbox[2]
    w, pos, out = x1 - x0, 0, []
    for c in cells:
        a = x0 + w * pos / total
        pos += len(c) + 3
        b = x0 + w * (pos - 3) / total
        words = c.split()
        span = (b - a) / max(sum(len(x) + 1 for x in words), 1)
        cur = a
        for wd in words:
            out.append(Tok(cur, cur + span * len(wd), wd))
            cur += span * (len(wd) + 1)
    return out


def page_tokens(p: VPage) -> list[list[Tok]]:
    """Per line, its words left to right."""
    out: list[list[Tok]] = [[] for _ in p.lines]
    words = (p.meta or {}).get("words")
    if words:
        for li, x0, x1, t, c in words:
            if not 0 <= li < len(out):
                continue
            s = str(t)
            if " " not in s.strip():
                out[li].append(Tok(x0, x1, s.strip(), c))
                continue
            # an OCR box holds a phrase ("96.00 SF", "COND. DEP %"): its words spread over the box by their length
            span, pos = (x1 - x0) / max(len(s), 1), 0
            for w in s.split():
                k = s.index(w, pos)
                out[li].append(Tok(x0 + span * k, x0 + span * (k + len(w)), w, c))
                pos = k + len(w)
    for i, ln in enumerate(p.lines):
        if not out[i]:
            out[i] = _tokens_from_text(ln)
        out[i].sort(key=lambda t: t.x0)
    return out


def _cells(toks: list[Tok]) -> list[Tok]:
    """Words joined into cells: a gap wider than ~1.6 characters starts a new cell (as group_rows does)."""
    cells: list[Tok] = []
    for t in toks:
        if cells:
            prev = cells[-1]
            cw = (prev.x1 - prev.x0) / max(len(prev.text), 1)
            if t.x0 - prev.x1 <= 1.6 * cw:
                cells[-1] = Tok(prev.x0, t.x1, f"{prev.text} {t.text}", prev.conf)
                continue
        cells.append(Tok(t.x0, t.x1, t.text, t.conf))
    return cells


def label_of(text: str) -> str | None:
    t = re.sub(r"\s+", " ", text.strip().strip(":")).strip()
    for rx, c in _LABEL_RX:
        if rx.match(t):
            return c
    return None


def _unglue(word: str) -> list[str]:
    """Two labels printed with no gap come out of the PDF as one word ('QUANTITYUNIT'): split where both halves are
    labels. The halves keep their characters, so positions by character count stay right."""
    if label_of(word) or len(word) < 6 or not word.isalpha() and "&" not in word and "/" not in word:
        return [word]
    for i in range(2, len(word) - 1):
        if label_of(word[:i]) and label_of(word[i:]):
            return [word[:i], word[i:]]
    return [word]


def _split_labels(cell: Tok) -> list[Col]:
    """One header cell -> one or more columns ('QTY UNIT PRICE' printed close together: QTY + UNIT PRICE)."""
    name = label_of(cell.text)
    if name:
        return [Col(name, cell.x0, cell.x1)]
    words = [w for word in cell.text.split() for w in _unglue(word)]
    if len(words) < 2:
        return []
    span = (cell.x1 - cell.x0) / max(len(cell.text), 1)
    out, i, pos = [], 0, 0
    while i < len(words):
        for j in (3, 2, 1):  # longest label first
            if i + j <= len(words):
                t = " ".join(words[i:i + j])
                name = label_of(t)
                if name:
                    a = cell.x0 + span * pos
                    out.append(Col(name, a, a + span * len(t)))
                    pos += len(t) + 1
                    i += j
                    break
        else:
            pos += len(words[i]) + 1
            i += 1
    return out


def header_model(p: VPage, toks: list[list[Tok]], start: int = 0) -> tuple[Model, int] | None:
    """The first header row at or after line `start`: >= 3 distinct column labels, a description among them or a
    total, and at most one number. A second header line directly below (UNIT over PRICE) is merged by x-overlap."""
    for i in range(start, len(p.lines)):
        cells = _cells(toks[i])
        if not cells or sum(1 for c in cells if NUM.match(c.text.replace(" ", ""))) > 1:
            continue
        cols = [c for cell in cells for c in _split_labels(cell)]
        names = {c.name for c in cols}
        if len(names) < 3 or not ({"description", "total", "acv", "unit_price"} & names) or len(cols) < 0.6 * len(cells):
            continue
        used = [p.lines[i].id]
        if i + 1 < len(p.lines) and _near(p.lines[i], p.lines[i + 1], 1.6):
            below = [c for cell in _cells(toks[i + 1]) for c in _split_labels(cell)]
            extra = _cells(toks[i + 1])
            if below and len(below) >= 0.6 * len(extra) and not any(NUM.match(c.text) for c in extra):
                cols = _merge_stacked(cols, below)
                used.append(p.lines[i + 1].id)
        cols = sorted(_dedupe(cols), key=lambda c: c.x0)
        if len({c.name for c in cols} & NUMERIC_COLS) < 2:
            continue
        return Model(cols, p.number, used, " | ".join(c.name for c in cols)), i + len(used)
    return None


def _merge_stacked(top: list[Col], below: list[Col]) -> list[Col]:
    out = list(top)
    for b in below:
        hit = next((t for t in out if min(t.x1, b.x1) - max(t.x0, b.x0) > 0), None)
        if hit is None:
            out.append(b)
            continue
        joined = label_of(f"{_word(hit.name)} {_word(b.name)}")
        hit.name = joined or (b.name if hit.name in ("unit", "code") else hit.name)
        hit.x0, hit.x1 = min(hit.x0, b.x0), max(hit.x1, b.x1)
    return out


def _word(name: str) -> str:
    return {"unit_price": "price", "dep_pct": "dep %", "age_life": "age/life", "op": "o&p"}.get(name, name)


def _dedupe(cols: list[Col]) -> list[Col]:
    """Two columns of one kind (RCV and TOTAL): the right-most total stays the total, the other is dropped."""
    seen: dict[str, Col] = {}
    for c in sorted(cols, key=lambda c: c.x0):
        if c.name in seen and c.name != "total":
            continue
        seen[c.name] = c
    return list(seen.values())


def _near(a: Line, b: Line, k: float) -> bool:
    h = max(a.bbox[3] - a.bbox[1], 1e-4)
    return a.page == b.page and -0.3 * h <= b.bbox[1] - a.bbox[3] <= k * h


# ---------------------------------------------------------------- one line against the columns
def _valuey(word: str) -> bool:
    """A word that belongs in a value column: an amount, a percent, a unit, an age/life, a date."""
    w = word.strip()
    return bool(NUM.match(w) or PCT.match(w) or AGE.match(w) or DATE.match(w) or w in ("%", "yrs", "yrs.", "yr")
                or (UNIT.match(w) and len(w) <= 6 and w.upper() == w))


def _place(m: Model, toks: list[Tok], how: str) -> tuple[list[Tok], dict[str, list[Tok]]]:
    """Description cells and each column's words. Words close together form a cell (as on the printed line), so a
    number inside a wrapped description ("lower 4 ft") stays in the description. A cell of values is placed word by
    word: `how` "centre" by the word's centre, "right" a number by its right edge (right-aligned columns under
    left-aligned headers). A text cell left of the first value column is description."""
    bounds = m.bounds()
    first_num = min((lo for c, lo, _hi in bounds if c.name in NUMERIC_COLS), default=2.0)

    def col_at(x: float) -> str | None:
        return next((c.name for c, lo, hi in bounds if lo <= x < hi), None)

    desc: list[Tok] = []
    cols: dict[str, list[Tok]] = {}
    for cell in _cells(toks):
        words = [t for t in toks if t.x0 >= cell.x0 - 1e-6 and t.x1 <= cell.x1 + 1e-6]
        if all(_valuey(w.text) for w in words) and cell.x1 > first_num:
            for t in ([cell] if AGE.match(cell.text) else words):  # "4/25 yrs" is one value
                x = t.x1 - 1e-4 if how == "right" and NUM.match(t.text) else t.xc
                col = col_at(x)
                if col is None or col == "description":
                    desc.append(t)
                else:
                    cols.setdefault(col, []).append(t)
            continue
        col = col_at(cell.xc)
        if col in ("code", "date") and len(words) == 1 and cell.x1 < first_num:
            cols.setdefault(col, []).append(cell)
        elif col == "unit" and cell.x1 < first_num and len(words) <= 2 \
                and all(UNIT.match(w.text) and len(w.text) <= 6 for w in words):
            cols.setdefault(col, []).append(cell)  # a unit column before the quantities (DATE ITEM DESCRIPTION UNIT QTY)
        elif cell.x0 < first_num or col in (None, "description"):
            desc.append(cell)
        else:
            cols.setdefault(col, []).append(cell)  # a text column inside the table (unit, cond, age/life)
    return desc, cols


def _values(m: Model, desc: list[Tok], cols: dict[str, list[Tok]]) -> dict | None:
    """Typed cell values of one data line, or None when it is not a row (no amount where the table has them)."""
    v: dict = {}
    words = " ".join(t.text for t in desc).split()  # by word: "18. Remove Carpet" is one printed cell
    while words and (LINE_NO.match(words[0]) or DATE.match(words[0])):
        if LINE_NO.match(words[0]):
            v.setdefault("code", words[0].rstrip("."))
        else:
            v.setdefault("date", words[0])
        words = words[1:]
    for name, ts in cols.items():
        text = " ".join(t.text for t in ts).strip()
        if name in ("qty", "hours"):
            nums = [t.text for t in ts if NUM.match(t.text)]
            rest = [t.text for t in ts if not NUM.match(t.text)]
            if not nums:
                return None
            v[name] = nums[0]
            if rest and "unit" not in cols and all(UNIT.match(x) for x in rest):
                v["unit"] = " ".join(rest)
        elif name == "unit":
            parts = text.split()
            if len(parts) >= 2 and NUM.match(parts[0]) and "qty" not in cols and "hours" not in cols \
                    and all(UNIT.match(x) for x in parts[1:]):
                v["qty"], v["unit"] = parts[0], " ".join(parts[1:])  # a right-aligned qty printed close to its unit
            elif text and not NUM.match(text):
                v["unit"] = text
        elif name == "dep_pct":
            t = text.replace(" ", "")
            if t and (PCT.match(t) or NUM.match(t)):
                v["dep_pct"] = t.rstrip("%")
        elif name == "age_life":
            v["age_life"] = text
        elif name in MONEY_COLS:
            nums = [t.text for t in ts if NUM.match(t.text)]
            if len(nums) != 1:
                if nums:
                    return None  # two amounts in one column: the columns do not fit this line
                continue
            v[name] = nums[0]
        elif name in ("code", "date", "cond"):
            v[name] = text
    v["description"] = " ".join(words).strip()
    have = {k for k in v if k in NUMERIC_COLS}
    if not ({"total", "acv"} & have):
        return None
    if len(have) < 2:  # a lump sum: one printed amount, with a description, shaped like money ("Page 1" is not)
        amt = v.get("total") or v.get("acv") or ""
        if not v["description"] or not re.search(r"\.\d{2}\)?>?$|^\$", amt):
            return None
    return v


def check(v: dict) -> dict:
    """The row's own arithmetic: qty x price (+ tax + O&P) = total, and total - depreciation = ACV."""
    d = {k: dec(v.get(k)) for k in ("qty", "hours", "unit_price", "remove", "replace", "tax", "op", "total", "depreciation", "acv")}
    out: dict = {}
    q = d["qty"] if d["qty"] is not None else d["hours"]
    price = d["unit_price"]
    if price is None and (d["remove"] is not None or d["replace"] is not None):
        price = (d["remove"] or Decimal(0)) + (d["replace"] or Decimal(0))
        out["price"] = str(price)
    t = d["total"]
    oks = []
    if q is not None and price is not None and t is not None:
        calc = money_q(q * price) + (d["tax"] or 0) + (d["op"] or 0)
        out["calc"] = str(calc)
        oks.append(abs(calc - t) <= max(Decimal("0.02"), abs(t) * Decimal("0.0005")))
    if t is not None and d["depreciation"] is not None and d["acv"] is not None:
        acv = t - abs(d["depreciation"])
        out["acv_calc"] = str(acv)
        oks.append(abs(acv - d["acv"]) <= Decimal("0.02"))
    if oks:
        out["ok"] = all(oks)
    return out


# ---------------------------------------------------------------- one page
@dataclass
class _Row:
    values: dict
    lines: list[str]
    page: int
    room: str | None
    arith: dict
    last: Line


def _section_text(desc: list[Tok]) -> str:
    return " ".join(t.text for t in desc).strip()


def read_page(p: VPage, m: Model, start: int, toks: list[list[Tok]], room: str | None, how: str) -> dict:
    """Rows, subtotals and the grand total of one page from line `start` on, with the columns `m`."""
    rows: list[_Row] = []
    subs: list[dict] = []
    grands: list[dict] = []
    strays: list[str] = []
    prev_kind, prev_line = "header", (p.lines[start - 1] if start > 0 else None)
    for i in range(start, len(p.lines)):
        ln = p.lines[i]
        desc, cols = _place(m, toks[i], how)
        text = _section_text(desc)
        valued = {k: v for k, v in cols.items() if k not in ("code", "date")}
        is_total = bool(TOTAL_RX.search(text)) or bool(TOTAL_RX.search(ln.text) and not text)
        if valued and is_total:
            vals = {}
            for name, ts in cols.items():
                nums = [t.text for t in ts if NUM.match(t.text)]
                if name in SUMMED and len(nums) == 1:
                    vals[name] = nums[0]
            if vals:
                label = re.sub(r"(?i)^\s*(totals?|sub-?totals?)\s*[:\-]?\s*", "", text).strip(" :")
                rec = {"page": p.number, "line": ln.id, "label": label or None, "values": vals, "room": room}
                if GRAND_RX.search(text) or GRAND_RX.search(ln.text):
                    grands.append(rec)
                else:
                    subs.append(rec)
                prev_kind, prev_line = "total", ln
                continue
        v = _values(m, desc, cols) if valued else None
        if v is not None and grands and not check(v):
            v = None  # below the grand total a single amount is the summary (RCV, less depreciation, net claim)
        if v is not None:
            v["room"] = room
            rows.append(_Row(v, [ln.id], p.number, room, check(v), ln))
            prev_kind, prev_line = "row", ln
            continue
        if not valued and text:
            heading = bool(cols) or bool(CONTINUED.search(text)) or (
                SECTION_NAME.match(text) and text.upper() == text and sum(c.isalpha() for c in text) >= 3
                and rows and rows[-1].values["description"].upper() != rows[-1].values["description"])
            if prev_kind == "row" and rows and not heading and _near(prev_line, ln, WRAP_GAP) and len(text) <= 160 \
                    and ln.bbox[0] >= rows[-1].last.bbox[0] - 0.01:
                r = rows[-1]
                r.values["description"] = f"{r.values['description']} {text}".strip()
                r.lines.append(ln.id)
                prev_line = ln
                continue
            if len(text) <= SECTION_MAX and not text.endswith(".") and not TOTAL_RX.search(text) \
                    and not re.search(r"\d+\.\d\d", text):
                name = CONTINUED.sub("", text).strip(" -–:")
                if name and not label_of(name):
                    room = name
                    prev_kind, prev_line = "section", ln
                    continue
        if _row_shaped(ln, is_total) and not grands:
            strays.append(ln.id)  # shaped like a row, read as none: the page is not done (find_tables, then the model)
        prev_kind, prev_line = "other", ln
    return {"rows": rows, "subs": subs, "grands": grands, "room": room, "strays": strays}


AMOUNT = re.compile(r"\d[\d,]*\.\d{2}\b")
MEASURE = re.compile(r"\d[\d,]*\.\d{2}\s*(?:SF|LF|SY|SQ|CF|CY)\b", re.I)


def _row_shaped(ln: Line, is_total: bool = False) -> bool:
    """A line that prints two or more amounts and is not a total: it should be a row of the table. A room's
    measurements (Xactimate: "352.00 SF Walls | 120.00 SF Ceiling", every amount followed by its unit) are not."""
    t = ln.text
    n = len(AMOUNT.findall(t))
    return not is_total and not TOTAL_RX.search(t) and n >= 2 and len(MEASURE.findall(t)) < n


def _score(rows: list[_Row]) -> int:
    return sum(1 for r in rows if r.arith.get("ok"))


def _rank(r: dict) -> tuple[int, int]:
    """How well one reading of a page did: rows that check out, then fewer lines left unread."""
    return _score(r["rows"]), -len(r.get("strays") or ())


# ---------------------------------------------------------------- columns from the data
BAND_TOL = 0.006  # values of one column line up within ~4 pt on a letter page
SKIP_BAND, SKIP_LABEL = 0.05, 0.02


def _clusters(pts: list[tuple[float, Tok]], kind: str) -> list[dict]:
    out: list[dict] = []
    for x, t in sorted(pts, key=lambda p: p[0]):
        if out and x - out[-1]["last"] <= BAND_TOL:
            b = out[-1]
            b["n"] += 1
            b["last"] = x
            b["x0"], b["x1"] = min(b["x0"], t.x0), max(b["x1"], t.x1)
        else:
            out.append({"kind": kind, "n": 1, "last": x, "x0": t.x0, "x1": t.x1})
    return out


def _cost(b: dict, c: Col) -> float:
    gap = max(0.0, c.x0 - b["x1"], b["x0"] - c.x1)
    if gap > 0.2:
        return 9.0
    if b["kind"] == "num" and c.name not in NUMERIC_COLS:
        gap += 0.1
    elif b["kind"] == "txt" and c.name in NUMERIC_COLS:
        gap += 0.03 if c.name in ("qty", "hours") else 0.1
    return gap


def refine(m: Model, p: VPage, toks: list[list[Tok]], start: int) -> Model | None:
    """Columns from the data. The numbers of one column line up on their right edge, units and dates on their left
    edge; each such band is matched to a header label in left-to-right order (a monotone alignment). A right-aligned
    column under a left-aligned header ("96" under "Qty", printed close to "Unit") then lands in its own column."""
    lines = []
    for i in range(start, len(p.lines)):
        vals = []
        for cell in _cells(toks[i]):
            ws = [t for t in toks[i] if t.x0 >= cell.x0 - 1e-6 and t.x1 <= cell.x1 + 1e-6]
            if ws and all(_valuey(w.text) for w in ws):
                vals += [cell] if AGE.match(cell.text) else ws
        if sum(1 for t in vals if NUM.match(t.text)) >= 2:
            lines.append(vals)
    if len(lines) < 2:
        return None
    bands = _clusters([(t.x1, t) for v in lines for t in v if NUM.match(t.text)], "num") \
        + _clusters([(t.x0, t) for v in lines for t in v if not NUM.match(t.text)], "txt")
    need = max(2, int(0.25 * len(lines)))
    bands = sorted((b for b in bands if b["n"] >= need), key=lambda b: (b["x0"] + b["x1"]) / 2)
    labels = [c for c in m.cols if c.name != "description"]
    if not bands or not labels:
        return None
    nb, nl = len(bands), len(labels)
    inf = float("inf")
    dp = [[inf] * (nl + 1) for _ in range(nb + 1)]
    back: dict[tuple[int, int], tuple[int, int, bool]] = {}
    dp[0][0] = 0.0
    for i in range(nb + 1):
        for j in range(nl + 1):
            cur = dp[i][j]
            if cur == inf:
                continue
            for di, dj, add, match in ((1, 0, SKIP_BAND, False), (0, 1, SKIP_LABEL, False), (1, 1, None, True)):
                a, b = i + di, j + dj
                if a > nb or b > nl:
                    continue
                cost = cur + (_cost(bands[i], labels[j]) if match else add)
                if cost < dp[a][b]:
                    dp[a][b], back[(a, b)] = cost, (i, j, match)
    i, j, pairs = nb, nl, {}
    while (i, j) in back:
        pi, pj, match = back[(i, j)]
        if match:
            pairs[pj] = bands[pi]
        i, j = pi, pj
    if len(pairs) < 2:
        return None
    cols = [Col(c.name, c.x0, c.x1) for c in m.cols if c.name == "description"]
    for k, c in enumerate(labels):
        b = pairs.get(k)
        cols.append(Col(c.name, b["x0"], b["x1"]) if b else Col(c.name, c.x0, c.x1))
    cols.sort(key=lambda c: (c.x0 + c.x1) / 2)
    return Model(cols, m.page, m.header_lines, m.header_text)


# ---------------------------------------------------------------- the document
def read(doc: DocContent, doc_type: str | None = None, *, find_tables: bool = True) -> Result:
    """Rule-read rows of every table in the document (estimate and invoice line items, ledgers). The reading is decided
    page by page: a text-layer page from its PDF words, an OCR page from its OCR word boxes, and a page the words do not
    reconcile also from PyMuPDF's table finder when the PDF is known (`doc.path`)."""
    res = Result()
    all_rows: list[_Row] = []
    grands: list[dict] = []
    pdf = _Pdf(doc.path if find_tables else None)
    try:
        _read_pages(doc, res, pdf, all_rows, grands)
    finally:
        pdf.close()
    _reconcile(all_rows, res, grands)
    res.rows = [_out(i, r, doc) for i, r in enumerate(all_rows, 1)]
    by_page: dict[int, list[dict]] = {}
    for r in res.rows:
        by_page.setdefault(r["page"], []).append(r)
    for pg in set(by_page) | set(res.strays):
        rs = by_page.get(pg, [])
        # done: every row read checks out and no line shaped like a row was left unread
        (res.pages_done if all(not r["review"] for r in rs) and not res.strays.get(pg) else res.pages_open).add(pg)
    res.row_lines = {x for r in res.rows if not r["review"] for x in r["lines"]}
    return res


def _read_pages(doc: DocContent, res: Result, pdf: _Pdf, all_rows: list[_Row], grands: list[dict]) -> None:
    model: Model | None = None
    room: str | None = None
    for p in doc.pages:
        if not p.lines:
            continue
        toks = page_tokens(p)
        found = header_model(p, toks)
        start = 0
        if found:
            model, start = found
        elif model is None:
            continue
        best = None
        fitted = refine(model, p, toks, start)
        for m_, how in [(fitted, "centre"), (fitted, "right"), (model, "centre"), (model, "right")]:
            if m_ is None:
                continue
            r = read_page(p, m_, start, toks, room, how)
            if best is None or _rank(r) > _rank(best):
                best, used = r, m_
        if not best["rows"] and not found:
            model = None  # the table ended on an earlier page
            continue
        method = "words"
        # the second candidate, for a page whose words leave rows unchecked or lines unread (or find a header but no
        # rows)
        if pdf.path is not None and (_score(best["rows"]) < len(best["rows"]) or best["strays"]
                                     or (found and not best["rows"])):
            alt = _find_tables(pdf, p, room)
            if alt is not None:
                alt["strays"] = _ft_strays(p, start, alt["rows"], best["grands"])
                if _rank(alt) > _rank(best):
                    # the printed subtotals and totals are the same lines whichever candidate read the rows
                    alt["subs"], alt["grands"], alt["room"] = best["subs"], best["grands"], best["room"]
                    best, method = alt, "find_tables"
        room = best["room"]
        res.models[p.number] = used
        res.method[p.number] = method
        res.found[p.number] = len(best["rows"])
        if best["strays"]:
            res.strays[p.number] = list(best["strays"])
        all_rows += best["rows"]
        res.subtotals += best["subs"]
        grands += best["grands"]


def _ft_strays(p: VPage, start: int, rows: list[_Row], grands: list[dict]) -> list[str]:
    """Lines under the header shaped like rows that the table finder's rows do not cite (above the grand total)."""
    cited = {x for r in rows for x in r.lines}
    stop = min((_ln(gr["line"]) for gr in grands if gr["page"] == p.number), default=1 << 30)
    return [ln.id for ln in p.lines[start:] if ln.id not in cited and _ln(ln.id) < stop and _row_shaped(ln)]


def _sum(rows: list[_Row], col: str) -> Decimal | None:
    vals = [dec(r.values.get(col)) for r in rows]
    vals = [abs(v) if col == "depreciation" else v for v in vals if v is not None]
    return sum(vals, Decimal(0)) if vals else None


def _reconcile(rows: list[_Row], res: Result, grands: list[dict] | None = None) -> None:
    """Subtotals against the rows above them (since the previous subtotal of the same kind), and the grand total
    against every row. A lump-sum row (no arithmetic of its own) checks out when its subtotal does. Of several
    grand-total lines (Xactimate's "Line Item Totals" row, then "Line Item Total" in its summary, which leaves out O&P)
    the first that checks out is the grand total."""
    start = 0
    order = {id(r): i for i, r in enumerate(rows)}
    for s in res.subtotals:
        # the rows since the previous subtotal, up to this subtotal's line (same page or earlier)
        upto = [r for r in rows[start:] if (r.page, _ln(r.lines[0])) < (s["page"], _ln(s["line"]))]
        if s.get("room"):
            same = [r for r in upto if r.room == s["room"]]
            upto = same or upto
        if not upto:  # a subtotal under the section totals (Subtotal, tax, total): every row above it
            upto = [r for r in rows if (r.page, _ln(r.lines[0])) < (s["page"], _ln(s["line"]))]
            s["scope"] = "all"
        checks, s["values"] = _sum_check(s["values"], upto, Decimal("0.02"))
        s["ok"] = bool(checks) and all(checks.values())
        s["rows"] = len(upto)
        s["checks"] = checks
        if s["ok"]:
            for r in upto:
                if "ok" not in r.arith:
                    r.arith["ok"] = True
                    r.arith["by"] = "subtotal"
        if upto:
            start = order[id(upto[-1])] + 1
    for gr in grands or []:
        checks, vals = _sum_check(gr["values"], rows, Decimal("0.05"))
        cand = {"page": gr["page"], "line": gr["line"], "values": vals, "checks": checks,
                "ok": bool(checks) and all(checks.values())}
        if not res.totals or cand["ok"] and not res.totals["ok"]:
            res.totals = cand
    if res.totals:
        if res.totals["ok"]:
            for r in rows:
                if "ok" not in r.arith:
                    r.arith["ok"], r.arith["by"] = True, "grand total"


def _sum_check(values: dict, rows: list[_Row], tol: Decimal) -> tuple[dict, dict]:
    """Printed sums against the rows ({col: ok}, and the values by column). One amount printed outside the table's
    columns (a summary block on the right: "Line item total  $172,052.00") is checked against the total column."""
    def ok(got: Decimal | None, pv: Decimal | None, col: str) -> bool | None:
        if got is None or pv is None:
            return None
        return abs(got - abs(pv) if col == "depreciation" else got - pv) <= max(tol, abs(pv) * Decimal("0.0002"))

    checks = {}
    for col, printed in values.items():
        c = ok(_sum(rows, col), dec(printed), col)
        if c is not None:
            checks[col] = c
    if len(values) == 1 and not any(checks.values()):
        printed = next(iter(values.values()))
        for col in ("total", "acv"):
            if ok(_sum(rows, col), dec(printed), col):
                return {col: True}, {col: printed}
    return checks, values


def _ln(line_id: str) -> int:
    try:
        return int(line_id.rsplit("L", 1)[1])
    except (IndexError, ValueError):
        return 0


def _norm(col: str, s: str | None) -> str | None:
    """Printed text -> the stored value: plain digits, a deduction as its magnitude, a percent without its sign."""
    if s is None or s == "":
        return None
    if col in NUMERIC_COLS:
        v = dec(s)
        if v is None:
            return None
        if col in ("depreciation",):
            v = abs(v)
        if col == "dep_pct":
            return format(v.normalize(), "f")
        return f"{v:.2f}" if "." in s or col in MONEY_COLS else format(v, "f")
    return s.strip()


def _out(i: int, r: _Row, doc: DocContent) -> dict:
    lmap = doc.line_map()
    ok = bool(r.arith.get("ok"))
    cells = {}
    for col, raw in r.values.items():
        val = _norm(col, raw) if col not in ("description", "room", "code", "date", "unit", "cond", "age_life") else (raw or None)
        if val is None:
            continue
        cells[col] = {"value": val, "check": {"status": "verified", "match": 1.0, "lines": r.lines}}
    kind = dep_kind(r.values.get("depreciation"))
    if kind and "depreciation" in cells:  # the amount is a magnitude; its kind is stored beside it (PRD v2.1 §11.8)
        cells["dep_kind"] = {"value": kind, "check": {"status": "verified", "match": 1.0, "lines": r.lines}}
    if "qty" not in cells and "hours" in cells:  # a labour line priced by the hour: its hours are the quantity
        cells["qty"] = {**cells["hours"], "check": {**cells["hours"]["check"], "derived": "hours"}}
    if "unit_price" not in cells and r.arith.get("price") is not None:
        # Xactimate prints REMOVE and REPLACE; the unit price is their sum, confirmed by the printed total
        cells["unit_price"] = {"value": f"{Decimal(r.arith['price']):.2f}",
                               "check": {"status": "verified" if ok else "unverified", "match": 1.0 if ok else None,
                                         "lines": r.lines, "derived": "remove + replace"}}
    return {"row": i, "page": r.page, "lines": r.lines, "refs": g._union([lmap[x] for x in r.lines if x in lmap]),
            "cells": cells, "arith": {k: v for k, v in r.arith.items() if k in ("calc", "acv_calc", "ok", "by")},
            "confidence": 1.0 if ok else 0.6, "review": not ok, "method": "rows"}


# ---------------------------------------------------------------- second candidate: PyMuPDF find_tables
class _Pdf:
    """The document's PDF, opened on first use and once per read (a 115-page ledger asks for many pages)."""

    def __init__(self, path):
        self.path = path
        self._doc = None
        self._failed = False

    def page(self, number: int):
        if self.path is None or self._failed:
            return None
        if self._doc is None:
            try:
                import fitz

                self._doc = fitz.open(self.path)
            except Exception:  # noqa: BLE001  (no PDF at that path: the words' rows stand)
                self._failed = True
                return None
        return self._doc[number - 1] if 0 < number <= len(self._doc) else None

    def close(self) -> None:
        if self._doc is not None:
            self._doc.close()
            self._doc = None


def _find_tables(pdf: _Pdf, p: VPage, room: str | None) -> dict | None:
    """Rows from PyMuPDF's table finder on one page, in read_page's shape: ruling lines first, then text alignment,
    and of every table found the one with the most rows that check out."""
    best = None
    try:
        pg = pdf.page(p.number)
        if pg is None:
            return None
        W, H = pg.rect.width or 1, pg.rect.height or 1
        for strategy in ("lines", "text"):
            for t in pg.find_tables(strategy=strategy).tables:
                out = _ft_rows(t, p, W, H, room)
                if out and out["rows"] and (best is None or _score(out["rows"]) > _score(best["rows"])):
                    best = out
            if best is not None and _score(best["rows"]) == len(best["rows"]):
                break  # every row checks out: the text strategy cannot do better
    except Exception:  # noqa: BLE001  (a candidate only: the words' rows stand)
        return best
    return best


def _ft_rows(t, p: VPage, W: float, H: float, room: str | None) -> dict | None:
    names = [label_of(str(h or "")) for h in (t.header.names or [])]
    if len({n for n in names if n} & NUMERIC_COLS) < 2:
        return None
    rows: list[_Row] = []
    for cells, r in zip(t.extract(), t.rows):
        if not r.bbox:
            continue
        y0, y1 = r.bbox[1] / H, r.bbox[3] / H
        lines = [ln for ln in p.lines if y0 - 0.002 <= (ln.bbox[1] + ln.bbox[3]) / 2 <= y1 + 0.002]
        if not lines:
            continue
        v: dict = {}
        for name, cell in zip(names, cells):
            if not name or cell is None:
                continue
            txt = " ".join(str(cell).split())
            if name == "description":
                v["description"] = txt
            elif name in NUMERIC_COLS:
                parts = txt.split()
                nums = [x for x in parts if NUM.match(x)]
                if nums:
                    v[name] = nums[0]
                    rest = [x for x in parts if not NUM.match(x)]
                    if name == "qty" and rest and "unit" not in names and all(UNIT.match(x) for x in rest):
                        v["unit"] = " ".join(rest)
            elif txt:
                v[name] = txt
        if not ({"total", "acv"} & set(v)) or TOTAL_RX.search(v.get("description", "")):
            continue
        v.setdefault("description", "")
        v["room"] = room
        rows.append(_Row(v, [ln.id for ln in lines], p.number, room, check(v), lines[-1]))
    return {"rows": rows, "subs": [], "grands": [], "room": room}


# ---------------------------------------------------------------- for the model: column-aligned text
WIDTH = 132


def header_line(m: Model) -> str:
    """The table's columns as one fixed-width line, for a chunk or page that does not print the header."""
    return f"[header from p. {m.page}] " + _layout([Tok(c.x0, c.x1, c.name.upper()) for c in m.cols])


def aligned_lines(p: VPage, m: Model | None, *, header: bool = True, skip: set[str] | frozenset[str] = frozenset()) -> list[str]:
    """The page as `[id] text` lines with every word at its x-position (a fixed-width layout), so a model sees
    which column a number is in. The table's header is repeated at the top when the page does not print it. `skip`:
    line ids left out (rows the rules already read)."""
    toks = page_tokens(p)
    out = []
    if header and m is not None and not any(ln.id in m.header_lines for ln in p.lines):
        out.append(header_line(m))
    for ln, ts in zip(p.lines, toks):
        if ln.id not in skip:
            out.append(f"[{ln.id}] {_layout(ts)}")
    return out


def _layout(toks: list[Tok]) -> str:
    buf = ""
    for t in sorted(toks, key=lambda t: t.x0):
        col = int(round(t.x0 * WIDTH))
        if len(buf) < col:
            buf += " " * (col - len(buf))
        elif buf:
            buf += " "
        buf += t.text
    return buf.rstrip()
