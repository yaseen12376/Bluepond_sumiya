"""The second field reader: "label: value" pairs found by rules (kv-v1, 14 Nov 2026).

The model reads fields; this reader reads them a second, independent way, so that the two can be compared. Agreement
between independent readers is the strongest error signal for document extraction (ExtractConf, arXiv 2606.24420:
cross-pass disagreement beats token log-probabilities and self-rated confidence). It never retypes a value: it
copies the printed token from the page's line text, with the ids of the lines it came from and their box.

A label (vision/labels.py) is a printed cell: "Policy number | PN-456721" (group_rows joins the cells of one visual
row with " | "), "Date of Loss: 03/05/2026" inside one cell, or a form box whose value is printed just below it
(ACORD-style "DATE OF LOSS" over "03/05/2026", or a column header such as "Deductible" over "$25,000.00"). Where the
value is looked for, in order:
  1. after a colon in the label's own cell;
  2. after the label's words, when the label is the start of a longer cell ("Total due 9,420.00");
  3. the next cell on the same line, unless that cell is itself a label;
  4. the cell just below that overlaps the label's x-range (within BELOW_GAP line heights).
A value must be of the field's kind (grounding.kind_of): money and numbers need a number, dates a date, identifiers
a digit, phones ten digits, emails an address; a checkbox list ("[X] Water [ ] Fire") gives the ticked option.
Line-item table headers (three or more column words: DESCRIPTION, QTY, ACV ...) are never labels, so the "ACV"
column header does not hand the first row's ACV to the estimate's ACV total.

kv-v2 (27 Nov): the comparison has a middle answer. "partial": the model's text goes on after the printed one (the
reader stopped at a cell edge), neither a confirmation nor a contradiction; the other way round the model's value is
cut short and disagrees, unless only "Inc" or "LLC" follows. A cause of loss given as
a controlled cause code ("Fire") agrees with the printed cause that names it first ("At a fire of a frame house,
..."): the PRD (p10) asks for free text plus an optional cause code. A name printed in a contact block stops before the
block's email and phone. Phones compare without their extension or country code (grounding.same_value).

API:
  read(doc, doc_type) -> {field: KV}             every field of schemas.FIELDS[doc_type] that has a printed label
  read_field(doc, doc_type, field) -> KV | None
  compare(model_value, kv, field) -> "agree" | "partial" | "disagree" | "missing"
  relation(model_value, printed, kind, field) -> "agree" | "partial" | "disagree"   one value against one printed text
  label_settles(field, value, alternatives, kv) -> bool   the label confirms this value and none of the others
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher

from app.vision import grounding as g
from app.vision import labels as lab
from app.vision.document import DocContent, Line
from app.vision.document import Page as VPage

VERSION = "kv-v2"
BELOW_GAP = 1.8  # a value printed under its label sits within this many line heights
X_TOL = 0.01

_PHONE = re.compile(r"(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}\b")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_MONEYTOK = re.compile(r"\(?-?\$?\s?\d[\d,]*(?:\.\d+)?\)?")
_TICK = re.compile(r"(?:\[\s*[xX✓✔]\s*\]|☒|☑|■|\(\s*[xX]\s*\))\s*([A-Za-z][A-Za-z /&-]{0,30}?)(?=\s*(?:\[|☐|□|\(|$|\|))")
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9./_-]*\d[A-Za-z0-9./_-]*|\d+")
_DATES = [g._D_ISO, g._D_US, g._D_MDY, g._D_DMY]


@dataclass
class KV:
    field: str
    value: str  # canonical: money "185000.00", a date "2026-03-05", otherwise the printed token
    raw: str  # the printed text the value was copied from, exactly
    label: str  # the label as matched (normalised)
    how: str  # "inline" | "after_label" | "same_line" | "below"
    page: int
    lines: list[str]  # label line first, then the value's line when it differs
    bbox: list[float]  # the value's line box (normalised page coords); the re-read crop starts from it
    value_box: list[float] | None = None  # the value's cell on its line, when word positions are known
    alternatives: list[dict] = field(default_factory=list)  # other values printed under the same label elsewhere

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------- cells with x-ranges
@dataclass
class Cell:
    text: str
    x0: float
    x1: float


def _token_cells(p: VPage) -> list[list[tuple[float, float]]] | None:
    """Per line, the x-range of each " | " cell, from the word positions stored at ingest (meta["words"]), or None."""
    words = (p.meta or {}).get("words")
    if not words:
        return None
    from app.vision import rows

    toks = rows.page_tokens(p)
    out = []
    for ln, ts in zip(p.lines, toks):
        cells = rows._cells(ts)
        n = len(ln.text.split(" | "))
        out.append([(c.x0, c.x1) for c in cells] if len(cells) == n else [])
    return out


_FITZ: dict[str, dict[int, list]] = {}


def _pdf_cells(doc: DocContent, p: VPage) -> list[list[tuple[float, float]]] | None:
    """Exact cell x-ranges of a text-layer page from the PDF itself (PyMuPDF words), when the document's path is known."""
    if doc.path is None or p.source != "text" or str(doc.path).lower()[-4:] != ".pdf":
        return None
    key = str(doc.path)
    cache = _FITZ.setdefault(key, {})
    if p.number not in cache:
        try:
            import fitz

            with fitz.open(doc.path) as pdf:
                if p.number > len(pdf):
                    return None
                pg = pdf[p.number - 1]
                W, H = pg.rect.width or 1.0, pg.rect.height or 1.0
                cache[p.number] = [(w[0] / W, w[1] / H, w[2] / W, w[3] / H, w[4]) for w in pg.get_text("words")]
        except Exception:  # noqa: BLE001  (positions are a refinement; the text estimate stands)
            return None
    words = cache[p.number]
    from app.vision import rows

    out = []
    for ln in p.lines:
        y0, y1 = ln.bbox[1], ln.bbox[3]
        ts = sorted((rows.Tok(w[0], w[2], w[4]) for w in words
                     if y0 - 0.002 <= (w[1] + w[3]) / 2 <= y1 + 0.002 and ln.bbox[0] - 0.005 <= w[0] <= ln.bbox[2] + 0.005),
                    key=lambda t: t.x0)
        cells = rows._cells(ts)
        n = len(ln.text.split(" | "))
        out.append([(c.x0, c.x1) for c in cells] if len(cells) == n else [])
    return out


