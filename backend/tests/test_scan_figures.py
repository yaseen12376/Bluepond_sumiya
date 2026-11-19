"""Photos printed on scanned sheets (vision/scan_figures.py, scan-v1): the pixel test that decides whether the layout
model runs, captions from the sheet's OCR text (below, above, or the block right of the photo), and, when the layout
model's weights are on this machine, the photos found on synthetic scanned sheets (seed/generate_scanned_figures.py)."""
from __future__ import annotations

import json

import pytest
from PIL import Image, ImageDraw

from app.vision import document as vdoc
from app.vision import figures as vfig
from app.vision import scan_figures as sf


def test_picture_share_counts_pictures_not_paper_or_text():
    img = Image.new("RGB", (612, 792), (244, 244, 242))
    d = ImageDraw.Draw(img)
    d.rectangle((100, 100, 400, 300), fill=(120, 110, 100))  # a photo: 300 x 200 of 612 x 792
    share = sf.picture_share(img, [])
    assert 0.09 <= share <= 0.15
    text = [(100 / 612, 100 / 792, 400 / 612, 300 / 792)]  # the same box read as text by OCR
    assert sf.picture_share(img, text) < 0.01
    assert sf.picture_share(Image.new("RGB", (612, 792), (244, 244, 242)), []) == 0.0


def _items(rows):
    return [(*b, t) for b, t in rows]


def _lines(items):
    return [vdoc.Line(f"p1:L{i}", 1, it[4], tuple(it[:4]), 0.95) for i, it in enumerate(items, 1)]


def _photo(k, box):
    return vfig.Figure(k, box, "photo", within=1, found_by="layout", score=0.9)


def test_the_photo_sheet_captions_come_from_the_block_right_of_each_photo():
    a, b = _photo(2, (0.065, 0.10, 0.54, 0.38)), _photo(3, (0.065, 0.435, 0.54, 0.713))
    items = _items([((0.065, 0.047, 0.30, 0.060), "CLM-90031 Photo Sheet"),
                    ((0.57, 0.105, 0.75, 0.118), "1 Ceiling tiles"), ((0.57, 0.123, 0.78, 0.136), "Date Taken: 3/11/2026"),
                    ((0.57, 0.141, 0.75, 0.154), "Taken By: R. Okafor"),
                    ((0.57, 0.165, 0.93, 0.178), "Ceiling tiles, large brown stain on one tile"),
                    ((0.57, 0.44, 0.75, 0.453), "2 Ceiling drywall"), ((0.57, 0.458, 0.78, 0.471), "Date Taken: 3/11/2026"),
                    ((0.57, 0.50, 0.93, 0.513), "Ceiling, paint peeling from the drywall")])
    sheet = vfig.Figure(1, (0, 0, 1, 1), "document", holds=2)
    sf.attach_captions([sheet, a, b], items, _lines(items), 792 / 612)
    assert a.caption == "1 Ceiling tiles Date Taken: 3/11/2026 Taken By: R. Okafor Ceiling tiles, large brown stain on one tile"
    assert b.caption.startswith("2 Ceiling drywall") and b.caption.endswith("peeling from the drywall")
    assert a.caption_side == b.caption_side == "right" and a.caption_lines == ["p1:L2", "p1:L3", "p1:L4", "p1:L5"]
    assert not sheet.caption  # the sheet is no photo


def test_a_grid_takes_the_row_below_and_body_text_beside_a_photo_is_no_caption():
    c, d = _photo(2, (0.065, 0.10, 0.48, 0.32)), _photo(3, (0.52, 0.10, 0.935, 0.32))
    items = _items([((0.065, 0.335, 0.40, 0.348), "Photo 1: Ceiling tiles"),
                    ((0.52, 0.335, 0.86, 0.348), "Photo 2: Ceiling drywall")])
    sf.attach_captions([c, d], items, _lines(items), 792 / 612)
    assert (c.caption, c.caption_side, d.caption) == ("Photo 1: Ceiling tiles", "below", "Photo 2: Ceiling drywall")
    e = _photo(2, (0.065, 0.10, 0.5, 0.3))  # a paragraph runs down beside the photo and on below it
    body = _items([((0.53, 0.10 + 0.018 * i, 0.93, 0.112 + 0.018 * i), f"body text line {i}") for i in range(20)])
    sf.attach_captions([e], body, _lines(body), 792 / 612)
    assert e.caption == ""


def test_a_sheet_photo_is_filed_with_how_it_was_found():
    f = _photo(4, (0.1, 0.2, 0.5, 0.6))
    f.caption_side = "right"
    d = f.to_dict()
    assert d["found_by"] == "layout" and d["within"] == 1 and d["caption_side"] == "right" and d["score"] == 0.9
    assert "found_by" not in vfig.Figure(1, (0, 0, 1, 1)).to_dict()  # fig-v1 figures are stored as before
    page = vdoc.Page(1, 100, 100, b"", "ocr", [], meta={"figures": [
        {"k": 1, "bbox": [0, 0, 1, 1], "kind": "document", "holds": 2},
        {"k": 2, "bbox": [0.05, 0.05, 0.95, 0.5], "kind": "photo"}, {"k": 3, "bbox": [0.05, 0.52, 0.95, 0.95], "kind": "photo"}]})
    assert vfig.photo_page(page)  # a sheet of photos is a photo page; a sheet that holds none is a document page
    page.meta["figures"][0].pop("holds")
    assert not vfig.photo_page(page)


@pytest.fixture(scope="module")
def scans(tmp_path_factory):
    if not sf.available():
        pytest.skip("the layout model is not on this machine (python scripts/fetch_layout_model.py)")
    from seed import generate_scanned_figures as gen

    out = tmp_path_factory.mktemp("scans")
    gen.build(out)
    return out


def test_photos_on_scanned_sheets_are_found_and_captioned(scans):
    from app.eval import scans as ev

    truth = json.loads((scans / "truth.json").read_text(encoding="utf-8"))
    name = "scan_photo_sheet_phone.pdf"  # a phone photo of a printout: skewed, shaded, noisy
    truth["files"] = {name: truth["files"][name]}
    truth["figures"] = [f for f in truth["figures"] if f["file"] == name]
    res = ev.run(scans, truth)
    assert res["photos"] == 8 and res["recall"] >= 0.875 and res["precision"] == 1.0, res
    ok, n = (int(v) for v in res["captions_ok"].split("/"))
    assert ok >= n - 1, res["caption_misses"]
    assert res["sheets_as_documents"] == "3/3"


def test_without_the_model_a_scan_reads_as_before(scans, monkeypatch):
    monkeypatch.setattr(sf, "ENABLED", False)
    pages = vdoc.load_pdf(scans / "scan_photo_sheet_phone.pdf").pages
    kinds = [[f["kind"] for f in (p.meta or {}).get("figures") or []] for p in pages]
    assert all(k and "photo" not in k[1:] for k in kinds) and not any("scan_figures" in (p.meta or {}) for p in pages)
