"""rooms-v1 room checks (services/rooms/checks.py, rules/rooms.py): the client's four examples flag; every exception the
plan lists keeps its line quiet; "cannot tell" is never a flag; a pair another rule raises shows on the room card and is
never flagged twice; and a room flag's key, decision and switch-off behave like every other rule's. Hand-built lines
and report words, no model, GPU or real claim data."""
from __future__ import annotations

import re
from decimal import Decimal as D

import pytest
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.models import Finding, RuleCheck, stage_key
from app.services.rooms import adj_side, align, checks, est_side, ledger
from app.services.rules import finding_id, run_all
from app.services.rules import rooms as room_rules
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_build2 import _doc, _row

CID = "CLM-T"
# a room flag is a review prompt: it never names fraud, overcharging, a cause or coverage
FORBIDDEN = re.compile(r"\b(?:fraud\w*|overcharg\w*|inflat\w*|padd(?:ed|ing)|cause[sd]?|coverage|covered|unsafe)\b",
                       re.I)


def line(row, desc, room, qty="1", unit="EA", acv="100.00"):
    return {"output_id": f"OUT-{row}", "document_id": "DOC-E", "row": row, "code": str(row), "description": desc,
            "room": room, "qty": D(qty), "unit": unit, "total": D(acv), "acv": D(acv),
            "refs": [{"document_id": "DOC-E", "page": 1, "lines": []}], "excluded": False}


def said(room, text, page=1):
    return {"kind": "sentence", "text": text, "room": align.name_of(room), "room_text": room, "document_id": "DOC-R",
            "page": page, "lines": [], "bbox": None, "output_id": None, "photo": None, "figure_id": None,
            "measured": None}


def evaluate(lines, statements=(), category=None, sizes=None, subrooms=()):
    e = est_side.read({"lines": lines}, None)
    a = {"statements": adj_side.finish([dict(s) for s in statements]), "water": {"category": category}, "photos": []}
    led = ledger.build_from(e, a)
    led["report_documents"] = ["DOC-R"] if statements else []
    for r in led["rooms"]:
        r["sizes"] = (sizes or {}).get(r["id"], r["sizes"])
        r["subrooms"] = r["id"] in subrooms
    return checks.evaluate(led, claim_id=CID, labels={"DOC-R": "The adjuster report"})


def flags(res, code=None):
    return [f for f in res["findings"] if code is None or f["code"] == code]


def cell(res, room, item):
    card = next(c for c in res["rooms"] if c["id"] == room)
    return next(x for x in card["cells"] if x["item"] == item)


# ---------------------------------------------------------------- the client's examples (2 Dec)
def test_the_clients_four_examples_flag_room_by_room():
    lines = [line(1, "Carpet - replace", "Bedroom 2", "180", "SF", "900.00"),
             line(2, "Light fixture - R&R", "Bedroom 2", "2", "EA", "300.00"),
             line(3, "Water heater - 50 gallon - Detach & reset", "Utility Room", "1", "EA", "250.00"),
             line(4, "Water heater - 50 gallon - Remove and reset", "Utility Room", "1", "EA", "250.00"),
             line(5, "Paint the walls - three coats", "Living Room", "400", "SF", "600.00")]
    res = evaluate(lines, [said("Bedroom 2", "Carpet has light staining near the closet. One light fixture."),
                           said("Utility Room", "Water heater wet at the base."),
                           said("Living Room", "Walls show minimal staining.")])
    got = {(f["code"], f["room"], f["item"]): f["amount"] for f in flags(res)}
    assert got == {("ROOM.scope", "2 bedroom", "carpet"): D("900.00"),
                   ("ROOM.count", "2 bedroom", "light"): D("150.00"),
                   ("ROOM.paint", "living", "wall"): D("200.00")}
    # the water heater reset twice ("Detach & reset" and "Remove and reset") is bills-v2's duplicate: it shows on the
    # room card and is never flagged a second time
    wh = cell(res, "utility", "water_heater")
    assert wh["verdict"] == "overlap"
    assert [c["by"] for c in wh["checks"] if c["code"] == "ROOM.overlap"] == ["EST.duplicate"]
    for f in flags(res):
        assert (f["category"], f["severity"], f["data"]["not_savings"]) == ("room", "medium", True)
        assert f["data"]["disc"] == "text_text" and f["data"]["compare"]["left"]["role"] == "Estimate"
        assert f["data"]["compare"]["right"]["role"] == "Adjuster report"
        assert not FORBIDDEN.search(f["title"] + " " + f["detail"]), f["title"]
    scope, count, paint = (flags(res, c)[0] for c in ("ROOM.scope", "ROOM.count", "ROOM.paint"))
    assert scope["title"] == "Bedroom 2: carpet replaced; the adjuster report describes light staining"
    assert "No water category is stated" in scope["detail"]
    assert scope["data"]["supersedes"] == [finding_id(CID, "EST.L10", "DOC-E:1")]
    assert count["title"] == "Bedroom 2: the estimate lists 2 EA of light fixtures; the adjuster report states 1"
    assert paint["title"] == "Living Room: 3 finish coats on the walls; the adjuster report describes minimal staining"
    # rooms with flags come first
    assert [c["id"] for c in res["rooms"]][:2] == ["2 bedroom", "living"]


