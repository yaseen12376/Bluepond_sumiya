"""The discrepancies a person decides on the Supporting page (api/discrepancies.py, disc-v1, 1 Dec 2026): a photo
against the text about it, and documents that describe the damage, its cause or the reports differently. The findings
are planted on a test claim, so the listing, the order, the one-card-per-photo merge, the fallback for older rows and
who can act are checked without a model, a GPU or real claim data."""
from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal as D

import pytest

from app.db import SessionLocal
from app.models import Claim, Finding
from app.services import disc
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)

CID = "CLM-DISC1"
T0 = datetime(2026, 12, 1, 9, 0)
CARD_KEYS = {"id", "kind", "topic", "answer", "compare", "finding", "open", "stage", "stage_label", "stage_route", "can_act",
             "cant_show", "photo", "also"}

DOOR = {"document_id": "DOC-PH1", "filename": "door.jpg"}
STAIN = {"bbox": [0.42, 0.55, 0.47, 0.6], "severity": "minor", "description": "water stain on the lower door panel", "index": 0}


def _photo_text(topic: str, says: str, photo: dict, box: dict | None, note: str, why: str, **scope) -> dict:
    return disc.payload("photo_text", topic, disc.side("Estimate", "Estimate v2", text=says,
                                                       refs=[{"document_id": "DOC-EST", "page": 3, "lines": [12]}]),
                        disc.photo_side(photo, box, note=note, **scope), why)


def _text_text(topic: str, a: str, b: str, why: str, steps: list | None = None) -> dict:
    return disc.payload("text_text", topic, disc.side("FNOL", "fnol.pdf", text=a, refs=[{"document_id": "DOC-FNOL", "page": 1}]),
                        disc.side("Adjuster report", "report.pdf", text=b, refs=[{"document_id": "DOC-RPT", "page": 2}]), why, steps)


PLANTED = [  # id, code, stage, severity, amount, status, disposition-by, data
    ("D-01", "EVD.text_photo", "adjuster", "medium", None, "open", None,
     _photo_text("What the file says about this photo", "Replace the whole entry door", DOOR, STAIN, "One small stain",
                 "The photo differs from 1 statement(s) about it")),
    ("D-02", "EVD.scope_photo", "adjuster", "medium", None, "open", None,  # the same photo: one card with D-01
     _photo_text("Entry door replacement", "Entry door - R&R", DOOR, STAIN, "About 4% of the door", "Scope looks larger than "
                 "the damage shown", item_box=[0.3, 0.1, 0.7, 0.95], share=0.04, whole=True, item="door")),
    ("D-03", "PHO.scope.carpet", "adjuster", "high", "1840.00", "open", None,
     _photo_text("Carpet replacement", "Remove & replace carpet - whole room", {"document_id": "DOC-PH2", "filename": "den.jpg"},
                 {"bbox": [0.1, 0.7, 0.2, 0.8], "severity": "minor", "component": "carpet", "damage_type": "staining"},
                 "One small stain by the door", "The photos show limited carpet damage")),
    ("D-04", "ADJ.contradiction.cause", "adjuster", "high", None, "open", None,
     _text_text("Cause of loss", "A pipe burst under the sink", "Rain came in through the roof", "They name different causes")),
    ("D-05", "ADJ.expert_fee_vs_invoice", "adjuster", "medium", "1200.00", "open", None,
     _text_text("Expert fee", "Fee $3,400.00", "Invoice $4,600.00", "The invoice is $1,200.00 more than the fee in the report",
                [disc.step("Invoice", "4600.00"), disc.step("Fee in the report", "3400.00", "-"),
                 disc.step("Difference", "1200.00", "=", True)])),
    ("D-06", "EST.X03", "estimate", "medium", "300.00", "open", None,
     _text_text("Estimate of Loss", "Estimate of loss $12,300.00", "Estimate total $12,000.00", "They differ by $300.00")),
    # raised before disc-v1: no data.disc, so the card falls back to the finding's title, detail and refs
    ("D-07", "ADJ.rpt.date_of_loss", "adjuster", "low", None, "open", None, {"submitted": "3 May", "reference": "5 May"}),
    ("D-08", "ADJ.rpt.inspection", "ops", "low", None, "open", None, None),  # a stage no review permission covers
    ("D-09", "PHO.scope.dishwasher_overlap", "adjuster", "medium", None, "open", None, None),  # the estimate page's
    ("D-10", "FIN.duplicate.invoice", "supporting", "high", "900.00", "open", None, None),  # leakage stays in its groups
    ("D-11", "ADJ.scope_missing", "adjuster", "medium", None, "resolved", "system", None),  # the rules closed it: not shown
    ("D-12", "EVD.cross_doc", "adjuster", "medium", None, "resolved", "Sam Taylor",  # a person resolved it: decided
     _text_text("Kitchen cabinets", "Water damage to the base cabinets", "No damage to the cabinets", "They differ on whether "
                "the damage is there")),
    ("D-13", "ADJ.progress.roof", "adjuster", "low", None, "rejected", "Sam Taylor", None),
    ("D-14", "SOL.net", "sol", "high", "500.00", "open", None, None),  # elsewhere: counted, with a link
    ("D-15", "SOL.deductible", "sol", "medium", None, "under_review", None, None),
    ("D-16", "SET.letter.net", "settlement", "high", None, "open", None, None),
    ("D-17", "ICR.insured_name", "initial_review", "high", None, "open", None, None),
    ("D-18", "ICR.peril", "initial_review", "high", None, "accepted", "Sam Taylor", None),  # decided: not counted
]


