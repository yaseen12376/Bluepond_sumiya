"""PRD v2.1 §12-§14: supporting reports and invoices, the Statement of Loss bridge, the settlement letter against the SOL,
and the final-approval rule. Small synthetic claims shaped like the showcase CLM-78500 (SOL deductible 5,000 against the
10,000 water deductible, 50 % participation, 15,000 prior payment, letter net 1,250 below the SOL)."""
from __future__ import annotations

from decimal import Decimal as D

from sqlalchemy import select

from app.db import SessionLocal, new_id, now
from app.models import Approval, Calculation, User
from app.services.rules import run_all
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_build2 import _doc, _field, _row


def _fields(db, d, stage, items):
    for k, v, kind in items:
        _field(db, d, stage, k, v, kind)


def _sol_claim(client, cid: str) -> None:  # noqa: F811
    login(client, "sam")
    assert client.post("/api/claims", json={"id": cid, "insured_name": "Elmwood Medical Suites LLC", "loss_date": "2026-09-18",
                                             "loss_type": "water"}).status_code == 200
    with SessionLocal() as db:
        po, e2 = _doc(db, cid, "policy", "policy.pdf"), _doc(db, cid, "estimate", "estimate_v2.pdf")
        s1, s2 = _doc(db, cid, "statement_of_loss", "sol_v1.pdf"), _doc(db, cid, "statement_of_loss", "sol_v2.pdf")
        lt, pa = _doc(db, cid, "settlement_letter", "settlement_letter.pdf"), _doc(db, cid, "correspondence", "payment_advice.pdf")
        mit, eng = _doc(db, cid, "invoice", "invoice_mitigation.pdf"), _doc(db, cid, "invoice", "invoice_engineer.pdf")
        ad = _doc(db, cid, "adjuster_report", "adjuster_report_1.pdf")
        db.flush()
        _fields(db, po, "initial_review", [("policy_number", "PN-1", "text"), ("deductible", "5000.00", "money"),
                                           ("deductible_water", "10000.00", "money")])
        _fields(db, e2, "estimate", [("version", "2", "number"), ("rcv", "107962.95", "money"), ("acv", "85532.37", "money"),
                                     ("rec_depreciation", "8890.50", "money"), ("nonrec_depreciation", "13540.08", "money"),
                                     ("depreciation", "22430.58", "money"), ("net_claim", "75532.37", "money")])
        _fields(db, s1, "sol", [("sol_version", "Version 1 - Preliminary", "text"), ("sol_date", "2026-10-20", "date"),
                                ("estimate_basis_amount", "72019.90", "money"), ("net_payable", "11951.42", "money")])
        _fields(db, s2, "sol", [("sol_version", "Version 2 - Final", "text"), ("sol_date", "2026-11-05", "date"),
                                ("estimate_basis_amount", "107962.95", "money"), ("rec_depreciation", "8890.50", "money"),
                                ("nonrec_depreciation", "13540.08", "money"), ("deductible", "5000.00", "money"),
                                ("participation_pct", "50", "number"), ("prior_payments", "15000.00", "money"),
                                ("expenses_total", "13883.50", "money"), ("net_payable", "32207.94", "money")])
        _fields(db, lt, "settlement", [("letter_number", "SL-1", "text"), ("letter_date", "2026-11-10", "date"),
                                       ("payee", "Elmwood Medical Suites LLC", "text"), ("gross_amount", "47207.94", "money"),
                                       ("prior_payments", "15000.00", "money"), ("net_payable", "30957.94", "money"),
                                       ("release_terms", "Insured accepts this amount in full settlement.", "text")])
        _fields(db, pa, "supporting", [("payment_ref", "PAY-88310", "text"), ("amount", "15000.00", "money"), ("payment_date", "2026-09-30", "date")])
        _fields(db, mit, "supporting", [("invoice_number", "DR-26-20931", "text"), ("vendor", "DryRight Restoration", "text"), ("total", "9533.50", "money")])
        _fields(db, eng, "supporting", [("invoice_number", "WE-26-077", "text"), ("vendor", "Whitfield Engineering LLC", "text"), ("total", "4350.00", "money")])
        _fields(db, ad, "adjuster", [("experts", "Dana Whitfield, P.E., Whitfield Engineering LLC, structural engineer, fee $3,850.00", "text")])
        db.commit()
    with SessionLocal() as db:
        run_all(db, cid)
        db.commit()


def test_sol_bridge_flags_only_the_mismatches(client):  # noqa: F811
    _sol_claim(client, "CLM-V21S")
    v = client.get("/api/claims/CLM-V21S/sol").json()
    assert v["latest"]["label"] == "v2" and v["latest"]["status"] == "final"
    assert [x["label"] for x in v["versions"]] == ["v2", "v1"] and v["versions"][1]["superseded"]
    rows = {r["key"]: r for r in v["bridge"]}
    assert rows["basis"]["status"] == "pass" and rows["rec_dep"]["status"] == "pass" and rows["nonrec_dep"]["status"] == "pass"
    assert rows["deductible"]["status"] == "flag" and rows["deductible"]["difference"] == "-5000.00"  # 5,000 against the 10,000 water deductible
    assert rows["prior"]["status"] == "review"  # the payment advice is on file but nobody verified it
    assert rows["expenses"]["status"] == "pass"  # mitigation 9,533.50 + engineer 4,350.00
    assert rows["net_arith"]["status"] == "pass"  # 50 % participation applied as printed reproduces the SOL's own net
    assert rows["net"]["status"] == "flag" and rows["net"]["difference"] == "2500.00" and rows["net"]["steps"]
    assert not any("particip" in k for k in rows) and "does not allocate" in v["participation"]["note"]  # SC-05: shown, never allocated
    assert v["counts"]["flag"] == 2 and all(r["finding"] for r in v["bridge"] if r["status"] in ("flag", "review"))
    assert all(r["refs"] is not None for r in v["bridge"])


