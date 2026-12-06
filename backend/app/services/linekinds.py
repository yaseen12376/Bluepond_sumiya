"""What a table row the reader made really is: a line item, or a part of the document's own summary or context
(lines-v1, 30 Nov 2026).

On the real Xactimate estimates (CLM-90009 to 90011) the reader's "lines" added up to 2.6 to 3.9 times the printed total,
while the numbered lines alone added up to it (98.4 %, 100 %, 100 %). The rest were:
- recap rows: a room's or a category's subtotal with its share of the estimate. Xactware describes recaps as the
  costs of line items grouped by room or category, with their percentage of the entire estimate total;
- room and area totals lines ("Totals: Kitchen 0.37 281.68", "Total: Unit 12 1.55 3,811.67");
- room measurement blocks and missing walls ("526.10 SF Walls", "Missing Wall 3' 10" X 8' Opens into ..."), sketch
  labels (vision/pagetext.py), and the summary's O&P, tax and RCV lines.
They carried 51 to 76 % of the estimate's flagged potential leakage: a room subtotal "is not in the adjuster's
inventory", and the same money was counted twice. One CLM-90011 "invoice" was all recap rows.

A row is kept as a line by rules on its own cells and the printed text it cites, never by a model. A row the rules set
aside keeps its stored reading (nothing is overwritten); it is counted on the screens ("not counted as lines: ...") and
is not listed, checked, added up or exported as a line.

Order of the tests (the first that holds names the row):
1. sketch: cited only on drawing pages, no amount (facts.from_drawing, cite-v1);
2. a numbered line (its code is a bare number, or its description starts "12. "): a line, unless every amount it
   carries is 0.00 ("zero": the user's "if it's $0 don't show it"). A numbered row with no amount read is a line the
   reading missed and stays, for a person;
3. not numbered: recap (its printed text ends in a share like "1.02%" and it has no quantity), totals, summary (O&P,
   tax, RCV, ACV, deductible ...), measurements without an amount, blank (no amount and no line code: a row with its
   own code and no amount stays a line, like a numbered one), fragment (an amount but neither a number nor a
   description). With SCOPE_PAGES=on, a row with a quantity and no amount that cites a printed line starting with its
   item number is a numbered line, not blank or measure (scope-pages-v1, 6 Dec: a quantity-only repair scope);
4. what is left, on a numbered document whose numbered lines add up to its printed total, is "extra": the total proves
   the numbered lines are all of it. Otherwise it stays a line (an estimate without line numbers keeps all its rows).
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

VERSION = "lines-v1"

LABEL = {  # how the screens name what was set aside
    "recap": "recap rows (a room's or category's subtotal and share)",
    "total": "room and area totals",
    "summary": "summary lines (O&P, tax, RCV, ACV)",
    "measure": "room measurements and missing walls",
    "sketch": "sketch labels",
    "zero": "lines at $0.00",
    "blank": "rows with no amount",
    "fragment": "rows with neither a line number nor a description",
    "extra": "rows without a line number (the numbered lines add up to the printed total)",
}
MONEY_CELLS = ("unit_price", "total", "rcv", "acv", "amount")
NUMBERED_SHARE = 0.8  # a document is numbered when this share of its priced rows carries a line number
TIE_ABS = Decimal("1.00")  # the numbered lines "add up" to the printed total within the larger of these
TIE_REL = Decimal("0.005")

LINE_NO = re.compile(r"^\s*\d{1,4}\.?\s*$")
DESC_NO = re.compile(r"^\s*\d{1,4}\.\s+\S")
SHARE_END = re.compile(r"\d+(?:\.\d{1,2})?\s*%\s*$")
TOTALS = re.compile(r"(?i)^\s*(?:line\s+item\s+|area\s+|level\s+|room\s+|grand\s+)?(?:sub-?)?totals?\b")
SUMMARY = re.compile(r"(?i)\b(?:o\s*&\s*p|overhead|profit|sales\s+tax|material\s+tax|tax\b|replacement\s+cost|"
                     r"actual\s+cash|rcv\b|acv\b|depreciation|deductible|net\s+claim|coverage\b|policy\s+limit)")
MEASURE = re.compile(r"(?i)missing\s+wall|opens\s+into|\bheight\s*:|\d[\d,]*(?:\.\d+)?\s*(?:sf|lf|sy)\s+"
                     r"(?:walls?\b|ceil|floor|perim)")
CITED_NO = re.compile(r"(?m)^\s*\d{1,4}\.\s+\S")  # a cited printed line that starts with its item number


def _value(c):
    return c.get("value") if isinstance(c, dict) else c


def _dec(v) -> Decimal | None:
    if v in (None, ""):
        return None
    s = re.sub(r"[^\d.\-()]", "", str(v))
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    try:
        d = Decimal(s)
    except (InvalidOperation, ValueError):
        return None
    return -d if neg else d


def money(cells: dict) -> str:
    """"priced" (an amount other than 0), "zero" (amounts, all 0.00) or "none" (no amount read)."""
    vals = [_dec(_value(cells.get(k))) for k in MONEY_CELLS]
    vals = [v for v in vals if v is not None]
    if not vals:
        return "none"
    return "priced" if any(v != 0 for v in vals) else "zero"


def numbered(cells: dict) -> bool:
    code = str(_value(cells.get("code")) or "")
    return bool(LINE_NO.match(code)) or bool(DESC_NO.match(str(_value(cells.get("description")) or "")))


def flat(text: str | None) -> str:
    return re.sub(r"\s+", " ", (text or "").replace(" | ", " ")).strip()


def cited_number(cells: dict, cited: str | None) -> bool:
    """scope-pages-v1 (SCOPE_PAGES=on): a row with a quantity that cites a printed line starting with its item number
    ("21. Baseboard - 3 1/4" | 13.89 LF") is a numbered line, though the reading left the number out of its cells.
    CLM-90010's quantity-only repair scope prints no amounts, so such a row was "blank" (no amount, no code) and 234 of
    its 405 rows were set aside; whether a real line was listed came down to the model copying "21." or not. `cited`:
    the printed lines the row cites, one per line (facts.kinds_of)."""
    from app.vision.route import scope_pages_on

    return (scope_pages_on() and _dec(_value(cells.get("qty"))) not in (None, Decimal(0))
            and bool(CITED_NO.search(cited or "")))


def row_kind(cells: dict, cited: str, sketch: bool = False) -> str:
    """The kind of one row from its cells and the printed text of the lines it cites (before the document rule)."""
    m = money(cells)
    if sketch and m != "priced":
        return "sketch"
    if numbered(cells):
        return "zero" if m == "zero" else "line"
    desc = flat(_value(cells.get("description")))
    text = flat(cited) or desc
    has_qty = _dec(_value(cells.get("qty"))) not in (None, Decimal(0))
    if not has_qty and (SHARE_END.search(text) or SHARE_END.search(desc)):
        return "recap"
    if TOTALS.match(desc) or TOTALS.match(text):
        return "total"
    if not has_qty and (SUMMARY.search(desc) or (not desc and SUMMARY.search(text))):
        return "summary"
    if m != "priced":
        if m == "none" and cited_number(cells, cited):  # a quantity-only scope's numbered line (SCOPE_PAGES)
            return "line"
        if MEASURE.search(desc) or MEASURE.search(text):
            return "measure"
        if m == "zero":
            return "zero"
        # a row with its own line code ("B1", "DRY 1/2") is, like a numbered row, a line the reading missed the amount
        # of: it stays, for a person. A label or heading carries no code (none of the 139 rows set aside as blank on
        # CLM-90008 to 90010 did)
        return "line" if str(_value(cells.get("code")) or "").strip() else "blank"
    if not desc:
        return "fragment"
    return "line"


def is_numbered_doc(rows: list[tuple[dict, str]]) -> bool:
    """rows: (cells, kind). Most priced rows carry a line number."""
    priced = [c for c, _ in rows if money(c) == "priced"]
    return bool(priced) and sum(1 for c in priced if numbered(c)) >= NUMBERED_SHARE * len(priced)


def close(a: Decimal, b: Decimal) -> bool:
    """Two totals agree: within the larger of $1 and 0.5 % of the printed one."""
    return abs(a - b) <= max(TIE_ABS, abs(b) * TIE_REL)


def ties_out(rows: list[tuple[dict, str]], printed: list[Decimal]) -> bool:
    """The numbered lines' totals add up to one of the document's printed totals (`printed`: the candidates, e.g. the
    line item total, it plus the tax, the RCV, the RCV less O&P; which one a report's TOTAL column matches varies)."""
    s = sum((_dec(_value(c.get("total"))) or Decimal(0) for c, k in rows if k == "line" and numbered(c)), Decimal(0))
    return s > 0 and any(p is not None and p > 0 and close(s, p) for p in printed)


def classify(rows: list[tuple[dict, str, bool]], printed: list[Decimal]) -> list[str]:
    """Kinds for one document's rows, in order. rows: (cells, cited text, sketch). `printed`: the document's printed
    totals its line items may add up to (facts.printed_totals)."""
    kinds = [row_kind(c, t, s) for c, t, s in rows]
    pairs = [(c, k) for (c, _, _), k in zip(rows, kinds)]
    num = [numbered(c) or cited_number(c, t) for c, t, _ in rows]  # a row citing its printed number is numbered too
    if any(k == "line" and not n for (_, k), n in zip(pairs, num)) and is_numbered_doc(pairs) and ties_out(pairs, printed):
        kinds = ["extra" if k == "line" and not n else k for (_, k), n in zip(pairs, num)]
    return kinds
