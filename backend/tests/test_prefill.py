"""prefill-v1: Create New Claim reads the dropped documents before the claim exists (services/prefill.py).

Synthetic documents only (seed/out/CLM-78452 and PDFs drawn here); no real model is called (the scan job's model is a
fake). Checks: the form's fields with their sources, the "check" marks, nothing created before Create Claim, and at
Create Claim the filed documents, the ai_outputs with source refs and the person's edits as corrections with audit."""
from __future__ import annotations

import re
from decimal import Decimal
from pathlib import Path

import fitz
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db import SessionLocal, init_db
from app.models import AIOutput, AuditEvent, Claim, Correction, Document, Job
from app.modules.intake import prefill
from app.vision import grounding as g
from app.vision.providers import ollama
from seed import seed as seedmod

SEED = Path(__file__).resolve().parent.parent / "seed" / "out" / "CLM-78452"
PDF = "application/pdf"


def pdf(rows: list[tuple[str, str]], title: str = "DECLARATIONS PAGE") -> bytes:
    """A one-page text PDF: a title, then "label | value" rows (label at x 72, value at x 300)."""
    doc = fitz.open()
    pg = doc.new_page(width=612, height=792)
    pg.insert_text((72, 72), title, fontsize=14)
    y = 110
    for label, value in rows:
        pg.insert_text((72, y), label, fontsize=10)
        pg.insert_text((300, y), value, fontsize=10)
        y += 20
    pg.insert_text((72, y + 20), "This declarations page is part of the commercial property policy.", fontsize=9)
    pg.insert_text((72, y + 34), "Named insured and policy period as shown above; limits of insurance apply.", fontsize=9)
    out = doc.tobytes()
    doc.close()
    return out


@pytest.fixture(scope="module")
def client():
    init_db()
    with SessionLocal() as db:
        seedmod.seed_users(db)
        db.commit()
    from app.main import app
    with TestClient(app) as c:
        assert c.post("/api/auth/login", json={"username": "hannah", "password": "test-pass"}).status_code == 200
        yield c


@pytest.fixture(autouse=True)
def sync(monkeypatch):
    monkeypatch.setattr(prefill, "SYNC", True)


def stage(client, *files: tuple[str, bytes]) -> dict:
    r = client.post("/api/intake/prefill", files=[("files", (n, b, PDF)) for n, b in files])
    assert r.status_code == 200, r.text
    return r.json()


def counts() -> tuple[int, int, int, int]:
    with SessionLocal() as db:
        return tuple(db.scalar(select(func.count()).select_from(m)) for m in (Claim, Document, Job, AuditEvent))


def test_notice_fills_the_form_with_sources_and_creates_nothing(client):
    before = counts()
    v = stage(client, ("notice.pdf", (SEED / "fnol.pdf").read_bytes()))
    assert counts() == before  # staging is no claim, document, job or audit row
    assert v["status"] == "done" and v["files"][0]["doc_type"] == "fnol" and v["files"][0]["source"] == "text"
    f = v["fields"]
    want = {"policy_number": "PN-456721", "insured_name": "Riverside Retail LLC",
            "property_address": "123 Lakeview Ave, Chicago, IL 60614", "loss_date": "2026-03-05",
            "reported_date": "2026-03-06", "loss_type": "Water Damage", "cause_of_loss": "Pipe burst in utility room",
            "reported_amount": "185,000.00", "contact_name": "Maria Lopez", "contact_phone": "(312) 555-0148",
            "contact_email": "maria.lopez@riversideretail.example", "property_type": "Commercial"}
    for k, val in want.items():
        assert f[k]["value"] == val, k
        assert f[k]["status"] == "ok", (k, f[k]["reasons"])
    src = f["policy_number"]["sources"][0]
    assert src["page"] == 1 and src["lines"] == ["p1:L4"] and "PN-456721" in src["text"] and src["bbox"]
    assert f["description"]["value"].startswith("On the morning of March 5, 2026 staff found water")
    assert f["description"]["value"].endswith("called the same day.") and len(f["description"]["sources"][0]["lines"]) == 4
    # the carrier comes from the letterhead, not a labelled field: filled, and marked for a person
    assert f["carrier"]["value"] == "Great Lakes Mutual Insurance Co." and f["carrier"]["status"] == "check"
    assert v["counts"]["check"] == 1
    # the page image behind a source opens
    r = client.get(f"/api/intake/prefill/{v['token']}/pages/{src['file']}/1")
    assert r.status_code == 200 and r.content[:4] == b"\x89PNG"
    client.delete(f"/api/intake/prefill/{v['token']}")
    assert prefill.load(v["token"]) is None


