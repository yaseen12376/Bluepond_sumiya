"""PRD v2.1 §9-10: several adjuster reports, report differences, expert fee vs invoice, missing referenced reports,
photo scope prompts. Synthetic data only."""
from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select

from app.db import SessionLocal, new_id
from app.models import AIOutput, Document, Finding, RuleCheck
from app.services.rules import adjuster as A
from app.services.rules import run_all
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)


def F(value, doc="D1", page=1):
    return {"value": value, "refs": [{"document_id": doc, "page": page}]}


def test_report_vs_fnol_differences():
    fnol = {"cause_of_loss": F("Burst supply pipe"), "date_of_loss": F("2026-09-18"), "property_address": F("455 Elm Street, Chicago"),
            "loss_description": F("Water spread through the ceiling and carpet.")}
    pol = {"participation_pct": F("50%")}
    r2 = {"cause_of_loss": F("Long-term leak at supply line fitting", "R2"), "date_of_loss": F("2026-09-17", "R2"),
          "participation_pct": F("60%", "R2"), "loss_location": F("455 Elm Street, Chicago", "R2")}
    rows = {r["key"]: r for r in A.compare_report(fnol, pol, r2, [])}
    assert rows["participation"]["outcome"] == "contradiction" and "50%" in rows["participation"]["summary"] and "60%" in rows["participation"]["summary"]
    assert rows["circumstances"]["outcome"] == "contradiction" and "2026-09-17" in rows["circumstances"]["summary"]
    assert rows["cause"]["outcome"] == "contradiction"
    assert rows["location"]["outcome"] == "match"
    r1 = dict(r2, date_of_loss=F("2026-09-18"), participation_pct=F("50%"), cause_of_loss=F("Burst supply pipe"))
    assert {r["key"]: r["outcome"] for r in A.compare_report(fnol, pol, r1, [])}["participation"] == "match"


def test_report_progression_flags_material_changes():
    r1 = {"cause_of_loss": F("Sudden burst of a supply pipe"), "date_of_loss": F("2026-09-18"), "participation_pct": F("50%"),
          "estimate_of_loss": F("$96,000.00"), "experts": F("")}
    r2 = {"cause_of_loss": F("Long-term leak at supply line fitting"), "date_of_loss": F("2026-09-17"), "participation_pct": F("60%"),
          "estimate_of_loss": F("$112,500.00"), "experts": F("Dana Whitfield, P.E. (Structural engineer) - fee $3,850.00")}
    rows = {x["key"]: x for x in A.progression(r1, r2)}
    assert rows["cause"]["material"] and rows["date_of_loss"]["material"] and rows["participation"]["material"]
    assert rows["estimate_of_loss"]["material"] and rows["estimate_of_loss"]["delta"] == "16500.00"
    assert rows["experts"]["material"] and "Dana Whitfield" in rows["experts"]["summary"]
    same = {x["key"]: x for x in A.progression(r1, dict(r1))}
    assert not any(x["changed"] for x in same.values())
    small = {x["key"]: x for x in A.progression(r1, dict(r1, estimate_of_loss=F("$97,000.00")))}
    assert small["estimate_of_loss"]["changed"] and not small["estimate_of_loss"]["material"]  # inside the +/-10 % band


def test_parse_experts_and_fee_against_invoice():
    ex = A.parse_experts("Dana Whitfield, P.E. (Structural engineer, assigned 2026-09-25) - report fee $3,850.00; DryRight Restoration, mitigation")
    assert ex[0]["name"] == "Dana Whitfield, P.E." and ex[0]["fee"] == "3850.00" and ex[0]["role"] == "Structural engineer"
    assert ex[1]["fee"] is None and "DryRight" in ex[1]["name"]
    rep = {"experts": F("Dana Whitfield, P.E. - structural engineer - fee $3,850.00")}
    inv = [{"document_id": "I1", "filename": "invoice_engineer.pdf", "vendor": "Whitfield Engineering LLC", "total": "4350.00", "number": "W-1", "refs": []}]
    row = A.expert_panel(rep, inv, [])[0]
    assert row["outcome"] == "differs" and row["variance"] == "500.00" and row["invoice"]["document_id"] == "I1"
    assert A.expert_panel(rep, [dict(inv[0], total="3850.00")], [])[0]["outcome"] == "match"
    assert A.expert_panel(rep, [], [])[0]["outcome"] == "no_invoice"  # an expert without an invoice is called out, not assumed paid


