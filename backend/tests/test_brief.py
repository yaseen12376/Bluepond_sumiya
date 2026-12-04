"""The claim Brief (UI v2): four key figures with their sources, money as strings, and the folded section's counts.
Asking for it never queues a job (the Bottom line keeps its own endpoint)."""
from __future__ import annotations

from decimal import Decimal

from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import Job
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_build3 import build_claim


def _jobs() -> int:
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(Job)) or 0


def test_brief_of_a_new_claim(client):  # noqa: F811
    login(client, "sam")
    assert client.post("/api/claims", json={"id": "CLM-BR0", "insured_name": "Brief Test LLC", "reported_amount": "12500.00"}).status_code == 200
    before = _jobs()
    b = client.get("/api/claims/CLM-BR0/brief").json()
    assert [f["key"] for f in b["figures"]] == ["reported", "exposure", "settlement", "open"]
    fig = {f["key"]: f for f in b["figures"]}
    assert fig["reported"]["amount"] == "12500.00"
    assert fig["exposure"]["amount"] == "12500.00" and fig["exposure"]["note"] == "Reported amount (FNOL)"
    assert fig["settlement"]["amount"] is None and fig["settlement"]["note"] == "Not calculated yet"
    assert fig["open"]["value"] == 0 and fig["open"]["leakage_under_review"] == "0.00"
    # "Open items": the total the stage tracker adds up to (2 Dec 2026), here nothing at all
    assert fig["open"]["label"] == "Open items" and fig["open"]["value"] == sum(s["open_items"] for s in client.get("/api/claims/CLM-BR0").json()["stages"])
    assert b["findings"] == {"open": 0, "blocking": 0, "closed": 0, "open_by_stage": {}}
    assert b["documents"]["total"] == 0 and b["ai"] == {"waiting": 0, "reviewed": 0}
    assert _jobs() == before  # the Brief never queues the local model


def test_brief_of_a_built_claim(client):  # noqa: F811
    build_claim(client, "CLM-BR1")
    b = client.get("/api/claims/CLM-BR1/brief").json()
    fig = {f["key"]: f for f in b["figures"]}
    # the adjuster's recommended reserve, with the line it was read from
    assert fig["exposure"]["amount"] == "170000.00" and fig["exposure"]["refs"]
    for f in b["figures"]:  # money is a string, never a float
        assert f["amount"] is None or isinstance(f["amount"], str) and Decimal(f["amount"]) >= 0
    o = fig["open"]
    # "Open items" (2 Dec 2026): the stage tracker's total, of which the open findings are one part
    stages = client.get("/api/claims/CLM-BR1").json()["stages"]
    assert o["value"] == sum(s["open_items"] for s in stages) >= b["findings"]["open"] >= o["blocking"]
    for k in ("leakage_under_review", "leakage_confirmed", "variance_under_review", "variance_confirmed"):
        assert isinstance(o[k], str)
    assert b["documents"]["total"] >= 8 and b["documents"]["photos"] == 1
    assert sum(t["count"] for t in b["documents"]["by_type"]) == b["documents"]["total"]


def test_brief_needs_sign_in_and_a_live_claim(client):  # noqa: F811
    client.post("/api/auth/logout")
    assert client.get("/api/claims/CLM-BR0/brief").status_code == 401
    login(client, "sam")
    assert client.get("/api/claims/CLM-NOPE/brief").status_code == 404
