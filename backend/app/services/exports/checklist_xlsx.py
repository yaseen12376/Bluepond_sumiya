"""Claim Audit Checklist .xlsx (PRD v2.1 §23.4, §24.7 EXP-03..05). A complete claim-wise audit record, not a findings-only
report: Metadata, Document Register, the Checklist grouped by the 7 stages (passes included), the explicit Date of Loss
block, Findings & Changes and the Calculation bridge. A generated file is a point-in-time snapshot: it is written once
under storage/exports/checklists/<claim>/ with a checklist_exports row (sha256, ruleset, scope); a later download of an
unchanged claim returns that same file, and a changed claim gets a new file, never an edit of the old one."""
from __future__ import annotations

import hashlib
import io
import json
import uuid
from datetime import datetime
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import now
from app.models import (
    AuditEvent,
    Calculation,
    ChecklistExport,
    Claim,
    Correction,
    Document,
    Finding,
    RuleCheck,
    User,
    stage_key,
)
from app.services import audit, facts, storage
from app.services.auth import role_label
from app.services.exports.audit_xlsx import as_text, header, put
from app.stages import LABELS, STAGE_KEYS

OUTCOME = {"pass": "Passed", "flag": "Flagged", "review": "Needs review", "missing": "Missing", "unable": "Unable to verify",
           "na": "Not applicable"}
TONE = {"pass": "E3F4E8", "flag": "FDE2E1", "review": "FFF1CC", "missing": "FDE2E1", "unable": "ECEAF6", "na": "EEF0F3"}
EXPORT_ACTIONS = ("checklist.export", "checklist.redownload")


def _docs(db: Session, claim_id: str) -> dict[str, Document]:
    return {d.id: d for d in db.scalars(select(Document).where(Document.claim_id == claim_id))}


def _src(refs, docs: dict[str, Document]) -> str | None:
    out = []
    for r in refs or []:
        if not isinstance(r, dict):
            continue
        d = docs.get(r.get("document_id") or "")
        s = d.filename if d else (r.get("document_id") or "")
        if r.get("page") is not None:
            s += f" p{r['page']}"
        lines = r.get("lines") or r.get("line_ids")
        if lines:
            s += f" lines {as_text(lines)}"
        if s.strip():
            out.append(s.strip())
    return "; ".join(out) or None


def fingerprint(db: Session, claim: Claim) -> str:
    """Hash of everything the workbook reads: any change to the claim's checks, findings, corrections, documents or
    calculation changes it (the export events themselves are excluded)."""
    cid = claim.id
    checks = db.scalars(select(RuleCheck).where(RuleCheck.claim_id == cid).order_by(RuleCheck.id)).all()
    finds = db.scalars(select(Finding).where(Finding.claim_id == cid).order_by(Finding.id)).all()
    docs = db.scalars(select(Document).where(Document.claim_id == cid).order_by(Document.id)).all()
    corr = db.scalars(select(Correction).where(Correction.claim_id == cid).order_by(Correction.id)).all()
    calc = db.scalars(select(Calculation).where(Calculation.claim_id == cid).order_by(Calculation.created_at.desc())).first()
    last = db.scalars(select(AuditEvent.id).where(AuditEvent.claim_id == cid, AuditEvent.action.notin_(EXPORT_ACTIONS))
                      .order_by(AuditEvent.id.desc())).first()
    state = {"claim": [claim.status, str(claim.loss_date), claim.updated_at.isoformat() if claim.updated_at else None],
             "checks": [(c.id, c.outcome, c.value, c.reference, c.reason, c.finding_id) for c in checks],
             "findings": [(f.id, f.status, json.dumps(f.disposition, sort_keys=True, default=str)) for f in finds],
             "docs": [(d.id, d.sha256, d.status, d.effective_type) for d in docs],
             "corr": [c.id for c in corr], "calc": [calc.id, calc.status] if calc else None, "audit": last}
    return hashlib.sha256(json.dumps(state, sort_keys=True, default=str).encode()).hexdigest()


def _fact(db: Session, claim_id: str, dtype: str, name: str):
    f = facts.fields(db, claim_id, dtype).get(name)
    return f


