"""Figures on PDF pages: the pictures a page carries, and what each one is.

A report or an estimate often carries its photos on its own pages: a photo sheet, two or four captioned photos per
page, a photo beside the text it illustrates. Before fig-v1 a page with a text layer was read as text only (its
captions), so no model ever saw those photos. Each figure is now found from the PDF's own image placements and given
a kind:
- "photo": a picture of something (damage, a room, equipment). It is filed as a photo of its own
  (intake.file_figures) and analysed with its caption and page as context (tasks/photo.py);
- "document": a picture of paper (a scanned or photographed invoice placed on a page). Its text is read by OCR into
  the page's lines (document.load_pdf), so extraction can cite it.

fig-v1 (13 Nov 2026):
- placements come from pg.get_image_info(), clipped to the page; tiles of one picture (edge to edge in a row or a
  column) and copies of one box are joined; logos, signatures and icons (under 2.5% of the page, or a side under
  1.2 in) are left out;
- a placement with 20 or more text-layer words drawn over it is a background (letterhead, form), not a figure; the
  photos drawn on such a background are kept; a picture drawn on top of a figure (a stamp, an arrow) is part of it;
- kind "document" when OCR reads 25 or more confident words in the picture, or 5 or more on a picture that looks like
  paper (profile.scan_like); otherwise "photo";
- caption (photos only): the row just below the figure, or just above it, whichever side the page's figures use
  ("Photo N" rows decide); one or two rows, each taken whole across word gaps. A line that runs well past the photo's
  edges is body text, not a caption, unless it starts like one ("Photo 3: ..."). The ids of the lines the caption
  sits on are kept, so it can be cited.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

import fitz
from PIL import Image

VERSION = "fig-v1"
MIN_AREA = 0.025  # share of the page
MIN_SIDE_PT = 86.4  # 1.2 in
BACKGROUND_WORDS = 20  # text-layer words drawn over a placement: a background, not a figure
DOC_OCR_WORDS = 25  # confident OCR words inside a picture: a photographed document
PAPER_OCR_WORDS = 5  # ... or this many on a picture that looks like paper
DOC_OCR_CONF = 0.75
OCR_DPI = 200
OCR_MAX_WORDS_INSIDE = 3  # a document figure is OCR'd into the page only when the text layer prints (almost) nothing on it
CAPTION_GAP = 0.06  # share of the page height between a figure's edge and its caption
WORD_GAP = 0.8  # a gap under this share of the row height joins two words of one line (a gutter is wider)
NEARBY_GAP = 0.15
PHOTO_PAGE_COVER = 0.5  # photos cover this much of a page with little other text: a photo page
PHOTO_PAGE_WORDS = 80
SHEET_COVER = 0.3  # a placement this big (share of the page) is searched for the photos printed on it (scan-v1)
CROP_DPI = 220
CROP_MAX_SIDE = 1600
CAPTION_RX = re.compile(r"^\s*(photo(graph)?|picture|pic|image|img|fig(ure)?|exhibit|view)\s*(no\.?|#)?\s*\d+", re.I)

Box = tuple[float, float, float, float]


@dataclass
class Figure:
    k: int  # 1.. in reading order on the page
    bbox: Box  # 0-1 page coordinates
    kind: str = "photo"  # photo | document
    words_inside: int = 0  # text-layer words drawn over it
    ocr_words: int | None = None  # confident OCR words read inside it
    caption: str = ""
    caption_lines: list[str] = field(default_factory=list)
    nearby: list[str] = field(default_factory=list)
    ocr: list | None = field(default=None, repr=False)  # OCR items in page pixels at OCR_DPI (for the merge; not stored)
    # scan-v1 (scan_figures.py): a photo found by the layout model inside a scanned sheet
    within: int | None = None  # the k of the sheet it is printed on
    found_by: str = "placement"  # placement | layout
    score: float | None = None  # the layout model's score
    holds: int = 0  # a sheet: the photos found on it
    caption_side: str | None = None  # below | above | right (photos found on a sheet)

    def to_dict(self) -> dict:
        d = {"k": self.k, "bbox": [round(v, 4) for v in self.bbox], "kind": self.kind,
             "words_inside": self.words_inside, "ocr_words": self.ocr_words, "caption": self.caption,
             "caption_lines": self.caption_lines, "nearby": self.nearby}
        if self.found_by != "placement":
            d.update({"within": self.within, "found_by": self.found_by, "score": self.score,
                      "caption_side": self.caption_side})
        if self.holds:
            d["holds"] = self.holds
        return d


# ---------------------------------------------------------------- geometry
def _area(r) -> float:
    return max(0.0, r[2] - r[0]) * max(0.0, r[3] - r[1])


def _inter(a, b) -> float:
    return max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))


def _touch(a, b, tol: float) -> bool:
    return a[0] - tol <= b[2] and b[0] - tol <= a[2] and a[1] - tol <= b[3] and b[1] - tol <= a[3]


def _aligned(a, b, tol: float = 2.0) -> bool:
    return (abs(a[0] - b[0]) <= tol and abs(a[2] - b[2]) <= tol) or (abs(a[1] - b[1]) <= tol and abs(a[3] - b[3]) <= tol)


def inside(cx: float, cy: float, r) -> bool:
    return r[0] <= cx <= r[2] and r[1] <= cy <= r[3]


def _iou(a, b) -> float:
    i = _inter(a, b)
    return i / ((_area(a) + _area(b) - i) or 1.0)


def _join(rects: list[list[float]], tol: float = 1.5) -> list[list[float]]:
    """Tiles of one picture (strips a scanner or PDF writer cut it into) and stacked copies become one box.

    Tiles meet edge to edge along a shared row or column; copies cover the same box. A picture drawn inside a larger
    one (a photo on a page-size letterhead) is neither: it stays apart, so the background test in find() can drop the
    letterhead and keep the photo."""
    rects = [list(r) for r in rects]
    merged = True
    while merged:
        merged = False
        for i in range(len(rects)):
            for j in range(i + 1, len(rects)):
                a, b = rects[i], rects[j]
                small = min(_area(a), _area(b)) or 1.0
                tiles = _aligned(a, b) and _inter(a, b) / small < 0.5
                if _touch(a, b, tol) and (tiles or _iou(a, b) >= 0.8):
                    rects[i] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                    del rects[j]
                    merged = True
                    break
            if merged:
                break
    return rects


def _reading_order(boxes: list[Box]) -> list[Box]:
    """Top to bottom by rows (boxes that overlap vertically by half share a row), left to right within a row."""
    rows: list[list[Box]] = []
    for b in sorted(boxes, key=lambda r: r[1]):
        for row in rows:
            r0 = row[0]
            if min(r0[3], b[3]) - max(r0[1], b[1]) > 0.5 * min(r0[3] - r0[1], b[3] - b[1]):
                row.append(b)
                break
        else:
            rows.append([b])
    return [b for row in rows for b in sorted(row, key=lambda r: r[0])]


def placements(pg) -> list[Box]:
    """The page's picture boxes (0-1), joined, without logos and icons, in reading order."""
    W, H = pg.rect.width or 1.0, pg.rect.height or 1.0
    try:
        infos = pg.get_image_info()
    except Exception:  # noqa: BLE001  (a damaged image table must not stop ingest)
        return []
    rects = []
    for info in infos:
        x0, y0, x1, y1 = info.get("bbox") or (0, 0, 0, 0)
        x0, y0, x1, y1 = max(x0, 0.0), max(y0, 0.0), min(x1, W), min(y1, H)
        if x1 - x0 > 1 and y1 - y0 > 1:
            rects.append([x0, y0, x1, y1])
    out = []
    for x0, y0, x1, y1 in _join(rects):
        w, h = x1 - x0, y1 - y0
        if w * h / (W * H) < MIN_AREA or min(w, h) < MIN_SIDE_PT:
            continue
        out.append((x0 / W, y0 / H, x1 / W, y1 / H))
    return _reading_order(out)


