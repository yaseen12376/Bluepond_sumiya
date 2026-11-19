"""Synthetic scanned photo sheets for the scan-figure tests and eval (seed/out/SCANS): photos printed on pages that were
then scanned, so each page is a single picture and its photos exist only as pixels of it (app/vision/scan_figures.py).

Layouts the scans in a claim file have:
- two photos stacked with captions below; four and six in a grid with captions below; three with captions above;
- the photo sheet of estimating software: photo left; number, title, date, taker and description right;
- a report page with one photo between paragraphs;
- pages with no photo: plain text, and a letterhead with a small logo and a table (a logo is not a photo).
Each file is scanned its own way (skew, noise, blur, JPEG quality, colour or grey, a phone photo of a printout).
truth.json follows seed/generate_figures.py: each page's sheet (kind "document") and each photo with its box and
printed caption, in 0-1 coordinates of the scanned page; caption_true marks captions written wrong on purpose.

The photos are the openly licensed copies in seed/photos (ATTRIBUTION.md), cropped and flipped so no two prints are
alike. Names and text are fictional.

    python -m seed.generate_scanned_figures     writes seed/out/SCANS/*.pdf and truth.json
"""
from __future__ import annotations

import io
import json
import math
from pathlib import Path

import fitz
import numpy as np
from PIL import Image, ImageFilter, ImageOps

from seed.generate_figures import BODY, INTRO, PHOTOS, TRUE, WRONG, _logo, _text

HERE = Path(__file__).resolve().parent
OUT = HERE / "out" / "SCANS"
W, H = 612, 792
DPI = 200
TITLES = {"ceiling_water_damage.jpg": "Ceiling tiles", "ceiling_sheetrock_peeling.jpg": "Ceiling drywall",
          "fema_cutting_damaged_sheetrock.jpg": "Lower wall", "mammoth_cave_hotel_water_damage.jpg": "Display wall",
          "navy_flooded_storage_room.jpg": "Storage room", "water_damage_ed.jpg": "Ceiling corner"}
TAKERS = ["R. Okafor", "J. Lindqvist", "M. Haddad"]

# file -> how it is scanned: (seed, angle in degrees, grey, noise sigma, blur radius, JPEG quality, uneven light)
SCANS = {
    "scan_photo_report_colour.pdf": (21, 0.7, False, 5, 0.5, 66, 0.04),
    "scan_photo_report_grey.pdf": (22, -1.6, True, 8, 0.8, 55, 0.05),
    "scan_photo_sheet_phone.pdf": (23, 2.3, False, 9, 0.9, 50, 0.10),
}


class Sheet:
    """One file's pages, built digitally, and the truth of each photo printed on them (page points)."""

    def __init__(self, rng: np.random.Generator) -> None:
        self.doc = fitz.open()
        self.rng = rng
        self.figs: list[dict] = []
        self.n = 0  # photo numbers run on through the file
        self.names = list(TRUE)

    def page(self, title: str | None = None) -> fitz.Page:
        pg = self.doc.new_page(width=W, height=H)
        if title:
            _text(pg, 40, 46, title, 11)
        return pg

    def print_photo(self, pg: fitz.Page, r: fitz.Rect, name: str) -> None:
        """A different print of the photo each time: a random crop (70-100% of each side), sometimes mirrored."""
        im = Image.open(PHOTOS / name).convert("RGB")
        fw, fh = self.rng.uniform(0.7, 1.0, 2)
        cw, ch = int(im.width * fw), int(im.height * fh)
        x0, y0 = int(self.rng.integers(0, im.width - cw + 1)), int(self.rng.integers(0, im.height - ch + 1))
        im = im.crop((x0, y0, x0 + cw, y0 + ch))
        if self.rng.random() < 0.5:
            im = ImageOps.mirror(im)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=88)
        pg.insert_image(r, stream=buf.getvalue(), keep_proportion=False)

    def photo(self, pg: fitz.Page, r: fitz.Rect, wrong: bool = False) -> tuple[str, str, bool]:
        """Print the next photo; returns (photo, its caption text, whether the caption is true)."""
        name = self.names[self.n % len(self.names)]
        self.n += 1
        self.print_photo(pg, r, name)
        text = WRONG[self.n % len(WRONG)] if wrong else TRUE[name][0]
        return name, text, not wrong

    def truth(self, pg: fitz.Page, r: fitz.Rect, name: str, caption: str, true: bool, side: str) -> None:
        self.figs.append({"page": pg.number + 1, "rect": [r.x0, r.y0, r.x1, r.y1], "kind": "photo", "photo": name,
                          "caption": caption, "caption_true": true, "caption_side": side,
                          "keywords": TRUE[name][1]})