def test_letter_against_the_sol_net_and_the_expert_fee(client):  # noqa: F811
    v = client.get("/api/claims/CLM-V21S/sol").json()
    lt = v["letter"]
    assert lt["net"] == "30957.94" and lt["gross"] == "47207.94" and lt["difference_vs_sol"] == "-1250.00"
    rows = {r["key"]: r for r in lt["rows"]}
    assert rows["net"]["status"] == "flag" and rows["gross"]["status"] == "pass" and rows["arith"]["status"] == "flag"
    assert rows["payee"]["status"] == "pass" and rows["release"]["status"] == "review"  # listed for people, never interpreted
    s = client.get("/api/claims/CLM-V21S/supporting").json()
    e = s["expert_invoices"][0]
    assert e["status"] == "fee_differs" and e["difference"] == "500.00" and e["fee"] == "3850.00" and e["finding"]
    sol_state = client.get("/api/claims/CLM-V21S/settlement").json()
    assert sol_state["letter"]["difference_vs_sol"] == "-1250.00" and [x["key"] for x in sol_state["states"]] == ["offer", "requested", "confirmed"]
    assert sol_state["states"][1]["state"] == "none" and sol_state["states"][2]["state"] == "none"  # an offer is not a payment
    # the letter's lines that differ are decided on the settlement page, so they carry their findings there too
    srows = {r["key"]: r for r in sol_state["letter"]["rows"]}
    assert srows["net"]["finding"]["id"] == rows["net"]["finding"]["id"] and srows["arith"]["finding"]
    assert srows["release"]["finding"] is None and srows["gross"]["finding"] is None  # listed for people / passed: nothing to decide


def test_an_invoice_only_file_stays_pending_reconciliation(client):  # noqa: F811
    login(client, "sam")
    cid = client.post("/api/claims", json={"id": "CLM-V21I", "insured_name": "Invoice Only Co", "loss_date": "2026-09-18", "loss_type": "water"}).json()["id"]
    with SessionLocal() as db:
        inv, rep = _doc(db, cid, "invoice", "plumber_invoice.pdf"), _doc(db, cid, "supporting_report", "plumber_report.pdf")
        db.flush()
        _fields(db, inv, "supporting", [("invoice_number", "P-1", "text"), ("vendor", "Pipe Pros", "text"), ("total", "1200.00", "money")])
        _row(db, inv, "supporting", "line_items", 1, {"description": "Replace supply fitting", "qty": "1", "unit": "EA",
                                                       "unit_price": "1200.00", "total": "1200.00"})
        _fields(db, rep, "supporting", [("report_kind", "plumber", "text"), ("company", "Pipe Pros", "text"),
                                        ("findings", "Failed supply fitting replaced. Pressure test passed.", "text")])
        db.commit()
    with SessionLocal() as db:
        run_all(db, cid)
        db.commit()
    f = client.get(f"/api/claims/{cid}/financials").json()
    assert f["pending_reconciliation"] and f["invoices"][0]["status"] == "pending" and not f["flags"]
    s = client.get(f"/api/claims/{cid}/supporting").json()
    water = next(g for g in s["groups"] if g["peril"] == "water")
    assert water["reports"][0]["one_line"].startswith("Plumber / leak-detection report received from Pipe Pros")
    assert [m["key"] for m in water["missing"]] == ["moisture"]  # no moisture readings or drying log
    assert s["pending_reconciliation"] == ["P-1"]


def test_the_final_approval_is_leadership_only(client):  # noqa: F811
    _sol_claim(client, "CLM-V21SB")
    with SessionLocal() as db:
        u = {x.username: x for x in db.scalars(select(User))}
        calc = Calculation(id=new_id("CAL"), claim_id="CLM-V21SB", kind="settlement", ruleset="RS-DEMO-1", inputs={"fingerprint": "x"}, steps=[],
                           result={"net": "120000.00", "currency": "USD"}, status="submitted", created_by=u["sam"].id, created_at=now())
        db.add(calc)
        db.flush()
        for lvl, label, st, who in ((1, "Recommendation", "approved", "sam"), (2, "Second approval", "approved", "alex"),
                                    (3, "Final approval (Leadership)", "pending", None)):
            db.add(Approval(claim_id="CLM-V21SB", calculation_id=calc.id, level=lvl, label=label, status=st, user_id=u[who].id if who else None))
        db.commit()
    login(client, "priya")  # an Adjuster with a 150,000 authority limit that covers the net
    r = client.post("/api/claims/CLM-V21SB/settlement/approvals/3", json={"action": "approve"})
    assert r.status_code == 403 and "Leadership" in r.json()["detail"]
    chain = client.get("/api/claims/CLM-V21SB/settlement").json()["authority"]
    assert [c["level"] for c in chain] == [1, 2, 3] and chain[2]["final"]
    who = {p["name"]: p for p in chain[2]["people"]}
    assert who["Rachel Adams"]["can_sign"] and not who["Priya Nair"]["can_sign"] and who["Priya Nair"]["why_not"] == "Final approval is for Leadership"
    assert D(chain[2]["required_authority"]) == D("120000.00")
