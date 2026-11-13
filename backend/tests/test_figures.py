"""Photos printed inside PDFs (vision/figures.py, fig-v1): found with their kind and caption, filed as photos of their
own, analysed with their page and caption as context (photo-v3) and cited back to the page. No GPU: the model is a
stub, and the PDFs are made by seed/generate_figures.py from the openly licensed photos in seed/photos."""
from __future__ import annotations

import io
import re
from types import SimpleNamespace

import fitz
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select


from app.config import settings
from app.db import SessionLocal, init_db
from app.models import AIOutput, Document
from app.services import intake, pipeline, storage, workflow
from app.services.jobs import HANDLERS, runner
from app.vision import document as vdoc
from app.vision import figures as vfig
from app.vision import route as vroute
from app.vision.providers import ollama
from app.vision.tasks import photo
from seed import generate_figures as gen
from seed import seed as seedmod


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    out = tmp_path_factory.mktemp("figures")
    return out, gen.build(out)


@pytest.fixture(scope="module")
def report(made):
    return vdoc.load_pdf(made[0] / "figures_report.pdf")


def _found(content) -> list[tuple[int, dict]]:
    return [(p.number, f) for p in content.pages for f in (p.meta or {}).get("figures") or []]


def test_figures_found_with_kind_and_caption(made, report):
    want = [t for t in made[1]["figures"] if t["file"] == "figures_report.pdf"]
    found = _found(report)
    assert len(found) == len(want) == 11  # the logo and the signature on page 1 are not figures
    for t in want:
        hits = [f for n, f in found if n == t["page"] and vfig._iou(f["bbox"], t["bbox"]) >= 0.9]
        assert len(hits) == 1, t
        f = hits[0]
        assert f["kind"] == t["kind"] and f["caption"] == t["caption"], (t, f)
        if t["caption"]:  # the caption is cited by the ids of the lines it is printed on
            lines = {l.id: l.text for l in report.pages[t["page"] - 1].lines}
            assert f["caption_lines"] and t["caption"][:24] in " ".join(lines[i] for i in f["caption_lines"])
    # the header printed above the two photos of page 2 is kept as nearby text
    assert any("Section 3" in s for n, f in found if n == 2 and f["k"] == 1 for s in f["nearby"])


def test_document_figure_is_read_into_the_page(report):
    p = report.pages[5]  # a scanned invoice placed on a page with a printed header and footer
    assert p.source == "ocr" and p.meta["ocr"] == "figure" and p.meta["figures_version"] == vfig.VERSION
    texts = [l.text for l in p.lines]
    assert texts[0].startswith("Attachment: supplier invoice") and texts[-1].startswith("Received by email")
    assert any("INV-S-77120" in t for t in texts) and any("4,812.50" in t for t in texts)
    assert [l.id for l in p.lines] == [f"p6:L{i}" for i in range(1, len(p.lines) + 1)]
    assert {pg.number: pg.source for pg in report.pages if pg.number in (2, 3, 4, 5)} == {2: "text", 3: "text", 4: "text", 5: "text"}


def test_photo_pages_are_not_read_for_fields(report):
    assert [p.number for p in report.pages if vfig.photo_page(p)] == [7]  # a full-page photo; pages 2-5 carry text too
    assert 7 not in vroute.select_pages(report, "adjuster_report")
    calls = vroute.plan_calls(report, "adjuster_report", list(range(1, 8)))
    assert all(7 not in c.pages for c in calls) and any(6 in c.pages and c.images for c in calls)


def test_tiles_join_and_a_letterhead_is_no_figure(made):
    c = vdoc.load_pdf(made[0] / "figures_tiles.pdf")
    t = next(t for t in made[1]["figures"] if t["file"] == "figures_tiles.pdf")
    figs = c.pages[0].meta["figures"]
    assert len(figs) == 1 and vfig._iou(figs[0]["bbox"], t["bbox"]) >= 0.95  # four strips, one photo
    assert figs[0]["kind"] == "photo" and figs[0]["caption"] == t["caption"] and c.pages[0].source == "text"


def test_join_rules():
    strips = [[100, 100 + 50 * i, 400, 150 + 50 * i] for i in range(4)]
    assert vfig._join(strips) == [[100, 100, 400, 300]]
    assert len(vfig._join([[0, 0, 612, 792], [156, 330, 456, 555]])) == 2  # a photo on a letterhead stays a photo
    assert vfig._join([[10, 10, 200, 150], [10.5, 10, 200, 150.5]]) == [[10, 10, 200, 150.5]]  # two copies of one box
    assert len(vfig._join([[40, 110, 296, 302], [316, 110, 572, 302]])) == 2  # side by side with a gap


