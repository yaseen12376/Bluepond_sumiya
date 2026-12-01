"""Estimate Review & Reconciliation (PRD v2.1 §11): the legacy rules' results, changes-only version difference, line actions
(correct, set aside, add finding) and the estimate findings .xlsx. Endpoints already in api/settlement.py stay there."""
from __future__ import annotations

import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.claims import finding_view
from app.api.common import get_claim, j
from app.db import get_db
from app.models import AIOutput, Correction, Finding, User
from app.services import audit, billing, facts, linekinds, workflow
from app.services.auth import can, current_user, require
from app.services.exports import estimate_xlsx
from app.services.jobs import enqueue
from app.services.rules import estimate as est
from app.services.rules import finding_id
from app.vision import grounding as g

router = APIRouter(prefix="/api", tags=["estimate"])
FINDING_CODES = ("EST.L", "EST.X", "EST.manual")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _s(x) -> str | None:
    if x is None:
        return None
    return est.money(x) if isinstance(x, Decimal) else str(x)


def _line(l: dict, flags: list[dict]) -> dict:
    corrected = [{"field": f, "machine": _s(l["machine"].get(f)), "value": _s(l.get(f))} for f in l.get("corrected", [])]
    return {"output_id": l["output_id"], "document_id": l["document_id"], "row": l["row"], "code": l["code"], "refs": l["refs"],
            "description": l["description"], "room": l.get("room"), "qty": est.plain(l["qty"]) if isinstance(l["qty"], Decimal) else l["qty"],
            "unit": l["unit"], "unit_price": est.money(l["unit_price"]) if isinstance(l["unit_price"], Decimal) else l["unit_price"],
            "tax": est.money(l.get("tax")), "op": est.money(l.get("op")), "total": est.money(l["total"]) if isinstance(l["total"], Decimal) else l["total"],
            "dep_pct": est.plain(l["dep_pct"]) if isinstance(l["dep_pct"], Decimal) else l["dep_pct"],
            "depreciation": est.money(l["depreciation"]) if isinstance(l["depreciation"], Decimal) else l["depreciation"],
            "dep_kind": l.get("dep_kind"), "acv": est.money(l["acv"]), "cond": l.get("cond"), "age_life": l.get("age_life"),
            "excluded": bool(l.get("excluded")), "corrected": corrected, "flags": flags, "arith_ok": l.get("arith_ok"),
            # lines-v1: which amounts the page prints where the line points, and the reader's own doubt, so the screen
            # can list only the lines whose reading is not sure
            "printed": l.get("printed") or {}, "needs_review": bool(l.get("needs_review")),
            # bills-v1: what the line bills for, in words ("Paints the walls"), beside its room in the line list
            "what": billing.bills_for(l["description"], l["code"])["what"]}