# ---------------------------------------------------------------- D1: replacement against the report's words
CARPET = [line(1, "Carpet - replace", "Bedroom 2", "180", "SF", "900.00")]
EXCEPTION = {"category_3": "Category 3 water is stated in the claim documents",
             "category_2_pad_biocide": "Category 2 water, with the pad or an antimicrobial treatment noted",
             "odour": "The documents mention an odour", "seam": "The documents mention seams",
             "wet": "The adjuster report says it is wet, and no Category 1 water is stated",
             "report_replaces": "The adjuster report itself calls for replacement",
             "separate_clean": "The estimate also cleans part of it, over a different area",
             "heavy": "The adjuster report describes damage beyond light"}


@pytest.mark.parametrize("words, category, extra, why", [
    ("Carpet has light staining", 3, [], "category_3"),
    ("Carpet has light staining", 2, [line(2, "Carpet pad - replace", "Bedroom 2", "180", "SF", "200.00")],
     "category_2_pad_biocide"),
    ("Carpet has light staining", 2, [line(2, "Apply anti-microbial agent to the floor", "Bedroom 2", "180", "SF",
                                           "50.00")], "category_2_pad_biocide"),
    # an odour in the room, said apart from the carpet (said of the carpet itself, it grades the carpet heavy)
    (("Carpet has light staining.", "A musty odor in the room."), None, [], "odour"),
    ("Carpet seams separating, light staining", None, [], "seam"),
    ("Carpet damp, light staining", None, [], "wet"),
    ("Carpet has light staining; replace the carpet", None, [], "report_replaces"),
    ("Carpet has light staining", None, [line(2, "Clean carpet", "Bedroom 2", "60", "SF", "40.00")], "separate_clean"),
    ("Carpet saturated", None, [], "heavy"),
    ("Carpet lightly stained, musty odor", None, [], "heavy"),
])
def test_an_exception_keeps_a_replacement_quiet(words, category, extra, why):
    texts = words if isinstance(words, tuple) else (words,)
    res = evaluate(CARPET + extra, [said("Bedroom 2", t) for t in texts], category=category)
    assert flags(res, "ROOM.scope") == []
    c = cell(res, "2 bedroom", "carpet")
    assert (c["verdict"], c["why"]) == ("consistent", EXCEPTION[why])


@pytest.mark.parametrize("words, category", [("Carpet has light staining", 2),  # no pad or antimicrobial note
                                             ("Carpet damp, light staining", 1),  # wet, but Category 1 is stated
                                             ("No visible damage to the carpet", None),
                                             ("Carpet not wet", None)])
