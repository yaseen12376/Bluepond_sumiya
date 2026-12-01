"""Page profiles (profile-v1): cheap facts about every page, from the text layer and the PDF's image placements.

Used to split a long file into the documents it holds (tasks/segment.py) and, at ingest, to decide that a page whose
text layer is only a stamp over a scanned image must be read by OCR. No model calls; nothing here reads claim content
for any other purpose.
"""
from __future__ import annotations

import hashlib
import io
import math
import re
from dataclasses import asdict, dataclass

from app.vision import fnol as vfnol
from app.vision.document import DocContent
from app.vision.document import Page as VPage

PROFILE_VERSION = "profile-v1"
IMAGE_OCR_COVER = 0.6  # images cover >= 60% of the page ...
IMAGE_OCR_WORDS = 80  # ... and the text layer has fewer words than this: the real content is in the image
EDGE_LINES = 4  # header/footer lines searched for page markers

PAGE_OF = re.compile(r"\bpage\s*(\d{1,4})\s*(?:of|/)\s*(\d{1,4})\b", re.I)
PAGE_ONLY = re.compile(r"^\s*(?:-\s*)?(?:page|pg\.?)\s*(\d{1,4})\s*(?:-\s*)?$", re.I)
EMAIL_HDR = re.compile(r"^\s*(from|sent|date|to|cc|subject)\s*:", re.I)
LETTER_OPEN = re.compile(r"^\s*(dear\b|to whom it may concern)", re.I)
# titles that open a document of one type, on the first lines of a page (correspondence is found by LETTER_OPEN)
TITLES = [
    (re.compile(r"first notice of loss|\bfnol\b|property loss notice", re.I), "fnol"),
    (re.compile(r"\binvoice\b", re.I), "invoice"),
    (re.compile(r"\bestimate\b", re.I), "estimate"),
    (re.compile(r"adjuster'?s? report|field inspection report|inspection report", re.I), "adjuster_report"),
    (re.compile(r"engineering report|structural (assessment|evaluation|report)", re.I), "engineering_report"),
    (re.compile(r"declarations|policy (form|jacket)|commercial property policy", re.I), "policy"),
    (re.compile(r"payment advice|remittance advice|notice of payment", re.I), "correspondence"),
    (re.compile(r"statement of loss|proof of loss", re.I), "statement_of_loss"),
    (re.compile(r"settlement letter|settlement offer", re.I), "settlement_letter"),
    (re.compile(r"statement of values|schedule of values", re.I), "sov"),
    (re.compile(r"this endorsement changes|^\s*endorsements?\b", re.I), "endorsement"),
    (re.compile(r"plumbing (inspection|report)|drying log|leak detection|fire (department|incident) report|police report",
                re.I), "supporting_report"),
]
TITLE_LINES = 3
# a document's own number under its label (not claim or policy numbers, which every document of a claim shares):
# the same label with another value on the next page starts a new document (INV-C-2210 then INV-C-2216, version 1 then 2)
DOC_ID = re.compile(r"\b(invoice|inv|estimate|est|quote|payment|remittance|statement|version|revision|rev)\.?\s*"
                    r"(?:no\.?|number|num|#|id|ref(?:erence)?\.?)?\s*[:#]?\s*([A-Z0-9][A-Z0-9\-/.]*\d[A-Z0-9\-/.]*|\d{1,3})\b", re.I)
ID_LABEL = {"inv": "invoice", "est": "estimate", "remittance": "payment", "revision": "version", "rev": "version"}


@dataclass
class PageProfile:
    number: int
    words: int
    source: str  # text | ocr | none
    kind: str  # text | scan | photo | sparse | blank
    page_of: tuple[int, int] | None  # "Page 3 of 7"
    page_no: int | None  # a bare "Page 3" in the header or footer
    head: str  # the first lines without digits: a letterhead / running-header signature
    title_type: str | None  # the page opens with a document title of this type
    family: str | None  # the type whose wording is strongest on the page (classify.FAMILIES)
    email: bool  # an email header block (From/Sent/To/Subject) at the top
    letter: bool  # a letter opening ("Dear ...") in the top half
    image_cover: float | None  # share of the page covered by images (None: not measured)
    ids: tuple[tuple[str, str], ...] = ()  # (label, value) of the document's own numbers on the page
    sig: str = ""  # fingerprint of the whole page's text (an identical page has the same one)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["page_of"] = list(self.page_of) if self.page_of else None
        return d


