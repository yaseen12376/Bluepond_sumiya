"""rooms-v1 showcase claims (3 Dec 2026, plan A3 step 6): an estimate and an adjuster report, each with a photo page,
that plant the client's four examples beside look-alike controls that must stay silent.

  python -m seed.generate_rooms          writes seed/out/CLM-78600/ and seed/out/CLM-78601/ (PDFs + ground_truth.json)
  python -m seed.generate_rooms --seed   also files both claims into the database DATABASE_URL names (a sandbox's copy,
                                         scripts/sandbox.py; it refuses backend/data/app.db), with no model, then runs
                                         the rules

CLM-78600, each example flagged once:
1. Bedroom 2: the carpet is replaced; the report says light staining near the closet -> ROOM.scope
2. Bedroom 2: 2 EA light fixtures R&R; the report counts one ceiling light -> ROOM.count
3. Utility Room: the water heater "Detach & reset" and "Remove and reset" -> EST.duplicate (bills-v2), shown on the room
   card; rooms-v1 adds no flag of its own for the pair (no ROOM.overlap, and the pair counts once for ROOM.count)
4. Living Room: the walls painted three coats; the report says minimal staining -> ROOM.paint

Look-alike controls (CONTROLS, each silent): the Family Room carpet, lightly stained but in a room where the report notes a
musty odour (its own sentence: in the carpet's own cell the odour grades the carpet heavy); the Kitchen walls sealed then
painted two coats; a Kitchen ceiling line "more than the ceiling" (no area limit); 4 recessed lights against the
report's two (recessed lights are not counted); the Hallway lights, which the report did not inspect; a separate remove
and replace (the Family Room carpet, the Hallway baseboard); the Bedroom 2 ceiling-light photo, a partial view.

CLM-78601 is the twin: the same rooms and lines, with the water stated as Category 3. The carpet flag goes quiet; the
other three stand. It carries no photos: the same photos in a second claim are rightly flagged as near-duplicates
(PHOTO.near_duplicate), which is not what the twin shows.

Filing (`seed`) stores what an upload of these digital PDFs stores without a model: the pages and their text lines (OCR
runs only on the pictures, as at ingest: it tells a photo from a picture of paper), the photos cut from the pages (typed
as photos by rule), and the estimate's rows read by rules (vision/rows.py, "method": "rows"). The fields the model would
extract, the classifier's call and the photo analysis are left out (the room checks read the line items, the report's
pages and its photo captions). Every document and photo is audited as filed by this seed."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import fitz  # PyMuPDF
from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import Image, PageBreak, Paragraph, Spacer, Table, TableStyle

from seed import generate_docs as gen

HERE = Path(__file__).parent
OUT = HERE / "out"
RULE = "seed.generate_rooms"
SHOWCASE, TWIN = "CLM-78600", "CLM-78601"
IN = '"'
CARPET = "Carpet - mid grade, including tack strip, seaming and stretching"
PAINT_3 = "Paint the walls - three coats"
WH_DR, WH_RESET = "Water heater - 50 gallon - Detach & reset", "Water heater - 50 gallon - Remove and reset"
LIGHT_RR = "Light fixture - R&R"


def _dims(length: float, width: float, height: int = 8) -> str:
    """The Xactimate room line under a room's name: walls, ceiling, walls and ceiling, floor."""
    walls, ceil = 2 * (length + width) * height, length * width
    return (f"Height: {height}'    {walls:.2f} SF Walls    {ceil:.2f} SF Ceiling    {walls + ceil:.2f} SF Walls & Ceiling"
            f"    {ceil:.2f} SF Floor")


