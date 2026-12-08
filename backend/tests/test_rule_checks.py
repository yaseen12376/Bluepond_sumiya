"""Estimate > Rule Checks (the client's prototype, 7 Dec 2026): the ten legacy rules as categories of flagged line items,
and a reviewer's work on them kept as corrections. Machine values are never overwritten, Delete only hides (with a
reason), the status is the finding's own decision, and every change writes an audit row."""
from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select

from app.db import SessionLocal
from app.models import AuditEvent, Claim, Finding, RuleCheckEdit
from app.api.rulechecks import leakage
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_v21_estimate import _estimate

CID = "CLM-RC1"


def _rc(client):  # noqa: F811
    r = client.get(f"/api/claims/{CID}/rule-checks")
    assert r.status_code == 200, r.text
    return r.json()


def _cat(d, code):
    return next(c for c in d["categories"] if c["code"] == code)


def _actions(fid):
    with SessionLocal() as db:
        return [e.action for e in db.scalars(select(AuditEvent).where(AuditEvent.finding_id == fid).order_by(AuditEvent.id))]


def test_leakage_math_is_exact():
    assert leakage({"status": "Acceptable", "total": "500.00", "leak": "500.00"}) == Decimal("0")
    assert leakage({"status": "Pending", "total": "20000.00", "corrected_amount": "12500.50", "leak": "20000.00"}) == Decimal("7499.50")
    assert leakage({"status": "Potential", "total": "100.00", "corrected_amount": "150.00"}) == Decimal("0")  # never below 0
    assert leakage({"status": "Potential", "leak": "33.33"}) == Decimal("33.33")


def test_rule_checks_list_machine_items_as_read(client):  # noqa: F811
    _estimate(client, CID)
    d = _rc(client)
    assert [c["code"] for c in d["categories"]] == [f"EST.L{n:02d}" for n in range(1, 11)]
    assert d["can_edit"] is True and d["statuses"] == ["Potential", "Acceptable", "Pending"]
    big = _cat(d, "EST.L01")
    assert big["name"] == "Large Exposure Line Items" and big["count"] == 1 and big["status"] == "Pending"
    assert big["alert"] and "$10,000" in big["alert"]
    item = big["items"][0]
    assert item["kind"] == "machine" and item["status"] == "Pending" and item["total"] == "20000.00"
    assert item["description"].endswith("Roof structure repair") and item["refs"]
    assert item["corrected_amount"] is None and item["corrected"] == {} and item["comments"] == []
    assert item["leakage"] == "0.00"  # nothing until a reviewer sets a Corrected Amount
    empty = _cat(d, "EST.L05")
    assert empty["count"] == 0 and empty["status"] == "Draft" and empty["alert"] is None and empty["leakage"] == "0.00"


