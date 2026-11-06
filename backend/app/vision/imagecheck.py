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


def quality(data: bytes) -> dict:
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("L")
    img.thumbnail((1024, 1024))
    a = np.asarray(img)
    blur = float(cv2.Laplacian(a, cv2.CV_64F).var())
    return {"blur_var": round(blur, 1), "brightness": round(float(a.mean()), 1),
            "dark_pct": round(float((a < 20).mean() * 100), 1), "bright_pct": round(float((a > 235).mean() * 100), 1),
            # bool(): numpy comparisons return numpy.bool_, which a JSON column cannot store
            "blurry": bool(blur < 60), "too_dark": bool(a.mean() < 50), "overexposed": bool((a > 235).mean() > 0.35)}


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
