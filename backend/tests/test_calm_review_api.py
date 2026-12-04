"""Calm review (1 Dec 2026): an accept takes one click and no reason, a group of findings that share a reason is decided
at once and undone at once, and every stage has one count (open, decided, total) that the tracker, the page and the
sign-off bar all read. Findings and readings are planted on a test claim: no model, no GPU, no real claim data."""
from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal as D

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.models import AIOutput, AuditEvent, Claim, Document, Finding
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)

CID = "CLM-CALM1"
T0 = datetime(2026, 12, 1, 9, 0)

PLANTED = [  # id, stage, code, severity, amount, status, decided by
    ("K-01", "supporting", "FIN.price.over", "medium", "120.00", "open", None),
    ("K-02", "supporting", "FIN.price.over", "medium", "80.00", "open", None),
    ("K-03", "supporting", "FIN.price.over", "medium", "40.00", "under_review", None),  # waiting for information: open
    ("K-04", "supporting", "FIN.duplicate.invoice", "high", "900.00", "open", None),
    ("K-05", "supporting", "STD.water.source", "medium", None, "resolved", "system"),  # the rules closed it: neither
    ("K-06", "supporting", "FIN.payment_unverified", "high", None, "resolved", "Sam Taylor"),  # a person did: decided
    ("K-07", "ops", "OPS.check", "low", None, "open", None),  # no review permission covers stage "ops"
    ("K-08", "estimate", "EST.X01", "blocker", "300.00", "open", None),
]
READINGS = [  # id, stage, review status, needs review
    ("R-01", "supporting", "unreviewed", True),
    ("R-02", "supporting", "accepted", True),  # a person reviewed it: decided
    ("R-03", "supporting", "superseded", True),  # a newer reading replaced it: neither
    ("R-04", "supporting", "unreviewed", False),  # never needed a person: neither
]


@pytest.fixture(scope="module")
def planted(client):  # noqa: F811
    login(client, "hannah")
    r = client.post("/api/claims", json={"id": CID, "insured_name": "Calm Co", "policy_number": "PN-CALM",
                                         "loss_date": "2026-03-05", "reported_amount": "20000.00"})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        for i, (fid, stage, code, sev, amount, status, by) in enumerate(PLANTED):
            db.add(Finding(id=fid, claim_id=CID, stage_key=stage, code=code, category="price", severity=sev,
                           title=f"Planted {code}", detail="Planted", amount=D(amount) if amount else None, source_refs=[],
                           origin="rule", rule_version="test", status=status,
                           disposition={"by": by, "reason": "Planted"} if by else None, created_at=T0 + timedelta(minutes=i)))
        for oid, stage, review, needs in READINGS:
            db.add(AIOutput(id=f"{CID}-{oid}", claim_id=CID, stage_key=stage, output_type="extraction", key=oid, content={},
                            review_status=review, needs_review=needs))
        db.commit()
    login(client, "sam")
    return client


def _counts(c, stage: str) -> tuple[int, int, int, bool]:
    s = next(x for x in c.get(f"/api/claims/{CID}").json()["stages"] if x["key"] == stage)
    return s["open_items"], s["decided_items"], s["total_items"], s["blocker"]


def _status(*ids: str) -> list[str]:
    with SessionLocal() as db:
        return [db.get(Finding, i).status for i in ids]


def _audits(fid: str) -> list[AuditEvent]:
    with SessionLocal() as db:
        return list(db.scalars(select(AuditEvent).where(AuditEvent.finding_id == fid, AuditEvent.action == "finding.dispositioned")
                               .order_by(AuditEvent.id)))


def _group(c, ids: list[str], status: str, reason: str = ""):
    return c.post(f"/api/claims/{CID}/findings/disposition", json={"ids": ids, "status": status, "reason": reason})


# ---------------------------------------------------------------- one count
def test_one_count_per_stage(planted):
    # open: 1 reading waiting + 4 open findings (one waiting for information); decided: 1 reading + 1 finding a person
    # resolved. The rules' own resolve, the superseded reading and the reading nobody needed are neither.
    assert _counts(planted, "supporting") == (5, 2, 7, False)
    assert _counts(planted, "estimate") == (1, 0, 1, True)  # an open blocker
    assert _counts(planted, "sol") == (0, 0, 0, False)


