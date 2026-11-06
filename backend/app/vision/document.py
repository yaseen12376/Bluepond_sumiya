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
from dataclasses import dataclass, field
from pathlib import Path

import fitz
import numpy as np
from PIL import Image, ImageOps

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
    image: bytes  # PNG at RENDER_DPI (or the oriented photo as JPEG)
    source: str  # "text" | "ocr" | "none"
    lines: list[Line] = field(default_factory=list)


@dataclass
class DocContent:
    kind: str  # "pdf" | "image"
    pages: list[Page]

    @property
    def lines(self) -> list[Line]:
        return [l for p in self.pages for l in p.lines]

    def line_map(self) -> dict[str, Line]:
        return {l.id: l for l in self.lines}

    def text(self, pages: list[int] | None = None, max_chars: int | None = None) -> str:
        out, n = [], 0
        for p in self.pages:
            if pages and p.number not in pages:
                continue
            for l in p.lines:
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
def group_rows(items, w: float, h: float, page: int, start: int = 1) -> list[Line]:
    """items: (x0,y0,x1,y1,text,score|None) in absolute coords -> visual rows."""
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
    lines = []
    for n, row in enumerate(sorted(rows, key=lambda r: r["y0"]), start):
        its = sorted(row["items"], key=lambda b: b[0])
        parts, prev = [], None
        for it in its:
            if prev is not None:
                cw = max((prev[2] - prev[0]) / max(len(prev[4]), 1), 1e-6)
                parts.append(" | " if (it[0] - prev[2]) > 1.6 * cw else " ")
            parts.append(it[4].strip())
            prev = it
        x0, y0 = min(i[0] for i in its), min(i[1] for i in its)
        x1, y1 = max(i[2] for i in its), max(i[3] for i in its)
        scores = [i[5] for i in its if i[5] is not None]
        lines.append(Line(f"p{page}:L{n}", page, "".join(parts), (x0 / w, y0 / h, x1 / w, y1 / h),
                          round(sum(scores) / len(scores), 3) if scores else None))
    return lines


# ---------------------------------------------------------------- loaders
def _png(pix: fitz.Pixmap) -> bytes:
    return pix.tobytes("png")


def load_pdf(path: Path, ocr: bool = True, force_ocr: bool = False) -> DocContent:
    doc = fitz.open(path)
    pages = []
    for i, pg in enumerate(doc, 1):
        pix = pg.get_pixmap(dpi=RENDER_DPI)
        words = pg.get_text("words")
        if len(words) >= MIN_TEXT_WORDS and not force_ocr:
            W, H = pg.rect.width, pg.rect.height
            lines = group_rows([(w[0], w[1], w[2], w[3], w[4], None) for w in words], W, H, i)
            pages.append(Page(i, pix.width, pix.height, _png(pix), "text", lines))
        elif ocr:
            hi = pg.get_pixmap(dpi=OCR_DPI)
            img = Image.frombytes("RGB" if hi.n >= 3 else "L", (hi.width, hi.height), hi.samples)
            lines = group_rows(ocr_items(img), hi.width, hi.height, i)
            pages.append(Page(i, pix.width, pix.height, _png(pix), "ocr", lines))
        else:
            pages.append(Page(i, pix.width, pix.height, _png(pix), "none", []))
    return DocContent("pdf", pages)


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
    return DocContent("image", [Page(1, img.width, img.height, buf.getvalue(), "ocr" if ocr else "none", lines)])


def load(path: Path, **kw) -> DocContent:
    return load_pdf(path, **kw) if path.suffix.lower() == ".pdf" else load_image(path, **kw)


def image_for_model(data: bytes, max_side: int = 1280, quality: int = 88) -> tuple[bytes, int, int]:
    """Downscale an image for a VLM call. Returns JPEG bytes and the size sent."""
    img = open_image(data)
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality)
    return buf.getvalue(), img.width, img.height
