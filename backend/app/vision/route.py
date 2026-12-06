"""Which pages of a document the model reads, and how they are grouped into model calls.

Long documents are mostly boilerplate for extraction: a 60-page policy prints its limits on the declarations pages
and its water, mold and deductible wording in a handful of forms. Reading every page costs minutes per page on a 4 GB
card, so pages are chosen from their own text first (label keywords per field, clause headings, table rows), then
grouped:
- text-layer pages go together up to a character budget (they need no image);
- OCR / no-text pages go at most two per call, with their page images at 1280 px;
- a table is requested only from pages that look like table rows (or policy clause pages), and not at all from
  pages whose rows the rules read and checked (vision/rows.py: those rows' lines are not sent, and such a page is
  sent only when it prints a field's label or is the first page). A row is a line of three or more columns, or, with
  SCOPE_PAGES=on, a two-column item row (`_item_row`: a quantity-only repair scope's "21. Baseboard - 3 1/4" | 13.89 LF");
- a call asks for at most MAX_TABLE_ROWS rows: table pages are grouped by their rows, and a page with more is sent
  in chunks of lines, each under the table's header (column-aligned text from vision/rows.py);
- photo pages (nearly all photos, little text: vision/figures.photo_page) are not read for fields at all: their
  photos are analysed as photos, with the page's captions as context.
Each call gets an output budget (num_predict) sized to what it asks for, so a runaway answer stops early.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from app.config import settings
from app.vision.document import DocContent
from app.vision.document import Page as VPage
from app.vision.figures import photo_page
from app.vision.pagetext import drawing_page
from app.vision.schemas import FIELDS, TABLES

MAX_GROUP_CHARS = 9000  # text per call: ~3k tokens, leaves room for fields, a table and the answer in num_ctx 8192
MAX_TABLE_ROWS = 20  # rows asked per call: ~140 output tokens each, so an answer fits the 4,096-token cap
MAX_IMAGE_PAGES = 2
SHORT_DOC = 12  # read every page of a short document
LONG_DOC = 30  # beyond this, non-policy documents read the first pages plus their label pages
HEAD_LINES = 8  # the title area of a page: its first lines carry 3x weight
EXAMPLE = re.compile(r"(?i)\b(for example|e\.g\.|example:|illustration|hypothetical|such as)\b")

# Label wording per field, used to find the pages that print a field (its "home" page) and to pick pages to read.
# Fields without a hint are read from the pages chosen for the others.
FIELD_HINTS: dict[str, dict[str, str]] = {
    "fnol": {
        "claim_number": r"claim\s*(no|number|#)", "policy_number": r"policy\s*(no|number|#)",
        "insured_name": r"insured|policyholder", "date_of_loss": r"date\s+of\s+loss|loss\s+date",
        "date_reported": r"date\s+reported|reported\s+(on|date)", "reported_amount": r"estimated|reported\s+amount|loss\s+amount",
        "contact_phone": r"phone|tel", "contact_email": r"e-?mail",
    },
    "policy": {
        "policy_number": r"policy\s*(no|number|#)", "named_insured": r"named\s+insured",
        "carrier": r"insurance\s+company|insurer|underwritten|company\s*:",
        "period_start": r"policy\s+period|effective|inception", "period_end": r"policy\s+period|expiration|expiry",
        "limit_building": r"\bbuilding\b", "limit_contents": r"personal\s+property|contents|\bbpp\b",
        "deductible": r"deductible", "mold_sublimit": r"fungus|mou?ld|microbial",
        "valuation": r"replacement\s+cost|actual\s+cash\s+value|valuation", "business_income": r"business\s+income",
    },
    "adjuster_report": {
        "adjuster_name": r"adjuster", "inspection_date": r"inspection\s+date|date\s+of\s+inspection|inspected\s+on",
        "inspection_method": r"inspection\s+method|method", "loss_location": r"loss\s+location|property\s+address|location",
        "date_of_loss": r"date\s+of\s+loss|loss\s+date", "cause_of_loss": r"cause",
        "recommended_reserve": r"reserve", "expense_reserve": r"expense\s+reserve",
        "pre_existing": r"pre-?existing|unrelated", "further_investigation": r"further\s+investigation",
    },
    "estimate": {
        "estimate_id": r"estimate\s*(no|number|#|id)", "estimate_date": r"date", "version": r"version|revision",
        "rcv": r"\brcv\b|replacement\s+cost", "depreciation": r"depreciation", "acv": r"\bacv\b|actual\s+cash",
        "overhead_profit": r"overhead|o\s*&\s*p",
    },
    "invoice": {
        "invoice_number": r"invoice\s*(no|number|#)", "invoice_date": r"invoice\s+date|date",
        "total": r"total|amount\s+due|balance\s+due", "reference": r"claim|p\.?o\.?|reference|ref",
    },
    "correspondence": {
        "subject": r"subject|re:", "payment_ref": r"payment|reference|ref", "amount": r"amount|paid",
        "payment_date": r"payment\s+date|paid\s+on|date",
    },
    "engineering_report": {"engineer_name": r"engineer|p\.?\s?e\.?", "inspection_date": r"inspection|site\s+visit"},
}
CLAUSE = re.compile(r"(?i)\b(exclusion|endorsement|condition|water|fungus|mou?ld|microbial|deductible|valuation|"
                    r"business\s+income|additional\s+coverage|limitation)s?\b")
POLICY_HOME = re.compile(r"(?i)declarations|schedule\s+of\s+(coverage|insurance)|coverage\s+summary")
MONEYISH = re.compile(r"\$?\d[\d,]*\.\d{2}\b|\$\s?\d")


@dataclass
class Call:
    pages: list[int]
    images: bool
    fields: list[str]
    table: bool
    num_predict: int
    split: int = 0  # how many times this request was split after a cut-off answer
    note: str = ""
    extra: dict = field(default_factory=dict)
    skip: frozenset[str] = frozenset()  # line ids not sent (rows read by rules, rows already answered)
    aligned: dict[int, list[str]] = field(default_factory=dict)  # page -> lines sent instead of its own (vision/rows.py)


def _hits(rx: re.Pattern, p: VPage, skip: frozenset[str] = frozenset()) -> float:
    s = 0.0
    for i, l in enumerate(p.lines):
        if l.id not in skip and rx.search(l.text) and not EXAMPLE.search(l.text):
            s += 3.0 if i < HEAD_LINES else 1.0
    return s


def field_pages(doc: DocContent, doc_type: str, skip: frozenset[str] = frozenset()) -> dict[str, list[tuple[float, int]]]:
    """Per field, (score, page) for every page that prints its label, best first. Example wording ("for example,
    a $5,000 deductible") does not count, and a policy's declarations pages get a bonus: that is where limits live.
    Lines in `skip` (table rows and headers read by rules: "RCV" heads every estimate page) do not count."""
    hints = FIELD_HINTS.get(doc_type, {})
    out: dict[str, list[tuple[float, int]]] = {}
    for name, pat in hints.items():
        rx = re.compile(pat, re.I)
        scored = []
        for p in doc.pages:
            if photo_page(p):
                continue
            s = _hits(rx, p, skip)
            if s and doc_type == "policy" and any(POLICY_HOME.search(l.text) for l in p.lines[:HEAD_LINES + 4]):
                s += 6.0
            if s:
                scored.append((s, p.number))
        out[name] = sorted(scored, key=lambda x: (-x[0], x[1]))
    return out


def home_pages(doc: DocContent, doc_type: str, skip: frozenset[str] = frozenset()) -> dict[str, int]:
    """The page a field most likely belongs to (used to settle two verified values that disagree)."""
    return {n: sc[0][1] for n, sc in field_pages(doc, doc_type, skip).items() if sc}


def clause_pages(doc: DocContent, top: int = 6) -> list[int]:
    scored = []
    for p in doc.pages:
        head = sum(3 for l in p.lines[:HEAD_LINES] if CLAUSE.search(l.text))
        body = sum(1 for l in p.lines[HEAD_LINES:] if CLAUSE.search(l.text))
        if head + body:
            scored.append((head + min(body, 12), p.number))
    return [n for _, n in sorted(scored, key=lambda x: (-x[0], x[1]))[:top]]


# scope-pages-v1 (6 Dec): a two-column item row. CLM-90010's invoice 134281 carries an 18-page Xactimate repair scope
# that prints DESCRIPTION | QTY only ("21. 5/8" - drywall per LF - up to 4 inches tall | 13.89 LF"): one column gap
# per row, so none of its 17 row pages was a table page; only the pages that shared a call with one that was (p5,
# p18-21) had their rows asked for, and 290 of its 384 rows were never read. The right cell must be a quantity with
# its unit, or the row must be item-numbered: an estimate's summary ("Overhead | 9,448.00", "Net Claim | $39,369.34")
# is neither, and is not a row.
QTY_UNIT = re.compile(r"^-?\d[\d,]*\.\d{2}\s?([A-Za-z]{1,4})\.?$")  # 13.89 LF, 1.00 EA, 6.00 DA
AMOUNT_CELL = re.compile(r"^\(?-?\$?\s?\d[\d,]*\.\d{2}\)?$")
ITEM_NO = re.compile(r"^\d{1,4}\.\s+\S")  # "21. Baseboard"
CURRENCY = {"usd", "cad", "eur", "gbp", "aud"}  # "1,234.56 USD" is an amount, not a quantity
# a room's measurements printed as label | quantity ("Walls | 352.00 SF", "Floor Perimeter | 44.00 LF") are not rows
MEASURE_LABEL = re.compile(r"(?i)^(?:(?:total|long|short|interior|exterior|surface|floor|ceil(?:ing)?\.?|walls?|"
                           r"perimeter|area|and|&)\s*)+$")
# a numbered summary line is not a charge: an AIA payment application's "1. Original Contract Sum . . . | $325,401.48"
# (CLM-90014's BluSky invoice), or an estimate's totals, O&P, tax, RCV/ACV, deductible
SUMMARY_ROW = re.compile(r"(?i)(?:\.\s?){4,}|\b(?:sub-?)?totals?\b|\bbalance\b|\bretainage\b|\bcontract\s+sum\b|"
                         r"\b(?:amount|payment)\s+due\b|\bcertificates?\s+for\s+payment|\bo\s*&\s*p\b|\boverhead\b|"
                         r"\bprofit\b|\btax\b|\breplacement\s+cost\b|\bactual\s+cash\b|\b(?:rcv|acv)\b|\bdepreciation\b|"
                         r"\bdeductible\b|\bnet\s+claim\b")


def _item_row(text: str) -> bool:
    """A two-column line item: a description, then a quantity with its unit, or an item-numbered description with
    an amount (not a summary line)."""
    cells = text.split(" | ")
    if len(cells) != 2:
        return False
    left, right = cells[0].strip(), cells[1].strip()
    if not re.search(r"[A-Za-z]{3}", left) or MEASURE_LABEL.match(left):
        return False
    m = QTY_UNIT.match(right)
    if m and m.group(1).lower() not in CURRENCY:
        return True
    return bool(ITEM_NO.match(left) and AMOUNT_CELL.match(right) and not SUMMARY_ROW.search(left))


def scope_pages_on() -> bool:
    """SCOPE_PAGES=on (backend/.env): two-column item rows count as table rows. Off by default, so a restart of the
    app never puts it live by accident; read at call time, so tests and evals turn it on per run."""
    return os.environ.get("SCOPE_PAGES", "off").strip().lower() in ("on", "1", "true", "yes")


def _row_line(text: str, digits: bool) -> bool:
    """A line shaped like a table row: three or more columns (with a digit, when `digits`), or (SCOPE_PAGES on) a
    two-column item row."""
    if text.count(" | ") >= 2:
        return not digits or bool(MONEYISH.search(text) or re.search(r"\d", text))
    return scope_pages_on() and _item_row(text)


def is_table_page(p: VPage) -> bool:
    """A page with several column-separated rows that carry amounts or quantities. Never a drawing (cite-v1, 30 Nov:
    a floor plan's labels and dimensions sit in "rows" with column gaps, and CLM-90010's sketch pages were read as 92
    estimate lines; vision/pagetext.is_drawing)."""
    rows = sum(1 for l in p.lines if _row_line(l.text, digits=True))
    return rows >= 3 and not drawing_page(p)


def table_rows_on(p: VPage) -> int:
    return sum(1 for l in p.lines if _row_line(l.text, digits=False))


CLAUSE_START = re.compile(r"^\s*(?:[A-Z]\.\d+(?:\.[a-z\d]+)*\b|\d{1,2}\.\s|[A-Z]{1,4}-\d{1,4}\b|"
                          r"(?:SECTION|ENDORSEMENT|EXCLUSION|CONDITION)S?\b)")
SENTENCE_END = re.compile(r"[.;:]\s*$")


def clause_rows_on(p: VPage, skip: frozenset[str] = frozenset()) -> int:
    """Clause rows a policy page can give: paragraphs that open with a reference (B.1.g, 2., WD-01, SECTION,
    ENDORSEMENT) and mention a clause keyword, plus schedule lines (` | ` columns) that mention one. Sizes the answer
    of a clause-table call: on 14 Nov the 3-page synthetic policy was budgeted for its 6 schedule lines (1,765 tokens),
    while its 15 or so clauses and 11 fields needed about 1,800, so the answer was cut off and read again in halves.
    Prose outside such a paragraph counts too, one row per sentence-ended paragraph that mentions a keyword: the model
    lists those as clauses as well (the long set's 28-page policy, 14 Nov: 4 form pages with no reference got a
    1,485-token answer for their 17 or so keyword paragraphs, and it was cut off)."""
    n, para, led = 0, [], False

    def close() -> int:
        return int(bool(para) and bool(CLAUSE.search(" ".join(para))))

    for l in p.lines:
        if l.id in skip:
            continue
        if " | " in l.text:
            n += close() + int(bool(CLAUSE.search(l.text)))
            para, led = [], False
        elif CLAUSE_START.match(l.text):
            n += close()
            para, led = [l.text], True
        else:
            para.append(l.text)
            if not led and SENTENCE_END.search(l.text):
                n += close()
                para = []
    return n + close()


def expected_rows(p: VPage, doc_type: str, skip: frozenset[str] = frozenset()) -> int:
    """Rows a table call on this page should have room for (route._budget)."""
    if doc_type == "policy":
        return max(table_rows_on(p), clause_rows_on(p, skip))
    return table_rows_on(p)


def select_pages(doc: DocContent, doc_type: str, done: set[int] | None = None, skip: frozenset[str] = frozenset()) -> list[int]:
    """Pages to read. `done`: pages whose table rows the rules read and checked; such a page is read only when it
    prints a field's label or is the first page (without its row lines, `skip`)."""
    photos = {p.number for p in doc.pages if photo_page(p)}
    # drawings (floor-plan sketches) print labels and dimensions, never a field or a line item (cite-v1); a file of
    # nothing but drawings still has its pages read
    drawings = {p.number for p in doc.pages if drawing_page(p)}
    if len(drawings | photos) < len(doc.pages):
        photos |= drawings
    out = [x for x in _select_pages(doc, doc_type, skip) if x not in photos]
    if done:
        need = {pg for sc in field_pages(doc, doc_type, skip).values() for _, pg in sc[:2]}
        need |= {doc.pages[0].number} if doc.pages else set()
        out = [x for x in out if x not in done or x in need]
    return out


def _select_pages(doc: DocContent, doc_type: str, skip: frozenset[str] = frozenset()) -> list[int]:
    n = len(doc.pages)
    nums = [p.number for p in doc.pages]
    if n <= SHORT_DOC:
        return nums
    if doc_type == "other":
        return nums[:2]
    keep: set[int] = set()
    fp = field_pages(doc, doc_type, skip)
    if doc_type == "policy":
        keep |= set(nums[:3])
        for sc in fp.values():
            keep |= {pg for _, pg in sc[:2]}
        keep |= set(clause_pages(doc, 6))
    elif n <= LONG_DOC:
        return nums
    else:
        keep |= set(nums[:6])
        for sc in fp.values():
            keep |= {pg for _, pg in sc[:2]}
        if doc_type in TABLES:  # table rows can run past the first pages (an estimate's line items)
            keep |= {p.number for p in doc.pages if is_table_page(p)}
    return [x for x in nums if x in keep]


def _chars(p: VPage, skip: frozenset[str] = frozenset(), aligned: dict[int, list[str]] | None = None) -> int:
    if aligned and p.number in aligned:
        return sum(len(s) + 1 for s in aligned[p.number])
    return sum(len(l.text) + 12 for l in p.lines if l.id not in skip)


def _budget(fields: int, table: bool, rows: int, images: int, chars: int) -> int:
    """Output tokens for one call: ~45 per field, ~130 per expected table row, capped by what num_ctx leaves."""
    want = 120 + 55 * fields + (max(rows, 4) * 140 + 200 if table else 0)
    prompt = chars / 3 + 1400 * images + 40 * fields + 700
    room = settings.num_ctx - prompt - 128
    return int(max(384, min(want, room, 4096)))


def plan_calls(doc: DocContent, doc_type: str, pages: list[int], *, fields: list[str] | None = None,
               want_table: bool = True, images: str = "auto", table_pages: set[int] | None = None,
               skip: frozenset[str] = frozenset(), aligned: dict[int, list[str]] | None = None,
               expected: dict[int, int] | None = None, headers: dict[int, str] | None = None) -> list[Call]:
    """Group the chosen pages into calls. Text calls come first, then image calls, so a run that mixes both swaps
    models at most once. With rows read by rules (vision/rows.py): `table_pages` are the pages whose table is left to
    the model, `skip` the line ids not sent, `aligned` the column-aligned text sent for such a page, `expected` the
    rows a page holds and `headers` the table's header line, repeated on top of every chunk of a long page."""
    spec = [n for n, _ in FIELDS.get(doc_type, FIELDS["other"])]
    names = [n for n in spec if not fields or n in fields]
    by_no = {p.number: p for p in doc.pages}
    chosen = [by_no[n] for n in pages if n in by_no and not photo_page(by_no[n])]
    has_table = want_table and doc_type in TABLES
    clauses = set(clause_pages(doc, 6)) if has_table and doc_type == "policy" else set()
    expected, headers = expected or {}, headers or {}

    def img_page(p: VPage) -> bool:
        return images == "always" or (images == "auto" and p.source in ("ocr", "none"))

    def table_on(p: VPage) -> bool:
        if not has_table:
            return False
        if table_pages is not None:
            return p.number in table_pages
        if doc_type == "policy":
            return p.number in clauses
        return is_table_page(p) or (len(doc.pages) <= 2 and not drawing_page(p))

    al = {n: v for n, v in (aligned or {}).items() if n in by_no and table_on(by_no[n])}

    def rows_on(p: VPage) -> int:
        """Rows the model is asked for on this page: what the rules left there (rows that do not check out, lines
        they could not read), else every row-like line."""
        if not table_on(p):
            return 0
        return expected[p.number] if expected.get(p.number) else table_rows_on(p)

    text_groups: list[list[VPage]] = []
    image_groups: list[list[VPage]] = []
    cur, n, nr = [], 0, 0
    for p in chosen:
        if img_page(p):
            if image_groups and len(image_groups[-1]) < MAX_IMAGE_PAGES and image_groups[-1][-1].number == p.number - 1:
                image_groups[-1].append(p)
            else:
                image_groups.append([p])
            continue
        size, r = _chars(p, skip, al), rows_on(p)
        if cur and (n + size > MAX_GROUP_CHARS or (r and nr + r > MAX_TABLE_ROWS)):
            text_groups.append(cur)
            cur, n, nr = [], 0, 0
        cur.append(p)
        n += size
        nr += r
    if cur:
        text_groups.append(cur)
    calls = []
    for grp, is_img in [(g, False) for g in text_groups] + [(g, True) for g in image_groups]:
        tbl = any(table_on(p) for p in grp)
        one = grp[0]
        if tbl and not is_img and len(grp) == 1 and rows_on(one) > MAX_TABLE_ROWS and one.number in al:
            calls += _chunks(one, names, rows_on(one), al[one.number], headers.get(one.number), skip)
            continue
        if not tbl:
            rows = 0
        elif doc_type == "policy":  # the answer is sized by the clauses the pages hold (grouping stays by characters)
            rows = sum(expected_rows(p, doc_type, skip) for p in grp)
        else:
            rows = sum(rows_on(p) for p in grp)
        calls.append(Call(pages=[p.number for p in grp], images=is_img, fields=list(names), table=tbl, skip=skip,
                          aligned={p.number: al[p.number] for p in grp if p.number in al},
                          num_predict=_budget(len(names), tbl, rows, len(grp) if is_img else 0,
                                              sum(_chars(p, skip, al) for p in grp))))
    return calls


ROW_START = re.compile(r"\d[\d,]*\.\d{2}\b")  # a line with an amount: where a table row starts


def _chunks(p: VPage, names: list[str], rows: int, lines: list[str], header: str | None,
            skip: frozenset[str]) -> list[Call]:
    """A table page with more rows than one answer holds, sent as chunks of its lines, each under the table's header.
    A chunk ends before a line that starts a row (one with an amount), so a wrapped description stays with its row.
    The first chunk also asks for the fields."""
    k = -(-rows // MAX_TABLE_ROWS)
    head = [s for s in lines if s.startswith("[header")][:1] or ([header] if header else [])
    body = [s for s in lines if not s.startswith("[header")]
    size = -(-len(body) // k)
    parts: list[list[str]] = []
    cur: list[str] = []
    for s in body:
        if len(cur) >= size and ROW_START.search(s):
            parts.append(cur)
            cur = []
        cur.append(s)
    if cur:
        parts.append(cur)
    out = []
    for i, part in enumerate(parts):
        text = (head if i or lines[:1] == head else []) + part
        fields = names if i == 0 else []
        n_rows = sum(1 for s in part if ROW_START.search(s))
        out.append(Call(pages=[p.number], images=False, fields=list(fields), table=True, skip=skip, aligned={p.number: text},
                        note=f"This is part {i + 1} of {len(parts)} of the table on p. {p.number}." if len(parts) > 1 else "",
                        num_predict=_budget(len(fields), True, n_rows, 0, sum(len(s) + 1 for s in text))))
    return out


def label_pages(doc: DocContent, doc_type: str, name: str, top: int = 2, skip: frozenset[str] = frozenset()) -> list[int]:
    return [pg for _, pg in field_pages(doc, doc_type, skip).get(name, [])[:top]]
