"""scope-v1 (1 Dec 2026), the whole-item check behind EVD.scope_photo: the text asks for a lot ("Entry door - R&R")
and every photo of the whole door shows one small minor stain, or the text asks for a little and a photo shows most of
the item damaged. The share is box geometry; the verdict is rules only. Every reading here is placed by hand, so the
checks run without a model, a GPU or real claim data."""
from __future__ import annotations

import pytest

from app.config import settings
from app.db import SessionLocal
from app.models import AIOutput, Document
from app.services import descriptions as ds
from app.services import pipeline, storage
from app.modules.photos import scope_photo as sp
from app.services.rules import evidence as ev_rules
from app.vision.tasks import item_box as ib
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)

DOOR = [0.3, 0.1, 0.7, 0.95]  # the whole door, clear of the photo's edges
STAIN = {"bbox": [0.4, 0.5, 0.5, 0.6], "severity": "minor", "component": "door", "damage_type": "staining",
         "description": "water stain on the lower door panel", "index": 0}
FORBIDDEN = ("fraud", "cause", "coverage", "covered", "suspicious", "fake")


def m(text="Entry door - R&R", component="door", **kw) -> ds.Mention:
    base = {"kind": "estimate_line", "document_id": "DOC-EST", "doc_type": "estimate", "page": 3, "lines": ["L12"],
            "area": "kitchen", "output_id": "AIO-L12", "label": "DOR RR"}
    return ds.Mention(**{**base, **kw}, text=text, component=component)


def r(share=0.03, worst=1, whole=True, boxes=1, unsure=0, unknown=False) -> sp.Reading:
    return sp.Reading("P1", "door.jpg", DOOR, whole, [dict(STAIN)] * boxes, unsure, share, worst if boxes else None, unknown)


# ---------------------------------------------------------------- what the text asks for
@pytest.mark.parametrize("kw,said", [
    ({"action": "replace"}, "big"),
    ({"extent": ("all",)}, "big"),
    ({"extent": ("50_90", "all")}, "big"),
    ({"severity": 3}, "big"),
    ({"severity": 4}, "big"),
    ({"action": "repair"}, "small"),
    ({"extent": ("lt10",)}, "small"),
    ({"extent": ("lt10", "10_50")}, "small"),
    ({"severity": 1}, "small"),
    ({"action": "replace", "severity": 1}, None),  # says both: left out
    ({"extent": ("10_50",)}, None),  # part of it: neither
    ({"severity": 2}, None),
    ({}, None),
])
def test_what_the_text_asks_for(kw, said):
    assert sp.says(m(**kw)) == said


# ---------------------------------------------------------------- the photo's geometry
def test_share_is_the_union_inside_the_item():
    assert sp.share([0, 0, 1, 1], [[0, 0, 0.5, 0.5]]) == 0.25
    assert sp.share([0, 0, 1, 1], [[0, 0, 0.5, 0.5], [0.25, 0.25, 0.75, 0.75]]) == 0.4375  # overlap counted once
    assert sp.share([0.2, 0.2, 0.6, 0.6], [[0, 0, 0.4, 0.4]]) == 0.25  # clipped to the item
    assert sp.share([0, 0, 1, 1], []) == 0.0 and sp.share([0.5, 0.5, 0.5, 0.9], [[0, 0, 1, 1]]) == 0.0
    assert 0.02 < sp.share(DOOR, [STAIN["bbox"]]) < 0.04


def test_the_reading_keeps_the_boxes_on_the_item():
    off = {**STAIN, "bbox": [0.05, 0.05, 0.15, 0.15], "severity": "severe"}  # on the wall beside the door
    nameless = {**STAIN, "severity": None}
    x = sp.reading("P1", "door.jpg", {"present": "yes", "box": DOOR, "whole": True}, [STAIN, off],
                   [{"bbox": [0.45, 0.2, 0.55, 0.3]}, {"bbox": [0.0, 0.0, 0.1, 0.1]}])
    assert (len(x.boxes), x.unsure, x.worst, x.unknown, x.whole) == (1, 1, 1, False, True)
    assert sp.reading("P1", "door.jpg", {"present": "yes", "box": DOOR, "whole": True}, [nameless], []).unknown is True
    for item in (None, {"present": "no", "box": None}, {"present": "unclear", "box": None}, {"present": "yes", "box": None}):
        assert sp.reading("P1", "door.jpg", item, [STAIN], []) is None  # the item is not found: the photo is not used
    assert ib.clear_of_edges(DOOR) and not ib.clear_of_edges([0.0, 0.1, 0.7, 0.95]) and not ib.clear_of_edges(None)


# ---------------------------------------------------------------- the verdict
def test_scope_looks_larger_than_the_damage_shown():
    kind, best = sp.verdict("big", [r(share=0.03)], small=0.15, big=0.5)
    assert kind == "smaller" and best.share == 0.03
    assert sp.verdict("big", [r(share=0.15)], small=0.15, big=0.5)[0] == "smaller"  # at the line: still small
    assert sp.verdict("big", [r(share=0.03), r(share=0.4, worst=1, whole=False)], small=0.15, big=0.5)[0] == "smaller"


