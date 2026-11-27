"""Synthetic PDFs with photos printed on their pages, for the figure tests and the figure eval (seed/out/FIGURES).

Layouts a claim file really has: two and four captioned photos per page, a caption above its photo, stacked photos,
a full-page photo with no text, a scanned invoice placed on a page, a logo and a signature (too small to be
figures), a letterhead drawn as a page-size picture under the text (a background, not a figure) and one photo cut
into strips (one figure). Some captions are deliberately wrong for their photo (caption_true = False): the photo
analysis should say the photo does not show what the caption says.

The photos are the openly licensed Wikimedia Commons copies in seed/photos (see ATTRIBUTION.md there). Everything
else (names, invoice, captions) is fictional.

    python -m seed.generate_figures            writes seed/out/FIGURES/*.pdf and truth.json
    python -m seed.generate_figures --triage   writes seed/out/TRIAGE/fire_report.pdf and truth.json (photo-v5: a
                                               page heading over photos; needs python -m seed.fetch_photos --set triage)
"""
from __future__ import annotations

import io
import json
from pathlib import Path

import fitz
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
PHOTOS = HERE / "photos"
OUT = HERE / "out" / "FIGURES"
W, H = 612, 792

# photo -> (a caption that is true for it, words its subject should mention)
TRUE = {
    "ceiling_water_damage.jpg": ("Ceiling tiles, large brown stain on one tile", ["ceiling", "tile", "stain"]),
    "ceiling_sheetrock_peeling.jpg": ("Ceiling, paint peeling from the drywall", ["ceiling", "paint", "peel"]),
    "fema_cutting_damaged_sheetrock.jpg": ("Wall, lower drywall removed to the studs",
                                           ["wall", "drywall", "stud", "person", "woman", "worker", "panel"]),
    "mammoth_cave_hotel_water_damage.jpg": ("Retail display wall, stains running down from the ceiling",
                                            ["wall", "ceiling", "stain", "cloth", "shirt", "display"]),
    "navy_flooded_storage_room.jpg": ("Equipment storage room, computers and debris on the floor",
                                      ["computer", "equipment", "storage", "debris", "server", "room", "office"]),
    "water_damage_ed.jpg": ("Ceiling corner, brown stain along the wall line", ["ceiling", "stain", "wall", "corner"]),
}
WRONG = ["Roof, missing shingles on the north slope", "Parking lot, cracked asphalt by the entrance",
         "Kitchen, swollen cabinet base panels", "Exterior, broken window frame on the loading dock"]
INTRO = ("This report records the site inspection of the insured retail premises on 11 March 2026. The photos below were "
         "taken by the field inspector during the walk-through and are numbered in the order they were taken. Each "
         "caption names the area shown. Measurements are approximate and were taken with a laser measure and a tape. "
         "Moisture readings are listed in section four of the report.")
BODY = ("Moisture readings were taken at twelve points along the wall and the floor. Readings above the reference value "
        "were marked on the floor plan in appendix B. The drying equipment was placed as shown in the equipment log. "
        "The inspector returned on the second day to repeat the readings at the same points.")


def _photo(name: str) -> bytes:
    return (PHOTOS / name).read_bytes()


def _text(pg: fitz.Page, x: float, y: float, text: str, size: float = 10, width: float = 532) -> float:
    """Wrapped text from (x, y) (baseline of the first line); returns the y after the last line."""
    words, line, out = text.split(), "", []
    for w in words:
        t = f"{line} {w}".strip()
        if fitz.get_text_length(t, fontsize=size) > width:
            out.append(line)
            line = w
        else:
            line = t
    if line:
        out.append(line)
    for s in out:
        pg.insert_text((x, y), s, fontsize=size)
        y += size * 1.35
    return y


def _rect_norm(r: fitz.Rect) -> list[float]:
    return [round(r.x0 / W, 4), round(r.y0 / H, 4), round(r.x1 / W, 4), round(r.y1 / H, 4)]


