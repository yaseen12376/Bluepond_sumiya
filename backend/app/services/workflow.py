"""Workflow state (PRD 4.1-4.3). Stage statuses are derived from documents, jobs, outputs and findings;
"completed" and "waived" are only set by a person. Claim status is derived, never taken from one stage."""
from __future__ import annotations

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.db import now
from app.models import OPEN_FINDING, PACKET, STAGES, AIOutput, Approval, Calculation, Claim, Document, Finding, Job, Payment, Stage
from app.stages import ACTIONS, GATES, LABELS, OPTIONAL_NOTE, REQUIRED_DOCS, STAGE_DOCS  # noqa: F401  (re-exported)
SETTLEMENT_NOTE = {None: "Prepare settlement calculation", "draft": "Draft calculation ready to submit",
                   "rejected": "Recommendation rejected: revise and recalculate",
                   "returned": "Information requested by the approver", "approved": "Approved"}


def ensure_stages(db: Session, claim: Claim) -> None:
    have = {s.key for s in claim.stages}
    for i, (key, _) in enumerate(STAGES, 1):
        if key not in have:
            claim.stages.append(Stage(key=key, seq=i, status="not_started"))


def refresh(db: Session, claim_id: str) -> None:
    claim = db.get(Claim, claim_id)
    if not claim:
        return
    ensure_stages(db, claim)
    # failed files stay in (they need review); repeats, retired parts and split files (their parts count instead) do not
    docs = [d for d in claim.documents if d.status not in ("duplicate", "retired") and d.effective_type != PACKET]
    jobs = db.scalars(select(Job).where(Job.claim_id == claim_id, Job.status.in_(("queued", "running")))).all()
    busy_docs = {j.document_id for j in jobs if j.document_id}
    pending = dict(db.execute(select(AIOutput.stage_key, func.count()).where(
        AIOutput.claim_id == claim_id, AIOutput.needs_review.is_(True), AIOutput.review_status == "unreviewed")
        .group_by(AIOutput.stage_key)).all())
    open_f = {}
    for f in db.scalars(select(Finding).where(Finding.claim_id == claim_id, Finding.status.in_(OPEN_FINDING))):
        open_f.setdefault(f.stage_key, []).append(f)
    st = {s.key: s for s in claim.stages}
    submitted = claim.status not in ("new",)
    for key, s in st.items():
        if s.status in ("completed", "waived"):
            continue
        new, note = s.status, None
        if key == "intake":
            if not docs:
                new, note = ("in_progress", "Add documents") if not submitted else ("blocked", "No documents")
            elif not submitted:
                new, note = "in_progress", f"{len(docs)} document(s) added, not submitted"
            elif any(d.id in busy_docs for d in docs):
                n = sum(d.id in busy_docs for d in docs)
                new, note = "in_progress", f"Processing {n} of {len(docs)} document(s)"
            elif pending.get("intake") or any(d.status == "failed" for d in docs):
                new, note = "needs_review", "Classification or processing needs review"
            else:
                new, note = "completed", None
                s.completed_at = s.completed_at or now()
        elif key in STAGE_DOCS:
            mine = [d for d in docs if d.effective_type in STAGE_DOCS[key]]
            unclassified = [d for d in docs if d.effective_type is None]
            n_issue = pending.get(key, 0) + len(open_f.get(key, []))
            have = {d.effective_type for d in mine}
            missing_req = [t for t in REQUIRED_DOCS.get(key, ()) if t not in have]
            intake_done = submitted and st["intake"].status == "completed"
            if not mine or missing_req:
                if unclassified and submitted:
                    new, note = "queued", "Waiting for document classification"
                elif key in OPTIONAL_NOTE and not mine:
                    new, note = ("in_progress", OPTIONAL_NOTE[key]) if intake_done else ("not_started", None)
                elif intake_done:
                    from app.vision.schemas import DOC_LABELS
                    new, note = "blocked", "Required document missing: " + ", ".join(DOC_LABELS.get(t, t) for t in missing_req)
                else:
                    new, note = "not_started", None
            elif any(d.id in busy_docs for d in mine):
                running = any(j.status == "running" and j.document_id in {d.id for d in mine} for j in jobs)
                new, note = ("in_progress" if running else "queued"), "Processing documents"
            elif any(f.severity == "blocker" for f in open_f.get(key, [])):
                new, note = "blocked", f"{n_issue} item(s) to resolve, including a blocker"
            elif n_issue:
                new, note = "needs_review", f"{n_issue} item(s) need review"
            else:
                new, note = "in_progress", "Ready for sign-off"
        elif key in GATES:
            # an optional module with no document yet (Supporting, SOL: OPTIONAL_NOTE) does not hold the gate
            missing = [g for g in GATES[key] if st[g].status not in ("completed", "waived")
                       and not (g in OPTIONAL_NOTE and st[g].note == OPTIONAL_NOTE[g])]
            if missing:
                new, note = "blocked", "Waiting for: " + ", ".join(LABELS[g] for g in missing)
            else:  # Settlement & Closure (PRD §14): recommendation -> approvals -> payment -> closure, one module
                calc = db.scalars(select(Calculation).where(Calculation.claim_id == claim_id, Calculation.status != "superseded")
                                  .order_by(Calculation.created_at.desc())).first()
                pays = db.scalars(select(Payment).where(Payment.claim_id == claim_id, Payment.kind == "settlement")).all()
                if calc and calc.status == "submitted":
                    pend = next((a for a in approvals_for(db, calc.id) if a.status == "pending"), None)
                    new, note = "needs_review", f"Awaiting {pend.label.lower()}" if pend else "Awaiting approval"
                elif not calc or calc.status != "approved":
                    new, note = "in_progress", SETTLEMENT_NOTE.get(calc.status if calc else None, "Prepare settlement calculation")
                elif any(p.status in ("confirmed", "verified") for p in pays):
                    new, note = "in_progress", "Payment confirmed: run closure checks"
                elif any(p.status in ("requested", "sent") for p in pays):
                    new, note = "in_progress", "Approved; payment processing (not paid until confirmed)"
                else:
                    new, note = "in_progress", "Approved: request the settlement payment"
        if new != s.status:
            if new in ("in_progress", "needs_review") and not s.started_at:
                s.started_at = now()
            s.status = new
        s.note = note
    claim.status = derive_claim_status(db, claim)


