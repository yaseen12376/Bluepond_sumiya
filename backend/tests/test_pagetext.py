"""cite-v1 (30 Nov 2026): what the evidence viewer cites on a drawing page.

On CLM-90010's estimate the viewer opened p. 34, a floor-plan sketch, titled "null on the estimate", highlighted the
wrong room, and quoted every label and dimension of the drawing with each word twice. The fixture here is built the
same way as that page: a portrait page the PDF turns 90 degrees, every label printed twice at the same spot, and
feet/inch dimensions between the room names."""
from __future__ import annotations

from decimal import Decimal as D
from pathlib import Path

import fitz
import pytest

from app.config import settings
from app.db import SessionLocal, new_id
from app.models import AIOutput, Document, Finding, Page
from app.services import facts
from app.services.rules import estimate as est
from app.services.rules import finding_id, run_all
from app.vision import document, pagetext, route
from tests.test_api_contract import (  # noqa: F401  (module-scoped app fixture)
    client,
    login,
)
from tests.test_build2 import _doc, _row

LABELS = [  # (shown x, shown y, text) in points of the shown 792 x 612 page; y is the text's baseline
    (40, 40, "Unit 12"),
    (560, 230, "Tub/Shower (B2)"), (580, 300, "Bathroom"), (600, 340, "Vanity (B1)"), (560, 170, "BDRM CLST"),
    (300, 320, "Living Room"), (480, 240, "Bedroom"), (500, 470, "Kitchen"), (640, 420, "Laundry Room"),
    (420, 120, "12' 4\""), (420, 150, "12'"), (300, 200, "16' 10\""), (520, 140, "11' 8\""), (520, 160, "11' 4\""),
    (610, 120, "5' 10\""), (620, 145, "5' 2\""), (380, 520, "15' 1\""), (200, 470, "6' 9\""), (230, 560, "8' 8\""),
    (450, 580, "36' 7\""), (700, 300, "3' 6\""), (640, 260, "6' 4\""), (700, 560, "6/3/2026"), (740, 560, "Page: 3"),
]
WORDS = sum(len(t.split()) for _, _, t in LABELS)


def sketch(path: Path, rotation: int = 90, twice: bool = True, labels=LABELS) -> Path:
    """A floor-plan page as sketch exports print it: the PDF turns the page, and each label is printed twice."""
    doc = fitz.open()
    pg = doc.new_page(width=612, height=792) if rotation % 180 else doc.new_page(width=792, height=612)
    pg.set_rotation(rotation)
    inv = pg.derotation_matrix  # shown -> unrotated
    for x, y, t in labels:
        for _ in range(2 if twice else 1):
            pg.insert_text(fitz.Point(x, y) * inv, t, fontsize=10, fontname="tiro", rotate=rotation)
    for a, b in [((150, 100), (720, 100)), ((720, 100), (720, 600)), ((150, 600), (720, 600)), ((150, 100), (150, 600)),
                 ((540, 100), (540, 600)), ((540, 250), (720, 250))]:
        pg.draw_line(fitz.Point(*a) * inv, fitz.Point(*b) * inv)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    return path


def legacy_lines(path: Path, number: int = 1) -> list[dict]:
    """The page's lines as ingest stored them before cite-v1: reprints kept, boxes in the unrotated frame divided by
    the shown size, rows grouped along the unrotated axis."""
    with fitz.open(path) as d:
        pg = d[number - 1]
        words = pg.get_text("words")
        return [ln.to_dict() for ln in document.group_rows([(w[0], w[1], w[2], w[3], w[4], None) for w in words],
                                                           pg.rect.width, pg.rect.height, number)]


@pytest.fixture(scope="module")
def page(tmp_path_factory) -> Path:
    return sketch(tmp_path_factory.mktemp("cite") / "sketch.pdf")