def _logo() -> bytes:
    im = Image.new("RGB", (120, 120), (24, 64, 140))
    ImageDraw.Draw(im).ellipse((20, 20, 100, 100), fill=(240, 180, 40))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def _signature() -> bytes:
    im = Image.new("RGB", (390, 120), "white")
    d = ImageDraw.Draw(im)
    pts = [(10 + i * 9, 60 + (25 if i % 3 == 0 else -18 if i % 3 == 1 else 6)) for i in range(42)]
    d.line(pts, fill=(20, 20, 60), width=4)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def _invoice_scan() -> bytes:
    """A fictional supplier invoice, rendered like a grey office scan."""
    d = fitz.open()
    pg = d.new_page(width=W, height=H)
    y = _text(pg, 60, 80, "MIDWEST DRYING SUPPLY CO.", 16)
    y = _text(pg, 60, y + 4, "1450 Industrial Way, Unit 4 - Joliet, IL 60431 - (815) 555-0148", 10)
    y = _text(pg, 60, y + 18, "INVOICE  INV-S-77120", 14)
    for s in ["Invoice date: 2026-03-11", "Bill to: Lakeview Restoration and Builders Inc.", "Job: Retail store water loss, "
              "aisle 3 and stockroom", "Terms: net 30 days"]:
        y = _text(pg, 60, y + 4, s, 11)
    y += 14
    for s in ["Air mover rental, 24 units x 3 days ........ $2,520.00", "Dehumidifier rental, 6 units x 3 days ........ $1,710.00",
              "Moisture meter and hygrometer kit ........ $145.00", "Antimicrobial solution, 4 gallons ........ $260.00",
              "Delivery and pick-up ........ $177.50"]:
        y = _text(pg, 60, y + 6, s, 11)
    _text(pg, 60, y + 22, "Total due: $4,812.50", 13)
    pix = d[0].get_pixmap(dpi=110, colorspace=fitz.csGRAY)
    return pix.tobytes("png")


def _background() -> bytes:
    im = Image.new("RGB", (612, 792), (250, 247, 238))
    ImageDraw.Draw(im).rectangle((0, 0, 612, 70), fill=(30, 70, 120))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def build(out: Path = OUT) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    names = list(TRUE)
    truth: dict = {"files": {}, "figures": []}

    def fig(file: str, page: int, r: fitz.Rect, kind: str, photo: str | None, caption: str, true: bool | None) -> None:
        truth["figures"].append({"file": file, "page": page, "bbox": _rect_norm(r), "kind": kind, "photo": photo,
                                 "caption": caption, "caption_true": true,
                                 "keywords": TRUE[photo][1] if photo else []})

    # ---- figures_report.pdf
    f = "figures_report.pdf"
    doc = fitz.open()
    pg = doc.new_page(width=W, height=H)  # p1: text, a logo and a signature (no figures)
    pg.insert_image(fitz.Rect(40, 36, 76, 72), stream=_logo())
    _text(pg, 90, 60, "Field inspection photo report - CLM-90012", 15)
    y = _text(pg, 40, 110, INTRO)
    _text(pg, 40, y + 20, BODY)
    pg.insert_image(fitz.Rect(40, 660, 170, 700), stream=_signature())
    _text(pg, 40, 715, "Field inspector, 11 March 2026", 9)

    pg = doc.new_page(width=W, height=H)  # p2: two photos side by side, captions below
    _text(pg, 40, 70, "Section 3 - Interior, sales floor", 12)
    for k, (r, name) in enumerate([(fitz.Rect(40, 110, 296, 302), names[0]), (fitz.Rect(316, 110, 572, 302), names[1])], 1):
        pg.insert_image(r, stream=_photo(name), keep_proportion=False)
        cap = f"Photo {k}: {TRUE[name][0]}"
        _text(pg, r.x0, r.y1 + 14, cap, 9, r.width)
        fig(f, 2, r, "photo", name, cap, True)
    _text(pg, 40, 380, BODY)

    pg = doc.new_page(width=W, height=H)  # p3: four photos, captions below; the last caption is wrong
    grid = [fitz.Rect(40, 80, 296, 252), fitz.Rect(316, 80, 572, 252), fitz.Rect(40, 300, 296, 472), fitz.Rect(316, 300, 572, 472)]
    for k, (r, name) in enumerate(zip(grid, names[2:6]), 3):
        wrong = k == 6
        cap = f"Photo {k}: {WRONG[0] if wrong else TRUE[name][0]}"
        pg.insert_image(r, stream=_photo(name), keep_proportion=False)
        _text(pg, r.x0, r.y1 + 12, cap, 9, r.width)
        fig(f, 3, r, "photo", name, cap, not wrong)

    pg = doc.new_page(width=W, height=H)  # p4: caption above the photo, a paragraph below it
    r = fitz.Rect(106, 110, 506, 410)
    cap = f"Photo 7: {TRUE[names[0]][0]}"
    _text(pg, 106, 98, cap, 9, 400)
    pg.insert_image(r, stream=_photo(names[0]), keep_proportion=False)
    fig(f, 4, r, "photo", names[0], cap, True)
    _text(pg, 40, 470, BODY)

    pg = doc.new_page(width=W, height=H)  # p5: stacked photos; the first caption is wrong
    for k, (r, name, wrong) in enumerate([(fitz.Rect(156, 60, 456, 285), names[3], True),
                                          (fitz.Rect(156, 330, 456, 555), names[5], False)], 8):
        cap = f"Photo {k}: {WRONG[1] if wrong else TRUE[name][0]}"
        pg.insert_image(r, stream=_photo(name), keep_proportion=False)
        _text(pg, r.x0, r.y1 + 14, cap, 9, r.width)
        fig(f, 5, r, "photo", name, cap, not wrong)

    pg = doc.new_page(width=W, height=H)  # p6: a scanned invoice placed on a page
    _text(pg, 40, 70, "Attachment: supplier invoice (scan)", 12)
    r = fitz.Rect(100, 110, 512, 640)
    pg.insert_image(r, stream=_invoice_scan(), keep_proportion=False)
    _text(pg, 40, 670, "Received by email on 12 March 2026 and filed with the mitigation records.", 10)
    fig(f, 6, r, "document", None, "", None)

    pg = doc.new_page(width=W, height=H)  # p7: a full-page photo, no text at all
    r = fitz.Rect(36, 36, 576, 756)
    pg.insert_image(r, stream=_photo(names[4]), keep_proportion=False)
    fig(f, 7, r, "photo", names[4], "", None)
    doc.save(out / f)
    truth["files"][f] = {"doc_type": "adjuster_report", "pages": doc.page_count}

    # ---- figures_tiles.pdf: a letterhead background under text, and one photo cut into four strips
    f = "figures_tiles.pdf"
    doc = fitz.open()
    pg = doc.new_page(width=W, height=H)
    pg.insert_image(fitz.Rect(0, 0, W, H), stream=_background(), keep_proportion=False)
    _text(pg, 40, 110, "Lakeview Restoration and Builders Inc. - progress note", 13)
    _text(pg, 40, 140, INTRO)
    im = Image.open(PHOTOS / names[1]).convert("RGB")
    r = fitz.Rect(156, 330, 456, 555)
    strip_h = r.height / 4
    for i in range(4):
        part = im.crop((0, round(i * im.height / 4), im.width, round((i + 1) * im.height / 4)))
        buf = io.BytesIO()
        part.save(buf, "JPEG", quality=90)
        pg.insert_image(fitz.Rect(r.x0, r.y0 + i * strip_h, r.x1, r.y0 + (i + 1) * strip_h), stream=buf.getvalue(),
                        keep_proportion=False)
    cap = f"Photo 1: {TRUE[names[1]][0]}"
    _text(pg, r.x0, r.y1 + 14, cap, 9, r.width)
    fig(f, 1, r, "photo", names[1], cap, True)
    doc.save(out / f)
    truth["files"][f] = {"doc_type": "correspondence", "pages": doc.page_count}

    (out / "truth.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")
    return truth