# ---------------------------------------------------------------- kinds
def _ocr_clip(pg, r: Box) -> list[tuple]:
    """OCR items inside a figure, in page pixels at OCR_DPI (the coordinates load_pdf groups OCR rows in)."""
    from app.vision.document import ocr_items

    W, H = pg.rect.width, pg.rect.height
    clip = fitz.Rect(r[0] * W, r[1] * H, r[2] * W, r[3] * H)
    pix = pg.get_pixmap(dpi=OCR_DPI, clip=clip)
    img = Image.frombytes("RGB" if pix.n >= 3 else "L", (pix.width, pix.height), pix.samples)
    s = OCR_DPI / 72
    ox, oy = clip.x0 * s, clip.y0 * s
    return [(it[0] + ox, it[1] + oy, it[2] + ox, it[3] + oy, it[4], it[5]) for it in ocr_items(img)]


def _confident_words(items) -> int:
    return sum(len(it[4].split()) for it in items if (it[5] or 0) >= DOC_OCR_CONF)


def find(pg, words, page_png: bytes, page_items: list | None = None, raw_items: list | None = None,
         sink: dict | None = None) -> list[Figure]:
    """The figures of one page.

    words: the text layer (pg.get_text("words")); page_png: the page as rendered for the viewer; page_items: OCR items
    of the page in 0-1 coordinates (x0, y0, x1, y1, text, score) when the page was OCR'd already. Otherwise each
    figure is OCR'd on its own to tell a photographed document from a photo. raw_items: the OCR boxes before rows were
    grouped (0-1), when known. A large sheet is then searched for the photos printed on it (scan_figures.py); what that
    did goes in sink["scan_figures"]."""
    from app.vision import profile as prof

    W, H = pg.rect.width or 1.0, pg.rect.height or 1.0
    cands = []
    for r in placements(pg):
        over = sum(1 for w in words if inside((w[0] + w[2]) / 2 / W, (w[1] + w[3]) / 2 / H, r))
        if over < BACKGROUND_WORDS:  # 20 or more words drawn over it: a background
            cands.append((r, over))
    # a picture drawn on top of another one (a stamp or an arrow on a photo) is part of that one
    cands = [(r, over) for r, over in cands
             if not any(_area(o) > _area(r) and _inter(o, r) >= 0.9 * _area(r) for o, _ in cands)]
    figs: list[Figure] = []
    for r, over in cands:
        f = Figure(len(figs) + 1, r, words_inside=over)
        if page_items is not None:
            its = [it for it in page_items if inside((it[0] + it[2]) / 2, (it[1] + it[3]) / 2, r)]
        else:
            its = f.ocr = _ocr_clip(pg, r)
        f.ocr_words = _confident_words(its)
        paper = prof.scan_like(page_png, r)
        f.kind = "document" if f.ocr_words >= DOC_OCR_WORDS or (paper and f.ocr_words >= PAPER_OCR_WORDS) else "photo"
        figs.append(f)
    if any(_area(f.bbox) >= SHEET_COVER for f in figs):
        from app.vision import scan_figures as sf

        items = raw_items if raw_items is not None else page_items
        if items is None:
            s = OCR_DPI / 72
            items = [(it[0] / (W * s), it[1] / (H * s), it[2] / (W * s), it[3] / (H * s), it[4], it[5])
                     for f in figs for it in (f.ocr or [])]
        done = sf.split(pg, figs, items)
        if done is not None and sink is not None:
            sink["scan_figures"] = done
    return figs


