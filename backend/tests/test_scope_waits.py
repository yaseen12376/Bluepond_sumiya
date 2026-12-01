"""The scope check waits for the adjuster's damage inventory (30 Nov 2026, the user's choice). With no damage item in the
file, every estimate line read "not in the adjuster's damage inventory" (CLM-90010: no adjuster report, 26 flags;
CLM-90011: none of its report's items read, 30 flags). One note says why instead, and the price and duplicate checks
still run, as the reconciliation waits for a supported scope (PRD v2.1 §12.2)."""
from __future__ import annotations

from decimal import Decimal as D

from app.db import SessionLocal, new_id
from app.models import AIOutput
from app.services.rules import estimate as est
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_build2 import _doc


def _l(row: int, code: str, desc: str, total: str = "20.00") -> dict:
    t = D(total)
    return {"output_id": f"OUT-{row}", "document_id": "DOC-E", "row": row, "refs": [{"page": 1, "lines": []}], "code": code,
            "description": desc, "unit": "LF", "room": None, "qty": D("10"), "unit_price": t / 10, "total": t, "dep_pct": None,
            "depreciation": None, "acv": t, "arith_ok": True, "method": "layout", "needs_review": False,
            "review_status": "unreviewed"}


LINES = [_l(1, "1", "Remove baseboard - 3 1/4 inch"), _l(2, "2", "Remove baseboard - 3 1/4 inch"), _l(3, "3", "Paint walls - two coats")]
ROOF = {"item_id": "DMG-09", "subject": "dmg:DMG-09", "values": {"component": "Roof shingles"}, "pre_existing": False, "refs": []}


def test_without_a_damage_item_the_scope_check_waits_and_the_duplicate_check_still_runs():
    fl, _, scope = est.flags({"lines": LINES}, [], {})
    assert scope == [] and [(f["category"], f["code"]) for f in fl] == [("duplicate", "2")]
    # the same lines against an inventory none of whose items they match: the check runs and flags both items
    fl, _, scope = est.flags({"lines": LINES}, [ROOF], {})
    assert len(scope) == 3 and {f["code"] for f in fl if f["category"] == "out_of_scope"} == {"1", "3"}
    assert ("duplicate", "2") in [(f["category"], f["code"]) for f in fl]


def test_the_estimate_page_says_why_the_scope_check_waits(client):  # noqa: F811
    cid = "CLM-SW1"
    login(client, "sam")
    assert client.post("/api/claims", json={"id": cid, "insured_name": "Scope Co", "loss_date": "2026-06-03"}).status_code == 200
    with SessionLocal() as db:
        d = _doc(db, cid, "estimate", "estimate.pdf")
        db.flush()
        for n, (code, desc) in enumerate((("1", "Remove baseboard - 3 1/4 inch"), ("2", "Paint walls - two coats")), 1):
            cells = {"code": code, "description": desc, "qty": "10.00", "unit": "LF", "unit_price": "2.00", "total": "20.00"}
            db.add(AIOutput(id=new_id("OUT"), claim_id=cid, stage_key="estimate", document_id=d.id, output_type="line_item",
                            key=f"line_items[{n}]", content={"table": "line_items", "row": n, "method": "model",
                                                             "cells": {k: {"value": v} for k, v in cells.items()}},
                            confidence=0.9, source_refs=[{"page": 1, "lines": []}], model_metadata={"model": "test"}))
        db.commit()

    e = client.get(f"/api/claims/{cid}/estimate").json()
    assert len(e["versions"]) == 1 and e["scope"] == []
    assert not [f for f in e["flags"] if f["category"] == "out_of_scope"]
    w = e["scope_waits"]
    assert w["title"] == est.SCOPE_WAITS and w["report"] is False
    assert w["detail"].startswith("No adjuster report is in the file yet.")

    with SessionLocal() as db:  # an adjuster report arrives, but none of its damage items is read
        _doc(db, cid, "adjuster_report", "adjuster.pdf")
        db.commit()
    w = client.get(f"/api/claims/{cid}/estimate").json()["scope_waits"]
    assert w["report"] is True and w["detail"].startswith("No damage item was read from the adjuster's report.")
