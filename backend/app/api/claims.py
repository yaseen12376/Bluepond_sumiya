from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.common import STATUS_LABELS, claim_card, exposure, get_claim, j
from app.db import get_db, new_id, now
from app.models import FINDING_STATUSES, LEGACY_FINDING_STATUS, OPEN_FINDING, STAGES, AIOutput, AuditEvent, Claim, Finding, Job, RuleCheck, User, stage_key
from app.services import audit, queues, removal, workflow
from app.services.auth import STAGE_PERM, can, current_user, require
from app.services.jobs import runner

router = APIRouter(prefix="/api", tags=["claims"])
from app.stages import LABELS  # noqa: E402


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), user: User = Depends(current_user)):
    claims = db.scalars(select(Claim).where(Claim.removed_at.is_(None)).order_by(Claim.updated_at.desc())).all()
    users = {u.id: u for u in db.scalars(select(User))}
    cards = [claim_card(db, c, users) for c in claims]
    open_ = [c for c in cards if c["status"] not in ("closed", "settled")]
    leak = db.scalar(select(func.count()).select_from(Finding).where(Finding.status.in_(OPEN_FINDING), Finding.category.in_(
        ("quantity", "price", "duplicate", "scope")), Finding.claim_id.in_(removal.live())))
    by_status: dict[str, int] = {}
    for c in cards:
        by_status[c["status_label"]] = by_status.get(c["status_label"], 0) + 1
    return {"as_of": j(now()), "kpis": {
        "open_claims": len(open_), "in_review": sum(c["status"] == "in_review" for c in cards),
        "pending_approval": sum(c["status"] == "pending_approval" for c in cards),
        "items_to_review": sum(c["items_to_review"] for c in open_),
        "open_exceptions": sum(c["open_exceptions"] for c in open_), "leakage_flags": leak,
        "reported_total": j(sum((Decimal(c["reported_amount"]) for c in open_ if c["reported_amount"]), Decimal("0")))},
        "by_status": by_status, "claims": cards}


