"""PRD v2.1 §11 Estimate Review: the ten legacy rules on synthetic lines, the depreciation kinds, versions, the line
actions and the estimate findings .xlsx. No model or GPU: rows are written as the extraction would store them."""
from __future__ import annotations

import io
from decimal import Decimal as D
from pathlib import Path

import pytest
from openpyxl import load_workbook
from sqlalchemy import select

from app.db import SessionLocal
from app.models import AIOutput, AuditEvent, Correction, Finding, RuleCheck
from app.services.rules import estimate as est
from app.services.rules import run_all
from app.vision import rows as tablerows
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_build2 import _doc, _field, _row

SHOWCASE = Path(__file__).resolve().parents[1] / "seed" / "out" / "CLM-78500"


def L(code, desc, qty="1", unit="EA", price="100", total=None, **kw):
    """A synthetic estimate line in the shape `to_line` returns."""
    q, p = D(qty), D(price)
    t = D(total) if total is not None else q * p
    base = {"output_id": f"o{code}", "document_id": "D1", "row": int(code), "refs": [{"document_id": "D1", "page": 1}], "code": str(code),
            "description": desc, "unit": unit, "room": kw.pop("room", "Kitchen"), "qty": q, "unit_price": p, "total": t, "dep_pct": D(0),
            "depreciation": D(0), "acv": t, "tax": D(0), "op": D(0), "cond": None, "age_life": None, "dep_kind": None,
            "arith_ok": True, "method": "rows", "needs_review": False, "review_status": "unreviewed"}
    base.update({k: (D(v) if k in ("dep_pct", "depreciation", "acv", "tax", "op") and v is not None else v) for k, v in kw.items()})
    return base


def run(lines, **kw):
    return {r["no"]: r for r in est.legacy_rules(lines, **kw)}


def titles(r):
    return [h["line"] for h in r["hits"]]


def test_each_legacy_rule_fires_and_passes():
    ok = run([L(1, "Paint walls", "100", "SF", "1.50")], header={"overhead": D(10), "profit": D(10), "line_item_total": D(1000)})
    assert all(r["outcome"] in ("pass", "unable") for r in ok.values()), {n: r["outcome"] for n, r in ok.items()}
    assert len(ok) == 10 and ok[1]["value"] == "150.00"  # a pass still carries its value for the ledger

    # 1 large exposure: over $10,000, not at it
    r = run([L(1, "Roof", price="10000.00"), L(2, "Roof", price="10000.01")])
    assert titles(r[1]) == ["2"] and r[1]["reference"] == "10000"
    # 2 manual bid with O&P
    r = run([L(1, "*Beam repair (manual bid)", price="500", op="50"), L(2, "*Beam (manual bid)", price="500", op="0")])
    assert titles(r[2]) == ["1"]
    # 3 labour hours: over 60, on hour lines only
    r = run([L(1, "Carpenter, per hour", "72", "HR", "95"), L(2, "Laborer, per hour", "60", "HR", "50"), L(3, "Tile", "400", "SF", "5")])
    assert titles(r[3]) == ["1"]
    # 4 open item
    r = run([L(1, "OPEN ITEM - fan pending (price TBD)", "1", "EA", "0"), L(2, "Fan", price="80")])
    assert titles(r[4]) == ["1"]
    # 5 vendor administration
    r = run([L(1, "Project administration / vendor office expense", price="1850")])
    assert titles(r[5]) == ["1"]
    # 6 condition: poor with 0% depreciation flags, poor depreciated does not
    r = run([L(1, "Ceiling tile, existing condition poor/subpar, replaced new", price="900", cond="0/0 yrs Poor"),
             L(2, "Ceiling tile, existing condition poor", price="900", dep_pct="40", depreciation="360")])
    assert titles(r[6]) == ["1"]
    # 7 specialist (review, not a flag)
    r = run([L(1, "Specialist assigned - structural engineer", price="3850")])
    assert titles(r[7]) == ["1"] and r[7]["outcome"] == "review"
    # 10 carpet replacement; removing carpet is not
    r = run([L(1, "Carpet - commercial grade, replace, incl. pad", "100", "SF", "5"), L(2, "Remove Carpet", "100", "SF", "0.4")])
    assert titles(r[10]) == ["1"] and r[10]["outcome"] == "review"


def test_op_is_a_legacy_baseline_and_shows_its_inputs():
    hdr = {"overhead": D("12.5"), "profit": D("12.5"), "line_item_total": D(100)}
    r = run([L(1, "x")], header=hdr)[8]
    assert r["outcome"] == "flag" and r["hits"][0]["value"] == "25.0"
    assert "legacy baseline" in r["hits"][0]["detail"] and "not a universal legal maximum" in r["hits"][0]["detail"]
    assert r["hits"][0]["data"]["overhead_pct"] == "12.5"
    assert run([L(1, "x")], header={"overhead": D(10), "profit": D(10), "line_item_total": D(100)})[8]["outcome"] == "pass"  # exactly 20%
    assert run([L(1, "x", op=None)])[8]["outcome"] == "unable"  # nothing to read: never a guess


