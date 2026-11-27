"""Read model: effective claim facts = machine value unless a human correction exists (both kept)."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.vision.grounding import canonical
from app.models import AIOutput, Correction, Document, User
from app.vision.schemas import FIELDS

STATUS_RANK = {"verified": 0, "cited": 1, "relocated": 2, "partial": 3, "conflict": 3, "unverified": 3, "missing": 4}


def docs_of(db: Session, claim_id: str, doc_type: str) -> list[Document]:
    docs = db.scalars(select(Document).where(Document.claim_id == claim_id).order_by(Document.uploaded_at)).all()
    out = [d for d in docs if d.effective_type == doc_type and d.active]  # not a repeat, failed, retired or split file
    if doc_type == "fnol" and any(d.doc_type_corrected == "fnol" for d in out):
        # a claim has one first notice: once a person confirms one, documents only the model typed FNOL stop feeding it
        out = [d for d in out if d.doc_type_corrected == "fnol"]
    return out


def corrections_for(db: Session, output_ids: list[str]) -> dict[str, list[Correction]]:
    out: dict[str, list[Correction]] = {}
    if not output_ids:
        return out
    for c in db.scalars(select(Correction).where(Correction.ai_output_id.in_(output_ids)).order_by(Correction.id)):
        out.setdefault(c.ai_output_id, []).append(c)
    return out


def refs_of(o: AIOutput) -> list[dict]:
    """Source refs with the document id on every ref, so any consumer can open the evidence."""
    return [{**r, "document_id": r.get("document_id") or o.document_id} for r in (o.source_refs or [])]


def _calibrated(c: dict | None) -> dict | None:
    """The calibrated confidence as the review shows it (the signal numbers stay in the stored content)."""
    if not c:
        return None
    return {k: c.get(k) for k in ("p", "verified", "threshold", "failed", "version", "signals", "conflict",
                                  "settled_by_label", "label_value")}


def _reread(r: dict | None, cal: dict | None = None) -> dict | None:
    """A closer re-read of the cited region: what it read and whether that agrees (a signal, never the value). The
    status shown is the scorer's verdict when it has one (signals-v2: agree, partial, misread or disagree), so a crop
    slip on a digital page, which the score ignores, does not show as a disagreement."""
    if not r or r.get("status") in (None, "no_region", "failed"):
        return None
    out = {k: r.get(k) for k in ("value", "raw", "status", "agrees_with", "model", "source_refs", "version")}
    rel = (cal or {}).get("reread")
    if rel:
        out["status"] = rel
    return out


def output_view(o: AIOutput, doc: Document | None, corr: list[Correction], users: dict[str, User]) -> dict:
    last = corr[-1] if corr else None
    c = o.content or {}
    raw = c.get("raw_value") or c.get("value")
    # also cleans outputs stored before: garbled symbols, and a deduction read with its printed minus sign
    machine = canonical(c.get("value"), c.get("kind") or "", c.get("check") or {}, o.key)
    refs = refs_of(o)
    return {
        "output_id": o.id, "key": o.key, "document_id": o.document_id, "document_name": doc.filename if doc else None,
        "page": refs[0]["page"] if refs else None, "refs": refs,
        "machine_value": machine, "raw_value": raw if raw != machine else None,
        "corrected_value": last.corrected_value if last else None,
        "value": last.corrected_value if last else machine,
        "confidence": o.confidence, "check": c.get("check", {}), "kind": c.get("kind"),
        "needs_review": o.needs_review and o.review_status == "unreviewed", "review_status": o.review_status,
        "second_opinion": c.get("second_opinion"), "model": (o.model_metadata or {}).get("model"),
        "calibrated": _calibrated(c.get("calibrated")), "reread": _reread(c.get("reread"), c.get("calibrated")),
        "history": [{"from": h.original_value, "to": h.corrected_value, "reason": h.reason,
                     "by": users[h.user_id].name if h.user_id in users else h.user_id, "at": h.created_at.isoformat()}
                    for h in corr],
    }


def fields(db: Session, claim_id: str, doc_type: str) -> dict[str, dict]:
    """Best candidate per field across the claim's documents of this type (verified first, then confidence)."""
    docs = {d.id: d for d in docs_of(db, claim_id, doc_type)}
    if not docs:
        return {}
    outs = db.scalars(select(AIOutput).where(AIOutput.document_id.in_(docs), AIOutput.output_type == "extraction",
                                             AIOutput.review_status != "superseded")).all()
    corr = corrections_for(db, [o.id for o in outs])
    users = {u.id: u for u in db.scalars(select(User))}
    best: dict[str, AIOutput] = {}
    for o in outs:
        cur = best.get(o.key)
        def rank(x: AIOutput):
            cal = (x.content or {}).get("calibrated") or {}
            return (0 if x.id in corr else 1, 0 if cal.get("verified") else 1,
                    STATUS_RANK.get((x.content.get("check") or {}).get("status"), 5), -(x.confidence or 0))
        if cur is None or rank(o) < rank(cur):
            best[o.key] = o
    order = [n for n, _ in FIELDS.get(doc_type, [])]
    res = {}
    for name in order + [k for k in best if k not in order]:
        if name in best:
            o = best[name]
            res[name] = output_view(o, docs.get(o.document_id), corr.get(o.id, []), users)
    return res


def doc_fields(db: Session, d: Document) -> dict[str, dict]:
    """Fields of one document (corrections applied), e.g. one estimate version among several."""
    outs = db.scalars(select(AIOutput).where(AIOutput.document_id == d.id, AIOutput.output_type == "extraction",
                                             AIOutput.review_status != "superseded")).all()
    corr = corrections_for(db, [o.id for o in outs])
    users = {u.id: u for u in db.scalars(select(User))}
    return {o.key: output_view(o, d, corr.get(o.id, []), users) for o in outs}


def value(db: Session, claim_id: str, doc_type: str, name: str):
    f = fields(db, claim_id, doc_type).get(name)
    return f["value"] if f else None


def rows(db: Session, claim_id: str, doc_type: str, table: str = "line_items") -> list[dict]:
    docs = {d.id: d for d in docs_of(db, claim_id, doc_type)}
    if not docs:
        return []
    outs = db.scalars(select(AIOutput).where(AIOutput.document_id.in_(docs), AIOutput.output_type == "line_item",
                                             AIOutput.review_status != "superseded")).all()
    res = []
    for o in sorted(outs, key=lambda x: (docs[x.document_id].uploaded_at, x.content.get("row", 0))):
        if o.content.get("table") != table:
            continue
        res.append({"output_id": o.id, "document_id": o.document_id, "document_name": docs[o.document_id].filename,
                    "row": o.content.get("row"), "cells": o.content.get("cells", {}), "cell_checks": o.content.get("cell_checks", {}),
                    "arith": o.content.get("arith", {}), "refs": refs_of(o), "confidence": o.confidence,
                    "needs_review": o.needs_review and o.review_status == "unreviewed", "review_status": o.review_status,
                    "method": o.content.get("method", "model"), "sheet_row": o.content.get("sheet_row")})
    return res