def test_caption_rows_are_whole_and_body_text_is_no_caption(tmp_path):
    d = fitz.open()
    pg = d.new_page(width=gen.W, height=gen.H)
    photo_bytes = (gen.PHOTOS / "water_damage_ed.jpg").read_bytes()
    pg.insert_image(fitz.Rect(246, 60, 366, 170), stream=photo_bytes, keep_proportion=False)
    cap = "Photo 12: North wall of the stockroom, brown stain"
    w = fitz.get_text_length(cap, fontsize=9)
    pg.insert_text((306 - w / 2, 182), cap, fontsize=9)  # centred under the photo and wider than it
    pg.insert_image(fitz.Rect(206, 300, 406, 450), stream=photo_bytes, keep_proportion=False)
    gen._text(pg, 40, 465, gen.BODY)  # a paragraph runs on right under the second photo
    d.save(tmp_path / "captions.pdf")
    figs = vdoc.load_pdf(tmp_path / "captions.pdf").pages[0].meta["figures"]
    assert [f["kind"] for f in figs] == ["photo", "photo"]
    assert figs[0]["caption"] == cap and figs[1]["caption"] == "" and figs[1]["nearby"] == []


def test_crop_keeps_the_shape_and_size_cap(made, report):
    f = report.pages[6].meta["figures"][0]
    with fitz.open(made[0] / "figures_report.pdf") as d:
        im = Image.open(io.BytesIO(vfig.crop(d[6], f["bbox"])))
    assert im.format == "JPEG" and max(im.size) <= vfig.CROP_MAX_SIDE
    assert abs(im.width / im.height - 540 / 720) < 0.02


def test_context_text_carries_the_caption_not_a_cause():
    ctx = {"where": "figure", "doc_type": "adjuster_report", "filename": "site report.pdf", "page": 3, "k": 2, "of": 4,
           "caption": "Photo 4: Retail wall, stains below the ceiling. Damage caused by a burst pipe.",
           "nearby": ["Section 3 - Interior, sales floor"]}
    s = photo.context_text(ctx)
    assert 'page 3 (photo 2 of 4 on that page) of a document filed as Adjuster report (file "site report.pdf")' in s
    assert '"Photo 4: Retail wall, stains below the ceiling."' in s and "caused by" not in s and "burst" not in s
    assert '"Section 3 - Interior, sales floor"' in s and "not verified" in s and photo.has_caption(ctx)
    assert not photo.has_caption({"where": "figure", "caption": "Caused by a burst pipe."})  # nothing left once cleaned
    assert photo.context_text({"where": "upload", "filename": "IMG_20260311_101500.jpg"}) == ""  # a camera's own name
    assert '"north wall water line.jpg"' in photo.context_text({"where": "upload", "filename": "north wall water line.jpg"})


def _jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), (200, 190, 170)).save(buf, "JPEG")
    return buf.getvalue()


def _answer(match: str, note: str = "") -> dict:
    return {"subject": "stained ceiling tiles", "image_kind": "damage_photo", "caption_match": match, "caption_note": note,
            "is_damage_photo": True, "area": "sales floor", "image_quality": "good", "limitations": [], "summary": "A stain.",
            "observations": [{"component": "ceiling", "damage_type": "water_staining", "severity": "moderate",
                              "description": "Brown stain on a ceiling tile.", "box_2d": [100, 100, 500, 400],
                              "confidence": "high"}]}