def test_without_an_exception_the_replacement_is_flagged(words, category):
    res = evaluate(CARPET, [said("Bedroom 2", words)], category=category)
    (f,) = flags(res, "ROOM.scope")
    assert f["title"].endswith({"Carpet not wet": 'describes no damage ("not wet")',
                                "No visible damage to the carpet": "describes no visible damage"}.get(
        words, "describes light staining"))
    assert f["item"] == "carpet" and f["data"]["values"]["water_category"] == category
    assert {x["exception"] for x in f["data"]["exceptions_checked"]} == {
        "category_3", "category_2_pad_biocide", "signals", "wet", "report_replaces", "separate_clean"}
    assert not any(x["applies"] for x in f["data"]["exceptions_checked"])


def test_ceiling_drywall_is_judged_as_the_ceiling():
    res = evaluate([line(1, "R&R 1/2 in. drywall - ceiling", "Bedroom 2", "120", "SF", "480.00")],
                   [said("Bedroom 2", "Ceiling has a faint water ring. Walls heavily stained.")])
    (f,) = flags(res)
    assert (f["code"], f["item"]) == ("ROOM.scope", "ceiling")


# ---------------------------------------------------------------- cannot tell is never a flag
def test_cannot_tell_is_never_a_flag():
    lines = [line(1, "Carpet - replace", "Bedroom 2", "180", "SF", "900.00"),
             line(2, "Recessed light fixture - R&R", "Bedroom 2", "4", "EA", "400.00"),
             line(3, "Ceiling fan - R&R", "Bedroom 2", "2", "EA", "300.00"),
             line(4, "Toilet - R&R", "Bathroom", "1", "EA", "350.00"),
             line(5, "Light fixture - R&R", "Bathroom", "2", "EA", "200.00"),
             line(6, "Paint the walls - three coats", "Kitchen", "300", "SF", "450.00")]
    res = evaluate(lines, [said("Bedroom 2", "Carpet in the bedroom. One recessed light. Ceiling fan wet."),
                           said("Bathroom", "Toilet was already removed by the plumber. One vanity light.")])
    assert flags(res) == []
    why = {(room, item): cell(res, room, item)["why"] for room, item in (
        ("2 bedroom", "carpet"), ("2 bedroom", "light"), ("2 bedroom", "fan"), ("bathroom", "toilet"),
        ("bathroom", "light"), ("kitchen", "wall"))}
    assert why == {("2 bedroom", "carpet"): "The adjuster report names it without saying how damaged it is",
                   ("2 bedroom", "light"): "Recessed or can lights are not counted from the report's words",
                   ("2 bedroom", "fan"): "The adjuster report does not say how many",
                   ("bathroom", "toilet"): "The adjuster report says it was already removed",
                   ("bathroom", "light"): "The estimate and the adjuster report name different fixture types",
                   ("kitchen", "wall"): "The adjuster report does not describe them in this room"}
    assert all(cell(res, r, i)["verdict"] == "cannot_tell" for r, i in why)
    # the kitchen the report never describes: an "unable" row in the check ledger, never a flag
    assert {(c["check_id"], c["outcome"]) for c in res["checks"]} >= {("ROOM.not_described[kitchen]", "unable")}


def test_a_report_room_that_combines_rooms_gives_words_not_counts():
    lines = [line(1, "Carpet - replace", "Bedroom 2", "180", "SF", "900.00"),
             line(2, "Light fixture - R&R", "Bedroom 2", "2", "EA", "300.00")]
    res = evaluate(lines, [said("Bedroom 2 & Hallway", "Carpet has light staining. One light fixture.")])
    assert [f["code"] for f in flags(res)] == ["ROOM.scope"]
    assert cell(res, "2 bedroom", "light")["why"] == "The adjuster report describes this room only together with other rooms"


def test_replace_and_reset_of_one_fixture_count_once():
    lines = [line(1, "Light fixture - R&R", "Bedroom 2", "1", "EA", "150.00"),
             line(2, "Light fixture - Detach & reset", "Bedroom 2", "1", "EA", "60.00")]
    res = evaluate(lines, [said("Bedroom 2", "One light fixture, water in the lens.")])
    assert flags(res) == []
    checks_ = {(c["code"], c["verdict"], c["by"]) for c in cell(res, "2 bedroom", "light")["checks"]}
    assert checks_ == {("ROOM.count", "consistent", None), ("ROOM.overlap", "overlap", "EST.X01")}