def test_missing_referenced_report():
    class D:
        def __init__(self, i): self.id, self.filename = i, f"{i}.pdf"
    r1 = {"referenced_reports": F("Moisture mapping report by DryRight Restoration; Preliminary Report (Report 1)")}
    others = [{"seq": 1, "number": "AR-1", "label": "Report 1", "doc": D("R1")}]
    drying = [{"document_id": "L1", "filename": "drying_log.pdf", "text": "DryRight Restoration drying drying_log.pdf", "doc_type": "supporting_report"}]
    out = A.referenced_status(r1, others, drying)
    assert [o["present"] for o in out] == [False, True]  # a drying log shares only the firm's name with the cited moisture map
    assert A.referenced_status({"referenced_reports": F("None")}, [], []) == []
    assert A.referenced_status({"referenced_reports": F("Report 3")}, others, [])[0]["present"] is False


def _line(desc, qty="1", unit="EA"):
    return {"values": {"description": desc, "qty": qty, "unit": unit}, "refs": [{"document_id": "E1", "page": 2, "lines": ["p2:L4"]}]}


def _photo(i, boxes=(), text=""):
    return {"document_id": i, "filename": i + ".jpg", "output_id": "o" + i, "text": text, "analysed": True,
            "boxes": [{"index": n, "component": c, "damage_type": d, "description": "", "bbox": bb, "severity": "minor"} for n, (c, d, bb) in enumerate(boxes)]}


def test_scope_prompts_use_evidence_wording():
    lines = [_line("Water heater replacement", "2"), _line("Carpet - commercial grade, replace", "300", "SF"),
             _line("Paint accent wall - 3 coats", "48", "SF"), _line("Dishwasher - remove and replace"), _line("Dishwasher - detach and reset")]
    photos = [_photo("P1", [("water heater", "none", [0.1, 0.1, 0.4, 0.5])], "A water heater in a utility room"),
              _photo("P2", [("carpet", "staining", [0.4, 0.4, 0.5, 0.5])])]
    roof = {"year": 2021, "refs": [{"document_id": "S1", "page": 1}]}
    got = {p["code"] + p["key"]: p for p in A.scope_prompts(lines, photos, roof, 2026)}
    wh = got["PHO.count.water_heater"]
    assert "not evidenced in the supplied images" in wh["detail"] and "does not exist" in wh["detail"] and wh["outcome"] == "review"
    assert "no damage" not in wh["detail"].lower()
    assert got["PHO.scope.carpetlimited"]["refs"][0]["document_id"] == "E1"  # links to the estimate line
    assert got["PHO.scope.paint"]["outcome"] == "review" and "PHO.scope.dishwasher_overlap" in got and got["PHO.scope.dishwasher"]["outcome"] == "review"
    assert got["PHO.roof_condition"]["outcome"] == "pass"  # no weathering visible: no prompt
    weathered = [_photo("P3", [("roof", "weathering", [0.1, 0.1, 0.9, 0.5])])]
    r = {p["code"]: p for p in A.scope_prompts([], weathered, roof, 2026)}["PHO.roof_condition"]
    assert r["outcome"] == "review" and "review required" in r["detail"].lower() and "cannot show the roof's age" in r["detail"]


def _doc(db, cid, doc_type, name, kind="pdf"):
    d = Document(id=new_id("DOC"), claim_id=cid, filename=name, sha256=new_id("SHA"), size=1, kind=kind, storage_path="x",
                 page_count=1, doc_type=doc_type, doc_type_confidence=0.99, status="processed")
    db.add(d)
    return d


