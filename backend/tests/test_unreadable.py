"""unreadable-v1 (7 Dec 2026, photo-context v3 step 4): a photo that is a binarized black-and-white scan, or blank, is
measured as unreadable at intake (meta.quality.unreadable), so the photo card can say "Too degraded to read" instead of
showing nothing (PHOTO_UNREADABLE, Admin > Modules > Photos, off by default)."""
from __future__ import annotations

import io
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw
from sqlalchemy import select

from app.db import SessionLocal, new_id
from app.models import AuditEvent, Document
from app.modules import registry
from app.services import photos as photo_svc
from app.services import storage
from app.vision import imagecheck
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)

PCR = Path(__file__).resolve().parents[1] / "data" / "eval" / "pcr" / "raw"
rng = np.random.default_rng(7)


def _jpeg(img: Image.Image) -> bytes:
    b = io.BytesIO()
    img.convert("RGB").save(b, "JPEG", quality=85)  # court scans arrive as RGB JPEGs, like the Andersen photos
    return b.getvalue()


def scan_bytes() -> bytes:
    """A binarized scan: white paper, black shapes and lines (a room drawn in pure black and white)."""
    img = Image.new("L", (480, 360), 255)
    d = ImageDraw.Draw(img)
    d.rectangle((40, 40, 200, 300), fill=0)
    d.rectangle((260, 120, 440, 200), fill=0)
    for _ in range(40):
        x, y = rng.integers(0, 480), rng.integers(0, 360)
        d.line((x, y, x + rng.integers(-80, 80), y + rng.integers(-80, 80)), fill=0, width=3)
    return _jpeg(img)


def colour_bytes() -> bytes:
    y, x = np.mgrid[0:360, 0:480]
    a = np.stack([x * 255 // 480, y * 255 // 360, 255 - x * 255 // 480], axis=2) + rng.integers(-12, 12, (360, 480, 3))
    return _jpeg(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)))


def dark_scene_bytes() -> bytes:
    """Ceiling lights at night, in grey: almost all pure black with a few pure white spots, no paper white."""
    img = Image.new("L", (480, 360), 4)
    d = ImageDraw.Draw(img)
    for cx in (80, 200, 320, 440):
        d.ellipse((cx - 22, 60, cx + 22, 104), fill=252)
    return _jpeg(img)


def grey_photo_bytes() -> bytes:
    """An ordinary photo in grey: smooth tones, few pure blacks or whites."""
    y, x = np.mgrid[0:360, 0:480]
    a = 40 + (x * 150 // 480) + (y * 30 // 360) + rng.integers(-10, 10, (360, 480))
    return _jpeg(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)))


def blank_bytes(tone: int = 128) -> bytes:
    a = tone + rng.integers(-3, 3, (360, 480))
    return _jpeg(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)))


def test_a_binarized_scan_is_unreadable_and_says_why():
    q = imagecheck.quality(scan_bytes())
    assert q["unreadable"] == imagecheck.SCAN == "black-and-white scan"
    assert q["colour"] <= imagecheck.GREY_COLOUR and q["bw_pct"] >= 60 and q["white_pct"] >= 20
    # the measurement sits beside the other quality values; nothing else in the dict changed meaning
    assert {"blur_var", "brightness", "blurry", "too_dark", "overexposed"} <= set(q)


@pytest.mark.parametrize("make", [colour_bytes, dark_scene_bytes, grey_photo_bytes], ids=["colour", "dark-scene", "grey-photo"])
def test_ordinary_photos_are_readable(make):
    """Colour photos, dark grey scenes with bright spots (no paper white) and grey photos with smooth tones: none."""
    assert imagecheck.quality(make())["unreadable"] is None


@pytest.mark.parametrize("tone", [128, 250, 6])
def test_a_flat_image_is_blank(tone):
    assert imagecheck.quality(blank_bytes(tone))["unreadable"] == imagecheck.BLANK == "blank"


def test_a_two_tone_png_with_no_grey_at_all_is_a_scan():
    """Saved losslessly, a binarized scan has no grey pixels left: the border test has nothing to measure and passes."""
    img = Image.new("L", (480, 360), 255)
    ImageDraw.Draw(img).rectangle((40, 40, 260, 300), fill=0)
    b = io.BytesIO()
    img.save(b, "PNG")
    q = imagecheck.quality(b.getvalue())
    assert q["unreadable"] == imagecheck.SCAN and q["edge_pct"] == 100.0


def test_a_drawing_scanned_in_grey_is_not_a_scan():
    """A floor plan scanned in grey (Brookings, pcr: 5 filed as photos): white paper, lines in dark grey, almost no pure
    black. Two-tone by its histogram, but its grey pixels are the lines themselves, not black-white borders."""
    img = Image.new("L", (480, 360), 255)
    d = ImageDraw.Draw(img)
    for i in range(12):
        d.line((20 + i * 38, 20, 20 + i * 38, 340), fill=48, width=2)  # walls and grid lines, dark grey
        d.line((20, 20 + i * 27, 460, 20 + i * 27), fill=40, width=2)
    d.rectangle((300, 200, 440, 330), fill=220)  # a shaded table block
    q = imagecheck.quality(_jpeg(img))
    assert q["bw_pct"] >= 60 and q["white_pct"] >= 20 and q["colour"] <= imagecheck.GREY_COLOUR  # two-tone by histogram
    assert q["edge_pct"] < imagecheck.EDGE_SHARE * 100 and q["unreadable"] is None


