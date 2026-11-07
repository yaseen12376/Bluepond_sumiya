"""Build #2: FNOL vs adjuster comparison, coverage proposals and reviewer decisions (PRD 5.5, 5.6)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import select

from app.db import SessionLocal, new_id
from app.models import AIOutput, AuditEvent, Document, Finding
from app.services.rules import adjuster as A
from app.services.rules import coverage as C
from app.services.rules import run_all
from app.services.rules.initial import SIGNAL_TITLE
from app.vision import imagecheck
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)

FNOL_DESC = ("Water spread across the sales floor and stockroom, soaking drywall, ceiling tiles, LVP flooring, "
             "display shelving, the checkout counter and stock.")
INVENTORY = [("DMG-01", "Drywall (lower 4 ft)"), ("DMG-02", "Ceiling tiles"), ("DMG-03", "LVP flooring"), ("DMG-04", "Baseboards"),
             ("DMG-05", "Display shelving (gondolas)"), ("DMG-06", "Checkout counter and POS terminals"),
             ("DMG-07", "Retail inventory"), ("DMG-08", "Office ceiling tile")]


def test_every_photo_review_signal_has_its_own_title():
    """One photo can carry several review signals, so each finding's title names its signal rather than a generic one."""
    ph = "f0f0f0f0f0f0f0f0"
    out = imagecheck.signals({"has_exif": True, "captured_at": "2020-01-01T09:00:00", "software": "Adobe Photoshop CS3",
                              "gps": (41.92, -87.65)}, {}, loss_date=date(2026, 3, 5), property_gps=(40.71, -74.0),
                             known_hashes={"other.jpg": ph}, ph=ph)
    review = {s["code"] for s in out if s["severity"] == "review"}
    assert review == {"captured_before_loss", "edited", "gps_far", "near_duplicate"}
    assert review <= set(SIGNAL_TITLE)


def test_scope_comparison_separates_additions_from_omissions():
    fnol = {"value": FNOL_DESC, "refs": [{"document_id": "D1", "page": 1}]}
    items = [{"values": {"id": i, "component": c}, "refs": []} for i, c in INVENTORY]
    r = A.compare_scope(fnol, items)
    assert r["outcome"] == "expanded"
    assert {d["text"] for d in r["details"] if d["kind"] == "added"} == {"Baseboards", "POS terminals"}
    r = A.compare_scope(fnol, items[:1])  # only drywall in the inventory: the rest of the FNOL scope is missing
    assert r["outcome"] == "missing" and {"ceiling", "inventory"} <= {d["text"] for d in r["details"] if d["kind"] == "missing"}


def test_cause_comparison():
    assert A.compare_cause({"value": "Pipe burst in utility room"}, {"value": "Pipe burst (confirmed) - failed fitting"})["outcome"] == "match"
    assert A.compare_cause({"value": "Pipe burst"}, {"value": "Wind-driven roof damage"})["outcome"] == "contradiction"
    assert A.compare_cause({"value": "Pipe burst"}, {"value": "Long-term seepage from a shower pan leak"})["outcome"] == "contradiction"
    # "rather than long-term seepage" next to a sudden cause is not a gradual-loss statement
    assert A.compare_cause({"value": "Pipe burst"}, {"value": "Sudden discharge rather than long-term seepage"})["outcome"] == "match"
    assert A.compare_cause({"value": "Pipe burst"}, None)["outcome"] == "unavailable"


def test_pre_existing_flag_needs_component_and_location():
    pre = "Dry brown ring stain on office ceiling tile, unrelated to this loss"
    assert A.is_pre_existing({"component": "Office ceiling tile", "location": "Office"}, pre)
    assert not A.is_pre_existing({"component": "Ceiling tiles", "location": "Stockroom"}, pre)
    assert A.is_pre_existing({"component": "Ceiling tile", "location": "Office", "damage_type": "Old dry stain (pre-existing)"}, None)
    assert not A.is_pre_existing({"component": "Ceiling tile", "location": "Office"}, "None")


def test_reserve_variance_is_decimal():
    assert A.variance(Decimal("170000.00"), Decimal("185000.00")) == {"variance": "-15000.00", "variance_pct": "-8.1", "within": True}
    assert A.variance(Decimal("100.00"), Decimal("80.00"))["within"] is False


def test_wrapped_and_blank_table_rows_are_not_items():
    def row(n, **cells):
        return {"row": n, "output_id": f"AIO-{n}", "refs": [], "values": {"id": None, "component": None, "location": None, **cells}}
    items = A.item_rows([row(1, id="DMG-01", component="Drywall (lower 4 ft)", location="Sales floor - east"),
                         row(2, component="wall"),  # wrapped cell from the line above
                         row(3),  # blank row
                         row(4, id="DMG-02", component="Ceiling tiles"),
                         row(5, component="Water heater closet door", location="Utility room", damage_type="Swelling"),
                         row(6, id="DMG-02", component="Ceiling tiles")])  # same id read twice
    assert [i["subject"] for i in items] == ["item:DMG-01", "item:DMG-02", "row:AIO-5", "row:AIO-6"]
    assert items[0]["continuation"][0]["text"] == "wall" and items[0]["values"]["location"] == "Sales floor - east"
    assert A.item_label(items[2]) == "Water heater closet door"


