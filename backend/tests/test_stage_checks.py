"""Claim pages (5 Dec 2026): each stage's checks by outcome on the claim, and the folded verified list per stage."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.db import SessionLocal, init_db
from app.models import Claim, RuleCheck
from app.services import workflow
from seed import seed as seedmod


@pytest.fixture(scope="module")
def client():
    init_db()
    with SessionLocal() as db:
        seedmod.seed_users(db)
        c = Claim(id="CLM-SC1", insured_name="Checks Co", status="in_review")
        db.add(c)
        workflow.ensure_stages(db, c)
        rows = [("initial_review", "pass", "Insured name: FNOL vs policy", "Ada Lane", "Ada Lane"),
                ("initial_review", "pass", "Date of loss within the policy period", "2026-03-04", "2026-01-01 to 2026-12-31"),
                ("initial_review", "flag", "Mold sublimit", None, None),
                ("initial_review", "unable", "Participation percentage", None, None),
                ("initial_review", "na", "Business Income content excluded", None, None),
                ("estimate", "pass", "O&P rate", "10%", "10%")]
        for i, (sk, oc, label, v, ref) in enumerate(rows):
            db.add(RuleCheck(claim_id="CLM-SC1", stage_key=sk, check_id=f"T.{i}", label=label, outcome=oc, value=v,
                             reference=ref, seq=i, source_refs=[{"document_id": "D1", "page": 2}] if oc == "pass" else None))
        db.commit()
    from app.main import app
    with TestClient(app) as tc:
        r = tc.post("/api/auth/login", json={"username": "sam", "password": settings.demo_password})
        assert r.status_code == 200, r.text
        yield tc


def test_claim_stage_rows_carry_check_counts(client):
    st = {s["key"]: s for s in client.get("/api/claims/CLM-SC1").json()["stages"]}
    assert st["initial_review"]["checks"] == {"pass": 2, "flag": 1, "unable": 1, "na": 1}
    assert st["estimate"]["checks"] == {"pass": 1}
    assert st["settlement"]["checks"] == {}


def test_stage_checks_lists_passed_unable_and_na_in_order(client):
    r = client.get("/api/claims/CLM-SC1/checks", params={"stage": "initial_review"}).json()
    assert r["stage"] == "initial_review"
    assert [c["label"] for c in r["passed"]] == ["Insured name: FNOL vs policy", "Date of loss within the policy period"]
    assert r["passed"][1]["reference"] == "2026-01-01 to 2026-12-31"
    assert r["passed"][0]["source_refs"] == [{"document_id": "D1", "page": 2}]
    assert [c["label"] for c in r["unable"]] == ["Participation percentage"]
    assert [c["label"] for c in r["not_applicable"]] == ["Business Income content excluded"]
    # a flagged check is the stage's review list, not this one
    assert all(c["label"] != "Mold sublimit" for c in r["passed"] + r["unable"] + r["not_applicable"])
    assert r["counts"]["flag"] == 1 and r["evaluated_at"]


def test_stage_checks_rejects_unknown_stage_and_claim(client):
    assert client.get("/api/claims/CLM-SC1/checks", params={"stage": "nope"}).status_code == 404
    assert client.get("/api/claims/CLM-NOPE/checks", params={"stage": "estimate"}).status_code == 404
    empty = client.get("/api/claims/CLM-SC1/checks", params={"stage": "settlement"}).json()
    assert empty["passed"] == [] and empty["evaluated_at"] is None
