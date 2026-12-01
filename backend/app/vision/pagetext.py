"""A page's printed text read again from the PDF, in the frame the page is shown in (cite-v1, 30 Nov 2026).

Why. The evidence viewer on CLM-90010's estimate cited a sketch page (p. 34, a floor plan) and showed nonsense: a
highlight over the wrong room, and "cited text" that was every label and dimension of the drawing, each word twice.
Three causes, all in how a PDF's text layer is read:
- Rotation. PyMuPDF gives word boxes in the page's unrotated frame. Ingest divides them by the shown page's size,
  so on a page the PDF turns (Xactimate sketches are landscape pages turned 90 degrees) every box lands somewhere
  else on the shown image, and rows were grouped along the wrong axis: a column of labels became one "line".
- Reprints. Sketch exports (and some headings elsewhere) print a word twice at exactly the same spot. Both copies
  were kept, so "Tub/Shower Tub/Shower". On the real files: 2,240 such words on 145 of 2,040 pages, none of them
  an amount.
- Drawings. A floor plan has no rows; its words are labels and dimensions. Read as rows, its labels became estimate
  "lines" (92 on the real database, one of them flagged as out of scope).

What this module gives, by rules only (no model; nothing stored is changed):
- `read(path, number)`: the page's words in the shown frame with reprints dropped, the PDF's own text lines as
  labels ("Tub/Shower (B2)"), whether the page is a drawing, and its title ("Unit 742");
- `shown_box()`: a stored box (unrotated frame, divided by the shown size) moved into the shown frame;
- `locate()`: where a cited value is printed (the label's own words), preferring the spot inside the cited line;
- `nearby()` and `describe()`: the labels around it and a one-line description for a person;
- `drop_reprints()` and `is_drawing()`: used at ingest and by the page router, so new files are read cleanly.
"""
from __future__ import annotations

import functools
import math
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

VERSION = "cite-v1"
REPRINT_TOL = 1.0  # points: a second print of a word within this of the first (measured: all real reprints < 0.05 pt)
MIN_DIMS = 8  # a drawing prints at least this many feet/inch dimensions ...
DIM_SHARE = 0.2  # ... which are at least this share of its words ...
MAX_MONEY = 2  # ... and at most this many amounts (an estimate's line-item pages print dimensions too, with prices)
NEAR_RADIUS = 0.25  # nearby labels: within this share of the page's longer side
NEAR_MAX = 3

_PRIME = "'’′"
_DPRIME = "\"”″"
DIM = re.compile(rf"^\d{{1,3}}[{_PRIME}](?:-?\d{{1,2}}[{_DPRIME}])?$|^\d{{1,3}}[{_DPRIME}]$|^\d{{1,3}}{_PRIME[0]}{{2}}$")
MONEY = re.compile(r"\d[\d,]*\.\d{2}\b")
DATE = re.compile(r"^\d{1,2}/\d{1,2}/\d{2,4}$")
PAGE_MARK = re.compile(r"(?i)^page:?$|^\d+$|^of$")
TITLE = re.compile(r"(?i)^(unit|apt|apartment|suite|level|floor|main|basement|upper|lower|attic|garage|building|bldg|"
                   r"first|second|third|ground|roof|exterior|interior|structure|house|dwelling)\b")
ROOMISH = re.compile(r"(?i)\b(room|bed|bdrm|bath|kitchen|hall|foyer|closet|clst|laundry|living|dining|garage|office|"
                     r"entry|porch|basement|attic|stair|den|pantry|utility)")


# ---------------------------------------------------------------- shared rules (ingest, router, viewer)
def drop_reprints(words: list[tuple], tol: float = REPRINT_TOL) -> tuple[list[tuple], int]:
    """PyMuPDF words (x0, y0, x1, y1, text, ...) without second prints of a word at the same spot. Order kept."""
    kept, seen, dropped = [], {}, 0
    for w in words:
        prior = seen.setdefault(w[4], [])
        if any(abs(a[0] - w[0]) <= tol and abs(a[1] - w[1]) <= tol and abs(a[2] - w[2]) <= tol and abs(a[3] - w[3]) <= tol
               for a in prior):
            dropped += 1
            continue
        prior.append(w)
        kept.append(w)
    return kept, dropped