def _below(s: Sheet, pg: fitz.Page, r: fitz.Rect, wrong: bool = False, size: float = 9) -> None:
    name, text, true = s.photo(pg, r, wrong)
    cap = f"Photo {s.n}: {text}"
    _text(pg, r.x0, r.y1 + 13, cap, size, r.width)
    s.truth(pg, r, name, cap, true, "below")


def _above(s: Sheet, pg: fitz.Page, r: fitz.Rect, wrong: bool = False) -> None:
    name, text, true = s.photo(pg, r, wrong)
    cap = f"Photo {s.n}: {text}"
    _text(pg, r.x0, r.y0 - 7, cap, 9, r.width)
    s.truth(pg, r, name, cap, true, "above")


def _right(s: Sheet, pg: fitz.Page, r: fitz.Rect, wrong: bool = False) -> None:
    """The estimating-software photo sheet: the photo left, its number, title, date, taker and description right."""
    name, text, true = s.photo(pg, r, wrong)
    x, w = r.x1 + 18, W - 40 - (r.x1 + 18)
    rows = [f"{s.n}  {TITLES[name]}", "Date Taken: 3/11/2026", f"Taken By: {TAKERS[s.n % len(TAKERS)]}"]
    y = r.y0 + 12
    for row in rows:
        y = _text(pg, x, y, row, 9.5, w) + 2
    _text(pg, x, y + 6, text, 9, w)
    s.truth(pg, r, name, " ".join([*rows, text]), true, "right")


def build_pages(s: Sheet, layouts: list[str]) -> None:
    for lay in layouts:
        if lay == "two_below":
            pg = s.page("Photo log - CLM-90031 - Lakeview Retail, 44 Harbor Road")
            _below(s, pg, fitz.Rect(126, 80, 486, 330))
            _below(s, pg, fitz.Rect(126, 400, 486, 650), wrong=True)
        elif lay == "sheet_right":
            pg = s.page("CLM-90031                    Photo Sheet")
            _right(s, pg, fitz.Rect(40, 80, 330, 300))
            _right(s, pg, fitz.Rect(40, 345, 330, 565))
        elif lay == "grid4":
            pg = s.page("Section 3 - Interior, sales floor")
            for i, r in enumerate([fitz.Rect(40, 80, 296, 252), fitz.Rect(316, 80, 572, 252),
                                   fitz.Rect(40, 310, 296, 482), fitz.Rect(316, 310, 572, 482)]):
                _below(s, pg, r, wrong=i == 3)
            _text(pg, 40, 540, BODY, 9.5)
        elif lay == "grid6":
            pg = s.page("Appendix C - photographs")
            for row in range(3):
                for col in range(2):
                    x0, y0 = 40 + col * 276, 70 + row * 240
                    _below(s, pg, fitz.Rect(x0, y0, x0 + 256, y0 + 176), size=8.5)
        elif lay == "three_above":
            pg = s.page("Roof and attic")
            for i, y0 in enumerate((85, 340, 595)):
                _above(s, pg, fitz.Rect(156, y0, 456, y0 + 165), wrong=i == 1)
        elif lay == "text":
            pg = s.page("Field inspection report - CLM-90031")
            y = _text(pg, 40, 90, INTRO, 10)
            y = _text(pg, 40, y + 18, BODY, 10)
            for k, t in enumerate(["Moisture mapping completed in all affected rooms.",
                                   "Drying equipment set: four air movers and one dehumidifier.",
                                   "Insured advised to keep the stockroom closed until the next visit."], 1):
                y = _text(pg, 52, y + 14, f"{k}. {t}", 10, 508)
        elif lay == "report_photo":
            pg = s.page("Field inspection report - CLM-90031 (continued)")
            y = _text(pg, 40, 80, INTRO, 10)
            r = fitz.Rect(156, y + 20, 456, y + 245)
            _below(s, pg, r)
            _text(pg, 40, r.y1 + 50, BODY, 10)
        elif lay == "letterhead_table":
            pg = s.page()
            pg.insert_image(fitz.Rect(40, 34, 82, 76), stream=_logo())
            _text(pg, 92, 52, "Harbor Restoration Services LLC", 13)
            _text(pg, 92, 68, "Mitigation invoice summary - CLM-90031", 9.5)
            cols, y0 = [40, 300, 400, 480, 572], 110
            rows = [("Item", "Qty", "Unit", "Total"), ("Air mover, per day", "12", "$34.00", "$408.00"),
                    ("Dehumidifier LGR, per day", "3", "$95.00", "$285.00"),
                    ("Antimicrobial application, SF", "640", "$0.32", "$204.80"),
                    ("Debris removal, per load", "1", "$310.00", "$310.00")]
            for i, row in enumerate(rows):
                yy = y0 + i * 24
                pg.draw_rect(fitz.Rect(cols[0], yy, cols[-1], yy + 24), color=(0, 0, 0), width=0.6)
                for c, t in enumerate(row):
                    _text(pg, cols[c] + 4, yy + 16, t, 9.5, cols[c + 1] - cols[c] - 8)
            _text(pg, 40, y0 + len(rows) * 24 + 30, BODY, 10)
        else:
            raise ValueError(lay)