# ---------------------------------------------------------------- the rules
def test_a_word_printed_twice_at_the_same_spot_is_one_word():
    w = [(10, 10, 40, 20, "Bathroom", 0, 0, 0), (10.02, 10, 40.01, 20, "Bathroom", 1, 0, 0),  # a reprint
         (10, 30, 40, 40, "Bathroom", 1, 1, 0),  # the same word printed elsewhere stays
         (45, 10, 60, 20, "Bathroom", 0, 0, 1)]
    kept, dropped = pagetext.drop_reprints(w)
    assert dropped == 1 and [k[1] for k in kept] == [10, 30, 10] and kept[2][0] == 45


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_stored_boxes_move_into_the_shown_frame_like_pymupdf_does(tmp_path, rotation):
    path = sketch(tmp_path / f"r{rotation}.pdf", rotation=rotation)
    with fitz.open(path) as d:
        pg = d[0]
        W, H = pg.rect.width, pg.rect.height
        for w in pg.get_text("words"):
            want = fitz.Rect(w[:4]) * pg.rotation_matrix
            got = pagetext.shown_box((w[0] / W, w[1] / H, w[2] / W, w[3] / H), pg.rotation, H / W)
            assert got == pytest.approx([want.x0 / W, want.y0 / H, want.x1 / W, want.y1 / H], abs=2e-4)


def test_a_drawing_is_told_from_a_line_item_page_and_from_prose():
    plan = [t for _, _, lbl in LABELS for t in lbl.split()]
    assert pagetext.is_drawing(plan)
    # an Xactimate line-item page prints room dimensions too, but with prices
    items = ["Bedroom", "Height:", "8'", "12'", '4"', "x", "11'", '8"', "384.00", "SF", "Walls", "136.67", "SF", "Ceiling", "1.", "R&R", "Drywall", "384.00", "SF", "2.15", "825.60", "2.", "Paint", "walls", "384.00", "SF", "1.05", "403.20", "3.", "Baseboard", "47'", '4"', "LF", "3.40", "160.93", "4.", "Carpet", "136.67", "SF", "4.10", "560.35", "Bathroom", "5'", '2"', "x", "6'", '4"', "5.", "Tub/Shower", "surround", "1.00", "EA", "812.00", "812.00", "Totals:", "2,761.48"]
    assert sum(1 for t in items if pagetext.DIM.match(t)) >= 8 and not pagetext.is_drawing(items)
    assert not pagetext.is_drawing(["The", "insured", "reported", "water", "in", "the", "bathroom", "of", "unit", "12", "on", "6/3/2026", "."])


def test_the_sketch_page_reads_as_a_floor_plan_with_its_title(page):
    p = pagetext.read(page, 1)
    assert p.rotation == 90 and (p.width, p.height) == (792, 612)
    assert p.dropped == WORDS and len(p.words) == WORDS  # each label was printed twice
    assert p.drawing and p.kind == "floor_plan" and p.title == "Unit 12"
    assert pagetext.drawing_page({"lines": legacy_lines(page)})  # the stored lines tell it too


def test_a_label_is_cited_by_its_own_words_with_its_neighbours(page):
    p = pagetext.read(page, 1)
    m = pagetext.locate(p, "Tub/Shower")
    assert m.how == "exact" and m.label.text == "Tub/Shower (B2)" and [w.text for w in m.words] == ["Tub/Shower"]
    x0, y0, x1, y1 = m.box
    assert x0 == pytest.approx(560 / 792, abs=0.004) and y1 == pytest.approx(230 / 612, abs=0.012)  # where it is printed
    assert (x1 - x0) * p.width > 3 * (y1 - y0) * p.height  # it reads across the shown page, as a word does
    near = [lab.text for lab in pagetext.nearby(p, m)]
    assert "Bathroom" in near and len(near) == 3
    assert not any(pagetext.DIM.match(t) for t in " ".join(near).split()) and "Unit 12" not in near
    assert pagetext.describe(p, m) == "Label “Tub/Shower (B2)” on the floor-plan sketch of Unit 12, p. 1"
    assert pagetext.locate(p, "Jacuzzi") is None and pagetext.locate(p, "") is None


