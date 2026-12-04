"""rooms-v1 showcase (plan A3 step 6, seed/generate_rooms.py): the client's four examples are each flagged once with
both sides' proof, every look-alike control stays silent, and the Category 3 twin keeps only the carpet quiet.

The claims are filed as an upload of their digital PDFs is stored with no model: the pages and their text lines, the
photos cut from the pages (OCR only tells a photo from a picture of paper, as at ingest) and the estimate's rows read
by rules. No model, GPU or real claim data is used."""
from __future__ import annotations

from decimal import Decimal as D

import pytest
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.models import Document, Finding
from seed import generate_rooms as gr
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)

# each example's amount: the questioned line's ACV (the carpet line; one of the two lights; one of the three coats;
# the second water heater line), shown as "at stake, not savings"
AMOUNTS = {"ROOM.scope": D("836.29"), "ROOM.count": D("191.12"), "ROOM.paint": D("289.39"),
           "EST.duplicate": D("374.88")}


@pytest.fixture(scope="module")
def views(client, tmp_path_factory):  # noqa: F811
    """{claim id: its Rooms tab data}, both showcase claims filed and their rules run with ROOMS on."""
    out = tmp_path_factory.mktemp("rooms_showcase")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(settings, "rooms", True)
        with SessionLocal() as db:
            for cid in gr.CLAIMS:
                gr.seed(db, cid, out)
                db.commit()
        login(client, "sam")
        got = {}
        for cid in gr.CLAIMS:
            r = client.get(f"/api/claims/{cid}/rooms")
            assert r.status_code == 200, r.text
            got[cid] = r.json()
        yield got


def _flags(cid: str) -> list[Finding]:
    with SessionLocal() as db:
        return [f for f in db.scalars(select(Finding).where(Finding.claim_id == cid))
                if f.code.startswith("ROOM.") or f.code == "EST.duplicate"]


def _cards(view: dict) -> dict:
    return {c["name"]["label"]: c for c in view["rooms"]}


def _cell(card: dict, item: str) -> dict:
    return next(c for c in card["cells"] if c["item"] == item)


@pytest.mark.parametrize("cid", list(gr.CLAIMS))
def test_each_example_is_flagged_once(views, cid):
    got = _flags(cid)
    assert sorted(f.code for f in got) == sorted(gr.EXPECTED[cid])  # each once, and no other room flag
    by = {f.code: f for f in got}
    for code, room, item, line in gr.EXAMPLES:
        if code not in by:
            continue
        f = by[code]
        assert (f.status, f.amount) == ("open", AMOUNTS[code]), code
        if code == "EST.duplicate":  # example 3 is the estimate's duplicate check's, in its own words
            assert "water heater" in f.title and "Utility Room" in f.title
            continue
        assert (f.data["room"]["label"], f.data["item"]) == (room, item), code
        assert line in [x["description"] for x in f.data["lines"]], code
        assert f.data["not_savings"] is True and f.data["amount_label"] == "at stake, not savings"
        assert room in f.title


def test_every_room_flag_carries_both_sides(views):
    for cid in gr.CLAIMS:
        for f in _flags(cid):
            if not f.code.startswith("ROOM."):
                continue
            d = f.data
            assert d["lines"] and all(x["refs"] for x in d["lines"]), f.code  # the estimate line, cited on its page
            assert d["statements"] and all(s["lines"] and s["page"] for s in d["statements"]), f.code  # the report's words
            assert d["check"], f.code  # the plain "what to check" advice
            docs = {r.get("document_id") for r in f.source_refs or []}
            assert len(docs) == 2, f.code  # both documents are cited


def test_the_controls_stay_silent(views):
    v = views[gr.SHOWCASE]
    cards = _cards(v)
    for room in ("Family Room", "Kitchen", "Hallway", "Utility Room"):
        assert cards[room]["flags"] == [], room
    family = _cell(cards["Family Room"], "carpet")  # lightly stained, but the report notes a musty odour in the room
    assert family["verdict"] == "consistent" and "odour" in family["checks"][0]["why"]
    assert [ch["verdict"] for ch in _cell(cards["Kitchen"], "wall")["checks"]] == ["consistent"]  # seal + 2 coats
    ceiling = _cell(cards["Kitchen"], "ceiling")  # "more than the ceiling": no area limit
    assert all(ch["key"] is None for ch in ceiling["checks"])
    recessed = _cell(cards["Living Room"], "light")  # 4 recessed lights against the report's two
    assert recessed["verdict"] == "cannot_tell" and "Recessed" in recessed["checks"][0]["why"]
    assert _cell(cards["Hallway"], "light")["verdict"] == "cannot_tell"  # the report did not inspect it
    heater = _cell(cards["Utility Room"], "water_heater")  # the pair is EST.duplicate's: shown, never flagged twice
    assert {(ch["code"], ch["verdict"], ch.get("by")) for ch in heater["checks"]} == {
        ("ROOM.count", "consistent", None), ("ROOM.overlap", "overlap", "EST.duplicate")}
    assert cards["Utility Room"]["state"] == "elsewhere"
    # cannot tell and consistent are never flags; every room and line is placed
    for c in v["rooms"]:
        for cell in c["cells"]:
            for ch in cell["checks"]:
                if ch["verdict"] in ("cannot_tell", "consistent"):
                    assert ch["key"] is None and ch["finding_id"] is None
    assert (v["report_only"], v["no_room_lines"]) == ([], [])
    assert (v["stats"]["open_flags"], D(v["stats"]["at_stake"])) == (3, D("1316.80"))


def test_category_3_water_keeps_only_the_carpet_quiet(views):
    assert (views[gr.SHOWCASE]["water"]["category"], views[gr.TWIN]["water"]["category"]) == (1, 3)
    carpet = _cell(_cards(views[gr.TWIN])["Bedroom 2"], "carpet")
    assert carpet["verdict"] == "consistent" and carpet["checks"][0]["why"] == \
        "Category 3 water is stated in the claim documents"
    assert [f["code"] for f in _cards(views[gr.TWIN])["Bedroom 2"]["flags"]] == ["ROOM.count"]


def test_photos_are_filed_from_their_pages_with_their_rooms(views):
    v = views[gr.SHOWCASE]
    assert (v["photos"]["report"], v["photos"]["estimate"]) == (4, 1)
    captions = [(s["room"], s["text"]) for s in v["statements"] if s["kind"] == "caption" and s["figure_id"]]
    assert captions == [(cap.split(" - ")[0], f"Photo {n}: {cap}") for n, (_, cap) in enumerate(gr.REPORT_PHOTOS, 1)]
    with SessionLocal() as db:
        photos = db.scalars(select(Document).where(Document.claim_id == gr.SHOWCASE, Document.kind == "image")).all()
        assert len(photos) == 5 and {(p.doc_type, p.status) for p in photos} == {("photo", "processed")}
        assert all((p.source or {}).get("channel") == "figure" and p.pages for p in photos)
        twin = db.scalars(select(Document).where(Document.claim_id == gr.TWIN, Document.kind == "image")).all()
        assert twin == [] and (views[gr.TWIN]["photos"]["report"], views[gr.TWIN]["photos"]["estimate"]) == (0, 0)
        # the twin carries no photos, so no photo is flagged as a near-duplicate across the two claims
        assert not db.scalars(select(Finding).where(Finding.claim_id.in_(list(gr.CLAIMS)),
                                                    Finding.code.like("PHOTO.%"))).all()
