"""Build #3 and release: estimate flags, invoice leakage, the 122,960.00 settlement, approval routing with segregation of
duties, re-approval control, payment states and closure (PRD 5.7-5.9, AC-036..054).

The claim is built from the same ground truth the demo documents are generated from (seed/claim_data.py), so these
numbers are the demo's numbers."""
from __future__ import annotations

import csv
import io
import zipfile
from decimal import Decimal as D

import fitz
import pytest
from sqlalchemy import select

from app.db import SessionLocal, new_id
from app.models import AIOutput, AuditEvent, Claim, Finding
from app.services import report
from app.services import settlement as stl
from app.services.rules import run_all
from seed import claim_data as CD
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_build2 import _doc, _field, _row

OVERRIDE = {"override": True, "reason": "Signed off in the build 3 test"}


@pytest.fixture(autouse=True, scope="module")
def _demo_claims():
    """These claims are built from the demo's ground truth, so the made-up demo price list checks them as it checks the
    seeded demo claim (settings.demo_claims; on any other claim only public records check a unit price)."""
    from app.config import settings

    old = settings.demo_claims
    settings.demo_claims = old | {"CLM-B3A", "CLM-B3S", "CLM-B3E"}
    yield
    settings.demo_claims = old


def _line(db, d, stage, n, cells):
    db.add(AIOutput(id=new_id("OUT"), claim_id=d.claim_id, stage_key=stage, document_id=d.id, output_type="line_item",
                    key=f"line_items[{n}]", content={"table": "line_items", "row": n, "cells": cells, "method": "layout",
                                                      "arith": {"ok": True}},
                    confidence=1.0, source_refs=[{"page": 2, "bbox": [10, 40 + n * 12, 560, 50 + n * 12], "lines": [f"p2:L{n}"]}],
                    model_metadata={"model": "layout"}))


def _estimate(db, d, key: str):
    e = CD.ESTIMATES[key]
    t = CD.estimate_totals(e["lines"])
    for k, v, kind in [("estimate_id", e["estimate_id"], "text"), ("version", str(e["version"]), "number"),
                       ("estimate_date", e["date"], "date"), ("vendor", CD.CONTRACTOR["name"], "text"),
                       ("rcv", str(t["rcv"]), "money"), ("depreciation", str(t["depreciation"]), "money"),
                       ("acv", str(t["acv"]), "money"), ("overhead_profit", str(t["overhead_profit"]), "money")]:
        _field(db, d, "estimate", k, v, kind)
    for n, ln in enumerate(e["lines"], 1):
        _line(db, d, "estimate", n, {"code": ln.code, "description": ln.description, "qty": str(ln.qty), "unit": ln.unit,
                                     "unit_price": str(ln.unit_price), "total": str(ln.total), "dep_pct": str(ln.dep_pct),
                                     "depreciation": str(ln.depreciation), "acv": str(ln.acv)})


