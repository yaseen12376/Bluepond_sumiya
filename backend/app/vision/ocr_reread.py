"""A second OCR look at unsure numbers (ocr-reread-v1, A4, 14 Nov 2026).

Ingest keeps every RapidOCR text box of a scanned page with its recognition score (document.group_rows puts them on
`line._words`, keep_words stores them in the page meta as `words`, `[line index, x0, x1, text, score]`). A box that
carries digits and scores under THRESHOLD is where OCR misreads amounts, dates and ids. This module cuts each such box
out of the page again at 300 DPI (the page was read at 200), with a margin, and runs RapidOCR's recogniser alone on it
(no detection, so no new boxes). A reading is accepted when it scores clearly better and keeps the token's shape (the
same digit groups, give or take one character).

Nothing is replaced silently: `apply` is a separate step that writes accepted readings into the line text and the meta
words, and keeps every original reading in `meta["words_reread"]` (line id, x-range, old and new text and scores).
RapidOCR's recogniser is called through `recognize_txt`, which leaves the engine's det/cls/rec switches alone (calling
the engine with use_det=False would change them for every later page), under ingest's OCR lock.

API:
  unsure_words(page, threshold=THRESHOLD) -> [Word]
  reread_words(doc, page, words=None, dpi=300) -> [dict]   old and new reading per word, `accept` True/False
  apply(page, results) -> int                                accepted readings written, originals kept
  reread_page(doc, page, apply_changes=False) -> [dict]
  reread_doc(doc) -> int                                     ingest's pass: every scanned page of a PDF, applied

Measured on the degraded scans (seed/out/HARD, 26 files, 14 Nov 2026): 140 unsure digit words, 3 better readings (one
table cell fixed), 0 answer-key values newly found, 1.9 s in all. Cheap enough to run at ingest; the gain is small
because RapidOCR already reads 95% of the key's amounts, dates and ids on those scans.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass

import numpy as np
from PIL import Image

from app.vision import document
from app.vision.document import DocContent, Page

VERSION = "ocr-reread-v1"
THRESHOLD = 0.9
DPI = 300
MIN_GAIN = 0.03


@dataclass
class Word:
    line_index: int
    line_id: str
    x0: float
    x1: float
    text: str
    score: float
    bbox: list[float]  # the box cut again: the word's x-range, its line's y-range, padded


def _page_words(page: Page) -> list[tuple[int, float, float, str, float | None]]:
    words = (page.meta or {}).get("words")
    if words:
        return [(int(w[0]), float(w[1]), float(w[2]), str(w[3]), w[4]) for w in words]
    out = []
    for i, ln in enumerate(page.lines):
        for x0, x1, t, s in getattr(ln, "_words", None) or ():
            out.append((i, x0, x1, t, s))
    return out


def unsure_words(page: Page, threshold: float = THRESHOLD) -> list[Word]:
    out = []
    for li, x0, x1, t, s in _page_words(page):
        if s is None or s >= threshold or not re.search(r"\d", t) or li >= len(page.lines):
            continue
        ln = page.lines[li]
        h = ln.bbox[3] - ln.bbox[1]
        aspect = page.height / max(page.width, 1)
        pad_y = 0.3 * h
        pad_x = 0.6 * h * aspect  # about half a character on each side
        bbox = [max(0.0, x0 - pad_x), max(0.0, ln.bbox[1] - pad_y), min(1.0, x1 + pad_x), min(1.0, ln.bbox[3] + pad_y)]
        out.append(Word(li, ln.id, x0, x1, t, float(s), bbox))
    return out


def _is_pdf(doc: DocContent) -> bool:
    return bool(doc.path and str(doc.path).lower().endswith(".pdf"))


def _render(doc: DocContent, page: Page, bbox: list[float], dpi: int, pdf=None) -> np.ndarray:
    """The box as a 3-channel uint8 array: from the PDF at `dpi` (`pdf`: the file already open), else from the page
    image."""
    if _is_pdf(doc):
        import fitz

        own = pdf is None
        pdf = fitz.open(doc.path) if own else pdf
        try:
            pg = pdf[page.number - 1]
            r = pg.rect
            clip = fitz.Rect(r.x0 + bbox[0] * r.width, r.y0 + bbox[1] * r.height, r.x0 + bbox[2] * r.width,
                             r.y0 + bbox[3] * r.height)
            pix = pg.get_pixmap(dpi=dpi, clip=clip, colorspace=fitz.csGRAY)
            arr = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width)
        finally:
            if own:
                pdf.close()
    else:
        img = Image.open(io.BytesIO(page.image)).convert("L")
        W, H = img.size
        arr = np.asarray(img.crop((int(bbox[0] * W), int(bbox[1] * H), int(bbox[2] * W) + 1, int(bbox[3] * H) + 1)))
    return np.ascontiguousarray(np.stack([arr] * 3, axis=-1))


def _groups(t: str) -> list[str]:
    return re.findall(r"\d+", t)


def _shape_ok(old: str, new: str) -> bool:
    """The same token, read better: as many digit groups (one more or fewer when a separator was misread), and a
    length within two characters."""
    if not re.search(r"\d", new):
        return False
    if len(re.findall(r"[A-Za-z]", new)) > len(re.findall(r"[A-Za-z]", old)):
        return False  # a digit never becomes a letter ("85" read again as "B5" on the HARD fax set, 14 Nov)
    a, b = _groups(old), _groups(new)
    return abs(len(a) - len(b)) <= 1 and abs(len(old.strip()) - len(new.strip())) <= 2


def reread_words(doc: DocContent, page: Page, words: list[Word] | None = None, dpi: int = DPI) -> list[dict]:
    words = unsure_words(page) if words is None else words
    if not words:
        return []
    if _is_pdf(doc):
        import fitz

        with fitz.open(doc.path) as pdf:
            crops = [_render(doc, page, w.bbox, dpi, pdf) for w in words]
    else:
        crops = [_render(doc, page, w.bbox, dpi) for w in words]
    eng = document._ocr_engine()
    with document._ocr_lock:
        res = eng.recognize_txt(crops)
    txts = list(res.txts or [])
    scores = list(res.scores or [])
    out = []
    for i, w in enumerate(words):
        new = document.ocr_fix(str(txts[i]).strip()) if i < len(txts) else ""
        sc = float(scores[i]) if i < len(scores) else 0.0
        changed = new != w.text.strip()
        accept = bool(changed and new and sc >= w.score + MIN_GAIN and _shape_ok(w.text, new))
        out.append({"line": w.line_id, "line_index": w.line_index, "x0": w.x0, "x1": w.x1, "old": w.text,
                    "old_score": round(w.score, 3), "new": new, "new_score": round(sc, 3), "accept": accept, "dpi": dpi,
                    "version": VERSION})
    return out


def apply(page: Page, results: list[dict]) -> int:
    """Write accepted readings into the page: the word in its line's text, the meta words, the line's mean score.
    Every original is kept in meta["words_reread"]."""
    n = 0
    meta = page.meta if page.meta is not None else {}
    words = meta.get("words") or []
    for r in results:
        if not r.get("accept"):
            continue
        li = r["line_index"]
        if li >= len(page.lines):
            continue
        ln = page.lines[li]
        if r["old"] not in ln.text:
            continue
        ln.text = ln.text.replace(r["old"], r["new"], 1)
        for w in words:
            if int(w[0]) == li and abs(float(w[1]) - r["x0"]) < 1e-6 and w[3] == r["old"]:
                w[3], w[4] = r["new"], r["new_score"]
                break
        lw = getattr(ln, "_words", None)
        if lw:
            ln._words = [(x0, x1, r["new"], r["new_score"]) if (abs(x0 - r["x0"]) < 1e-6 and t == r["old"]) else (x0, x1, t, s)
                         for x0, x1, t, s in lw]
        sc = [w[4] for w in words if int(w[0]) == li and w[4] is not None]
        if sc:
            ln.conf = round(sum(sc) / len(sc), 3)
        meta.setdefault("words_reread", []).append({k: r[k] for k in ("line", "x0", "x1", "old", "old_score", "new",
                                                                        "new_score", "dpi", "version")})
        n += 1
    return n


def reread_page(doc: DocContent, page: Page, apply_changes: bool = False) -> list[dict]:
    res = reread_words(doc, page)
    if apply_changes and res:
        apply(page, res)
    return res


def reread_doc(doc: DocContent) -> int:
    """Ingest's pass (services/pipeline.py, and the evals that load documents as ingest does): every page of a PDF
    with scored OCR words, accepted readings applied. A photo is skipped: it was already read at its full size."""
    if doc.kind != "pdf":
        return 0
    n = 0
    for p in doc.pages:
        if (p.meta or {}).get("words"):
            res = reread_words(doc, p)
            n += apply(p, res) if res else 0
    return n