@pytest.fixture(scope="module")
def planted(client):  # noqa: F811
    login(client, "hannah")
    r = client.post("/api/claims", json={"id": CID, "insured_name": "Discrepancy Co", "policy_number": "PN-DISC",
                                         "loss_date": "2026-03-05", "reported_amount": "20000.00"})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        for i, (fid, code, stage, sev, amount, status, by, data) in enumerate(PLANTED):
            db.add(Finding(id=fid, claim_id=CID, stage_key=stage, code=code, category="evidence", severity=sev,
                           title=f"Planted {code}", detail=f"Planted {code}: the detail", amount=D(amount) if amount else None,
                           source_refs=[{"document_id": "DOC-OLD", "page": 1}], data=data, origin="rule", rule_version="test",
                           status=status, disposition={"by": by, "reason": "Test"} if by else None,
                           created_at=T0 + timedelta(minutes=i)))
        db.commit()
    login(client, "sam")
    return client


def _get(c) -> dict:
    r = c.get(f"/api/claims/{CID}/discrepancies")
    assert r.status_code == 200, r.text
    return r.json()


def test_the_listing_order_and_merge(planted):
    v = _get(planted)
    # open: photo vs text first, then the worst, then the largest amount, then the oldest; the scope check of the
    # same photo rides on the text-photo card
    assert [x["id"] for x in v["open"]] == ["D-03", "D-01", "D-04", "D-05", "D-06", "D-07", "D-08"]
    assert [x["kind"] for x in v["open"]] == ["photo_text"] * 2 + ["text_text"] * 5
    assert [y["id"] for y in v["open"][1]["also"]] == ["D-02"] and all(not x["also"] for x in v["open"] if x["id"] != "D-01")
    # decided: a person's "resolved" stays; the rules' own resolve, the estimate-line overlap and leakage never show
    assert [x["id"] for x in v["decided"]] == ["D-12", "D-13"]
    shown = {x["id"] for x in v["open"] + v["decided"]} | {y["id"] for x in v["open"] for y in x["also"]}
    assert not shown & {"D-09", "D-10", "D-11", "D-14", "D-15", "D-16", "D-17", "D-18"}
    assert v["counts"] == {"photo_text": 2, "text_text": 5, "open": 7, "decided": 2, "open_findings": 8, "decided_findings": 2}
    assert all(set(x) == CARD_KEYS for x in v["open"] + v["decided"]) and v["locked"] is False