def tokens_of(lines) -> list[str]:
    """Word tokens of stored lines (dicts or document.Line), without the ` | ` column marks."""
    out = []
    for ln in lines or ():
        text = ln.get("text") if isinstance(ln, dict) else getattr(ln, "text", "")
        out += [t for t in str(text or "").split() if t != "|"]
    return out


def is_drawing(tokens: list[str]) -> bool:
    """A measured drawing (floor plan, sketch): many feet/inch dimensions, a good share of its words, and no prices."""
    n = len(tokens)
    dims = sum(1 for t in tokens if DIM.match(t))
    money = sum(1 for t in tokens if MONEY.search(t))
    return n > 0 and dims >= MIN_DIMS and dims >= DIM_SHARE * n and money <= MAX_MONEY


def drawing_page(p) -> bool:
    """is_drawing() on a page's stored lines (document.Page or a dict with "lines")."""
    lines = p.get("lines") if isinstance(p, dict) else getattr(p, "lines", None)
    return is_drawing(tokens_of(lines))


def drawing_kind(p) -> str | None:
    """"floor_plan" or "drawing" for a page whose stored lines are a drawing, else None. A floor plan names at least two
    different room words; stored lines may hold a reprinted word twice, so words are counted once each."""
    lines = p.get("lines") if isinstance(p, dict) else getattr(p, "lines", None)
    toks = tokens_of(lines)
    if not is_drawing(toks):
        return None
    rooms = {t.lower() for t in toks if ROOMISH.match(t)}
    return "floor_plan" if len(rooms) >= 2 else "drawing"


def shown_box(b, rotation: int, aspect: float) -> list[float]:
    """A stored box (PyMuPDF's unrotated frame divided by the shown page's width and height) in the shown frame.
    `aspect`: the shown page's height / width. Rotation is the PDF's /Rotate, clockwise."""
    a0, b0, a1, b1 = (float(v) for v in b)
    r = rotation % 360
    k = aspect or 1.0
    if r == 90:
        out = (1 - b1 * k, a0 / k, 1 - b0 * k, a1 / k)
    elif r == 180:
        out = (1 - a1, 1 - b1, 1 - a0, 1 - b0)
    elif r == 270:
        out = (b0 * k, 1 - a1 / k, b1 * k, 1 - a0 / k)
    else:
        out = (a0, b0, a1, b1)
    return [round(min(max(v, 0.0), 1.0), 4) for v in out]


# ---------------------------------------------------------------- one page, read again
@dataclass
class Word:
    text: str
    box: tuple[float, float, float, float]  # shown frame, 0-1
    raw: tuple[float, float, float, float]  # the stored frame (unrotated, divided by the shown size)
    key: tuple[int, int]  # PyMuPDF (block, line): one printed text line


@dataclass
class Label:
    text: str
    box: tuple[float, float, float, float]
    words: list[Word] = field(default_factory=list)


@dataclass
class PageText:
    number: int
    rotation: int
    width: float  # shown size, points
    height: float
    words: list[Word]
    raw_words: list[tuple]  # PyMuPDF words with reprints dropped, unrotated points (for document.group_rows)
    dropped: int
    labels: list[Label]
    drawing: bool
    kind: str | None  # "floor_plan" | "drawing" | None
    title: str | None


def _union(boxes) -> tuple[float, float, float, float]:
    bs = list(boxes)
    return (min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs))


def _noise(text: str) -> bool:
    """A label that says nothing on its own: dimensions, numbers, dates, page marks."""
    toks = [t for t in text.split() if t != "|"]
    return not toks or all(DIM.match(t) or DATE.match(t) or PAGE_MARK.match(t) or re.fullmatch(r"[\d\W]+", t) for t in toks)


