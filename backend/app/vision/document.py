"""Turn a PDF or image into pages with numbered, coordinate-bearing text lines.

Digital PDFs use the exact text layer (PyMuPDF). Pages without a text layer and photographed
documents go through OCR (RapidOCR, PP-OCR ONNX on CPU). Words/OCR boxes are grouped into visual
rows so a form label and its value, or a table row, share one line id like ``p2:L14``.
Bboxes are normalised to 0-1 of the page so the UI can overlay them at any zoom.
"""
from __future__ import annotations

import io
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import fitz
import numpy as np
from PIL import Image, ImageOps

from app.vision.pagetext import drop_reprints

RENDER_DPI = 150
OCR_DPI = 200
MIN_TEXT_WORDS = 8


@dataclass
class Line:
    id: str
    page: int
    text: str
    bbox: tuple[float, float, float, float]  # x0, y0, x1, y1 normalised 0-1
    conf: float | None = None  # OCR score, None = exact text layer

    def to_dict(self) -> dict:
        return {"id": self.id, "page": self.page, "text": self.text, "bbox": [round(v, 4) for v in self.bbox], "conf": self.conf}


@dataclass
class Page:
    number: int
    width: int  # rendered image px
    height: int
    _image: bytes | None  # PNG at RENDER_DPI (or the oriented photo as JPEG); None = read on first use via `loader`
    source: str  # "text" | "ocr" | "none"
    lines: list[Line] = field(default_factory=list)
    loader: Callable[[], bytes] | None = None
    meta: dict = field(default_factory=dict)  # page profile facts measured at ingest (image cover, scan-like)

    @property
    def image(self) -> bytes:
        """Page images are read lazily: a 600-page document's text work never touches its PNGs."""
        if self._image is None and self.loader is not None:
            self._image = self.loader()
        return self._image or b""


@dataclass
class DocContent:
    kind: str  # "pdf" | "image"
    pages: list[Page]
    path: Path | None = None  # the PDF the pages were read from, when known (vision/rows.py's find_tables candidate)

    @property
    def lines(self) -> list[Line]:
        return [l for p in self.pages for l in p.lines]

    def line_map(self) -> dict[str, Line]:
        return {l.id: l for l in self.lines}

    def text(self, pages: list[int] | None = None, max_chars: int | None = None, skip: set[str] | None = None,
             aligned: dict[int, list[str]] | None = None) -> str:
        """`[id] text` per line. `skip`: line ids left out (table rows already read by rules). `aligned`: per page,
        lines to send instead of the page's own (column-aligned table text from vision/rows.py)."""
        out, n = [], 0
        for p in self.pages:
            if pages and p.number not in pages:
                continue
            if aligned and p.number in aligned:
                for s in aligned[p.number]:
                    n += len(s) + 1
                    out.append(s)
                continue
            for l in p.lines:
                if skip and l.id in skip:
                    continue
                s = f"[{l.id}] {l.text}"
                n += len(s) + 1
                if max_chars and n > max_chars:
                    return "\n".join(out) + "\n[... truncated]"
                out.append(s)
        return "\n".join(out)

    @property
    def ocr_used(self) -> bool:
        return any(p.source == "ocr" for p in self.pages)


# ---------------------------------------------------------------- OCR
_ocr = None
_ocr_lock = threading.Lock()


def _ocr_engine():
    global _ocr
    if _ocr is None:
        from rapidocr import RapidOCR

        _ocr = RapidOCR(params={"Global.log_level": "warning"})
    return _ocr


def ocr_items(img: Image.Image) -> list[tuple[float, float, float, float, str, float]]:
    arr = np.asarray(img.convert("RGB"))
    with _ocr_lock:
        r = _ocr_engine()(arr)
    items = []
    if r is None or r.boxes is None:
        return items
    for box, txt, sc in zip(r.boxes, r.txts, r.scores):
        xs, ys = [p[0] for p in box], [p[1] for p in box]
        items.append((float(min(xs)), float(min(ys)), float(max(xs)), float(max(ys)), ocr_fix(str(txt)), float(sc)))
    return items


_OCR_DATE = re.compile(r"\b(0[1-9]|1[0-2])[1lI|/](0[1-9]|[12]\d|3[01])[1lI|/]((?:19|20)\d\d)\b")


def ocr_fix(text: str) -> str:
    """Handwritten '/' is often read as '1', 'l' or '|': 0310512026 -> 03/05/2026 (10-digit date-shaped tokens only)."""
    return _OCR_DATE.sub(lambda m: f"{m.group(1)}/{m.group(2)}/{m.group(3)}", text)