def _date_of_loss(db: Session, claim: Claim, checks: list[RuleCheck], docs) -> list[tuple[str, object, str | None]]:
    """The explicit date-of-loss block (EXP-04): label, value, source. Absent data is stated, never invented."""
    fn_dol = _fact(db, claim.id, "fnol", "date_of_loss")
    ps, pe = _fact(db, claim.id, "policy", "period_start"), _fact(db, claim.id, "policy", "period_end")
    term = next((c for c in checks if c.check_id.lower().endswith("loss_in_term") or "dol_in_term" in c.check_id.lower() or c.check_id == "ICR.dol_term"), None)
    prox = next((c for c in checks if "proximity" in c.check_id.lower() or "inception" in c.check_id.lower()), None)

    def val(f, fallback=None):
        return (f or {}).get("value") or fallback or "Not found in the documents"

    def refs(f):
        return _src((f or {}).get("refs"), docs)
    dol = val(fn_dol, claim.loss_date.isoformat() if claim.loss_date else None)
    return [
        ("Reported date of loss", dol, refs(fn_dol)),
        ("Policy inception", val(ps), refs(ps)),
        ("Policy expiry", val(pe), refs(pe)),
        ("Date within policy period", (OUTCOME.get(term.outcome, term.outcome) + (f": {term.reason}" if term.reason else ""))
         if term else "Not evaluated", _src(term.source_refs, docs) if term else None),
        ("Proximity-to-inception warning", (OUTCOME.get(prox.outcome, prox.outcome) + (f": {prox.reason}" if prox.reason else ""))
         if prox else "Not evaluated (no timing check ran)", _src(prox.source_refs, docs) if prox else None),
    ]