@pytest.mark.parametrize("readings", [
    [r(share=0.2)],  # more than a small share
    [r(worst=2)],  # moderate damage
    [r(unsure=1)],  # a box in doubt on the item
    [r(unknown=True)],  # a box of unknown severity
    [r(boxes=0)],  # no damage box at all: a missed box would read as no damage
    [r(whole=False)],  # no photo shows the whole item
    [r(share=0.03), r(share=0.3)],  # every whole-item photo must agree
    [r(share=0.03), r(worst=3, whole=False)],  # a close-up shows severe damage
    [r(share=0.03), r(unsure=1, whole=False)],
    [],
])
def test_nothing_smaller_while_any_photo_says_otherwise(readings):
    assert sp.verdict("big", readings, small=0.15, big=0.5) is None


def test_damage_looks_larger_than_the_text_says():
    assert sp.verdict("small", [r(share=0.6, worst=2)], small=0.15, big=0.5)[0] == "larger"
    assert sp.verdict("small", [r(share=0.05, worst=3)], small=0.15, big=0.5)[0] == "larger"  # severe, if small
    assert sp.verdict("small", [r(share=0.3, worst=2)], small=0.15, big=0.5) is None
    assert sp.verdict("small", [r(share=0.6, worst=2, unsure=1)], small=0.15, big=0.5) is None
    assert sp.verdict("small", [r(share=0.6, worst=3, whole=False)], small=0.15, big=0.5) is None
    assert sp.verdict(None, [r(share=0.6)], small=0.15, big=0.5) is None


# ---------------------------------------------------------------- the finding
def _plant(monkeypatch, mention, said, kept, item_box=DOOR, whole=True, unsure=()):
    pd = {"P1": {"document_id": "P1", "filename": "door.jpg", "area": "kitchen", "kept": kept, "unsure": list(unsure)}}
    monkeypatch.setattr(sp, "candidates", lambda db, cid: ([(mention, said, ["P1"])], pd))
    monkeypatch.setattr(sp, "stored", lambda db, cid: {("P1", mention.component): {
        "item": mention.component, "present": "yes", "box": item_box, "whole": whole, "version": ib.PROMPT_VERSION}})


def test_the_finding_shows_both_sides(monkeypatch):
    _plant(monkeypatch, m(action="replace"), "big", [STAIN])
    (f,) = sp.results(None, "CLM-X")
    assert f["kind"] == "smaller" and f["key"] == "door:AIO-L12"
    assert f["title"].startswith("The door: the text asks for more than the photo shows")
    d = f["data"]
    assert (d["disc"], d["topic"], d["version"], d["item"], d["says"]) == ("photo_text", "Door replacement", "scope-v1",
                                                                           "door", "big")
    left, right = d["compare"]["left"], d["compare"]["right"]
    assert (left["role"], left["quote"], left["document_id"]) == ("Estimate", "Entry door - R&R", "DOC-EST")
    p = right["photo"]
    assert (p["document_id"], p["box"], p["item_box"], p["whole"], p["item"]) == ("P1", STAIN["bbox"], DOOR, True, "door")
    assert 0.02 < p["share"] < 0.04 and right["quote"] == "Water stain on the lower door panel"
    assert d["compare"]["why"] == "The scope looks larger than the damage shown"
    assert {"document_id": "P1", "page": 1, "bbox": DOOR} in f["refs"]
    words = " ".join([f["title"], f["detail"], d["compare"]["why"]]).lower()
    assert not any(w in words for w in FORBIDDEN)
    assert not {"outcome", "submitted", "value", "reference"} & set(d)  # the rule-check ledger's keys


def test_the_reverse_finding(monkeypatch):
    rot = {**STAIN, "bbox": [0.3, 0.2, 0.7, 0.9], "severity": "severe", "description": "rotted, swollen cabinet face"}
    _plant(monkeypatch, m("Patch the sink base cabinet", "cabinet_counter", action="repair", output_id=None), "small", [rot])
    (f,) = sp.results(None, "CLM-X")
    assert f["kind"] == "larger" and f["key"] == "cabinet_counter:DOC-EST:3:L12"
    assert f["title"].startswith("The cabinet or counter: the photo shows more damage than the text says")
    assert "some of it severe" in f["detail"] and f["data"]["topic"] == "Cabinet or counter damage"
    assert f["data"]["compare"]["why"] == "The damage looks larger than the text says"


def test_no_finding_when_the_photo_does_not_settle_it(monkeypatch):
    _plant(monkeypatch, m(action="replace"), "big", [STAIN], whole=False)  # the door runs out of the frame
    assert sp.results(None, "CLM-X") == []
    _plant(monkeypatch, m(action="replace"), "big", [STAIN], unsure=[{"bbox": [0.45, 0.2, 0.55, 0.3]}])
    assert sp.results(None, "CLM-X") == []
    _plant(monkeypatch, m(action="replace"), "big", [])  # no damage box on the door at all
    assert sp.results(None, "CLM-X") == []


