"""Photos as evidence (services/evidence.py): photo references in the file's text, copies of one picture, the texts that
describe each photo, the photo-v4 job that stores a verdict per claim, the re-check when new text arrives, and the API."""
from __future__ import annotations

import io

import pytest
from PIL import Image
from sqlalchemy import select

from app.db import SessionLocal, new_id
from app.models import AIOutput, Document, Job, Page
from app.services import evidence as ev
from app.vision.tasks import photo as ph
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_build2 import _doc, _row

H = {"a": "ffffffff00000000", "b": "0000ffff0000ffff", "c": "f0f0f0f0f0f0f0f0", "d": "0f0f0f0f0f0f0f0f"}


def test_reference_spellings():
    keys = lambda t: [k for k, _, _ in ev.refs_in(t)]  # noqa: E731
    assert keys("Photos 4-7 show the stockroom") == ["P4", "P5", "P6", "P7"]
    assert keys("see photos 2, 3 and 5") == ["P2", "P3", "P5"]
    assert keys("as shown in Photo No. 3 and P-04") == ["P3", "P4"]
    assert keys("Photos P-01 through P-03") == ["P1", "P2", "P3"]
    assert keys("Part P3 replaced; IMG_1234 attached") == []
    assert ev.photo_key("PH", "001") == ev.photo_key("", "1") == "P1" and ev.photo_key("DSC", "12") == "DSC12"
    # a file name cites no photo: an email header listing its attachments (28 Nov 2026, a real claim)
    assert keys("Attachments (3): image003.png; image004.JPG; P-05.pdf") == []
    assert keys("Image 3 and the attached photo4.jpg") == ["P3"]


def _png(color) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (320, 240), color).save(buf, format="PNG")
    return buf.getvalue()


def _page(db, d, n, texts):
    db.add(Page(document_id=d.id, number=n, width=1000, height=1400, image_path="x", source="text",
                lines=[{"id": f"p{n}:L{i}", "page": n, "text": t, "bbox": [0.1, 0.05 * i, 0.9, 0.05 * i + 0.03],
                        "conf": None} for i, t in enumerate(texts, 1)]))


def _photo(db, cid, name, phash, parent=None, page=None, caption="", lines=(), size=1000):
    src = {"channel": "figure", "parent_id": parent.id, "page": page, "k": 1, "of": 1, "bbox": [0.1, 0.2, 0.5, 0.6],
           "caption": caption, "caption_lines": list(lines), "nearby": []} if parent is not None else None
    d = Document(id=new_id("DOC"), claim_id=cid, filename=name, sha256=new_id("SHA"), size=size, kind="image",
                 storage_path="x", page_count=1, doc_type="photo", doc_type_confidence=0.95, status="processed",
                 parent_id=parent.id if parent is not None else None, source=src, meta={"phash": phash})
    db.add(d)
    return d


def _settle_jobs(cid: str) -> None:
    """Teardown: this module's claim leaves no queued job behind. Its documents are stand-ins with no file, and later
    modules drain every queued job of the shared test database."""
    with SessionLocal() as db:
        for j in db.scalars(select(Job).where(Job.claim_id == cid, Job.status.in_(("queued", "running")))).all():
            j.status, j.message = "done", "test teardown"
        db.commit()


@pytest.fixture(scope="module")
def claim(client):  # noqa: F811
    login(client, "sam")
    cid = client.post("/api/claims", json={"id": "CLM-EVD", "insured_name": "Evidence LLC",
                                           "loss_date": "2026-03-05"}).json()["id"]
    with SessionLocal() as db:
        ad, es, other = (_doc(db, cid, "adjuster_report", "adjuster.pdf"), _doc(db, cid, "estimate", "estimate.pdf"),
                         _doc(db, cid, "correspondence", "garage report.pdf"))
        db.flush()
        _page(db, ad, 2, ["Photo 3: North wall, paint peeling over the entire wall.",
                          "The ceiling tiles above the north wall are stained (see Photo 4).",
                          "Photos 5-6 show the stockroom floor."])
        _page(db, ad, 3, ["Photo 1: Hallway"])
        _page(db, es, 1, ["Kitchen north wall", "Refer to Photo 1 for the hallway."])
        _page(db, other, 1, ["Photo 1: Garage"])
        ids = {
            "f3": _photo(db, cid, "adjuster p2 photo 1.jpg", H["a"], ad, 2,
                         "Photo 3: North wall, paint peeling over the entire wall.", ["p2:L1"], size=5000).id,
            # the same picture printed smaller in the estimate: the larger copy is the one checked
            "copy": _photo(db, cid, "estimate p1 photo 1.jpg", H["a"], es, 1, "Kitchen north wall", ["p1:L1"],
                           size=3000).id,
            "u4": _photo(db, cid, "P4_ceiling.jpg", H["b"]).id,
            "f1a": _photo(db, cid, "adjuster p3 photo 1.jpg", H["c"], ad, 3, "Photo 1: Hallway", ["p3:L1"]).id,
            "f1b": _photo(db, cid, "garage p1 photo 1.jpg", H["d"], other, 1, "Photo 1: Garage", ["p1:L1"]).id,
            "ad": ad.id, "es": es.id}
        _row(db, ad, "adjuster", "damage_items", 1, {"id": "DMG-01", "component": "Drywall", "damage_type": "Paint peeling",
                                                     "severity": "Severe", "photo_refs": "P-03"})
        db.commit()
    yield cid, ids
    _settle_jobs(cid)


