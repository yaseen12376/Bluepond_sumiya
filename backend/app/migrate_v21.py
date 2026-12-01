"""One-time, idempotent data migration to the PRD v2.1 model (29 Nov 2026), run by db.init_db at every start and
guarded by a schema_meta row. Back up data/app.db first (data/backup-2026-11-29-pre-v21/).

- Roles: 8 v1 roles -> Leadership / Adjuster (LEGACY_ROLE); administrator and auditor accounts become inactive.
- Stages: coverage merges into initial_review, financials becomes supporting, closure merges into settlement, and a
  Statement of Loss (sol) stage is added; stage_key on findings, AI outputs and decisions is re-keyed the same way.
  audit_events is append-only and keeps its v1 keys: readers map them through models.LEGACY_STAGE.
- Finding lifecycle: evidence_requested -> under_review, confirmed -> accepted (financial treatment "adjust", which
  is what a v1 confirmation meant), dismissed -> rejected."""
from __future__ import annotations

import logging
from decimal import Decimal

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db import now
from app.models import (
    LEGACY_FINDING_STATUS,
    LEGACY_ROLE,
    LEGACY_STAGE,
    STAGES,
    Claim,
    Finding,
    SchemaMeta,
    Stage,
    User,
)
from app.services import audit

log = logging.getLogger("migrate_v21")
KEY = "v21_roles_stages_findings"
DONE = ("completed", "waived")
# the demo accounts under the v2.1 roles (seed/seed.py USERS says the same): role, title, authority limit, active
V21_USERS = {
    "U-HANDLER": ("adjuster", "Intake Adjuster", "10000", True),
    "U-ADJUSTER": ("adjuster", "Field Adjuster", "25000", True),
    "U-EXAMINER": ("adjuster", "Senior Claims Adjuster", "25000", True),
    "U-FINANCE": ("adjuster", "Financial Adjuster", "150000", True),
    "U-MANAGER": ("leadership", "Claims Manager", "150000", True),
    "U-DIRECTOR": ("leadership", "Claims Director", "500000", True),
    "U-ADMIN": (None, "System Administrator (platform operations)", None, False),
    "U-AUDITOR": (None, "Internal Auditor", None, False),
}


def apply_user(u: User, role: str | None, title: str | None, limit: str | None, active: bool) -> dict:
    before = {"role": u.role, "title": u.title, "authority_limit": str(u.authority_limit) if u.authority_limit is not None else None,
              "active": u.active}
    if role:
        u.role = role
    if title:
        u.title = title
    u.authority_limit = Decimal(limit) if limit else (u.authority_limit if role else None)
    u.active = active
    return before


def migrate(db: Session) -> dict | None:
    if db.get(SchemaMeta, KEY):
        return None
    counts = {"users": 0, "claims": 0, "stage_rows": 0, "findings": 0, "outputs": 0, "decisions": 0, "statuses": 0}
    # 1. users
    for u in db.scalars(select(User)):
        if u.role == "super_admin":
            continue
        if u.id in V21_USERS:
            apply_user(u, *V21_USERS[u.id])
            counts["users"] += 1
        elif u.role in LEGACY_ROLE:
            new = LEGACY_ROLE[u.role]
            if new:
                u.role = new
            else:
                u.active = False
            counts["users"] += 1
    # 2. stage rows, claim by claim
    order = {k: i for i, (k, _) in enumerate(STAGES, 1)}
    for c in db.scalars(select(Claim)):
        rows = {s.key: s for s in c.stages}
        if not any(k in rows for k in LEGACY_STAGE) and "sol" in rows:
            continue
        counts["claims"] += 1
        ir, cov = rows.get("initial_review"), rows.get("coverage")
        if cov is not None:
            if ir is not None and ir.status in DONE and cov.status not in DONE:
                ir.status, ir.completed_at, ir.completed_by = "in_progress", None, None  # coverage was still open
                ir.note = "Policy & coverage checks merged into Initial Claim Review (PRD v2.1)"
            elif ir is not None and ir.status in DONE and cov.status == "waived":
                ir.status = "waived"
            c.stages.remove(cov)
            counts["stage_rows"] += 1
        fin = rows.get("financials")
        if fin is not None and "supporting" not in rows:
            fin.key = "supporting"
            counts["stage_rows"] += 1
        st, clo = rows.get("settlement"), rows.get("closure")
        if clo is not None:
            if st is not None:
                if clo.status == "completed":
                    st.status, st.completed_at, st.completed_by = "completed", clo.completed_at, clo.completed_by
                elif st.status == "completed":  # approved but not yet closed: Settlement & Closure is still open
                    st.status, st.completed_at, st.completed_by = "in_progress", None, None
            c.stages.remove(clo)
            counts["stage_rows"] += 1
        if "sol" not in rows:
            settled = c.locked or c.status in ("closed", "settled") or (st is not None and st.status == "completed")
            c.stages.append(Stage(key="sol", seq=order["sol"], status="waived" if settled else "not_started",
                                  note="Added with PRD v2.1 after this claim was settled" if settled else None))
            counts["stage_rows"] += 1
        db.flush()
        for s in c.stages:
            s.seq = order.get(s.key, s.seq)
    # 3. stage_key on findings, outputs, decisions (bulk; these rows are not append-only)
    for old, new in LEGACY_STAGE.items():
        for table, key in (("findings", "findings"), ("ai_outputs", "outputs"), ("decisions", "decisions")):
            r = db.execute(text(f"UPDATE {table} SET stage_key = :new WHERE stage_key = :old"), {"new": new, "old": old})
            counts[key] += r.rowcount or 0
    # 4. finding statuses
    for f in db.scalars(select(Finding).where(Finding.status.in_(tuple(LEGACY_FINDING_STATUS)))):
        old = f.status
        f.status = LEGACY_FINDING_STATUS[old]
        if old == "confirmed":
            f.disposition = {**(f.disposition or {}), "treatment": "adjust", "legacy_status": old}
        elif f.disposition:
            f.disposition = {**f.disposition, "legacy_status": old}
        counts["statuses"] += 1
    db.add(SchemaMeta(key=KEY, value="done", at=now()))
    audit.record(db, "system.migrated_v21", entity="schema", entity_id=KEY, after=counts,
                 reason="PRD v2.1: roles, stages and finding lifecycle", actor="System")
    db.commit()
    log.info("PRD v2.1 migration: %s", counts)
    return counts