def test_coverage_categories():
    assert C.category_of("LVP flooring") == "building"
    assert C.category_of("Checkout counter and POS terminals") == "contents"
    assert C.category_of("Retail inventory") == "contents"
    assert C.category_of("Drywall and shelving") == "split"
    assert C.category_of("Something else") is None


def _doc(db, cid, doc_type, name):
    d = Document(id=new_id("DOC"), claim_id=cid, filename=name, sha256=new_id("SHA"), size=1, kind="pdf", storage_path="x",
                 page_count=1, doc_type=doc_type, doc_type_confidence=0.99, status="processed")
    db.add(d)
    return d


def _field(db, d, stage, key, value, kind="text"):
    db.add(AIOutput(id=new_id("OUT"), claim_id=d.claim_id, stage_key=stage, document_id=d.id, output_type="extraction", key=key,
                    content={"value": value, "kind": kind, "check": {"status": "verified"}}, confidence=0.98,
                    source_refs=[{"page": 1, "bbox": [10, 10, 200, 30], "lines": ["p1:L1"]}], model_metadata={"model": "test"}))


def _row(db, d, stage, table, n, cells):
    db.add(AIOutput(id=new_id("OUT"), claim_id=d.claim_id, stage_key=stage, document_id=d.id, output_type="line_item",
                    key=f"{table}[{n}]", content={"table": table, "row": n, "cells": cells}, confidence=0.95,
                    source_refs=[{"page": 2, "bbox": [10, 40 + n * 20, 500, 58 + n * 20]}], model_metadata={"model": "test"}))