def test_a_pair_the_duplicate_check_raises_counts_once():
    """CLM-78600's utility room: one water heater detached and reset on two lines ("Detach & reset", "Remove and reset")
    is bills-v2's duplicate. The report states one water heater: the count check counts the pair once, so the same two
    lines are never flagged twice."""
    lines = [line(1, "Water heater - 50 gallon - Detach & reset", "Utility Room", "1", "EA", "246.10"),
             line(2, "Water heater - 50 gallon - Remove and reset", "Utility Room", "1", "EA", "246.10")]
    res = evaluate(lines, [said("Utility Room", "Water heater wet at the base. One 50 gallon water heater.")])
    assert flags(res) == []
    got = {(c["code"], c["verdict"], c["by"]) for c in cell(res, "utility", "water_heater")["checks"]}
    assert got == {("ROOM.count", "consistent", None), ("ROOM.overlap", "overlap", "EST.duplicate")}


# ---------------------------------------------------------------- D3: overlapping work in one room
def test_overlapping_work_in_one_room():
    lines = [line(1, "Clean carpet", "Bedroom 2", "180", "SF", "120.00"),
             line(2, "Carpet - replace", "Bedroom 2", "180", "SF", "900.00"),
             line(3, "Water heater - 50 gallon - Detach & reset", "Utility Room", "1", "EA", "250.00"),
             line(4, "Supply line - detach & reset", "Utility Room", "1", "EA", "40.00"),
             line(5, "Tear out wet carpet, bag for disposal", "Living Room", "300", "SF", "150.00"),
             line(6, "Carpet - replace", "Living Room", "150", "SF", "750.00")]
    res = evaluate(lines, sizes={"living": {"floor": D("150")}})
    got = {(f["room"], f["data"]["values"]["kind"]): (f["severity"], f["amount"]) for f in flags(res)}
    assert got == {("2 bedroom", "clean_replace"): ("medium", D("120.00")),
                   ("utility", "attached_part"): ("low", D("40.00")),
                   ("living", "removal_area"): ("medium", D("75.00"))}
    assert all(f["code"] == "ROOM.overlap" and "disc" not in f["data"] for f in flags(res))


def test_overlap_controls_stay_quiet():
    lines = [line(1, "Tear out wet carpet, bag for disposal", "Bedroom 2", "180", "SF", "90.00"),
             line(2, "Carpet - replace", "Bedroom 2", "180", "SF", "900.00"),  # a tear-out, then new carpet: normal
             line(3, "Clean carpet", "Living Room", "100", "SF", "60.00"),
             line(4, "Carpet - replace", "Living Room", "50", "SF", "250.00"),  # different areas, room size unknown
             line(5, "Toilet - Detach & reset", "Bathroom", "1", "EA", "120.00"),
             line(6, "Vinyl floor covering - replace", "Bathroom", "60", "SF", "420.00")]  # the floor under it
    res = evaluate(lines)
    assert flags(res) == []
    living = next(c for c in res["rooms"] if c["id"] == "living")
    assert living["notes"] == ["Carpet: cleaned and replaced over different areas"]


def test_a_room_with_a_subroom_has_no_area_checks():
    lines = [line(1, "Tear out wet carpet, bag for disposal", "Living Room", "300", "SF", "150.00"),
             line(2, "Paint the walls - two coats", "Living Room", "500", "SF", "600.00")]
    sizes = {"living": {"floor": D("150"), "walls": D("400")}}
    got = sorted((f["code"], f["amount"]) for f in flags(evaluate(lines, sizes=sizes)))
    assert got == [("ROOM.overlap", D("75.00")), ("ROOM.paint", D("120.00"))]
    # closets printed as subrooms are part of the room but not of its printed size: no area is compared
    assert flags(evaluate(lines, sizes=sizes, subrooms={"living"})) == []


