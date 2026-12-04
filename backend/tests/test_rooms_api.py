"""rooms-v1 API (2 Dec 2026): the Estimate > Rooms tab's data and the reviewer's room pairing. Cannot tell is never a
flag; every flag links to its finding; a pairing is an audited correction."""
from __future__ import annotations

from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.models import AuditEvent, Correction, Finding
from app.services.rooms import checks
from app.services.rooms import ledger as lg
from app.services.rules import finding_id, run_all
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_build2 import _doc, _row
from tests.test_rooms_checks import _stored_claim


def _rooms(client, cid):  # noqa: F811
    r = client.get(f"/api/claims/{cid}/rooms")
    assert r.status_code == 200, r.text
    return r.json()


def test_the_rooms_view_is_empty_while_rooms_is_off(client):  # noqa: F811
    cid = "CLM-ROOMS-API-0"
    _stored_claim(client, cid)
    got = _rooms(client, cid)
    assert (got["enabled"], got["rooms"], got["report_only"], got["lines"]) == (False, [], [], [])
    r = client.post(f"/api/claims/{cid}/rooms/pair", json={"report_room": "x", "estimate_room": "y", "reason": "r"})
    assert r.status_code == 409


def test_room_flags_link_to_their_findings(client, monkeypatch):  # noqa: F811
    cid = "CLM-ROOMS-API-1"
    est_doc = _stored_claim(client, cid)
    monkeypatch.setattr(settings, "rooms", True)
    got = _rooms(client, cid)  # before a rules run: the flags are worked out, not yet in the review list
    assert got["enabled"] is True and got["version"] == checks.VERSION
    (room,) = got["rooms"]
    assert (room["name"]["label"], room["state"], room["state_label"]) == ("Bedroom 2", "open", "Needs you")
    assert {f["code"]: (f["finding_id"], f["status"], f["open"]) for f in room["flags"]} == {
        "ROOM.scope": (None, None, True), "ROOM.count": (None, None, True)}
    with SessionLocal() as db:
        run_all(db, cid)
        db.commit()
    got = _rooms(client, cid)
    (room,) = got["rooms"]
    flags = {f["code"]: f for f in room["flags"]}
    scope_id = finding_id(cid, "ROOM.scope", f"2 bedroom|carpet|{est_doc}:1")
    l10_id = finding_id(cid, "EST.L10", f"{est_doc}:1")
    assert (flags["ROOM.scope"]["finding_id"], flags["ROOM.scope"]["status"]) == (scope_id, "open")
    # the carpet prompt was never raised: the room flag stood from the first run with ROOMS on (one row in the list)
    assert flags["ROOM.scope"]["supersedes"] == [{"finding_id": l10_id, "status": None}]
    assert (flags["ROOM.scope"]["amount"], flags["ROOM.count"]["amount"]) == ("900.00", "150.00")
    assert flags["ROOM.scope"]["data"]["not_savings"] is True
    assert (got["stats"]["open_flags"], got["stats"]["at_stake"], room["at_stake"]) == (2, "1050.00", "1050.00")
    assert got["documents"]["reports"] == [{"id": got["documents"]["reports"][0]["id"], "label": "The adjuster report"}]
    assert got["documents"]["estimate"] == est_doc
    cells = {c["item"]: c for c in room["cells"]}
    assert (cells["carpet"]["verdict"], cells["carpet"]["verdict_label"]) == ("additional_scope",
                                                                             "Potential additional scope")
    assert cells["carpet"]["checks"][0]["finding_id"] == scope_id
    # every cell points at real lines and statements, with their words
    for c in room["cells"]:
        assert all(got["lines"][i]["description"] for i in c["lines"])
        assert all(got["statements"][i]["text"] for i in c["statements"])
    assert any(n["item"] == "carpet" and n["grade"] == "light" for s in got["statements"] for n in s["notes"])
    # cannot tell is never a flag; nor is consistent
    for c in room["cells"]:
        for ch in c["checks"]:
            if ch["verdict"] in ("cannot_tell", "consistent"):
                assert ch["key"] is None and ch["finding_id"] is None
    # decided flags leave the "needs you" count; the room is decided once all are
    with SessionLocal() as db:
        for f in db.scalars(select(Finding).where(Finding.claim_id == cid, Finding.code.like("ROOM.%"))):
            f.status, f.disposition = "accepted", {"by": "sam", "treatment": "review"}
        db.commit()
    got = _rooms(client, cid)
    (room,) = got["rooms"]
    assert (room["state"], got["stats"]["open_flags"], got["stats"]["decided_flags"], got["stats"]["at_stake"]) == (
        "decided", 0, 2, "0")
    assert {f["status"] for f in room["flags"]} == {"accepted"}