# ---------------------------------------------------------------- row grouping
def row_items(items) -> list[list]:
    """items: (x0,y0,x1,y1,text,score|None, ...) -> the visual rows group_rows makes, top to bottom, each left to
    right. Extra fields of an item ride along (vision/form.py passes a word index to know each row's words)."""
    items = sorted((i for i in items if i[4].strip()), key=lambda b: ((b[1] + b[3]) / 2, b[0]))
    rows: list[dict] = []
    for it in items:
        ih = max(it[3] - it[1], 1e-6)
        target = None
        for row in rows[-4:]:
            ov = min(row["y1"], it[3]) - max(row["y0"], it[1])
            if ov > 0.5 * min(ih, row["y1"] - row["y0"]):
                target = row
                break
        if target is None:
            rows.append({"y0": it[1], "y1": it[3], "items": [it]})
        else:
            target["items"].append(it)
            target["y0"], target["y1"] = min(target["y0"], it[1]), max(target["y1"], it[3])
    return [sorted(row["items"], key=lambda b: b[0]) for row in sorted(rows, key=lambda r: r["y0"])]


def wide_gap(prev, it) -> bool:
    """Whether two neighbouring words of a row are in different cells: a gap wider than 1.6 characters of `prev`."""
    cw = max((prev[2] - prev[0]) / max(len(prev[4]), 1), 1e-6)
    return (it[0] - prev[2]) > 1.6 * cw


def group_rows(items, w: float, h: float, page: int, start: int = 1) -> list[Line]:
    """items: (x0,y0,x1,y1,text,score|None) in absolute coords -> visual rows."""
    lines = []
    for n, its in enumerate(row_items(items), start):
        parts, prev = [], None
        for it in its:
            if prev is not None:
                parts.append(" | " if wide_gap(prev, it) else " ")
            parts.append(it[4].strip())
            prev = it
        x0, y0 = min(i[0] for i in its), min(i[1] for i in its)
        x1, y1 = max(i[2] for i in its), max(i[3] for i in its)
        scores = [i[5] for i in its if i[5] is not None]
        ln = Line(f"p{page}:L{n}", page, "".join(parts), (x0 / w, y0 / h, x1 / w, y1 / h),
                  round(sum(scores) / len(scores), 3) if scores else None)
        # the row's words with their x-range and OCR score, kept off the dataclass (line dicts go to the UI): ingest
        # stores them in the page meta (`words_meta`) for vision/rows.py and the OCR re-read
        ln._words = [(round(i[0] / w, 4), round(i[2] / w, 4), i[4].strip(), None if i[5] is None else round(float(i[5]), 3))
                     for i in its]
        lines.append(ln)
    return lines


_NUMERIC = re.compile(r"\d[\d,]*\.\d{2}\b|\b\d+(?:\.\d+)?\s?%|\(\d[\d,]*(?:\.\d+)?\)")
_HEADER = re.compile(r"(?i)\b(description|qty|quantity|unit|price|rate|amount|total|rcv|acv|tax|deprec\w*|o\s?&\s?p|"
                     r"remove|replace|hours|hrs)\b")


def tableish(lines: list[Line]) -> bool:
    """A page whose word positions are worth keeping: three or more rows carrying two or more amounts, or a table
    header (three column words) above at least one such row."""
    amounts = sum(1 for l in lines if len(_NUMERIC.findall(l.text)) >= 2)
    if amounts >= 3:
        return True
    return amounts >= 1 and any(len({m.lower() for m in _HEADER.findall(l.text)}) >= 3 for l in lines)


def words_meta(lines: list[Line]) -> list[list]:
    """[[line index, x0, x1, text, OCR score | None], ...] for the page meta (x normalised 0-1 of the page)."""
    return [[li, x0, x1, t, c] for li, l in enumerate(lines) for x0, x1, t, c in (getattr(l, "_words", None) or ())]


def keep_words(lines: list[Line], meta: dict, source: str) -> None:
    """Word positions of table-like and OCR pages go into the page meta (`words`, version `words_v`)."""
    if lines and (source == "ocr" or tableish(lines)):
        w = words_meta(lines)
        if w:
            meta["words"], meta["words_v"] = w, 1


# ---------------------------------------------------------------- loaders
def _norm(items, w: float, h: float) -> list[tuple]:
    """OCR boxes in page pixels -> 0-1 page coordinates."""
    return [(it[0] / w, it[1] / h, it[2] / w, it[3] / h, it[4], it[5]) for it in items]


def _png(pix: fitz.Pixmap) -> bytes:
    return pix.tobytes("png")