def test_drywall_and_wallpaper_removal_together_over_the_walls():
    lines = [line(1, "Tear out wet drywall, cleanup, bag for disposal", "Bedroom 2", "300", "SF", "300.00"),
             line(2, "Remove wallpaper", "Bedroom 2", "250", "SF", "250.00")]
    (f,) = flags(evaluate(lines, sizes={"2 bedroom": {"walls": D("400")}}))
    assert (f["data"]["values"]["kind"], f["amount"]) == ("drywall_wallpaper", D("150.00"))
    assert f["detail"].startswith("Line 1 removes 300 SF of drywall and line 2 removes 250 SF of wallpaper")
    # drywall naming no surface may be the ceiling's: with the ceiling printed, its share takes no wallpaper off
    assert flags(evaluate(lines, sizes={"2 bedroom": {"walls": D("400"), "ceiling": D("150")}})) == []
    walls = [line(1, "Tear out wet drywall - walls, cleanup, bag for disposal", "Bedroom 2", "300", "SF", "300.00"),
             lines[1]]
    (f,) = flags(evaluate(walls, sizes={"2 bedroom": {"walls": D("400"), "ceiling": D("150")}}))
    assert (f["data"]["values"]["kind"], f["amount"]) == ("drywall_wallpaper", D("150.00"))


def test_drywall_naming_no_surface_is_weighed_against_walls_and_ceiling():
    """"Tear out wet drywall" names neither surface: CLM-90010's 167.53 SF of it was a bedroom's ceiling, its walls cut
    by the foot on another line. It is weighed against the walls and ceiling together; drywall that names the walls,
    against the walls. One line "removes" (the advice names the surface and its size)."""
    sizes = {"2 bedroom": {"walls": D("250"), "ceiling": D("100")}}
    tear = "Tear out wet drywall, cleanup, bag for disposal"
    assert flags(evaluate([line(1, tear, "Bedroom 2", "300", "SF", "300.00")], sizes=sizes)) == []
    (f,) = flags(evaluate([line(1, tear, "Bedroom 2", "400", "SF", "400.00")], sizes=sizes))
    assert (f["data"]["values"]["surface"], f["amount"]) == ("walls_ceiling", D("50.00"))
    assert f["title"].endswith("is more than the room's walls and ceiling (350 SF)")
    assert f["detail"].startswith("Line 1 removes 400 SF of the drywall in ")
    assert f["data"]["check"] == ("Check the removed area against the room's walls and ceiling (350 SF): another room "
                                  "may be included in the line.")
    (f,) = flags(evaluate([line(1, "Tear out wet drywall - walls, cleanup, bag for disposal", "Bedroom 2", "300", "SF",
                                "300.00")], sizes=sizes))
    assert (f["data"]["values"]["surface"], f["amount"]) == ("walls", D("50.00"))


def test_a_line_that_says_more_than_the_surface_has_no_area_limit():
    """Xactimate words a quantity set above the surface it names "... more than the ceiling" (CLM-90013's bathroom: 113.51
    SF against a 56.84 SF ceiling; "anti-microbial agent to more than the walls and ceiling" covers the floor too): the
    line says so itself, so the room's printed size is no limit on it."""
    sizes = {"bathroom": {"walls": D("252.60"), "ceiling": D("56.84")}}
    beyond = "Seal/prime (1 coat) then paint (1 coat) more than the ceiling"
    assert flags(evaluate([line(1, beyond, "Bath", "113.51", "SF", "168.89")], sizes=sizes)) == []
    (f,) = flags(evaluate([line(1, "Seal/prime (1 coat) then paint (1 coat) the ceiling", "Bath", "113.51", "SF",
                                "168.89")], sizes=sizes))
    assert (f["code"], f["data"]["values"]["surface"], f["amount"]) == ("ROOM.paint", "ceiling", D("84.32"))