# ---------------------------------------------------------------- captions
def word_items(words, W: float, H: float, figs: list[Figure]) -> list[tuple]:
    """Text-layer words in 0-1 coordinates, without the ones printed on a figure."""
    out = []
    for w in words:
        it = (w[0] / W, w[1] / H, w[2] / W, w[3] / H, w[4])
        if not any(inside((it[0] + it[2]) / 2, (it[1] + it[3]) / 2, f.bbox) for f in figs):
            out.append(it)
    return out


def line_items(lines, figs: list[Figure]) -> list[tuple]:
    """Lines (0-1 boxes) as caption candidates, for pages read by OCR, without the ones on a figure."""
    out = []
    for l in lines:
        b = l.bbox
        if not any(inside((b[0] + b[2]) / 2, (b[1] + b[3]) / 2, f.bbox) for f in figs):
            out.append((b[0], b[1], b[2], b[3], l.text))
    return out


def _rows(idx: list[int], items) -> list[list[int]]:
    rows: list[list[int]] = []
    for j in sorted(idx, key=lambda j: (items[j][1] + items[j][3]) / 2):
        it = items[j]
        for row in rows:
            r = items[row[0]]
            if min(r[3], it[3]) - max(r[1], it[1]) > 0.5 * min(r[3] - r[1], it[3] - it[1]):
                row.append(j)
                break
        else:
            rows.append([j])
    return sorted(rows, key=lambda row: min(items[j][1] for j in row))


def _top(items, row) -> float:
    return min(items[j][1] for j in row)


def _bottom(items, row) -> float:
    return max(items[j][3] for j in row)


def _text(items, rows: list[list[int]]) -> str:
    return " ".join(" ".join(items[j][4] for j in sorted(row, key=lambda j: items[j][0])) for row in rows).strip()


