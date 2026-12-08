"""The testing super admin (26 Nov 2026): every permission, the settlement done alone with each skipped control recorded,
permanent delete that keeps the audit trail and never reuses the number, and SUPERADMIN=off turning the account off."""
from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.config import settings
from app.db import SessionLocal, new_id
from app.models import AIOutput, AuditEvent, Approval, CallCheckpoint, Claim, Correction, Document, Finding, Job, JobLease, Page, User
from app.services import report, storage
from app.services.auth import PERMS, SUPER_ID
from app.services.jobs import runner
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_build3 import _flag, build_claim


@pytest.fixture(autouse=True, scope="module")
def _demo_claim():
    """CLM-SA1 is built from the demo's ground truth, so the demo price list checks it (as in test_build3)."""
    old = settings.demo_claims
    settings.demo_claims = old | {"CLM-SA1"}
    yield
    settings.demo_claims = old


def login_super(c):
    r = c.post("/api/auth/login", json={"username": "superadmin", "password": settings.superadmin_password})
    assert r.status_code == 200, r.text
    return r.json()


def trail(cid):
    with SessionLocal() as db:
        return list(db.scalars(select(AuditEvent).where(AuditEvent.claim_id == cid).order_by(AuditEvent.id)))


def test_super_admin_signs_in_with_every_permission(client):  # noqa: F811
    me = login_super(client)
    assert me["role"] == "super_admin" and me["role_label"] == "Super admin"
    assert me["perms"] == sorted(PERMS) and "claim.purge" in me["perms"]
    assert "superadmin" in {u["username"] for u in client.get("/api/auth/demo-users").json()}
    for name in ("hannah", "sam", "michael", "rachel"):  # nobody else can delete permanently
        login(client, name)
        assert "claim.purge" not in client.get("/api/auth/me").json()["perms"]


def test_super_admin_settles_a_claim_alone_and_each_skipped_control_is_recorded(client):  # noqa: F811
    cid = "CLM-SA1"
    ids = build_claim(client, cid)
    base = f"/api/claims/{cid}"
    login_super(client)
    est = client.get(f"{base}/estimate").json()["flags"]
    for cat, code, status, amount in [("quantity", "B3", "confirmed", "1200.00"), ("out_of_scope", "D4", "confirmed", "3500.00"),
                                      ("duplicate", "F4", "confirmed", "1500.00"), ("price", "C2", "dismissed", None)]:
        r = client.post(f"/api/findings/{_flag(est, cat, code)['finding']['id']}/disposition",
                        json={"status": status, "reason": f"{code} reviewed by the super admin", "amount": amount})
        assert r.status_code == 200, r.text
    r = client.post(f"{base}/payments/verify", json={"document_id": ids["payment_doc"], "amount": "10000.00",
                                                    "payment_ref": "PAY-77105", "note": "Matched to the payment ledger"})
    assert r.status_code == 200, r.text
    for key in ("initial_review", "coverage", "adjuster", "estimate", "financials"):
        assert client.post(f"{base}/stages/{key}/complete", json={"override": True, "reason": "Super admin test"}).status_code == 200
    v = client.get(f"{base}/settlement").json()
    assert v["can"]["override"] and v["can"]["approve"] and v["can"]["close_without_payment"]
    for x in v["live"]["exceptions"]:
        if x["treatment"] == "blocks":
            client.post(f"/api/findings/{x['finding_id']}/disposition", json={"status": "confirmed", "reason": "Confirmed", "amount": x["amount"]})

    v = client.post(f"{base}/settlement/calculate").json()
    assert v["calculation"]["result"]["net"] == "122960.00"
    v = client.post(f"{base}/settlement/submit", json={"comment": "Recommend ACV settlement per RS-DEMO-1", "acknowledge": True}).json()
    assert [a["status"] for a in v["calculation"]["approvals"]] == ["approved", "pending", "not_started"]
    for level in (2, 3):  # the same person at every level: segregation of duties and routing are skipped, and recorded
        r = client.post(f"{base}/settlement/approvals/{level}", json={"action": "approve", "comment": "Super admin test"})
        assert r.status_code == 200, r.text
    v = r.json()
    assert v["calculation"]["status"] == "approved" and v["stage"]["status"] == "in_progress"  # completes at closure (v2.1)
    with SessionLocal() as db:
        rules = {a.level: a.authority_rule for a in db.scalars(select(Approval).where(Approval.claim_id == cid))}
    assert rules[2].startswith("Super admin override") and "segregation of duties" in rules[2] and "routing" in rules[2]
    assert rules[3].startswith("Super admin override") and "authority limit" not in rules[3]  # its limit covers the amount
    ev = [e for e in trail(cid) if e.action == "approval.approve"]
    assert len(ev) == 2 and all(e.after["override"] == "super_admin" and "segregation of duties" in e.after["skipped_controls"]
                                for e in ev)

    pay = client.post(f"{base}/payments/request", json={}).json()["payments"][0]
    v = client.post(f"{base}/payments/{pay['id']}/status", json={"status": "confirmed", "external_ref": "PAY-1", "paid_on": "2026-04-20",
                                                                  "note": "Bank confirmation received"}).json()
    assert v["status"] == "settled" and v["payments"][0]["amount"] == "122960.00"
    client.post(f"{base}/report")
    v = client.post(f"{base}/close", json={"acknowledge": True}).json()
    assert v["locked"] and v["status"] == "closed"

    # an ordinary approver still meets every control
    login(client, "michael")
    assert client.get(f"{base}/settlement").json()["can"]["override"] is False