def test_a_value_printed_twice_is_cited_where_the_line_points(tmp_path):
    two = sketch(tmp_path / "two.pdf", labels=LABELS + [(200, 120, "Bathroom")])
    p = pagetext.read(two, 1)
    near_hint = [[0.70, 0.45, 0.80, 0.52]]  # around (580, 300): the right-hand bathroom
    m = pagetext.locate(p, "bathroom", near_hint)
    assert m.box[0] == pytest.approx(580 / 792, abs=0.004)
    far = pagetext.locate(p, "bathroom", [[0.2, 0.15, 0.3, 0.22]])
    assert far.box[0] == pytest.approx(200 / 792, abs=0.004)


def test_cited_lines_lose_their_reprints_only_when_the_rows_rebuild_exactly(page):
    p = pagetext.read(page, 1)
    stored = legacy_lines(page)
    doubled = [ln for ln in stored if "Bathroom Bathroom" in ln["text"]]
    assert doubled
    clean = pagetext.clean_lines(p, stored, [doubled[0]["id"]])
    assert "Bathroom Bathroom" not in clean[doubled[0]["id"]] and "Bathroom" in clean[doubled[0]["id"]]
    moved = [{**ln, "bbox": [0, 0, 1, 1]} for ln in stored]  # rows that no longer match the file: left as stored
    assert pagetext.clean_lines(p, moved, [doubled[0]["id"]]) == {}


# ---------------------------------------------------------------- new files: ingest and the page router
def test_ingest_keeps_one_copy_of_a_reprinted_word(page):
    content = document.load_pdf(page, ocr=False)
    text = " ".join(ln.text for ln in content.pages[0].lines)
    assert "Bathroom" in text and "Bathroom Bathroom" not in text and "Tub/Shower Tub/Shower" not in text
    assert content.pages[0].meta["reprints_dropped"] == WORDS


def test_a_drawing_page_is_never_read_for_line_items_or_fields(page):
    drawing = document.load_pdf(page, ocr=False).pages[0]
    rows = [document.Line(f"p2:L{i}", 2, f"{i}. R&R Drywall | 384.00 SF | 2.15 | 825.60", (0.1, 0.05 * i, 0.9, 0.05 * i + 0.03))
            for i in range(1, 6)]
    items = document.Page(2, 1700, 2200, b"", "text", rows)
    assert route.is_table_page(items) and not route.is_table_page(drawing)
    doc = document.DocContent("pdf", [drawing, items])
    assert route.select_pages(doc, "estimate") == [2]
    only = document.DocContent("pdf", [drawing])  # a file of nothing but drawings is still read
    assert route.select_pages(only, "other") == [1]


# ---------------------------------------------------------------- titles name the line
def _line(row, code, desc, **kw):
    base = {"output_id": f"OUT-{row}", "document_id": "DOC-1", "row": row, "refs": [{"page": 34, "lines": [f"p34:L{row}"]}],
            "code": code, "description": desc, "unit": None, "qty": None, "unit_price": None, "total": None,
            "dep_pct": None, "depreciation": None, "acv": None, "arith_ok": None, "method": "model", "needs_review": False,
            "review_status": "unreviewed"}
    return {**base, **kw}


def test_a_line_without_a_code_is_named_by_its_description():
    assert est.line_name(_line(269, None, "Tub/Shower")) == "“Tub/Shower”"
    assert est.line_name(_line(6, "6", "Drywall")) == "Line 6"
    assert est.line_name(_line(1, "DRY 1/2", "Drywall")) == "DRY 1/2"
    assert est.line_name(_line(3, None, None)) == "Row 3"
    # an inventory none of whose items matches: with none at all, the scope check waits (test_scope_waits.py)
    roof = {"item_id": "DMG-09", "subject": "dmg:DMG-09", "values": {"component": "Roof shingles"}, "pre_existing": False, "refs": []}
    out, _, _ = est.flags({"lines": [_line(269, None, "Tub/Shower", total=D(0))]}, [roof], {})
    assert [f["title"] for f in out] == ["“Tub/Shower” is not in the adjuster's damage inventory"]
    assert "None" not in out[0]["title"]