def _estimate(ln: Line, texts: list[str]) -> list[tuple[float, float]]:
    """Cell x-ranges spread over the line box by character count (no word positions known)."""
    total = sum(len(t) + 3 for t in texts) or 1
    x0, w = ln.bbox[0], ln.bbox[2] - ln.bbox[0]
    out, pos = [], 0
    for t in texts:
        a = x0 + w * pos / total
        pos += len(t) + 3
        out.append((a, x0 + w * (pos - 3) / total))
    return out


def page_cells(doc: DocContent, p: VPage) -> list[list[Cell]]:
    exact = _token_cells(p) or _pdf_cells(doc, p)
    out = []
    for i, ln in enumerate(p.lines):
        texts = ln.text.split(" | ")
        xs = exact[i] if exact and i < len(exact) and exact[i] else _estimate(ln, texts)
        out.append([Cell(t.strip(), a, b) for t, (a, b) in zip(texts, xs)])
    return out


def is_table_header(cells: list[Cell]) -> bool:
    """A line-item table's header row: three or more cells that are column words (vision/rows.py's vocabulary)."""
    from app.vision import rows

    n = 0
    for c in cells:
        cols = rows._split_labels(rows.Tok(c.x0, c.x1, c.text))
        n += len(cols)
    return n >= 3


# ---------------------------------------------------------------- values of a kind
def _dates(text: str) -> list[tuple[int, str, str]]:
    """(position, printed token, ISO) of every date in the text, in reading order."""
    out = []
    for rx in _DATES:
        for m in rx.finditer(text):
            d = g.parse_date(m.group())
            if d and 1900 <= d.year <= 2100:
                out.append((m.start(), m.group(), d.isoformat()))
    out.sort()
    keep, last = [], -1
    for pos, tok, iso in out:  # one date matched by two patterns ("03/05/2026" is also D/M/Y-shaped): the first wins
        if pos >= last:
            keep.append((pos, tok, iso))
            last = pos + len(tok)
    return keep


def _amounts(text: str) -> list[tuple[str, str]]:
    """(printed token, plain value) of the amounts in a cell; percents, dates and phone numbers are not amounts."""
    out = []
    spans = [(m.start(), m.end()) for rx in _DATES for m in rx.finditer(text)]
    spans += [(m.start(), m.end()) for m in _PHONE.finditer(text)]
    for m in _MONEYTOK.finditer(text):
        tok = m.group().strip()
        end = m.end()
        if end < len(text) and text[end:end + 1] == "%" or any(a <= m.start() < b for a, b in spans):
            continue
        if m.start() > 0 and (text[m.start() - 1].isalpha() or text[m.start() - 1] in "-/"):
            continue  # part of an identifier: PN-456721, INV-M-1045
        d = g.to_decimal(tok)
        if d is not None:
            out.append((tok, str(d)))
    return out


