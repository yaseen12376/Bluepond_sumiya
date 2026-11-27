"""Targeted re-read of one disputed value (reread-v1, A4, 14 Nov 2026).

Whole pages go to the model at 1,280 px, where a 9-point digit is about 12 px tall; a misread 3/8 or 5/6 there is a
resolution problem more than a reading one. When the signals dispute a value (vision/confidence.py: the second
reader prints something else, a check fails, grounding failed, or OCR is unsure of the characters), only the region
the value was cited from is rendered again at 300 DPI, with the label beside it, and qwen3.5:4b (the fast vision
model, `MODEL_REREAD`) reads that one value from the crop. The answer is a new signal for the field (re-read agrees /
disagrees); it never replaces the extracted value. The crop is small, so the call is short: about 300-600 image
tokens in, at most 200 out.

API:
  wanted(sig) -> bool                          should this field be re-read (one value, not narrative, has a region)
  plan(sigs, limit=MAX_PER_DOC) -> [field]     the fields of one document to re-read, most doubtful first
  region(doc, sig, field) -> (page, bbox) | None   the cited lines, the second reader's lines and the label, padded
  crop(doc, page, bbox, dpi=300) -> PNG bytes  from the PDF (or the page image of a photo)
  reread_field(doc, doc_type, name, field, sig) -> dict   one structured call; the result carries its source_refs and
                                               model metadata, to be stored with the field's AI output

27 Nov: the answer is compared by kv.relation (agree / partial / disagree), and a returned value counts even when the
model marks the crop not legible. Whether a disagreement is a slip on a digital page is decided with the page's text
(confidence.field_signals), and the review shows that verdict, not this status.
"""
from __future__ import annotations

import io
import os
import time

import fitz
from PIL import Image

from app.config import settings
from app.vision import grounding as g
from app.vision.document import DocContent
from app.vision.schemas import FIELDS

VERSION = "reread-v1"
MODEL = os.environ.get("MODEL_REREAD", settings.model_fast)
DPI = 300
NUM_PREDICT = 200
MAX_PER_DOC = 6
MAX_CROP_H = 0.30  # of the page height: a taller region is not one value
PAD_X, PAD_Y = 0.02, 0.012

SYSTEM = ("You read one value from a small crop of a scanned or photographed insurance document. Copy the value "
          "exactly as it is printed, character by character; do not correct, reformat or complete it. If the value is "
          "not printed in the crop, or you cannot read it, answer an empty value and legible false.")
SCHEMA = {"type": "object", "properties": {"value": {"type": "string"}, "label": {"type": "string"},
                                           "legible": {"type": "boolean"}},
          "required": ["value", "label", "legible"]}


def wanted(sig: dict) -> bool:
    """A disputed value with a place to look: the second reader disagrees, a check or another document disagrees,
    the value is not grounded on its cited line, or OCR is unsure of its characters."""
    if sig.get("narrative") or not sig.get("has_region") or sig.get("value") in (None, ""):
        return False
    if sig.get("kv_disagree") or sig.get("check_bad") or sig.get("xdoc_disagree") or sig.get("format_bad"):
        return True
    if not (sig.get("ground_verified") or sig.get("ground_relocated")):
        return True
    return bool(sig.get("ocr") and sig.get("ocr_min") is not None and sig["ocr_min"] < 0.9)


def _priority(sig: dict) -> tuple:
    return (-(2 * float(sig.get("kv_disagree") or 0) + float(sig.get("check_bad") or 0) + float(sig.get("xdoc_disagree") or 0)
              + float(not sig.get("ground_verified"))), sig.get("ocr_min") if sig.get("ocr_min") is not None else 1.0)


def plan(sigs: dict[str, dict], limit: int = MAX_PER_DOC) -> list[str]:
    names = [n for n, s in sigs.items() if wanted(s)]
    return sorted(names, key=lambda n: _priority(sigs[n]))[:limit]


def region(doc: DocContent, sig: dict, f: dict) -> tuple[int, list[float]] | None:
    """The box to read: the model's evidence lines and, on the same page, the second reader's label and value lines,
    padded; a region taller than MAX_CROP_H of the page is cut to the lines nearest the value."""
    lmap = doc.line_map()
    chk = f.get("check") or {}
    ids = [i for i in (chk.get("lines") or f.get("model_lines") or []) if i in lmap]
    lines = [lmap[i] for i in ids]
    page = lines[0].page if lines else sig.get("kv_page")
    if page is None:
        return None
    more = [lmap[i] for i in (sig.get("kv_lines") or []) if i in lmap and lmap[i].page == page]
    boxes = [ln.bbox for ln in lines if ln.page == page] + [ln.bbox for ln in more]
    if not boxes and sig.get("kv_bbox"):
        boxes = [sig["kv_bbox"]]
    if not boxes:
        return None
    if max(b[3] for b in boxes) - min(b[1] for b in boxes) > MAX_CROP_H:  # evidence lines far apart: keep the first
        boxes = boxes[:1]
    x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
    return page, [max(0.0, x0 - PAD_X), max(0.0, y0 - PAD_Y), min(1.0, x1 + PAD_X), min(1.0, y1 + PAD_Y)]


