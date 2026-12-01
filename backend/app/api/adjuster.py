"""Adjuster Findings (PRD v2.1 §9-10): Report 1/2/3, FNOL vs report differences, experts, report progression and the photo evidence tied to findings. Endpoints already in api/stages.py stay there."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import get_claim, j
from app.db import get_db
from app.models import Finding, User
from app.services.auth import current_user
from app.services.rules import adjuster as adj_rules
from app.services.rules import finding_id

router = APIRouter(prefix="/api", tags=["adjuster"])


def attach_findings(db: Session, claim_id: str, node):
    """Rows carry `raise` {code, key, ...} for the rule that flags them: replace it by `flag` with the finding's id and
    status, so a screen can link a row to its finding (None while the rules have not run or the row is clear)."""
    status = {f.id: f.status for f in db.scalars(select(Finding).where(Finding.claim_id == claim_id, Finding.code.like("ADJ.%")))}
    if isinstance(node, list):
        return [attach_findings(db, claim_id, x) for x in node]
    if not isinstance(node, dict):
        return node
    out = {k: attach_findings(db, claim_id, v) for k, v in node.items() if k != "raise"}
    r = node.get("raise")
    if "raise" in node:
        fid = finding_id(claim_id, r["code"], r["key"]) if r else None
        out["flag"] = None if not r else {"finding_id": fid, "status": status.get(fid), "severity": r["severity"], "title": r["title"],
                                          "detail": r["detail"]}
    return out


@router.get("/claims/{claim_id}/adjuster/reports")
def adjuster_reports(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """§9.3: every adjuster report (Report 1/2/3) with its differences from the FNOL, Estimate of Loss (kept apart from the
    estimate totals), experts with fee vs invoice, referenced reports, and what changed from report to report."""
    c = get_claim(db, claim_id)
    return j(attach_findings(db, claim_id, adj_rules.analyse_reports(db, c)))


@router.get("/claims/{claim_id}/photos/relevant")
def photos_relevant(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """§10.1: the photos tied to an open finding, each with the findings that cite it. Every other photo stays behind
    "All photos"."""
    get_claim(db, claim_id)
    rel = adj_rules.photos_relevant(db, claim_id)
    return {"items": [{"document_id": d, "findings": fs} for d, fs in rel.items()], "total_tied": len(rel)}


@router.get("/claims/{claim_id}/photos/scope-prompts")
def photo_scope_prompts(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """§10.2-10.3: review prompts where the images and the estimate scope differ (count evidence, carpet, paint, dishwasher,
    roof condition against the SOV). Visible conditions only; each links to its estimate line and image."""
    c = get_claim(db, claim_id)
    return j([p for p in adj_rules.photo_scope(db, c) if p["outcome"] != "pass"])
