"""Phase 2: page profiles, splitting a long file into child documents, repeats, undo, and the image-coverage OCR rule.
No GPU: the classifier and the extractor are faked."""
from __future__ import annotations

import io
import re
from pathlib import Path

import fitz
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from sqlalchemy import select

from app.db import SessionLocal, init_db
from app.models import PACKET, AIOutput, AuditEvent, Document, Job
from app.services import pipeline, segments, workflow
from app.services.jobs import HANDLERS, runner
from app.vision import profile as prof
from app.vision.document import DocContent, Line, load_pdf
from app.vision.document import Page as VPage
from app.vision.providers import ollama
from app.vision.tasks import segment as seg
from app.vision.tasks.classify import title_prior
from seed import seed as seedmod

SEED = Path(__file__).resolve().parent.parent / "seed" / "out" / "CLM-78452"


def page(n: int, texts: list[str], source: str = "text") -> VPage:
    lines = [Line(f"p{n}:L{i}", n, t, (0.1, 0.05 + i * 0.03, 0.9, 0.07 + i * 0.03)) for i, t in enumerate(texts, 1)]
    return VPage(n, 1000, 1400, None, source, lines)


def body(k: int = 12) -> list[str]:
    return [f"Line {i} of ordinary words about the building and the work that was done there" for i in range(k)]


# ---------------------------------------------------------------- profiles
def test_profile_markers_titles_and_kinds():
    p = prof.profile_page(page(3, ["Lakeview Restoration invoice INV-C-2210", *body(), "Page 2 of 4"]))
    assert p.page_of == (2, 4) and p.title_type == "invoice" and ("invoice", "INV-C-2210") in p.ids and p.kind == "text"
    e = prof.profile_page(page(5, ["From: someone", "Sent: Monday", "To: adjuster", "Subject: roof", *body(4)]))
    assert e.email and not e.letter
    lt = prof.profile_page(page(6, ["ACME Roofing", "March 3, 2026", "Dear Ms. Lopez,", *body(6)]))
    assert lt.letter and lt.title_type is None
    bare = prof.profile_page(page(7, [*body(), "Page 1"]))
    assert bare.page_no == 1 and bare.page_of is None
    photo = prof.profile_page(page(8, ["Photo 4"]), {"image_cover": 0.9, "scan_like": False})
    scan = prof.profile_page(page(9, ["Bates 0042", "stamp"]), {"image_cover": 0.95, "scan_like": True})
    assert photo.kind == "photo" and scan.kind == "scan"
    # a page number is not an identifier: it changes on every page of one document
    assert dict(prof.profile_page(page(10, ["Estimate EST-7 Version 2 | Page 104", *body()])).ids) == {"estimate": "EST-7", "version": "2"}


def _pp(specs: list[dict]) -> list[prof.PageProfile]:
    out = []
    for i, s in enumerate(specs, 1):
        out.append(prof.PageProfile(number=i, words=200, source="text", kind=s.get("kind", "text"), page_of=s.get("of"),
                                    page_no=s.get("no"), head=s.get("head", "h"), title_type=s.get("title"),
                                    family=s.get("fam"), email=s.get("email", False), letter=s.get("letter", False),
                                    image_cover=None, ids=tuple(s.get("ids", ())), sig=s.get("sig", f"s{i}")))
    return out


def test_boundaries_need_firm_signals():
    pp = _pp([{"title": "fnol", "head": "a"}, {"head": "b"},                      # 1-2 notice
              {"title": "policy", "head": "c", "of": (1, 3)}, {"of": (2, 3), "title": "invoice", "head": "z"},  # 3-4: veto
              {"of": (3, 3)},
              {"title": "invoice", "head": "d", "ids": (("invoice", "INV-1"),)}, {"title": "invoice", "head": "d", "ids": (("invoice", "INV-2"),)},
              {"letter": True, "head": "e"}, {"letter": True, "head": "e"},          # one letter over two pages
              {"email": True, "head": "f"}, {"sig": "s10"}])                         # page 11 repeats page 10
    cuts = seg.boundaries(pp)
    assert [(i + 1, r) for i, r in cuts] == [(1, "start"), (3, "page 1 of N"), (6, "title"), (7, "new id"), (8, "letter"),
                                              (10, "email"), (11, "repeat")]