def _title(labels: list[Label]) -> str | None:
    """A drawing's heading ("Unit 742", "Main Level"): a short label near the top that names a level or unit."""
    top = sorted((l for l in labels if (l.box[1] + l.box[3]) / 2 < 0.2 and len(l.text.split()) <= 5 and TITLE.match(l.text)),
                 key=lambda l: (round(l.box[1], 2), l.box[0]))
    return top[0].text if top else None


def from_page(pg, number: int | None = None) -> PageText:
    """PageText from an open PyMuPDF page."""
    W, H = pg.rect.width or 1.0, pg.rect.height or 1.0
    m = pg.rotation_matrix
    raw, dropped = drop_reprints(pg.get_text("words"))
    import fitz

    words = []
    for w in raw:
        r = fitz.Rect(w[0], w[1], w[2], w[3]) * m
        words.append(Word(w[4], (r.x0 / W, r.y0 / H, r.x1 / W, r.y1 / H), (w[0] / W, w[1] / H, w[2] / W, w[3] / H),
                          (int(w[5]), int(w[6]))))
    by: dict[tuple[int, int], list[Word]] = {}
    for w in words:
        by.setdefault(w.key, []).append(w)
    labels = [Label(" ".join(x.text for x in ws), _union(x.box for x in ws), ws) for ws in by.values()]
    drawing = is_drawing([w.text for w in words])
    kind = None
    if drawing:
        kind = "floor_plan" if sum(1 for l in labels if ROOMISH.search(l.text)) >= 2 else "drawing"
    return PageText(number or pg.number + 1, pg.rotation, W, H, words, raw, dropped, labels, drawing, kind,
                    _title(labels) if drawing else None)


@functools.lru_cache(maxsize=64)
def _read(path: str, mtime: float, number: int) -> PageText | None:
    import fitz

    with fitz.open(path) as doc:
        if not 1 <= number <= doc.page_count:
            return None
        return from_page(doc[number - 1], number)


def read(path: Path | str | None, number: int) -> PageText | None:
    """One page of a PDF, read again (cached per file version). None when the file or page is missing."""
    if not path:
        return None
    p = Path(path)
    try:
        return _read(str(p), p.stat().st_mtime, int(number))
    except (OSError, RuntimeError, ValueError):
        return None


@functools.lru_cache(maxsize=128)
def _rotations(path: str, mtime: float) -> tuple[tuple[int, float], ...]:
    import fitz

    with fitz.open(path) as doc:
        return tuple((pg.rotation, (pg.rect.height or 1.0) / (pg.rect.width or 1.0)) for pg in doc)


def rotations(path: Path | str | None) -> dict[int, tuple[int, float]]:
    """{page number: (rotation, shown height / width)} for the PDF's turned pages only (cached per file version)."""
    if not path:
        return {}
    p = Path(path)
    try:
        rs = _rotations(str(p), p.stat().st_mtime)
    except (OSError, RuntimeError, ValueError):
        return {}
    return {i: r for i, r in enumerate(rs, 1) if r[0] % 360}


# ---------------------------------------------------------------- where a value is printed
def norm(s: str | None) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w/&'\"’”.%-]+", " ", str(s or "").lower())).strip()


@dataclass
class Match:
    label: Label
    words: list[Word]
    box: tuple[float, float, float, float]
    how: str  # "exact" | "close"
    score: float


def _center(b) -> tuple[float, float]:
    return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)


def _inside(pt: tuple[float, float], b, pad: float = 0.005) -> bool:
    return b[0] - pad <= pt[0] <= b[2] + pad and b[1] - pad <= pt[1] <= b[3] + pad


def _dist(pt: PageText, a: tuple[float, float], b: tuple[float, float]) -> float:
    """Distance in shares of the page's longer side (the frame is 0-1 on both axes)."""
    side = max(pt.width, pt.height) or 1.0
    return math.hypot((a[0] - b[0]) * pt.width, (a[1] - b[1]) * pt.height) / side