# ---------------------------------------------------------------- D4: paint coats and area
@pytest.mark.parametrize("extra, words, quiet", [
    ([], "Walls show minimal staining.", False),
    ([line(9, "Drywall - hang, tape, float", "Living Room", "64", "SF", "200.00")], "Walls show minimal staining.", True),
    ([], "Walls show minimal staining; smoke odor throughout.", True),
    ([], "Walls heavily stained.", True),
    ([], "Walls show minimal staining. The owner is going from a dark to a light colour.", True),
])
def test_paint_coats_against_the_report(extra, words, quiet):
    res = evaluate([line(1, "Paint the walls - three coats", "Living Room", "400", "SF", "600.00")] + extra,
                   [said("Living Room", words)])
    assert (flags(res, "ROOM.paint") == []) is quiet


def test_primer_and_two_coats_is_usual():
    res = evaluate([line(1, "Seal/prime then paint the walls twice (3 coats)", "Living Room", "400", "SF", "700.00")],
                   [said("Living Room", "Walls show minimal staining.")])
    assert flags(res) == [] and cell(res, "living", "wall")["why"] == "2 finish coats and 1 seal coat"


def test_one_line_on_the_walls_and_ceiling_is_flagged_once():
    res = evaluate([line(1, "Paint the walls and ceiling - three coats", "Living Room", "560", "SF", "840.00")],
                   [said("Living Room", "Walls and ceiling show minimal staining.")])
    (f,) = flags(res)
    assert f["title"] == ("Living Room: 3 finish coats on the walls and ceiling; the adjuster report describes "
                          "minimal staining")
    assert cell(res, "living", "ceiling")["verdict"] == cell(res, "living", "wall")["verdict"] == "paint_vs_damage"


def test_painted_area_over_the_room():
    (f,) = flags(evaluate([line(1, "Paint the walls - two coats", "Living Room", "500", "SF", "600.00")],
                          sizes={"living": {"walls": D("400")}}))
    assert (f["code"], f["amount"], f["data"]["values"]["surface"]) == ("ROOM.paint", D("120.00"), "walls")


# ---------------------------------------------------------------- keys, chips and the check ledger
def test_keys_are_stable_across_runs_and_unrelated_lines():
    lines = [line(1, "Carpet - replace", "Bedroom 2", "180", "SF", "900.00"),
             line(2, "Light fixture - R&R", "Bedroom 2", "2", "EA", "300.00")]
    words = [said("Bedroom 2", "Carpet has light staining. One light fixture.")]
    a = [f["key"] for f in flags(evaluate(lines, words))]
    b = [f["key"] for f in flags(evaluate(lines + [line(3, "Clean the windows", "Kitchen", "1", "EA", "20.00")], words))]
    assert a == b == ["2 bedroom|carpet|DOC-E:1", "2 bedroom|light|DOC-E:2"]


def test_items_the_report_never_describes_are_chips():
    res = evaluate([line(1, "Baseboard - R&R", "Bedroom 2", "40", "LF", "160.00")],
                   [said("Bedroom 2", "Carpet has light staining.")])
    assert flags(res) == [] and res["rooms"][0]["not_described"] == ["baseboard"]
    assert [(r["check_id"], r["outcome"]) for r in res["checks"]] == [("ROOM.not_described[2 bedroom]", "unable")]


def test_ledger_rows_say_pass_unable_or_na():
    res = evaluate([line(1, "Light fixture - R&R", "Bedroom 2", "1", "EA", "150.00"),
                    line(2, "Carpet - replace", "Bedroom 2", "180", "SF", "900.00")],
                   [said("Bedroom 2", "One light fixture. Carpet in the bedroom.")])
    rows = {r["check_id"]: r for r in room_rules.ledger_rows(res)}
    assert rows["ROOM.count"]["outcome"] == "pass"
    assert rows["ROOM.scope"]["outcome"] == "unable"
    assert rows["ROOM.scope"]["reason"] == ("Could not be told: Bedroom 2, carpet: The adjuster report names it without "
                                            "saying how damaged it is")
    assert rows["ROOM.overlap"]["outcome"] == "pass"
    assert (rows["ROOM.paint"]["outcome"], rows["ROOM.paint"]["reason"]) == ("na", room_rules.NA["ROOM.paint"])