def extract_value(field_name: str, kind: str, text: str, role: int = 0) -> tuple[str, str] | None:
    """(canonical value, printed token) of the field's kind in `text`, or None."""
    t = (text or "").strip().strip("|").strip()
    if not t:
        return None
    if field_name == "loss_type":
        m = _TICK.search(t)
        if m:
            return m.group(1).strip().lower(), m.group(0).strip()
        if "[" in t or "☐" in t:  # a checkbox list with nothing ticked
            return None
    if kind == "date":
        ds = _dates(t)
        if len(ds) > role:
            _, tok, iso = ds[role]
            return iso, tok
        return None
    if kind in ("money", "number"):
        am = _amounts(t)
        if len(am) > role:
            tok, val = am[role]
            d = g.to_decimal(val)
            if kind == "money":
                d = abs(d) if g.is_deduction(field_name) else d
                return f"{d:.2f}", tok
            return format(d.normalize(), "f"), tok
        return None
    if kind == "phone":
        m = _PHONE.search(t)
        return (m.group().strip(), m.group().strip()) if m else None
    if kind == "email":
        m = _EMAIL.search(t)
        return (m.group().lower(), m.group()) if m else None
    if kind == "id":
        m = _ID.search(t)
        if not m:
            return None
        tok = m.group().strip("./-_")
        before = t[:m.start()].rstrip()
        prev = before.split()[-1] if before.split() else ""
        if prev.isalpha() and prev.isupper() and len(prev) <= 4 and before.endswith(prev):  # "PN 456721"
            tok = f"{prev} {tok}"
        return tok, tok
    # text: the printed cell, without a trailing qualifier the label already says
    if field_name.endswith("_name"):  # a contact block: "Jane Roe  jane.roe@acme.com  512-555-0100 X 1512"
        t = _NAME_END.split(t, maxsplit=1)[0].strip(" ,;|-–")
    if sum(ch.isalpha() for ch in t) < 2:
        return None
    return t, t


_NAME_END = re.compile(r"\s+(?=[\w.+-]+@[\w-]+\.|\(?\+?\d[\d\s().-]{6,}\d)")


# ---------------------------------------------------------------- the reader
def _after_label(raw: str, label: str) -> str:
    """The text of a cell after its label's words ("Total due 9,420.00" -> "9,420.00")."""
    words = label.split()
    toks = list(re.finditer(r"[A-Za-z0-9]+|&|#", raw))
    i = j = 0
    while i < len(toks) and j < len(words):
        w = lab.norm_label(toks[i].group())
        if not w:
            i += 1
            continue
        parts = w.split()
        if parts and parts[0] == words[j]:
            j += len(parts)
        i += 1
    if j < len(words) or i == 0:
        return ""
    return raw[toks[i - 1].end():].strip(" :-–")


def _overlap(a: Cell, b: Cell) -> float:
    return min(a.x1, b.x1) - max(a.x0, b.x0)


def _line_h(ln: Line) -> float:
    return max(ln.bbox[3] - ln.bbox[1], 1e-4)


_HEADING = re.compile(r"^\s*(?:\d{1,2}|[A-Z]|[IVX]{1,4})[.)]\s+\S")