@router.get("/claims")
def list_claims(q: str | None = None, status: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    s = select(Claim).where(Claim.removed_at.is_(None)).order_by(Claim.updated_at.desc())
    if q:
        like = f"%{q}%"
        s = s.where(or_(Claim.id.ilike(like), Claim.insured_name.ilike(like), Claim.policy_number.ilike(like),
                        Claim.property_address.ilike(like)))
    if status:
        s = s.where(Claim.status == status)
    users = {u.id: u for u in db.scalars(select(User))}
    return [claim_card(db, c, users) for c in db.scalars(s)]


@router.get("/claims/removed")
def removed_claims(db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Removed claims, most recently removed first, for the Removed list in Claims (declared before /claims/{id})."""
    users = {u.id: u for u in db.scalars(select(User))}
    out = []
    for c in db.scalars(select(Claim).where(Claim.removed_at.is_not(None)).order_by(Claim.removed_at.desc())):
        by = users.get(c.removed_by)
        out.append({**claim_card(db, c, users), "removed_at": j(c.removed_at), "removed_reason": c.removed_reason,
                    "removed_by": by.name if by else ("System" if c.removed_by is None else None)})
    return out


class RemoveIn(BaseModel):
    reason: str | None = None


@router.post("/claims/{claim_id}/remove")
def remove_claim(claim_id: str, body: RemoveIn, db: Session = Depends(get_db), user: User = Depends(require("claim.remove"))):
    """Take the claim off every list and hold its steps. Nothing is deleted; Restore undoes it."""
    res = removal.remove(db, get_claim(db, claim_id), user, body.reason)
    db.commit()
    return res


@router.post("/claims/{claim_id}/restore")
def restore_claim(claim_id: str, body: RemoveIn, db: Session = Depends(get_db), user: User = Depends(require("claim.remove"))):
    c = db.get(Claim, claim_id)
    if not c:
        raise HTTPException(404, f"Claim {claim_id} not found")
    res = removal.restore(db, c, user, body.reason)
    workflow.refresh(db, claim_id)
    db.commit()
    runner.wake()
    return res


class PurgeIn(BaseModel):
    confirm: str  # the claim number typed again
    reason: str | None = None


@router.post("/claims/{claim_id}/purge")
def purge_claim(claim_id: str, body: PurgeIn, db: Session = Depends(get_db), user: User = Depends(require("claim.purge"))):
    """Delete the claim permanently (the testing super admin only): its rows and files go, the audit trail stays and the
    number is not reused. Live and removed claims alike; the claim number must be typed again."""
    c = db.get(Claim, claim_id)
    if not c:
        raise HTTPException(404, f"Claim {claim_id} not found")
    if (body.confirm or "").strip().upper() != c.id.upper():
        raise HTTPException(400, f"Type the claim number {c.id} to confirm")
    res = removal.purge(db, c, user, body.reason)
    db.commit()
    files = res.pop("files")
    res["files_removed"] = removal.drop_files(files)
    return res


class ClaimIn(BaseModel):
    id: str | None = None
    policy_number: str | None = None
    carrier: str | None = None
    insured_name: str | None = None
    property_address: str | None = None
    property_type: str | None = None
    loss_date: date | None = None
    reported_date: date | None = None
    loss_type: str | None = None
    cause_of_loss: str | None = None
    description: str | None = None
    reported_amount: Decimal | None = None
    contact: dict | None = None
    priority: str = "normal"
    business_segment: Literal["SMB", "MMB"] | None = None  # picked by a person (7 Dec 2026)
    # Create New Claim read the dropped files first (services/prefill.py): {token, fields: {form field: {filled,
    # opened, confirmed}}}. The staged files are filed and the readings stored; it is never a claim column.
    prefill: dict | None = None


EDITABLE = set(ClaimIn.model_fields) - {"id", "prefill"}


def _had_trail(db: Session, cid: str) -> bool:
    """True when the audit trail has rows for this claim number (a claim deleted permanently keeps them)."""
    return db.scalar(select(AuditEvent.id).where(AuditEvent.claim_id == cid).limit(1)) is not None


@router.post("/claims")
def create_claim(body: ClaimIn, db: Session = Depends(get_db), user: User = Depends(require("claim.create"))):
    cid = (body.id or "").strip().upper()
    if not cid:
        n = db.scalar(select(func.count()).select_from(Claim)) or 0
        cid = f"CLM-{90001 + n}"
        while db.get(Claim, cid) or _had_trail(db, cid):  # a deleted claim's number stays with its audit trail
            n += 1
            cid = f"CLM-{90001 + n}"
    if (old := db.get(Claim, cid)) is not None:
        raise HTTPException(409, f"Claim {cid} was removed. Restore it from the Removed list in Claims, or use another number."
                            if old.removed_at else f"Claim {cid} already exists")
    if _had_trail(db, cid):
        raise HTTPException(409, f"Claim {cid} was deleted permanently and its audit trail keeps the number. Use another number.")
    data = body.model_dump(exclude={"id", "prefill"})
    c = Claim(id=cid, status="new", assigned_to=user.id, created_by=user.id, **data)
    db.add(c)
    workflow.ensure_stages(db, c)
    audit.record(db, "claim.created", user=user, claim_id=cid, entity="claim", entity_id=cid, after=j(data))
    filed = None
    if body.prefill:  # the documents read on the form are filed now, with their readings and the person's edits
        from app.modules.intake import prefill as prefill_svc

        filed = prefill_svc.file_claim(db, c, body.prefill, data, user)
    workflow.refresh(db, cid)
    db.commit()
    if filed is not None and "missing" not in filed:
        prefill_svc.finish(str(body.prefill.get("token")))
    return {"id": cid, **({"prefill": filed} if filed is not None else {})}


@router.get("/claims/{claim_id}")
def get_claim_detail(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = get_claim(db, claim_id)
    users = {u.id: u for u in db.scalars(select(User))}
    card = claim_card(db, c, users)
    counts = workflow.stage_counts(db, claim_id)  # the same count the stage status, the page and the bar use
    readings = workflow.readings_to_check(db, claim_id)  # the readings part of open_items, by document
    checks = check_counts(db, claim_id)  # the rules' own outcomes, passed ones included: the stage header's "verified"
    none = workflow.StageCount()
    stages = [{"key": s.key, "seq": s.seq, "label": LABELS[s.key], "status": s.status, "note": s.note,
               "started_at": j(s.started_at), "completed_at": j(s.completed_at),
               "completed_by": users[s.completed_by].name if s.completed_by in users else None,
               "open_items": counts.get(s.key, none).open, "decided_items": counts.get(s.key, none).decided,
               "total_items": counts.get(s.key, none).total, "readings": readings.get(s.key, []),
               "checks": checks.get(s.key, {}),
               "blocker": counts.get(s.key, none).blocker or s.status == "blocked",
               "can_act": can(user, STAGE_PERM[s.key])} for s in c.stages]
    activity = db.scalars(select(AuditEvent).where(AuditEvent.claim_id == claim_id).order_by(AuditEvent.id.desc()).limit(40)).all()
    return {**card, "property_type": c.property_type, "cause_of_loss": c.cause_of_loss, "description": c.description,
            "contact": c.contact, "status_reason": c.status_reason, "locked": c.locked, "stages": stages,
            "audit_status": queues.audit_status(c, counts, bool(queues.failures(db, {c.id}).get(c.id))),
            "next_action": workflow.next_action(db, c), "exposure": exposure(db, c), "as_of": j(now()),
            "activity": [audit_view(a) for a in activity]}


def check_counts(db: Session, claim_id: str) -> dict[str, dict[str, int]]:
    """Per stage, the rules' checks by outcome ({"pass": 7, "flag": 1, "na": 1}) from the last rules run."""
    out: dict[str, dict[str, int]] = {}
    for key, outcome, n in db.execute(select(RuleCheck.stage_key, RuleCheck.outcome, func.count())
                                      .where(RuleCheck.claim_id == claim_id).group_by(RuleCheck.stage_key, RuleCheck.outcome)):
        out.setdefault(key, {})[outcome] = n
    return out


def _check_view(r: RuleCheck) -> dict:
    return {"check_id": r.check_id, "label": r.label, "value": r.value, "reference": r.reference, "reason": r.reason,
            "source_refs": r.source_refs or [], "rule_version": r.rule_version}


@router.get("/claims/{claim_id}/checks")
def stage_checks(claim_id: str, stage: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The checks a stage passed, could not run, or found not applicable (claim pages, 5 Dec 2026): the folded
    "verified checks" under a stage's flagged findings. Flagged checks are not listed here: their findings are the
    stage's review list, decided there. Read only, from the last rules run."""
    get_claim(db, claim_id)
    key = stage_key(stage)
    if key not in dict(STAGES):
        raise HTTPException(404, f"No stage {stage}")
    rows = db.scalars(select(RuleCheck).where(RuleCheck.claim_id == claim_id, RuleCheck.stage_key == key)
                      .order_by(RuleCheck.seq, RuleCheck.id)).all()
    counts: dict[str, int] = {}
    for r in rows:
        counts[r.outcome] = counts.get(r.outcome, 0) + 1
    return {"stage": key, "counts": counts,
            "passed": [_check_view(r) for r in rows if r.outcome == "pass"],
            "unable": [_check_view(r) for r in rows if r.outcome == "unable"],
            "not_applicable": [_check_view(r) for r in rows if r.outcome == "na"],
            "evaluated_at": j(max(r.evaluated_at for r in rows)) if rows else None}


def audit_view(a: AuditEvent) -> dict:
    return {"id": a.id, "at": j(a.at), "actor": a.actor_name, "role": a.actor_role, "action": a.action, "entity": a.entity,
            "entity_id": a.entity_id, "before": a.before, "after": a.after, "reason": a.reason}


@router.post("/claims/{claim_id}/submit")
def submit_intake(claim_id: str, db: Session = Depends(get_db), user: User = Depends(require("document.upload"))):
    c = get_claim(db, claim_id)
    if not c.documents:
        raise HTTPException(400, "Add at least one document before submitting")
    if c.status == "new":
        c.status = "intake_processing"
        audit.record(db, "claim.intake_submitted", user=user, claim_id=claim_id, entity="claim", entity_id=claim_id,
                     after={"documents": len(c.documents)})
    workflow.refresh(db, claim_id)
    db.commit()
    return {"status": c.status}


class ClaimPatch(BaseModel):
    changes: dict
    reason: str


@router.patch("/claims/{claim_id}")
def patch_claim(claim_id: str, body: ClaimPatch, db: Session = Depends(get_db), user: User = Depends(require("intake.review"))):
    c = get_claim(db, claim_id)
    if c.locked:
        raise HTTPException(423, "Claim is closed and locked")
    bad = set(body.changes) - EDITABLE
    if bad:
        raise HTTPException(400, f"Not editable: {', '.join(bad)}")
    try:  # a value of the wrong kind is the caller's mistake (422), not a server error
        parsed = ClaimIn(**{k: v for k, v in body.changes.items()}).model_dump(include=set(body.changes))
    except ValidationError as e:
        raise HTTPException(422, "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())) from None
    before = {k: j(getattr(c, k)) for k in parsed}
    for k, v in parsed.items():
        setattr(c, k, v)
    audit.record(db, "claim.updated", user=user, claim_id=claim_id, entity="claim", entity_id=claim_id, before=before,
                 after=j(parsed), reason=body.reason)
    db.commit()
    return {"ok": True}


class StageAction(BaseModel):
    reason: str | None = None
    override: bool = False


@router.post("/claims/{claim_id}/stages/{key}/complete")
def complete_stage(claim_id: str, key: str, body: StageAction, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = get_claim(db, claim_id)
    key = stage_key(key)
    if key not in LABELS:
        raise HTTPException(404, "Unknown stage")
    if not can(user, STAGE_PERM[key]):
        raise HTTPException(403, "Your role cannot sign off this stage")
    if c.locked:
        raise HTTPException(423, "Claim is closed and locked")
    if key == "settlement":
        raise HTTPException(409, "Settlement & Closure completes when the claim is closed from its closure checklist")
    s = next(s for s in c.stages if s.key == key)
    blockers = db.scalars(select(Finding).where(Finding.claim_id == claim_id, Finding.stage_key == key, Finding.status.in_(OPEN_FINDING),
                                                Finding.severity == "blocker")).all()
    pending = db.scalar(select(func.count()).select_from(AIOutput).where(
        AIOutput.claim_id == claim_id, AIOutput.stage_key == key, AIOutput.needs_review.is_(True), AIOutput.review_status == "unreviewed"))
    busy = db.scalar(select(func.count()).select_from(Job).where(Job.claim_id == claim_id, Job.status.in_(("queued", "running"))))
    problems = ([f"{len(blockers)} blocking issue(s) open"] if blockers else []) + ([f"{pending} AI item(s) not reviewed"] if pending else [])
    if s.status == "blocked" and not blockers:
        problems.append(s.note or "Stage is blocked")
    if busy and key != "intake":
        problems.append("Documents are still processing")
    if problems and not body.override:
        raise HTTPException(409, {"message": "Stage cannot be completed yet", "problems": problems})
    if problems and (not body.reason or len(body.reason.strip()) < 5):
        raise HTTPException(400, "An override needs a reason")
    s.status, s.completed_at, s.completed_by = ("waived" if problems else "completed"), now(), user.id
    s.note = f"Override: {body.reason}" if problems else None
    audit.record(db, "stage.override_completed" if problems else "stage.completed", user=user, claim_id=claim_id,
                 entity="stage", entity_id=key, after={"status": s.status, "problems": problems}, reason=body.reason)
    workflow.refresh(db, claim_id)
    db.commit()
    return {"status": s.status}


@router.post("/claims/{claim_id}/stages/{key}/reopen")
def reopen_stage(claim_id: str, key: str, body: StageAction, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = get_claim(db, claim_id)
    key = stage_key(key)  # a v1 link still says coverage / financials / closure
    if not can(user, STAGE_PERM.get(key, "admin.manage")) or c.locked:
        raise HTTPException(403, "Not allowed")
    s = next((s for s in c.stages if s.key == key), None)
    if s is None:
        raise HTTPException(404, "Unknown stage")
    before = s.status
    s.status, s.completed_at, s.completed_by = "in_progress", None, None
    audit.record(db, "stage.reopened", user=user, claim_id=claim_id, entity="stage", entity_id=key,
                 before={"status": before}, after={"status": "in_progress"}, reason=body.reason)
    workflow.refresh(db, claim_id)
    db.commit()
    return {"status": s.status}


@router.get("/claims/{claim_id}/jobs")
def claim_jobs(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    jobs = db.scalars(select(Job).where(Job.claim_id == claim_id).order_by(Job.id)).all()
    # lane: what a queued step waits for (cpu or gpu), so the claim's banner can say which one is busy
    return [{"id": x.id, "kind": x.kind, "lane": x.lane, "document_id": x.document_id, "model": x.model, "status": x.status,
             "message": x.message, "attempts": x.attempts, "created_at": j(x.created_at), "started_at": j(x.started_at),
             "finished_at": j(x.finished_at)} for x in jobs]


@router.get("/claims/{claim_id}/eta")
def claim_eta(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """About how long the claim's queued and running steps take, from measured seconds per page (services/jobs.eta)."""
    from app.services import jobs as jobsvc

    return jobsvc.eta(db, claim_id)


@router.get("/claims/{claim_id}/activity")
def activity(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return [audit_view(a) for a in db.scalars(select(AuditEvent).where(AuditEvent.claim_id == claim_id).order_by(AuditEvent.id.desc()))]


def finding_view(f: Finding) -> dict:
    return {"id": f.id, "stage": f.stage_key, "code": f.code, "category": f.category, "severity": f.severity, "title": f.title,
            "detail": f.detail, "amount": j(f.amount), "refs": f.source_refs or [], "data": f.data, "origin": f.origin,
            "rule_version": f.rule_version, "status": f.status, "disposition": f.disposition, "created_at": j(f.created_at)}


@router.get("/claims/{claim_id}/findings")
def findings(claim_id: str, stage: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    q = select(Finding).where(Finding.claim_id == claim_id)
    if stage:
        q = q.where(Finding.stage_key == stage)
    return [finding_view(f) for f in db.scalars(q.order_by(Finding.created_at))]


def c_locked(db: Session, claim_id: str) -> bool:
    c = db.get(Claim, claim_id)
    return bool(c and c.locked)


class Disposition(BaseModel):
    """PRD v2.1 §15.2: accept | reject | resolve | waive | request information (under_review) | unable_to_verify |
    not_applicable | reopen (open). v1 names (confirmed, dismissed, evidence_requested) are still accepted.
    An accept needs no reason (calm review, 1 Dec 2026: accept in one click, with Undo); every other decision keeps one,
    and so does an accept that deducts an amount other than the flagged one."""
    status: str
    reason: str = ""
    amount: Decimal | None = None
    treatment: str | None = None  # "adjust": an accepted leakage finding becomes a settlement adjustment (§15.3)
    # an Undo names the status it reverses: when someone changed the finding since, it stays as they left it (409)
    expect: str | None = None


def _needs_reason(status: str, reason: str) -> None:
    if len(reason) < 3 and status != "accepted":
        raise HTTPException(400, "A reason is required")


def _decide(db: Session, f: Finding, user: User, status: str, reason: str, *, asked: str | None = None,
            amount: Decimal | None = None, treatment: str | None = None, group: str | None = None) -> None:
    """One finding's decision and its audit row. A decision with no reason stores none (never an empty quote)."""
    before = {"status": f.status, "disposition": f.disposition}
    f.status = status
    f.disposition = None if status == "open" else {"by": user.name, "user_id": user.id, "role": user.role, "at": now().isoformat(),
                                                  "reason": reason or None, "amount": j(amount), "treatment": treatment,
                                                  **({"legacy_status": asked} if asked and asked != status else {})}
    audit.record(db, "finding.dispositioned", user=user, claim_id=f.claim_id, entity="finding", entity_id=f.id, before=before,
                 after={"status": f.status, "amount": j(amount), "treatment": treatment}, reason=reason or None,
                 stage_key=f.stage_key, finding_id=f.id, rule_version=f.rule_version, correlation_id=group)


@router.post("/findings/{finding_id}/disposition")
def disposition(finding_id: str, body: Disposition, db: Session = Depends(get_db), user: User = Depends(current_user)):
    f = db.get(Finding, finding_id)
    if not f:
        raise HTTPException(404, "Finding not found")
    if not can(user, STAGE_PERM.get(f.stage_key, "admin.manage")):
        raise HTTPException(403, "Your role cannot disposition this item")
    if c_locked(db, f.claim_id):
        raise HTTPException(423, "Claim is closed and locked")
    status = LEGACY_FINDING_STATUS.get(body.status, body.status)
    if status not in FINDING_STATUSES:
        raise HTTPException(400, "Bad status")
    if body.expect is not None and f.status != LEGACY_FINDING_STATUS.get(body.expect, body.expect):
        raise HTTPException(409, "Someone changed this item since, so it stays as they left it")
    reason = body.reason.strip()
    _needs_reason(status, reason)
    if body.treatment not in (None, "", "adjust", "none"):
        raise HTTPException(400, "Unknown financial treatment")
    # a v1 "confirmed" meant "accept and deduct" (the migration reads it the same way), so a legacy caller keeps it
    wants = body.treatment if body.treatment is not None else ("adjust" if body.status == "confirmed" else None)
    treatment = "adjust" if status == "accepted" and wants == "adjust" else None
    if treatment and f.code.startswith("ROOM."):  # rooms-v1: the flag's amount is at stake, not a saving (2 Dec 2026)
        if body.amount is None:
            raise HTTPException(400, "Type the amount to deduct: a room flag's amount is what is at stake, not a saving")
        if len(reason) < 3:
            raise HTTPException(400, "Say how you worked out the amount to deduct")
    elif treatment and body.amount is not None and f.amount is not None and body.amount != f.amount and len(reason) < 3:
        raise HTTPException(400, "Say why the amount differs from the flagged amount")
    _decide(db, f, user, status, reason, asked=body.status, amount=body.amount, treatment=treatment)
    workflow.refresh(db, f.claim_id)
    db.commit()
    return finding_view(f)


class GroupDisposition(BaseModel):
    """Calm review (1 Dec 2026): one decision for a group of findings that share a reason ("Accept all", "Reject all"),
    and that group's Undo (the ids back to "open", or to "under_review"). v2.1 names only. An accept here never deducts:
    "Accept and deduct" stays a decision on one finding, with its amount."""
    ids: list[str]
    status: str
    reason: str = ""
    # the group's Undo names the status it reverses: a finding someone changed since is skipped ("Changed since")
    expect: str | None = None


GROUP_MAX = 500


@router.post("/claims/{claim_id}/findings/disposition")
def group_disposition(claim_id: str, body: GroupDisposition, db: Session = Depends(get_db),
                      user: User = Depends(current_user)):
    """Each finding gets its own decision and audit row; the rows share one group id (GRP-..., the audit correlation id),
    which the response returns with each finding's status before, for the Undo. A finding that is
    not on this claim, that the person's role cannot decide, or that someone decided in the meantime is skipped and
    reported back, never overwritten."""
    c = get_claim(db, claim_id)
    if c.locked:
        raise HTTPException(423, "Claim is closed and locked")
    if body.status not in FINDING_STATUSES:
        raise HTTPException(400, "Bad status")
    reason = body.reason.strip()
    _needs_reason(body.status, reason)
    ids = list(dict.fromkeys(body.ids))
    if not 0 < len(ids) <= GROUP_MAX:
        raise HTTPException(400, f"List 1 to {GROUP_MAX} items")
    found = {f.id: f for f in db.scalars(select(Finding).where(Finding.claim_id == claim_id, Finding.id.in_(ids)))}
    reopen = body.status in OPEN_FINDING
    group = new_id("GRP")  # ties the group's audit rows together
    done: list[Finding] = []
    before: dict[str, str] = {}
    skipped: list[dict] = []
    for fid in ids:
        f = found.get(fid)
        if f is None:
            why = "Not on this claim"
        elif not can(user, STAGE_PERM.get(f.stage_key, "admin.manage")):
            why = "Your role cannot decide this item"
        elif body.expect is not None and f.status != body.expect:
            why = "Changed since"
        elif not reopen and f.status not in OPEN_FINDING:
            why = "Already decided"
        elif f.status == body.status:
            why = "Already open" if body.status == "open" else "Already waiting for information"
        else:
            before[fid] = f.status
            _decide(db, f, user, body.status, reason, group=group)
            done.append(f)
            continue
        skipped.append({"id": fid, "why": why})
    if not done:
        if all(s["why"] == "Your role cannot decide this item" for s in skipped):
            raise HTTPException(403, "Your role cannot decide these items")
        raise HTTPException(409, "None of these items can take this decision now")
    workflow.refresh(db, claim_id)
    db.commit()
    return {"group": group, "done": [finding_view(f) for f in done], "before": before, "skipped": skipped}


@router.get("/meta/statuses")
def statuses():
    return {"claim": STATUS_LABELS, "stages": LABELS}