def test_files_that_agree_and_files_that_differ(client):
    other = pdf([("Policy number", "PN-999999"), ("Named insured", "Riverside Retail LLC"), ("Policy period", "01/01/2026")])
    v = stage(client, ("notice.pdf", (SEED / "fnol.pdf").read_bytes()), ("estimate.pdf", (SEED / "estimate_v1.pdf").read_bytes()),
              ("decs.pdf", other))
    types = {x["name"]: x["doc_type"] for x in v["files"]}
    assert types == {"notice.pdf": "fnol", "estimate.pdf": "estimate", "decs.pdf": "policy"}
    f = v["fields"]
    # three files print the insured the same way
    assert f["insured_name"]["status"] == "ok" and f["insured_name"]["agree"] == 3
    # the policy prints another policy number: the notice's stays, the other is offered, and a person checks
    p = f["policy_number"]
    assert p["value"] == "PN-456721" and p["status"] == "check"
    assert p["alternatives"][0]["value"] == "PN-999999" and p["alternatives"][0]["sources"][0]["name"] == "decs.pdf"
    # the estimate names the claim number: proposed for the Claim Number field
    assert f["id"]["value"] == "CLM-78452"
    # removing the notice takes its values away and merges again
    key = next(x["key"] for x in v["files"] if x["name"] == "notice.pdf")
    r = client.delete(f"/api/intake/prefill/{v['token']}/files/{key}")
    f2 = r.json()["fields"]
    assert f2["policy_number"]["value"] == "PN-999999" and f2["policy_number"]["status"] == "ok"
    assert "reported_amount" not in f2 and "contact_phone" not in f2  # those come from a loss notice only
    client.delete(f"/api/intake/prefill/{v['token']}")


def test_existing_claim_number_is_a_note_not_a_value(client):
    with SessionLocal() as db:
        if not db.get(Claim, "CLM-78452"):
            db.add(Claim(id="CLM-78452", status="new"))
            db.commit()
    v = stage(client, ("estimate.pdf", (SEED / "estimate_v1.pdf").read_bytes()))
    assert "id" not in v["fields"]
    assert v["notes"] and v["notes"][0]["claim_id"] == "CLM-78452"
    client.delete(f"/api/intake/prefill/{v['token']}")


def test_dates_and_inferred_loss_type_are_marked(client):
    b = pdf([("Policy number", "PN-1"), ("Date of loss", "03/05/2099"), ("Date reported", "03/01/2099"),
             ("Cause of loss", "Kitchen fire spread to the dining room")], title="FIRST NOTICE OF LOSS")
    v = stage(client, ("fnol.pdf", b))
    f = v["fields"]
    assert f["loss_date"]["status"] == "check" and "This date is in the future" in f["loss_date"]["reasons"]
    assert "Reported before the date of loss" in f["reported_date"]["reasons"]
    assert f["loss_type"]["value"] == "Fire" and f["loss_type"]["status"] == "check"
    assert f["loss_type"]["reasons"] == ["Not printed: inferred from the cause of loss"]
    client.delete(f"/api/intake/prefill/{v['token']}")


def test_loss_and_property_mapping():
    assert prefill.loss_option("Frozen sprinkler branch line burst above the kitchen") == "Water Damage"
    assert prefill.loss_option("No fire; water from the roof during the storm") == "Water Damage"
    assert prefill.loss_option("Hail and wind damage to the roof") == "Wind / Hail"
    assert prefill.loss_option("Break-in overnight") == "Theft / Vandalism"
    assert prefill.loss_option("Settlement of the foundation") is None
    assert prefill.property_option("Commercial - retail store") == ("Commercial", True)
    assert prefill.property_option("Garden-style apartment complex") == ("Residential", False)
    assert prefill.property_option("Mixed-use, retail with apartments") == ("Mixed use", True)