def test_index_groups_copies_and_finds_every_text(claim):
    cid, ids = claim
    with SessionLocal() as db:
        ix = ev.index(db, cid)
        g3 = ix.group_of(ids["f3"])
        assert g3.primary.id == ids["f3"] and [(d.id, h) for d, h in g3.copies] == [(ids["copy"], "same")]
        assert sorted(t.kind for t in g3.texts) == ["caption", "caption", "damage_item"]  # its caption line is not a report
        row = next(t for t in g3.texts if t.kind == "damage_item")
        assert row.label == "DMG-01" and row.text == "Paint peeling on the Drywall, Severe."
        (rep,) = ix.group_of(ids["u4"]).texts  # P4 is one picture: a sentence anywhere links to it
        assert rep.kind == "report" and rep.document_id == ids["ad"] and rep.page == 2 and rep.lines == ["p2:L2"]
        assert ix.stats["refs_unlinked"] == 2  # photos 5 and 6 are not in the file
        assert ix.stats["refs_ambiguous"] == 1  # two different pictures carry "Photo 1"; the estimate is neither's file
        claims = g3.claims_for(ids["f3"])
        ext = [c for c in claims if c.attribute == "extent"]
        assert [(c.asserted, c.source["kind"]) for c in ext] == [("all", "caption")]
        assert any(c.attribute == "severity" and c.asserted == "3" and c.source["kind"] == "damage_item" for c in claims)


def test_a_page_heading_over_a_photo_is_not_a_text_about_it(client):  # noqa: F811
    """The index links the caption a reviewer sees (photos.shown_caption): a page heading the figure finder took as
    the caption ("Fire Report" printed at the top of every page) describes nothing (28 Nov 2026: on a real claim 87
    of 110 linked photos had only a heading as their text)."""
    login(client, "sam")
    cid = client.post("/api/claims", json={"id": "CLM-EVH", "insured_name": "Headings LLC",
                                           "loss_date": "2026-03-05"}).json()["id"]
    with SessionLocal() as db:
        rep = _doc(db, cid, "adjuster_report", "fire report.pdf")
        db.flush()
        for n in (1, 2, 3):
            _page(db, rep, n, ["Fire Report", f"Photo {n}: Kitchen ceiling, soot staining over the stove."])
        heading = _photo(db, cid, "fire report p1 photo 1.jpg", H["a"], rep, 1, "Fire Report", ["p1:L1"])
        own = _photo(db, cid, "fire report p2 photo 1.jpg", H["b"], rep, 2,
                     "Photo 2: Kitchen ceiling, soot staining over the stove.", ["p2:L2"])
        db.commit()
        ix = ev.index(db, cid)
        assert ix.group_of(heading.id).texts == []
        assert [t.text for t in ix.group_of(own.id).texts] == ["Photo 2: Kitchen ceiling, soot staining over the stove."]
        assert ix.stats["headings_dropped"] == 1
    _settle_jobs(cid)


@pytest.fixture()
def fake_model(monkeypatch):
    calls = []
    described = {"subject": "wall with peeling paint", "image_kind": "damage_photo", "framing": "medium",
                 "image_quality": "good", "area": "kitchen", "components": [{"name": "wall", "fully_in_frame": "yes"}],
                 "conditions": [{"component": "wall", "type": "delamination_peeling", "extent_in_frame": "10-50%",
                                 "count": 1, "visual_severity": "moderate", "description": "Paint lifting low on the wall.",
                                 "box_2d": [100, 500, 600, 900]}],
                 "summary": "Paint peels from the lower wall.", "not_visible": []}

    def fake(self, *, model, system, prompt, schema, images, task, num_predict):
        calls.append(task)
        if task == "photo_describe":
            return described, {"model": model, "latency_s": 2.0}
        return {q: ("no" if schema["properties"][q].get("enum") else []) for q in schema["properties"]}, \
            {"model": model, "latency_s": 1.0}

    monkeypatch.setattr(type(ph.provider), "chat_json", fake)  # the class: an instance patch outlives its undo
    monkeypatch.setattr(ph, "box_format", lambda model: {"order": "xyxy", "scale": 1000})
    return calls