def build(db: Session, claim: Claim, user: User, at: datetime) -> tuple[bytes, dict]:
    cid = claim.id
    docs = _docs(db, cid)
    checks = list(db.scalars(select(RuleCheck).where(RuleCheck.claim_id == cid).order_by(RuleCheck.seq, RuleCheck.id)))
    finds = list(db.scalars(select(Finding).where(Finding.claim_id == cid).order_by(Finding.created_at)))
    finds_by_id = {f.id: f for f in finds}
    users = {u.id: u for u in db.scalars(select(User))}
    ruleset = next((c.rule_version for c in checks if c.rule_version), None) or settings.ruleset
    calc = db.scalars(select(Calculation).where(Calculation.claim_id == cid).order_by(Calculation.created_at.desc())).first()
    bold = Font(bold=True)

    wb = Workbook()
    # ------------------------------------------------------------ Metadata
    ws = wb.active
    ws.title = "Metadata"
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 30, 70
    n_by = {k: sum(1 for c in checks if c.outcome == k) for k in OUTCOME}
    meta = [("Claim number", cid), ("Insured", claim.insured_name), ("Policy number", claim.policy_number),
            ("Carrier", claim.carrier), ("Property address", claim.property_address), ("Loss type", claim.loss_type),
            ("Cause of loss (as reported)", claim.cause_of_loss), ("Date of loss", claim.loss_date), ("Reported date", claim.reported_date),
            ("Claim status", claim.status.replace("_", " ").title()), ("Currency", claim.currency),
            ("Reported amount", claim.reported_amount), ("Snapshot generated", at),
            ("Generated by", f"{user.name} ({role_label(user.role)})"), ("Rule-set version", ruleset),
            ("Checks evaluated", len(checks)), *[(f"  {OUTCOME[k]}", n_by[k]) for k in OUTCOME],
            ("Documents in register", len(docs)),
            ("Note", "Point-in-time snapshot. Later changes to the claim do not alter this file; they are recorded in the "
                     "central Audit Trail and appear in the next checklist.")]
    for i, (k, v) in enumerate(meta, 1):
        put(ws, i, 1, k).font = bold
        put(ws, i, 2, v if v not in (None, "") else "Not available")

    # ------------------------------------------------------------ Document Register
    dr = wb.create_sheet("Document Register")
    header(dr, 1, ["#", "File", "Detected type", "Confidence", "Type corrected to", "Status", "Detail", "Pages", "Version / sha256",
                   "Uploaded", "Parent file", "Pages in parent"], [5, 36, 20, 11, 18, 14, 36, 7, 40, 20, 30, 14])
    for i, d in enumerate(sorted(docs.values(), key=lambda x: x.uploaded_at), 1):
        parent = docs.get(d.parent_id or "")
        row = [i, d.filename, d.doc_type, f"{d.doc_type_confidence:.2f}" if d.doc_type_confidence is not None else None,
               d.doc_type_corrected, d.status.replace("_", " "), d.status_detail, d.page_count, d.sha256, d.uploaded_at,
               parent.filename if parent else None,
               f"{d.page_from}-{d.page_to}" if d.page_from is not None else None]
        for j, v in enumerate(row, 1):
            put(dr, i + 1, j, v, wrap=j == 7)
    dr.freeze_panes = "A2"

    # ------------------------------------------------------------ Checklist
    ck = wb.create_sheet("Checklist")
    cols = ["#", "Check ID", "Check", "Outcome", "Extracted value", "Reference / compared value", "Reason", "Source",
            "Finding ID", "Finding status", "Reviewer decision", "Reviewed by", "Reviewed at", "Reviewer comment"]
    header(ck, 1, cols, [5, 22, 38, 16, 28, 28, 46, 34, 14, 16, 18, 18, 20, 36])
    r = 2
    put(ck, r, 1, "Date of loss").font = Font(bold=True, size=12)
    r += 1
    for lab, v, s in _date_of_loss(db, claim, checks, docs):
        put(ck, r, 3, lab).font = bold
        put(ck, r, 5, v, wrap=True)
        put(ck, r, 8, s or "No source reference", wrap=True)
        r += 1
    r += 1
    by_stage: dict[str, list[RuleCheck]] = {}
    for c in checks:
        by_stage.setdefault(stage_key(c.stage_key) or "other", []).append(c)
    n = 0
    for sk in STAGE_KEYS + [k for k in by_stage if k not in STAGE_KEYS]:
        items = by_stage.get(sk, [])
        c0 = put(ck, r, 1, f"{LABELS.get(sk, sk.title())}   ({len(items)} checks, {sum(1 for c in items if c.outcome != 'pass')} not passed)")
        c0.font = Font(bold=True, color="FFFFFF")
        for j in range(1, len(cols) + 1):
            ck.cell(row=r, column=j).fill = HEAD_FILL2
        r += 1
        if not items:
            put(ck, r, 3, "No checks were evaluated for this stage")
            r += 1
        for c in items:
            n += 1
            f = finds_by_id.get(c.finding_id or "")
            disp = (f.disposition or {}) if f else {}
            decision = None
            if f and disp:
                decision = f.status.replace("_", " ").capitalize() + (", adjust" if disp.get("treatment") == "adjust" else "")
            row = [n, c.check_id, c.label, OUTCOME.get(c.outcome, c.outcome), c.value, c.reference, c.reason, _src(c.source_refs, docs),
                   c.finding_id, f.status.replace("_", " ") if f else None, decision, disp.get("by"), disp.get("at"), disp.get("reason")]
            for j, v in enumerate(row, 1):
                put(ck, r, j, v, wrap=j in (3, 5, 6, 7, 8, 14))
            ck.cell(row=r, column=4).fill = PatternFill("solid", fgColor=TONE.get(c.outcome, "FFFFFF"))
            r += 1
        r += 1
    ck.freeze_panes = "D2"

    # ------------------------------------------------------------ Findings & Changes
    fc = wb.create_sheet("Findings & Changes")
    header(fc, 1, ["Finding ID", "Stage", "Finding", "Severity", "Amount", "Original value", "Corrected value", "Status", "Treatment",
                   "Reviewer", "Reviewed at", "Reason", "Source"], [14, 26, 44, 10, 14, 30, 30, 16, 14, 18, 20, 40, 34])
    corr_by_out = {}
    for co in db.scalars(select(Correction).where(Correction.claim_id == cid).order_by(Correction.id)):
        corr_by_out.setdefault(co.ai_output_id, []).append(co)
    i = 2
    for f in finds:
        disp = f.disposition or {}
        row = [f.id, LABELS.get(stage_key(f.stage_key), f.stage_key), f.title, f.severity, f.amount, None, None,
               f.status.replace("_", " "), "Adjust settlement" if disp.get("treatment") == "adjust" else ("None" if disp else None),
               disp.get("by"), disp.get("at"), disp.get("reason"), _src(f.source_refs, docs)]
        for j, v in enumerate(row, 1):
            put(fc, i, j, v, wrap=j in (3, 12, 13))
        i += 1
    put(fc, i + 1, 1, "Corrections to extracted values (the machine value is kept; the correction is stored separately)").font = bold
    i += 2
    header(fc, i, ["Correction", "Record", "Field", "Original value", "Corrected value", "Reason", "By", "At"])
    i += 1
    for co in db.scalars(select(Correction).where(Correction.claim_id == cid).order_by(Correction.id)):
        u = users.get(co.user_id)
        for j, v in enumerate([co.id, co.entity, co.field, co.original_value, co.corrected_value, co.reason, u.name if u else co.user_id,
                               co.created_at], 1):
            put(fc, i, j, v, wrap=j in (4, 5, 6))
        i += 1
    fc.freeze_panes = "A2"

    # ------------------------------------------------------------ Calculation bridge
    cb = wb.create_sheet("Calculation bridge")
    if not calc:
        put(cb, 1, 1, "No calculation exists for this claim yet.")
    else:
        put(cb, 1, 1, "Calculation").font = bold
        put(cb, 1, 2, f"{calc.id} · {calc.kind} · status {calc.status} · rule set {calc.ruleset} · created {calc.created_at:%Y-%m-%d %H:%M}")
        header(cb, 3, ["Step", "Description", "Op", "Amount", "Running total", "Basis", "Source"], [7, 60, 6, 18, 18, 40, 34])
        for i, s in enumerate(calc.steps or [], 4):
            row = [s.get("n"), s.get("label"), s.get("op"), s.get("amount"), s.get("running"), s.get("basis"), _src(s.get("refs"), docs)]
            for j, v in enumerate(row, 1):
                put(cb, i, j, v, wrap=j in (2, 6))
            if isinstance(s.get("amount"), str):
                cb.cell(row=i, column=4).alignment = Alignment(horizontal="right")
        k = 5 + len(calc.steps or [])
        put(cb, k, 1, "Final comparison").font = bold
        for off, (a, b) in enumerate((calc.result or {}).items(), 1):
            put(cb, k + off, 2, str(a).replace("_", " ").capitalize())
            put(cb, k + off, 4, b if isinstance(b, (str, int, Decimal)) else as_text(b))
    buf = io.BytesIO()
    wb.save(buf)
    scope = {"claim": cid, "checks": len(checks), "documents": [{"id": d.id, "sha256": d.sha256, "type": d.effective_type}
                                                              for d in docs.values()], "generated_at": at.isoformat()}
    return buf.getvalue(), {"ruleset": ruleset, "scope": scope}