def test_both_sides_and_the_fallback(planted):
    v = {x["id"]: x for x in _get(planted)["open"]}
    door = v["D-01"]
    assert (door["topic"], door["answer"], door["photo"]) == ("What the file says about this photo",
                                                              "The photo differs from 1 statement(s) about it", "DOC-PH1")
    left, right = door["compare"]["left"], door["compare"]["right"]
    assert (left["role"], left["quote"], left["document_id"]) == ("Estimate", "Replace the whole entry door", "DOC-EST")
    assert right["photo"]["box"] == STAIN["bbox"] and right["quote"] == "Water stain on the lower door panel"
    assert right["refs"] == [{"document_id": "DOC-PH1", "page": 1, "bbox": STAIN["bbox"], "observation": 0}]
    scope = door["also"][0]["compare"]["right"]["photo"]
    assert (scope["item_box"], scope["share"], scope["whole"], scope["item"]) == ([0.3, 0.1, 0.7, 0.95], 0.04, True, "door")
    # what a photo cannot show is said on the photo cards only
    assert door["cant_show"].startswith("A photo shows only what is in frame") and v["D-04"]["cant_show"] is None
    fee = v["D-05"]
    assert [s["label"] for s in fee["compare"]["steps"]] == ["Invoice", "Fee in the report", "Difference"]
    assert fee["finding"]["amount"] == "1200.00" and fee["stage_label"] == "Adjuster Findings"
    assert (v["D-06"]["stage_label"], v["D-06"]["stage_route"]) == ("Estimate Review & Reconciliation", "estimate")
    # an older row has no sides: the card answers with the finding's title and keeps its refs and ledger data
    old = v["D-07"]
    assert (old["compare"], old["answer"], old["topic"]) == (None, "Planted ADJ.rpt.date_of_loss", "Planted ADJ.rpt.date_of_loss")
    assert old["finding"]["refs"] == [{"document_id": "DOC-OLD", "page": 1}] and old["finding"]["data"]["submitted"] == "3 May"
    assert (old["stage"], old["stage_label"], old["stage_route"]) == ("adjuster", "Adjuster Findings", "adjuster")


def test_the_brief_card_of_a_discrepancy_opens_it_on_supporting(planted):
    cards = planted.get(f"/api/claims/{CID}/insights").json()
    by_code = {c["code"]: c for c in cards}
    contra = next(c for k, c in by_code.items() if k.startswith("ADJ.contradiction"))
    assert contra["disc_id"] == "D-04"
    assert all(c["disc_id"] is None for k, c in by_code.items() if k.startswith(("SOL.", "SET.", "ICR.", "FIN.")))


def test_elsewhere_counts_the_differences_on_their_own_pages(planted):
    assert _get(planted)["elsewhere"] == [
        {"label": "Statement of loss", "count": 2, "stage": "sol", "stage_label": "Statement of Loss", "stage_route": "sol"},
        {"label": "Settlement letter", "count": 1, "stage": "settlement", "stage_label": "Settlement & Closure",
         "stage_route": "settlement"},
        {"label": "Initial review checks", "count": 1, "stage": "initial_review", "stage_label": "Initial Claim Review",
         "stage_route": "initial-review"}]


def test_can_act_mirrors_the_disposition_endpoint(planted):
    v = {x["id"]: x for x in _get(planted)["open"]}
    assert all(x["can_act"] for k, x in v.items() if k != "D-08")
    assert v["D-08"]["can_act"] is False  # no review permission covers stage "ops" ...
    r = planted.post("/api/findings/D-08/disposition", json={"status": "rejected", "reason": "Not a difference"})
    assert r.status_code == 403  # ... and the endpoint says the same
    with SessionLocal() as db:
        db.get(Claim, CID).locked = True
        db.commit()
    try:
        v = _get(planted)
        assert v["locked"] is True and not any(x["can_act"] for x in v["open"] + v["decided"])
        assert planted.post("/api/findings/D-06/disposition", json={"status": "accepted", "reason": "Totals agree"}).status_code == 423
    finally:
        with SessionLocal() as db:
            db.get(Claim, CID).locked = False
            db.commit()