def test_correct_status_comment_hide_restore(client):  # noqa: F811
    login(client, "sam")
    item = _cat(_rc(client), "EST.L01")["items"][0]
    fid, base = item["id"], item["leak"]

    # a Corrected Amount and a corrected section sit beside the machine values
    r = client.patch(f"/api/claims/{CID}/rule-checks/items/{fid}", json={"values": {"section": "Roof"}, "corrected_amount": "12000.00"})
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["corrected_amount"] == "12000.00" and got["leakage"] == "8000.00"
    assert got["section"] == "Roof" and got["corrected"]["section"]["machine"] == "Kitchen"
    with SessionLocal() as db:
        f = db.get(Finding, fid)
        assert f.status == "open" and f.amount is None and base is None  # the finding is untouched (a large line is no leakage by itself)
    assert client.patch(f"/api/claims/{CID}/rule-checks/items/{fid}", json={"corrected_amount": "-1"}).status_code == 400
    assert client.patch(f"/api/claims/{CID}/rule-checks/items/{fid}", json={"values": {"code": "9"}}).status_code == 400

    # status: Acceptable and Pending need a note; Potential carries the item's leakage as confirmed
    assert client.post(f"/api/claims/{CID}/rule-checks/status", json={"ids": [fid], "status": "Acceptable"}).status_code == 400
    assert client.post(f"/api/claims/{CID}/rule-checks/status", json={"ids": [fid], "status": "Maybe", "reason": "xyz"}).status_code == 400
    r = client.post(f"/api/claims/{CID}/rule-checks/status", json={"ids": [fid], "status": "Potential"})
    assert r.status_code == 200 and r.json()["changed"] == 1
    with SessionLocal() as db:
        f = db.get(Finding, fid)
        assert f.status == "accepted" and f.disposition["amount"] == "8000.00" and f.disposition["treatment"] is None
    # correcting a Potential item updates the confirmed amount with it
    client.patch(f"/api/claims/{CID}/rule-checks/items/{fid}", json={"corrected_amount": "15000.00"})
    with SessionLocal() as db:
        assert db.get(Finding, fid).disposition["amount"] == "5000.00"
    big = _cat(_rc(client), "EST.L01")
    assert big["status"] == "Reviewed" and big["counts"] == {"Potential": 1, "Acceptable": 0, "Pending": 0} and big["leakage"] == "5000.00"

    # comments are kept in order, with who wrote them
    assert client.post(f"/api/claims/{CID}/rule-checks/items/{fid}/comments", json={"text": "  "}).status_code == 400
    r = client.post(f"/api/claims/{CID}/rule-checks/items/{fid}/comments", json={"text": "Roof quote checked"})
    assert r.status_code == 200 and [c["text"] for c in r.json()["comments"]] == ["Roof quote checked"]
    assert r.json()["comments"][0]["by"] == "Sam Taylor"

    # Delete hides with a reason; Restore shows it again; the decision stays
    assert client.post(f"/api/claims/{CID}/rule-checks/hide", json={"ids": [fid], "reason": ""}).status_code == 400
    assert client.post(f"/api/claims/{CID}/rule-checks/hide", json={"ids": [fid], "reason": "Duplicate of the roof line"}).json()["changed"] == 1
    big = _cat(_rc(client), "EST.L01")
    assert big["count"] == 0 and big["hidden"] == 1 and big["items"][0]["hidden"] is True and big["leakage"] == "0.00"
    assert client.post(f"/api/claims/{CID}/rule-checks/hide", json={"ids": [fid], "hidden": False}).json()["changed"] == 1
    assert _cat(_rc(client), "EST.L01")["items"][0]["status"] == "Potential"
    assert _actions(fid) == ["rulecheck.item_corrected", "finding.dispositioned", "rulecheck.item_corrected", "finding.dispositioned",
                             "rulecheck.comment_added", "rulecheck.item_hidden", "rulecheck.item_restored"]


def test_add_line_item_and_delete_an_open_one(client):  # noqa: F811
    login(client, "sam")
    bad = client.post(f"/api/claims/{CID}/rule-checks/items", json={"rule": "EST.L99", "description": "x"})
    assert bad.status_code == 400
    r = client.post(f"/api/claims/{CID}/rule-checks/items", json={"rule": "EST.L05", "description": "Vendor office fee", "page": 3,
                                                                  "rcv": "1,850.00", "acv": "1850", "leak": "1850.00",
                                                                  "corrected_amount": "0"})
    assert r.status_code == 200, r.text
    it = r.json()
    assert it["kind"] == "person" and it["rule"] == "EST.L05" and it["total"] == "1850.00" and it["status"] == "Pending"
    assert it["leakage"] == "1850.00" and it["page"] == 3
    cat = _cat(_rc(client), "EST.L05")
    assert cat["count"] == 1 and cat["status"] == "Pending" and cat["alert"] is None
    # a person's item still open, deleted: resolved as no issue with the same reason, so nothing stays open unseen
    client.post(f"/api/claims/{CID}/rule-checks/hide", json={"ids": [it["id"]], "reason": "Entered by mistake"})
    with SessionLocal() as db:
        f = db.get(Finding, it["id"])
        assert f.status == "rejected" and f.disposition["reason"] == "Entered by mistake" and f.code == "EST.manual"
        assert db.get(RuleCheckEdit, it["id"]).hidden_reason == "Entered by mistake"
    assert _actions(it["id"]) == ["rulecheck.item_added", "finding.dispositioned", "rulecheck.item_hidden"]


def test_locked_claim_and_other_claims_are_refused(client):  # noqa: F811
    login(client, "sam")
    fid = _cat(_rc(client), "EST.L01")["items"][0]["id"]
    assert client.patch("/api/claims/CLM-V21E/rule-checks/items/" + fid, json={"corrected_amount": "1"}).status_code in (404, 423)
    with SessionLocal() as db:
        db.get(Claim, CID).locked = True
        db.commit()
    try:
        assert _rc(client)["can_edit"] is False
        assert client.patch(f"/api/claims/{CID}/rule-checks/items/{fid}", json={"corrected_amount": "1"}).status_code == 423
        assert client.post(f"/api/claims/{CID}/rule-checks/hide", json={"ids": [fid], "reason": "abc"}).status_code == 423
    finally:
        with SessionLocal() as db:
            db.get(Claim, CID).locked = False
            db.commit()
