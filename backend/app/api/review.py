from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.claims import finding_view
from app.api.common import get_claim, j
from app.db import get_db, now
from app.models import AIOutput, Correction, Decision, Document, Finding, User
from app.services import audit, facts, workflow
from app.services import insights as insights_svc
from app.services.auth import STAGE_PERM, can, current_user
from app.services.jobs import enqueue
from app.services.rules import initial as initial_rules
from app.vision.grounding import to_decimal
from app.vision.schemas import FIELDS

router = APIRouter(prefix="/api", tags=["review"])
FIELD_LABELS = {n: d for t in FIELDS.values() for n, d in t}


ACRONYMS = {"tiv": "TIV", "bi": "BI", "acv": "ACV", "rcv": "RCV", "fnol": "FNOL", "sov": "SOV", "id": "ID"}


def _label(name: str) -> str:
    """Sentence case that keeps insurance acronyms whole, e.g. total_tiv -> Total TIV."""
    s = " ".join(ACRONYMS.get(w, w) for w in name.split("_"))
    return s[:1].upper() + s[1:]


@router.get("/claims/{claim_id}/initial-review")
def initial_review(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = get_claim(db, claim_id)
    fn = facts.fields(db, claim_id, "fnol")
    vals = initial_rules.validations(db, c)
    comp = initial_rules.completeness(db, c)
    fnd = db.scalars(select(Finding).where(Finding.claim_id == claim_id, Finding.stage_key == "initial_review")).all()
    by_code = {f.code: f for f in fnd}
    for v in vals:
        f = by_code.get(f"ICR.{v['code']}")
        v["finding"] = finding_view(f) if f else None
    stage = next(s for s in c.stages if s.key == "initial_review")
    return {"claim_id": claim_id, "stage": {"status": stage.status, "note": stage.note, "completed_at": j(stage.completed_at)},
            "can_review": can(user, "intake.review"),
            "fields": [{"name": k, "label": _label(k), "hint": FIELD_LABELS.get(k), **v} for k, v in fn.items()],
            "validations": vals, "completeness": comp, "summary": summary(db, c, fn, vals, comp),
            "fnol_candidate": next((v["candidate"] for v in vals if v.get("candidate")), None),
            "blocking": [v for v in vals if v["blocking"] and not (v["finding"] and v["finding"]["status"] in ("waived", "dismissed"))]}


class FnolChoice(BaseModel):
    document_id: str
    reason: str | None = None


def _fnol_target(db: Session, claim_id: str, body: FnolChoice) -> tuple:
    c = get_claim(db, claim_id)
    if c.locked:
        raise HTTPException(423, "Claim is closed and locked")
    cand = initial_rules.fnol_candidate(db, c)
    if not cand or cand["document_id"] != body.document_id:
        raise HTTPException(409, "This document is no longer the proposed FNOL. Reload the page.")
    return c, cand, db.get(Document, body.document_id)


@router.post("/claims/{claim_id}/fnol/confirm")
def confirm_fnol(claim_id: str, body: FnolChoice, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """A person confirms the likely FNOL (rules/initial.fnol_candidate). Stored as a type correction: the machine's type
    stays on the document and on its classification output, the correction is its own row, and the audit trail keeps
    the pages and the rule that proposed them. The document is then read as an FNOL."""
    if not can(user, "intake.review"):
        raise HTTPException(403, "Your role cannot confirm the FNOL")
    c, cand, d = _fnol_target(db, claim_id, body)
    from app.services.pipeline import route  # the pipeline imports the rules; import it only when used

    reason = (body.reason or "").strip() or (f"Confirmed as the FNOL: {initial_rules._pages_text(cand['pages'])}, "
                                             f"proposed because of {cand['reason']}")
    before, machine = d.effective_type, d.doc_type
    cls = db.scalars(select(AIOutput).where(AIOutput.document_id == d.id, AIOutput.output_type == "classification",
                                            AIOutput.review_status != "superseded").order_by(AIOutput.created_at.desc())).first()
    if cls:
        cls.review_status = "corrected"
        cls.reviewer_metadata = {"by": user.name, "user_id": user.id, "role": user.role, "at": now().isoformat(),
                                 "action": "confirm_fnol", "reason": reason, "corrected_to": "fnol"}
    db.add(Correction(claim_id=claim_id, ai_output_id=cls.id if cls else None, entity="document", field="doc_type",
                      original_value=before, corrected_value="fnol", reason=reason, user_id=user.id))
    d.doc_type_corrected = "fnol"
    audit.record(db, "document.type_corrected", user=user, claim_id=claim_id, entity="document", entity_id=d.id,
                 before={"doc_type": before, "machine": machine},
                 after={"doc_type": "fnol", "via": "likely_fnol", "pages": cand["pages"], "score": cand["score"],
                        "rule": cand["version"]}, reason=reason)
    d.status, d.status_detail = "processing", None
    route(db, d)
    enqueue(db, "crosscheck", claim_id, message="Re-running rules after the FNOL was confirmed")
    workflow.refresh(db, claim_id)
    db.commit()
    return {"document_id": d.id, "doc_type": "fnol", "status": d.status}


@router.post("/claims/{claim_id}/fnol/dismiss")
def dismiss_fnol(claim_id: str, body: FnolChoice, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """A person says the proposed document is not the FNOL: recorded as a decision, and the next candidate is shown."""
    if not can(user, "intake.review"):
        raise HTTPException(403, "Your role cannot decide on the FNOL")
    if not (body.reason or "").strip():
        raise HTTPException(400, "A reason is required")
    c, cand, d = _fnol_target(db, claim_id, body)
    db.add(Decision(claim_id=claim_id, stage_key="initial_review", subject=f"fnol_candidate:{d.id}",
                    decision=initial_rules.NOT_FNOL, rationale=body.reason.strip(), source_refs=cand["refs"], user_id=user.id))
    audit.record(db, "fnol.candidate_dismissed", user=user, claim_id=claim_id, entity="document", entity_id=d.id,
                 after={"pages": cand["pages"], "score": cand["score"], "rule": cand["version"]}, reason=body.reason.strip())
    enqueue(db, "crosscheck", claim_id, message="Re-running rules after the FNOL proposal was turned down")
    db.commit()
    return {"next": initial_rules.fnol_candidate(db, c)}


def _refs(fn, *keys):
    return [r for k in keys for r in (fn.get(k) or {}).get("refs", [])]


def summary(db: Session, c, fn: dict, vals: list, comp: list) -> dict:
    V = lambda k: (fn.get(k) or {}).get("value")  # noqa: E731
    out = []
    if fn:
        amt = to_decimal(V("reported_amount"))
        out.append({"text": f"{V('insured_name') or 'The insured'} reported a {V('loss_type') or 'property'} loss at "
                            f"{V('property_address') or 'the insured property'} on {V('date_of_loss') or 'an unknown date'}"
                            + (f", notified on {V('date_reported')}." if V("date_reported") else "."),
                    "refs": _refs(fn, "insured_name", "loss_type", "property_address", "date_of_loss", "date_reported"),
                    "label": "Reported by insured"})
        if V("cause_of_loss"):
            out.append({"text": f"Reported cause: {V('cause_of_loss')}. Cause is not confirmed at this stage.",
                        "refs": _refs(fn, "cause_of_loss"), "label": "Reported, unverified"})
        if V("loss_description"):
            out.append({"text": f"Description: {V('loss_description')}", "refs": _refs(fn, "loss_description"),
                        "label": "Reported by insured"})
        if amt is not None:
            out.append({"text": f"Insured's estimate of loss: ${amt:,.2f}. This is not an assessed amount.",
                        "refs": _refs(fn, "reported_amount"), "label": "Reported by insured"})
    photos = db.scalars(select(AIOutput).where(AIOutput.claim_id == c.id, AIOutput.output_type == "image_observation",
                                               AIOutput.review_status != "superseded")).all()
    if photos:
        from app.services import photos as photo_svc

        counts: dict[str, int] = {}
        for _, _, o in photo_svc.kept_outputs(db, photos):  # kept boxes of photos not rejected, none dismissed
            counts[o["damage_type"]] = counts.get(o["damage_type"], 0) + 1
        top = ", ".join(f"{k.replace('_', ' ')} ({n})" for k, n in sorted(counts.items(), key=lambda x: -x[1])[:4])
        out.append({"text": f"{len(photos)} photo(s) analysed; visible damage includes {top or 'no clear damage'}. "
                            "Photo analysis describes visible conditions only.",
                    "refs": [{"document_id": p.document_id, "page": 1} for p in photos[:8]], "label": "AI observation, unreviewed"})
    issues = [v for v in vals if v["outcome"] in ("fail", "warning")]
    if issues:
        out.append({"text": f"{len(issues)} validation issue(s): " + "; ".join(v["title"] for v in issues) + ".",
                    "refs": [r for v in issues for r in v["refs"]][:6], "label": "Rule result"})
    missing = [x["label"] for x in comp if x["status"] == "missing"]
    if missing:
        out.append({"text": "Missing documents: " + ", ".join(missing) + ".", "refs": [], "label": "Rule result"})
    return {"sentences": out, "method": "template-v1 (grounded in extracted fields; no free text generation)"}


class Review(BaseModel):
    action: str  # accept | correct | reject | reset
    value: str | None = None
    reason: str | None = None


@router.post("/outputs/{output_id}/review")
def review_output(output_id: str, body: Review, db: Session = Depends(get_db), user: User = Depends(current_user)):
    o = db.get(AIOutput, output_id)
    if not o:
        raise HTTPException(404, "Output not found")
    if not can(user, STAGE_PERM.get(o.stage_key or "intake", "intake.review")):
        raise HTTPException(403, "Your role cannot review this item")
    claim = get_claim(db, o.claim_id)
    if claim.locked:
        raise HTTPException(423, "Claim is closed and locked")
    before = {"review_status": o.review_status}
    if body.action == "correct":
        if body.value is None or not (body.reason or "").strip():
            raise HTTPException(400, "A corrected value and a reason are required")
        prev = db.scalars(select(Correction).where(Correction.ai_output_id == o.id).order_by(Correction.id.desc())).first()
        orig = prev.corrected_value if prev else (o.content or {}).get("value")
        db.add(Correction(claim_id=o.claim_id, ai_output_id=o.id, entity="ai_output", field=o.key or "", original_value=orig,
                          corrected_value=body.value, reason=body.reason, user_id=user.id))
        o.review_status = "corrected"
    elif body.action == "accept":
        o.review_status = "accepted"
    elif body.action == "reject":
        if not (body.reason or "").strip():
            raise HTTPException(400, "A reason is required to reject")
        o.review_status = "rejected"
    elif body.action == "reset":
        o.review_status = "unreviewed"
    else:
        raise HTTPException(400, "Unknown action")
    o.reviewer_metadata = {"by": user.name, "user_id": user.id, "role": user.role, "at": now().isoformat(),
                           "action": body.action, "reason": body.reason}
    audit.record(db, f"ai_output.{body.action}", user=user, claim_id=o.claim_id, entity="ai_output", entity_id=o.id,
                 before={**before, "value": (o.content or {}).get("value")},
                 after={"review_status": o.review_status, "value": body.value}, reason=body.reason)
    enqueue(db, "crosscheck", o.claim_id, message="Re-running rules after review")
    workflow.refresh(db, o.claim_id)
    db.commit()
    return {"review_status": o.review_status}


class Dismiss(BaseModel):
    reason: str | None = None


@router.post("/outputs/{output_id}/observations/{n}/dismiss")
def dismiss_observation(output_id: str, n: int, body: Dismiss, db: Session = Depends(get_db),
                        user: User = Depends(current_user)):
    """A reviewer sets one box of a photo aside ("not damage"): a Correction and an audit event. The machine output is
    never edited; the rules stop using the box (services/photos.kept)."""
    from app.services import photos as photo_svc

    o = db.get(AIOutput, output_id)
    if not o or o.output_type != "image_observation":
        raise HTTPException(404, "Photo output not found")
    if not can(user, STAGE_PERM.get(o.stage_key or "adjuster", "adjuster.review")):
        raise HTTPException(403, "Your role cannot review this item")
    if get_claim(db, o.claim_id).locked:
        raise HTTPException(423, "Claim is closed and locked")
    if not (body.reason or "").strip():
        raise HTTPException(400, "A reason is required to dismiss a box")
    if not 0 <= n < len((o.content or {}).get("observations") or []):
        raise HTTPException(404, "No such box on this photo")
    done = photo_svc.dismiss(db, o, n, body.reason.strip(), user)
    if done:
        from app.services import claims_check

        enqueue(db, "crosscheck", o.claim_id, message="Re-running rules after review")
        claims_check.queue(db, o.claim_id)  # claims-v2 (PHOTO_CHECK=v5): the statements that rested on the box again
        workflow.refresh(db, o.claim_id)
    db.commit()
    return {"dismissed": done, "observation": n}


@router.get("/claims/{claim_id}/photos")
def photos(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Each photo of the claim with its analysis. Per photo (photo-v5, 26 Nov 2026): group (damage, look, context; None
    when not analysed), area, verdict, severity, checks (one entry per step: step, model, answer, seconds), agreement,
    caption_mismatch (show the caption beside the verdict only when true) and the boxes a reviewer dismissed. photo-v3
    results get the same fields, derived (services/photos.derive)."""
    from app.services import photos as photo_svc

    docs = db.scalars(select(Document).where(Document.claim_id == claim_id).order_by(Document.uploaded_at)).all()
    outs = {o.document_id: o for o in db.scalars(select(AIOutput).where(
        AIOutput.claim_id == claim_id, AIOutput.output_type == "image_observation", AIOutput.review_status != "superseded"))}
    gone = photo_svc.dismissed(db, [o.id for o in outs.values()])
    by_id = {d.id: d for d in docs}
    res = []
    for d in docs:
        if d.effective_type != "photo" or d.kind != "image":  # a file of photos is listed through its photos
            continue
        o = outs.get(d.id)
        s = d.source or {}
        src = None
        if s.get("channel") == "figure":  # a photo printed on a page of another file of the claim
            p = by_id.get(s.get("parent_id"))
            cap, cap_lines, heading = photo_svc.shown_caption(db, s)  # a page heading is never shown as its caption
            src = {"parent_id": s.get("parent_id"), "parent_filename": p.filename if p else None, "page": s.get("page"),
                   "k": s.get("k"), "of": s.get("of"), "caption": cap, "caption_lines": cap_lines,
                   "heading_removed": heading, "bbox": s.get("bbox")}
        res.append({"document_id": d.id, "filename": d.filename, "status": d.status,
                    "image": f"/files/documents/{d.id}/pages/1", "thumb": f"/files/documents/{d.id}/thumb/1",
                    "source": src,
                    "meta": d.meta, "output_id": o.id if o else None, "analysis": o.content if o else None,
                    "confidence": o.confidence if o else None, "model": (o.model_metadata or {}).get("model") if o else None,
                    "needs_review": bool(o and o.needs_review and o.review_status == "unreviewed"),
                    "review_status": o.review_status if o else None,
                    **photo_svc.derive(o.content if o else None, o.model_metadata if o else None),
                    "dismissed": sorted(gone.get(o.id, set())) if o else []})
    return res


STAGE_TYPES = {"intake": ["other"], "initial_review": ["fnol"], "coverage": ["policy", "sov"], "adjuster": ["adjuster_report", "engineering_report"],
               "estimate": ["estimate"], "financials": ["invoice", "correspondence"], "settlement": [], "closure": []}
ROW_CAP = 500


@router.get("/claims/{claim_id}/stage/{key}")
def stage_view(claim_id: str, key: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Generic stage view: extracted fields and table rows per document, plus the stage's findings."""
    from app.api.documents import doc_view
    from app.vision.schemas import TABLES

    c = get_claim(db, claim_id)
    if key not in STAGE_TYPES:
        raise HTTPException(404, "Unknown stage")
    groups = []
    for dt in STAGE_TYPES[key]:
        for d in facts.docs_of(db, claim_id, dt):
            outs = db.scalars(select(AIOutput).where(AIOutput.document_id == d.id, AIOutput.output_type == "extraction",
                                                     AIOutput.review_status != "superseded")).all()
            corr = facts.corrections_for(db, [o.id for o in outs])
            users = {u.id: u for u in db.scalars(select(User))}
            order = [n for n, _ in FIELDS.get(dt, [])]
            outs = sorted(outs, key=lambda o: order.index(o.key) if o.key in order else 99)
            flds = [{"name": o.key, "label": _label(o.key), **facts.output_view(o, d, corr.get(o.id, []), users)} for o in outs]
            tname = TABLES.get(dt, (None,))[0]
            rows = [r for r in facts.rows(db, claim_id, dt, tname) if r["document_id"] == d.id] if tname else []
            groups.append({"document": doc_view(d), "doc_type": dt, "fields": flds, "table": tname, "rows": rows[:ROW_CAP],
                           "rows_total": len(rows)})  # a statement of values can list hundreds of locations
    stage = next(s for s in c.stages if s.key == key)
    fnd = db.scalars(select(Finding).where(Finding.claim_id == claim_id, Finding.stage_key == key).order_by(Finding.created_at)).all()
    return {"claim_id": claim_id, "stage": {"key": key, "status": stage.status, "note": stage.note,
                                            "completed_at": j(stage.completed_at)},
            "groups": groups, "findings": [finding_view(f) for f in fnd]}


@router.get("/claims/{claim_id}/insights")
def insights(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Contextual, cited insights (WRK-05; services/insights.py): one ranked card per stage and rule family, with its
    count, the money at stake (Decimal, summed on the server), a short headline, one evidence line, one next step and
    its sources. `top` marks the cards shown before "N more"; the badge counts cards."""
    return insights_svc.build(db, get_claim(db, claim_id))["cards"]


@router.get("/claims/{claim_id}/insights/summary")
def insights_summary(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The Bottom line over the cards (the fast model's, once written and checked; a template until then) and the
    review notes, each listed once."""
    c = get_claim(db, claim_id)
    b = insights_svc.build(db, c)
    bl = insights_svc.bottom_line(db, c, b)
    db.commit()  # a Bottom line asked of the model is a queued job
    return {"bottom_line": bl, "notes": b["notes"], "shown": b["shown"], "total_groups": b["total_groups"],
            "raw": b["raw"], "version": b["version"]}


@router.get("/claims/{claim_id}/review-queue")
def review_queue(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.execute(select(AIOutput.stage_key, AIOutput.output_type, func.count()).where(
        AIOutput.claim_id == claim_id, AIOutput.needs_review.is_(True), AIOutput.review_status == "unreviewed")
        .group_by(AIOutput.stage_key, AIOutput.output_type)).all()
    return [{"stage": s, "type": t, "count": n} for s, t, n in rows]
