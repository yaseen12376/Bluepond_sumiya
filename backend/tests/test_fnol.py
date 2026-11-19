"""FNOL detection (vision/fnol.py, classify-v3 and v4): the four forms a first notice takes in real claim files are
found, the documents that only look like one are not (a short letter is typed by its letterhead, not by what it
encloses), a strong score overrules the model with the disagreement sent to review, the splitter cuts a notice out of
a bigger PDF, and a claim with no FNOL gets a "Likely FNOL" a person confirms (a correction with an audit event; the
machine's type is kept) or turns down."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.db import SessionLocal, new_id
from app.intake import mail
from app.models import AIOutput, AuditEvent, Claim, Correction, Decision, Document, Page
from app.services import facts, pipeline
from app.services.rules import initial
from app.vision import document as vdoc
from app.vision import fnol
from app.vision.providers import ollama
from app.vision.tasks import classify as C
from seed.generate_docs import fnol_fixtures
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)


@pytest.fixture(scope="module")
def fixtures(tmp_path_factory) -> dict:
    out = tmp_path_factory.mktemp("fnol")
    key = fnol_fixtures(out)
    docs = {}
    for f in key["fixtures"]:
        p = out / f["file"]
        if p.suffix == ".eml":
            copy = out / "email_copy.pdf"
            copy.write_bytes(mail.reading_copy(mail.parse(p.read_bytes())))
            p = copy
        docs[f["file"]] = (f, vdoc.load_pdf(p))
    return docs


def _lines(*texts: str) -> SimpleNamespace:
    return SimpleNamespace(pages=[SimpleNamespace(number=1, lines=[SimpleNamespace(id=f"p1:L{i}", text=t)
                                                                    for i, t in enumerate(texts, 1)])])


def test_the_four_forms_are_found_and_the_look_alikes_are_not(fixtures):
    for name, (f, content) in fixtures.items():
        s = fnol.score(content, email=name.endswith(".eml"))
        cands = fnol.candidates(content, email=name.endswith(".eml"))
        if f["fnol"]:
            assert s.level == "strong", (name, s.view())
            assert cands and cands[0][2].level == "strong"
        else:
            assert s.level is None and not cands, (name, s.view())


def test_titles_rows_and_reporting_wording():
    assert fnol.score(_lines("ACORD 1 (2016/10)", "PROPERTY LOSS NOTICE")).title in ("ACORD 1", "property loss notice")
    assert fnol.score(_lines("ACORD 125 (2016/03)", "COMMERCIAL INSURANCE APPLICATION")).title is None
    # a field row of another document is not a title, and neither is a sentence
    assert fnol.title_like("FNOL date: 03/06/2026")[0] is False
    assert fnol.score(_lines("FNOL date: 03/06/2026", "Date of loss: 03/05/2026")).title is None
    assert fnol.score(_lines("Claim summary", "Notice of loss was received from the insured on 03/06/2026 by phone")).title is None
    # reporting wording counts in the first person or as a request, never as instructions
    assert fnol.score(_lines("To report a claim, call 1-800-555-0142.")).reporting == 0
    assert fnol.score(_lines("We would like to report a new claim for our insured.")).reporting == 1
    assert fnol.score(_lines("Please open a claim and send the number.")).reporting == 1
    # an email subject is a title line; its attachment list is not read
    s = fnol.score(_lines("Subject: RE: New claim - water loss", "Attachments (1): Estimate_v2.pdf"), email=True)
    assert s.title == "new claim" and not s.negative


def _fake(answer: str):
    def chat_json(self, *, model, system, prompt, schema, images=None, **kw):
        return {"doc_type": answer, "confidence": "high", "title": "t", "reason": "r"}, {"model": model, "latency_s": 0.1}
    return chat_json


def test_a_strong_score_overrules_the_model_and_goes_to_review(fixtures, monkeypatch):
    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", _fake("correspondence"))
    for name in ("fnol_loss_notice_form.pdf", "fnol_carrier_report.pdf", "fnol_email.eml"):
        r = C.classify(fixtures[name][1], email=name.endswith(".eml"))
        assert r["doc_type"] == "fnol" and r["overruled"] == "correspondence" and r["review"], name
        assert r["confidence"] < 0.8 and r["fnol"]["level"] == "strong" and "first notice" in r["reason"]
    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", _fake("fnol"))
    r = C.classify(fixtures["fnol_carrier_report.pdf"][1])
    assert r["doc_type"] == "fnol" and r["confidence"] >= 0.95 and not r["review"] and r["overruled"] is None


def test_look_alikes_keep_their_type_and_get_no_fnol_prior(fixtures, monkeypatch):
    for name, (f, content) in fixtures.items():
        if f["fnol"]:
            continue
        monkeypatch.setattr(ollama.OllamaProvider, "chat_json", _fake(f["doc_type"]))
        r = C.classify(content)
        assert r["doc_type"] == f["doc_type"] and r["keyword_prior"] != "fnol" and r["overruled"] is None, name


def _doc(*texts: str, pages: int = 1) -> SimpleNamespace:
    d = _lines(*texts)
    d.pages += [SimpleNamespace(number=n, lines=[]) for n in range(2, pages + 1)]
    return d


def test_a_short_letter_is_typed_by_its_letterhead_not_by_what_it_encloses(fixtures, monkeypatch):
    _, cover = fixtures["neg_cover_letter.pdf"]  # "Re: Claim ... - Repair estimate", "Dear Ms. Ortiz", "Enclosed is our estimate"
    assert C.title_prior(cover) == "correspondence" and C.keyword_prior(cover) == "correspondence"
    letter = ("Ridgeline Restoration Inc.", "April 20, 2026", "Re: Claim NM-1 - Repair estimate", "Dear Ms. Ortiz,",
              "Enclosed is our estimate for the repairs.", "Sincerely,")
    assert C.title_prior(_doc(*letter)) == C.title_prior(_doc(*letter, pages=2)) == "correspondence"
    # a longer file that opens with a letter is judged as before
    assert C.title_prior(_doc(*letter, pages=3)) == "estimate"
    # the letterhead above the salutation still names a type: an engineer's letter report
    assert C.title_prior(_doc("Lakeview Structural Engineering LLC", "Re: Roof inspection at 12 Elm St", "Dear Mr. Lee,",
                              "We inspected the roof on May 2.")) == "engineering_report"
    # a first notice of loss is looked for in all the opening lines, subject line included
    assert C.title_prior(_doc("Re: Notice of loss - 4410 W Irving Park Rd", "Dear claims team,",
                              "We report water damage found this morning.")) == "fnol"
    # a model that still calls the letter an estimate disagrees with the prior: a person decides
    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", _fake("estimate"))
    r = C.classify(cover)
    assert r["doc_type"] == "estimate" and r["review"] and r["confidence"] <= 0.6


def test_the_splitter_cuts_the_notice_out_of_a_bigger_pdf(fixtures, monkeypatch):
    def by_words(self, *, model, system, prompt, schema, images=None, **kw):
        t = prompt.split("Opening lines of the first pages", 1)[-1]
        dt = ("invoice" if "INVOICE" in t else "estimate" if "ESTIMATE" in t else "correspondence" if "Dear" in t else "other")
        return {"doc_type": dt, "confidence": "high", "title": "t", "reason": "r"}, {"model": model, "latency_s": 0.1}

    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", by_words)
    plan = pipeline._plan_split(fixtures["packet_with_fnol.pdf"][1])
    got = [((p.start, p.end), p.doc_type) for p in plan["parts"]]
    assert ((2, 3), "fnol") in got, got
    assert [t for _, t in got] == ["correspondence", "fnol", "estimate", "invoice"]


def _doc_with_pages(db, cid: str, content, doc_type: str, kind: str = "pdf") -> Document:
    d = Document(id=new_id("DOC"), claim_id=cid, filename=f"{doc_type}-{new_id('F')}.pdf", sha256=new_id("SHA"), size=1,
                 kind=kind, storage_path="x", page_count=len(content.pages), doc_type=doc_type, doc_type_confidence=0.6,
                 status="needs_review")
    db.add(d)
    db.flush()
    for p in content.pages:
        db.add(Page(document_id=d.id, number=p.number, width=p.width, height=p.height, image_path="x", source=p.source,
                    lines=[ln.to_dict() for ln in p.lines]))
    db.add(AIOutput(id=new_id("AIO"), claim_id=cid, stage_key="intake", document_id=d.id, output_type="classification",
                    key="doc_type", content={"doc_type": doc_type}, confidence=0.6, source_refs=[{"document_id": d.id, "page": 1}],
                    model_metadata={"model": "test"}, needs_review=True))
    return d


def test_likely_fnol_is_proposed_then_confirmed_as_a_correction(client, fixtures):  # noqa: F811
    login(client, "sam")
    cid = client.post("/api/claims", json={"id": "CLM-FN1", "insured_name": "Harbor Point Bakery LLC",
                                            "loss_date": "2026-04-12"}).json()["id"]
    with SessionLocal() as db:
        _doc_with_pages(db, cid, fixtures["neg_cover_letter.pdf"][1], "correspondence")
        email = _doc_with_pages(db, cid, fixtures["fnol_email.eml"][1], "correspondence", kind="email")
        db.commit()
        email_id = email.id
    v = client.get(f"/api/claims/{cid}/initial-review").json()
    cand = v["fnol_candidate"]
    assert cand and cand["document_id"] == email_id and cand["level"] == "strong" and cand["pages"][0] == 1
    fr = next(x for x in v["validations"] if x["code"] == "fnol_received")
    assert fr["outcome"] == "fail" and "Likely FNOL" in fr["detail"] and fr["refs"][0]["document_id"] == email_id
    # the rules point ICR.fnol_received at it
    with SessionLocal() as db:
        from app.services.rules import run_all
        run_all(db, cid)
        db.commit()
    f = next(x for x in client.get(f"/api/claims/{cid}/findings").json() if x["code"] == "ICR.fnol_received")
    assert f["data"]["candidate"]["document_id"] == email_id and f["refs"][0]["document_id"] == email_id

    login(client, "hannah")  # a claims handler may confirm it too; a stale proposal is refused
    assert client.post(f"/api/claims/{cid}/fnol/confirm", json={"document_id": "DOC-NOPE"}).status_code == 409
    r = client.post(f"/api/claims/{cid}/fnol/confirm", json={"document_id": email_id})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        d = db.get(Document, email_id)
        assert d.effective_type == "fnol" and d.doc_type == "correspondence"  # the machine's type is kept
        corr = db.scalars(select(Correction).where(Correction.claim_id == cid, Correction.entity == "document")).all()
        assert [(x.field, x.original_value, x.corrected_value) for x in corr] == [("doc_type", "correspondence", "fnol")]
        ev = db.scalars(select(AuditEvent).where(AuditEvent.claim_id == cid, AuditEvent.action == "document.type_corrected")).one()
        assert ev.after["via"] == "likely_fnol" and ev.after["rule"] == fnol.VERSION and ev.before["machine"] == "correspondence"
        assert initial.fnol_candidate(db, d.claim) is None  # an FNOL is now on file: nothing more is proposed
    assert client.get(f"/api/claims/{cid}/initial-review").json()["fnol_candidate"] is None


def test_a_turned_down_proposal_gives_way_to_the_next(client, fixtures):  # noqa: F811
    login(client, "sam")
    cid = client.post("/api/claims", json={"id": "CLM-FN2", "insured_name": "Harbor Point Bakery LLC",
                                            "loss_date": "2026-04-12"}).json()["id"]
    with SessionLocal() as db:
        a = _doc_with_pages(db, cid, fixtures["fnol_carrier_report.pdf"][1], "correspondence")
        b = _doc_with_pages(db, cid, fixtures["fnol_email.eml"][1], "other", kind="email")
        db.commit()
        ids = [a.id, b.id]
    first = client.get(f"/api/claims/{cid}/initial-review").json()["fnol_candidate"]["document_id"]
    assert first in ids
    assert client.post(f"/api/claims/{cid}/fnol/dismiss", json={"document_id": first}).status_code == 400  # a reason is required
    r = client.post(f"/api/claims/{cid}/fnol/dismiss", json={"document_id": first, "reason": "This is the broker's copy"})
    assert r.status_code == 200 and r.json()["next"]["document_id"] == next(i for i in ids if i != first)
    with SessionLocal() as db:
        dec = db.scalars(select(Decision).where(Decision.claim_id == cid)).one()
        assert dec.decision == "not_fnol" and dec.subject == f"fnol_candidate:{first}"


def test_a_model_fnol_that_does_not_read_like_one_gives_way_to_the_rules_pick(client, fixtures):  # noqa: F811
    """The model typed a document FNOL that does not read like one while another does (CLM-90009 replay, 19 Nov 2026):
    the rules' pick is still proposed, naming the model's, and once a person confirms it the model's FNOL stops feeding
    the FNOL fields."""
    login(client, "sam")
    cid = client.post("/api/claims", json={"id": "CLM-FN3", "insured_name": "Harbor Point Bakery LLC",
                                            "loss_date": "2026-04-12"}).json()["id"]
    with SessionLocal() as db:
        wrong = _doc_with_pages(db, cid, fixtures["neg_cover_letter.pdf"][1], "fnol")  # the model's pick: a cover letter
        db.add(AIOutput(id=new_id("AIO"), claim_id=cid, stage_key="intake", document_id=wrong.id, output_type="extraction",
                        key="policy_number", content={"value": "PN-111111", "check": {"status": "verified"}}, confidence=0.9,
                        source_refs=[{"document_id": wrong.id, "page": 1}], model_metadata={"model": "test"}))
        email = _doc_with_pages(db, cid, fixtures["fnol_email.eml"][1], "correspondence", kind="email")
        db.commit()
        wrong_id, email_id = wrong.id, email.id
    v = client.get(f"/api/claims/{cid}/initial-review").json()
    cand = v["fnol_candidate"]
    assert cand and cand["document_id"] == email_id and [x["document_id"] for x in cand["instead_of"]] == [wrong_id]
    w = next(x for x in v["validations"] if x["code"] == "fnol_reads_like")
    assert w["outcome"] == "warning" and not w["blocking"] and "do not read like a first notice" in w["detail"]
    assert w["refs"][0]["document_id"] == email_id

    login(client, "hannah")
    assert client.post(f"/api/claims/{cid}/fnol/confirm", json={"document_id": email_id}).status_code == 200
    with SessionLocal() as db:
        assert initial.fnol_candidate(db, db.get(Claim, cid)) is None  # a person typed an FNOL: nothing more is proposed
        assert [d.id for d in facts.docs_of(db, cid, "fnol")] == [email_id]  # the model's FNOL no longer feeds the fields
        assert db.get(Document, wrong_id).effective_type == "fnol"  # its own type is left for a person to change
    v = client.get(f"/api/claims/{cid}/initial-review").json()
    assert v["fnol_candidate"] is None and not any(x["code"] == "fnol_reads_like" for x in v["validations"])


def test_a_model_fnol_that_reads_like_one_is_left_alone(client, fixtures):  # noqa: F811
    login(client, "sam")
    cid = client.post("/api/claims", json={"id": "CLM-FN4", "insured_name": "Harbor Point Bakery LLC",
                                            "loss_date": "2026-04-12"}).json()["id"]
    with SessionLocal() as db:
        _doc_with_pages(db, cid, fixtures["fnol_carrier_report.pdf"][1], "fnol")
        _doc_with_pages(db, cid, fixtures["fnol_email.eml"][1], "correspondence", kind="email")
        db.commit()
        assert initial.fnol_candidate(db, db.get(Claim, cid)) is None