def scan(src: fitz.Document, how: tuple) -> tuple[fitz.Document, list]:
    """Print-and-scan each page; returns the scanned file and, per page, a function from page points to 0-1
    coordinates of the scanned page (the skew moves every box)."""
    seed, angle, grey, sigma, blur, quality, light = how
    rng = np.random.default_rng(seed)
    out, maps = fitz.open(), []
    for page in src:
        pix = page.get_pixmap(dpi=DPI, colorspace=fitz.csGRAY if grey else fitz.csRGB)
        img = Image.frombytes("L" if grey else "RGB", (pix.width, pix.height), pix.samples)
        w, h = img.size
        img = img.rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor=238 if grey else (238, 238, 236))
        w2, h2 = img.size
        arr = np.asarray(img).astype(np.float32)
        yy, xx = np.mgrid[0:h2, 0:w2]
        shade = 1.0 - light * (((xx - w2 * 0.3) / w2) ** 2 + ((yy - h2 * 0.4) / h2) ** 2)
        arr = arr * (shade if grey else shade[..., None]) + rng.normal(0, sigma, arr.shape)
        img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(blur))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=quality)
        pg = out.new_page(width=page.rect.width * w2 / w, height=page.rect.height * h2 / h)
        pg.insert_image(pg.rect, stream=buf.getvalue())
        t = math.radians(angle)

        def to_scan(x: float, y: float, w=w, h=h, w2=w2, h2=h2, t=t) -> tuple[float, float]:
            dx, dy = x * DPI / 72 - w / 2, y * DPI / 72 - h / 2
            return (w2 / 2 + dx * math.cos(t) + dy * math.sin(t)) / w2, (h2 / 2 - dx * math.sin(t) + dy * math.cos(t)) / h2

        maps.append(to_scan)
    return out, maps


def _box(to_scan, rect) -> list[float]:
    pts = [to_scan(x, y) for x in (rect[0], rect[2]) for y in (rect[1], rect[3])]
    return [round(min(p[0] for p in pts), 4), round(min(p[1] for p in pts), 4),
            round(max(p[0] for p in pts), 4), round(max(p[1] for p in pts), 4)]


LAYOUTS = {
    "scan_photo_report_colour.pdf": ["two_below", "sheet_right", "grid4", "grid6", "three_above", "text",
                                     "report_photo", "letterhead_table"],
    "scan_photo_report_grey.pdf": ["text", "grid4", "sheet_right", "two_below", "grid6", "letterhead_table",
                                   "three_above", "report_photo"],
    "scan_photo_sheet_phone.pdf": ["sheet_right", "grid4", "two_below"],
}


def build(out: Path = OUT) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    truth: dict = {"files": {}, "figures": []}
    for k, (name, how) in enumerate(SCANS.items()):
        s = Sheet(np.random.default_rng(100 + k))
        s.names = s.names[k:] + s.names[:k]  # each file starts on another photo
        build_pages(s, LAYOUTS[name])
        scanned, maps = scan(s.doc, how)
        scanned.save(out / name, deflate=True)
        for p in range(scanned.page_count):
            truth["figures"].append({"file": name, "page": p + 1, "bbox": [0.0, 0.0, 1.0, 1.0], "kind": "document",
                                     "photo": None, "caption": "", "caption_true": None, "keywords": []})
        for f in s.figs:
            truth["figures"].append({"file": name, "page": f["page"], "bbox": _box(maps[f["page"] - 1], f["rect"]),
                                     **{k2: v for k2, v in f.items() if k2 not in ("page", "rect")}})
        truth["files"][name] = {"doc_type": "adjuster_report", "pages": scanned.page_count, "scan": list(how)}
    (out / "truth.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")
    return truth


def main() -> None:
    t = build()
    photos = [f for f in t["figures"] if f["kind"] == "photo"]
    print(f"{len(photos)} photos on {sum(v['pages'] for v in t['files'].values())} scanned pages in "
          f"{len(t['files'])} files -> {OUT}")


if __name__ == "__main__":
    main()