def _candidates(doc: DocContent, doc_type: str, name: str) -> list[KV]:
    from app.vision.schemas import FIELDS

    kind = g.kind_of(name)
    # a cell that is a label of this type's fields, or a label every document uses ("Claim number"), is never a value
    others = list(dict.fromkeys([n for n, _ in FIELDS.get(doc_type, [])] + lab.COMMON))
    prefix = kind != "text"  # "Total due 9,420.00"; a text field needs its label whole ("FIELD ADJUSTER REPORT")
    out: list[KV] = []
    for p in doc.pages:
        if not p.lines:
            continue
        cells = page_cells(doc, p)
        headers = [is_table_header(cs) for cs in cells]
        for i, ln in enumerate(p.lines):
            if headers[i] or (len(cells[i]) == 1 and _HEADING.match(ln.text)):
                continue  # a table's column header, or a numbered section heading ("4. Contact"), is not a label
            for ci, cell in enumerate(cells[i]):
                head, inline = cell.text, ""
                if ":" in cell.text:
                    h, tl = cell.text.split(":", 1)
                    if lab.match(name, h, prefix):
                        head, inline = h, tl
                label = lab.match(name, head, prefix)
                if not label:
                    continue
                role = lab.role(name, label)
                tries: list[tuple[str, str, Line, Cell | None]] = []
                if inline.strip():
                    tries.append(("inline", inline, ln, cell))
                elif lab.norm_label(head) != label and kind != "text":
                    # "Total due 9,420.00": the value printed in the label's own cell. Not for text fields: a title such
                    # as "FIELD ADJUSTER REPORT" starts with a label and goes on with words that are no value
                    rest = _after_label(head, label)
                    if rest:
                        tries.append(("after_label", rest, ln, cell))
                nxt = cells[i][ci + 1] if ci + 1 < len(cells[i]) else None
                if nxt is not None and not lab.any_label(nxt.text, others):
                    tries.append(("same_line", nxt.text, ln, nxt))
                if (nxt is None or lab.any_label(nxt.text, others) or extract_value(name, kind, nxt.text, role) is None) \
                        and i + 1 < len(p.lines) and lab.norm_label(head) == label:  # a whole-cell label only
                    below = p.lines[i + 1]  # only the line directly below: a form box holds its value under its label
                    if below.bbox[1] - ln.bbox[3] <= BELOW_GAP * _line_h(ln) and not headers[i + 1]:
                        hits = sorted((c for c in cells[i + 1] if _overlap(c, cell) > -X_TOL), key=lambda c: -_overlap(c, cell))
                        if hits and not lab.any_label(hits[0].text, others):
                            tries.append(("below", hits[0].text, below, hits[0]))
                for how, text, vline, vcell in tries:
                    got = extract_value(name, kind, text, role)
                    if got is None:
                        continue
                    value, raw = got
                    lines = [ln.id] if vline.id == ln.id else [ln.id, vline.id]
                    box = [round(v, 4) for v in vline.bbox]
                    vbox = [round(vcell.x0, 4), box[1], round(vcell.x1, 4), box[3]] if vcell is not None else None
                    out.append(KV(name, value, raw, label, how, p.number, lines, box, vbox))
                    break
    return out


def read_field(doc: DocContent, doc_type: str, name: str, keep: Callable[[KV], bool] | None = None) -> KV | None:
    """The field's first printed "label: value" pair in reading order; other distinct values printed under its labels
    are kept as `alternatives` (a long policy can print "Deductible" in several places). `keep`, when given, drops
    pairs before the first is chosen (the intake reader's form-box check, services/prefill.py); without it every
    caller reads as before."""
    if name in lab.PARAPHRASE or not lab.labels_for(name):
        return None
    cands = _candidates(doc, doc_type, name)
    if keep is not None:
        cands = [c for c in cands if keep(c)]
    if not cands:
        return None
    kind = g.kind_of(name)
    first = cands[0]
    seen = [first.value]
    for c in cands[1:]:
        if not any(_same(c.value, s, kind, name) for s in seen):
            seen.append(c.value)
            first.alternatives.append({"value": c.value, "raw": c.raw, "page": c.page, "lines": c.lines, "label": c.label})
    return first


def read(doc: DocContent, doc_type: str) -> dict[str, KV]:
    """Every field of the document type that the page prints after one of its labels."""
    from app.vision.schemas import FIELDS

    out = {}
    for name, _ in FIELDS.get(doc_type, FIELDS["other"]):
        kv = read_field(doc, doc_type, name)
        if kv is not None:
            out[name] = kv
    return out


# ---------------------------------------------------------------- the comparison
_SEG = re.compile(r"\s*(?:,|;|\s-\s|\s–\s|\s/\s|\.\s|\sfor\s|\sat\s|\sc/o\s)\s*", re.I)


def _strip_parens(s: str) -> str:
    return re.sub(r"\([^)]*\)|\([^)]*$", " ", str(s))


def _text_agrees(model: str, printed: str) -> bool:
    """A text value agrees with the printed cell when it is the cell, or the cell's first segments (the model
    may stop at "David Carter" in "David Carter, Lakeshore Adjusting Services"; it may not pick a later segment)."""
    m = g.norm(_strip_parens(model))
    if not m:
        return False
    full = _strip_parens(printed)
    segs = [s for s in _SEG.split(full) if s.strip()]
    prefixes = [g.norm(full)] + [g.norm(" ".join(segs[:k])) for k in range(1, len(segs) + 1)]
    for pfx in prefixes:
        if not pfx:
            continue
        if m == pfx or SequenceMatcher(None, m, pfx).ratio() >= 0.92:
            return True
    return False