def crop(doc: DocContent, page: int, bbox: list[float], dpi: int = DPI) -> bytes:
    """PNG of the box: rendered from the PDF at `dpi`, or cut from the page image (photos: their own resolution)."""
    if doc.path and str(doc.path).lower().endswith(".pdf"):
        with fitz.open(doc.path) as pdf:
            pg = pdf[page - 1]
            r = pg.rect
            clip = fitz.Rect(r.x0 + bbox[0] * r.width, r.y0 + bbox[1] * r.height, r.x0 + bbox[2] * r.width,
                             r.y0 + bbox[3] * r.height)
            return pg.get_pixmap(dpi=dpi, clip=clip).tobytes("png")
    p = next(p for p in doc.pages if p.number == page)
    img = Image.open(io.BytesIO(p.image)).convert("RGB")
    W, H = img.size
    out = img.crop((int(bbox[0] * W), int(bbox[1] * H), int(bbox[2] * W) + 1, int(bbox[3] * H) + 1))
    buf = io.BytesIO()
    out.save(buf, "PNG")
    return buf.getvalue()


def _describe(doc_type: str, name: str) -> str:
    return next((d for n, d in FIELDS.get(doc_type, []) if n == name), name.replace("_", " "))


def reread_field(doc: DocContent, doc_type: str, name: str, f: dict, sig: dict, *, model: str | None = None,
                 provider=None) -> dict:
    """Read one value again from its region at 300 DPI. Returns the answer with its region (source_refs), the call
    metadata and how it compares with the extracted value and the second reader's."""
    from app.vision import kv as kvmod
    from app.vision.providers.ollama import compact
    from app.vision.providers.ollama import provider as default_provider

    prov = provider or default_provider
    mdl = model or MODEL
    reg = region(doc, sig, f)
    if reg is None:
        return {"status": "no_region", "value": None, "version": VERSION}
    page, bbox = reg
    png = crop(doc, page, bbox)
    label = sig.get("kv_label")
    hint = f" Its printed label is probably “{label}”." if label else ""
    prompt = (f"Document type: {doc_type.replace('_', ' ')}. Field: {_describe(doc_type, name)}.{hint} "
              f"Return the value printed for this field in the crop, exactly as printed, and the label printed beside it.")
    t0 = time.time()
    data, meta = prov.chat_json(model=mdl, system=SYSTEM, prompt=prompt, schema=SCHEMA, images=[png], task="reread",
                                num_predict=NUM_PREDICT)
    raw = str((data or {}).get("value") or "").strip()
    kind = g.kind_of(name)
    value = g.canonical(raw, kind, {"status": "verified"}, name) if raw else ""  # money as digits, like extraction
    if kind == "date" and raw:
        d = g.parse_date(raw)
        value = d.isoformat() if d else raw
    legible = bool((data or {}).get("legible", bool(raw)))
    model_value = f.get("value")
    # a value it returns is compared even when the model calls the crop "not legible": on the first real claim 48 of 80
    # re-reads said that and still copied the value exactly (the flag is kept, the value decides)
    rel = kvmod.relation(model_value, value, kind, name) if raw else None
    if not raw:
        status, agrees = "unreadable", None
    elif rel == "agree":
        status, agrees = "agree", "model"
    elif rel == "partial":
        status, agrees = "partial", None
    else:
        status = "disagree"
        agrees = "kv" if sig.get("kv_value") not in (None, "") and kvmod._same(sig["kv_value"], value, kind, name) else None
    return {"version": VERSION, "field": name, "value": value, "raw": raw, "label": (data or {}).get("label"),
            "legible": legible, "status": status, "agrees_with": agrees,
            "source_refs": [{"page": page, "bbox": [round(x, 4) for x in bbox], "dpi": DPI,
                             "lines": list(dict.fromkeys(((f.get("check") or {}).get("lines") or []) + (sig.get("kv_lines") or [])))}],
            "model": mdl, "prompt_version": VERSION, "meta": compact(meta), "latency_s": round(time.time() - t0, 2),
            "crop_px": _size(png)}


def _size(png: bytes) -> list[int]:
    try:
        with Image.open(io.BytesIO(png)) as im:
            return list(im.size)
    except Exception:  # noqa: BLE001
        return []