def _run(items, row: list[int], seed: list[int], aspect: float) -> list[int]:
    """The words of a row that the seed words belong to: the seed, grown left and right across word gaps. A line of
    text runs on; the gutter between two captions side by side does not."""
    order = sorted(row, key=lambda j: items[j][0])
    gap = WORD_GAP * (_bottom(items, row) - _top(items, row)) * aspect  # the row's height in page-width units
    pos = [order.index(j) for j in seed]
    lo, hi = min(pos), max(pos)
    while lo > 0 and items[order[lo]][0] - items[order[lo - 1]][2] < gap:
        lo -= 1
    while hi < len(order) - 1 and items[order[hi + 1]][0] - items[order[hi]][2] < gap:
        hi += 1
    return order[lo: hi + 1]


def _band_runs(f: Figure, items, band: list[int], aspect: float) -> list[tuple[list[int], bool]]:
    """Each row of the band that has words over the figure's width: (its run of words, whether it fits the figure).
    A run reaching well past the figure's edges is body text, unless it reads like a caption ("Photo 3: ...")."""
    x0, _, x1, _ = f.bbox
    tol = max(0.02, 0.1 * (x1 - x0))
    out = []
    for row in _rows(band, items):
        seed = [j for j in row if x0 - 0.01 <= (items[j][0] + items[j][2]) / 2 <= x1 + 0.01]
        if not seed:
            continue
        run = _run(items, row, seed, aspect)
        fits = min(items[j][0] for j in run) >= x0 - tol and max(items[j][2] for j in run) <= x1 + tol
        out.append((run, fits or bool(CAPTION_RX.match(_text(items, [run])))))
    return out


def _side(f: Figure, items, used: set[int], below: bool, aspect: float = 1.0, slack: float = 0.004,
          by_middle: bool = False) -> list[list[int]]:
    """The caption rows on one side of a figure: the nearest row, plus the next one when it follows closely. Rows are
    taken whole (a caption wider than its photo is not cut); a line of body text there means no caption.
    `slack`: how far a row's box may reach over the figure's edge. `by_middle`: a row is on the side its middle is on
    (scanned sheets, where a skewed line's box overlaps the photo's edge: scan_figures.attach_captions)."""
    _, y0, _, y1 = f.bbox

    def on_side(it) -> bool:
        if by_middle and ((it[1] + it[3]) / 2 < y1 if below else (it[1] + it[3]) / 2 > y0):
            return False
        return y1 - slack <= it[1] <= y1 + CAPTION_GAP if below else y0 - CAPTION_GAP <= it[3] <= y0 + slack

    band = [j for j, it in enumerate(items) if j not in used and on_side(it)]
    runs = _band_runs(f, items, band, aspect)
    seq = runs if below else runs[::-1]  # nearest first
    if not seq or not seq[0][1]:
        return []
    out = [seq[0][0]]
    if len(seq) > 1 and seq[1][1]:
        a, b = (seq[0][0], seq[1][0]) if below else (seq[1][0], seq[0][0])
        if _top(items, b) - _bottom(items, a) < 1.2 * (_bottom(items, seq[0][0]) - _top(items, seq[0][0])):
            out.append(seq[1][0])
    return out if below else out[::-1]


def _line_ids(items, idx: list[int], lines) -> list[str]:
    out: list[str] = []
    for j in idx:
        it = items[j]
        cx, cy = (it[0] + it[2]) / 2, (it[1] + it[3]) / 2
        for l in lines:
            b = l.bbox
            if b[1] - 0.002 <= cy <= b[3] + 0.002 and b[0] - 0.002 <= cx <= b[2] + 0.002:
                if l.id not in out:
                    out.append(l.id)
                break
    return out


def attach_captions(figs: list[Figure], items, lines, aspect: float = 1.0) -> None:
    """Give each photo its caption (with line ids) and up to two rows printed just above it (not another's caption).
    A document figure gets neither: its own text is read into the page's lines. `aspect`: page height / width."""
    photos = [f for f in figs if f.kind == "photo" and f.within is None]  # photos on a sheet: scan_figures.py
    if not photos:
        return

    def score(below: bool) -> tuple[int, int]:
        sides = [_side(f, items, set(), below, aspect) for f in photos]
        return (sum(1 for s in sides if s and CAPTION_RX.match(_text(items, s))), sum(1 for s in sides if s))

    first = score(True) >= score(False)  # the side this page's figures put their captions on
    used: set[int] = set()
    for f in photos:
        rows = _side(f, items, used, first, aspect) or _side(f, items, used, not first, aspect)
        if rows:
            idx = [j for row in rows for j in row]
            used |= set(idx)
            f.caption = _text(items, rows)[:300]
            f.caption_lines = _line_ids(items, idx, lines)
    for f in photos:
        y0 = f.bbox[1]
        band = [j for j, it in enumerate(items) if j not in used and y0 - NEARBY_GAP <= it[3] <= y0 + 0.004]
        f.nearby = [_text(items, [run])[:160] for run, _ in _band_runs(f, items, band, aspect)[-2:]]