def test_readings_to_check_add_up_to_the_open_readings(planted):
    # the rows of a stage's "Readings to check" group: only R-01 waits for a person (no document: a claim-level row)
    stages = {x["key"]: x for x in planted.get(f"/api/claims/{CID}").json()["stages"]}
    assert stages["supporting"]["readings"] == [{"document_id": None, "filename": None, "n": 1, "kinds": {"extraction": 1}}]
    assert stages["estimate"]["readings"] == [] and stages["sol"]["readings"] == []


# ---------------------------------------------------------------- accept in one click
def test_an_accept_needs_no_reason_and_stores_none(planted):
    r = planted.post("/api/findings/K-01/disposition", json={"status": "accepted"})
    assert r.status_code == 200, r.text
    d = r.json()["disposition"]
    assert (r.json()["status"], d["reason"], d["treatment"], d["amount"]) == ("accepted", None, None, None)  # nothing deducted
    assert _audits("K-01")[-1].reason is None  # never an empty quote
    assert _counts(planted, "supporting") == (4, 3, 7, False)  # the total stays: one item moved from open to decided
    # Undo puts it back as it was
    assert planted.post("/api/findings/K-01/disposition", json={"status": "open", "reason": "Undone"}).status_code == 200
    assert _status("K-01") == ["open"] and _counts(planted, "supporting") == (5, 2, 7, False)


def test_every_other_decision_keeps_its_reason(planted):
    for body in ({"status": "rejected"}, {"status": "rejected", "reason": "  no "}, {"status": "waived", "reason": ""},
                 {"status": "under_review"}, {"status": "open"}, {"status": "dismissed", "reason": "x"}):
        assert planted.post("/api/findings/K-02/disposition", json=body).status_code == 400, body
    assert _status("K-02") == ["open"]


def test_accept_and_deduct_needs_a_reason_only_when_the_amount_changes(planted):
    url = "/api/findings/K-04/disposition"
    r = planted.post(url, json={"status": "accepted", "treatment": "adjust", "amount": "650.00"})
    assert r.status_code == 400 and "amount differs" in r.json()["detail"]
    r = planted.post(url, json={"status": "accepted", "treatment": "adjust", "amount": "900.00"})
    assert r.status_code == 200, r.text
    assert (r.json()["disposition"]["treatment"], r.json()["disposition"]["amount"]) == ("adjust", "900.00")
    assert planted.post(url, json={"status": "open", "reason": "Undone"}).status_code == 200
    r = planted.post(url, json={"status": "accepted", "treatment": "adjust", "amount": "650.00", "reason": "Two of three charges"})
    assert r.status_code == 200 and r.json()["disposition"]["amount"] == "650.00"
    assert planted.post(url, json={"status": "open", "reason": "Undone"}).status_code == 200


# ---------------------------------------------------------------- group decisions
def test_accept_all_decides_each_open_finding_and_skips_the_rest(planted):
    n0 = {i: len(_audits(i)) for i in ("K-01", "K-02", "K-03", "K-06", "K-07")}
    r = _group(planted, ["K-01", "K-02", "K-03", "K-06", "K-07", "NOPE", "K-01"], "accepted")
    assert r.status_code == 200, r.text
    v = r.json()
    assert [f["id"] for f in v["done"]] == ["K-01", "K-02", "K-03"] and all(f["status"] == "accepted" for f in v["done"])
    assert v["before"] == {"K-01": "open", "K-02": "open", "K-03": "under_review"}
    assert v["skipped"] == [{"id": "K-06", "why": "Already decided"}, {"id": "K-07", "why": "Your role cannot decide this item"},
                            {"id": "NOPE", "why": "Not on this claim"}]
    assert all(f["disposition"]["reason"] is None and f["disposition"]["treatment"] is None for f in v["done"])
    # one audit row per finding, tied by the group id; nothing written for the skipped ones
    rows = [_audits(i)[-1] for i in ("K-01", "K-02", "K-03")]
    assert all(len(_audits(i)) == n0[i] + 1 for i in ("K-01", "K-02", "K-03"))
    assert {a.correlation_id for a in rows} == {v["group"]} and v["group"].startswith("GRP-")
    assert all(len(_audits(i)) == n0[i] for i in ("K-06", "K-07"))
    assert _counts(planted, "supporting") == (2, 5, 7, False)
    # the group's Undo: each back to the state it had, through the same route
    back: dict[str, list[str]] = {}
    for fid, was in v["before"].items():
        back.setdefault(was, []).append(fid)
    for was, ids in back.items():
        assert _group(planted, ids, was, "Undone").status_code == 200
    assert _status("K-01", "K-02", "K-03") == ["open", "open", "under_review"]
    assert _counts(planted, "supporting") == (5, 2, 7, False)
    with SessionLocal() as db:
        assert all(db.get(Finding, i).disposition is None for i in ("K-01", "K-02"))  # reopened: no decision left


