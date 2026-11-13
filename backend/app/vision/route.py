"""Which pages of a document the model reads, and how they are grouped into model calls.

Long documents are mostly boilerplate for extraction: a 60-page policy prints its limits on the declarations pages
and its water, mold and deductible wording in a handful of forms. Reading every page costs minutes per page on a 4 GB
card, so pages are chosen from their own text first (label keywords per field, clause headings, table rows), then
grouped:
- text-layer pages go together up to a character budget (they need no image);
- OCR / no-text pages go at most two per call, with their page images at 1280 px;
- a table is requested only from pages that look like table rows (or policy clause pages), and not at all when the
  text layer already parses into rows (vision/tables.py);
- photo pages (nearly all photos, little text: vision/figures.photo_page) are not read for fields at all: their
  photos are analysed as photos, with the page's captions as context.
Each call gets an output budget (num_predict) sized to what it asks for, so a runaway answer stops early.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.config import settings
from app.vision.document import DocContent
from app.vision.document import Page as VPage
from app.vision.figures import photo_page
from app.vision.schemas import FIELDS, TABLES

MAX_GROUP_CHARS = 9000  # text per call: ~3k tokens, leaves room for fields, a table and the answer in num_ctx 8192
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


def _hits(rx: re.Pattern, p: VPage) -> float:
    s = 0.0
    for i, l in enumerate(p.lines):
        if rx.search(l.text) and not EXAMPLE.search(l.text):
            s += 3.0 if i < HEAD_LINES else 1.0
    return s


def field_pages(doc: DocContent, doc_type: str) -> dict[str, list[tuple[float, int]]]:
    """Per field, (score, page) for every page that prints its label, best first. Example wording ("for example,
    a $5,000 deductible") does not count, and a policy's declarations pages get a bonus: that is where limits live."""
    hints = FIELD_HINTS.get(doc_type, {})
    out: dict[str, list[tuple[float, int]]] = {}
    for name, pat in hints.items():
        rx = re.compile(pat, re.I)
        scored = []
        for p in doc.pages:
            if photo_page(p):
                continue
            s = _hits(rx, p)
            if s and doc_type == "policy" and any(POLICY_HOME.search(l.text) for l in p.lines[:HEAD_LINES + 4]):
                s += 6.0
            if s:
                scored.append((s, p.number))
        out[name] = sorted(scored, key=lambda x: (-x[0], x[1]))
    return out


def home_pages(doc: DocContent, doc_type: str) -> dict[str, int]:
    """The page a field most likely belongs to (used to settle two verified values that disagree)."""
    return {n: sc[0][1] for n, sc in field_pages(doc, doc_type).items() if sc}


def clause_pages(doc: DocContent, top: int = 6) -> list[int]:
    scored = []
    for p in doc.pages:
        head = sum(3 for l in p.lines[:HEAD_LINES] if CLAUSE.search(l.text))
        body = sum(1 for l in p.lines[HEAD_LINES:] if CLAUSE.search(l.text))
        if head + body:
            scored.append((head + min(body, 12), p.number))
    return [n for _, n in sorted(scored, key=lambda x: (-x[0], x[1]))[:top]]


def is_table_page(p: VPage) -> bool:
    """A page with several column-separated rows that carry amounts or quantities."""
    rows = sum(1 for l in p.lines if l.text.count(" | ") >= 2 and (MONEYISH.search(l.text) or re.search(r"\d", l.text)))
    return rows >= 3


def table_rows_on(p: VPage) -> int:
    return sum(1 for l in p.lines if l.text.count(" | ") >= 2)


def select_pages(doc: DocContent, doc_type: str) -> list[int]:
    skip = {p.number for p in doc.pages if photo_page(p)}
    return [x for x in _select_pages(doc, doc_type) if x not in skip]


def _select_pages(doc: DocContent, doc_type: str) -> list[int]:
    n = len(doc.pages)
    nums = [p.number for p in doc.pages]
    if n <= SHORT_DOC:
        return nums
    if doc_type == "other":
        return nums[:2]
    keep: set[int] = set()
    fp = field_pages(doc, doc_type)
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


def _chars(p: VPage) -> int:
    return sum(len(l.text) + 12 for l in p.lines)


def _budget(fields: int, table: bool, rows: int, images: int, chars: int) -> int:
    """Output tokens for one call: ~45 per field, ~130 per expected table row, capped by what num_ctx leaves."""
    want = 120 + 55 * fields + (max(rows, 4) * 140 + 200 if table else 0)
    prompt = chars / 3 + 1400 * images + 40 * fields + 700
    room = settings.num_ctx - prompt - 128
    return int(max(384, min(want, room, 4096)))


def plan_calls(doc: DocContent, doc_type: str, pages: list[int], *, fields: list[str] | None = None,
               want_table: bool = True, images: str = "auto") -> list[Call]:
    """Group the chosen pages into calls. Text calls come first, then image calls, so a run that mixes both swaps
    models at most once."""
    spec = [n for n, _ in FIELDS.get(doc_type, FIELDS["other"])]
    names = [n for n in spec if not fields or n in fields]
    by_no = {p.number: p for p in doc.pages}
    chosen = [by_no[n] for n in pages if n in by_no and not photo_page(by_no[n])]
    has_table = want_table and doc_type in TABLES

    def img_page(p: VPage) -> bool:
        return images == "always" or (images == "auto" and p.source in ("ocr", "none"))

    def table_here(ps: list[VPage]) -> bool:
        if not has_table:
            return False
        if doc_type == "policy":
            cp = set(clause_pages(doc, 6))
            return any(p.number in cp for p in ps)
        return any(is_table_page(p) for p in ps) or len(doc.pages) <= 2

    text_groups: list[list[VPage]] = []
    image_groups: list[list[VPage]] = []
    cur, n = [], 0
    for p in chosen:
        if img_page(p):
            if image_groups and len(image_groups[-1]) < MAX_IMAGE_PAGES and image_groups[-1][-1].number == p.number - 1:
                image_groups[-1].append(p)
            else:
                image_groups.append([p])
            continue
        size = _chars(p)
        if cur and n + size > MAX_GROUP_CHARS:
            text_groups.append(cur)
            cur, n = [], 0
        cur.append(p)
        n += size
    if cur:
        text_groups.append(cur)
    calls = []
    for grp, is_img in [(g, False) for g in text_groups] + [(g, True) for g in image_groups]:
        tbl = table_here(grp)
        rows = sum(table_rows_on(p) for p in grp) if tbl else 0
        calls.append(Call(pages=[p.number for p in grp], images=is_img, fields=list(names), table=tbl,
                          num_predict=_budget(len(names), tbl, rows, len(grp) if is_img else 0, sum(_chars(p) for p in grp))))
    return calls


def label_pages(doc: DocContent, doc_type: str, name: str, top: int = 2) -> list[int]:
    return [pg for _, pg in field_pages(doc, doc_type).get(name, [])[:top]]