def _file_doc(db, cid: str, data: bytes, name: str) -> Document:
    sha, rel = storage.save_original(data, name)
    d = Document(id=new_id("DOC"), claim_id=cid, filename=name, sha256=sha, size=len(data), kind="image", storage_path=rel,
                 page_count=1, doc_type="photo", status="processed")
    db.add(d)
    db.flush()
    p, prel = storage.derived_path(d.id, "p1.jpg")
    p.write_bytes(data)
    db.add(Page(document_id=d.id, number=1, width=10, height=10, image_path=prel, source="none"))
    return d


def test_purge_deletes_rows_and_files_keeps_the_trail_and_never_reuses_the_number(client):  # noqa: F811
    login(client, "hannah")
    for cid in ("CLM-SP1", "CLM-SP2"):
        assert client.post("/api/claims", json={"id": cid, "insured_name": f"{cid} Co"}).status_code == 200
    shared, own = b"same photo bytes in two claims", b"a photo only claim one has"
    with SessionLocal() as db:
        d1, d2 = _file_doc(db, "CLM-SP1", shared, "shared.jpg"), _file_doc(db, "CLM-SP1", own, "own.jpg")
        d3 = _file_doc(db, "CLM-SP2", shared, "shared.jpg")
        out = AIOutput(id=new_id("OUT"), claim_id="CLM-SP1", stage_key="intake", document_id=d1.id, output_type="image_observation",
                       content={"observations": []}, model_metadata={"model": "test"})
        db.add(out)
        db.flush()
        db.add(Correction(claim_id="CLM-SP1", ai_output_id=out.id, entity="ai_output", field="x", corrected_value="y",
                          reason="test", user_id="U-HANDLER"))
        db.add(Finding(id=new_id("FND"), claim_id="CLM-SP1", stage_key="intake", code="T.1", title="Test finding"))
        job = Job(kind="photo", lane="gpu", claim_id="CLM-SP1", document_id=d1.id, status="running", attempts=1)
        db.add(job)
        db.flush()
        lease = JobLease(job_id=job.id, owner=runner.instance, pid=runner.pid)  # held by this live server
        db.add_all([lease, CallCheckpoint(job_id=job.id, key="k", task="photo", data={})])
        db.commit()
        paths = {d.id: (storage.abs_path(d.storage_path), settings.storage_dir / "derived" / d.id) for d in (d1, d2, d3)}
        job_id, d1_id, d2_id, d3_id = job.id, d1.id, d2.id, d3.id
    rep = report.report_dir("CLM-SP1") / "final_report.pdf"
    rep.write_bytes(b"%PDF-1.4 test")

    body = {"confirm": "CLM-SP1", "reason": "Test claim, delete for good"}
    assert client.post("/api/claims/CLM-SP1/purge", json=body).status_code == 403  # a handler cannot
    login(client, "rachel")
    assert client.post("/api/claims/CLM-SP1/purge", json=body).status_code == 403  # nor Leadership
    login_super(client)
    assert client.post("/api/claims/CLM-SP1/purge", json={"confirm": "CLM-SP2"}).status_code == 400  # the number typed again
    r = client.post("/api/claims/CLM-SP1/purge", json=body)
    assert r.status_code == 409 and "running" in r.json()["detail"]  # a step this server runs blocks it
    with SessionLocal() as db:
        db.delete(db.get(JobLease, job_id))  # the step's server stopped
        db.commit()
    r = client.post("/api/claims/CLM-SP1/purge", json=body)
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["rows"]["documents"] == 2 and res["rows"]["pages"] == 2 and res["rows"]["claims"] == 1
    assert res["rows"]["jobs"] == 1 and res["rows"]["call_checkpoints"] == 1 and res["rows"]["corrections"] == 1
    assert res["originals_kept"] == 1 and res["files_removed"] == 4  # two derived folders, the reports folder, one original

    with SessionLocal() as db:
        assert db.get(Claim, "CLM-SP1") is None and db.get(Document, d1_id) is None and db.get(Document, d2_id) is None
        for model in (AIOutput, Correction, Finding, Job):
            assert db.scalar(select(func.count()).select_from(model).where(model.claim_id == "CLM-SP1")) == 0
        assert db.scalar(select(func.count()).select_from(CallCheckpoint).where(CallCheckpoint.job_id == job_id)) == 0
        assert db.get(Document, d3_id) is not None  # the other claim keeps its document
    assert not paths[d1_id][1].exists() and not paths[d2_id][1].exists() and not rep.parent.exists()
    assert not paths[d2_id][0].exists()  # only this claim held that original
    assert paths[d1_id][0].exists() and paths[d3_id][0] == paths[d1_id][0]  # the shared original stays for CLM-SP2
    acts = [e.action for e in trail("CLM-SP1")]
    assert acts[0] == "claim.created" and acts[-1] == "claim.deleted"  # the audit trail stays
    deleted = trail("CLM-SP1")[-1]
    assert deleted.actor_role == "super_admin" and deleted.after["rows"]["documents"] == 2
    rows = client.get("/api/audit/events?claim=CLM-SP1&page_size=200").json()["items"]  # still on the Audit Trail
    assert {"claim.created", "claim.deleted"} <= {r["action"] for r in rows}

    # the number stays with its trail: typed again it is refused, and auto-numbering steps over it
    login(client, "hannah")
    r = client.post("/api/claims", json={"id": "clm-sp1", "insured_name": "Again"})
    assert r.status_code == 409 and "deleted permanently" in r.json()["detail"]
    first = client.post("/api/claims", json={"insured_name": "Numbered"}).json()["id"]
    login_super(client)
    assert client.post(f"/api/claims/{first}/purge", json={"confirm": first}).status_code == 200
    login(client, "hannah")
    again = client.post("/api/claims", json={"insured_name": "Numbered again"}).json()["id"]
    assert again != first

    # a removed claim can be deleted too, and the last document holding the shared original takes it along
    assert client.post("/api/claims/CLM-SP2/remove", json={"reason": "test"}).status_code == 200
    login_super(client)
    r = client.post("/api/claims/CLM-SP2/purge", json={"confirm": "clm-sp2"})
    assert r.status_code == 200 and r.json()["originals_kept"] == 0
    assert not paths[d3_id][0].exists()
    assert client.post("/api/claims/CLM-SP2/purge", json={"confirm": "CLM-SP2"}).status_code == 404


