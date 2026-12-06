"""Photos printed on scanned sheets (plan step 3a, scan-v1, 19 Nov 2026).

fig-v1 (figures.py) finds a page's pictures from the PDF's own image placements. A scanned page is a single
placement, the whole sheet, and OCR reads it as a document, so the photos printed on a scanned photo sheet were never
filed or checked against the text that describes them. A layout model now looks inside such a sheet:
- the model is PP-DocLayoutV3 (PaddlePaddle, Apache-2.0), run as ONNX on the CPU through rapid-layout. Its weights
  are fetched once (scripts/fetch_layout_model.py, SHA-256 checked); without them nothing changes;
- it looks at a placement covering 30% of the page or more that OCR calls a document, or a photo with words on it (a
  sheet with only a few short captions), and only when the sheet has picture-like areas outside its OCR text: a quick
  pixel test, so a scanned page of plain text costs nothing;
- a region the model labels "image" becomes a photo when it passes fig-v1's size rule and OCR reads fewer than 25
  confident words on it (a photographed page inside a scan stays text). Charts, logos, seals and tables are not photos.
  A "photo" placement that turns out to hold several pictures, or one picture with text around it, is a sheet: it
  becomes a document, so its captions are read into the page;
- captions come from the sheet's OCR text by fig-v1's rules (below or above the photo, "Photo N" rows decide), or else
  from the block of text right of the photo when that block lies within the photo's height: the photo sheet of
  estimating software (photo left; number, title, date, taker and description right).
Each photo keeps its parent sheet (`within`), how it was found (`found_by` "layout") and the model's score.
"""
from __future__ import annotations

import os
import re
import threading
import time
from pathlib import Path

import fitz
import numpy as np
from PIL import Image

from app.config import settings
from app.vision import figures as fig

VERSION = "scan-v1"
MODEL = Path(os.environ.get("LAYOUT_MODEL") or settings.data_dir / "models" / "pp_doclayoutv3" / "pp_doc_layoutv3.onnx")
SHA256 = "250dbad1dfb9e4983fab75e1bf5085cd56ec3f41d5c7d0f8623ec74856e7aa67"
URL = "https://www.modelscope.cn/models/RapidAI/RapidLayout/resolve/v1.2.0/onnx/pp_doc_layout/pp_doc_layoutv3.onnx"
THREADS = int(os.environ.get("LAYOUT_THREADS", "4"))
ENABLED: bool | None = None  # a test may force it; None: SCAN_FIGURES, read at call time (modules-v1: Admin > Modules)
MODEL_CONF = 0.4  # rapid-layout's box threshold; photos need PHOTO_CONF
PHOTO_CONF = 0.5
MIN_COVER = fig.SHEET_COVER  # a placement this big (share of the page) can be a sheet of several pictures
SHEET_PHOTO_WORDS = fig.PAPER_OCR_WORDS  # a "photo" placement with this many OCR words may be a sheet with captions
ONE_PHOTO_SHARE = 0.7  # one picture covering less of the placement than this, with text around it: a sheet
DETECT_DPI = 110  # the model works at 800 x 800; a letter page at 110 dpi is 935 x 1210 px
PICTURE_SHARE = 0.02  # picture-like blocks (share of the sheet) it takes to run the model
PICTURE_MEAN = 200  # a block darker than paper (0-255) outside the OCR text
PHOTO_LABELS = {"image"}
INNER = 0.8  # a picture with this share of it inside a larger one is part of it
RIGHT_GAP = 0.08  # page widths between a photo's right edge and the text beside it
RIGHT_ROWS = 8
SKEW_SLACK = 0.02  # page heights a caption box may reach over its photo on a skewed scan (19 Nov: 0.008-0.009 at 1.6 deg)
_lock = threading.Lock()
_engine = None


def available() -> bool:
    on = ENABLED if ENABLED is not None else os.environ.get("SCAN_FIGURES", "on").strip().lower() in ("on", "1", "true")
    return on and MODEL.is_file()


def _layout():
    global _engine
    if _engine is None:
        from rapid_layout import RapidLayout

        _engine = RapidLayout(model_type="pp_doc_layoutv3", model_dir_or_path=str(MODEL), conf_thresh=MODEL_CONF,
                              engine_cfg={"intra_op_num_threads": THREADS})
    return _engine


def detect(img: Image.Image) -> list[tuple[fig.Box, str, float]]:
    """The layout regions of a sheet: (box 0-1 of the image, label, score)."""
    W, H = img.size
    with _lock:
        out = _layout()(img.convert("RGB"))
    res = []
    for b, label, sc in zip(out.boxes if out.boxes is not None else [], out.class_names or [], out.scores or []):
        x0, y0, x1, y1 = (float(v) for v in list(b)[:4])
        res.append(((max(0.0, x0 / W), max(0.0, y0 / H), min(1.0, x1 / W), min(1.0, y1 / H)), str(label), float(sc)))
    return res


