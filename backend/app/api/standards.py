"""Technical standards and labour benchmarks (PRD v2.1 §18-§19): the catalogue, versioned check mappings, the
jurisdiction registry, BLS wage benchmarks and a short technical-reference label per check. Read-only."""
from __future__ import annotations

import json
import threading

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.api.common import j
from app.db import get_db
from app.models import Jurisdiction, Standard, StandardMapping, User, WageBenchmark
from app.services import bls
from app.services import standards as std
from app.services.auth import current_user

router = APIRouter(prefix="/api/standards", tags=["standards"])


_seeding = threading.Lock()


def _seed(db: Session, model, load) -> None:
    """Fill one empty table from its file. A load that loses a race with another process seeding the same database
    (its rows' ids are taken, or the write lock timed out) is rolled back and the winner's rows are kept; a failure with
    the table still empty is raised."""
    if db.scalar(select(model.id).limit(1)) is not None:
        return
    try:
        load(db)
        db.commit()
    except (IntegrityError, OperationalError):
        db.rollback()
        if db.scalar(select(model.id).limit(1)) is None:  # nobody else filled it: a real failure
            raise


def _ensure(db: Session) -> None:
    """Seed the catalogue and wages on first read of an empty database (idempotent). The first requests often arrive
    together (a page asks for several technical references at once; sandbox, 30 Nov: the second failed with "UNIQUE
    constraint failed: standards.id"). In this process they seed one at a time, so the later ones find the rows; _seed
    covers another process seeding the same database."""
    with _seeding:
        db.commit()  # end any open transaction, so the checks see rows a request committed while this one waited
        _seed(db, Standard, std.load_catalogue)
        _seed(db, WageBenchmark, bls.load_wages)


@router.get("")
def catalogue(db: Session = Depends(get_db), user: User = Depends(current_user)):
    _ensure(db)
    maps = list(db.scalars(select(StandardMapping).order_by(StandardMapping.id)))
    out = []
    for s in db.scalars(select(Standard).order_by(Standard.id)):
        out.append(j({"id": s.id, "title": s.title, "edition": s.edition, "status_date": s.status_date, "status_note": s.status_note,
                      "source_url": s.source_url, "license_status": s.license_status, "applies_to": s.applies_to,
                      "mapping_version": s.mapping_version,
                      "mappings": [{"id": m.id, "version": m.version, "check_id": m.check_id, "section_ref": m.section_ref,
                                    "intent": m.intent, "required_evidence": m.required_evidence, "output_type": m.output_type,
                                    "limitations": m.limitations, "active": m.active, "approved_by": m.approved_by}
                                   for m in maps if m.standard_id == s.id]}))
    return out


@router.get("/jurisdictions")
def jurisdictions(db: Session = Depends(get_db), user: User = Depends(current_user)):
    _ensure(db)
    return [j({c.name: getattr(r, c.name) for c in Jurisdiction.__table__.columns}) for r in db.scalars(select(Jurisdiction).order_by(Jurisdiction.id))]


@router.get("/wages")
def wages(db: Session = Depends(get_db), user: User = Depends(current_user)):
    _ensure(db)
    rows = [j({c.name: getattr(r, c.name) for c in WageBenchmark.__table__.columns}) for r in db.scalars(select(WageBenchmark).order_by(WageBenchmark.soc_code))]
    meta = json.loads(bls.DATA.read_text(encoding="utf-8")) if bls.DATA.exists() else {}
    return {"rows": rows, "status": meta.get("status", "not_retrieved"), "status_note": meta.get("status_note"),
            "reference_period": meta.get("reference_period"), "area_name": meta.get("area_name"), "retrieved_at": meta.get("retrieved_at"),
            "source": "BLS OEWS", "outlier_margin_pct": str(bls.outlier_margin_pct()),
            "basis": "Employee hourly wages, not a contractor's burdened billable rate. A benchmark signal only; no amount is reduced."}


@router.get("/tech-ref/{check_id}")
def tech_ref(check_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    _ensure(db)
    r = std.tech_ref(db, check_id)
    if r is None:
        raise HTTPException(404, "No technical reference for this check")
    return r