def _image_ocr(pg, pix, words, i: int) -> tuple[list[Line] | None, dict]:
    """Image-coverage rule: a page that is mostly a placed image of a scanned document, with only a thin text layer
    (a stamp, a Bates number, a running header), is read by OCR. Text-layer words outside the image are kept exact."""
    from app.vision import profile as prof

    cover, rect = prof.image_cover(pg)
    meta: dict = {"image_cover": cover}
    if cover < prof.IMAGE_OCR_COVER or len(words) >= prof.IMAGE_OCR_WORDS:
        return None, meta
    meta["scan_like"] = prof.scan_like(_png(pix), rect)
    if not meta["scan_like"]:
        return None, meta  # a photo page: OCR would only read noise
    W, H = pg.rect.width, pg.rect.height
    hi = pg.get_pixmap(dpi=OCR_DPI)
    img = Image.frombytes("RGB" if hi.n >= 3 else "L", (hi.width, hi.height), hi.samples)
    sx, sy = hi.width / W, hi.height / H
    x0, y0, x1, y1 = rect or (0.0, 0.0, 1.0, 1.0)

    def inside(cx: float, cy: float) -> bool:
        return x0 <= cx <= x1 and y0 <= cy <= y1

    items = [it for it in ocr_items(img) if inside((it[0] + it[2]) / 2 / hi.width, (it[1] + it[3]) / 2 / hi.height)]
    kept = [(w[0] * sx, w[1] * sy, w[2] * sx, w[3] * sy, w[4], None) for w in words
            if not inside((w[0] + w[2]) / 2 / W, (w[1] + w[3]) / 2 / H)]
    meta["ocr"] = "image"
    meta["text_words_kept"] = len(kept)
    meta["_ocr_items"] = _norm(items + kept, hi.width, hi.height)  # for the figure finder; never stored
    return group_rows(items + kept, hi.width, hi.height, i), meta


def _figure_ocr(pg, words, figs, i: int) -> tuple[list[Line], int]:
    """Pictures of paper on a text page: their OCR rows join the page's text-layer words. Words printed on such a
    picture are dropped, as in _image_ocr, because the OCR reads what they say."""
    from app.vision import figures as fig

    W, H = pg.rect.width, pg.rect.height
    s = OCR_DPI / 72
    items = []
    for f in figs:
        items += f.ocr if f.ocr is not None else fig._ocr_clip(pg, f.bbox)
    kept = [(w[0] * s, w[1] * s, w[2] * s, w[3] * s, w[4], None) for w in words
            if not any(fig.inside((w[0] + w[2]) / 2 / W, (w[1] + w[3]) / 2 / H, f.bbox) for f in figs)]
    return group_rows(items + kept, W * s, H * s, i), len(kept)


def _figures(pg, png: bytes, words, i: int, lines: list[Line], source: str, meta: dict) -> tuple[list[Line], str]:
    """fig-v1 (vision/figures.py): the page's pictures, their kinds and captions, in meta["figures"]. A picture of
    paper on a text page is read by OCR into the page's lines (the page becomes an OCR page, so extraction also sends
    its image); photos are filed as photos of their own at ingest."""
    from app.vision import figures as fig

    W, H = pg.rect.width or 1.0, pg.rect.height or 1.0
    raw = meta.pop("_ocr_items", None)
    ocr_lines = [l for l in lines if l.conf is not None]
    figs = fig.find(pg, words, png, [(*l.bbox, l.text, l.conf) for l in ocr_lines] if ocr_lines else None, raw, meta)
    if not figs:
        return lines, source
    if source == "text":
        read = [f for f in figs if f.kind == "document" and f.words_inside <= fig.OCR_MAX_WORDS_INSIDE]
        if read:
            lines, kept = _figure_ocr(pg, words, read, i)
            source = "ocr"
            meta.update({"ocr": "figure", "text_words_kept": kept})
    items = fig.word_items(words, W, H, figs) if words else fig.line_items(lines, figs)
    fig.attach_captions(figs, items, lines, H / W)
    if any(f.within is not None for f in figs):
        from app.vision import scan_figures as sf

        sf.attach_captions(figs, sf.caption_items(pg, figs, words, raw), lines, H / W)
    meta["figures"] = [f.to_dict() for f in figs]
    meta["figures_version"] = fig.VERSION
    meta["_captions"] = (figs, items, H / W)  # for _headings_aside, once every page is read; never stored
    return lines, source