# (description, qty, unit, unit price, material taxed, age, life, condition, non-recoverable): generate_docs.XACT_ROOMS
ROOMS = [
    ("Bedroom 2", _dims(15, 12), [
        ("Remove Carpet", "180.00", "SF", "0.37", 0, 0, 10, "", False),
        ("Remove Carpet pad", "180.00", "SF", "0.29", 0, 0, 10, "", False),
        ("Carpet pad - 8 lb. rebond", "180.00", "SF", "0.78", 1, 3, 10, "Avg.", False),
        (CARPET, "180.00", "SF", "3.61", 1, 3, 10, "Avg.", False),  # example 1
        (LIGHT_RR, "2.00", "EA", "148.50", 1, 0, 1, "", False),  # example 2
    ]),
    ("Utility Room", _dims(8, 8), [
        (WH_DR, "1.00", "EA", "312.40", 0, 0, 1, "", False),  # example 3
        (WH_RESET, "1.00", "EA", "312.40", 0, 0, 1, "", False),
    ]),
    ("Living Room", _dims(20, 14), [
        (PAINT_3, "544.00", "SF", "1.24", 1, 4, 15, "Avg.", False),  # example 4
        ("Recessed light fixture - detach & reset", "4.00", "EA", "86.20", 0, 0, 1, "", False),  # control
    ]),
    ("Kitchen", _dims(12, 10), [
        ("Seal/prime (1 coat) then paint (2 coats) the walls", "352.00", "SF", "1.08", 1, 4, 15, "Avg.", False),
        ("Seal/prime (1 coat) then paint (1 coat) more than the ceiling", "168.00", "SF", "0.96", 1, 4, 15, "Avg.", False),
    ]),
    ("Family Room", _dims(16, 15), [
        ("Remove Carpet", "240.00", "SF", "0.37", 0, 0, 10, "", False),
        (CARPET, "240.00", "SF", "3.61", 1, 3, 10, "Avg.", False),  # control: odour in the room
    ]),
    ("Hallway", _dims(13.5, 4), [
        (LIGHT_RR, "2.00", "EA", "148.50", 1, 0, 1, "", False),  # control: the report did not inspect the light
        ("Remove Baseboard", "35.00", "LF", "0.86", 0, 0, 1, "", False),
        (f"Baseboard - 3 1/4{IN} MDF", "35.00", "LF", "3.97", 1, 8, 25, "Avg.", False),
    ]),
]

# The adjuster's damage table, one row per item (Room | Damage observed | Extent), and the photos
DAMAGE = [
    ("Bedroom 2", "Carpet: light staining near the closet", "About 12 SF"),
    ("Bedroom 2", "One ceiling light fixture, water in the lens", "1 fixture"),
    ("Utility Room", "One 50 gallon water heater, wet at the base", "1 unit"),
    ("Living Room", "Walls: minimal staining in one corner", "About 6 SF"),
    ("Living Room", "Two recessed lights in the ceiling", "2 fixtures"),
    ("Kitchen", "Walls: minimal staining on the north side", "About 2 SF"),
    ("Family Room", "Carpet: lightly stained in one corner", "About 10 SF"),
    ("Hallway", "Baseboard: damp along the east side", "6 LF"),
    ("Hallway", "Ceiling light was not inspected", ""),
]
REPORT_PHOTOS = [  # (file, caption after "Photo N: ")
    (HERE / "photos_rooms" / "bedroom2_carpet_stain.jpg", "Bedroom 2 - carpet, light staining"),
    (HERE / "photos_rooms" / "bedroom2_ceiling_light.jpg", "Bedroom 2 - ceiling light (partial view)"),
    (HERE / "photos_rooms" / "utility_water_heater.jpg", "Utility Room - water heater"),
    (HERE / "photos_scope" / "light_recessed_cfl.jpg", "Living Room - recessed light"),
]
ESTIMATE_PHOTOS = [(HERE / "photos_claims" / "room_laundry_panorama.jpg", "Utility Room - overview")]

CLAIMS = {
    SHOWCASE: {
        "insured": "Jordan and Casey Ellery", "policy": "HO3-7781204", "carrier": "Great Lakes Mutual Insurance Co.",
        "address": "418 Birch Hollow Lane, Naperville, IL 60540", "loss": "2026-06-20", "reported": "2026-06-21",
        "cause": "Failed supply line on the second floor; water came through the ceilings below",
        "amount": "9400.00", "category": 1, "photos": True,
        "cause_text": ("A braided supply line on the second floor failed on June 20, 2026, and water came through the "
                       "ceilings below. Water category: Category 1 (clean water from a supply line). Extraction and "
                       "drying started the same day."),
        "est_id": "BRL-WTR-0620",
    },
    TWIN: {
        "insured": "Robin Akers", "policy": "HO3-7790318", "carrier": "Great Lakes Mutual Insurance Co.",
        "address": "92 Quarry Court, Aurora, IL 60504", "loss": "2026-06-22", "reported": "2026-06-22",
        "cause": "Main sewer line backup; black water spread across the lower level",
        "amount": "9400.00", "category": 3, "photos": False,
        "cause_text": ("The main sewer line backed up on June 22, 2026, and black water spread across the lower level. "
                       "Water category: Category 3 (sewage). Extraction and drying started the next day."),
        "est_id": "BRL-SEW-0622",
    },
}

