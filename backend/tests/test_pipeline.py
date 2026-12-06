"""End-to-end API + pipeline test with a fake model (no GPU): upload -> ingest -> classify -> extract ->
rules -> review/correct, plus audit immutability."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import SessionLocal, engine, init_db
from app.services import workflow
from app.services.jobs import HANDLERS, runner
from app.vision import grounding as g
from app.vision.providers import ollama
from seed import seed as seedmod

FNOL = Path(__file__).resolve().parent.parent / "seed" / "out" / "CLM-78452" / "fnol.pdf"
TRUTH = {"policy_number": "PN-456721", "carrier": "Great Lakes Mutual Insurance Co.", "insured_name": "Riverside Retail LLC",
         "property_address": "123 Lakeview Ave, Chicago, IL 60614", "date_of_loss": "2026-03-05", "date_reported": "2026-03-06",
         "loss_type": "water", "cause_of_loss": "Pipe burst in utility room", "reported_amount": "185000.00",
         "contact_name": "Maria Lopez", "contact_phone": "(312) 555-0148", "contact_email": "maria.lopez@riversideretail.example",
         "claim_number": "", "loss_description": "staff found water flowing from a"}


def fake_chat_json(self, *, model, system, prompt, schema, images=None, **kw):
    props = schema["properties"]
    if "doc_type" in props:
        return {"doc_type": "fnol", "confidence": "high", "title": "Property loss notice", "reason": "FNOL title"}, {"model": model, "latency_s": 0.1}
    lines = dict(re.findall(r"^\[(p\d+:L\d+)\] (.*)$", prompt, re.M))
    out = {}
    for name in props:
        v = TRUTH.get(name, "")
        cite = [i for i, t in lines.items() if v and g.score(v, t, g.kind_of(name)) >= 0.85][:1]
        out[name] = {"value": v, "lines": cite, "confidence": "high"}
    return out, {"model": model, "latency_s": 0.1, "output_tokens": 10}


def drain(db):
    while True:
        job = runner._next(db, "cpu") or runner._next(db, "gpu")
        if not job:
            return
        HANDLERS[job.kind](db, job)
        job.status = "done"
        db.commit()
        workflow.refresh(db, job.claim_id)
        db.commit()


@pytest.fixture(scope="module")
def client():
    init_db()
    with SessionLocal() as db:
        seedmod.seed_users(db)
        db.commit()
    from app.main import app
    with TestClient(app) as c:
        yield c


def login(c, user):
    r = c.post("/api/auth/login", json={"username": user, "password": "test-pass"})
    assert r.status_code == 200, r.text
    return r.json()


def test_flow(client, monkeypatch):
    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", fake_chat_json)
    monkeypatch.setattr(ollama.OllamaProvider, "ensure_only", lambda self, m: None)
    assert client.post("/api/auth/login", json={"username": "hannah", "password": "nope"}).status_code == 401
    me = login(client, "hannah")
    assert me["role"] == "adjuster" and "claim.create" in me["perms"]
    cid = client.post("/api/claims", json={"id": "CLM-T1", "insured_name": "Riverside Retail LLC", "policy_number": "PN-456721",
                                            "property_address": "123 Lakeview Ave, Chicago, IL 60614", "loss_type": "water"}).json()["id"]
    r = client.post(f"/api/claims/{cid}/documents", files=[("files", ("fnol.pdf", FNOL.read_bytes(), "application/pdf"))])
    assert r.status_code == 200, r.text
    # same file again -> flagged as duplicate, not processed twice
    r2 = client.post(f"/api/claims/{cid}/documents", files=[("files", ("copy.pdf", FNOL.read_bytes(), "application/pdf"))])
    assert r2.json()[0]["status"] == "duplicate"
    assert client.post(f"/api/claims/{cid}/submit").status_code == 200
    with SessionLocal() as db:
        drain(db)
    docs = client.get(f"/api/claims/{cid}/documents").json()
    main = next(d for d in docs if d["status"] != "duplicate")
    assert main["doc_type"] == "fnol" and main["status"] == "processed", main
    page = client.get(f"/files/documents/{main['id']}/pages/1")
    assert page.status_code == 200 and page.headers["content-type"] == "image/png"

    ir = client.get(f"/api/claims/{cid}/initial-review").json()
    fields = {f["name"]: f for f in ir["fields"]}
    assert fields["policy_number"]["check"]["status"] == "verified"
    assert fields["policy_number"]["refs"][0]["page"] == 1
    assert fields["reported_amount"]["confidence"] > 0.9
    vals = {v["code"]: v["outcome"] for v in ir["validations"]}
    assert vals["policy_number_format"] == "pass" and vals["date_sequence"] == "pass" and vals["loss_type"] == "pass"
    assert vals["insured_policy_match"] == "not_applicable"

    # correction keeps the machine value
    oid = fields["contact_phone"]["output_id"]
    assert client.post(f"/api/outputs/{oid}/review", json={"action": "correct", "value": "(312) 555-0199"}).status_code == 400
    assert client.post(f"/api/outputs/{oid}/review", json={"action": "correct", "value": "(312) 555-0199",
                                                         "reason": "Updated by phone"}).status_code == 200
    f2 = {f["name"]: f for f in client.get(f"/api/claims/{cid}/initial-review").json()["fields"]}["contact_phone"]
    assert f2["value"] == "(312) 555-0199" and f2["machine_value"] == "(312) 555-0148" and len(f2["history"]) == 1

    login(client, "michael")  # PRD v2.1: Leadership opens the same claim
    assert client.get(f"/api/claims/{cid}").status_code == 200

    detail = client.get(f"/api/claims/{cid}").json()
    assert [s["key"] for s in detail["stages"]][:2] == ["intake", "initial_review"]
    assert detail["stages"][0]["status"] == "completed"
    assert any(a["action"] == "ai_output.correct" for a in detail["activity"])

    with engine.begin() as conn, pytest.raises(Exception):
        conn.execute(text("UPDATE audit_events SET action='tampered'"))


def test_extract_job_scores_fields_and_rereads_a_disputed_value(client, monkeypatch):
    """A4 wiring: every extracted value gets its calibrated confidence (Verified over the threshold, the review names
    the signals that failed), and a value the signals dispute is read again from its region; the re-read is a signal
    stored next to the value, never a replacement."""
    import numpy as np

    from app.vision import confidence as cf

    calls: list[str] = []

    def fake(self, *, model, system, prompt, schema, images=None, task="extract", **kw):
        calls.append(task)
        props = schema["properties"]
        if "legible" in props:  # the targeted re-read: what the 300 DPI crop prints
            return {"value": "(312) 555-0148", "label": "Phone", "legible": True}, {"model": model, "latency_s": 0.1}
        if "doc_type" in props:
            return {"doc_type": "fnol", "confidence": "high", "title": "Property loss notice", "reason": "FNOL title"}, {"model": model}
        data, meta = fake_chat_json(self, model=model, system=system, prompt=prompt, schema=schema, images=images)
        if "contact_phone" in data:  # the model misreads one digit; its cited line prints 0148
            data["contact_phone"]["value"] = "(312) 555-0149"
        return data, meta

    w = np.zeros(len(cf.NAMES))
    w[cf.NAMES.index("ground_verified")] = 8.0
    w[cf.NAMES.index("kv_disagree")] = -6.0
    w[cf.NAMES.index("reread_disagree")] = -6.0
    model = cf.Model(names=list(cf.NAMES), w=w, b=-4.0, threshold=0.9)
    monkeypatch.setattr(cf, "load_weights", lambda path=None: model)
    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", fake)
    monkeypatch.setattr(ollama.OllamaProvider, "ensure_only", lambda self, m: None)
    login(client, "hannah")
    cid = client.post("/api/claims", json={"id": "CLM-T2", "insured_name": "Riverside Retail LLC"}).json()["id"]
    pdf = FNOL.read_bytes() + b"\n% CLM-T2"  # not a duplicate of the other test's upload
    assert client.post(f"/api/claims/{cid}/documents", files=[("files", ("fnol.pdf", pdf, "application/pdf"))]).status_code == 200
    assert client.post(f"/api/claims/{cid}/submit").status_code == 200
    with SessionLocal() as db:
        drain(db)
    fields = {f["name"]: f for f in client.get(f"/api/claims/{cid}/initial-review").json()["fields"]}
    pn = fields["policy_number"]
    assert pn["calibrated"]["verified"] is True and pn["confidence"] == pn["calibrated"]["p"] and not pn["needs_review"]
    ph = fields["contact_phone"]
    assert ph["value"] == "(312) 555-0149"  # the extracted value stays as read
    assert ph["reread"]["status"] == "disagree" and ph["reread"]["value"] == "(312) 555-0148"
    assert ph["reread"]["source_refs"][0]["page"] == 1 and ph["reread"]["source_refs"][0]["dpi"] == 300
    assert ph["calibrated"]["verified"] is False and ph["needs_review"]
    assert any("re-read" in why or "label reads" in why for why in ph["calibrated"]["failed"]), ph["calibrated"]["failed"]
    assert calls.count("reread") >= 1



def test_extract_job_keeps_the_answer_the_box_check_turned_down(client, monkeypatch):
    """form-v1 + ICR-v2.2: a field the box check left "not found" keeps the answer it turned down, with the box and the
    lines it is printed in (check.rejected), so Initial Review can say why and show where. The value stays empty."""
    from app.services import pipeline as pl

    real = pl.extract
    mail = "PO Box 12, Chicago, IL 60601"

    def ext(content, dt, **kw):
        r = real(content, dt, **kw)
        f = r["fields"]["property_address"]
        r["fields"]["property_address"] = {
            **f, "value": None, "raw_value": mail, "confidence": None, "review": False,
            "check": {"status": "missing", "match": 0.0, "lines": [], "refs": [], "ocr_conf": None,
                      "note": f"Not taken: \"{mail}\" is printed in the «INSURED'S MAILING ADDRESS» box, which is not where "
                              "the property address is printed",
                      "rejected": [{"value": mail, "box": "INSURED'S MAILING ADDRESS", "reason": "a mailing address box",
                                    "lines": ["p1:L9"], "refs": [{"page": 1, "bbox": [0.1, 0.2, 0.4, 0.22], "lines": ["p1:L9"]}],
                                    "context": ["INSURED'S MAILING ADDRESS"]}]}}
        return r

    monkeypatch.setattr(pl, "extract", ext)
    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", fake_chat_json)
    monkeypatch.setattr(ollama.OllamaProvider, "ensure_only", lambda self, m: None)
    login(client, "hannah")
    cid = client.post("/api/claims", json={"id": "CLM-T3", "insured_name": "Riverside Retail LLC"}).json()["id"]
    pdf = FNOL.read_bytes() + b"\n% CLM-T3"
    assert client.post(f"/api/claims/{cid}/documents", files=[("files", ("fnol.pdf", pdf, "application/pdf"))]).status_code == 200
    assert client.post(f"/api/claims/{cid}/submit").status_code == 200
    with SessionLocal() as db:
        drain(db)
    pa = {f["name"]: f for f in client.get(f"/api/claims/{cid}/initial-review").json()["fields"]}["property_address"]
    assert pa["value"] is None and pa["raw_value"] == mail and pa["check"]["note"].startswith("Not taken")
    rej = pa["check"]["rejected"][0]
    assert rej["box"] == "INSURED'S MAILING ADDRESS" and rej["lines"] == ["p1:L9"] and rej["refs"][0]["page"] == 1
    assert "context" not in rej  # only what the screens use is stored