def locate(pt: PageText, value: str | None, hints: list | None = None) -> Match | None:
    """Where `value` is printed on the page: the words of one label that read as the value (all of it), or a label
    that reads closely like it (ratio >= 0.85). Several places: the one inside a cited line's box (`hints`, shown
    frame) wins, then the one nearest it. None when the value is not printed on the page."""
    v = norm(value)
    if not v or len(v) < 2:
        return None
    vt = v.split()
    found: list[Match] = []
    for lab in pt.labels:
        toks = [norm(w.text) for w in lab.words]
        for i in range(len(toks)):
            acc = []
            for j in range(i, len(toks)):
                if toks[j]:
                    acc.append(toks[j])
                if " ".join(acc) == v:
                    ws = lab.words[i:j + 1]
                    found.append(Match(lab, ws, _union(w.box for w in ws), "exact", 1.0))
                    break
                if len(acc) >= len(vt):
                    break
        if not any(m.label is lab for m in found):
            r = SequenceMatcher(None, v, norm(lab.text)).ratio()
            if r >= 0.85:
                found.append(Match(lab, lab.words, lab.box, "close", round(r, 3)))
    if not found:
        return None
    hs = [tuple(h) for h in hints or () if h]
    hc = _center(_union(hs)) if hs else None

    def rank(m: Match):
        c = _center(m.box)
        inside = any(_inside(c, h) for h in hs)
        return (not inside, _dist(pt, c, hc) if hc else 0.0, -m.score, m.box[1], m.box[0])

    return min(found, key=rank)


def nearby(pt: PageText, m: Match, k: int = NEAR_MAX) -> list[Label]:
    """The labels printed closest to a match (not dimensions, numbers, the title, or the label itself)."""
    c = _center(m.box)
    own = norm(m.label.text)
    seen, out = set(), []
    for lab in sorted(pt.labels, key=lambda l: _dist(pt, _center(l.box), c)):
        t = norm(lab.text)
        if lab is m.label or t == own or t in seen or _noise(lab.text) or lab.text == pt.title:
            continue
        if _dist(pt, _center(lab.box), c) > NEAR_RADIUS:
            break
        seen.add(t)
        out.append(lab)
        if len(out) >= k:
            break
    return out


def kind_label(pt: PageText) -> str:
    return "floor-plan sketch" if pt.kind == "floor_plan" else "drawing"


def describe(pt: PageText, m: Match | None) -> str:
    """One line for a person: what the cited spot is. Built from the printed words only."""
    of = f" of {pt.title}" if pt.title else ""
    if m is None:
        return f"A {kind_label(pt)}{of}, p. {pt.number}"
    return f"Label “{m.label.text}” on the {kind_label(pt)}{of}, p. {pt.number}"


# ---------------------------------------------------------------- cited lines, cleaned
def clean_lines(pt: PageText, stored: list[dict], ids: list[str]) -> dict[str, str]:
    """The stored text of cited lines without reprinted words, when the page's rows rebuild exactly from the PDF's
    text layer (same count, same boxes): rows are grouped by position, and a reprint sits where its first print does,
    so dropping it changes no row. {line id: clean text}; lines that do not rebuild exactly are left out."""
    if not pt.dropped or not stored or not ids:
        return {}
    from app.vision.document import group_rows

    rebuilt = group_rows([(w[0], w[1], w[2], w[3], w[4], None) for w in pt.raw_words], pt.width, pt.height, pt.number)
    if len(rebuilt) != len(stored):
        return {}
    for a, b in zip(rebuilt, stored):
        if a.id != b.get("id") or any(abs(x - float(y)) > 0.002 for x, y in zip(a.to_dict()["bbox"], b.get("bbox") or ())):
            return {}
    want = set(ids)
    by = {ln.id: ln.text for ln in rebuilt}
    return {i: by[i] for i in want if i in by and by[i] != next((s.get("text") for s in stored if s.get("id") == i), None)}