# What each claim must show (tests/test_rooms_showcase.py, ground_truth.json): (code, room, item, the line it questions)
EXAMPLES = [
    ("ROOM.scope", "Bedroom 2", "carpet", CARPET),
    ("ROOM.count", "Bedroom 2", "light", LIGHT_RR),
    ("EST.duplicate", "Utility Room", "water_heater", WH_RESET),
    ("ROOM.paint", "Living Room", "wall", PAINT_3),
]
EXPECTED = {SHOWCASE: [e[0] for e in EXAMPLES], TWIN: ["ROOM.count", "EST.duplicate", "ROOM.paint"]}
CONTROLS = [  # (room, item, why no room flag)
    ("Family Room", "carpet", "the report notes a musty odour in the room"),
    ("Family Room", "carpet", "a separate remove and replace is not overlapping work"),
    ("Kitchen", "wall", "seal/prime then two coats is the normal paint work"),
    ("Kitchen", "ceiling", "the line paints more than the ceiling: Xactimate words it so, no area limit"),
    ("Living Room", "light", "recessed lights are not counted"),
    ("Hallway", "light", "the report did not inspect the light: no count to compare"),
    ("Hallway", "baseboard", "a separate remove and replace is not overlapping work"),
    ("Utility Room", "water_heater", "the pair is EST.duplicate's: no room flag repeats it, and it counts once"),
]
PHOTO_CONTROLS = [("Bedroom 2", "light", "the ceiling-light photo is a partial view (photo paths stay shadow)")]


def _head(cid: str) -> dict:
    c = CLAIMS[cid]
    return {"vendor": "Birchline Restoration LLC", "est_id": c["est_id"], "dated": "07/06/2026", "estimate_date": "2026-07-06",
            "address": "1700 Ogden Avenue, Lisle, IL 60532    (630) 555-0172    License 104-031552",
            "fields": [("Insured:", c["insured"]), ("Property:", c["address"]), ("Claim Number:", cid),
                       ("Policy Number:", c["policy"]), ("Date of Loss:", gen.us_date(c["loss"])), ("Estimate:", c["est_id"]),
                       ("Price List:", "ILCH8X_JUN26"), ("Date Est. Completed:", "07/06/2026")]}


def _fit(path: Path, max_w: float, max_h: float) -> tuple[float, float]:
    with PILImage.open(path) as im:
        w, h = im.size
    s = min(max_w / w, max_h / h)
    return w * s, h * s


def estimate(path: Path, cid: str) -> dict:
    """The Xactimate estimate (remove and replace columns) and, for a claim with photos, its photo sheet: one page, one
    captioned photo."""
    out = gen.xact_estimate(path, "rr", ROOMS, _head(cid))
    if not CLAIMS[cid]["photos"]:
        return out
    tmp = path.with_suffix(".tmp.pdf")
    path.replace(tmp)
    with fitz.open(tmp) as pdf:
        pg = pdf.new_page(width=612, height=792)
        pg.insert_text((36, 52), "Birchline Restoration LLC", fontname="hebo", fontsize=8)
        pg.insert_text((576 - fitz.get_text_length(CLAIMS[cid]["est_id"], "helv", 7), 52), CLAIMS[cid]["est_id"],
                       fontname="helv", fontsize=7)
        pg.insert_text((36, 80), "Photo Sheet", fontname="hebo", fontsize=11)
        y = 100
        for n, (img, cap) in enumerate(ESTIMATE_PHOTOS, 1):
            w, h = _fit(img, 5.2 * 72, 3.4 * 72)
            x = (612 - w) / 2
            pg.insert_image(fitz.Rect(x, y, x + w, y + h), filename=str(img))
            pg.insert_text((x, y + h + 14), f"Photo {n}: {cap}", fontname="helv", fontsize=9)
            y += h + 40
        pg.insert_text((36, 28), f"{CLAIMS[cid]['est_id']}    07/06/2026", fontname="helv", fontsize=7)
        pdf.save(path)
    tmp.unlink()
    return out