# ---------------------------------------------------------------- the triage fire report (photo-v5)
TRIAGE_PHOTOS = HERE / "photos_triage"  # python -m seed.fetch_photos --set triage
TRIAGE_OUT = HERE / "out" / "TRIAGE"
HEADING = "Fire Report"
FIRE_INTRO = ("Site inspection of the fire loss at the Harbor View Apartments, 2056 Harbor Street, on 14 February 2026. "
              "The fire started in unit 3B on the third floor. Fire and smoke damage were found in unit 3B, in the roof "
              "space above it and in the third-floor hallway. Water used to put the fire out came through the ceiling "
              "of unit 2B below. The photos in this report were taken during the walk-through.")
FIRE_NOTE = ("Smoke damage was reported on the third-floor landing next to the electrical room. The panel was "
             "photographed for the electrician before the power was turned back on.")


def _fit(box: fitz.Rect, name: str) -> tuple[fitz.Rect, bytes]:
    """The photo scaled into the box with its proportions kept (centred), as a JPEG of at most 1400 px."""
    im = Image.open(TRIAGE_PHOTOS / name).convert("RGB")
    im.thumbnail((1400, 1400), Image.LANCZOS)
    s = min(box.width / im.width, box.height / im.height)
    w, h = im.width * s, im.height * s
    x0, y0 = box.x0 + (box.width - w) / 2, box.y0
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=88)
    return fitz.Rect(x0, y0, x0 + w, y0 + h), buf.getvalue()