def test_create_claim_files_documents_and_stores_readings_and_edits(client):
    v = stage(client, ("notice.pdf", (SEED / "fnol.pdf").read_bytes()), ("estimate.pdf", (SEED / "estimate_v1.pdf").read_bytes()))
    tok, f = v["token"], v["fields"]
    filled = {k: {"filled": True} for k in f if k != "id"}
    filled["policy_number"]["opened"] = True
    filled["policy_number"]["asked"] = True  # the form asked once at Create Claim; the person created anyway
    body = {"policy_number": f["policy_number"]["value"], "insured_name": "Riverside Retail, LLC",  # edited
            "property_address": f["property_address"]["value"], "loss_date": f["loss_date"]["value"],
            "loss_type": f["loss_type"]["value"], "cause_of_loss": f["cause_of_loss"]["value"],
            "reported_date": f["reported_date"]["value"], "reported_amount": "185000.00", "carrier": None,  # cleared
            "property_type": f["property_type"]["value"], "description": f["description"]["value"],
            "priority": "normal", "contact": {"name": "Maria Lopez", "phone": "(312) 555-0148",
                                              "email": "maria.lopez@riversideretail.example"},
            "prefill": {"token": tok, "fields": filled}}
    r = client.post("/api/claims", json=body)
    assert r.status_code == 200, r.text
    cid, pf = r.json()["id"], r.json()["prefill"]
    assert len(pf["filed"]) == 2 and pf["corrections"] == 2
    assert prefill.load(tok) is None  # the staged copies are gone; the originals are in storage
    with SessionLocal() as db:
        c = db.get(Claim, cid)
        assert c.reported_amount == Decimal("185000.00") and c.insured_name == "Riverside Retail, LLC"
        docs = db.scalars(select(Document).where(Document.claim_id == cid)).all()
        assert sorted(d.filename for d in docs) == ["estimate.pdf", "notice.pdf"]
        assert all(d.status == "uploaded" for d in docs)  # filed like an upload: ingest is queued
        assert db.scalar(select(func.count()).select_from(Job).where(Job.claim_id == cid, Job.kind == "ingest")) == 2
        outs = {o.content["field"]: o for o in db.scalars(select(AIOutput).where(AIOutput.claim_id == cid,
                                                                                 AIOutput.output_type == "intake_prefill"))}
        notice = next(d for d in docs if d.filename == "notice.pdf")
        pn = outs["policy_number"]
        assert pn.review_status == "accepted" and pn.document_id == notice.id and not pn.needs_review
        assert pn.source_refs[0]["document_id"] == notice.id and pn.source_refs[0]["lines"] == ["p1:L4"]
        assert pn.model_metadata["provider"] == "rules" and pn.model_metadata["reader"] == "kv-v2"
        assert pn.reviewer_metadata["opened_source"] is True and pn.reviewer_metadata["asked_at_create"] is True
        ins = outs["insured_name"]
        assert ins.reviewer_metadata["asked_at_create"] is False
        assert ins.review_status == "corrected" and ins.content["value"] == "Riverside Retail LLC"  # machine value kept
        corr = db.scalars(select(Correction).where(Correction.ai_output_id == ins.id)).one()
        assert corr.original_value == "Riverside Retail LLC" and corr.corrected_value == "Riverside Retail, LLC"
        car = outs["carrier"]
        assert car.review_status == "rejected" and car.needs_review  # the letterhead reading was marked, then cleared
        assert outs["reported_amount"].review_status == "accepted" and outs["reported_amount"].content["value"] == "185,000.00"
        acts = [a.action for a in db.scalars(select(AuditEvent).where(AuditEvent.claim_id == cid))]
        assert "claim.prefilled" in acts and acts.count("ai_output.correct") == 1 and acts.count("ai_output.reject") == 1
        # nothing the form settled waits in a review queue
        assert db.scalar(select(func.count()).select_from(AIOutput).where(
            AIOutput.claim_id == cid, AIOutput.needs_review.is_(True), AIOutput.review_status == "unreviewed")) == 0


def test_value_typed_before_the_reading_is_kept_and_recorded(client):
    v = stage(client, ("notice.pdf", (SEED / "fnol.pdf").read_bytes()))
    body = {"policy_number": "PN-000001", "insured_name": "Riverside Retail LLC", "property_address": "x",
            "loss_date": "2026-03-05", "loss_type": "Water Damage", "priority": "normal",
            "prefill": {"token": v["token"], "fields": {"insured_name": {"filled": True}, "loss_date": {"filled": True},
                                                        "loss_type": {"filled": True}}}}
    cid = client.post("/api/claims", json=body).json()["id"]
    with SessionLocal() as db:
        outs = {o.content["field"]: o for o in db.scalars(select(AIOutput).where(AIOutput.claim_id == cid))}
        assert outs["policy_number"].review_status == "corrected"
        assert db.scalars(select(Correction).where(Correction.ai_output_id == outs["policy_number"].id)).one().reason \
            == "Kept the value typed before the documents were read"
        # read but never shown in the form, nor typed: stored, not reviewed, and waiting for nobody
        assert outs["contact_phone"].review_status == "unreviewed" and not outs["contact_phone"].needs_review


