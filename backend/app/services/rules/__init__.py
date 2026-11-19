"""Deterministic rule catalogue (ruleset RS-DEMO-1). Rules turn facts into reviewable findings; they never
change claim data. Re-running is idempotent: findings have stable ids, dispositions are preserved, and
open findings whose condition disappeared are resolved by the system."""
from __future__ import annotations

import hashlib

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import now
from app.models import OPEN_FINDING, Finding


def finding_id(claim_id: str, code: str, key: str = "") -> str:
    """Stable id of the finding a rule raises for (claim, code, key); screens use it to join flags to dispositions."""
    return "FND-" + hashlib.sha1(f"{claim_id}:{code}:{key}".encode()).hexdigest()[:12].upper()


class FindingSink:
    def __init__(self, db: Session, claim_id: str):
        self.db, self.claim_id, self.seen = db, claim_id, set()

    def add(self, stage: str, code: str, title: str, *, severity: str = "medium", category: str | None = None,
            detail: str | None = None, refs: list | None = None, data: dict | None = None, amount=None, key: str = "",
            origin: str = "rule") -> Finding:
        fid = finding_id(self.claim_id, code, key)
        self.seen.add(fid)
        f = self.db.get(Finding, fid)
        if f is None:
            f = Finding(id=fid, claim_id=self.claim_id, stage_key=stage, code=code, origin=origin, rule_version=settings.ruleset)
            self.db.add(f)
        elif f.status == "resolved" and (f.disposition or {}).get("by") == "system":
            f.status, f.disposition = "open", None  # condition is back
        if f.status == "open" or f.title is None:
            f.title, f.severity, f.category, f.detail = title, severity, category, detail
            f.source_refs, f.data, f.amount = refs, data, amount
        return f

    def close_unseen(self, codes_prefix: tuple[str, ...] | None = None) -> None:
        q = select(Finding).where(Finding.claim_id == self.claim_id, Finding.origin == "rule", Finding.status.in_(OPEN_FINDING))
        for f in self.db.scalars(q):
            if f.id not in self.seen and (codes_prefix is None or f.code.startswith(codes_prefix)):
                f.status = "resolved"
                f.disposition = {"by": "system", "at": now().isoformat(), "reason": "Condition no longer present"}


def run_all(db: Session, claim_id: str) -> int:
    from app.services.rules import initial

    sink = FindingSink(db, claim_id)
    initial.run(db, claim_id, sink)
    for mod in ("adjuster", "coverage", "estimate", "financial", "evidence"):
        try:
            m = __import__(f"app.services.rules.{mod}", fromlist=["run"])
        except ModuleNotFoundError as e:
            if e.name != f"app.services.rules.{mod}":  # a broken import inside a rule module must not pass silently
                raise
            continue
        m.run(db, claim_id, sink)
    sink.close_unseen()
    db.flush()
    return len(db.scalars(select(Finding).where(Finding.claim_id == claim_id, Finding.status.in_(OPEN_FINDING))).all())