class Sink:
    def __init__(self):
        self.added = []

    def add(self, stage, code, title, **kw):
        self.added.append((stage, code, title, kw))


def test_the_rule_runs_only_when_switched_on(monkeypatch):
    monkeypatch.setattr(ev_rules, "text_photo", lambda db, cid, sink: None)
    monkeypatch.setattr(ev_rules, "cross_doc", lambda db, cid, sink: None)
    _plant(monkeypatch, m(action="replace"), "big", [STAIN])
    sink = Sink()
    monkeypatch.setattr(settings, "photo_scope", False)
    ev_rules.run(None, "CLM-X", sink)
    assert sink.added == []
    monkeypatch.setattr(settings, "photo_scope", True)
    ev_rules.run(None, "CLM-X", sink)
    ((stage, code, title, kw),) = sink.added
    assert (stage, code, kw["severity"], kw["category"], kw["key"]) == ("adjuster", "EVD.scope_photo", "medium", "evidence",
                                                                        "door:AIO-L12")
    assert kw["data"]["disc"] == "photo_text" and kw["refs"]


# ---------------------------------------------------------------- the reads (gpu lane), faked
CID = "CLM-SCOPE1"


@pytest.fixture(scope="module")
def two_copies(client):  # noqa: F811
    """One door photo uploaded twice (the same file, two documents): one model read serves both."""
    login(client, "hannah")
    r_ = client.post("/api/claims", json={"id": CID, "insured_name": "Scope Co", "policy_number": "PN-SCOPE",
                                          "loss_date": "2026-03-05", "reported_amount": "9000.00"})
    assert r_.status_code == 200, r_.text
    with SessionLocal() as db:
        for i in ("DOC-SC1", "DOC-SC2"):
            db.add(Document(id=i, claim_id=CID, filename=f"{i}.jpg", sha256="ab" * 32, size=3, kind="image",
                            storage_path=f"{CID}/{i}.jpg", status="processed"))
        db.commit()
    return client


def test_one_read_per_photo_file(two_copies, monkeypatch, tmp_path):
    img = tmp_path / "door.jpg"
    img.write_bytes(b"jpg")
    calls = []

    def fake_read(image, item, model=None):
        calls.append((image, item, model))
        return {"item": item, "present": "yes", "box": DOOR, "whole": True, "version": ib.PROMPT_VERSION}, {"model": "fake"}

    monkeypatch.setattr(sp, "missing", lambda db, cid: [("DOC-SC1", "door"), ("DOC-SC2", "door")])
    monkeypatch.setattr(ib, "read", fake_read)
    monkeypatch.setattr(storage, "abs_path", lambda rel: img)
    with SessionLocal() as db:
        assert sp.read_missing(db, CID, "fake-model") == (1, 2)
        rows = db.query(AIOutput).filter(AIOutput.claim_id == CID, AIOutput.output_type == "item_box").order_by(AIOutput.id).all()
    assert calls == [(b"jpg", "door", "fake-model")]
    assert sorted(o.document_id for o in rows) == ["DOC-SC1", "DOC-SC2"]
    assert all(o.key == "door" and o.source_refs == [{"document_id": o.document_id, "page": 1, "bbox": DOOR}] for o in rows)
    assert sum(1 for o in rows if (o.model_metadata or {}).get("reused_from")) == 1
    with SessionLocal() as db:
        assert set(sp.stored(db, CID)) == {("DOC-SC1", "door"), ("DOC-SC2", "door")}


def test_a_rule_pass_follows_only_a_stored_read(monkeypatch):
    queued = []
    monkeypatch.setattr(pipeline, "enqueue", lambda db, kind, cid, **kw: queued.append(kind))

    class J:
        claim_id, model, message = CID, "fake-model", None

    for result, want in (((0, 0), []), ((0, 2), ["crosscheck"]), ((1, 1), ["crosscheck"])):
        queued.clear()
        monkeypatch.setattr(sp, "read_missing", lambda db, cid, model, result=result: result)
        pipeline.item_box_job(None, J())
        assert queued == want  # nothing stored (a failed or empty read) queues no rule pass, so it cannot loop


def test_reads_are_queued_only_when_switched_on(two_copies, monkeypatch):
    from app.services import jobs

    queued = []
    monkeypatch.setattr(jobs, "enqueue", lambda db, kind, cid, **kw: queued.append((kind, kw.get("model"))))
    monkeypatch.setattr(sp, "missing", lambda db, cid: [("DOC-SC1", "window")])
    with SessionLocal() as db:
        monkeypatch.setattr(settings, "photo_scope", False)
        assert sp.queue_reads(db, CID) is False
        monkeypatch.setattr(settings, "photo_scope", True)
        assert sp.queue_reads(db, CID) is True
        monkeypatch.setattr(sp, "missing", lambda db, cid: [])
        assert sp.queue_reads(db, CID) is False
    assert queued == [("item_box", settings.model_photo)]
    assert jobs.LANES["item_box"] == "gpu" and "item_box" in jobs.HANDLERS
