"""Damage descriptions compared across documents (services/descriptions.py, desc-v1): what a sentence, an inventory
row and an estimate line say about an area and part, the groups they form, the differences the code finds, the
Descriptions API and the EVD.cross_doc review signal."""
from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import select

from app.db import SessionLocal, new_id
from app.eval import descriptions as evd
from app.models import AIOutput, Finding, Job
from app.services import descriptions as ds
from app.services.rules import run_all
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_build2 import _doc
from tests.test_evidence import _page

B = {"kind": "report", "document_id": "D1", "doc_type": "adjuster_report", "page": 1}


def _ms(text, doc="D1", t="adjuster_report"):
    return ds.text_mentions(text, {**B, "document_id": doc, "doc_type": t})


def test_the_fixture_file_yields_every_planted_difference_and_no_false_one():
    res = evd.run()
    assert res["recall"] == 1.0 and res["false"] == 0, (res["missed"], res["false_differences"])
    assert res["no_area"] == 0 and res["seconds"] < 1


def test_areas_sides_quantities_and_actions_as_written():
    assert [h[2] for h in ds.areas_in("Water in the stock room and the Sales Floor, then Bedroom 2")] == \
        ["stockroom", "sales floor", "bedroom 2"]
    assert ds.area_of_location("Sales floor - east wall") == ("sales floor", "Sales floor")
    assert ds.area_of_location("Mezzanine - north end")[0] == "mezzanine"
    assert ds.side_of("Sales floor - east wall") == "east" and ds.side_of("east and west walls") is None
    assert ds.heading_area("Room: Sales Floor") == ("sales floor", "Sales Floor")
    assert ds.heading_area("Office   Height: 9'") == ("office", "Office")
    assert ds.heading_area("Remove drywall in the office") is None and ds.heading_area("Office 1,200.00") is None
    assert ds.quantity("1,200 SF of LVP") == (Decimal("1200"), "SF") and ds.quantity("3 SQ")[1] == "SF"
    assert ds.quantity("3 SQ")[0] == 300 and ds.quantity("drywall to 4 ft") is None
    assert ds.action_of("R&R ceiling tile") == "replace" and ds.action_of("can be dried in place") == "repair"
    assert ds.action_of("They do not need to be replaced") == "repair" and ds.action_of("Paint walls") is None


def test_a_sentence_gives_each_listed_part_its_damage_and_its_own_quantity():
    ms = _ms("Water spread across the sales floor, soaking drywall, ceiling tiles and 1,200 SF of LVP flooring.")
    assert {(m.component, m.quantity) for m in ms} == {("wall", None), ("ceiling", None),
                                                       ("floor", (Decimal("1200"), "SF"))}
    ms = _ms("We measured 640 SF of stained ceiling tile and 200 LF of swollen baseboard in the stockroom.")
    assert {(m.component, m.quantity[0]) for m in ms} == {("ceiling", 640), ("baseboard_trim", 200)}
    assert {m.area for m in ms} == {"stockroom"}  # "sales floor" is an area, not a floor


def test_context_carries_the_area_and_the_part_to_the_next_sentence_of_its_paragraph():
    (a, b, c) = _ms("Stockroom ceiling tiles are heavily stained and sagging. Most of them have mould spots.")
    assert c.component == "ceiling" and c.area == "stockroom" and c.area_from == "sentence before"
    assert c.extent == ("50_90", "all")
    (m,) = _ms("Stockroom ceiling tiles are stained.\nMost of them have mould spots.")[1:]
    assert m.area is None and m.component is None  # a new paragraph: nothing carries over


def test_a_statement_shows_the_first_reading_of_its_damage_word():
    from app.vision import photo_claims as pc

    assert ds.damage_words(("water_staining", "soot_smoke_staining")) == ["staining"]  # not "soot" for a water stain
    assert ds.damage_words(("wet_saturated_material", "standing_water")) == ["wetness"]
    assert ds.damage_words(pc.WATER) == ["water damage"]
    assert ds.damage_words(()) == []


def test_an_inventory_row_shows_only_its_own_photo_claims():
    row = ds.Mention(kind="damage_item", document_id="D", doc_type="adjuster_report", text="DMG-02 Ceiling tiles", page=1,
                     component="ceiling", output_id="R2", label="DMG-02")
    sentence = ds.Mention(kind="report", document_id="D", doc_type="adjuster_report", text="The stockroom ceiling is stained.",
                          page=1, lines=["p1:L9"], component="ceiling")
    claim = {"photo": "P", "attribute": "severity", "asserted": "2", "component": "ceiling", "verdict": "supported"}
    res = [{**claim, "id": "A", "source": {"kind": "damage_item", "document_id": "D", "page": 1, "output_id": "R2"}},
           {**claim, "id": "B", "source": {"kind": "damage_item", "document_id": "D", "page": 1, "output_id": "R8"}},
           {**claim, "id": "C", "source": {"kind": "report", "document_id": "D", "page": 1, "lines": ["p1:L9"]}}]
    assert [r["output_id"] for r in ds._results_for(row, res)] == ["A"]  # not row R8's claims, not the sentence's
    assert [r["output_id"] for r in ds._results_for(sentence, res)] == ["C"]


