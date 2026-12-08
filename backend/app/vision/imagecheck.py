"""Photo metadata and quality signals (no model). Authenticity signals are review prompts, never
fraud findings (PRD 6.2): EXIF capture time vs loss date, GPS distance, editing software, near-duplicates."""
from __future__ import annotations

import io
import math
from datetime import date, datetime

import cv2
import imagehash
import numpy as np
from PIL import ExifTags, Image, ImageOps

EDITORS = ("photoshop", "lightroom", "gimp", "snapseed", "picsart", "facetune", "canva", "pixelmator", "affinity")


def _gps(exif) -> tuple[float, float] | None:
    try:
        gps = exif.get_ifd(0x8825)
        if not gps:
            return None

        def dms(v, ref):
            d = float(v[0]) + float(v[1]) / 60 + float(v[2]) / 3600
            return -d if ref in ("S", "W") else d
        return dms(gps[2], gps[1]), dms(gps[4], gps[3])
    except Exception:  # noqa: BLE001
        return None


def metadata(data: bytes) -> dict:
    img = Image.open(io.BytesIO(data))
    exif = img.getexif()
    tags = {ExifTags.TAGS.get(k, str(k)): v for k, v in exif.items()}
    sub = {}
    try:
        sub = {ExifTags.TAGS.get(k, str(k)): v for k, v in exif.get_ifd(0x8769).items()}
    except Exception:  # noqa: BLE001
        pass
    taken = sub.get("DateTimeOriginal") or tags.get("DateTime")
    captured = None
    if taken:
        try:
            captured = datetime.strptime(str(taken).strip(), "%Y:%m:%d %H:%M:%S").isoformat()
        except ValueError:
            captured = None
    return {"captured_at": captured, "make": str(tags.get("Make", "") or "").strip() or None,
            "model": str(tags.get("Model", "") or "").strip() or None,
            "software": str(tags.get("Software", "") or "").strip() or None, "gps": _gps(exif),
            "width": img.width, "height": img.height, "has_exif": bool(tags)}


# unreadable-v1 (7 Dec 2026, photo-context v3 step 4). A photo printed in a court filing is often a binarized scan: every
# pixel pure black or pure white on white paper, so stains, colour and how bad the damage is are gone (Andersen: 40 of
# 40 photos of the pcr set, 235 of 235 of the whole filing). Three traits together, measured on those 275 scans and
# the 2,368 ordinary photos of the repo (pcr Brookings and Helene, seed photo sets, pc2 sets):
# - no colour: binarized scans measure 0.0 (mean of max-min over the RGB channels); 91 ordinary photos are grey too,
# - pure black or white (within PURE of 0 or 255): scans >= 71% of pixels; grey ordinary photos with paper-white <= 41%,
# - pure white (the paper): scans >= 30%; grey ordinary photos that are >= 50% pure black or white <= 9% (dark scenes),
# - the few grey pixels left sit on a black-white border (only resizing and JPEG made them): scans >= 55% of the grey
#   pixels; 5 floor plans scanned in grey and filed as photos (Brookings, pcr) <= 5%, their lines being dark grey.
# The limits sit mid-gap: 0 ordinary photos and 0 plans flagged. Blank: one flat tone (>= 98% within 10 of the median).
UNREADABLE_VERSION = "unreadable-v1"
PURE = 16  # a grey value within this of 0 or 255 is pure black or pure white
GREY_COLOUR = 3.0  # at most this much colour ...
BW_SHARE = 0.60  # ... at least this share of pixels pure black or white ...
WHITE_SHARE = 0.20  # ... at least this share pure white ...
EDGE_SHARE = 0.30  # ... and at least this share of the grey pixels on a black-white border: a black-and-white scan
EDGE_REACH = 5  # px (square) around a grey pixel searched for pure black and pure white, on the 1024 px copy
EDGE_MIN_GREY = 0.002  # fewer grey pixels than this share: nothing but black and white, the border test passes
BLANK_BAND = 10  # within this of the median grey value ...
BLANK_SHARE = 0.98  # ... at least this share of pixels: blank (one flat tone, nothing to read)
SCAN, BLANK = "black-and-white scan", "blank"


def colour(img: Image.Image) -> float:
    """How coloured the image is: the mean, over the pixels of a small copy, of max - min of the RGB channels (0 for
    pure greys)."""
    small = img.copy()
    small.thumbnail((256, 256))
    rgb = np.asarray(small.convert("RGB")).astype(np.int16)
    return float((rgb.max(axis=2) - rgb.min(axis=2)).mean())


