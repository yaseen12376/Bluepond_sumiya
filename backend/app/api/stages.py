"""Build #2 screens: Adjuster Findings Review (PRD 5.6) and Policy & Coverage Review (PRD 5.5), plus reviewer
decisions. Rule proposals are computed on read; human decisions live in `decisions` (superseded, never edited)
and every decision writes an audit event with the proposal it was made against."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.claims import finding_view
from app.api.common import get_claim, j
from app.api.documents import doc_view
from app.db import get_db
from app.models import Decision, Finding, User, stage_key
from app.services import audit, facts, workflow
from app.services.auth import STAGE_PERM, can, current_user, role_label
from app.services.jobs import enqueue, runner
from app.services.rules import adjuster as adj_rules
from app.services.rules import coverage as cov_rules
from app.vision.schemas import FIELDS

router = APIRouter(prefix="/api", tags=["stages"])
HINTS = {n: d for t in FIELDS.values() for n, d in t}
DECISIONS = {"initial_review": {"covered", "not_covered", "needs_review", "not_applicable"},
             "adjuster": {"confirmed", "rejected", "needs_evidence"}}
NEEDS_REASON = {"initial_review": DECISIONS["initial_review"], "adjuster": {"rejected", "needs_evidence"}}


def _fields(fs: dict) -> list[dict]:
    return [{"name": k, "label": k.replace("_", " ").capitalize(), "hint": HINTS.get(k), **v} for k, v in fs.items()]


def _recheck(db: Session, claim_id: str) -> None:
    """Estimate scope checks read coverage decisions: queue a rule pass so their findings follow the decision. The stage
    status follows at once, since an undecided inventory item counts as open (calm review, 2 Dec 2026)."""
    workflow.refresh(db, claim_id)
    enqueue(db, "crosscheck", claim_id, message="Re-running rules after a decision")


def decision_view(d: Decision, users: dict[str, User]) -> dict:
    u = users.get(d.user_id)
    return {"id": d.id, "subject": d.subject, "decision": d.decision, "rationale": d.rationale, "refs": d.source_refs or [],
            "by": u.name if u else d.user_id, "role": role_label(u.role) if u else None, "at": j(d.created_at)}


def decisions_for(db: Session, claim_id: str, stage: str) -> dict[str, dict]:
    users = {u.id: u for u in db.scalars(select(User))}
    rows = db.scalars(select(Decision).where(Decision.claim_id == claim_id, Decision.stage_key == stage,
                                             Decision.superseded.is_(False)).order_by(Decision.id)).all()
    return {d.subject: decision_view(d, users) for d in rows}


def _stage(c, key: str) -> dict:
    s = next(s for s in c.stages if s.key == key)
    return {"key": key, "status": s.status, "note": s.note, "completed_at": j(s.completed_at)}


def _findings(db: Session, claim_id: str, stage: str) -> list[dict]:
    return [finding_view(f) for f in db.scalars(select(Finding).where(Finding.claim_id == claim_id, Finding.stage_key == stage)
                                                .order_by(Finding.created_at))]


@router.get("/claims/{claim_id}/adjuster")
def adjuster_review(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = get_claim(db, claim_id)
    b = adj_rules.build(db, c)
    dec = decisions_for(db, claim_id, "adjuster")
    for i in b["inventory"]:
        i["decision"] = dec.get(i["subject"])
    return {"claim_id": claim_id, "stage": _stage(c, "adjuster"), "can_review": can(user, "adjuster.review"),
            "report": doc_view(b["report"]) if b["report"] else None, "fields": _fields(b["fields"]),
            "inventory": b["inventory"], "comparison": b["comparison"], "reserve": b["reserve"], "gaps": b["gaps"],
            "photos": b["photos"], "findings": _findings(db, claim_id, "adjuster"), "rule_version": b["rule_version"]}


@router.get("/claims/{claim_id}/coverage")
def coverage_review(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = get_claim(db, claim_id)
    b = cov_rules.build(db, c)
    dec = decisions_for(db, claim_id, "initial_review")
    for i in b["items"]:
        i["decision"] = dec.get(i["subject"])
    policy_doc = next(iter(facts.docs_of(db, claim_id, "policy")), None)
    return {"claim_id": claim_id, "stage": _stage(c, "initial_review"), "can_decide": can(user, "coverage.review"),
            "policy_document": doc_view(policy_doc) if policy_doc else None, "fields": _fields(b["policy"]),
            "term": b["term"], "cause": b["cause"], "items": b["items"], "clauses": b["clauses"], "counts": b["counts"],
            "decided": sum(1 for i in b["items"] if i["decision"]), "findings": _findings(db, claim_id, "initial_review"),
            "rule_version": b["rule_version"]}


class DecisionIn(BaseModel):
    stage: str
    subject: str
    decision: str  # a value from DECISIONS[stage], or "clear" to withdraw the current decision
    rationale: str | None = None


class AcceptIn(BaseModel):
    subjects: list[str]  # the items the reviewer saw in the confirmation list
    rationale: str


SETTLED_PROPOSAL = ("covered", "not_covered", "not_applicable")  # "needs review" is left for a person to decide


@router.post("/claims/{claim_id}/decisions")
def record_decision(claim_id: str, body: DecisionIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = get_claim(db, claim_id)
    body.stage = stage_key(body.stage)  # a v1 client still says "coverage"
    if body.stage not in DECISIONS:
        raise HTTPException(400, "Decisions are recorded for the coverage and adjuster stages")
    if not can(user, STAGE_PERM[body.stage]):
        raise HTTPException(403, f"Your role ({role_label(user.role)}) cannot decide {body.stage} items")
    if c.locked:
        raise HTTPException(423, "Claim is closed and locked")
    if body.decision != "clear" and body.decision not in DECISIONS[body.stage]:
        raise HTTPException(400, f"Unknown decision '{body.decision}'")
    reason = (body.rationale or "").strip()
    if body.decision in NEEDS_REASON[body.stage] and not reason:
        raise HTTPException(400, "A rationale is required for this decision")
    if body.stage == "initial_review":
        item = next((i for i in cov_rules.build(db, c)["items"] if i["subject"] == body.subject), None)
        proposal = item and {"status": item["proposal"]["status"], "rationale": item["proposal"]["rationale"], "rule": item["proposal"]["rule"]}
        refs = item and item["proposal"]["refs"]
    else:
        item = next((i for i in adj_rules.build(db, c)["inventory"] if i["subject"] == body.subject), None)
        proposal, refs = None, item and item.get("refs")
    if item is None:
        raise HTTPException(404, "Unknown item for this stage")
    prev = db.scalars(select(Decision).where(Decision.claim_id == claim_id, Decision.stage_key == body.stage,
                                             Decision.subject == body.subject, Decision.superseded.is_(False))).all()
    for p in prev:
        p.superseded = True
    before = {"decision": prev[-1].decision, "rationale": prev[-1].rationale, "by": prev[-1].user_id} if prev else None
    if body.decision == "clear":
        if not prev:
            raise HTTPException(400, "Nothing to withdraw")
        audit.record(db, "decision.withdrawn", user=user, claim_id=claim_id, entity="decision", entity_id=f"{body.stage}:{body.subject}",
                     before=before, after={"proposal": proposal}, reason=reason or None)
        _recheck(db, claim_id)
        db.commit()
        runner.wake("cpu")
        return {"subject": body.subject, "decision": None}
    d = Decision(claim_id=claim_id, stage_key=body.stage, subject=body.subject, decision=body.decision, rationale=reason or None,
                 source_refs=refs or [], user_id=user.id)
    db.add(d)
    audit.record(db, "decision.recorded", user=user, claim_id=claim_id, entity="decision", entity_id=f"{body.stage}:{body.subject}",
                 before=before, after={"decision": body.decision, "proposal": proposal}, reason=reason or None)
    _recheck(db, claim_id)
    db.commit()
    runner.wake("cpu")
    return {"subject": body.subject, "decision": decision_view(d, {user.id: user})}


@router.post("/claims/{claim_id}/decisions/accept-proposals")
def accept_proposals(claim_id: str, body: AcceptIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Accept the rule proposal for several undecided coverage items at once. The reviewer confirms the listed items with
    one rationale; each still gets its own decision row and audit event. Items the rules left as "needs review", or that
    someone decided in the meantime, are skipped and reported back."""
    c = get_claim(db, claim_id)
    if not can(user, STAGE_PERM["initial_review"]):
        raise HTTPException(403, f"Your role ({role_label(user.role)}) cannot decide coverage items")
    if c.locked:
        raise HTTPException(423, "Claim is closed and locked")
    reason = body.rationale.strip()
    if len(reason) < 3:
        raise HTTPException(400, "A rationale is required for this decision")
    decided = set(db.scalars(select(Decision.subject).where(Decision.claim_id == claim_id, Decision.stage_key == "initial_review",
                                                            Decision.superseded.is_(False))))
    want = set(body.subjects)
    items = [i for i in cov_rules.build(db, c)["items"]
             if i["subject"] in want and i["subject"] not in decided and i["proposal"]["status"] in SETTLED_PROPOSAL]
    if not items:
        raise HTTPException(409, "None of these items has an undecided proposal to accept")
    for i in items:
        p = i["proposal"]
        db.add(Decision(claim_id=claim_id, stage_key="initial_review", subject=i["subject"], decision=p["status"], rationale=reason,
                        source_refs=p["refs"] or [], user_id=user.id))
        audit.record(db, "decision.recorded", user=user, claim_id=claim_id, entity="decision", entity_id=f"coverage:{i['subject']}",
                     after={"decision": p["status"], "accepted_proposal": True,
                            "proposal": {"status": p["status"], "rationale": p["rationale"], "rule": p["rule"]}}, reason=reason)
    _recheck(db, claim_id)
    db.commit()
    runner.wake("cpu")
    done = [i["subject"] for i in items]
    return {"accepted": done, "skipped": sorted(want - set(done))}