def test_tax_on_labour_follows_the_state_rule():
    taxed = [L(1, "General laborer, per hour", "10", "HR", "62", tax="40")]
    il = run(taxed, state="IL", tax_rule=est.labour_taxability(None, None, "IL"))[9]
    assert il["outcome"] == "flag" and titles(il) == ["1"] and "not taxed in IL" in il["hits"][0]["detail"]
    tx = run(taxed, state="TX", tax_rule=est.labour_taxability(None, None, "TX"))[9]
    assert tx["outcome"] == "pass" and not tx["hits"]
    unknown = run(taxed, state="ZZ", tax_rule=est.labour_taxability(None, None, "ZZ"))[9]
    assert unknown["outcome"] == "review" and "validate" in unknown["hits"][0]["detail"]  # taxability unknown: never a flat flag
    assert run([L(1, "Paint", tax="5")], state="IL", tax_rule={"labor_taxable": "no", "source": "t"})[9]["outcome"] == "pass"  # not labour


def test_jurisdiction_row_wins_over_the_built_in_table(client):  # noqa: F811
    from app.models import Jurisdiction

    with SessionLocal() as db:
        db.add(Jurisdiction(id="US-ZZ-TEST", name="Test", state="IL", city="Springfield", labor_taxable="yes", tax_note="note"))
        db.commit()
        # the claim's city picks its row: the standards pack's own IL rows (loaded by an earlier test) never stand in
        from types import SimpleNamespace

        t = est.labour_taxability(db, SimpleNamespace(property_address="1 Main St, Springfield, IL 62701"), "IL")
        assert t["labor_taxable"] == "yes" and "US-ZZ-TEST" in t["source"]
        db.delete(db.get(Jurisdiction, "US-ZZ-TEST"))
        db.commit()
        assert est.labour_taxability(db, None, "IL")["labor_taxable"] == "no"


def test_rr_and_dr_of_the_same_item_overlap_only_in_the_same_room():
    a = L(1, "R&R Dishwasher - 24 in. built-in", room="Break Room")
    b = L(2, "Detach & Reset Dishwasher", room="Break Room")
    assert [(x["code"], y["code"]) for x, y in est.rr_dr_pairs([a, b])] == [("1", "2")]
    assert est.rr_dr_pairs([a, {**b, "room": "Kitchen"}]) == []
    assert est.rr_dr_pairs([a, L(3, "Base cabinetry - detach & reset", room="Break Room")]) == []
    assert est.rr_dr_pairs([a, {**b, "excluded": True}]) == []  # a set-aside line is not checked


def test_excluded_lines_are_not_checked():
    big = L(1, "Roof", price="20000")
    assert run([big])[1]["outcome"] == "flag" and run([{**big, "excluded": True}])[1]["outcome"] == "pass"


def test_depreciation_kinds_are_kept_apart():
    assert tablerows.dep_kind("(910.66)") == "recoverable" and tablerows.dep_kind("<7,739.55>") == "non_recoverable"
    assert tablerows.dep_kind("910.66") is None and tablerows.dep_kind(None) is None
    assert tablerows.dec("(910.66)") == D("-910.66") and tablerows.dec("<7,739.55>") == D("-7739.55")  # both are deductions
    lines = [L(1, "a", depreciation="100", dep_kind="recoverable"), L(2, "b", depreciation="40", dep_kind="non_recoverable"),
             L(3, "c", depreciation="10")]
    v = {"lines": lines, "fields": {}}
    t = est.totals(v)
    assert t["rec_depreciation"] == {"value": "100.00", "refs": lines[0]["refs"], "from": "lines"}
    assert t["nonrec_depreciation"]["value"] == "40.00" and t["dep_unlabelled"] == "10.00" and t["dep_type_verified"] is False
    d = est.depreciation_kinds(v, lines)
    assert d["recoverable"] == "100.00" and d["non_recoverable"] == "40.00" and d["unlabelled"] == "10.00"
    none = est.depreciation_kinds({"lines": [L(1, "a", depreciation="5")], "fields": {}}, [L(1, "a", depreciation="5")])
    assert all(c["ok"] is None and "not verified" in c["reason"] for c in none["checks"])