def _on_border(a: np.ndarray) -> float:
    """Share of the grey pixels (neither pure black nor pure white) with both a pure black and a pure white pixel within
    EDGE_REACH: high when the picture was cut to two tones, low for a drawing or page scanned in grey."""
    blk, wht = a < PURE, a >= 256 - PURE
    grey = ~(blk | wht)
    n = int(grey.sum())
    if n < EDGE_MIN_GREY * a.size:
        return 1.0
    k = np.ones((EDGE_REACH, EDGE_REACH), np.uint8)
    near_b, near_w = cv2.dilate(blk.astype(np.uint8), k) > 0, cv2.dilate(wht.astype(np.uint8), k) > 0
    return float((grey & near_b & near_w).sum() / n)


def readability(a: np.ndarray, tint: float) -> dict:
    """bw_pct, white_pct, colour, edge_pct and unreadable ("black-and-white scan", "blank" or None) of a greyscale image
    array and its colour. A measurement for the photo card's note (PHOTO_UNREADABLE), never a finding about the claim."""
    hist = np.bincount(a.ravel(), minlength=256) / max(a.size, 1)
    black, white = float(hist[:PURE].sum()), float(hist[256 - PURE:].sum())
    mid = int(np.searchsorted(np.cumsum(hist), 0.5))
    flat = float(hist[max(mid - BLANK_BAND, 0):mid + BLANK_BAND + 1].sum())
    two_tone = tint <= GREY_COLOUR and black + white >= BW_SHARE and white >= WHITE_SHARE
    edge = _on_border(a) if two_tone else None  # only measured where it decides
    return {"bw_pct": round((black + white) * 100, 1), "white_pct": round(white * 100, 1), "colour": round(tint, 1),
            "edge_pct": None if edge is None else round(edge * 100, 1),
            "unreadable": BLANK if flat >= BLANK_SHARE else SCAN if two_tone and edge >= EDGE_SHARE else None}


def quality(data: bytes) -> dict:
    src = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
    img = src.convert("L")
    img.thumbnail((1024, 1024))
    a = np.asarray(img)
    blur = float(cv2.Laplacian(a, cv2.CV_64F).var())
    return {"blur_var": round(blur, 1), "brightness": round(float(a.mean()), 1),
            "dark_pct": round(float((a < 20).mean() * 100), 1), "bright_pct": round(float((a > 235).mean() * 100), 1),
            # bool(): numpy comparisons return numpy.bool_, which a JSON column cannot store
            "blurry": bool(blur < 60), "too_dark": bool(a.mean() < 50), "overexposed": bool((a > 235).mean() > 0.35),
            **readability(a, colour(src))}


def phash(data: bytes) -> str:
    return str(imagehash.phash(ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")))


def hamming(a: str, b: str) -> int:
    return imagehash.hex_to_hash(a) - imagehash.hex_to_hash(b)


def _km(a, b) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def signals(meta: dict, qual: dict, loss_date: date | None = None, property_gps=None,
            known_hashes: dict[str, str] | None = None, ph: str | None = None) -> list[dict]:
    out = []

    def add(code, severity, msg):
        out.append({"code": code, "severity": severity, "message": msg})
    if not meta.get("has_exif"):
        add("no_metadata", "info", "No camera metadata; capture date and location cannot be confirmed from the file.")
    if meta.get("captured_at") and loss_date:
        cap = datetime.fromisoformat(meta["captured_at"]).date()
        if cap < loss_date:
            add("captured_before_loss", "review", f"Camera date {cap.isoformat()} is before the reported loss date {loss_date.isoformat()}.")
    sw = (meta.get("software") or "").lower()
    if any(e in sw for e in EDITORS):
        add("edited", "review", f"File metadata names editing software ({meta['software']}).")
    if meta.get("gps") and property_gps:
        km = _km(meta["gps"], property_gps)
        if km > 5:
            add("gps_far", "review", f"Photo GPS location is about {km:.0f} km from the insured property.")
    if ph and known_hashes:
        for other, h in known_hashes.items():
            if hamming(ph, h) <= 6:
                add("near_duplicate", "review", f"Visually near-identical to {other}.")
    if qual.get("blurry"):
        add("blurry", "info", "Image is blurry; damage details may be unreliable.")
    if qual.get("too_dark"):
        add("too_dark", "info", "Image is under-exposed.")
    return out