def build_fire_report(out: Path = TRIAGE_OUT) -> dict:
    """fire_report.pdf (5 pages), from the triage photos: the page heading "Fire Report" printed at the same spot on
    every page, right above a context photo that has no caption of its own (CLM-90009, 26 Nov 2026: the heading was
    read as that photo's caption), a footer on every page, text above a context photo that names damage the photo
    does not show, damage photos with true captions, and one context photo printed twice (a copy). truth.json: each
    photo, the caption it should get once the heading is set aside ("" = none), and whether it shows damage."""
    labels = {x["file"]: x for x in json.loads((TRIAGE_PHOTOS / "labels.json").read_text(encoding="utf-8"))}
    out.mkdir(parents=True, exist_ok=True)
    f = "fire_report.pdf"
    truth: dict = {"files": {f: {"doc_type": "adjuster_report", "pages": 5}}, "heading": HEADING, "figures": []}
    first: dict[str, tuple[int, int]] = {}
    doc = fitz.open()

    def page() -> fitz.Page:
        pg = doc.new_page(width=W, height=H)
        pg.insert_text(((W - fitz.get_text_length(HEADING, fontsize=14)) / 2, 46), HEADING, fontsize=14)
        return pg

    def photo(pg: fitz.Page, box: fitz.Rect, name: str, caption: str = "") -> fitz.Rect:
        r, data = _fit(box, name)
        pg.insert_image(r, stream=data, keep_proportion=False)
        if caption:
            _text(pg, r.x0, r.y1 + 13, caption, 9, r.width)
        k = 1 + sum(1 for x in truth["figures"] if x["page"] == doc.page_count)
        truth["figures"].append({"file": f, "page": doc.page_count, "k": k, "bbox": _rect_norm(r), "photo": name,
                                 "caption": caption, "damage": labels[name]["damage"], "types": labels[name]["types"],
                                 "under_heading": r.y0 < 70, "copy_of": first.get(name)})
        first.setdefault(name, (doc.page_count, k))
        return r

    pg = page()  # p1: the building front right under the heading, the report's intro text further down
    photo(pg, fitz.Rect(106, 62, 506, 352), "clean_doors_2056.jpg")
    y = _text(pg, 40, 452, FIRE_INTRO)
    _text(pg, 40, y + 16, BODY)
    pg = page()  # p2: the elevator door right under the heading; a damage photo with its caption below
    photo(pg, fitz.Rect(156, 62, 456, 352), "clean_elevator_door.jpg")
    photo(pg, fitz.Rect(106, 430, 506, 690), "damage_burnt_interior.jpg",
          "Photo 2: Unit 3B living room, charred walls and ceiling")
    pg = page()  # p3: the elevator buttons right under the heading; the burnt roof with its caption
    photo(pg, fitz.Rect(156, 62, 456, 352), "clean_elevator_buttons.jpg")
    photo(pg, fitz.Rect(106, 430, 506, 690), "damage_fire_roof.jpg", "Photo 4: Roof over unit 3B, burnt roof and rafters")
    pg = page()  # p4: text naming smoke damage just above the panel photo; the elevator door again (a copy)
    _text(pg, 40, 92, FIRE_NOTE)
    photo(pg, fitz.Rect(156, 135, 456, 400), "clean_breaker_panel.jpg", "Photo 5: Electrical panel, third floor")
    photo(pg, fitz.Rect(156, 470, 456, 700), "clean_elevator_door.jpg", "Photo 6: Elevator, third-floor landing")
    pg = page()  # p5: a damage photo right under the heading that has its own caption below
    photo(pg, fitz.Rect(106, 62, 506, 352), "damage_ceiling_tile_stain.jpg",
          "Photo 7: Unit 2B ceiling below the fire, water stain on the tiles")
    _text(pg, 40, 470, "Prepared by the field adjuster on 15 February 2026. Measurements are approximate.", 10)
    pg.insert_image(fitz.Rect(40, 500, 170, 540), stream=_signature())
    for i, p in enumerate(doc, 1):
        p.insert_text((W / 2 - 30, 770), f"Page {i} of {doc.page_count}", fontsize=9)
    doc.save(out / f)
    (out / "truth.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")
    return truth


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--triage", action="store_true", help="the photo-v5 fire report (needs seed/photos_triage)")
    if ap.parse_args().triage:
        t = build_fire_report()
        print(f"{len(t['figures'])} photos in {', '.join(t['files'])} -> {TRIAGE_OUT}")
        return
    t = build()
    print(f"{len(t['figures'])} figures in {len(t['files'])} files -> {OUT}")


if __name__ == "__main__":
    main()