def picture_share(img: Image.Image, text: list[fig.Box]) -> float:
    """The share of a sheet in 8 px blocks (of a 320 px copy) darker than paper, outside its OCR text (0-1 boxes of
    the sheet). A photo is mostly mid-tones; paper is light, and its ink sits inside the OCR boxes."""
    g = img.convert("L")
    g.thumbnail((320, 320))
    a = np.asarray(g, dtype=np.float32)
    b = 8
    hh, ww = a.shape[0] // b, a.shape[1] // b
    if not hh or not ww:
        return 0.0
    mean = a[:hh * b, :ww * b].reshape(hh, b, ww, b).mean(axis=(1, 3))
    mask = np.zeros((hh, ww), dtype=bool)
    for x0, y0, x1, y1 in text:  # each OCR box, one block wider all round
        mask[max(0, int(y0 * hh) - 1): int(np.ceil(y1 * hh)) + 1, max(0, int(x0 * ww) - 1): int(np.ceil(x1 * ww)) + 1] = True
    return float(((mean < PICTURE_MEAN) & ~mask).sum()) / (hh * ww)


def _center_in(it, r) -> bool:
    return fig.inside((it[0] + it[2]) / 2, (it[1] + it[3]) / 2, r)


def photos_in(pg, box: fig.Box, items: list[tuple]) -> tuple[list[tuple[fig.Box, float, int]], dict]:
    """The photos printed inside a sheet (box: the sheet on the page, 0-1): (box on the page, score, OCR words on it),
    and what was done (for the page meta). items: the page's OCR items, 0-1 page coordinates."""
    W, H = pg.rect.width or 1.0, pg.rect.height or 1.0
    bw, bh = (box[2] - box[0]) or 1.0, (box[3] - box[1]) or 1.0
    clip = fitz.Rect(box[0] * W, box[1] * H, box[2] * W, box[3] * H)
    pix = pg.get_pixmap(dpi=DETECT_DPI, clip=clip, alpha=False)
    img = Image.frombytes("RGB" if pix.n >= 3 else "L", (pix.width, pix.height), pix.samples).convert("RGB")
    own = [it for it in items if _center_in(it, box)]
    text = [((it[0] - box[0]) / bw, (it[1] - box[1]) / bh, (it[2] - box[0]) / bw, (it[3] - box[1]) / bh) for it in own]
    share = picture_share(img, text)
    info: dict = {"picture_share": round(share, 3)}
    if share < PICTURE_SHARE:
        return [], {**info, "ran": False}
    t0 = time.perf_counter()
    regions = detect(img)
    info.update({"ran": True, "seconds": round(time.perf_counter() - t0, 2)})
    labels: dict[str, int] = {}
    for _, label, _ in regions:
        labels[label] = labels.get(label, 0) + 1
    info["regions"] = labels
    cands = []
    for r, label, sc in regions:
        if label not in PHOTO_LABELS or sc < PHOTO_CONF:
            continue
        pr = (box[0] + r[0] * bw, box[1] + r[1] * bh, box[0] + r[2] * bw, box[1] + r[3] * bh)
        if fig._area(pr) < fig.MIN_AREA or min((pr[2] - pr[0]) * W, (pr[3] - pr[1]) * H) < fig.MIN_SIDE_PT:
            continue
        words = fig._confident_words([it for it in own if _center_in(it, pr)])
        if words >= fig.DOC_OCR_WORDS:
            continue  # a photographed page inside the scan: its text is read, not checked
        cands.append((pr, sc, words))
    cands.sort(key=lambda c: -fig._area(c[0]))
    out: list[tuple[fig.Box, float, int]] = []
    for c in cands:  # a picture inside a larger one is part of it
        if not any(fig._inter(o[0], c[0]) >= INNER * fig._area(c[0]) for o in out):
            out.append(c)
    order = fig._reading_order([c[0] for c in out])
    out.sort(key=lambda c: order.index(c[0]))
    return out, info


def split(pg, figs: list[fig.Figure], items: list[tuple]) -> dict | None:
    """Add the photos printed inside each large sheet of the page to `figs` (kind "photo", `within` its sheet's k).
    A "photo" placement holding several pictures, or one picture with text around it, becomes a document. Returns
    what was done for the page meta (None when no figure was big enough to look at)."""
    if not available():
        return None
    looked, found = [], []
    for f in list(figs):
        if f.within is not None or fig._area(f.bbox) < MIN_COVER:
            continue
        if f.kind == "photo" and (f.ocr_words or 0) < SHEET_PHOTO_WORDS:
            continue  # a picture filling the page, nothing written on it
        photos, info = photos_in(pg, f.bbox, items)
        looked.append({"k": f.k, **info})
        if f.kind == "photo":
            sheet = len(photos) >= 2 or (len(photos) == 1 and fig._area(photos[0][0]) < ONE_PHOTO_SHARE * fig._area(f.bbox))
            if not sheet:
                continue
            f.kind = "document"
        for b, sc, words in photos:
            found.append(fig.Figure(0, b, "photo", words_inside=0, ocr_words=words, within=f.k, found_by="layout",
                                    score=round(sc, 3)))
        f.holds = len(photos)
    for n, p in enumerate(found, len(figs) + 1):
        p.k = n
    figs += found
    return {"version": VERSION, "sheets": looked, "photos": len(found)} if looked else None