def test_reject_all_takes_one_reason_for_every_finding(planted):
    assert _group(planted, ["K-01", "K-02"], "rejected").status_code == 400
    assert _group(planted, ["K-01", "K-02"], "rejected", " ok ").status_code == 400
    r = _group(planted, ["K-01", "K-02"], "rejected", "Priced at the agreed contract rate")
    assert r.status_code == 200, r.text
    assert {(f["status"], f["disposition"]["reason"]) for f in r.json()["done"]} == {("rejected", "Priced at the agreed contract rate")}
    assert {_audits(i)[-1].reason for i in ("K-01", "K-02")} == {"Priced at the agreed contract rate"}
    assert _group(planted, ["K-01", "K-02"], "open", "Undone").status_code == 200


def test_an_undo_never_overwrites_a_later_decision(planted):
    # one item accepted, then someone rejects it before the Undo is clicked: the Undo leaves it as they left it
    assert planted.post("/api/findings/K-01/disposition", json={"status": "accepted"}).status_code == 200
    assert planted.post("/api/findings/K-01/disposition", json={"status": "open", "reason": "Second look"}).status_code == 200
    assert planted.post("/api/findings/K-01/disposition", json={"status": "rejected", "reason": "Contract rate"}).status_code == 200
    r = planted.post("/api/findings/K-01/disposition", json={"status": "open", "reason": "Undone", "expect": "accepted"})
    assert r.status_code == 409 and _status("K-01") == ["rejected"]
    assert planted.post("/api/findings/K-01/disposition", json={"status": "open", "reason": "Undone", "expect": "rejected"}).status_code == 200
    # a group: the one changed since is skipped, the rest go back
    assert _group(planted, ["K-01", "K-02"], "accepted").status_code == 200
    assert planted.post("/api/findings/K-02/disposition", json={"status": "open", "reason": "Second look"}).status_code == 200
    r = planted.post(f"/api/claims/{CID}/findings/disposition", json={"ids": ["K-01", "K-02"], "status": "open", "reason": "Undone",
                                                                     "expect": "accepted"})
    assert r.status_code == 200, r.text
    assert [f["id"] for f in r.json()["done"]] == ["K-01"] and r.json()["skipped"] == [{"id": "K-02", "why": "Changed since"}]
    assert _status("K-01", "K-02") == ["open", "open"]


def test_the_group_route_refuses_what_it_cannot_do(planted):
    assert _group(planted, [], "accepted").status_code == 400
    assert _group(planted, ["K-01"], "confirmed").status_code == 400  # v2.1 names only: no hidden deduction
    assert _group(planted, ["K-01"] * 2 + [f"X-{i}" for i in range(501)], "accepted").status_code == 400
    assert _group(planted, ["K-07"], "accepted").status_code == 403  # every one outside the person's role
    assert _group(planted, ["K-06", "NOPE"], "accepted").status_code == 409  # nothing left to decide
    assert _group(planted, ["K-01"], "open", "Undone").status_code == 409  # already open
    with SessionLocal() as db:
        db.get(Claim, CID).locked = True
        db.commit()
    try:
        assert _group(planted, ["K-01"], "accepted").status_code == 423
    finally:
        with SessionLocal() as db:
            db.get(Claim, CID).locked = False
            db.commit()
    assert _status("K-01", "K-02", "K-03", "K-04") == ["open", "open", "under_review", "open"]


