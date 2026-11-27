"""Stored fields scored again under signals-v2 on the CPU (services/rescore.py), and what reviewers decided exported
as calibration rows (eval/calibrate.py `corrections`). Built in code: no model, GPU or real claim."""
from __future__ import annotations

import pytest
from sqlalchemy import select

from app.db import SessionLocal, new_id
from app.eval import calibrate
from app.models import AIOutput, AuditEvent, Document, Page
from app.services import rescore
from app.vision import confidence as cf
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_confidence_v2 import MODEL

PAGES = {1: ["PROPERTY LOSS NOTICE", "Policy Number: HO-4417-2290", "Date of Loss: 04/12/2026"],
         2: ["Contact Information: Jane Roe jane.roe@acme.com 512-555-0100 X 1512"],
         3: ["Reporting information", "Adjuster", "Sam Poe", "sam.poe@adjusters.com", "+1 512 555 0199"]}
OLD = {"p": 0.02, "verified": False, "threshold": 0.84, "failed": ["Not found on the line the model cited"],
       "version": "confidence-v1", "x": {"ground_verified": 0.0}}


def _ref(line: str) -> dict:
    return {"page": int(line[1]), "bbox": [0.08, 0.03, 0.92, 0.05], "lines": [line]}


def _content(value, line, kind, status="verified", alternatives=None) -> dict:
    chk = {"status": status, "match": 1.0, "lines": [line], "refs": [_ref(line)], "ocr_conf": None}
    if alternatives:
        chk["alternatives"] = alternatives
    return {"value": value, "kind": kind, "model_lines": [line], "model_confidence": "high", "raw_value": None,
            "check": chk, "calibrated": dict(OLD)}


@pytest.fixture(scope="module")
def claim(client):  # noqa: F811
    """CLM-RS1: one loss notice read under signals-v1, its contact phone held as a conflict with the adjuster's."""
    login(client, "sam")
    cid = client.post("/api/claims", json={"id": "CLM-RS1", "insured_name": "Roe Holdings LLC"}).json()["id"]
    with SessionLocal() as db:
        d = Document(id=new_id("DOC"), claim_id=cid, filename="notice.pdf", sha256=new_id("SHA"), size=1, kind="pdf",
                     storage_path="x", page_count=3, doc_type="fnol", doc_type_confidence=0.9, status="needs_review")
        db.add(d)
        db.flush()
        for n, texts in PAGES.items():
            db.add(Page(document_id=d.id, number=n, width=1275, height=1650, image_path="x", source="text",
                        lines=[{"id": f"p{n}:L{i}", "page": n, "text": t, "bbox": [0.08, 0.03 * i, 0.92, 0.03 * i + 0.02],
                                "conf": None} for i, t in enumerate(texts, 1)]))
        fields = {"policy_number": _content("HO-4417-2290", "p1:L2", "id"),
                  "loss_date": _content("2026-04-12", "p1:L3", "date"),
                  "contact_name": _content("Jane Roe", "p2:L1", "text"),
                  "contact_phone": _content("512-555-0100", "p2:L1", "phone", "conflict",
                                            [{"value": "+1 512 555 0199", "lines": ["p3:L5"], "refs": [_ref("p3:L5")]}])}
        ids = {}
        for key, content in fields.items():
            o = AIOutput(id=new_id("AIO"), claim_id=cid, stage_key="intake", document_id=d.id, output_type="extraction",
                         key=key, content=content, confidence=0.02, source_refs=[{"document_id": d.id, "page": 1}],
                         model_metadata={"model": "test"}, needs_review=True)
            db.add(o)
            ids[key] = o.id
        db.commit()
        doc_id = d.id
    login(client, "sam")
    assert client.post(f"/api/outputs/{ids['loss_date']}/review", json={"action": "accept"}).status_code == 200
    return cid, doc_id, ids


def _outputs(db, ids) -> dict[str, AIOutput]:
    return {k: db.get(AIOutput, v) for k, v in ids.items()}