# ---------------------------------------------------------------- a rules run on a stored claim
def _stored_claim(client, cid):  # noqa: F811
    login(client, "sam")
    assert client.post("/api/claims", json={"id": cid, "insured_name": "Rooms Check Holdings LLC",
                                             "loss_date": "2026-06-14"}).status_code == 200
    with SessionLocal() as db:
        e, ad = _doc(db, cid, "estimate", "estimate.pdf"), _doc(db, cid, "adjuster_report", "adjuster.pdf")
        db.flush()
        for n, (desc, qty, unit, price) in enumerate([("Carpet - replace", "180", "SF", "5.00"),
                                                      ("Light fixture - R&R", "2", "EA", "150.00")], 1):
            _row(db, e, "estimate", "line_items", n, {
                "code": {"value": str(n)}, "description": {"value": desc}, "room": {"value": "Bedroom 2"},
                "qty": {"value": qty}, "unit": {"value": unit}, "unit_price": {"value": price},
                "total": {"value": str(D(qty) * D(price))}})
        _row(db, ad, "adjuster", "damage_items", 1, {"location": {"value": "Bedroom 2"}, "component": {"value": "Carpet"},
                                                    "damage_type": {"value": "light staining near the closet"}})
        _row(db, ad, "adjuster", "damage_items", 2, {"location": {"value": "Bedroom 2"},
                                                    "component": {"value": "One light fixture"},
                                                    "damage_type": {"value": "water in the lens"}})
        db.commit()
        return e.id


def _room_findings(db, cid):
    return {f.code: f for f in db.scalars(select(Finding).where(Finding.claim_id == cid, Finding.code.like("ROOM.%")))}


def test_room_flags_in_a_rules_run(client, monkeypatch):  # noqa: F811
    cid = "CLM-ROOMS-1"
    est_doc = _stored_claim(client, cid)
    with SessionLocal() as db:  # off (the default): no room flag and no room row
        run_all(db, cid)
        db.commit()
        assert _room_findings(db, cid) == {}
        assert not any(c.check_id.startswith("ROOM.") for c in db.scalars(select(RuleCheck).where(RuleCheck.claim_id == cid)))
    monkeypatch.setattr(settings, "rooms", True)
    with SessionLocal() as db:
        run_all(db, cid)
        db.commit()
        got = _room_findings(db, cid)
        assert set(got) == {"ROOM.scope", "ROOM.count"}
        scope = got["ROOM.scope"]
        assert (scope.category, scope.stage_key, scope.status, scope.amount) == ("room", stage_key("estimate"), "open",
                                                                                D("900.00"))
        assert scope.id == finding_id(cid, "ROOM.scope", f"2 bedroom|carpet|{est_doc}:1")
        assert got["ROOM.count"].amount == D("150.00")
        # the carpet rule (EST.L10) still raises its own prompt; the room flag names it for the list to fold
        l10 = db.get(Finding, finding_id(cid, "EST.L10", f"{est_doc}:1"))
        assert l10 is not None and scope.data["supersedes"] == [l10.id]
        # one row in the review list (2 Dec, the user's choice): the carpet prompt steps back while the room flag stands
        assert (l10.status, l10.disposition["by"], l10.disposition["folded_into"]) == ("resolved", "system", scope.id)
        assert l10.disposition["reason"] == f"Raised room by room instead: {scope.title}"
        rows = {c.check_id: c.outcome for c in db.scalars(select(RuleCheck).where(RuleCheck.claim_id == cid))
                if c.check_id.startswith("ROOM.")}
        assert rows == {f"ROOM.scope[2 bedroom|carpet|{est_doc}:1]": "flag",
                        f"ROOM.count[2 bedroom|light|{est_doc}:2]": "flag", "ROOM.overlap": "pass", "ROOM.paint": "na"}
        l10_row = db.scalar(select(RuleCheck).where(RuleCheck.claim_id == cid, RuleCheck.check_id == "EST.L10"))
        assert (l10_row.outcome, l10_row.reason) == ("na", "Raised room by room against the adjuster report: "
                                                           + scope.title)
        # a reviewer's decision survives a re-run
        scope.status, scope.disposition = "accepted", {"by": "sam", "treatment": "review"}
        db.commit()
        run_all(db, cid)
        db.commit()
        db.refresh(scope)
        assert scope.status == "accepted"
    # switched off: the open room flag closes as no longer present, and the decided one keeps its decision
    monkeypatch.setattr(settings, "rooms", False)
    with SessionLocal() as db:
        run_all(db, cid)
        db.commit()
        got = _room_findings(db, cid)
        assert got["ROOM.scope"].status == "accepted"
        assert (got["ROOM.count"].status, got["ROOM.count"].disposition["by"]) == ("resolved", "system")
        # the room flag is no longer raised, so the carpet prompt is back
        assert db.get(Finding, finding_id(cid, "EST.L10", f"{est_doc}:1")).status == "open"