def test_join_folds_other_and_policy_only():
    P = seg.Part
    parts = [P(1, 1, "start", "other"), P(2, 4, "title", "estimate"), P(5, 6, "page 1", "other"),
             P(7, 9, "page 1 of N", "policy"), P(10, 12, "page 1 of N", "policy"), P(13, 13, "new id", "invoice"),
             P(14, 14, "new id", "invoice")]
    out = seg.join(parts)
    assert [(p.start, p.end, p.doc_type) for p in out] == [(1, 6, "estimate"), (7, 12, "policy"), (13, 13, "invoice"),
                                                           (14, 14, "invoice")]


def test_plan_calls_the_classifier_only_when_rules_cannot_tell():
    pages = [page(i, ["Commercial Property Policy declarations", *body(), "policy period named insured endorsement",
                      f"Page {1 if i in (1, 5) else 2} of 4"]) for i in range(1, 9)]
    pages.append(page(9, ["Some unrelated scanned sheet", *body()]))
    pages.append(page(10, [*body(), "Page 1"]))
    doc = DocContent("pdf", pages)
    calls = []

    def fake(sub):
        calls.append([p.number for p in sub.pages])
        return {"doc_type": "invoice", "confidence": 0.9}

    plan = seg.plan(doc, prof.profile(doc), fake)
    assert calls == [[10]]  # pages 1-9 carry policy wording (page 9 is not a new document); only page 10 needs a call
    assert [(p.start, p.end, p.doc_type) for p in plan["parts"]] == [(1, 9, "policy"), (10, 10, "invoice")]
    assert seg.plan(DocContent("pdf", pages[:5]), prof.profile(DocContent("pdf", pages[:5])), fake)["parts"] == []


def test_same_pages():
    a = segments._shingles(" ".join(body(10)) + " invoice INV-C-2210 total 500.00")
    b = segments._shingles(" ".join(body(10)) + " invoice INV-C-2216 total 900.00")
    assert segments.same_pages([a], [a]) and not segments.same_pages([a], [b, b, b])


# ---------------------------------------------------------------- image-coverage OCR
def test_image_cover_ocr_keeps_the_text_stamp(tmp_path):
    img = Image.new("RGB", (1200, 1550), "white")
    d = ImageDraw.Draw(img)
    for i in range(14):
        d.text((90, 120 + i * 90), f"STATEMENT OF LOSS LINE {i} AMOUNT {100 + i}.00", fill="black", font_size=38)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    pdf = fitz.open()
    pg = pdf.new_page(width=612, height=792)
    pg.insert_image(fitz.Rect(20, 40, 592, 772), stream=buf.getvalue())
    pg.insert_text((30, 785), "BATES 000123 confidential copy for claim file review only", fontsize=7)
    path = tmp_path / "stamped_scan.pdf"
    pdf.save(path)
    p = load_pdf(path).pages[0]
    assert p.source == "ocr" and p.meta.get("ocr") == "image" and p.meta["image_cover"] >= 0.6 and p.meta["scan_like"]
    text = " ".join(l.text for l in p.lines)
    assert "BATES 000123" in text and re.search(r"STATEMENT OF LOSS", text)