def report(path: Path, cid: str) -> None:
    """The field adjuster's report: header, cause, damage by room (a table), notes and, for a claim with photos, a
    photo log and two photo pages."""
    c = CLAIMS[cid]
    grid = TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#888888")), ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                       ("VALIGN", (0, 0), (-1, -1), "TOP"), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8edf5")),
                       ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold")])
    dmg = Table([["Room", "Damage observed", "Extent"]] + [list(r) for r in DAMAGE],
                colWidths=[1.2 * inch, 4.2 * inch, 1.4 * inch])
    dmg.setStyle(grid)
    log = Table([["Photo", "Description"]] + [[str(n), cap] for n, (_, cap) in enumerate(REPORT_PHOTOS, 1)],
                colWidths=[0.7 * inch, 6.1 * inch])
    log.setStyle(grid)
    s = [
        Paragraph("Prairie Field Adjusting - Independent Adjusters", gen.SMALL),
        Paragraph("FIELD ADJUSTER REPORT", gen.H1),
        gen.kv_table([("Claim number", cid), ("Insured", c["insured"]), ("Policy number", c["policy"]),
                      ("Loss location", c["address"]), ("Date of loss", gen.long_date(c["loss"])),
                      ("Adjuster", "Morgan Reyes, Prairie Field Adjusting"), ("Inspection date", gen.long_date("2026-06-24")),
                      ("Inspection method", "On site, with moisture meter")]),
        Paragraph("1. Cause and origin", gen.H2),
        Paragraph(c["cause_text"], gen.P),
        Paragraph("2. Damage by room", gen.H2), dmg,
        Paragraph("3. Notes", gen.H2),
        Paragraph("Moisture readings were taken in each affected room on the inspection date. A musty odour was noted in "
                  "the Family Room. Furniture was moved by the insured before the inspection.", gen.P),
        Paragraph("4. Assumptions and limitations", gen.H2),
        Paragraph("Findings are based on visible conditions on the inspection date. Concealed areas were not opened. "
                  "Coverage determinations are reserved to the carrier.", gen.P),
    ]
    if not c["photos"]:
        gen.build(path, s, f"Field Adjuster Report - {cid}")
        return
    s += [Paragraph("5. Photo log", gen.H2), log, PageBreak()]
    # captions centred under the photos, as photo sheets print them (a narrow photo's left-aligned caption would end
    # before the photo starts, and fig-v1 takes a caption only from a row that overlaps its photo)
    centred = ParagraphStyle("caption", parent=gen.P, alignment=TA_CENTER)
    for n, (img, cap) in enumerate(REPORT_PHOTOS, 1):
        w, h = _fit(img, 4.6 * inch, 3.3 * inch)
        s += [Image(str(img), width=w, height=h), Spacer(1, 4), Paragraph(f"Photo {n}: {cap}", centred), Spacer(1, 22)]
        if n % 2 == 0 and n < len(REPORT_PHOTOS):
            s.append(PageBreak())
    gen.build(path, s, f"Field Adjuster Report - {cid}")


def ground_truth(cid: str, est: dict) -> dict:
    photos = CLAIMS[cid]["photos"]
    flags = [{"code": code, "room": room, "item": item, "line": line} for code, room, item, line in EXAMPLES
             if code in EXPECTED[cid]]
    return {"claim_id": cid, "water_category": CLAIMS[cid]["category"], "flags": flags,
            "silent": [{"room": r, "item": i, "why": w} for r, i, w in CONTROLS + (PHOTO_CONTROLS if photos else [])]
            + ([{"room": "Bedroom 2", "item": "carpet", "why": "Category 3 water is stated"}] if cid == TWIN else []),
            "estimate": {"rcv": est["fields"]["rcv"], "lines": len(est["line_items"])},
            "photos": {"report": [f"Photo {n}: {cap}" for n, (_, cap) in enumerate(REPORT_PHOTOS, 1)] if photos else [],
                       "estimate": [f"Photo {n}: {cap}" for n, (_, cap) in enumerate(ESTIMATE_PHOTOS, 1)] if photos
                       else []}}