# ---------------------------------------------------------------- the API the viewer reads
CID = "CLM-CITE1"


def test_the_viewer_gets_the_label_its_neighbours_and_a_description(client, page):  # noqa: F811
    login(client, "sam")
    assert client.post("/api/claims", json={"id": CID, "insured_name": "Sketch Co", "loss_date": "2026-06-03"}).status_code == 200
    rel = "originals/ci/sketch.pdf"
    (settings.storage_dir / rel).parent.mkdir(parents=True, exist_ok=True)
    (settings.storage_dir / rel).write_bytes(page.read_bytes())
    stored = legacy_lines(page)
    tub = next(ln for ln in stored if "Tub/Shower" in ln["text"])
    with SessionLocal() as db:
        d = _doc(db, CID, "estimate", "Enclosure.pdf")
        d.storage_path = rel
        db.flush()
        db.add(Page(document_id=d.id, number=1, width=1650, height=1275, image_path="x", source="text", lines=stored))
        db.commit()
        doc_id = d.id

    r = client.get(f"/api/documents/{doc_id}/cite", params={"page": 1, "value": "Tub/Shower", "lines": tub["id"]})
    assert r.status_code == 200, r.text
    c = r.json()
    assert c["version"] == "cite-v1" and c["rotation"] == 90 and c["reprints_dropped"] == WORDS
    assert c["drawing"] == {"kind": "floor_plan", "label": "floor-plan sketch", "title": "Unit 12"}
    assert c["match"]["text"] == "Tub/Shower" and c["match"]["label"] == "Tub/Shower (B2)"
    assert c["boxes"] == [c["match"]["box"]] and c["match"]["box"][0] == pytest.approx(560 / 792, abs=0.004)
    assert c["describe"] == "Label “Tub/Shower (B2)” on the floor-plan sketch of Unit 12, p. 1"
    assert "Bathroom" in [n["text"] for n in c["near"]]
    (ln,) = c["lines"]
    assert ln["id"] == tub["id"] and ln["box"] == pagetext.shown_box(tub["bbox"], 90, 612 / 792)
    assert "Tub/Shower Tub/Shower" in tub["text"] and "Tub/Shower Tub/Shower" not in ln["text"]

    # the document's page lines are shown where they are printed; what is stored is unchanged
    pl = client.get(f"/api/documents/{doc_id}").json()["page_list"][0]["lines"]
    assert [x["bbox"] for x in pl] == [pagetext.shown_box(s["bbox"], 90, 612 / 792) for s in stored]
    with SessionLocal() as db:
        assert db.query(Page).filter(Page.document_id == doc_id).one().lines == stored

    # a value the drawing does not print: the page is still described, the cited line is the highlight
    r = client.get(f"/api/documents/{doc_id}/cite", params={"page": 1, "value": "30'", "lines": tub["id"]}).json()
    assert r["match"] is None and r["describe"] == "A floor-plan sketch of Unit 12, p. 1" and r["boxes"] == [ln["box"]]
    assert client.get(f"/api/documents/{doc_id}/cite", params={"page": 9}).status_code == 404
    assert client.get(f"/api/documents/{new_id('DOC')}/cite", params={"page": 1}).status_code == 404


# ---------------------------------------------------------------- the lists leave out a sketch's labels (services/facts.py)
# On CLM-90010 the reader made 92 rows from sketch pages: 7 from the estimate's six sketch pages and 85 from the six of
# a second file typed invoice. facts.rows() feeds every list, rule and export, so one check there takes them all off;
# the stored outputs stay as they were.
PRICED = {"code": "DRY 1/2", "description": "R&R Drywall", "qty": "384.00", "unit": "SF", "unit_price": "2.15",
          "total": "825.60"}
LABEL = {"code": None, "description": "Tub/Shower", "qty": None, "unit": None, "unit_price": None, "total": None}