def test_a_room_flag_is_never_leakage():
    from app.api.settlement import LEAKAGE

    assert checks.CATEGORY not in LEAKAGE


# ---------------------------------------------------------------- alongside today's rules (plan step 3)
def test_photo_prompts_step_back_for_the_lines_rooms_v1_judged():
    from app.services.rules import adjuster as A
    from tests.test_v21_adjuster import _line as pline, _photo

    lines = [{**pline("Water heater replacement", "2"), "output_id": "OUT-1"},
             {**pline("Carpet - commercial grade, replace", "300", "SF"), "output_id": "OUT-2"},
             {**pline("Paint accent wall - 3 coats", "48", "SF"), "output_id": "OUT-3"},
             {**pline("Carpet - replace", "120", "SF"), "output_id": "OUT-4"}]
    photos = [_photo("P1", [("water heater", "none", [0.1, 0.1, 0.4, 0.5])], "A water heater in a utility room"),
              _photo("P2", [("carpet", "staining", [0.4, 0.4, 0.5, 0.5])])]

    def prompts(covered):
        return sorted((p["code"], p["refs"][0]["document_id"]) for p in A.scope_prompts(lines, photos, None, 2026, covered)
                      if p["outcome"] != "pass")

    assert [c for c, _ in prompts(None)] == ["PHO.count.water_heater", "PHO.scope.carpet", "PHO.scope.carpet",
                                             "PHO.scope.paint"]
    # rooms-v1 judged the heaters' count, the first carpet line and the paint coats: those prompts step back; the
    # carpet line it could not judge keeps its photo prompt
    assert [c for c, _ in prompts({"count": {"OUT-1"}, "scope": {"OUT-2"}, "paint": {"OUT-3"}})] == ["PHO.scope.carpet"]


def test_a_repair_or_replace_difference_rooms_v1_weighs_is_not_raised_twice():
    from app.services.rules.evidence import rooms_has_it

    line_ = {"kind": "estimate_line", "doc_type": "estimate", "refs": [{"document_id": "DOC-E", "output_id": "OUT-1"}]}
    report = {"kind": "damage_item", "doc_type": "adjuster_report", "refs": [{"output_id": "OUT-D1"}]}
    fnol = {"kind": "report", "doc_type": "fnol", "refs": [{"document_id": "DOC-F"}]}
    d = {"kind": "action", "a": 0, "b": 1}
    assert rooms_has_it(d, [line_, report], {"OUT-1"}) and rooms_has_it({**d, "a": 1, "b": 0}, [line_, report], {"OUT-1"})
    assert not rooms_has_it(d, [line_, report], {"OUT-9"})  # rooms-v1 did not judge this line
    assert not rooms_has_it(d, [line_, fnol], {"OUT-1"})  # the FNOL is no part of the room checks
    assert not rooms_has_it({**d, "kind": "extent"}, [line_, report], {"OUT-1"})  # another kind of difference
    assert not rooms_has_it(d, [line_, report], set())  # ROOMS off: nothing is judged