def write(cid: str, out: Path | None = None) -> dict[str, Path]:
    """Both documents of one claim and its ground truth: {"estimate": path, "adjuster_report": path}."""
    d = (out or OUT) / cid
    d.mkdir(parents=True, exist_ok=True)
    files = {"adjuster_report": d / "adjuster_report.pdf", "estimate": d / "estimate.pdf"}
    report(files["adjuster_report"], cid)
    est = estimate(files["estimate"], cid)
    (d / "ground_truth.json").write_text(json.dumps(ground_truth(cid, est), indent=1), encoding="utf-8")
    return files


# ---------------------------------------------------------------- filing without a model
def _pages(db, doc, content) -> None:
    from app.models import Page
    from app.services import pipeline, storage

    ext = "jpg" if doc.kind == "image" else "png"
    for p in content.pages:
        fp, rel = storage.derived_path(doc.id, f"p{p.number}.{ext}")
        fp.write_bytes(p.image)
        pipeline._thumb(p.image, storage.derived_path(doc.id, f"t{p.number}.jpg")[0])
        db.add(Page(document_id=doc.id, number=p.number, width=p.width, height=p.height, image_path=rel, source=p.source,
                    lines=[ln.to_dict() for ln in p.lines], meta=p.meta or None))
    doc.page_count, doc.ocr_used = len(content.pages), content.ocr_used


def _typed(db, doc, dt: str, confidence: float, reason: str, refs: list[dict]) -> None:
    from app.db import new_id
    from app.models import AIOutput
    from app.services import audit

    doc.doc_type, doc.doc_type_confidence = dt, confidence
    db.add(AIOutput(id=new_id("AIO"), claim_id=doc.claim_id, stage_key="intake", document_id=doc.id,
                    output_type="classification", key="doc_type",
                    content={"doc_type": dt, "title": None, "how": "seed", "reason": reason}, source_refs=refs,
                    confidence=confidence, model_metadata={"provider": "rules", "rule": RULE}, needs_review=False))
    audit.record(db, "document.classified", claim_id=doc.claim_id, entity="document", entity_id=doc.id,
                 after={"doc_type": dt, "confidence": confidence, "how": "seed"}, actor=RULE)


def _rows(db, doc, content) -> int:
    """The estimate's line items as the rules read them (the rows an extract job stores before any model call)."""
    from app.db import new_id
    from app.models import AIOutput
    from app.stages import STAGE_FOR_TYPE
    from app.vision import rows as tablerows
    from app.vision.schemas import TABLES

    cols = [c for c, _ in TABLES["estimate"][2]] + ["dep_kind"]
    rr = tablerows.read(content, "estimate")
    for row in rr.rows:
        cells = {c: v for c, v in row["cells"].items() if c in cols}
        db.add(AIOutput(id=new_id("AIO"), claim_id=doc.claim_id, stage_key=STAGE_FOR_TYPE["estimate"], document_id=doc.id,
                        output_type="line_item", key=f"line_items[{row['row']}]",
                        content={"table": "line_items", "row": row["row"], "doc_type": "estimate",
                                 "cells": {c: v["value"] for c, v in cells.items()},
                                 "cell_checks": {c: v["check"]["status"] for c, v in cells.items()},
                                 "arith": row["arith"], "method": row.get("method", "rows")},
                        source_refs=[{"document_id": doc.id, **ref} for ref in row["refs"]],
                        confidence=row["confidence"], model_metadata={"provider": "rules", "rule": RULE,
                                                                      "table_method": "rows"},
                        needs_review=row["review"]))
    return len(rr.rows)


def _photo(db, claim, kid) -> None:
    """A photo cut from a page, filed as the pipeline files one (its page, image checks, typed as a photo by rule). No
    model reads it here: photo analysis waits for a model."""
    from app.services import pipeline, storage
    from app.vision import document as vdoc
    from app.vision import imagecheck

    src = storage.abs_path(kid.storage_path)
    data = src.read_bytes()
    _pages(db, kid, vdoc.load_image(src, ocr=False))
    meta, qual, ph = imagecheck.metadata(data), imagecheck.quality(data), imagecheck.phash(data)
    kid.meta = {"exif": meta, "quality": qual, "phash": ph,
                "signals": pipeline._image_signals(db, kid, claim, meta, qual, ph)}
    s = kid.source or {}
    _typed(db, kid, "photo", 0.95, f"A photo printed on page {s.get('page')} of the file it came in",
           [{"document_id": s.get("parent_id"), "page": s.get("page"), "bbox": s.get("bbox")}])
    kid.status, kid.status_detail = "processed", "Filed by the rooms showcase seed; photo analysis needs a model"