def _same(a, b, kind: str, name: str) -> bool:
    if kind == "text" or name == "loss_type":
        return _text_agrees(a, b) or _text_agrees(b, a)
    if kind == "money" and g.is_deduction(name):
        x, y = g.to_decimal(a), g.to_decimal(b)
        return x is not None and y is not None and abs(abs(x) - abs(y)) < g.Decimal("0.005")
    return g.same_value(a, b, kind)


# controlled cause codes (PRD p10: "Free text plus optional controlled cause code"): a model that answers "Fire" for
# "At a fire of a frame house, 1234 Market St." gave the cause's code, not another cause
CAUSE_CODES = {"water", "fire", "wind", "hail", "theft", "smoke", "flood", "vandalism", "collapse", "mold", "mould",
               "lightning", "freeze", "freezing", "frozen pipe", "explosion", "earthquake", "burglary", "hurricane",
               "tornado", "windstorm", "storm", "ice", "snow", "sewer backup", "pipe burst", "burst pipe", "leak"}
_NEGATION = {"no", "not", "without", "non"}


def _cause_code(model, printed) -> bool:
    """The model's value is a cause code, and it is the first cause code the printed cause names (not after "no")."""
    m = re.sub(r"\s+(?:damage|loss)$", "", g.norm(model))
    if m not in CAUSE_CODES:
        return False
    words = g.norm(printed).split()
    for i in range(len(words)):
        for code in sorted(CAUSE_CODES, key=lambda c: -len(c.split())):
            cw = code.split()
            if words[i:i + len(cw)] == cw:
                return code == m and not set(words[max(0, i - 3):i]) & _NEGATION
    return False


_SUFFIX = {"inc", "llc", "ltd", "co", "corp", "corporation", "company", "pllc", "lp", "llp", "plc", "pc"}


def _rest_after(short: str, long_: str) -> list[str] | None:
    """The words `long_` prints after `short` when it starts with it at a word boundary (normalised), else None."""
    x, y = g.norm(_strip_parens(short)), g.norm(_strip_parens(long_))
    if not x or not y or x == y or not y.startswith(x + " "):
        return None
    return y[len(x):].split()


def relation(model_value, printed, kind: str, name: str) -> str:
    """How one value stands to one printed text: "agree" (the same value, any format), "partial" (the model's text
    goes on after the printed one: a reader that stopped at a cell edge, neither confirmation nor contradiction), or
    "disagree". A model value the printed text goes on after is cut short: "Replacement Cost" where the policy prints
    "Replacement Cost except roof surfacing, Actual Cash Value" disagrees, unless all that follows is "Inc" or "LLC"."""
    if _same(model_value, printed, kind, name):
        return "agree"
    if name == "cause_of_loss" and _cause_code(model_value, printed):
        return "agree"
    if kind == "text" or name == "loss_type":
        cut = _rest_after(str(model_value), str(printed))
        if cut is not None and set(cut) <= _SUFFIX:
            return "agree"
        if _rest_after(str(printed), str(model_value)) is not None:
            return "partial"
    return "disagree"


def _printed(kv) -> list:
    if isinstance(kv, KV):
        values = [kv.value] + [a["value"] for a in kv.alternatives]
    elif isinstance(kv, dict):
        values = [kv.get("value")] + [a.get("value") for a in kv.get("alternatives") or []]
    else:
        values = [kv]
    return [v for v in values if v not in (None, "")]


def compare(model_value, kv, field_name: str) -> str:
    """"agree" when the model's value is a value printed after the field's label, "partial" when the printed value is
    the model's text cut short at a word (the label's cell ended first), "disagree" when the label prints something
    else (or the model found nothing where the label prints a value), "missing" when no label was found."""
    if kv is None:
        return "missing"
    values = _printed(kv)
    if not values:
        return "missing"
    if model_value in (None, "") or (isinstance(model_value, str) and not model_value.strip()):
        return "disagree"
    kind = g.kind_of(field_name)
    rel = [relation(model_value, v, kind, field_name) for v in values]
    return "agree" if "agree" in rel else ("partial" if "partial" in rel else "disagree")


def label_settles(field_name: str, value, alternatives: list, kv) -> bool:
    """Two values are printed for one field: the one printed after the field's own label is the field's when the
    label confirms it and none of the others ("Contact Information: Jane Roe ..." on p. 3 against a reporting
    adjuster's block on p. 6)."""
    if kv is None or value in (None, ""):
        return False
    printed = _printed(kv)
    kind = g.kind_of(field_name)
    if not any(relation(value, v, kind, field_name) == "agree" for v in printed):
        return False
    return not any(relation(a, v, kind, field_name) == "agree" for a in alternatives if a not in (None, "") for v in printed)
