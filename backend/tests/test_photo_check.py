"""Photo check (classify.photo_check, photo-check-v1): an uploaded image with few confident OCR words that does not look
like paper is a photo by rule, with no classifier call, as a picture cut from a PDF is (vision/figures.py thresholds).
A photographed or scanned document still goes to the model."""
from __future__ import annotations

import io

import pytest
from PIL import Image, ImageDraw
from sqlalchemy import select

from app.db import SessionLocal
from app.models import AIOutput, Document, Job
from app.services import pipeline
from app.services.jobs import HANDLERS, runner
from app.vision import figures as vfig
from app.vision.document import DocContent, Line, Page
from app.vision.providers import ollama
from app.vision.tasks import classify as C
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)


def _png(paper: bool) -> bytes:
    if paper:  # white page with rows of dark "ink"
        im = Image.new("RGB", (320, 240), "white")
        d = ImageDraw.Draw(im)
        for y in range(20, 220, 14):
            d.rectangle([20, y, 280, y + 4], fill="black")
    else:  # a colourful scene
        im = Image.new("RGB", (320, 240))
        px = im.load()
        for x in range(320):
            for y in range(240):
                px[x, y] = (x % 256, (y * 3) % 256, (x + 2 * y) % 256)
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def _image(words: int, paper: bool = False, conf: float = 0.9, kind: str = "image") -> DocContent:
    texts = [" ".join(["word"] * min(5, words - i)) for i in range(0, words, 5)]
    lines = [Line(id=f"p1:L{k}", page=1, text=t, bbox=(0.1, 0.05 * k, 0.9, 0.05 * k + 0.04), conf=conf)
             for k, t in enumerate(texts, 1)]
    return DocContent(kind=kind, pages=[Page(number=1, width=320, height=240, _image=_png(paper), source="ocr", lines=lines)])


def _no_model(self, **kw):
    raise AssertionError("the classifier must not be called for a photo")


def _answers(doc_type: str):
    def chat_json(self, *, model, system, prompt, schema, images=None, **kw):
        return {"doc_type": doc_type, "confidence": "high", "title": "t", "reason": "r"}, {"model": model, "latency_s": 0.1}
    return chat_json


def test_a_photo_is_typed_by_rule_without_a_model_call(monkeypatch):
    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", _no_model)
    r = C.classify(_image(3))
    assert r["doc_type"] == "photo" and not r["review"] and r["meta"]["provider"] == "rules"
    assert r["photo_check"] == {"kind": "photo", "ocr_words": 3, "paper": False, "rule": C.PHOTO_CHECK}
    # low-confidence OCR words (noise read off a photo) do not count
    assert C.photo_check(_image(40, conf=0.5))["kind"] == "photo"


def test_photographed_and_scanned_documents_still_go_to_the_model(monkeypatch):
    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", _answers("invoice"))
    many = _image(vfig.DOC_OCR_WORDS)  # enough confident words on any image
    assert C.photo_check(many)["kind"] == "document"
    assert C.classify(many)["doc_type"] == "invoice"
    few_on_paper = _image(vfig.PAPER_OCR_WORDS, paper=True)  # a few words, but it looks like paper
    chk = C.photo_check(few_on_paper)
    assert chk["kind"] == "document" and chk["paper"]
    assert C.photo_check(_image(vfig.PAPER_OCR_WORDS - 1, paper=True))["kind"] == "photo"
    assert C.photo_check(_image(3, kind="pdf")) is None  # PDFs are classified as before


def _jpeg() -> bytes:
    b = io.BytesIO()
    Image.open(io.BytesIO(_png(False))).save(b, "JPEG")
    return b.getvalue()


def test_an_uploaded_damage_photo_is_filed_as_a_photo_by_rule(client, monkeypatch):  # noqa: F811
    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", _no_model)
    login(client, "sam")
    cid = client.post("/api/claims", json={"id": "CLM-PCHK", "insured_name": "Harbor Point Bakery LLC"}).json()["id"]
    r = client.post(f"/api/claims/{cid}/documents", files=[("files", ("kitchen_ceiling.jpg", _jpeg(), "image/jpeg"))])
    assert r.status_code == 200, r.text
    assert client.post(f"/api/claims/{cid}/submit").status_code == 200
    with SessionLocal() as db:
        while job := runner._next(db, "cpu"):  # the ingest lane only: no model is called on the way
            HANDLERS[job.kind](db, job)
            job.status = "done"
            db.commit()
        d = db.scalars(select(Document).where(Document.claim_id == cid)).one()
        assert d.kind == "image" and d.doc_type == "photo" and d.doc_type_confidence == pytest.approx(0.95)
        o = db.scalars(select(AIOutput).where(AIOutput.document_id == d.id, AIOutput.output_type == "classification")).one()
        assert o.content["how"] == "photo_check" and o.model_metadata["provider"] == "rules" and not o.needs_review
        queued = db.scalars(select(Job).where(Job.claim_id == cid, Job.status == "queued")).all()
        assert [j.kind for j in queued] == ["photo"]  # straight to photo analysis, no classify job
        assert pipeline.priority_for("photo") == queued[0].priority
        for j in queued:  # the test database is shared: later tests drain every queued job with their own fake model
            db.delete(j)
        db.commit()