def test_a_dry_run_counts_and_writes_nothing(claim):
    cid, doc_id, ids = claim
    with SessionLocal() as db:
        reps = rescore.rescore_claim(db, cid, MODEL, dry_run=True)
        assert [r["document"] for r in reps] == [doc_id] and reps[0]["fields"] == 4
        assert reps[0]["verified_before"] == 0 and reps[0]["verified_after"] == 4
        assert reps[0]["review_before"] == 3 and reps[0]["review_after"] == 0  # the accepted date is not open
        db.commit()
    with SessionLocal() as db:
        assert all(o.content["calibrated"] == OLD and "calibrated_history" not in o.content
                   for o in _outputs(db, ids).values())
        assert not db.scalars(select(AuditEvent).where(AuditEvent.action == "confidence.rescored",
                                                       AuditEvent.entity_id == doc_id)).all()


def test_scores_move_to_history_values_stay_and_one_audit_row_is_written(claim):
    cid, doc_id, ids = claim
    with SessionLocal() as db:
        before = {k: dict(o.content) for k, o in _outputs(db, ids).items()}
        rescore.rescore_claim(db, cid, MODEL)
        db.commit()
    with SessionLocal() as db:
        outs = _outputs(db, ids)
        for k, o in outs.items():
            c = o.content
            assert c["value"] == before[k]["value"] and c["check"] == before[k]["check"]  # never overwritten
            assert c["calibrated_history"] == [{**OLD, "replaced_at": c["calibrated_history"][0]["replaced_at"],
                                                "by": "rescore"}]
            assert c["calibrated"]["signals"] == cf.SIGNALS_VERSION and o.confidence == c["calibrated"]["p"]
            assert c["heuristic_confidence"] == 0.02
        phone = outs["contact_phone"].content["calibrated"]
        assert phone["settled_by_label"] and phone["verified"] and not phone["conflict"]  # the label names Jane's
        assert not outs["contact_phone"].needs_review and not outs["policy_number"].needs_review
        assert outs["loss_date"].review_status == "accepted" and outs["loss_date"].needs_review  # reviewed: untouched
        assert db.get(Document, doc_id).status == "processed"
        ev = db.scalars(select(AuditEvent).where(AuditEvent.action == "confidence.rescored",
                                                 AuditEvent.entity_id == doc_id)).one()
        assert ev.before == {"verified": 0, "needs_review": 3}
        assert ev.after["verified"] == 4 and ev.after["needs_review"] == 0 and ev.after["signals"] == cf.SIGNALS_VERSION


def test_no_weights_that_fit_the_code_no_rescore(claim, monkeypatch):
    _, doc_id, _ = claim
    monkeypatch.setattr(cf, "load_weights", lambda *a, **k: None)
    with SessionLocal() as db, pytest.raises(RuntimeError, match="no confidence weights"):
        rescore.rescore_document(db, db.get(Document, doc_id))
    with pytest.raises(SystemExit):
        rescore.main(["--claim", "CLM-RS1", "--dry-run"])


def test_reviewer_outcomes_export_as_numbers_and_labels(client, claim):  # noqa: F811
    cid, doc_id, ids = claim
    login(client, "sam")
    for key, body in {"policy_number": {"action": "correct", "value": "HO 4417 2290", "reason": "Spacing"},
                      "contact_name": {"action": "correct", "value": "Sam Poe", "reason": "The adjuster reported it"},
                      "contact_phone": {"action": "reject", "reason": "Wrong number"}}.items():
        assert client.post(f"/api/outputs/{ids[key]}/review", json=body).status_code == 200, key
    with SessionLocal() as db:  # a value scored under the old signals: its numbers mean something else, so it is left out
        db.add(AIOutput(id=new_id("AIO"), claim_id=cid, stage_key="intake", document_id=doc_id, output_type="extraction",
                        key="insured_name", content={"value": "Roe Holdings LLC", "kind": "text", "calibrated": dict(OLD)},
                        confidence=0.5, source_refs=[], model_metadata={"model": "test"}, review_status="accepted"))
        db.commit()
        rows = {r["field"]: r for r in calibrate.corrections_rows(db) if r["group"] == cid}
    assert set(rows) == {"policy_number", "loss_date", "contact_name", "contact_phone"}
    assert rows["loss_date"]["correct"] and rows["policy_number"]["correct"]  # the same number written another way
    assert not rows["contact_name"]["correct"] and not rows["contact_phone"]["correct"]
    for r in rows.values():
        assert set(r) == {"x", "correct", "group", "field", "kind", "status", "key", "conflict"}
        assert all(isinstance(v, (int, float)) for v in r["x"].values())  # numbers only: no printed text leaves
    ex = cf.examples_from_corrections(list(rows.values()))
    assert len(ex) == 4 and sum(e.y for e in ex) == 2