def test_photo_reasons_say_where_each_finding_is_decided(planted):  # noqa: F811
    """Photos (2 Dec 2026): the tied list groups photos by reason and links each reason to where it is decided, so every
    reason carries its finding's stage, and `disc` when it is a discrepancy, decided on Supporting."""
    c, cid = planted, "CLM-CALM2"
    login(c, "hannah")
    r = c.post("/api/claims", json={"id": cid, "insured_name": "Calm Photos", "policy_number": "PN-CALM2",
                                    "loss_date": "2026-03-05", "reported_amount": "1000.00"})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        db.add(Document(id="DOC-CALM2-IMG", claim_id=cid, filename="ceiling.jpg", sha256="0" * 64, size=1, kind="image",
                        storage_path="planted"))
        for fid, code, title in [("K-P1", "PHOTO.captured_before_loss", "Photo dated before the loss: ceiling.jpg"),
                                 ("K-P2", "PHO.count.chairs", "The photos show 3 chairs, the estimate 5")]:
            db.add(Finding(id=fid, claim_id=cid, stage_key="adjuster", code=code, category="photo", severity="medium",
                           title=title, detail="Planted", source_refs=[{"document_id": "DOC-CALM2-IMG", "page": 1}],
                           origin="rule", rule_version="test", status="open", created_at=T0))
        db.commit()
    login(c, "sam")
    got = {f["finding_id"]: f for x in c.get(f"/api/claims/{cid}/photos/relevant").json()["items"] for f in x["findings"]}
    assert (got["K-P1"]["stage"], got["K-P1"]["disc"]) == ("adjuster", False)  # decided in the Adjuster list
    assert (got["K-P2"]["stage"], got["K-P2"]["disc"]) == ("adjuster", True)  # a photo-vs-text card on Supporting


def test_adjuster_inventory_items_count_until_someone_decides(planted):  # noqa: F811
    """Each inventory item of the adjuster report is open until a person decides it (2 Dec 2026). "Needs evidence" is a
    decision too (the user's choice); withdrawing a decision opens the item again."""
    c = planted
    assert _counts(c, "adjuster")[:3] == (0, 0, 0)
    with SessionLocal() as db:
        db.add(Document(id="DOC-CALM-ADJ", claim_id=CID, filename="adjuster.pdf", sha256="sha-calm-adj", size=1, kind="pdf",
                        storage_path="x", page_count=1, doc_type="adjuster_report", doc_type_confidence=0.99, status="processed"))
        db.flush()  # the document first: the readings reference it
        for n, (item, comp) in enumerate([("DMG-01", "Drywall"), ("DMG-02", "Carpet"), ("DMG-03", "Base cabinet")], 1):
            db.add(AIOutput(id=f"{CID}-INV-{n}", claim_id=CID, stage_key="adjuster", document_id="DOC-CALM-ADJ", output_type="line_item",
                            key=f"damage_items[{n}]", content={"table": "damage_items", "row": n, "cells": {"id": item, "component": comp}},
                            confidence=0.95, source_refs=[{"page": 1}], review_status="unreviewed", needs_review=False))
        db.commit()
    assert _counts(c, "adjuster")[:3] == (3, 0, 3)

    def decide(subject: str, decision: str, rationale: str | None = None):
        r = c.post(f"/api/claims/{CID}/decisions", json={"stage": "adjuster", "subject": subject, "decision": decision, "rationale": rationale})
        assert r.status_code == 200, r.text

    decide("item:DMG-01", "confirmed")
    decide("item:DMG-02", "needs_evidence", "Need the moisture log")
    assert _counts(c, "adjuster")[:3] == (1, 2, 3)  # needs evidence counts as decided
    decide("item:DMG-01", "clear")
    assert _counts(c, "adjuster")[:3] == (2, 1, 3)  # withdrawn: open again