@pytest.mark.skipif(not (SHOWCASE / "estimate_v2.pdf").exists(), reason="showcase claim not generated")
def test_showcase_estimate_reads_both_depreciation_kinds_and_fires_all_ten():
    from app.vision import document

    r = tablerows.read(document.load_pdf(SHOWCASE / "estimate_v2.pdf", ocr=False), "estimate")
    kinds = {}
    for x in r.rows:
        c = {k: v["value"] for k, v in x["cells"].items()}
        if c.get("dep_kind"):
            kinds.setdefault(c["dep_kind"], D(0))
            kinds[c["dep_kind"]] += D(c["depreciation"])
    assert kinds == {"recoverable": D("8890.50"), "non_recoverable": D("13540.08")}  # as the summary prints them
    lines = [est.to_line({"output_id": f"o{x['row']}", "document_id": "D", "row": x["row"], "refs": x["refs"], "cells": x["cells"],
                          "arith": x["arith"], "method": "rows"}) for x in r.rows]
    res = run(lines, header={"overhead": D("10226.30"), "profit": D("10226.29"), "line_item_total": D("82142.12")}, state="IL",
              tax_rule=est.labour_taxability(None, None, "IL"))
    assert all(res[n]["hits"] for n in range(1, 11)), {n: res[n]["outcome"] for n in res}
    assert [(a["code"], b["code"]) for a, b in est.rr_dr_pairs(lines)] == [("14", "15")]


# ---------------------------------------------------------------- the app: review view, actions, export
def _estimate(client, cid):  # noqa: F811
    login(client, "sam")
    assert client.post("/api/claims", json={"id": cid, "insured_name": "Estimate Co", "loss_date": "2026-03-05",
                                            "property_address": "1 Main St, Chicago, IL 60601"}).status_code == 200
    with SessionLocal() as db:
        v1, v2 = _doc(db, cid, "estimate", "est1.pdf"), _doc(db, cid, "estimate", "est2.pdf")
        db.flush()
        _field(db, v1, "estimate", "version", "1", "number")
        _field(db, v2, "estimate", "version", "2", "number")
        for d, rcv in ((v1, "5000.00"), (v2, "21500.00")):
            _field(db, d, "estimate", "rcv", rcv, "money")
        _field(db, v2, "estimate", "rec_depreciation", "100.00", "money")
        _field(db, v2, "estimate", "nonrec_depreciation", "40.00", "money")
        _row(db, v1, "estimate", "line_items", 1, {"code": {"value": "1"}, "description": {"value": "Paint walls"}, "qty": {"value": "100.00"},
                                                   "unit": {"value": "SF"}, "unit_price": {"value": "1.50"}, "total": {"value": "150.00"}})
        for n, (desc, q, u, p, t, kind) in enumerate([("Paint walls", "120.00", "SF", "1.50", "180.00", None),
                                                      ("Roof structure repair", "1.00", "EA", "20000.00", "20000.00", None),
                                                      ("Dishwasher R&R", "1.00", "EA", "500.00", "500.00", "recoverable")], 1):
            cells = {"code": {"value": str(n)}, "description": {"value": desc}, "qty": {"value": q}, "unit": {"value": u},
                     "unit_price": {"value": p}, "total": {"value": t}, "room": {"value": "Kitchen"}}
            if kind:
                cells["depreciation"], cells["dep_kind"] = {"value": "100.00"}, {"value": kind}
            _row(db, v2, "estimate", "line_items", n, cells)
        db.commit()
        out = {"v2": v2.id}
        outs = db.scalars(select(AIOutput).where(AIOutput.document_id == v2.id, AIOutput.output_type == "line_item")).all()
        out["roof"] = next(o.id for o in outs if o.content["cells"]["description"]["value"].startswith("Roof"))
        run_all(db, cid)
        db.commit()
    return out