# ---------------------------------------------------------------- measured at ingest (PDF + rendered page)
def image_cover(pg) -> tuple[float, tuple[float, float, float, float] | None]:
    """Share of a PyMuPDF page covered by placed images (union on a 40x40 grid) and the largest image (0-1 coords)."""
    W, H = pg.rect.width or 1.0, pg.rect.height or 1.0
    rects = []
    try:
        infos = pg.get_image_info()
    except Exception:  # noqa: BLE001  (a damaged image table must not stop ingest)
        return 0.0, None
    for info in infos:
        x0, y0, x1, y1 = info.get("bbox") or (0, 0, 0, 0)
        x0, y0, x1, y1 = max(x0, 0) / W, max(y0, 0) / H, min(x1, W) / W, min(y1, H) / H
        if x1 - x0 > 0.02 and y1 - y0 > 0.02:
            rects.append((x0, y0, x1, y1))
    if not rects:
        return 0.0, None
    G = 40
    cells = set()
    for x0, y0, x1, y1 in rects:
        for gx in range(int(x0 * G), min(G, math.ceil(x1 * G))):
            for gy in range(int(y0 * G), min(G, math.ceil(y1 * G))):
                cells.add((gx, gy))
    big = max(rects, key=lambda r: (r[2] - r[0]) * (r[3] - r[1]))
    return round(len(cells) / (G * G), 3), big


def scan_like(png: bytes, rect: tuple[float, float, float, float] | None = None) -> bool:
    """Does the (image part of the) rendered page look like a scanned document rather than a photo?
    Paper is mostly light and colourless with some dark ink; a photo is neither."""
    from PIL import Image

    im = Image.open(io.BytesIO(png)).convert("RGB")
    if rect:
        w, h = im.size
        box = (int(rect[0] * w), int(rect[1] * h), max(int(rect[2] * w), int(rect[0] * w) + 1),
               max(int(rect[3] * h), int(rect[1] * h) + 1))
        im = im.crop(box)
    im.thumbnail((256, 256))
    hsv = im.convert("HSV")
    lum = im.convert("L").tobytes()
    sat = hsv.getchannel("S").tobytes()
    n = max(len(lum), 1)
    light = sum(v > 200 for v in lum) / n
    dark = sum(v < 110 for v in lum) / n
    colour = sum(sat) / n / 255
    return light >= 0.45 and colour < 0.2 and 0.003 <= dark <= 0.35