@router.get("/claims/{claim_id}/estimate-review")
def estimate_review(claim_id: str, v: str | None = None, cmp: str | None = None, db: Session = Depends(get_db),
                    user: User = Depends(current_user)):
    c = get_claim(db, claim_id)
    vs = est.versions(db, c)
    base = {"claim_id": c.id, "config_version": est.CONFIG_VERSION, "can_edit": can(user, "estimate.review") and not c.locked,
            "locked": c.locked, "rule_version": est.settings.ruleset}
    if not vs:
        return {**base, "versions": [], "selected": None, "compare": None, "totals": None, "rules": [], "controls": None, "diff": None,
                "lines": [], "findings": [], "counts": {"flag": 0, "review": 0, "pass": 0, "unable": 0}, "context": None,
                "proof": None, "breakdown": None, "set_aside": []}
    cur = vs[-1]
    sel = next((x for x in vs if x["label"] == v), cur)
    r = est.review(db, c, sel)
    fs = {f.id: f for f in db.scalars(select(Finding).where(Finding.claim_id == claim_id, Finding.stage_key == "estimate"))}
    per_line: dict[str, list[dict]] = {}
    rules = []
    counts = {"flag": 0, "review": 0, "pass": 0, "unable": 0}
    for rule in r["rules"]:
        hits = []
        for h in rule["hits"]:
            fid = finding_id(claim_id, rule["id"], h["key"])
            f = fs.get(fid)
            hit = {"title": h["title"], "detail": h["detail"], "severity": h["severity"], "line": h["line"], "output_id": h["output_id"],
                   "value": h["value"], "reference": h["reference"], "refs": h["refs"], "data": h["data"],
                   "finding": finding_view(f) if f else None}
            hits.append(hit)
            if h["output_id"]:
                per_line.setdefault(h["output_id"], []).append({"rule": rule["id"], "title": h["title"], "severity": h["severity"],
                                                                "finding_id": fid, "status": f.status if f else None})
        rules.append({**{k: rule[k] for k in ("no", "id", "name", "trigger", "outcome", "reason", "value", "reference")}, "hits": hits})
        counts[rule["outcome"] if rule["outcome"] in counts else "review"] += 1
    ev = r["version"]
    for a, b in r["rr_dr"]:
        f = fs.get(finding_id(claim_id, "EST.X01", f"{est.lkey(a)}+{est.lkey(b)}"))
        for ln in (a, b):
            per_line.setdefault(ln["output_id"], []).append({"rule": "EST.X01", "title": "Replace and detach and reset overlap",
                                                             "severity": "medium", "finding_id": f.id if f else None,
                                                             "status": f.status if f else None})
    for f in fs.values():  # manual findings point at a line by its output id
        oid = (f.data or {}).get("output_id")
        if f.code == "EST.manual" and oid:
            per_line.setdefault(oid, []).append({"rule": "EST.manual", "title": f.title, "severity": f.severity, "finding_id": f.id, "status": f.status})
    sel_i = vs.index(sel)
    cmp_v = next((x for x in vs if x["label"] == cmp), None) if cmp else (vs[sel_i - 1] if sel_i > 0 else None)
    diff = None
    if cmp_v is not None and cmp_v is not sel:
        a, b = (cmp_v, sel) if vs.index(cmp_v) < sel_i else (sel, cmp_v)
        diff = est.version_diff(db, c.id, est.effective(db, c.id, a), est.effective(db, c.id, b))
    return {**base,
            "versions": [{"label": x["label"], "document_id": x["document"].id, "filename": x["document"].filename,
                          "estimate_id": (x["fields"].get("estimate_id") or {}).get("value"),
                          "date": (x["fields"].get("estimate_date") or {}).get("value"), "lines": len(x["lines"]),
                          "current": x is cur} for x in vs],
            "selected": sel["label"], "compare": cmp_v["label"] if cmp_v else None,
            "totals": r["totals"], "rules": rules,
            "controls": {"rr_dr": [{"a": est.lid(a), "b": est.lid(b), "room": a.get("room"), "description": a["description"]} for a, b in r["rr_dr"]],
                         "depreciation": r["depreciation"], "eol": r["eol"], "tax_rule": r["tax_rule"], "state": r["state"]},
            "diff": diff,
            "lines": [_line(l, per_line.get(l["output_id"], [])) for l in ev["lines"]],
            "findings": [finding_view(f) for f in fs.values() if f.code.startswith(FINDING_CODES)],
            "counts": counts,
            # the selected version's sketch pages: context for its lines, never lines themselves (cite-v1)
            "context": facts.sketch_pages(db, sel["document"]),
            # lines-v1: the lines add up to a printed total (the proof the page leads with), the estimate by area and
            # room as its pages print it, and the rows that are not line items (recap, totals, measurements ...)
            "proof": est.tie_out(ev), "breakdown": est.breakdown(db, ev),
            "set_aside": [{"kind": k, "label": linekinds.LABEL.get(k, k), "rows": n} for k, n in
                          sorted(facts.set_aside(db, claim_id, "estimate").get(sel["document"].id, {}).items(), key=lambda x: -x[1])]}


# ---------------------------------------------------------------- the action panel (PRD v2.1 §11.9)
class Op(BaseModel):
    op: str  # correct | exclude | finding
    output_id: str | None = None
    field: str | None = None
    value: str | None = None
    excluded: bool | None = None
    title: str | None = None
    detail: str | None = None
    severity: str | None = None
    page: int | None = None
    document_id: str | None = None


class Changes(BaseModel):
    ops: list[Op]
    reason: str | None = None  # Save Changes asks for one reason for the batch; an op's own detail may add to it


def _line_output(db: Session, claim_id: str, output_id: str | None) -> AIOutput:
    o = db.get(AIOutput, output_id) if output_id else None
    if not o or o.claim_id != claim_id or o.output_type != "line_item":
        raise HTTPException(404, "That estimate line was not found on this claim")
    return o