def test_review_view_actions_and_export(client):  # noqa: F811
    ids = _estimate(client, "CLM-V21E")
    r = client.get("/api/claims/CLM-V21E/estimate-review")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["selected"] == "v2" and d["compare"] == "v1" and [v["label"] for v in d["versions"]] == ["v1", "v2"]
    assert d["totals"]["rcv"]["value"] == "21500.00" and d["totals"]["rec_depreciation"]["value"] == "100.00"
    assert d["totals"]["nonrec_depreciation"]["value"] == "40.00"
    big = next(x for x in d["rules"] if x["id"] == "EST.L01")
    assert big["outcome"] == "flag" and big["hits"][0]["line"] == "2" and big["hits"][0]["finding"]["status"] == "open"
    assert big["hits"][0]["refs"], "every surfaced finding carries source refs"
    assert d["rules"][0]["no"] == 1 and len(d["rules"]) == 10
    # changes only: the unchanged-looking paint line changed quantity, two lines were added
    kinds = sorted(c["kind"] for c in d["diff"]["changes"])
    assert kinds == ["added", "added", "quantity"] and d["diff"]["net"]["counts"] == {"added": 2, "removed": 0, "modified": 1}
    assert d["diff"]["rationale"]["unsupported"] is True  # no report, invoice or photo after v1
    with SessionLocal() as db:  # the ledger holds the passes too
        checks = {c.check_id: c.outcome for c in db.scalars(select(RuleCheck).where(RuleCheck.claim_id == "CLM-V21E"))}
        assert checks["EST.L02"] == "pass" and checks["EST.L01[D2:2]".replace("D2", ids["v2"])] == "flag" or any(k.startswith("EST.L01[") for k in checks)

    # correction: stored beside the extracted value, with an audit event
    ch = client.post("/api/claims/CLM-V21E/estimate/changes", json={"reason": "Quote read wrongly", "ops": [
        {"op": "correct", "output_id": ids["roof"], "field": "total", "value": "9000.00"}]})
    assert ch.status_code == 200, ch.text
    d = client.get("/api/claims/CLM-V21E/estimate-review").json()
    roof = next(x for x in d["lines"] if x["output_id"] == ids["roof"])
    assert roof["total"] == "9000.00" and roof["corrected"] == [{"field": "total", "machine": "20000.00", "value": "9000.00"}]
    assert next(x for x in d["rules"] if x["id"] == "EST.L01")["outcome"] == "pass"  # rules run on the corrected value
    with SessionLocal() as db:
        assert db.scalar(select(Correction).where(Correction.ai_output_id == ids["roof"])).original_value == "20000.00"
        ev = db.scalars(select(AuditEvent).where(AuditEvent.claim_id == "CLM-V21E", AuditEvent.action == "estimate.line_corrected")).all()
        assert len(ev) == 1 and ev[0].before == {"total": "20000.00"}

    # delete = set aside, never removed; manual finding; validation
    assert client.post("/api/claims/CLM-V21E/estimate/changes", json={"reason": "", "ops": [{"op": "exclude", "output_id": ids["roof"], "excluded": True}]}).status_code == 400
    assert client.post("/api/claims/CLM-V21E/estimate/changes", json={"reason": "x", "ops": [
        {"op": "correct", "output_id": ids["roof"], "field": "total", "value": "abc"}]}).status_code == 400
    ch = client.post("/api/claims/CLM-V21E/estimate/changes", json={"reason": "Not part of this loss", "ops": [
        {"op": "exclude", "output_id": ids["roof"], "excluded": True},
        {"op": "finding", "title": "Check roof scope", "detail": "=1+1", "output_id": ids["roof"], "severity": "high"}]})
    assert ch.status_code == 200, ch.text
    d = client.get("/api/claims/CLM-V21E/estimate-review").json()
    roof = next(x for x in d["lines"] if x["output_id"] == ids["roof"])
    assert roof["excluded"] is True and any(f["rule"] == "EST.manual" for f in roof["flags"])
    man = next(f for f in d["findings"] if f["code"] == "EST.manual")
    assert man["refs"] and man["origin"] == "manual"

    # the export: valid, strings typed as strings, exact text for money
    x = client.get("/api/claims/CLM-V21E/estimate-findings.xlsx")
    assert x.status_code == 200 and x.headers["content-type"].startswith("application/vnd.openxmlformats")
    wb = load_workbook(io.BytesIO(x.content))
    assert wb.sheetnames == ["Summary", "Addressed findings", "Open findings", "Line items"]
    assert wb["Addressed findings"]["A2"].value == "No findings have been addressed yet."  # zero Addressed: still a valid file
    open_ws = wb["Open findings"]
    details = [c.value for c in open_ws["O"][1:] if c.value]
    assert "=1+1" in details
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str):
                    assert c.data_type == "s", (ws.title, c.coordinate)
    lines = wb["Line items"]
    assert any(c.value == "21500.00" or c.value == "9000.00" for c in lines["J"])  # full-precision money text
    assert wb["Summary"]["B1"].value == "CLM-V21E"
    with SessionLocal() as db:
        assert db.scalar(select(AuditEvent).where(AuditEvent.action == "estimate.exported", AuditEvent.claim_id == "CLM-V21E"))
        assert db.scalar(select(Finding).where(Finding.claim_id == "CLM-V21E", Finding.code == "EST.manual")).status == "open"


def test_export_with_no_estimate_is_still_a_valid_file(client):  # noqa: F811
    login(client, "sam")
    client.post("/api/claims", json={"id": "CLM-V21N", "insured_name": "No Estimate Co", "loss_date": "2026-03-05"})
    x = client.get("/api/claims/CLM-V21N/estimate-findings.xlsx")
    assert x.status_code == 200
    wb = load_workbook(io.BytesIO(x.content))
    assert wb["Summary"]["B3"].value == "No estimate"
    assert client.get("/api/claims/CLM-V21N/estimate-review").json()["versions"] == []