def test_a_coloured_binarized_image_is_not_called_a_scan():
    """Pure red and white shapes (a sign, a diagram): coloured, so not a black-and-white scan."""
    img = Image.new("RGB", (480, 360), (255, 255, 255))
    ImageDraw.Draw(img).rectangle((40, 40, 300, 300), fill=(220, 0, 0))
    assert imagecheck.quality(_jpeg(img))["unreadable"] is None


@pytest.mark.skipif(not PCR.exists(), reason="the pcr eval photos are local only")
def test_the_real_court_scans_are_marked_and_the_real_photos_are_not():
    """The three real public claims of 7 Dec: Andersen's photos are binarized court scans, Brookings and Helene are
    ordinary colour photos."""
    got = {k: [imagecheck.quality(f.read_bytes())["unreadable"] for f in sorted((PCR / k).glob("*.jpg"))]
           for k in ("andersen", "brookings", "helene")}
    assert got["andersen"] and all(w == imagecheck.SCAN for w in got["andersen"])
    assert got["brookings"] and got["helene"] and not any(got["brookings"] + got["helene"])


def test_photos_filed_before_are_measured_once_with_an_audit_row(client):  # noqa: F811
    login(client, "sam")
    cid = client.post("/api/claims", json={"id": "CLM-UNRD", "insured_name": "Unreadable LLC",
                                           "loss_date": "2026-03-05"}).json()["id"]
    _, scan_rel = storage.save_original(scan_bytes(), "scan.jpg")
    _, photo_rel = storage.save_original(colour_bytes(), "photo.jpg")
    old = {"blur_var": 99.0, "brightness": 120.0, "blurry": False}  # as intake stored it before unreadable-v1

    def doc(rel, meta):
        d = Document(id=new_id("DOC"), claim_id=cid, filename=Path(rel).name, sha256=new_id("SHA"), size=1, kind="image",
                     storage_path=rel, page_count=1, doc_type="photo", doc_type_confidence=0.9, status="processed", meta=meta)
        db.add(d)
        return d.id

    with SessionLocal() as db:
        scan_id = doc(scan_rel, {"quality": dict(old), "phash": "0" * 16})
        photo_id = doc(photo_rel, {"quality": dict(old)})
        done_id = doc(photo_rel, {"quality": {**old, "unreadable": None}})  # measured at intake already
        doc("originals/zz/missing.jpg", {"quality": dict(old)})
        db.commit()
        assert photo_svc.mark_unreadable(db, cid) == {"measured": 2, "unreadable": 1, "missing": 1}
        db.commit()
    with SessionLocal() as db:
        scan = db.get(Document, scan_id)
        assert scan.meta["quality"]["unreadable"] == "black-and-white scan"
        assert scan.meta["quality"]["blur_var"] == 99.0 and scan.meta["phash"] == "0" * 16  # the rest kept as it was
        assert db.get(Document, photo_id).meta["quality"]["unreadable"] is None
        assert db.get(Document, done_id).meta["quality"] == {**old, "unreadable": None}
        rows = db.scalars(select(AuditEvent).where(AuditEvent.claim_id == cid,
                                                   AuditEvent.action == "photos.readability_measured")).all()
        assert len(rows) == 1 and rows[0].after == {"measured": 2, "unreadable": 1, "missing": 1, "redo": False}
        assert rows[0].rule_version == imagecheck.UNREADABLE_VERSION
        # a second run finds nothing left to measure and writes no row
        assert photo_svc.mark_unreadable(db, cid) == {"measured": 0, "unreadable": 0, "missing": 1}
        db.commit()
        assert len(db.scalars(select(AuditEvent).where(AuditEvent.claim_id == cid,
                                                       AuditEvent.action == "photos.readability_measured")).all()) == 1
        # redo (after a change of the rule) measures every photo with a file again
        assert photo_svc.mark_unreadable(db, cid, redo=True) == {"measured": 3, "unreadable": 1, "missing": 1}
        db.commit()
        assert db.get(Document, done_id).meta["quality"]["unreadable"] is None
        assert db.get(Document, done_id).meta["quality"]["colour"] > imagecheck.GREY_COLOUR


def test_the_switch_is_a_photos_part_off_by_default(client):  # noqa: F811
    module, part = registry.PARTS["PHOTO_UNREADABLE"]
    assert module.key == "photos" and part.default == "off" and part.choices == ("off", "on")
    assert part.proof == "trial" and part.attr is None  # the screens read it from GET /api/modules
    login(client, "sam")
    assert "PHOTO_UNREADABLE" in client.get("/api/modules").json()["parts"]
