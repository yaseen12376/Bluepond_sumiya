"""Statement of Loss (PRD v2.1 §13): the latest SOL, its versions and the bridge from the estimate basis to the net payable,
each line against the app's own figures. Findings raised by the rules (rules/sol.py) are joined to each row so a person
can accept, reject, waive or mark them unable to verify from the page. No participation allocation (SC-05)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.claims import finding_view
from app.api.common import get_claim
from app.api.stages import _stage
from app.db import get_db
from app.models import Finding, User
from app.services.auth import can, current_user
from app.services.rules import sol as sol_rules

router = APIRouter(prefix="/api", tags=["sol"])


@router.get("/claims/{claim_id}/sol")
def sol_view(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = get_claim(db, claim_id)
    b = sol_rules.build(db, c)
    fs = {f.id: f for f in db.scalars(select(Finding).where(Finding.claim_id == claim_id, Finding.stage_key.in_(("sol", "settlement")),
                                                            Finding.code.like("SOL.%") | Finding.code.like("SET.letter.%")))}

    def join(rows: list[dict]) -> list[dict]:
        return [{**r, "finding": finding_view(fs[r["finding_id"]]) if r.get("finding_id") in fs else None} for r in rows]

    b["bridge"] = join(b["bridge"])
    if b["letter"]:
        b["letter"]["rows"] = join(b["letter"]["rows"])
    return {**b, "stage": _stage(c, "sol"), "can_review": can(user, "sol.review"), "locked": c.locked,
            "findings": [finding_view(f) for f in fs.values() if f.stage_key == "sol"]}