def test_superadmin_off_turns_the_account_off(client, monkeypatch):  # noqa: F811
    from app.main import ensure_super_admin

    login_super(client)
    monkeypatch.setattr(settings, "superadmin", False)
    assert ensure_super_admin() == "turned off"
    assert client.get("/api/auth/me").status_code == 401  # its open session stops too
    r = client.post("/api/auth/login", json={"username": "superadmin", "password": settings.superadmin_password})
    assert r.status_code == 401
    assert "superadmin" not in {u["username"] for u in client.get("/api/auth/demo-users").json()}
    assert ensure_super_admin() == "off"  # nothing more to do
    monkeypatch.setattr(settings, "superadmin", True)
    assert ensure_super_admin() == "updated"
    login_super(client)
    with SessionLocal() as db:
        acts = [e.action for e in db.scalars(select(AuditEvent).where(AuditEvent.entity_id == SUPER_ID).order_by(AuditEvent.id))]
        assert acts[-2:] == ["user.super_admin_off", "user.super_admin_on"]
        assert db.get(User, SUPER_ID).active is True


def test_test_login_has_every_power_and_follows_the_superadmin_switch(client, monkeypatch):  # noqa: F811
    """8 Dec 2026: the "test" demo login. No TESTADMIN_PASSWORD: no account. With one: every permission, like the super
    admin. SUPERADMIN=off turns it off too."""
    from app.main import ensure_super_admin
    from app.services.auth import TEST_ID

    monkeypatch.setattr(settings, "testadmin_password", "")
    ensure_super_admin()
    with SessionLocal() as db:
        assert db.get(User, TEST_ID) is None
    assert client.post("/api/auth/login", json={"username": "test", "password": "x"}).status_code == 401

    monkeypatch.setattr(settings, "testadmin_password", "test-demo")
    ensure_super_admin()
    r = client.post("/api/auth/login", json={"username": "test", "password": "test-demo"})
    assert r.status_code == 200, r.text
    me = r.json()
    assert me["role"] == "super_admin" and me["perms"] == sorted(PERMS) and "claim.purge" in me["perms"]
    assert client.post("/api/auth/login", json={"username": "test", "password": "wrong"}).status_code == 401

    client.post("/api/auth/login", json={"username": "test", "password": "test-demo"})
    monkeypatch.setattr(settings, "superadmin", False)
    ensure_super_admin()
    assert client.get("/api/auth/me").status_code == 401  # its open session stops too
    assert client.post("/api/auth/login", json={"username": "test", "password": "test-demo"}).status_code == 401
    monkeypatch.setattr(settings, "superadmin", True)
    ensure_super_admin()
    with SessionLocal() as db:
        assert db.get(User, TEST_ID).active is True
        assert db.get(User, SUPER_ID).active is True
    monkeypatch.setattr(settings, "testadmin_password", "")
    assert ensure_super_admin() == "ready"  # the test login goes off again for the other tests