def derive_claim_status(db: Session, claim: Claim) -> str:
    if claim.status == "closed" or claim.locked:
        return "closed"
    if claim.status == "on_hold":
        return "on_hold"
    if claim.status == "new":
        return "new"
    pays = db.scalars(select(Payment).where(Payment.claim_id == claim.id, Payment.kind == "settlement")).all()
    if any(p.status in ("confirmed", "verified") for p in pays):
        return "settled"
    if any(p.status in ("requested", "sent") for p in pays):
        return "payment_processing"
    calc = db.scalars(select(Calculation).where(Calculation.claim_id == claim.id, Calculation.status != "superseded")
                      .order_by(Calculation.created_at.desc())).first()
    if calc and calc.status == "approved":
        return "approved"
    if calc and calc.status == "submitted":
        return "pending_approval"
    if db.scalars(select(Finding).where(Finding.claim_id == claim.id, or_(
            Finding.status == "under_review", and_(Finding.status == "open", Finding.code.like("INFO.%"))))).first():
        return "pending_information"
    intake = next((s for s in claim.stages if s.key == "intake"), None)
    if intake and intake.status != "completed":
        return "intake_processing"
    return "in_review"


def next_action(db: Session, claim: Claim) -> dict:
    for s in claim.stages:
        if s.status in ("completed", "waived"):
            continue
        if s.status == "blocked" and s.key in GATES:
            continue
        if s.status in ("queued", "in_progress") and s.note and s.note.startswith("Processing"):
            return {"stage": s.key, "label": f"Wait for {LABELS[s.key]} processing", "detail": s.note, "kind": "wait"}
        if s.status == "not_started":
            continue
        return {"stage": s.key, "label": ACTIONS[s.key], "detail": s.note, "kind": "act"}
    blocked = next((s for s in claim.stages if s.status == "blocked"), None)
    if blocked:
        return {"stage": blocked.key, "label": f"Unblock {LABELS[blocked.key]}", "detail": blocked.note, "kind": "blocked"}
    return {"stage": None, "label": "No action required", "detail": None, "kind": "done"}


def approvals_for(db: Session, calc_id: str) -> list[Approval]:
    return db.scalars(select(Approval).where(Approval.calculation_id == calc_id).order_by(Approval.level)).all()


def doc_counts(docs: list[Document]) -> dict:
    out: dict[str, int] = {}
    for d in docs:
        out[d.effective_type or "unclassified"] = out.get(d.effective_type or "unclassified", 0) + 1
    return out