def _run(db, doc_id, payload=None):
    doc = db.get(Document, doc_id)
    job = Job(kind="photo", claim_id=doc.claim_id, document_id=doc_id, model="m", payload=payload or {"setup": "vision"})
    ev.photo_job(db, job, doc, _png((180, 170, 160)), {"where": "figure"})
    db.commit()
    return job


def test_the_photo_job_stores_a_verdict_per_claim_and_the_copy_shows_it(claim, fake_model):
    cid, ids = claim
    with SessionLocal() as db:
        job = _run(db, ids["f3"])
        assert "claim(s) from the file's text" in job.message and "1 not" in job.message
        obs = ev.latest(db, ids["f3"])
        assert obs.content["check"] == "full" and obs.content["copies"] == [{"document_id": ids["copy"], "how": "same"}]
        outs = db.scalars(select(AIOutput).where(AIOutput.document_id == ids["f3"], AIOutput.output_type == "photo_claim",
                                                 AIOutput.review_status != "superseded")).all()
        ext = next(o for o in outs if o.content["attribute"] == "extent")
        assert ext.content["verdict"] == "not_supported" and ext.needs_review  # "entire wall" vs 10-50% in frame
        roles = [(r["role"], r["document_id"], r["page"]) for r in ext.source_refs]
        assert ("text", ids["ad"], 2) in roles and ("photo", ids["f3"], 1) in roles and ("photo", ids["ad"], 2) in roles
        copy = ev.latest(db, ids["copy"])
        assert copy.content["copy_of"] == ids["f3"] and not copy.needs_review and copy.content["observations"]
        assert fake_model.count("photo_describe") == 1


def test_new_text_queues_a_recheck_that_reuses_the_description(claim, fake_model):
    cid, ids = claim
    with SessionLocal() as db:
        if ev.latest(db, ids["f3"]) is None:
            _run(db, ids["f3"])
        fake_model.clear()
        p = db.scalars(select(Page).where(Page.document_id == ids["es"], Page.number == 1)).one()
        p.lines = [*p.lines, {"id": "p1:L3", "page": 1, "text": "Photo 3 also shows water stains on the north wall.",
                              "bbox": [0.1, 0.2, 0.9, 0.23], "conf": None}]
        db.commit()
        ev.evidence_job(db, Job(kind="evidence", claim_id=cid))
        db.commit()
        jb = db.scalars(select(Job).where(Job.kind == "photo", Job.document_id == ids["f3"], Job.status == "queued")).one()
        assert jb.payload["recheck"] is True
        _run(db, ids["f3"], jb.payload)
        assert "photo_describe" not in fake_model and "photo_verify" in fake_model
        texts = ev.index(db, cid).group_of(ids["f3"]).texts
        assert any(t.kind == "report" and t.document_id == ids["es"] for t in texts)
        jb.status = "done"
        db.commit()


def test_the_api_lists_photo_evidence_and_queues_checks(client, claim, fake_model, monkeypatch):  # noqa: F811
    from app.config import settings

    cid, ids = claim
    with SessionLocal() as db:
        if ev.latest(db, ids["f3"]) is None:
            _run(db, ids["f3"])
    login(client, "sam")
    r = client.get(f"/api/claims/{cid}/photo-evidence").json()
    assert r["totals"]["photos"] == 5 and r["totals"]["distinct"] == 4 and r["refs"] == {"unlinked": 2, "ambiguous": 1}
    p3 = next(p for p in r["photos"] if p["document_id"] == ids["f3"])
    assert p3["numbers"] == ["P3"] and p3["copies"][0]["where"]["filename"] == "estimate.pdf"
    ext = next(c for c in p3["claims"] if c["attribute"] == "extent")
    assert ext["asserted_text"] == "all of it" and ext["verdict"] == "not_supported"
    assert ext["source"]["document_name"] == "adjuster.pdf"
    assert r["photos"][0]["document_id"] == ids["f3"]  # photos the text does not match come first
    monkeypatch.setattr(settings, "photo_check", "v3")  # photo-v4 off: a check would only repeat photo-v3
    assert client.get(f"/api/claims/{cid}/photo-evidence").json()["mode"] == "v3"
    assert client.post(f"/api/documents/{ids['u4']}/photo-check").status_code == 409
    assert client.post(f"/api/claims/{cid}/photo-check-all").status_code == 409
    monkeypatch.setattr(settings, "photo_check", "v4")
    assert client.get(f"/api/claims/{cid}/photo-evidence").json()["mode"] == "v4"
    q = client.post(f"/api/documents/{ids['u4']}/photo-check").json()
    with SessionLocal() as db:
        jb = db.get(Job, q["job_id"])
        assert jb.priority == ev.OPEN_PRIORITY and jb.payload["full"] is True
    assert client.post(f"/api/claims/{cid}/photo-check-all").json()["queued"] == 3  # u4, and both "Photo 1" photos