def test_absence_conflicts_only_with_the_same_damage_and_drying_is_no_conflict():
    def diffs(*texts):
        ms = [m for i, t in enumerate(texts) for m in _ms(t, f"D{i}")]
        return [d["kind"] for t in ds.group(ms) for d in ds.differences(t)]
    assert diffs("Mould on the stockroom ceiling.", "No mould was found in the stockroom.") == ["presence"]
    assert diffs("Stained office ceiling.", "No soot was observed in the office.") == []
    assert diffs("Water damage in the utility room walls.", "No mould in the utility room.") == []
    assert diffs("Standing water in the stockroom.", "No standing water in the stockroom.") == []
    assert diffs("Minor staining on the east wall of the sales floor.",
                 "Most of the west wall of the sales floor is stained.") == []  # two walls
    assert diffs("Moderate swelling of the shelving.", "Severe swelling of the shelving.") == []  # one step


def _line_row(db, d, n, cells, top):
    db.add(AIOutput(id=new_id("OUT"), claim_id=d.claim_id, stage_key="estimate", document_id=d.id, output_type="line_item",
                    key=f"line_items[{n}]", content={"table": "line_items", "row": n, "cells": cells}, confidence=0.95,
                    source_refs=[{"document_id": d.id, "page": 1, "bbox": [0.1, top, 0.9, top + 0.03],
                                  "lines": [f"p1:L{n}"]}], model_metadata={"model": "test"}))


def _inventory(db, d, n, cells):
    db.add(AIOutput(id=new_id("OUT"), claim_id=d.claim_id, stage_key="adjuster", document_id=d.id,
                    output_type="line_item", key=f"damage_items[{n}]",
                    content={"table": "damage_items", "row": n, "cells": cells}, confidence=0.95,
                    source_refs=[{"document_id": d.id, "page": 3, "bbox": [0.1, 0.5, 0.9, 0.53], "lines": ["p3:L1"]}],
                    model_metadata={"model": "test"}))


def _settle_jobs(cid: str) -> None:
    """Teardown: this module's claim leaves no queued job behind. Its documents are stand-ins with no file, and later
    modules drain every queued job of the shared test database."""
    with SessionLocal() as db:
        for j in db.scalars(select(Job).where(Job.claim_id == cid, Job.status.in_(("queued", "running")))).all():
            j.status, j.message = "done", "test teardown"
        db.commit()


@pytest.fixture(scope="module")
def claim(client):  # noqa: F811
    login(client, "sam")
    cid = client.post("/api/claims", json={"id": "CLM-DSC", "insured_name": "Descriptions LLC",
                                           "loss_date": "2026-03-05"}).json()["id"]
    with SessionLocal() as db:
        ad, en, es = (_doc(db, cid, "adjuster_report", "adjuster.pdf"), _doc(db, cid, "engineering_report", "engineer.pdf"),
                      _doc(db, cid, "estimate", "estimate.pdf"))
        db.flush()
        _page(db, ad, 1, ["The entire east wall of the sales floor is peeling.",
                          "Stockroom ceiling tiles are heavily stained."])
        _page(db, ad, 3, ["DMG-04 Baseboards Sales floor perimeter Swelling moderate 445 LF"])
        _inventory(db, ad, 1, {"id": "DMG-04", "component": "Baseboards", "location": "Sales floor perimeter",
                               "damage_type": "Swelling", "severity": "moderate", "measured": "445 LF"})
        _page(db, en, 1, ["Only a small area of peeling was found at the base of the east wall of the sales floor.",
                          "The stockroom ceiling tiles show minor staining.",
                          "The baseboards on the sales floor can be dried in place."])
        _page(db, es, 1, ["Sales Floor", "B1 Remove and replace baseboard", "B2 Paint walls"])  # lines L1..L3
        _line_row(db, es, 2, {"code": "B1", "description": "Remove and replace baseboard", "qty": "445", "unit": "LF"},
                  0.10)
        db.commit()
    yield cid, {"ad": ad.id, "en": en.id, "es": es.id}
    _settle_jobs(cid)


def test_the_claim_file_gives_one_card_per_area_and_part_with_its_differences(claim):
    cid, ids = claim
    with SessionLocal() as db:
        view = ds.build(db, cid)
    cards = {c["key"]: c for c in view["cards"]}
    wall = cards["sales floor|wall|east"]
    assert wall["result"] == "differs" and [d["kind"] for d in wall["differences"]] == ["extent"]
    a, b = (wall["statements"][wall["differences"][0][k]] for k in ("a", "b"))
    assert {a["document_id"], b["document_id"]} == {ids["ad"], ids["en"]} and a["refs"][0]["lines"]
    assert [d["kind"] for d in cards["stockroom|ceiling|"]["differences"]] == ["severity"]
    base = cards["sales floor|baseboard_trim|"]
    assert [d["kind"] for d in base["differences"]] == ["action"]  # the estimate replaces what the engineer would dry
    kinds = {st["kind"] for st in base["statements"]}
    assert kinds == {"damage_item", "estimate_line", "report"}  # the inventory row's lines are no report sentence
    assert view["stats"]["differing"] == 3 and view["stats"]["seconds"] < 2


def test_the_rules_raise_one_review_signal_per_differing_card_and_the_api_lists_them(client, claim):  # noqa: F811
    cid, ids = claim
    with SessionLocal() as db:
        run_all(db, cid)
        db.commit()
        fs = db.scalars(select(Finding).where(Finding.claim_id == cid, Finding.code == "EVD.cross_doc")).all()
        assert len(fs) == 3 and all(f.amount is None and f.category == "scope" for f in fs)
        sev = {f.data["card"]: f.severity for f in fs}
        assert sev["stockroom|ceiling|"] == "low" and sev["sales floor|wall|east"] == "medium"
        assert all(f.source_refs and "review signal" in f.detail for f in fs)
    login(client, "sam")
    r = client.get(f"/api/claims/{cid}/descriptions")
    assert r.status_code == 200 and r.json()["stats"]["differing"] == 3