# ---------------------------------------------------------------- page headings and footers (photo-v5, 26 Nov 2026)
RUNNING_PAGES = 3  # a row printed at the same place on this many pages is a page heading or footer, never a caption
RUNNING_Y = 0.012  # "the same place": its middle within this share of the page height


def _row_key(text: str) -> str:
    return re.sub(r"\d+", "#", " ".join(str(text or "").lower().split()))


def running_rows(pages) -> list[tuple[str, float]]:
    """Rows printed at the same place on RUNNING_PAGES or more pages: page headings and footers, as (key, y middle).
    `pages`: per page, (text, 0-1 box) of each row. Numbers are ignored ("Page 2 of 9"); a row that reads like a caption
    ("Photo 3: ...") is never one, and neither is a row of fewer than 3 letters."""
    seen: dict[str, list[tuple[int, float]]] = {}
    for i, rows in enumerate(pages):
        for text, b in rows:
            if not b or CAPTION_RX.match(text or ""):
                continue
            k = _row_key(text)
            if len(re.sub(r"[\W#_]", "", k)) < 3:
                continue
            seen.setdefault(k, []).append((i, (b[1] + b[3]) / 2))
    out = []
    for k, hits in seen.items():
        for _, y in hits:
            if len({i for i, yy in hits if abs(yy - y) <= RUNNING_Y}) >= RUNNING_PAGES:
                out.append((k, y))
                break
    return out


def is_running(text: str, bbox, rows) -> bool:
    """This row (0-1 box) is one of `rows` (running_rows): the same words at the same height."""
    k, y = _row_key(text), (bbox[1] + bbox[3]) / 2
    return any(k == rk and abs(y - ry) <= RUNNING_Y for rk, ry in rows)


def without_running(text: str, rows) -> str:
    """The text without a page heading or footer (running_rows) at its start or end; "" when it is one."""
    words = (text or "").split()
    for rk, _ in rows:
        n = len(rk.split())
        if _row_key(text) == rk:
            return ""
        if len(words) > n and _row_key(" ".join(words[:n])) == rk:
            return " ".join(words[n:]).lstrip(" -:|")
        if len(words) > n and _row_key(" ".join(words[-n:])) == rk:
            return " ".join(words[:-n]).rstrip(" -:|")
    return text


# ---------------------------------------------------------------- pages and crops
def photo_page(p) -> bool:
    """A page that is (nearly) all photos: its content is analysed as photos, not read for fields."""
    figs = (p.meta or {}).get("figures") or []
    photos = [f["bbox"] for f in figs if f.get("kind") == "photo"]
    if not photos or any(f.get("kind") == "document" and not f.get("holds") for f in figs):
        return False
    if sum(_area(b) for b in photos) < PHOTO_PAGE_COVER:
        return False
    words = sum(len(l.text.split()) for l in p.lines
                if not any(inside((l.bbox[0] + l.bbox[2]) / 2, (l.bbox[1] + l.bbox[3]) / 2, b) for b in photos))
    return words < PHOTO_PAGE_WORDS


def crop(pg, bbox, dpi: int = CROP_DPI, max_side: int = CROP_MAX_SIDE, quality: int = 90) -> bytes:
    """The figure as the page shows it (JPEG): at the picture's own resolution when that is finer than `dpi`, never
    more than `max_side` px on its long side."""
    W, H = pg.rect.width or 1.0, pg.rect.height or 1.0
    r = fitz.Rect(bbox[0] * W, bbox[1] * H, bbox[2] * W, bbox[3] * H) & pg.rect
    native = 0.0
    try:
        for info in pg.get_image_info():
            b = fitz.Rect(info.get("bbox") or (0, 0, 0, 0))
            if b.width > 1 and _inter(tuple(b), tuple(r)) > 0.5 * max(b.width * b.height, 1.0):
                native = max(native, (info.get("width") or 0) / b.width)
    except Exception:  # noqa: BLE001
        pass
    long_pt = max(r.width, r.height) or 1.0
    scale = min(max(dpi / 72, native), max_side / long_pt)
    pix = pg.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=r, alpha=False)
    img = Image.frombytes("RGB" if pix.n >= 3 else "L", (pix.width, pix.height), pix.samples).convert("RGB")
    if max(img.size) > max_side:  # the pixmap rounds its edges outwards
        img.thumbnail((max_side, max_side), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality)
    return buf.getvalue()