def test_caption_mismatch_needs_review(monkeypatch):
    seen: dict = {}
    reply = {"match": "no", "note": "The photo shows a ceiling, not a roof. The stain was caused by a leak."}

    def fake(self, *, model, system, prompt, schema, images=None, **kw):
        seen.update(prompt=prompt, kw=kw)
        return _answer(reply["match"], reply["note"]), {"model": model, "latency_s": 0.1}

    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", fake)
    ctx = {"where": "figure", "doc_type": "adjuster_report", "filename": "r.pdf", "page": 3, "k": 4, "of": 4,
           "caption": "Photo 6: Roof, missing shingles on the north slope", "nearby": []}
    r = photo.analyze_photo(_jpeg(), model="qwen3.5:4b", context=ctx)
    assert r["caption_match"] == "no" and r["review"] and r["subject"] == "stained ceiling tiles"
    assert r["caption_note"] == "The photo shows a ceiling, not a roof." and r["guardrail_flags"]  # the cause is dropped
    assert r["context"]["caption"] == ctx["caption"] and r["meta"]["context_sent"]
    assert 'Its caption in that document reads: "Photo 6: Roof' in seen["prompt"] and "caption_match" in seen["prompt"]
    assert seen["kw"]["task"] == "photo" and seen["kw"]["num_predict"] == photo.NUM_PREDICT
    reply.update(match="maybe", note="")  # an answer outside the allowed values is unclear, never a match
    r = photo.analyze_photo(_jpeg(), model="qwen3.5:4b", context=ctx)
    assert r["caption_match"] == "unclear" and not r["review"]
    reply.update(match="yes")
    r = photo.analyze_photo(_jpeg(), model="qwen3.5:4b", context={**ctx, "caption": ""})
    assert r["caption_match"] == "none" and r["caption_note"] == "" and "There is no caption" in seen["prompt"]


def test_limitations_are_capped_and_kept_once(monkeypatch):
    """Qwen3-VL repeated one limitation until the output cap, so the summary after it was never written (14 Nov). The
    schema now asks for the summary first and at most 6 limitations; repeats that still come back are kept once."""
    props = list(photo.PHOTO_SCHEMA["properties"])
    assert props.index("summary") < props.index("limitations")
    assert photo.PHOTO_SCHEMA["properties"]["limitations"]["maxItems"] == 6
    same = "Cannot determine if the stain is still wet."

    def fake(self, *, model, system, prompt, schema, images=None, **kw):
        return {**_answer("none"), "limitations": [same, "cannot  determine if the stain is still WET.", "", same,
                                                   "Hidden areas are not visible."]}, {"model": model}

    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", fake)
    r = photo.analyze_photo(_jpeg(), model="qwen3-vl:4b-instruct")
    assert r["limitations"] == [same, "Hidden areas are not visible."] and r["summary"] == "A stain."


def test_photo_refs_point_back_to_the_page():
    doc = SimpleNamespace(id="DOC-K", source={"channel": "figure", "parent_id": "DOC-P", "page": 3, "bbox": [0.1, 0.2, 0.5, 0.6]})
    refs = pipeline.photo_refs(doc, [{"bbox": [0.0, 0.0, 0.5, 0.5]}, {"bbox": None}])
    assert refs[0] == {"document_id": "DOC-K", "page": 1, "bbox": [0.0, 0.0, 0.5, 0.5], "observation": 0}
    page = [r for r in refs if r.get("via") == "figure"]
    assert page[0] == {"document_id": "DOC-P", "page": 3, "bbox": [0.1, 0.2, 0.3, 0.4], "observation": 0, "via": "figure"}
    assert page[1]["bbox"] == [0.1, 0.2, 0.5, 0.6]  # no box on the photo: the whole figure
    upload = SimpleNamespace(id="DOC-U", source=None)
    assert all("via" not in r for r in pipeline.photo_refs(upload, [{"bbox": [0, 0, 1, 1]}]))


# ---------------------------------------------------------------- through the API and the job runner
@pytest.fixture(scope="module")
def client():
    init_db()
    with SessionLocal() as db:
        seedmod.seed_users(db)
        db.commit()
    from app.main import app
    with TestClient(app) as c:
        yield c


def _drain(db) -> None:
    while job := runner._next(db, "cpu") or runner._next(db, "gpu"):
        HANDLERS[job.kind](db, job)
        job.status = "done"
        db.commit()
        workflow.refresh(db, job.claim_id)
        db.commit()


WRONG = re.compile(r"Roof|Parking lot")