def _field(db, d, key, value, kind="text"):
    db.add(AIOutput(id=new_id("OUT"), claim_id=d.claim_id, stage_key="adjuster", document_id=d.id, output_type="extraction", key=key,
                    content={"value": value, "kind": kind, "check": {"status": "verified"}}, confidence=0.98,
                    source_refs=[{"page": 1, "bbox": [0.1, 0.1, 0.5, 0.2], "lines": ["p1:L1"]}], model_metadata={"model": "test"}))


def test_two_reports_end_to_end(client):  # noqa: F811
    login(client, "sam")
    cid = client.post("/api/claims", json={"id": "CLM-V21A", "insured_name": "Elmwood LLC", "loss_date": "2026-09-18"}).json()["id"]
    with SessionLocal() as db:
        fn, pol = _doc(db, cid, "fnol", "fnol.pdf"), _doc(db, cid, "policy", "policy.pdf")
        a1, a2 = _doc(db, cid, "adjuster_report", "adjuster_report_1.pdf"), _doc(db, cid, "adjuster_report", "adjuster_report_2.pdf")
        inv = _doc(db, cid, "invoice", "invoice_engineer.pdf")
        db.flush()
        for k, v in {"cause_of_loss": "Burst supply pipe", "date_of_loss": "2026-09-18", "property_address": "455 Elm Street, Chicago"}.items():
            _field(db, fn, k, v)
        _field(db, pol, "participation_pct", "50%")
        for d, seq, num, cause, dol, part, eol, refd, exp in (
                (a1, "1", "AR-1", "Burst supply pipe", "2026-09-18", "50%", "$96,000.00", "Moisture mapping report by DryRight Restoration", ""),
                (a2, "2", "AR-2", "Long-term leak at supply line fitting", "2026-09-17", "60%", "$112,500.00", "Report 1 (AR-1)",
                 "Dana Whitfield, P.E. - structural engineer - fee $3,850.00")):
            for k, v in {"report_sequence": seq, "report_number": num, "cause_of_loss": cause, "date_of_loss": dol, "participation_pct": part,
                         "estimate_of_loss": eol, "referenced_reports": refd, "experts": exp, "loss_location": "455 Elm Street, Chicago"}.items():
                _field(db, d, k, v)
        _field(db, inv, "vendor", "Whitfield Engineering LLC")
        _field(db, inv, "total", "4350.00", "money")
        db.commit()
        run_all(db, cid)
        db.commit()
        codes = {(f.code, f.title) for f in db.scalars(select(Finding).where(Finding.claim_id == cid))}
        names = {c for c, _ in codes}
        assert {"ADJ.rpt.participation", "ADJ.rpt.circumstances", "ADJ.rpt.cause", "ADJ.missing_report", "ADJ.expert_fee_vs_invoice",
                "ADJ.progress.participation", "ADJ.progress.estimate_of_loss"} <= names
        fee = db.scalars(select(Finding).where(Finding.claim_id == cid, Finding.code == "ADJ.expert_fee_vs_invoice")).one()
        assert fee.amount == Decimal("500.00") and fee.source_refs
        miss = db.scalars(select(Finding).where(Finding.claim_id == cid, Finding.code == "ADJ.missing_report")).one()
        assert "Report 1" in miss.title and "Moisture mapping" in miss.detail  # Report 2's own citation of Report 1 is present
        checks = db.scalars(select(RuleCheck).where(RuleCheck.claim_id == cid)).all()
        assert any(c.outcome == "pass" and c.check_id.startswith("ADJ.rpt.participation[r1]") for c in checks)  # passes are in the ledger
    v = client.get(f"/api/claims/{cid}/adjuster/reports").json()
    assert [r["label"] for r in v["reports"]] == ["Report 1", "Report 2"] and v["reports"][1]["status"] == "latest"
    part = next(d for d in v["reports"][1]["vs_fnol"] if d["key"] == "participation")
    assert part["flag"]["finding_id"].startswith("FND-") and part["flag"]["status"] == "open"
    assert v["estimate_of_loss"]["items"][1]["value"] == "112500.00" and "not the Estimate Report" in v["estimate_of_loss"]["note"]
    assert v["reports"][1]["experts"][0]["variance"] == "500.00"
    assert client.get(f"/api/claims/{cid}/photos/relevant").json() == {"items": [], "total_tied": 0}
