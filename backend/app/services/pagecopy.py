"""Pictures of pages already in the file (context-v1, part C; user's choice 6 Dec: "Treat as a copy of that page").

A claim file often holds a screenshot or photo of a page of one of its own PDFs (CLM-90010: 1.jpg, 15.jpg and 18.png
are pages 1, 15 and 18 of the dry-out estimate). Read on its own, such a picture becomes a second estimate or a damage
photo. Here each uploaded picture is compared with every page render of the claim's PDFs, CPU only, no model:

1. coarse: a 64x82 thumbnail of the picture's printed area against every page's (normalised cross-correlation);
2. fine: the 6 likeliest pages are aligned to the picture (affine ECC, 120 px then 240 px wide);
3. look-alike check: aligned at 480 px, the page is cut into 12x16 tiles; a tile where either side is printed must
   agree (correlation >= 0.5, and both sides printed). A true copy agrees everywhere; a look-alike page (the same floor
   plan printed in two PDFs, the same layout with other numbers) disagrees where its labels, dates or numbers differ.

A picture is a copy when exactly one PDF has a page that passes; pages of that PDF that pass as well (twin sketch
pages) are kept in `same_as`. Pages of two different PDFs passing = no link (it cannot say which). The result is
stored on the picture as meta["page_copy"]; a reviewer can say "Not a copy" (kept as `dismissed`, never deleted).
With the PAGE_COPY switch on, a copy stops counting as a document of its own (Document.active, evidence.photos_of).
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache

import cv2
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.models import Document

VERSION = "pagecopy-v1"
STD_W = 300  # the printed-area box is found at this width on both sides, so faint lines vanish alike
KEEP_W = 480  # cached crops are kept at most this wide
THUMB = (64, 82)
TOP_K = 6
GRID = (12, 16)
INK = 0.04  # tile standard deviation (0-1 grey) above which a tile counts as printed
TILE_AGREE = 0.5
# fitted on the dev split (CLM-90010's 3 pictures, 16 of its pages x 5 transforms, 80 other-PDF and 30 photo
# negatives), frozen 6 Dec before the held-out run (data/eval/context_v1/pagecopy_dev_fit.json). On dev every true page
# had ECC >= 0.859, 0 disagreeing tiles and >= 27 printed tiles; the closest look-alike of another page had 1 in 61.
MIN_CC = 0.80
MIN_INK_TILES = 20
MAX_BAD = 0.008
INACTIVE = ("retired", "failed", "duplicate")


def on() -> bool:
    return os.environ.get("PAGE_COPY", "off").strip().lower() in ("on", "1", "true", "yes")


def link_of(d: Document) -> dict | None:
    """The page this picture copies, if found and not dismissed by a reviewer (whatever the switch says)."""
    pc = (d.meta or {}).get("page_copy") or {}
    return pc if pc.get("of") and not pc.get("dismissed") else None


def is_copy(d: Document) -> bool:
    """A copy that no longer counts as a document of its own: the switch is on and the link stands."""
    return d.copies_a_page


# ---------------------------------------------------------------- image work

def _read(rel: str) -> np.ndarray | None:
    from app.services import storage
    try:
        p = storage.abs_path(rel)
        return cv2.imdecode(np.fromfile(str(p), dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    except Exception:  # a missing or unreadable render is no match, never an error in a rules run
        return None


def _box(g: np.ndarray) -> tuple[int, int, int, int] | None:
    """The printed area (y0, y1, x0, x1): ink blobs of at least 0.2% of the page, found at STD_W wide so a picture and
    a page render agree on it whatever their resolution. Specks (a 4-pixel mark at a page edge) are left out."""
    h, w = g.shape
    s = STD_W / w
    small = cv2.resize(g, (STD_W, max(1, int(round(h * s)))), interpolation=cv2.INTER_AREA)
    m = (small < 200).astype(np.uint8)
    hh, ww = m.shape
    k = max(3, int(round(ww * 0.02)))
    n, _, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(m, np.ones((k, k), np.uint8)), 8)
    keep = [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] >= 0.002 * hh * ww]
    if not keep:
        return None
    pad = k // 2
    x0 = min(st[i, 0] for i in keep) + pad
    y0 = min(st[i, 1] for i in keep) + pad
    x1 = max(st[i, 0] + st[i, 2] for i in keep) - pad
    y1 = max(st[i, 1] + st[i, 3] for i in keep) - pad
    if x1 - x0 < 8 or y1 - y0 < 8:
        return None
    return (max(0, int(y0 / s)), min(h, int(y1 / s)), max(0, int(x0 / s)), min(w, int(x1 / s)))


@dataclass
class Shot:
    crop: np.ndarray  # the printed area, grey, at most KEEP_W wide
    vec: np.ndarray  # zero-mean unit-norm thumbnail


def shot(g: np.ndarray | None) -> Shot | None:
    if g is None or g.size == 0:
        return None
    b = _box(g)
    if b is None:
        return None
    y0, y1, x0, x1 = b
    c = g[y0:y1, x0:x1]
    if c.shape[1] > KEEP_W:
        c = cv2.resize(c, (KEEP_W, max(1, int(round(c.shape[0] * KEEP_W / c.shape[1])))), interpolation=cv2.INTER_AREA)
    t = cv2.GaussianBlur(cv2.resize(c, THUMB, interpolation=cv2.INTER_AREA).astype(np.float32), (0, 0), 1.0)
    t -= t.mean()
    n = float(np.linalg.norm(t))
    return Shot(c, t / n if n else t)


@lru_cache(maxsize=512)
def page_shot(image_path: str) -> Shot | None:
    """Page renders do not change once made, so their crops are kept in memory between rules runs."""
    return shot(_read(image_path))


def _prep(c: np.ndarray, w: int, h: int, blur: float) -> np.ndarray:
    t = cv2.resize(c, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
    return cv2.GaussianBlur(t, (0, 0), blur) if blur else t


_CRIT = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 80, 1e-5)


def align(pic: np.ndarray, page: np.ndarray) -> tuple[float, np.ndarray | None]:
    """Affine ECC of the picture onto the page, 120 px then 240 px wide. Returns (correlation, warp in 240-px units)."""
    warp = np.eye(2, 3, dtype=np.float32)
    cc, prev = -1.0, None
    for w, blur in ((120, 2.0), (240, 1.0)):
        h = max(8, int(round(w * page.shape[0] / page.shape[1])))
        a, b = _prep(page, w, h, blur), _prep(pic, w, h, blur)
        if prev:
            warp[:, 2] *= w / prev
        try:
            cc, warp = cv2.findTransformECC(a, b, warp, cv2.MOTION_AFFINE, _CRIT, None, 5)
        except cv2.error:
            return -1.0, None
        prev = w
    return float(cc), warp


def tiles(pic: np.ndarray, page: np.ndarray, warp: np.ndarray, w2: int = 480) -> tuple[int, int]:
    """(printed tiles, disagreeing tiles) with the picture aligned onto the page at w2 px wide."""
    h2 = max(16, int(round(w2 * page.shape[0] / page.shape[1])))
    a, b = _prep(page, w2, h2, 1.0), _prep(pic, w2, h2, 1.0)
    m = warp.copy()
    m[:, 2] *= w2 / 240
    flags = cv2.INTER_LINEAR + cv2.WARP_INVERSE_MAP
    bw = cv2.warpAffine(b, m, (w2, h2), flags=flags, borderValue=1.0)
    valid = cv2.warpAffine(np.ones_like(b), m, (w2, h2), flags=flags, borderValue=0.0)
    gx, gy = GRID
    th, tw = h2 // gy, w2 // gx
    n_ink = n_bad = 0
    for r in range(gy):
        for c in range(gx):
            sl = (slice(r * th, (r + 1) * th), slice(c * tw, (c + 1) * tw))
            if valid[sl].mean() < 0.9:
                continue
            ta, tb = a[sl], bw[sl]
            sa, sb = float(ta.std()), float(tb.std())
            if sa < INK and sb < INK:
                continue
            n_ink += 1
            if min(sa, sb) < INK / 2:  # printed on one side only: a label or number the other lacks
                n_bad += 1
                continue
            x, y = ta - ta.mean(), tb - tb.mean()
            if float((x * y).sum() / (np.linalg.norm(x) * np.linalg.norm(y))) < TILE_AGREE:
                n_bad += 1
    return n_ink, n_bad


@dataclass
class Target:
    doc_id: str
    filename: str
    page: int
    image_path: str


def match(pic: Shot | None, targets: list[Target]) -> dict:
    """The page this picture copies, or why not. Every score is kept so a reviewer (and the eval) can see the margin."""
    if pic is None:
        return {"of": None, "why": "no printed area"}
    pool = [(t, page_shot(t.image_path)) for t in targets]
    pool = [(t, s) for t, s in pool if s is not None]
    if not pool:
        return {"of": None, "why": "no page renders"}
    coarse = sorted(((float((pic.vec * s.vec).sum()), i) for i, (_, s) in enumerate(pool)), reverse=True)[:TOP_K]
    tried = []
    for c0, i in coarse:
        t, s = pool[i]
        cc, warp = align(pic.crop, s.crop)
        n_ink, n_bad = tiles(pic.crop, s.crop, warp) if warp is not None and cc >= MIN_CC else (0, 0)
        ok = warp is not None and cc >= MIN_CC and n_ink >= max(1, MIN_INK_TILES) and n_bad / n_ink <= MAX_BAD
        tried.append({"doc": t.doc_id, "file": t.filename, "page": t.page, "coarse": round(c0, 4), "cc": round(cc, 4),
                      "tiles": n_ink, "bad": n_bad, "ok": ok})
    good = sorted((x for x in tried if x["ok"]), key=lambda x: -x["cc"])
    out = {"tried": tried}
    if not good:
        return {**out, "of": None, "why": "no page agrees"}
    if len({x["doc"] for x in good}) > 1:
        return {**out, "of": None, "why": "pages of two files agree", "ambiguous": [[x["doc"], x["page"]] for x in good]}
    best = good[0]
    rest = [x for x in tried if x is not best]
    return {**out, "of": best["doc"], "file": best["file"], "page": best["page"], "score": best["cc"],
            "bad_tiles": best["bad"], "tiles": best["tiles"], "same_as": sorted(x["page"] for x in good[1:]),
            "second": max((x["cc"] for x in rest if not x["ok"]), default=None)}


# ---------------------------------------------------------------- claim scan

def targets_of(db: Session, claim_id: str) -> list[Target]:
    docs = db.scalars(select(Document).where(Document.claim_id == claim_id, Document.kind == "pdf")).all()
    return [Target(d.id, d.filename, p.number, p.image_path) for d in docs
            if d.status not in ("retired", "failed") and not d.is_segment for p in d.pages if p.image_path]


def pictures_of(db: Session, claim_id: str) -> list[Document]:
    q = select(Document).where(Document.claim_id == claim_id, Document.kind == "image").order_by(Document.uploaded_at)
    return [d for d in db.scalars(q) if d.status not in INACTIVE and d.pages]


def scan(db: Session, claim_id: str) -> int:
    """Check every picture not yet checked against the claim's current set of PDFs. Returns the links made.
    A reviewer's "Not a copy" stays; a stored result is reused until a PDF is added or removed."""
    from app.services import audit

    targets = targets_of(db, claim_id)
    against = sorted({t.doc_id for t in targets})
    made = 0
    for d in pictures_of(db, claim_id):
        old = (d.meta or {}).get("page_copy") or {}
        if old.get("dismissed") or (old.get("version") == VERSION and old.get("against") == against):
            continue
        r = match(shot(_read(d.pages[0].image_path)), targets)
        new = {k: v for k, v in r.items() if k != "tried"}
        new.update(version=VERSION, against=against, tried=r.get("tried", [])[:TOP_K])
        d.meta = {**(d.meta or {}), "page_copy": new}
        flag_modified(d, "meta")
        if new.get("of") and (new["of"], new.get("page")) != (old.get("of"), old.get("page")):
            made += 1
            audit.record(db, "document.page_copy_found", claim_id=claim_id, entity="document", entity_id=d.id,
                         actor="system", rule_version=VERSION,
                         before={"of": old.get("of"), "page": old.get("page")} if old.get("of") else None,
                         after={"of": new["of"], "file": new.get("file"), "page": new["page"], "score": new["score"],
                                "same_as": new.get("same_as")},
                         source_ref={"document_id": new["of"], "page": new["page"]})
    return made