def build_claim(client, cid: str) -> dict:  # noqa: F811
    login(client, "sam")
    assert client.post("/api/claims", json={"id": cid, "insured_name": CD.POLICY["named_insured"], "loss_date": "2026-03-05",
                                             "policy_number": CD.POLICY["policy_number"]}).status_code == 200
    with SessionLocal() as db:
        fn, po, ad = _doc(db, cid, "fnol", "fnol.pdf"), _doc(db, cid, "policy", "policy.pdf"), _doc(db, cid, "adjuster_report", "adjuster.pdf")
        _doc(db, cid, "photo", "photo_01.jpg")
        e1, e2 = _doc(db, cid, "estimate", "estimate_v1.pdf"), _doc(db, cid, "estimate", "estimate_v2.pdf")
        invs = [_doc(db, cid, "invoice", i["file"]) for i in CD.INVOICES]
        pa = _doc(db, cid, "correspondence", "payment_advice.pdf")
        db.flush()
        for k, v, kind in [("cause_of_loss", "Pipe burst in utility room", "text"), ("date_of_loss", "2026-03-05", "date"),
                           ("property_address", "123 Lakeview Ave, Chicago, IL 60614", "text")]:
            _field(db, fn, "initial_review", k, v, kind)
        for k, v, kind in [("policy_number", CD.POLICY["policy_number"], "text"), ("period_start", "2026-01-01", "date"),
                           ("period_end", "2026-12-31", "date"), ("deductible", "25000.00", "money"),
                           ("limit_building", "3500000.00", "money"), ("limit_contents", "1500000.00", "money")]:
            _field(db, po, "coverage", k, v, kind)
        for k, v, kind in [("cause_of_loss", "Pipe burst (confirmed) - failed copper supply line fitting", "text"),
                           ("date_of_loss", "2026-03-05", "date"), ("loss_location", "123 Lakeview Ave, Chicago, IL 60614", "text"),
                           ("recommended_reserve", "170000.00", "money"),
                           ("pre_existing", "Dry brown ring stain on office ceiling tile, unrelated to this loss", "text")]:
            _field(db, ad, "adjuster", k, v, kind)
        for n, it in enumerate(CD.DAMAGE_ITEMS, 1):
            _row(db, ad, "adjuster", "damage_items", n, {"id": it["id"], "component": it["component"], "location": it["location"],
                                                         "damage_type": it["damage_type"], "severity": it["severity"],
                                                         "measured": it["measured"], "photo_refs": ", ".join(it["photos"])})
        _estimate(db, e1, "v1")
        _estimate(db, e2, "v2")
        for d, inv in zip(invs, CD.INVOICES):
            for k, v, kind in [("invoice_number", inv["invoice_number"], "text"), ("vendor", inv["vendor"]["name"], "text"),
                               ("invoice_date", inv["date"], "date"), ("total", str(CD.invoice_total(inv)), "money")]:
                _field(db, d, "financials", k, v, kind)
            for n, ln in enumerate(inv["lines"], 1):
                _line(db, d, "financials", n, {"description": ln.description, "qty": str(ln.qty), "unit": ln.unit,
                                               "unit_price": str(ln.unit_price), "total": str(ln.total)})
        for k, v, kind in [("payment_ref", "PAY-77105", "text"), ("amount", "10000.00", "money"), ("payment_date", "2026-03-20", "date")]:
            _field(db, pa, "financials", k, v, kind)
        db.commit()
        out = {"payment_doc": pa.id, "estimate_v2": e2.id}
    assert client.post(f"/api/claims/{cid}/submit").status_code == 200  # intake submitted: statuses are derived from here on
    with SessionLocal() as db:
        run_all(db, cid)
        db.commit()
    return out


def _flag(flags, category, code):
    return next(f for f in flags if f["category"] == category and f["code"] == code)


def test_estimate_and_invoice_checks(client):  # noqa: F811
    build_claim(client, "CLM-B3A")
    e = client.get("/api/claims/CLM-B3A/estimate").json()
    assert e["current"] == "v2" and [v["label"] for v in e["versions"]] == ["v1", "v2"]
    assert all(c["ok"] for c in e["reconciliation"]), e["reconciliation"]  # AC-038
    d = e["deltas"][0]
    kinds = {c["code"]: c["kind"] for c in d["changes"]}
    assert kinds["D3"] == "added" and kinds["F4"] == "added" and kinds["B3"] == "quantity" and kinds["C2"] == "rate"
    assert {h["key"]: h["delta"] for h in d["header"]}["rcv"] == "10912.00"  # AC-039
    fl = e["flags"]
    assert {(f["category"], f["code"]) for f in fl} == {("quantity", "B3"), ("price", "C2"), ("out_of_scope", "D4"), ("duplicate", "F4")}
    assert _flag(fl, "quantity", "B3")["rcv_impact"] == "1200.00"
    c2 = _flag(fl, "price", "C2")
    assert c2["rcv_impact"] == "1800.00" and c2["acv_impact"] == "1350.00" and "effective 2026-01-01" in c2["source"]  # AC-040
    assert _flag(fl, "out_of_scope", "D4")["acv_impact"] == "3500.00" and _flag(fl, "duplicate", "F4")["acv_impact"] == "1500.00"
    assert all(f["finding"] and f["refs"] and f["rule"] for f in fl)  # AC-037: cited, with the rule and a finding to disposition
    assert e["summary"]["total"]["potential"] == "7550.00" and e["summary"]["total"]["confirmed"] == "0.00"

    f = client.get("/api/claims/CLM-B3A/financials").json()
    leak = {c["category"]: c["potential"] for c in f["leakage"]["by_category"]}
    assert leak == {"quantity": "5000.00", "price": "3500.00", "duplicate": "2000.00", "out_of_scope": "2000.00"}
    assert f["leakage"]["total"]["potential"] == "12500.00" and f["leakage"]["total"]["confirmed"] == "0.00"  # AC-046
    s = f["summary"]["invoiced"]
    assert s["submitted"] == "176200.00" and s["under_review"] == "12500.00" and s["paid"] == "0.00"  # AC-044
    assert all(i["total_ok"] for i in f["invoices"])  # AC-042
    op = next(r for r in f["reconciliation"] if r["estimate"] and r["estimate"]["code"] == "O&P")
    assert op["status"] == "match"
    assert [p["status"] for p in f["payment_evidence"]] == ["unverified"]