def caption_items(pg, figs: list[fig.Figure], words, raw: list[tuple] | None) -> list[tuple]:
    """The text the photos of a sheet are captioned from (0-1, (x0, y0, x1, y1, text)): the page's OCR items when it
    was read by OCR, else its text-layer words plus the OCR read of each sheet. Nothing printed on a photo."""
    W, H = pg.rect.width or 1.0, pg.rect.height or 1.0
    if raw is not None:
        its = [it[:5] for it in raw]
    else:
        s = fig.OCR_DPI / 72
        its = [(w[0] / W, w[1] / H, w[2] / W, w[3] / H, w[4]) for w in words or []]
        for f in figs:
            if f.holds and f.ocr is not None:
                its += [(it[0] / (W * s), it[1] / (H * s), it[2] / (W * s), it[3] / (H * s), it[4]) for it in f.ocr]
    photos = [f.bbox for f in figs if f.kind == "photo"]
    return [it for it in its if str(it[4]).strip() and not any(_center_in(it, b) for b in photos)]


def _right(f: fig.Figure, items, used: set[int], others: list[fig.Figure], aspect: float) -> list[list[int]]:
    """The block of text right of a photo: rows that start within RIGHT_GAP of its right edge and inside its height,
    each grown rightwards across word gaps. Text that runs on below the photo is body text beside it, not a caption."""
    x0, y0, x1, y1 = f.bbox
    band = [j for j, it in enumerate(items) if j not in used and x1 - 0.005 <= it[0] <= x1 + RIGHT_GAP]
    within = [j for j in band if y0 - 0.005 <= (items[j][1] + items[j][3]) / 2 <= y1 + 0.005]
    if not within:
        return []
    below_photo = [o for o in others if o is not f and o.bbox[1] >= y1 - 0.005 and o.bbox[0] < x1 and o.bbox[2] > x0]
    nxt = min((o.bbox[1] for o in below_photo), default=1.0)
    if any(y1 + 0.005 < (items[j][1] + items[j][3]) / 2 < min(y1 + 0.03, nxt - 0.005) for j in band if j not in within):
        return []
    rows = []
    for row in fig._rows(within, items)[:RIGHT_ROWS]:
        top, bot = fig._top(items, row), fig._bottom(items, row)
        line = [j for j, it in enumerate(items) if j not in used and it[0] >= x1 - 0.005
                and min(bot, it[3]) - max(top, it[1]) > 0.5 * min(bot - top, it[3] - it[1])]
        rows.append(fig._run(items, sorted(set(line) | set(row)), row, aspect))
    return rows


NUMBER_RX = re.compile(r"^\s*(#|no\.?\s*)?(p|ph)?-?\s*\d{1,3}\b", re.I)  # "1 Front elevation", "P-03 ...", "#4"


def _caption_like(items, rows: list[list[int]]) -> bool:
    t = fig._text(items, rows[:1])
    return bool(fig.CAPTION_RX.match(t) or NUMBER_RX.match(t))


def attach_captions(figs: list[fig.Figure], items, lines, aspect: float = 1.0) -> None:
    """Captions for the photos found inside sheets. The page's layout is the side (below, above or right) where the
    most photos have a caption that reads like one ("Photo 3", "P-03", "3 Front elevation"), then the most that have
    any; each photo takes that side first, then the others. Rows one photo took are not another's."""
    nested = [f for f in figs if f.within is not None and f.kind == "photo"]
    if not nested:
        return

    def side(f: fig.Figure, s: str, used: set[int]) -> list[list[int]]:
        if s == "right":
            return _right(f, items, used, nested, aspect)
        return fig._side(f, items, used, s == "below", aspect, slack=SKEW_SLACK, by_middle=True)

    def score(s: str) -> tuple[int, int]:
        found = [side(f, s, set()) for f in nested]
        return sum(1 for r in found if r and _caption_like(items, r)), sum(1 for r in found if r)

    order = sorted(("below", "above", "right"), key=lambda s: score(s), reverse=True)  # stable: below wins ties
    used: set[int] = set()
    for f in nested:
        for s in order:
            rows = side(f, s, used)
            if rows:
                idx = [j for row in rows for j in row]
                used |= set(idx)
                f.caption = fig._text(items, rows)[:300]
                f.caption_lines = fig._line_ids(items, idx, lines)
                f.caption_side = s
                break
    for f in nested:
        y0 = f.bbox[1]
        band = [j for j, it in enumerate(items) if j not in used and y0 - fig.NEARBY_GAP <= it[3] <= y0 + 0.004]
        f.nearby = [fig._text(items, [run])[:160] for run, _ in fig._band_runs(f, items, band, aspect)[-2:]]