# ---------------------------------------------------------------- pipeline + API
def fake_chat_json(self, *, model, system, prompt, schema, images=None, **kw):
    props = schema["properties"]
    if "doc_type" in props:
        head = re.search(r"--- page \d+ ---\n((?:.*\n){1,3})", prompt)  # the first page's title lines
        line = (head.group(1) if head else prompt[:200]).lower()
        dt = next((t for rx, t in [(r"loss notice", "fnol"), (r"payment advice", "correspondence"), (r"invoice", "invoice"),
                                   (r"estimate", "estimate"), (r"policy|coverage form|endorsement", "policy")]
                   if re.search(rx, line)), "other")
        return {"doc_type": dt, "confidence": "high", "title": line[:40], "reason": "title"}, {"model": model, "latency_s": 0.1}
    return {n: {"value": "", "lines": [], "confidence": "low"} for n in props if n != "found"}, {"model": model, "latency_s": 0.1}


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


def packet_pdf() -> bytes:
    out = fitz.open()
    for name in ["fnol.pdf", "policy.pdf", "estimate_v1.pdf", "invoice_lakeview_INV-C-2210.pdf",
                 "invoice_lakeview_INV-C-2210.pdf", "payment_advice.pdf"]:
        out.insert_pdf(fitz.open(SEED / name))
    return out.tobytes()


def test_packet_split_repeat_and_undo(client, monkeypatch):
    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", fake_chat_json)
    monkeypatch.setattr(ollama.OllamaProvider, "ensure_only", lambda self, m: None)
    assert client.post("/api/auth/login", json={"username": "hannah", "password": "test-pass"}).status_code == 200
    cid = client.post("/api/claims", json={"id": "CLM-SEG1", "insured_name": "Riverside Retail LLC"}).json()["id"]
    r = client.post(f"/api/claims/{cid}/documents", files=[("files", ("packet.pdf", packet_pdf(), "application/pdf"))])
    assert r.status_code == 200, r.text
    assert client.post(f"/api/claims/{cid}/submit").status_code == 200
    with SessionLocal() as db:
        drain(db)
    docs = client.get(f"/api/claims/{cid}/documents").json()
    parent, kids = docs[0], docs[1:]
    assert parent["doc_type"] == PACKET and parent["status"] == "processed" and parent["segmentation"]["whole_doc_type"]
    got = [(k["page_from"], k["page_to"], k["doc_type"], k["status"]) for k in kids]
    assert [g[:3] for g in got] == [(1, 1, "fnol"), (2, 4, "policy"), (5, 6, "estimate"), (7, 7, "invoice"),
                                    (8, 8, "invoice"), (9, 9, "correspondence")], got
    assert kids[4]["status"] == "duplicate" and kids[4]["duplicate_of"] == kids[3]["id"]
    assert all(k["parent_id"] == parent["id"] and k["is_segment"] for k in kids)
    assert all(k["status"] in ("processed", "needs_review") for i, k in enumerate(kids) if i != 4)

    # a part shows the file's pages under their real numbers; other pages are not part of it
    est = kids[2]
    d = client.get(f"/api/documents/{est['id']}").json()
    assert [p["number"] for p in d["page_list"]] == [5, 6] and d["parent"]["id"] == parent["id"]
    assert client.get(f"/files/documents/{est['id']}/pages/5").status_code == 200
    assert client.get(f"/files/documents/{est['id']}/pages/1").status_code == 404
    assert client.get(f"/files/documents/{est['id']}/thumb/6").status_code == 200
    assert est["thumb"].endswith("/thumb/5")
    with SessionLocal() as db:
        refs = [r for o in db.scalars(select(AIOutput).where(AIOutput.document_id == est["id"])) for r in (o.source_refs or [])]
        assert refs and all(5 <= r["page"] <= 6 for r in refs if r.get("page"))
        n_active = sum(x.active for x in db.scalars(select(Document).where(Document.claim_id == cid)))
    assert n_active == 5  # five parts take part; the repeat and the split file do not
    card = next(c for c in client.get("/api/claims").json() if c["id"] == cid)
    assert card["documents"] == 5

    # treat as one document: parts retired (kept), the file is read whole
    r = client.patch(f"/api/documents/{parent['id']}/type", json={"doc_type": "policy", "reason": "One policy packet"})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        kids_db = db.scalars(select(Document).where(Document.parent_id == parent["id"])).all()
        assert {k.status for k in kids_db} == {"retired"}
        assert db.scalars(select(Job).where(Job.document_id == parent["id"], Job.kind == "extract", Job.status == "queued")).first()
        assert not db.scalars(select(AIOutput).where(AIOutput.document_id.in_([k.id for k in kids_db]),
                                                     AIOutput.review_status != "superseded")).first()
        assert db.scalars(select(AuditEvent).where(AuditEvent.action == "document.split_undone")).first()
        drain(db)
    docs = client.get(f"/api/claims/{cid}/documents").json()
    assert docs[0]["doc_type"] == "policy" and docs[0]["active"]
    # a person's "treat as one" is kept when the file is processed again: no new split
    assert client.post(f"/api/documents/{parent['id']}/reprocess").status_code == 200
    with SessionLocal() as db:
        drain(db)
        assert db.get(Document, parent["id"]).effective_type == "policy"
        assert all(k.status == "retired" for k in db.scalars(select(Document).where(Document.parent_id == parent["id"])))