def test_settlement_approval_payment_and_closure(client):  # noqa: F811
    cid = "CLM-B3S"
    ids = build_claim(client, cid)
    base = f"/api/claims/{cid}"
    est = client.get(f"{base}/estimate").json()["flags"]
    login(client, "sam")
    for cat, code, status, amount in [("quantity", "B3", "confirmed", "1200.00"), ("out_of_scope", "D4", "confirmed", "3500.00"),
                                      ("duplicate", "F4", "confirmed", "1500.00"), ("price", "C2", "dismissed", None)]:
        r = client.post(f"/api/findings/{_flag(est, cat, code)['finding']['id']}/disposition",
                        json={"status": status, "reason": f"{code} reviewed in test", "amount": amount})
        assert r.status_code == 200, r.text

    # an unverified payment record blocks submission; only financial reviewers verify it (FIN-07)
    live = client.get(f"{base}/settlement").json()["live"]
    assert any(i["code"] == "payment_evidence" for i in live["issues"])
    assert live["result"]["net"] == "132960.00"  # not deducted until a person verifies it
    login(client, "hannah")
    assert client.post(f"{base}/payments/verify", json={"document_id": ids["payment_doc"], "amount": "10000.00", "note": "ledger"}).status_code == 403
    login(client, "priya")
    r = client.post(f"{base}/payments/verify", json={"document_id": ids["payment_doc"], "amount": "10000.00", "payment_ref": "PAY-77105",
                                                    "note": "Matched to the payment ledger"})
    assert r.status_code == 200 and r.json()["payment_evidence"][0]["status"] == "verified"

    login(client, "sam")
    for key in ("initial_review", "coverage", "adjuster", "estimate", "financials"):
        assert client.post(f"{base}/stages/{key}/complete", json=OVERRIDE).status_code == 200
    # the settlement stage is never signed off by hand: only the final approval completes it
    assert client.post(f"{base}/stages/settlement/complete", json=OVERRIDE).status_code == 409
    v = client.get(f"{base}/settlement").json()
    for x in v["live"]["exceptions"]:
        if x["treatment"] == "blocks":
            assert client.post(f"/api/findings/{x['finding_id']}/disposition", json={"status": "confirmed", "reason": "Confirmed in test",
                                                                                     "amount": x["amount"]}).status_code == 200

    # SET-01 / AC-047/048: stored, reproducible, reconciles to its components
    v = client.post(f"{base}/settlement/calculate").json()
    calc = v["calculation"]
    res = calc["result"]
    assert res["net"] == "122960.00" and res["ruleset"] == "RS-DEMO-1" and res["recoverable_depreciation_held"] == "18240.00"
    assert [s["key"] for s in calc["steps"]] == ["rcv", "taxes", "depreciation", "acv", "deductible", "prior_payments", "adjustments", "net"]
    assert D(res["gross"]) - D(res["recoverable_depreciation_held"]) - D(res["deductible"]) - D(res["prior_payments"]) \
        - D(res["adjustments"]) == D(res["net"])
    assert calc["inputs"]["estimate"]["version"] == "v2" and len(calc["inputs"]["adjustments"]) == 3
    assert client.post(f"{base}/settlement/calculate").json()["calculation"]["id"] == calc["id"]  # unchanged inputs: same calculation

    r = client.post(f"{base}/settlement/submit", json={"comment": "Recommend ACV settlement per RS-DEMO-1"})
    assert r.status_code == 409 and any("Acknowledge" in p for p in r.json()["detail"]["problems"])
    v = client.post(f"{base}/settlement/submit", json={"comment": "Recommend ACV settlement per RS-DEMO-1", "acknowledge": True}).json()
    chain = v["calculation"]["approvals"]
    assert [(a["level"], a["status"]) for a in chain] == [(1, "approved"), (2, "pending"), (3, "not_started")]  # above the 100k band
    assert chain[2]["required_authority"] == "122960.00" and [c["name"] for c in chain[1]["candidates"]] == ["Michael Chen"]
    assert v["status"] == "pending_approval"  # AC-050: pending is not approved

    assert client.post(f"{base}/settlement/approvals/2", json={"action": "approve"}).status_code == 403  # examiner cannot approve
    login(client, "rachel")  # the only final-level authority is kept for level 3, so level 2 is routed to Michael
    r = client.post(f"{base}/settlement/approvals/2", json={"action": "approve"})
    assert r.status_code == 403 and "routed to Michael Chen" in r.text
    login(client, "michael")
    assert client.post(f"{base}/settlement/approvals/3", json={"action": "approve"}).status_code == 409  # not the pending level
    v = client.post(f"{base}/settlement/approvals/2", json={"action": "approve", "comment": "Reviewed"}).json()
    assert [a["status"] for a in v["calculation"]["approvals"]] == ["approved", "approved", "pending"]
    r = client.post(f"{base}/settlement/approvals/3", json={"action": "approve"})
    assert r.status_code == 403 and "Segregation" in r.text  # one person, one level

    # SET-04: a changed input blocks approval until it is back or recalculated
    login(client, "sam")
    b3 = _flag(est, "quantity", "B3")["finding"]["id"]
    client.post(f"/api/findings/{b3}/disposition", json={"status": "open", "reason": "Re-check measurement"})
    login(client, "rachel")
    assert client.post(f"{base}/settlement/approvals/3", json={"action": "approve"}).status_code == 409
    login(client, "sam")
    client.post(f"/api/findings/{b3}/disposition", json={"status": "confirmed", "reason": "Measurement re-checked", "amount": "1200.00"})
    login(client, "rachel")
    v = client.post(f"{base}/settlement/approvals/3", json={"action": "approve", "comment": "Within authority"}).json()
    assert v["calculation"]["status"] == "approved" and v["status"] == "approved" and v["stage"]["status"] == "completed"
    l3 = v["calculation"]["approvals"][2]
    assert l3["by"] == "Rachel Adams" and l3["amount"] == "122960.00" and "$500,000.00" in l3["authority_rule"]

    # AC-051: payment processing is not settled
    login(client, "sam")
    v = client.post(f"{base}/payments/request", json={}).json()
    pay = v["payments"][0]
    assert v["status"] == "payment_processing" and pay["amount"] == "122960.00" and pay["status"] == "requested"
    assert client.post(f"{base}/payments/request", json={}).status_code == 409
    assert client.post(f"{base}/payments/{pay['id']}/status", json={"status": "confirmed", "external_ref": "PAY-89321"}).status_code == 403
    login(client, "priya")
    assert client.post(f"{base}/payments/{pay['id']}/status", json={"status": "confirmed", "external_ref": "PAY-89321"}).status_code == 400
    r = client.post(f"{base}/payments/{pay['id']}/status", json={"status": "confirmed", "external_ref": "PAY-89321", "paid_on": "2099-01-01",
                                                                  "note": "Bank confirmation received"})
    assert r.status_code == 400 and "future" in r.json()["detail"]
    v = client.post(f"{base}/payments/{pay['id']}/status", json={"status": "confirmed", "external_ref": "PAY-89321", "paid_on": "2026-04-20",
                                                                  "note": "Bank confirmation received"}).json()
    assert v["status"] == "settled" and v["payments"][0]["status"] == "confirmed"

    # SET-07 / AC-052/053: closure gate, report, claim pack, lock
    login(client, "sam")
    r = client.post(f"{base}/close", json={"acknowledge": True})
    assert r.status_code == 409 and any("Final report" in p for p in r.json()["detail"]["problems"])
    with SessionLocal() as db:  # a rule result the rules retired themselves: the pack keeps it, the report leaves it out
        db.add(Finding(id=new_id("FND"), claim_id=cid, stage_key="estimate", code="EST.retired_in_test", title="Retired rule result",
                       amount=D("10.00"), status="resolved", disposition={"by": "system", "reason": "Condition no longer present"}))
        db.commit()
    v = client.post(f"{base}/report").json()
    pdf = client.get(f"{base}/report")
    assert v["closure"]["report"]["current"] and pdf.headers["content-type"] == "application/pdf"
    text = " ".join(" ".join(p.get_text() for p in fitz.open(stream=pdf.content, filetype="pdf")).split())  # one line
    assert "This report, generated" in text and "Not met" not in text  # its own checklist line is met
    assert "Retired rule result" not in text and "retired by the rules" in text
    v = client.post(f"{base}/close", json={"acknowledge": True}).json()
    assert v["locked"] and v["status"] == "closed" and v["closure"]["pack"]["sha256"]
    z = zipfile.ZipFile(io.BytesIO(client.get(f"{base}/pack").content))
    assert {"final_report.pdf", "audit_trail.csv", "calculations.json", "decisions.json", "documents/manifest.csv"} <= set(z.namelist())
    assert client.post(f"/api/findings/{b3}/disposition", json={"status": "open", "reason": "after closure"}).status_code == 423

    # SET-08 / AC-054: authorised reopen with a reason
    assert client.post(f"{base}/reopen", json={"reason": "Supplement received from contractor"}).status_code == 403
    login(client, "michael")
    assert client.post(f"{base}/reopen", json={"reason": "short"}).status_code == 400
    v = client.post(f"{base}/reopen", json={"reason": "Supplement received from contractor"}).json()
    assert not v["locked"] and v["status"] == "settled" and v["closure_stage"]["status"] == "in_progress"
    with SessionLocal() as db:
        acts = [a.action for a in db.scalars(select(AuditEvent).where(AuditEvent.claim_id == cid).order_by(AuditEvent.id))]
        assert db.get(Claim, cid).locked is False
    for a in ("settlement.calculated", "settlement.submitted", "approval.approve", "payment.verified", "payment.requested",
              "payment.confirmed", "report.generated", "claim.closed", "claim.reopened"):
        assert a in acts, a

    # PRD §12 reports read the same records: the settlement register, the claim's files and the audit export
    rep = client.get("/api/reports").json()
    row = next(x for x in rep["settlement"]["rows"] if x["claim_id"] == cid)
    assert (row["recommended"], row["approved"], row["paid"], row["adjustments_total"]) == ("122960.00", "122960.00", "122960.00", "6200.00")
    assert [lv["status"] for lv in row["levels"]] == ["approved"] * 3 and row["approval_hours"] is not None
    files = {f["kind"]: f for f in rep["files"] if f["claim_id"] == cid and f["latest"]}
    assert files["report"]["url"] == f"{base}/report" and files["pack"]["url"] == f"{base}/pack"
    assert all(isinstance(v, str) for k, v in rep["exceptions"]["leakage"]["total"].items() if k != "counts")
    assert rep["can_export"] is True  # michael, a claims manager
    login(client, "sam")
    assert client.get("/api/reports").json()["can_export"] is False and client.get("/api/reports/audit.csv").status_code == 403
    login(client, "olivia")  # the auditor
    assert client.get("/api/reports/audit.csv?claim_id=CLM-NONE").status_code == 404
    r = client.get(f"/api/reports/audit.csv?claim_id={cid}")
    rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv") and rows[0][:3] == ["id", "at_utc", "claim_id"]
    assert {x[2] for x in rows[1:]} == {cid} and {"claim.closed", "claim.reopened"} <= {x[5] for x in rows[1:]}
    assert report.cell("=HYPERLINK(1)") == "'=HYPERLINK(1)" and report.cell("122960.00") == "122960.00"
    with SessionLocal() as db:
        ev = db.scalars(select(AuditEvent).where(AuditEvent.action == "audit.exported").order_by(AuditEvent.id.desc())).first()
        assert ev.actor_name == "Olivia Grant" and ev.after["rows"] == len(rows) - 1