def _guest_claim(client, cid):  # noqa: F811
    """The estimate's "Bedroom 2" and the report's "Guest Bedroom": a suggested pair no check uses until confirmed."""
    login(client, "sam")
    assert client.post("/api/claims", json={"id": cid, "insured_name": "Rooms Pair Holdings LLC",
                                             "loss_date": "2026-06-14"}).status_code == 200
    with SessionLocal() as db:
        e, ad = _doc(db, cid, "estimate", "estimate.pdf"), _doc(db, cid, "adjuster_report", "adjuster.pdf")
        db.flush()
        _row(db, e, "estimate", "line_items", 1, {
            "code": {"value": "1"}, "description": {"value": "Carpet - replace"}, "room": {"value": "Bedroom 2"},
            "qty": {"value": "180"}, "unit": {"value": "SF"}, "unit_price": {"value": "5.00"}, "total": {"value": "900.00"}})
        _row(db, ad, "adjuster", "damage_items", 1, {"location": {"value": "Guest Bedroom"}, "component": {"value": "Carpet"},
                                                    "damage_type": {"value": "light staining near the closet"}})
        db.commit()


def test_a_reviewer_pairs_rooms(client, monkeypatch):  # noqa: F811
    cid = "CLM-ROOMS-API-2"
    _guest_claim(client, cid)
    monkeypatch.setattr(settings, "rooms", True)
    got = _rooms(client, cid)
    (room,) = got["rooms"]
    assert (room["state"], room["flags"], room["matched"]) == ("pair", [], [])
    (sug,) = room["suggested"]
    assert sug["report_name"] == "Guest Bedroom"
    assert [r["name"]["label"] for r in got["report_only"]] == ["Guest Bedroom"]
    url = f"/api/claims/{cid}/rooms/pair"
    assert client.post(url, json={"report_room": "nowhere", "estimate_room": room["id"]}).status_code == 400
    assert client.post(url, json={"report_room": sug["report"], "estimate_room": "nowhere"}).status_code == 400
    # a suggested pair is confirmed in one click
    r = client.post(url, json={"report_room": sug["report"], "estimate_room": room["id"]})
    assert r.status_code == 200 and r.json()["changed"] is True
    assert client.post(url, json={"report_room": sug["report"], "estimate_room": room["id"]}).json()["changed"] is False
    got = _rooms(client, cid)
    (room,) = got["rooms"]
    assert [(p["report_name"], p["how"], p["coverage"]) for p in room["matched"]] == [("Guest Bedroom", "reviewer", "full")]
    assert (room["state"], [f["code"] for f in room["flags"]], got["report_only"]) == ("open", ["ROOM.scope"], [])
    # removing a pairing needs a reason; both are audited corrections, never an overwrite
    assert client.post(url, json={"report_room": sug["report"], "estimate_room": ""}).status_code == 400
    r = client.post(url, json={"report_room": sug["report"], "estimate_room": "", "reason": "Different floor"})
    assert r.status_code == 200 and r.json()["estimate_room"] is None
    assert _rooms(client, cid)["rooms"][0]["state"] == "pair"
    with SessionLocal() as db:
        corr = list(db.scalars(select(Correction).where(Correction.claim_id == cid, Correction.entity == lg.ALIAS_ENTITY)
                               .order_by(Correction.id)))
        assert [(c.original_value, c.corrected_value, c.reason) for c in corr] == [
            ("", room["id"], "Confirmed the suggested pair"), (room["id"], "", "Different floor")]
        acts = [a.action for a in db.scalars(select(AuditEvent).where(AuditEvent.claim_id == cid,
                                                                     AuditEvent.action.like("rooms.%"))
                                             .order_by(AuditEvent.id))]
        assert acts == ["rooms.paired", "rooms.unpaired"]


def test_a_room_flag_deducts_only_the_reviewers_amount(client, monkeypatch):  # noqa: F811
    """2 Dec 2026, the user's choice: an accepted room flag with "adjust" deducts the amount the reviewer typed, never
    the flag's own amount (what is at stake: the lighter work still costs something)."""
    from app.services import settlement

    cid = "CLM-ROOMS-API-3"
    est_doc = _stored_claim(client, cid)
    monkeypatch.setattr(settings, "rooms", True)
    with SessionLocal() as db:
        run_all(db, cid)
        db.commit()
    scope = finding_id(cid, "ROOM.scope", f"2 bedroom|carpet|{est_doc}:1")
    count = finding_id(cid, "ROOM.count", f"2 bedroom|light|{est_doc}:2")
    url = f"/api/findings/{scope}/disposition"
    r = client.post(url, json={"status": "accepted", "treatment": "adjust", "reason": ""})
    assert r.status_code == 400 and "Type the amount" in r.json()["detail"]
    r = client.post(url, json={"status": "accepted", "treatment": "adjust", "amount": "650.00", "reason": ""})
    assert r.status_code == 400 and "how you worked out" in r.json()["detail"]
    r = client.post(url, json={"status": "accepted", "treatment": "adjust", "amount": "650.00",
                               "reason": "Cleaning the carpet costs 250.00"})
    assert r.status_code == 200, r.text
    assert client.post(f"/api/findings/{count}/disposition", json={"status": "accepted", "reason": ""}).status_code == 200
    with SessionLocal() as db:
        db.get(Finding, count).disposition = {**db.get(Finding, count).disposition, "treatment": "adjust"}  # no amount
        db.commit()
        adj = {a["finding_id"]: a["amount"] for a in settlement.adjustments(db, cid)}
    assert adj.get(scope) == "650.00" and count not in adj