def test_photos_in_a_pdf_are_filed_and_read_in_context(client, made, monkeypatch):
    prompts: list[str] = []

    def fake(self, *, model, system, prompt, schema, images=None, **kw):
        props = schema["properties"]
        if "doc_type" in props:  # only the PDF is classified: its photos are typed by rule
            return {"doc_type": "photo", "confidence": "high", "title": "Photo report", "reason": "photos"}, \
                {"model": model, "latency_s": 0.1}
        assert "caption_match" in props, sorted(props)
        prompts.append(prompt)
        cap = re.search(r'reads: "([^"]*)"', prompt)
        return _answer("no" if cap and WRONG.search(cap.group(1)) else "yes"), {"model": model, "latency_s": 0.1}

    monkeypatch.setattr(settings, "segment", False)
    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", fake)
    monkeypatch.setattr(ollama.OllamaProvider, "ensure_only", lambda self, m: None)
    r = client.post("/api/auth/login", json={"username": "hannah", "password": "test-pass"})
    assert r.status_code == 200, r.text
    cid = client.post("/api/claims", json={"id": "CLM-F1", "insured_name": "Figure Co", "loss_type": "water",
                                           "cause_of_loss": "Pipe burst in utility room",
                                           "description": "Water spread from a burst supply line"}).json()["id"]
    data = (made[0] / "figures_report.pdf").read_bytes()
    r = client.post(f"/api/claims/{cid}/documents", files=[("files", ("figures_report.pdf", data, "application/pdf"))])
    assert r.status_code == 200, r.text
    assert client.post(f"/api/claims/{cid}/submit").status_code == 200
    with SessionLocal() as db:
        _drain(db)

    with SessionLocal() as db:
        parent = db.scalars(select(Document).where(Document.claim_id == cid, Document.parent_id.is_(None))).one()
        kids = db.scalars(select(Document).where(Document.parent_id == parent.id)).all()
        # a PDF typed photo is not sent to the photo model as one image: its photos are analysed one by one
        assert parent.doc_type == "photo" and parent.status == "processed", (parent.status, parent.status_detail)
        assert parent.status_detail == "10 photo(s) on its pages are analysed one by one"
        assert {k: parent.meta["figures"][k] for k in ("photos", "documents", "filed")} == {"photos": 10, "documents": 1, "filed": 10}
        assert parent.meta["figures"]["document_pages"] == [6]  # the placed invoice scan, read into page 6's text
        assert len(kids) == 10 and all(k.kind == "image" and k.doc_type == "photo" and k.source["channel"] == "figure" for k in kids)
        cls = db.scalars(select(AIOutput).where(AIOutput.document_id.in_([k.id for k in kids]),
                                                AIOutput.output_type == "classification")).all()
        assert len(cls) == 10 and all(o.model_metadata["provider"] == "rules" for o in cls)
        obs = {o.document_id: o for o in db.scalars(select(AIOutput).where(
            AIOutput.document_id.in_([k.id for k in kids]), AIOutput.output_type == "image_observation"))}
        assert len(obs) == 10
        for k in kids:
            o = obs[k.id]
            wrong = bool(WRONG.search(k.source["caption"]))
            assert o.needs_review == wrong and o.content["caption_match"] == ("no" if wrong else "yes" if k.source["caption"] else "none")
            page = [ref for ref in o.source_refs if ref.get("via") == "figure"]
            assert page and all(ref["document_id"] == parent.id and ref["page"] == k.source["page"] for ref in page)
            fb = k.source["bbox"]
            assert all(fb[0] <= ref["bbox"][0] <= ref["bbox"][2] <= fb[2] and fb[1] <= ref["bbox"][1] <= ref["bbox"][3] <= fb[3]
                       for ref in page)
        # the same photo printed twice in the file (pages 2 and 4) is noted, not flagged
        p4 = next(k for k in kids if k.source["page"] == 4)
        assert any(s["code"] == "same_photo" and s["severity"] == "info" for s in p4.meta["signals"])
        # read again: nothing is filed twice
        again = intake.file_figures(db, parent, storage.abs_path(parent.storage_path), pipeline.content_for(db, parent))
        assert again["photos"] == 10 and again["filed"] == 0

    assert not any(re.search(r"Pipe burst|supply line|Figure Co", p) for p in prompts)  # the claim's own story is never sent
    ours = [p for p in prompts if 'file "figures_report.pdf"' in p]  # (the queue may hold other modules' photo jobs)
    assert len(ours) == 10
    p3 = next(p for p in ours if "Photo 3: Wall" in p)
    assert 'page 3 (photo 1 of 4 on that page) of a document (file "figures_report.pdf")' in p3
    assert sum("There is no caption" in p for p in ours) == 1  # the full-page photo on page 7

    photos = client.get(f"/api/claims/{cid}/photos").json()
    assert len(photos) == 10 and all(p["source"]["parent_filename"] == "figures_report.pdf" for p in photos)
    roof = next(p for p in photos if p["source"]["page"] == 3 and p["source"]["k"] == 4)
    assert roof["source"]["caption"].startswith("Photo 6: Roof") and roof["needs_review"]
    assert roof["analysis"]["caption_match"] == "no" and roof["source"]["caption_lines"]