# ---------------------------------------------------------------- from text (any stored page)
def _norm_head(lines) -> str:
    s = " ".join(l.text for l in lines[:TITLE_LINES]).lower()
    s = re.sub(r"[^a-z ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()[:80]


def _family(p: VPage) -> str | None:
    from app.vision.tasks.classify import FAMILY_RX

    head = " ".join(l.text for l in p.lines[:6])
    body = " ".join(l.text for l in p.lines)
    best, score = None, 0
    for k, rx in FAMILY_RX.items():
        s = len(rx.findall(body)) + (2 if rx.search(head) else 0)
        if s >= 2 and s > score:
            best, score = k, s
    return best


def _markers(p: VPage) -> tuple[tuple[int, int] | None, int | None]:
    edge = p.lines[:EDGE_LINES] + p.lines[-EDGE_LINES:] if len(p.lines) > 2 * EDGE_LINES else p.lines
    # a running header or footer often shares its visual row with the marker: "Acme invoice INV-7 | Page 2"
    segs = [s for l in edge for s in l.text.split(" | ")]
    page_of = None
    for s in segs:
        m = PAGE_OF.search(s)
        if m:
            x, y = int(m.group(1)), int(m.group(2))
            if 1 <= x <= y <= 2000:
                page_of = (x, y)
                break
    page_no = None
    if page_of is None:
        for s in segs:
            m = PAGE_ONLY.match(s)
            if m:
                page_no = int(m.group(1))
                break
    return page_of, page_no


def doc_ids(p: VPage) -> tuple[tuple[str, str], ...]:
    """The document's own numbers under their labels (first value per label), read from the header zone (top third)
    and the footer: a report or letter that mentions other invoices in its body is not a new document."""
    found: dict[str, str] = {}
    for l in p.lines[:120]:
        if 0.35 <= l.bbox[1] <= 0.9:
            continue
        for m in DOC_ID.finditer(l.text.replace(" | ", " ")):
            label = ID_LABEL.get(m.group(1).lower(), m.group(1).lower())
            found.setdefault(label, m.group(2).upper().strip(".-/"))
    return tuple(sorted(found.items()))


FNOL_TITLE_LINES = 6  # a first notice's title often sits under a letterhead or a form header


def _fnol_title(p: VPage) -> bool:
    """A first-notice title (vision/fnol.py: property loss notice, ACORD 1, first notice of loss, notice of loss) on a
    title-like line among the page's first lines: a notice filed inside a bigger PDF starts a part of its own."""
    for line in p.lines[:FNOL_TITLE_LINES]:
        ok, text = vfnol.title_like(line.text)
        if ok and any(w >= 2.0 and rx.search(text) for rx, w, _ in vfnol.TITLES):
            return True
    return False


def profile_page(p: VPage, meta: dict | None = None) -> PageProfile:
    meta = meta or {}
    words = sum(len(l.text.split()) for l in p.lines)
    cover = meta.get("image_cover")
    if words < 5 and not cover:
        kind = "blank"
    elif cover is not None and cover >= IMAGE_OCR_COVER and words < IMAGE_OCR_WORDS:
        kind = "scan" if meta.get("scan_like") else "photo"
    elif p.source in ("ocr", "none"):
        kind = "scan"
    else:
        kind = "text" if words >= 40 else "sparse"
    page_of, page_no = _markers(p)
    title_text = " ".join(l.text for l in p.lines[:TITLE_LINES])
    title_type = next((t for rx, t in TITLES if rx.search(title_text)), None)
    if title_type is None and _fnol_title(p):
        title_type = "fnol"
    top = p.lines[:10]
    email = sum(bool(EMAIL_HDR.match(l.text)) for l in top) >= 3
    half = [l for l in p.lines if l.bbox[1] < 0.5][:25]
    letter = any(LETTER_OPEN.match(l.text) for l in half)
    body = re.sub(r"\s+", " ", " ".join(l.text for l in p.lines)).strip().lower()
    sig = hashlib.sha1(body.encode()).hexdigest()[:16] if len(body) >= 40 else ""
    return PageProfile(p.number, words, p.source, kind, page_of, page_no, _norm_head(p.lines), title_type, _family(p),
                       email, letter, cover, doc_ids(p), sig)


def profile(doc: DocContent, metas: list[dict | None] | None = None) -> list[PageProfile]:
    metas = metas or [None] * len(doc.pages)
    return [profile_page(p, m) for p, m in zip(doc.pages, metas)]


def summary(profiles: list[PageProfile]) -> dict:
    """Counts only (for job payloads and logs)."""
    kinds: dict[str, int] = {}
    for pp in profiles:
        kinds[pp.kind] = kinds.get(pp.kind, 0) + 1
    return {"pages": len(profiles), "kinds": kinds, "page_markers": sum(bool(pp.page_of or pp.page_no) for pp in profiles),
            "page_one": sum((pp.page_of or (pp.page_no, 0))[0] == 1 for pp in profiles if pp.page_of or pp.page_no),
            "emails": sum(pp.email for pp in profiles), "letters": sum(pp.letter for pp in profiles),
            "titles": sum(bool(pp.title_type) for pp in profiles)}