def _items_lines(number: int) -> list[dict]:
    return [document.Line(f"p{number}:L{i}", number, f"{i}. R&R Drywall | 384.00 SF | 2.15 | 825.60",
                          (0.1, 0.05 * i, 0.9, 0.05 * i + 0.03)).to_dict() for i in range(1, 6)]


def _sketch_lines(path: Path, number: int) -> list[dict]:
    return [{**ln, "id": ln["id"].replace("p1:", f"p{number}:"), "page": number} for ln in legacy_lines(path)]


def _pages(db, d, page_path: Path, items: int, sketch_at: int) -> None:
    for n in range(1, max(items, sketch_at) + 1):
        lines = _sketch_lines(page_path, n) if n == sketch_at else _items_lines(n)
        db.add(Page(document_id=d.id, number=n, width=1650, height=1275, image_path="x", source="text", lines=lines))


def _out(db, d, n: int, cells: dict, pages: list[int]) -> str:
    o = AIOutput(id=new_id("OUT"), claim_id=d.claim_id, stage_key="estimate", document_id=d.id, output_type="line_item",
                 key=f"line_items[{n}]", content={"table": "line_items", "row": n, "cells": cells, "method": "model"},
                 confidence=0.9, source_refs=[{"page": p, "lines": [f"p{p}:L{n}"]} for p in pages],
                 model_metadata={"model": "test"})
    db.add(o)
    return o.id


def _claim(client, cid: str) -> None:  # noqa: F811
    login(client, "sam")
    assert client.post("/api/claims", json={"id": cid, "insured_name": "Sketch Co", "loss_date": "2026-06-03"}).status_code == 200


def test_a_sketch_label_with_no_amount_stays_off_the_estimate_and_invoice_lists(client, page):  # noqa: F811
    cid = "CLM-CITE2"
    _claim(client, cid)
    with SessionLocal() as db:
        e, inv = _doc(db, cid, "estimate", "estimate.pdf"), _doc(db, cid, "invoice", "invoice.pdf")
        db.flush()
        _pages(db, e, page, items=1, sketch_at=2)
        _pages(db, inv, page, items=1, sketch_at=2)
        kept = [_out(db, e, 1, PRICED, [1]),  # an ordinary line
                _out(db, e, 3, {**LABEL, "total": "40.00"}, [2])]  # an amount is a line wherever it is printed
        # not read from the sketch alone, but with no amount and no line number: lines-v1 sets it aside ("blank")
        blank = _out(db, e, 4, LABEL, [1, 2])
        off = [_out(db, e, 2, LABEL, [2]),
               _out(db, e, 5, {k: {"value": v, "conf": 0.9} for k, v in LABEL.items()}, [2])]  # cells as the reader stores them
        inv_kept, inv_off = _out(db, inv, 1, PRICED, [1]), _out(db, inv, 2, LABEL, [2])
        db.commit()
        doc_ids = (e.id, inv.id)

    with SessionLocal() as db:
        assert facts.drawing_pages(db, [db.get(Document, i) for i in doc_ids]) == {(doc_ids[0], 2), (doc_ids[1], 2)}
        assert [r["output_id"] for r in facts.rows(db, cid, "estimate")] == kept
        assert [r["output_id"] for r in facts.rows(db, cid, "invoice")] == [inv_kept]
        assert facts.set_aside(db, cid, "estimate") == {doc_ids[0]: {"sketch": 2, "blank": 1}}
        # nothing stored is changed: the rows are still there, unreviewed, with what the reader read
        for oid in off + [inv_off, blank]:
            o = db.get(AIOutput, oid)
            assert o is not None and o.review_status == "unreviewed" and o.content["cells"]["description"] in (
                "Tub/Shower", {"value": "Tub/Shower", "conf": 0.9})