HEAD_FILL2 = PatternFill("solid", fgColor="3B4A6B")


def generate(db: Session, claim: Claim, user: User) -> tuple[ChecklistExport, bytes, bool]:
    """The checklist for this claim: the stored file when nothing changed since it was written, else a new write-once
    file. Returns (row, bytes, reused)."""
    fp = fingerprint(db, claim)
    for row in db.scalars(select(ChecklistExport).where(ChecklistExport.claim_id == claim.id, ChecklistExport.kind == "audit_checklist")
                          .order_by(ChecklistExport.created_at.desc())):
        p = storage.abs_path(row.path)  # on Blob: brought back when the folder lacks it
        if (row.scope or {}).get("fingerprint") == fp and p.exists() and hashlib.sha256(p.read_bytes()).hexdigest() == row.sha256:
            audit.record(db, "checklist.redownload", user=user, claim_id=claim.id, entity="checklist_export", entity_id=row.id,
                         after={"sha256": row.sha256}, reason="Unchanged claim: the stored snapshot was returned", rule_version=row.ruleset)
            db.commit()
            return row, p.read_bytes(), True
        break
    at = now()
    data, info = build(db, claim, user, at)
    eid = f"CKL-{uuid.uuid4().hex[:10].upper()}"
    rel = f"exports/checklists/{claim.id}/{eid}.xlsx"
    path = settings.storage_dir / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "xb") as fh:  # write-once: refuses to overwrite
        fh.write(data)
    storage.keep(rel)
    sha = hashlib.sha256(data).hexdigest()
    row = ChecklistExport(id=eid, claim_id=claim.id, kind="audit_checklist", path=rel, sha256=sha, ruleset=info["ruleset"],
                          scope={**info["scope"], "fingerprint": fp}, created_by=user.id, created_at=at)
    db.add(row)
    audit.record(db, "checklist.export", user=user, claim_id=claim.id, entity="checklist_export", entity_id=eid,
                 after={"sha256": sha, "checks": info["scope"]["checks"], "file": rel}, rule_version=info["ruleset"],
                 reason="Claim Audit Checklist snapshot generated")
    db.commit()
    return row, data, False