def seed(db, cid: str, out: Path | None = None, *, ocr: bool = True, rules: bool = True) -> str:
    """File one showcase claim (SHOWCASE or TWIN) without a model; returns its id. Run once: a claim already there is
    left as it is."""
    from sqlalchemy import select

    from app.db import now
    from app.models import Claim, Job, User
    from app.services import audit, intake, storage, workflow
    from app.services.docs import children
    from app.vision import document as vdoc

    if db.get(Claim, cid) is not None:
        return cid
    c = CLAIMS[cid]
    files = write(cid, out)
    claim = Claim(id=cid, policy_number=c["policy"], carrier=c["carrier"], insured_name=c["insured"],
                  property_address=c["address"], property_type="Residential - single family",
                  loss_date=date.fromisoformat(c["loss"]), reported_date=date.fromisoformat(c["reported"]),
                  loss_type="water", cause_of_loss=c["cause"], description=c["cause"],
                  reported_amount=Decimal(c["amount"]), status="intake_processing", priority="normal",
                  assigned_to="U-EXAMINER", created_by="U-HANDLER")
    db.add(claim)
    workflow.ensure_stages(db, claim)
    handler = db.get(User, "U-HANDLER")
    audit.record(db, "claim.created", user=handler, claim_id=cid, entity="claim", entity_id=cid, actor=RULE)
    for dt in ("adjuster_report", "estimate"):
        path = files[dt]
        doc = intake.register(db, claim, path.name, path.read_bytes(), user=handler)
        content = vdoc.load_pdf(storage.abs_path(doc.storage_path), ocr=ocr)
        _pages(db, doc, content)
        figs = intake.file_figures(db, doc, storage.abs_path(doc.storage_path), content)
        after = {"pages": doc.page_count, "ocr": doc.ocr_used, "figures": figs}
        if figs and (figs["photos"] or figs["documents"]):
            doc.meta = {**(doc.meta or {}), "figures": figs}
        audit.record(db, "document.ingested", claim_id=cid, entity="document", entity_id=doc.id, after=after, actor=RULE)
        _typed(db, doc, dt, 1.0, f"Filed as the {dt.replace('_', ' ')} by the rooms showcase seed (no model)",
               [{"document_id": doc.id, "page": 1}])
        if dt == "estimate":
            n = _rows(db, doc, content)
            audit.record(db, "document.extracted", claim_id=cid, entity="document", entity_id=doc.id,
                         after={"rows": n, "table_method": "rows", "fields": "left to the model"}, actor=RULE)
        doc.status = "processed"
        db.flush()
        for kid in children(db, doc):
            if (kid.source or {}).get("channel") == "figure" and kid.status not in ("duplicate", "retired"):
                _photo(db, claim, kid)
    db.flush()
    for j in db.scalars(select(Job).where(Job.claim_id == cid, Job.kind == "ingest", Job.status == "queued")):
        j.status, j.message, j.finished_at = "done", "Filed by the rooms showcase seed", now()
    claim.status = "in_review"
    db.flush()
    if rules:
        from app.services.rules import run_all

        run_all(db, cid)
    workflow.refresh(db, cid)
    return cid


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--seed", action="store_true", help="also file both claims into DATABASE_URL's database (a sandbox's)")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if not a.seed:
        for cid in CLAIMS:
            files = write(cid)
            print(cid, "->", ", ".join(str(p) for p in files.values()))
        return
    from app.config import settings

    url = settings.db_url
    if "app.db" in url and Path(url.split("sqlite:///", 1)[-1]).resolve() == (settings.data_dir / "app.db").resolve():
        sys.exit("Refused: DATABASE_URL is the main app's database (backend/data/app.db). Seed a sandbox's copy "
                 "(scripts/sandbox.py: data/<name>/app.db) with DATABASE_URL and STORAGE_DIR set to it.")
    from app.db import SessionLocal, init_db

    init_db()
    with SessionLocal() as db:
        for cid in CLAIMS:
            seed(db, cid)
            db.commit()
            print("filed", cid)


if __name__ == "__main__":
    main()