def test_a_segment_finds_its_sketch_by_the_file_s_page_numbers(client, page):  # noqa: F811
    """A segment owns no pages: its rows cite the parent's pages by their original numbers (services/docs.pages_of)."""
    cid = "CLM-CITE3"
    _claim(client, cid)
    with SessionLocal() as db:
        f = _doc(db, cid, "packet", "packet.pdf")
        db.flush()
        _pages(db, f, page, items=2, sketch_at=3)
        seg = Document(id=new_id("DOC"), claim_id=cid, filename="packet.pdf", sha256=new_id("SHA"), size=0, kind="pdf",
                       storage_path="x", page_count=2, doc_type="estimate", doc_type_confidence=0.9, status="processed",
                       parent_id=f.id, page_from=2, page_to=3)
        db.add(seg)
        db.flush()
        line, label = _out(db, seg, 1, PRICED, [2]), _out(db, seg, 2, LABEL, [3])
        db.commit()
        seg_id = seg.id
    with SessionLocal() as db:
        assert facts.drawing_pages(db, [db.get(Document, seg_id)]) == {(seg_id, 3)}
        assert facts.sketch_pages(db, db.get(Document, seg_id)) == {"document_id": seg_id, "pages": [3], "kind": "floor_plan"}
        assert [r["output_id"] for r in facts.rows(db, cid, "estimate")] == [line]
        assert db.get(AIOutput, label) is not None


def test_the_rule_run_resolves_the_out_of_scope_finding_a_sketch_label_raised(client, page, monkeypatch):  # noqa: F811
    """CLM-90010's open "None is not in the adjuster's damage inventory" ($0.00): the label was listed as a line, so
    the scope check flagged it, under the old "{document}:None" key. With the label off the list, the next rule run
    resolves that stored finding; without the filter the label would be flagged again (now under its row's key)."""
    cid = "CLM-CITE4"
    _claim(client, cid)
    with SessionLocal() as db:
        e, ad = _doc(db, cid, "estimate", "estimate.pdf"), _doc(db, cid, "adjuster_report", "adjuster.pdf")
        db.flush()
        _pages(db, e, page, items=1, sketch_at=2)
        line, label = _out(db, e, 1, PRICED, [1]), _out(db, e, 2, LABEL, [2])
        _row(db, ad, "adjuster", "damage_items", 1, {"id": "D1", "component": "Drywall", "location": "Kitchen",
                                                       "damage_type": "Water", "severity": "Moderate"})
        stale = finding_id(cid, "EST.out_of_scope", f"{e.id}:None")  # as the real database holds it
        db.add(Finding(id=stale, claim_id=cid, stage_key="estimate", code="EST.out_of_scope", origin="rule",
                       rule_version="RS-DEMO-1", title="None is not in the adjuster's damage inventory", severity="medium",
                       category="out_of_scope", status="open", amount=D("0.00"), data={"code": None}))
        db.commit()
        by_row = finding_id(cid, "EST.out_of_scope", f"{e.id}:2")

    # without the filters (as before cite-v1 and lines-v1, which also sets a row with no amount aside) the label is a
    # line, and the scope check flags it
    with monkeypatch.context() as m:
        m.setattr(facts, "drawing_pages", lambda db, docs: set())
        m.setattr(facts, "kinds_of", lambda db, docs, outs: {})
        with SessionLocal() as db:
            run_all(db, cid)
            db.commit()
            f = db.get(Finding, by_row)
            assert f.status == "open" and f.title == "“Tub/Shower” is not in the adjuster's damage inventory"
            assert f.amount == 0

    with SessionLocal() as db:
        run_all(db, cid)
        db.commit()
        for fid in (stale, by_row):
            f = db.get(Finding, fid)
            assert f.status == "resolved" and f.disposition["by"] == "system"
        assert [r["output_id"] for r in facts.rows(db, cid, "estimate")] == [line]
        assert db.get(AIOutput, label) is not None
        still = db.query(Finding).filter(Finding.claim_id == cid, Finding.status == "open").all()
        assert not [x for x in still if "Tub/Shower" in (x.title or "") or (x.title or "").startswith("None")]