def test_a_decision_moves_the_card_once_every_reading_on_it_is_decided(planted):
    r = planted.post("/api/findings/D-06/disposition", json={"status": "accepted", "reason": "The estimate total is the one"})
    assert r.status_code == 200, r.text
    v = _get(planted)
    assert "D-06" not in {x["id"] for x in v["open"]} and "D-06" in {x["id"] for x in v["decided"]}
    assert (v["counts"]["open"], v["counts"]["decided"]) == (6, 3)
    # the scope reading of the door photo decided, its text reading still open: the card keeps its place, the decided
    # reading stays inside it with its decision (it does not jump down the list or out of the card)
    assert planted.post("/api/findings/D-02/disposition", json={"status": "rejected", "reason": "The whole door is warped"}).status_code == 200
    v = _get(planted)
    assert [x["id"] for x in v["open"]] == ["D-03", "D-01", "D-04", "D-05", "D-07", "D-08"]
    assert [(y["id"], y["open"], y["finding"]["status"]) for y in v["open"][1]["also"]] == [("D-02", False, "rejected")]
    assert "D-02" not in {x["id"] for x in v["decided"]}
    assert (v["counts"]["open"], v["counts"]["open_findings"], v["counts"]["decided_findings"]) == (6, 6, 4)
    # the text reading decided too: the whole card moves to the decided list, both readings on it
    assert planted.post("/api/findings/D-01/disposition", json={"status": "accepted", "reason": "A new door is needed"}).status_code == 200
    v = _get(planted)
    assert "D-01" not in {x["id"] for x in v["open"]}
    assert [(x["id"], [y["id"] for y in x["also"]]) for x in v["decided"]][:2] == [("D-01", ["D-02"]), ("D-06", [])]
    # reopened one at a time: back in its place, an open reading leading
    assert planted.post("/api/findings/D-02/disposition", json={"status": "open", "reason": "Reopened for the test"}).status_code == 200
    v = _get(planted)
    assert [x["id"] for x in v["open"]][:2] == ["D-03", "D-02"] and [y["id"] for y in v["open"][1]["also"]] == ["D-01"]
    assert planted.post("/api/findings/D-01/disposition", json={"status": "open", "reason": "Reopened for the test"}).status_code == 200
    door = next(x for x in _get(planted)["open"] if x["id"] == "D-01")
    assert [(y["id"], y["open"]) for y in door["also"]] == [("D-02", True)]


TOPIC = "CLM-DISC2"


def test_one_card_per_topic_between_documents(planted):
    """The report check and the report-to-report check both raise "Date of loss: 18 Sep against 17 Sep": one card, the
    worse reading leading, each still decided on its own. Another stage's card on the same topic stays apart."""
    login(planted, "hannah")
    r = planted.post("/api/claims", json={"id": TOPIC, "insured_name": "Topic Co", "policy_number": "PN-TOPIC",
                                          "loss_date": "2026-09-18", "reported_amount": "9000.00"})
    assert r.status_code == 200, r.text
    rows = [("T-01", "ADJ.progress.date_of_loss", "adjuster", "low", "Date of loss", "Date of loss moved from 2026-09-18 to 2026-09-17."),
            ("T-02", "ADJ.rpt.circumstances", "adjuster", "medium", "Date of loss", "FNOL gives 2026-09-18; the report gives 2026-09-17."),
            ("T-03", "EST.X03", "estimate", "medium", "Date  of LOSS", "The estimate's date differs"),  # another stage: apart
            ("T-04", "ADJ.rpt.cause", "adjuster", "high", "Cause of loss", "They name different causes")]
    with SessionLocal() as db:
        for i, (fid, code, stage, sev, topic, why) in enumerate(rows):
            db.add(Finding(id=fid, claim_id=TOPIC, stage_key=stage, code=code, category="evidence", severity=sev, title=why,
                           data=_text_text(topic, "18 Sep", "17 Sep", why), origin="rule", rule_version="test", status="open",
                           created_at=T0 + timedelta(minutes=i)))
        db.commit()
    login(planted, "sam")
    v = planted.get(f"/api/claims/{TOPIC}/discrepancies").json()
    assert [(x["id"], [y["id"] for y in x["also"]]) for x in v["open"]] == [("T-04", []), ("T-02", ["T-01"]), ("T-03", [])]
    assert v["counts"] == {"photo_text": 0, "text_text": 3, "open": 3, "decided": 0, "open_findings": 4, "decided_findings": 0}
    # the leading reading decided: the open one leads the card, which keeps its place; the decided one stays on it
    assert planted.post("/api/findings/T-02/disposition", json={"status": "accepted", "reason": "The report date is right"}).status_code == 200
    v = planted.get(f"/api/claims/{TOPIC}/discrepancies").json()
    assert [(x["id"], [(y["id"], y["open"]) for y in x["also"]]) for x in v["open"]] == [
        ("T-04", []), ("T-01", [("T-02", False)]), ("T-03", [])]
    assert v["decided"] == [] and (v["counts"]["open_findings"], v["counts"]["decided_findings"]) == (3, 1)  # "1 of 4"