def test_authority_routing_bands():
    assert len(stl.chain_for(D("85000.00"))) == 2 and len(stl.chain_for(D("100000.01"))) == 3
    assert stl.required_authority(2, 2, D("85000.00")) == D("85000.00")  # level 2 is final below the band
    assert stl.required_authority(2, 3, D("122960.00")) is None and stl.required_authority(3, 3, D("122960.00")) == D("122960.00")
    assert stl.m(D("0.005")) == "0.01" and stl.m(D("122960")) == "122960.00"


def test_evidence_requested_counts_as_open(client):  # noqa: F811
    build_claim(client, "CLM-B3E")
    login(client, "sam")
    f = _flag(client.get("/api/claims/CLM-B3E/estimate").json()["flags"], "price", "C2")["finding"]
    r = client.post(f"/api/findings/{f['id']}/disposition", json={"status": "evidence_requested", "reason": "Ask for the LVP quote"})
    assert r.status_code == 200 and r.json()["status"] == "evidence_requested"
    with SessionLocal() as db:
        assert db.get(Claim, "CLM-B3E").status == "pending_information"
        assert db.get(Finding, f["id"]).status == "evidence_requested"
    assert client.get("/api/claims/CLM-B3E/estimate").json()["summary"]["total"]["evidence_requested"] == "1350.00"
