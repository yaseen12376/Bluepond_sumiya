"""Deterministic rule catalogue (ruleset RS-DEMO-1). Rules turn facts into reviewable findings; they never
change claim data. Re-running is idempotent: findings have stable ids, dispositions are preserved, and
open findings whose condition disappeared are resolved by the system."""
from __future__ import annotations

import hashlib

from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import now
from app.models import CHECK_OUTCOMES, OPEN_FINDING, Finding, RuleCheck, stage_key

# finding severity -> the outcome class it records in the check ledger (PRD §3.1: Flag vs Review)
_OUTCOME = {"blocker": "flag", "high": "flag", "medium": "flag", "low": "review", "info": "review"}


def _text(v) -> str | None:
    """A value for the ledger as printed: full precision, never rounded or re-parsed (PRD §23.4)."""
    if v is None:
        return None
    if isinstance(v, Decimal):
        return format(v, "f")
    if isinstance(v, (list, tuple)):
        return "; ".join(str(x) for x in v)
    return str(v)


def finding_id(claim_id: str, code: str, key: str = "") -> str:
    """Stable id of the finding a rule raises for (claim, code, key); screens use it to join flags to dispositions."""
    return "FND-" + hashlib.sha1(f"{claim_id}:{code}:{key}".encode()).hexdigest()[:12].upper()


class FindingSink:
    """Collects one rules run: findings (exceptions a person must look at) and the check ledger (every configured
    check evaluated, pass included; PRD v2.1 §3.1 and the §23.4 Audit Checklist)."""

    def __init__(self, db: Session, claim_id: str):
        self.db, self.claim_id, self.seen = db, claim_id, set()
        self.checks: list[dict] = []

    def check(self, stage: str, check_id: str, label: str, outcome: str, *, value=None, reference=None,
              reason: str | None = None, refs: list | None = None, data: dict | None = None,
              finding: Finding | str | None = None) -> None:
        """Record one evaluated check. outcome: pass | flag | review | missing | unable | na. Passing checks are kept
        out of the default screens but are listed in the Audit Checklist with their values and sources."""
        if outcome not in CHECK_OUTCOMES:
            raise ValueError(f"unknown check outcome {outcome!r}")
        fid = finding.id if isinstance(finding, Finding) else finding
        self.checks.append({"stage_key": stage_key(stage), "check_id": check_id, "label": label, "outcome": outcome,
                            "value": _text(value), "reference": _text(reference), "reason": reason, "source_refs": refs,
                            "data": data, "finding_id": fid})

    def add(self, stage: str, code: str, title: str, *, severity: str = "medium", category: str | None = None,
            detail: str | None = None, refs: list | None = None, data: dict | None = None, amount=None, key: str = "",
            origin: str = "rule", check: bool = True) -> Finding:
        stage = stage_key(stage)
        fid = finding_id(self.claim_id, code, key)
        self.seen.add(fid)
        if check:  # every raised finding is also a non-pass row in the ledger
            d = data or {}
            self.checks.append({"stage_key": stage, "check_id": code + (f"[{key}]" if key else ""), "label": title,
                                "outcome": d.get("outcome") or _OUTCOME.get(severity, "flag"),
                                "value": _text(d.get("submitted", d.get("value"))),
                                "reference": _text(d.get("reference")), "reason": detail, "source_refs": refs,
                                "data": None, "finding_id": fid})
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

    def step_back(self, fid: str, reason: str, *, into: str | None = None) -> None:
        """A finding another check now raises instead (rooms-v1, 2 Dec 2026: EST.L10 where a ROOM.scope flag stands). An
        open one is resolved by the system with that reason (and `folded_into`, the finding that carries it); it opens
        again on the run it is raised again. A decided one keeps its decision."""
        self.seen.add(fid)
        f = self.db.get(Finding, fid)
        if f is not None and f.status in OPEN_FINDING:
            f.status = "resolved"
            f.disposition = {"by": "system", "at": now().isoformat(), "reason": reason,
                             **({"folded_into": into} if into else {})}

    def save_checks(self) -> None:
        """Replace this claim's ledger with this run's checks (derived data; exported checklists are snapshots)."""
        self.db.execute(delete(RuleCheck).where(RuleCheck.claim_id == self.claim_id))
        at = now()
        for i, c in enumerate(self.checks):
            self.db.add(RuleCheck(claim_id=self.claim_id, seq=i, rule_version=settings.ruleset, evaluated_at=at, **c))

    def close_unseen(self, codes_prefix: tuple[str, ...] | None = None) -> None:
        q = select(Finding).where(Finding.claim_id == self.claim_id, Finding.origin == "rule", Finding.status.in_(OPEN_FINDING))
        for f in self.db.scalars(q):
            if f.id not in self.seen and (codes_prefix is None or f.code.startswith(codes_prefix)):
                f.status = "resolved"
                f.disposition = {"by": "system", "at": now().isoformat(), "reason": "Condition no longer present"}


def run_all(db: Session, claim_id: str) -> int:
    from app.services.rules import initial

    from app.modules.reading import pagecopy

    if pagecopy.on():  # pictures of pages already in the file count as copies, not documents (context-v1)
        pagecopy.scan(db, claim_id)
    sink = FindingSink(db, claim_id)
    initial.run(db, claim_id, sink)
    for mod in ("adjuster", "coverage", "estimate", "financial", "sol", "evidence", "rooms", "standards"):
        try:
            m = __import__(f"app.services.rules.{mod}", fromlist=["run"])
        except ModuleNotFoundError as e:
            if e.name != f"app.services.rules.{mod}":  # a broken import inside a rule module must not pass silently
                raise
            continue
        m.run(db, claim_id, sink)
    sink.close_unseen()
    sink.save_checks()
    db.flush()
    return len(db.scalars(select(Finding).where(Finding.claim_id == claim_id, Finding.status.in_(OPEN_FINDING))).all())