def _headings_aside(pages: list[Page]) -> None:
    """photo-v5 (26 Nov 2026): a row printed at the same place on 3 or more pages (a page heading or footer) is never a
    photo's caption or the text printed above it. On CLM-90009 the heading "Fire Report" was the caption of each photo
    printed under it. Captions are attached page by page (_figures); this sees every page, so it runs after them."""
    from app.vision import figures as fig

    held = [(p, p.meta.pop("_captions")) for p in pages if p.meta and "_captions" in p.meta]
    if not held:
        return
    rows = fig.running_rows([[(l.text, l.bbox) for l in p.lines] for p in pages])
    if not rows:
        return
    for p, (figs, items, aspect) in held:
        run = [l for l in p.lines if fig.is_running(l.text, l.bbox, rows)]
        if not run:
            continue
        p.meta["running_rows"] = [l.text for l in run]
        boxes = [(l.bbox[0] - 0.003, l.bbox[1] - 0.003, l.bbox[2] + 0.003, l.bbox[3] + 0.003) for l in run]
        keep = [it for it in items if not any(fig.inside((it[0] + it[2]) / 2, (it[1] + it[3]) / 2, b) for b in boxes)]
        if len(keep) == len(items):
            continue
        for f in figs:
            if f.kind == "photo" and f.within is None:
                f.caption, f.caption_lines, f.nearby = "", [], []
        fig.attach_captions(figs, keep, p.lines, aspect)
        p.meta["figures"] = [f.to_dict() for f in figs]


def load_pdf(path: Path, ocr: bool = True, force_ocr: bool = False) -> DocContent:
    doc = fitz.open(path)
    pages = []
    for i, pg in enumerate(doc, 1):
        pix = pg.get_pixmap(dpi=RENDER_DPI)
        png = _png(pix)
        # a word printed twice at the same spot (sketch exports, some headings) is one word (cite-v1, 30 Nov:
        # "Tub/Shower Tub/Shower"; 2,240 words on 145 of the real files' 2,040 pages, none of them an amount)
        words, reprints = drop_reprints(pg.get_text("words"))
        if len(words) >= MIN_TEXT_WORDS and not force_ocr:
            lines, meta = _image_ocr(pg, pix, words, i) if ocr else (None, {})
            source = "ocr" if lines is not None else "text"
            if lines is None:
                W, H = pg.rect.width, pg.rect.height
                lines = group_rows([(w[0], w[1], w[2], w[3], w[4], None) for w in words], W, H, i)
            if ocr and meta.get("image_cover"):
                lines, source = _figures(pg, png, words, i, lines, source, meta)
            keep_words(lines, meta, source)
            meta.pop("_ocr_items", None)
            if reprints:
                meta["reprints_dropped"] = reprints
            pages.append(Page(i, pix.width, pix.height, png, source, lines, meta=meta))
        elif ocr:
            from app.vision import profile as prof

            cover, rect = prof.image_cover(pg)
            meta = {"image_cover": cover}
            if cover >= prof.IMAGE_OCR_COVER:
                meta["scan_like"] = prof.scan_like(png, rect)
            hi = pg.get_pixmap(dpi=OCR_DPI)
            img = Image.frombytes("RGB" if hi.n >= 3 else "L", (hi.width, hi.height), hi.samples)
            items = ocr_items(img)
            lines = group_rows(items, hi.width, hi.height, i)
            if cover:
                meta["_ocr_items"] = _norm(items, hi.width, hi.height)
                lines, _ = _figures(pg, png, words, i, lines, "ocr", meta)
            keep_words(lines, meta, "ocr")
            pages.append(Page(i, pix.width, pix.height, png, "ocr", lines, meta=meta))
        else:
            pages.append(Page(i, pix.width, pix.height, png, "none", []))
    _headings_aside(pages)
    return DocContent("pdf", pages, path=Path(path))


def open_image(path_or_bytes) -> Image.Image:
    img = Image.open(path_or_bytes if not isinstance(path_or_bytes, bytes) else io.BytesIO(path_or_bytes))
    img = ImageOps.exif_transpose(img)
    return img.convert("RGB")


def load_image(path: Path, ocr: bool = False, max_side: int = 1600) -> DocContent:
    img = open_image(path)
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90)
    lines = group_rows(ocr_items(img), img.width, img.height, 1) if ocr else []
    meta: dict = {}
    keep_words(lines, meta, "ocr")
    return DocContent("image", [Page(1, img.width, img.height, buf.getvalue(), "ocr" if ocr else "none", lines, meta=meta)])


def load(path: Path, **kw) -> DocContent:
    return load_pdf(path, **kw) if path.suffix.lower() == ".pdf" else load_image(path, **kw)


def image_for_model(data: bytes, max_side: int = 1280, quality: int = 88) -> tuple[bytes, int, int]:
    """Downscale an image for a VLM call. Returns JPEG bytes and the size sent."""
    img = open_image(data)
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality)
    return buf.getvalue(), img.width, img.height