def test_resplit_retires_old_parts(client, monkeypatch):
    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", fake_chat_json)
    monkeypatch.setattr(ollama.OllamaProvider, "ensure_only", lambda self, m: None)
    assert client.post("/api/auth/login", json={"username": "hannah", "password": "test-pass"}).status_code == 200
    cid = client.post("/api/claims", json={"id": "CLM-SEG2", "insured_name": "Riverside Retail LLC"}).json()["id"]
    client.post(f"/api/claims/{cid}/documents", files=[("files", ("packet.pdf", packet_pdf(), "application/pdf"))])
    client.post(f"/api/claims/{cid}/submit")
    with SessionLocal() as db:
        drain(db)
    docs = client.get(f"/api/claims/{cid}/documents").json()
    parent, first = docs[0], {k["id"] for k in docs[1:]}
    # re-process one part only: it is classified and extracted again, still a part
    assert client.post(f"/api/documents/{docs[3]['id']}/reprocess").status_code == 200
    with SessionLocal() as db:
        drain(db)
        assert db.get(Document, docs[3]["id"]).is_segment
    # re-process the file: old parts retired, new ones made
    assert client.post(f"/api/documents/{parent['id']}/reprocess").status_code == 200
    with SessionLocal() as db:
        drain(db)
        allk = db.scalars(select(Document).where(Document.parent_id == parent["id"])).all()
        assert {k.status for k in allk if k.id in first} == {"retired"}
        new = [k for k in allk if k.id not in first]
        assert len(new) == 6 and sum(k.status == "duplicate" for k in new) == 1
        assert db.get(Document, parent["id"]).doc_type == PACKET


def test_segment_off_keeps_one_document(client, monkeypatch):
    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", fake_chat_json)
    monkeypatch.setattr(ollama.OllamaProvider, "ensure_only", lambda self, m: None)
    monkeypatch.setattr(pipeline.settings, "segment", False)
    assert client.post("/api/auth/login", json={"username": "hannah", "password": "test-pass"}).status_code == 200
    cid = client.post("/api/claims", json={"id": "CLM-SEG3", "insured_name": "Riverside Retail LLC"}).json()["id"]
    client.post(f"/api/claims/{cid}/documents", files=[("files", ("packet.pdf", packet_pdf(), "application/pdf"))])
    client.post(f"/api/claims/{cid}/submit")
    with SessionLocal() as db:
        drain(db)
    docs = client.get(f"/api/claims/{cid}/documents").json()
    assert len(docs) == 1 and docs[0]["doc_type"] != PACKET


def test_title_prior_still_reads_first_page():
    assert title_prior(DocContent("pdf", [page(1, ["Commercial Property Policy declarations"])])) == "policy"