def test_two_lines_without_a_code_get_a_finding_each(client):  # noqa: F811
    """Estimate flags were keyed "{document}:{code}", so every line without a code shared one finding and each
    overwrote the last one's title (30 Nov: 5 open findings on 3 real claims). They are keyed by the line now (code,
    else row, rules.estimate.flag_key); a coded line keeps the id it had, and the screens join flags the same way."""
    cid = "CLM-CITE5"
    _claim(client, cid)
    with SessionLocal() as db:
        e, ad = _doc(db, cid, "estimate", "estimate.pdf"), _doc(db, cid, "adjuster_report", "adjuster.pdf")
        db.flush()
        # a damage item none of the lines matches: with no inventory at all the scope check waits (test_scope_waits.py)
        _row(db, ad, "adjuster", "damage_items", 1, {"id": "D9", "component": "Roof shingles", "location": "Roof",
                                                       "damage_type": "Wind", "severity": "Minor"})
        _pages(db, e, Path(), items=1, sketch_at=0)
        for n, desc in [(1, "Water heater - 40 gallon"), (2, "Ceiling fan - detach & reset")]:
            _out(db, e, n, {**PRICED, "code": None, "description": desc}, [1])
        _out(db, e, 3, PRICED, [1])
        db.commit()
        eid = e.id
    with SessionLocal() as db:
        run_all(db, cid)
        db.commit()
        oos = {f.id: f.title for f in db.query(Finding).filter(Finding.claim_id == cid, Finding.code == "EST.out_of_scope",
                                                                 Finding.status == "open")}
    want = {finding_id(cid, "EST.out_of_scope", f"{eid}:1"): "“Water heater - 40 gallon” is not in the adjuster's damage inventory",
            finding_id(cid, "EST.out_of_scope", f"{eid}:2"): "“Ceiling fan - detach & reset” is not in the adjuster's damage inventory",
            finding_id(cid, "EST.out_of_scope", f"{eid}:DRY 1/2"): "DRY 1/2 is not in the adjuster's damage inventory"}
    assert oos == want
    assert finding_id(cid, "EST.out_of_scope", f"{eid}:None") not in oos

    # the estimate screen joins each flag to its own finding
    login(client, "sam")
    flags = client.get(f"/api/claims/{cid}/estimate").json()["flags"]
    joined = {fl["title"]: (fl.get("finding") or {}).get("id") for fl in flags if fl["category"] == "out_of_scope"}
    assert joined == {t: i for i, t in want.items()}
    # ... and names its own line, which the line list puts it on (Estimate.tsx flagsByLine). The list keyed flags by
    # code until 30 Nov, so each line without a code showed the flags of every other such line
    ids = [fl["line"]["output_id"] for fl in flags if fl["category"] == "out_of_scope"]
    assert len(ids) == 3 and len(set(ids)) == 3


def test_the_estimate_screen_names_its_sketch_pages_as_context(client, page):  # noqa: F811
    """The note above the estimate lines ("Pages 29–34 are a floor-plan sketch, used as context"): estimate-review says
    which pages of the selected version are drawings, and what kind."""
    cid = "CLM-CITE6"
    _claim(client, cid)
    with SessionLocal() as db:
        e = _doc(db, cid, "estimate", "estimate.pdf")
        db.flush()
        _pages(db, e, page, items=1, sketch_at=2)
        _out(db, e, 1, PRICED, [1])
        db.commit()
        eid = e.id
    login(client, "sam")
    r = client.get(f"/api/claims/{cid}/estimate-review")
    assert r.status_code == 200, r.text
    assert r.json()["context"] == {"document_id": eid, "pages": [2], "kind": "floor_plan"}

    # a measured drawing that names no rooms is "a drawing"; a priced page is neither
    dims = [{"id": f"p1:L{i}", "text": f"{i + 4}' {i}\" | 12' | Detail {i}", "bbox": [0.1, 0.05 * i, 0.9, 0.05 * i + 0.03]}
            for i in range(1, 6)]
    assert pagetext.drawing_kind({"lines": dims}) == "drawing"
    assert pagetext.drawing_kind({"lines": _sketch_lines(page, 1)}) == "floor_plan"
    assert pagetext.drawing_kind({"lines": _items_lines(1)}) is None