def test_adjuster_and_coverage_screens_and_decisions(client):  # noqa: F811
    login(client, "sam")
    cid = client.post("/api/claims", json={"id": "CLM-B2", "insured_name": "Build Two LLC", "loss_date": "2026-03-05"}).json()["id"]
    with SessionLocal() as db:
        fn, ad, po = _doc(db, cid, "fnol", "fnol.pdf"), _doc(db, cid, "adjuster_report", "adjuster.pdf"), _doc(db, cid, "policy", "policy.pdf")
        db.flush()  # documents first: outputs reference them
        for k, v, kind in [("cause_of_loss", "Pipe burst in utility room", "text"), ("loss_description", FNOL_DESC, "text"),
                           ("property_address", "123 Lakeview Ave, Chicago, IL 60614", "text"), ("date_of_loss", "2026-03-05", "date"),
                           ("reported_amount", "185000.00", "money")]:
            _field(db, fn, "initial_review", k, v, kind)
        for k, v, kind in [("cause_of_loss", "Pipe burst (confirmed) - failed copper supply line fitting", "text"),
                           ("loss_location", "123 Lakeview Ave, Chicago, IL 60614", "text"), ("date_of_loss", "2026-03-05", "date"),
                           ("recommended_reserve", "170000.00", "money"),
                           ("pre_existing", "Dry brown ring stain on office ceiling tile, unrelated to this loss", "text"),
                           ("further_investigation", "Possible moisture behind checkout counter cabinetry", "text")]:
            _field(db, ad, "adjuster", k, v, kind)
        for n, (i, comp) in enumerate(INVENTORY, 1):
            _row(db, ad, "adjuster", "damage_items", n, {"id": i, "component": comp, "location": "Office" if i == "DMG-08" else "Sales floor",
                                                          "severity": "moderate", "photo_refs": f"P-0{n}"})
        for k, v, kind in [("period_start", "2026-01-01", "date"), ("period_end", "2026-12-31", "date"),
                           ("limit_building", "3500000.00", "money"), ("limit_contents", "1500000.00", "money"),
                           ("mold_sublimit", "She25000.00", "money"), ("business_income", "Not purchased", "text")]:
            _field(db, po, "coverage", k, v, kind)
        _row(db, po, "coverage", "clauses", 1, {"ref": "WD-01", "title": "ENDORSEMENT WD-01 - WATER DAMAGE: SUDDEN AND ACCIDENTAL DISCHARGE",
                                                "summary": "Covers water damage from the accidental discharge of water from a plumbing system."})
        _row(db, po, "coverage", "clauses", 2, {"ref": "B.1.g", "title": "Water Exclusions",
                                                "summary": "We will not pay for flood, surface water or water backing up from a sewer."})
        db.commit()
        run_all(db, cid)
        db.commit()
        codes = {f.code for f in db.scalars(select(Finding).where(Finding.claim_id == cid, Finding.status == "open"))}
    assert {"ADJ.scope_expanded", "ADJ.pre_existing", "ADJ.gap.photo_refs_missing", "ADJ.gap.further_investigation"} <= codes

    a = client.get(f"/api/claims/{cid}/adjuster").json()
    assert {"stage", "can_review", "report", "fields", "inventory", "comparison", "reserve", "gaps", "photos", "findings"} <= set(a)
    outcomes = {c["key"]: c["outcome"] for c in a["comparison"]}
    assert outcomes == {"cause": "match", "scope": "expanded", "location": "match", "circumstances": "match"}
    assert all(c["fnol"]["refs"] and c["adjuster"]["refs"] for c in a["comparison"])  # every outcome links both sources
    inv = {i["item_id"]: i for i in a["inventory"]}
    assert inv["DMG-08"]["pre_existing"] and not inv["DMG-01"]["pre_existing"] and inv["DMG-01"]["refs"]
    assert a["reserve"]["amount"] == "170000.00" and a["reserve"]["comparisons"][0]["variance"] == "-15000.00"

    cov = client.get(f"/api/claims/{cid}/coverage").json()
    items = {i["subject"]: i for i in cov["items"]}
    assert items["item:DMG-01"]["proposal"]["status"] == "covered" and items["item:DMG-01"]["limit"]["amount"] == "3500000.00"
    assert items["item:DMG-06"]["category"] == "contents"
    assert items["item:DMG-08"]["proposal"]["status"] == "needs_review"  # pre-existing: flagged, not excluded
    assert items["policy:business_income"]["proposal"]["status"] == "not_applicable"
    assert all(i["decision"] is None for i in cov["items"])  # AC-027: explicit not-yet-reviewed state
    mold = next(f for f in cov["fields"] if f["name"] == "mold_sublimit")
    assert mold["value"] == "25000.00" and mold["raw_value"] == "She25000.00"
    clauses = {c["ref"]: c for c in cov["clauses"]}
    assert clauses["WD-01"]["relevance"] == "supports" and clauses["B.1.g"]["relevance"] == "not_indicated"

    url = f"/api/claims/{cid}/decisions"
    assert client.post(url, json={"stage": "coverage", "subject": "item:DMG-08", "decision": "not_covered"}).status_code == 400
    assert client.post(url, json={"stage": "coverage", "subject": "item:NOPE", "decision": "covered", "rationale": "x"}).status_code == 404
    r = client.post(url, json={"stage": "coverage", "subject": "item:DMG-08", "decision": "not_covered", "rationale": "Pre-existing stain"})
    assert r.status_code == 200 and r.json()["decision"]["by"]
    client.post(url, json={"stage": "coverage", "subject": "item:DMG-08", "decision": "needs_review", "rationale": "Ask for moisture log"})
    d = {i["subject"]: i for i in client.get(f"/api/claims/{cid}/coverage").json()["items"]}["item:DMG-08"]
    assert d["decision"]["decision"] == "needs_review" and d["proposal"]["status"] == "needs_review"
    assert client.post(url, json={"stage": "adjuster", "subject": "item:DMG-01", "decision": "needs_evidence"}).status_code == 400
    assert client.post(url, json={"stage": "adjuster", "subject": "item:DMG-01", "decision": "confirmed"}).status_code == 200
    with SessionLocal() as db:
        ev = db.scalars(select(AuditEvent).where(AuditEvent.claim_id == cid, AuditEvent.action == "decision.recorded")
                        .order_by(AuditEvent.id)).all()
    assert len(ev) == 3 and ev[0].after["proposal"]["status"] == "needs_review" and ev[1].before["decision"] == "not_covered"

    login(client, "hannah")  # a claims handler cannot decide coverage
    assert client.post(url, json={"stage": "coverage", "subject": "item:DMG-01", "decision": "covered", "rationale": "ok"}).status_code == 403

    # bulk accept: the reviewer confirms a listed set with one rationale; "needs review" and decided items are skipped
    bulk = f"{url}/accept-proposals"
    assert client.post(bulk, json={"subjects": ["item:DMG-01"], "rationale": "Checked"}).status_code == 403  # still the handler
    login(client, "sam")
    assert client.post(bulk, json={"subjects": ["item:DMG-01"], "rationale": " "}).status_code == 400
    ready = sorted(k for k, i in items.items() if i["proposal"]["status"] in ("covered", "not_covered", "not_applicable"))
    r = client.post(bulk, json={"subjects": [*ready, "item:DMG-08"], "rationale": "Proposals checked against the cited wording"})
    assert r.status_code == 200 and sorted(r.json()["accepted"]) == ready and r.json()["skipped"] == ["item:DMG-08"]
    now_ = {i["subject"]: i for i in client.get(f"/api/claims/{cid}/coverage").json()["items"]}
    assert all(now_[k]["decision"]["decision"] == items[k]["proposal"]["status"] for k in ready)
    assert now_["item:DMG-08"]["decision"]["decision"] == "needs_review"  # the person's own decision stands
    assert client.post(bulk, json={"subjects": ready, "rationale": "Again"}).status_code == 409  # nothing left to accept
    with SessionLocal() as db:
        ev = db.scalars(select(AuditEvent).where(AuditEvent.claim_id == cid, AuditEvent.action == "decision.recorded")
                        .order_by(AuditEvent.id)).all()
    assert len(ev) == 3 + len(ready) and all(e.after["accepted_proposal"] and e.reason for e in ev[3:])