@router.post("/claims/{claim_id}/estimate/changes")
def save_changes(claim_id: str, body: Changes, db: Session = Depends(get_db), user: User = Depends(require("estimate.review"))):
    """Save Changes: every correction, set-aside and manual finding in one confirmed batch. Machine values are never
    overwritten (a Correction row holds each change); nothing is deleted; every change writes an audit event."""
    c = get_claim(db, claim_id)
    if c.locked:
        raise HTTPException(423, "Claim is closed and locked")
    if not body.ops:
        raise HTTPException(400, "Nothing to save")
    if not (body.reason or "").strip():
        raise HTTPException(400, "A reason is required to save changes")
    reason = body.reason.strip()
    vs = est.versions(db, c)
    by_id = {l["output_id"]: (l, v) for v in vs for l in v["lines"]}
    eff = {o: l for v in vs for l in est.effective(db, claim_id, v)["lines"] for o in [l["output_id"]]}
    saved = []
    for op in body.ops:
        if op.op == "correct":
            o = _line_output(db, claim_id, op.output_id)
            if op.field not in est.EDITABLE or op.value is None:
                raise HTTPException(400, f"{op.field or 'That field'} cannot be corrected here")
            if op.field in est.NUMERIC and g.to_decimal(op.value) is None:
                raise HTTPException(400, f"{op.field} must be a number")
            cur = eff.get(o.id)
            before = _s(cur.get(op.field)) if cur else None
            db.add(Correction(claim_id=claim_id, ai_output_id=o.id, entity=est.CORR_ENTITY, field=op.field, original_value=before,
                              corrected_value=op.value.strip(), reason=reason, user_id=user.id))
            audit.record(db, "estimate.line_corrected", user=user, claim_id=claim_id, entity="estimate_line", entity_id=o.id,
                         before={op.field: before}, after={op.field: op.value.strip()}, reason=reason, stage_key="estimate",
                         source_ref=(o.source_refs or [None])[0], config_version=est.CONFIG_VERSION)
            saved.append({"op": "correct", "output_id": o.id, "field": op.field})
        elif op.op == "exclude":
            o = _line_output(db, claim_id, op.output_id)
            on = bool(op.excluded)
            cur = eff.get(o.id)
            if bool(cur and cur.get("excluded")) == on:
                continue
            db.add(Correction(claim_id=claim_id, ai_output_id=o.id, entity=est.CORR_ENTITY, field=est.EXCLUDE_FIELD,
                              original_value="0" if on else "1", corrected_value="1" if on else "0", reason=reason, user_id=user.id))
            audit.record(db, "estimate.line_excluded" if on else "estimate.line_restored", user=user, claim_id=claim_id,
                         entity="estimate_line", entity_id=o.id, before={"excluded": not on}, after={"excluded": on}, reason=reason,
                         stage_key="estimate", source_ref=(o.source_refs or [None])[0], config_version=est.CONFIG_VERSION)
            saved.append({"op": "exclude", "output_id": o.id, "excluded": on})
        elif op.op == "finding":
            if not (op.title or "").strip():
                raise HTTPException(400, "A manual finding needs a title")
            refs: list = []
            data: dict = {"manual": True, "config_version": est.CONFIG_VERSION}
            if op.output_id:
                o = _line_output(db, claim_id, op.output_id)
                refs = [{**r, "document_id": r.get("document_id") or o.document_id} for r in (o.source_refs or [])]
                l = by_id.get(o.id, (None, None))[0]
                data.update(output_id=o.id, line=est.lid(l) if l else None)
            elif op.document_id:
                refs = [{"document_id": op.document_id, "page": op.page or 1}]
            else:
                cur_v = vs[-1] if vs else None
                refs = [{"document_id": cur_v["document"].id, "page": 1}] if cur_v else []
            sev = op.severity if op.severity in ("info", "low", "medium", "high") else "medium"
            fid = finding_id(claim_id, "EST.manual", uuid.uuid4().hex[:10])
            db.add(Finding(id=fid, claim_id=claim_id, stage_key="estimate", code="EST.manual", category="manual", severity=sev,
                           title=op.title.strip()[:240], detail=(op.detail or "").strip() or None, source_refs=refs, data=data,
                           origin="manual", rule_version=est.CONFIG_VERSION, status="open"))
            audit.record(db, "estimate.finding_added", user=user, claim_id=claim_id, entity="finding", entity_id=fid,
                         after={"title": op.title.strip(), "severity": sev, "refs": refs}, reason=reason, stage_key="estimate",
                         finding_id=fid, source_ref=refs[0] if refs else None, config_version=est.CONFIG_VERSION)
            saved.append({"op": "finding", "finding_id": fid})
        else:
            raise HTTPException(400, f"Unknown change {op.op!r}")
    if any(s["op"] != "finding" for s in saved):
        enqueue(db, "crosscheck", claim_id, message="Re-running rules after estimate changes")
    workflow.refresh(db, claim_id)
    db.commit()
    return {"saved": saved, "count": len(saved)}


# ---------------------------------------------------------------- the export (PRD v2.1 §23.2)
@router.get("/claims/{claim_id}/estimate-findings.xlsx")
def estimate_findings_xlsx(claim_id: str, version: str | None = Query(None), db: Session = Depends(get_db),
                           user: User = Depends(current_user)):
    c = get_claim(db, claim_id)
    data, info = estimate_xlsx.build(db, c, version)
    audit.record(db, "estimate.exported", user=user, claim_id=claim_id, entity="estimate", entity_id=info["version"],
                 after={k: j(v) for k, v in info.items()}, stage_key="estimate", config_version=est.CONFIG_VERSION)
    db.commit()
    name = f"{c.id}_estimate-findings_{info['version'] or 'none'}.xlsx"
    return Response(content=data, media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="{name}"'})