def test_expired_token_still_creates_the_claim(client):
    r = client.post("/api/claims", json={"policy_number": "PN-1", "insured_name": "A", "property_address": "B",
                                         "loss_date": "2026-01-02", "loss_type": "Fire", "priority": "normal",
                                         "prefill": {"token": "x" * 24, "fields": {}}})
    assert r.status_code == 200 and r.json()["prefill"]["missing"] == "expired"


def test_prefill_is_never_patched_onto_a_claim(client):
    cid = client.post("/api/claims", json={"priority": "normal"}).json()["id"]
    r = client.patch(f"/api/claims/{cid}", json={"changes": {"prefill": {"token": "x"}}, "reason": "test"})
    assert r.status_code == 400


def test_scan_is_read_by_ocr_and_marked(client):
    v = stage(client, ("scan.pdf", (SEED / "fnol_scanned.pdf").read_bytes()))
    assert v["files"][0]["source"] == "ocr" and v["files"][0]["ocr_pages"] == [1]
    f = v["fields"]
    assert f["policy_number"]["value"] == "PN-456721"
    assert f["policy_number"]["status"] == "check"
    assert any(r.startswith("Read by OCR from a scanned page") for r in f["policy_number"]["reasons"])
    assert v["scan"]["status"] == "off"  # the job runner is off in tests: OCR only
    client.delete(f"/api/intake/prefill/{v['token']}")


def test_scan_job_model_confirms_ocr_and_offers_a_different_reading(client, monkeypatch):
    v = stage(client, ("scan.pdf", (SEED / "fnol_scanned.pdf").read_bytes()))
    tok, key = v["token"], v["files"][0]["key"]
    truth = {"policy_number": "PN-456721", "insured_name": "Riverside Retail LLC", "date_of_loss": "2026-03-06"}
    asked = {}

    def fake(self, *, model, system, prompt, schema, images=None, **kw):
        asked.update(model=model, images=len(images or []))
        lines = dict(re.findall(r"^\[(p\d+:L\d+)\] (.*)$", prompt, re.M))
        out = {}
        for name in schema["properties"]:
            val = truth.get(name, "")
            hit = [i for i, t in lines.items() if val and g.score(val if name != "date_of_loss" else "03/05/2026", t,
                                                                  g.kind_of(name)) >= 0.85][:1]
            out[name] = {"value": val, "lines": hit, "confidence": "high"}
        return out, {"model": model, "latency_s": 0.1}

    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", fake)
    monkeypatch.setattr(prefill.settings, "run_jobs", True)
    monkeypatch.setattr(prefill, "SCAN_ON", True)
    s = prefill.load(tok)
    from app.vision.document import load_pdf

    content = load_pdf(prefill.folder(tok) / s["files"][0]["path"])
    prefill.queue_scan(tok, key, content, "fnol", s["reads"][key])
    with SessionLocal() as db:
        job = db.scalars(select(Job).where(Job.kind == "prefill", Job.claim_id == f"{prefill.STAGE_PREFIX}{tok[:30]}")).one()
        assert job.lane == "gpu" and job.model == prefill.SCAN_MODEL and job.status == "queued"
        assert prefill.load(tok)["scan"]["status"] == "waiting"
        prefill.scan_job(db, job)
        db.commit()
    assert asked["model"] == prefill.SCAN_MODEL and asked["images"] >= 1  # the page image went with the OCR text
    f = client.get(f"/api/intake/prefill/{tok}").json()
    pn, ins, dol = f["fields"]["policy_number"], f["fields"]["insured_name"], f["fields"]["loss_date"]
    assert pn["status"] == "ok" and ins["status"] == "ok"  # OCR and the model read the same value
    assert f["scan"]["status"] == "done"
    # the model's date is not what the cited line prints: an ungrounded reading is dropped, and OCR's stays marked
    assert dol["value"] == "2026-03-05" and not dol["alternatives"] and dol["status"] == "check"
    with SessionLocal() as db:
        prefill.cancel_scan(db, tok)
        db.commit()
    client.delete(f"/api/intake/prefill/{tok}")


def test_unsupported_file_is_refused_and_word_is_left_for_later(client):
    r = client.post("/api/intake/prefill", files=[("files", ("a.exe", b"MZ\x90\x00binary", "application/octet-stream"))])
    assert r.status_code == 415
