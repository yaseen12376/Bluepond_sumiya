"""Final claim report (PDF) and claim pack (ZIP) for closure (PRD 5.9, AC-053).

The report states the decisions people made and the calculation they approved; the pack adds the full record behind
them: documents with their hashes, AI outputs with sources, corrections, decisions, findings, calculations,
approvals, payments and the append-only audit trail. Files are written once under storage/reports/<claim> and their
sha256 goes into the audit event that records them.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import zipfile
from decimal import Decimal
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import CondPageBreak, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import now
from app.models import (PACKET, STAGES, AIOutput, Approval, AuditEvent, Calculation, Claim, Correction, Decision, Finding, Payment,
                        User)
from app.services.docs import ordered
from app.services import storage
from app.services.rules import coverage as cov_rules

INK = colors.HexColor("#0f1b2d")
MUTED = colors.HexColor("#5b6678")
RULE = colors.HexColor("#d9dee7")
TINT = colors.HexColor("#f3f5f9")
LABELS = dict(STAGES)
STATUS = {"accepted": "Accepted", "rejected": "Rejected", "waived": "Waived", "resolved": "Resolved", "open": "Open",
          "under_review": "Under review", "unable_to_verify": "Unable to verify", "not_applicable": "Not applicable"}


def report_dir(claim_id: str) -> Path:
    p = settings.storage_dir / "reports" / claim_id
    p.mkdir(parents=True, exist_ok=True)
    return p


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def rel(p: Path) -> str:
    return p.relative_to(settings.storage_dir).as_posix()


def money(v) -> str:
    if v in (None, ""):
        return "-"
    d = Decimal(str(v))
    return ("-" if d < 0 else "") + f"{abs(d):,.2f}"


def _styles():
    ss = getSampleStyleSheet()
    base = ParagraphStyle("b", parent=ss["Normal"], fontName="Helvetica", fontSize=8.6, leading=11.4, textColor=INK)
    return {
        "title": ParagraphStyle("t", parent=base, fontName="Helvetica-Bold", fontSize=17, leading=21, spaceAfter=2),
        "sub": ParagraphStyle("s", parent=base, textColor=MUTED, fontSize=8.6),
        "h": ParagraphStyle("h", parent=base, fontName="Helvetica-Bold", fontSize=10.5, leading=14, spaceBefore=12, spaceAfter=5),
        "b": base, "small": ParagraphStyle("sm", parent=base, fontSize=7.4, leading=9.6, textColor=MUTED),
        "cell": ParagraphStyle("c", parent=base, fontSize=7.8, leading=10),
        "cellb": ParagraphStyle("cb", parent=base, fontName="Helvetica-Bold", fontSize=7.8, leading=10),
    }


def _table(rows: list[list], widths: list[float], st: dict, money_cols: tuple[int, ...] = (), bold_last: bool = False) -> Table:
    data = [[Paragraph(str(c), st["cellb"] if r == 0 else st["cell"]) if not isinstance(c, Paragraph) else c
             for c in row] for r, row in enumerate(rows)]
    t = Table(data, colWidths=widths, repeatRows=1)
    style = [("LINEBELOW", (0, 0), (-1, 0), 0.6, INK), ("LINEBELOW", (0, 1), (-1, -1), 0.3, RULE),
             ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
             ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    for c in money_cols:
        style.append(("ALIGN", (c, 0), (c, -1), "RIGHT"))
    if bold_last:
        style += [("BACKGROUND", (0, -1), (-1, -1), TINT), ("LINEABOVE", (0, -1), (-1, -1), 0.6, INK)]
    t.setStyle(TableStyle(style))
    return t


def _right(text: str, st: dict, bold: bool = False) -> Paragraph:
    return Paragraph(text, ParagraphStyle("r", parent=st["cellb"] if bold else st["cell"], alignment=2))


def _h(text: str, st: dict) -> list:
    """Section heading. Starts a new page when little room is left, so a heading never sits alone at a page foot."""
    return [CondPageBreak(1.3 * inch), Paragraph(text, st["h"])]


def _subject_names(db: Session, claim: Claim) -> dict[str, str]:
    """Readable names for decision subjects, from the items the coverage screen lists: "photo:microbial" reads
    "Possible microbial growth" and "item:DMG-03" reads "DMG-03 LVP flooring"."""
    return {i["subject"]: " ".join(x for x in (i.get("item_id"), i.get("label")) if x) or i["subject"]
            for i in cov_rules.build(db, claim)["items"]}


def build_report(db: Session, claim: Claim, view: dict) -> Path:
    """`view` is the settlement view the screen shows (calculation, approvals, payments, checklist). Times are UTC."""
    st = _styles()
    users = {u.id: u for u in db.scalars(select(User))}
    at = now()
    out = report_dir(claim.id) / f"final_report_{at:%Y%m%d_%H%M%S}.pdf"
    doc = SimpleDocTemplate(str(out), pagesize=LETTER, leftMargin=0.7 * inch, rightMargin=0.7 * inch, topMargin=0.65 * inch,
                            bottomMargin=0.7 * inch, title=f"Final claim report {claim.id}", author="Claim review workbench")
    calc = view.get("calculation") or {}
    res = calc.get("result") or {}
    story = [Paragraph(f"Final claim report · {claim.id}", st["title"]),
             Paragraph(f"{claim.insured_name or ''} · {claim.property_address or ''}", st["sub"]),
             Paragraph(f"Policy {claim.policy_number or '-'} · {claim.carrier or ''} · loss {claim.loss_date or '-'} "
                       f"({claim.loss_type or '-'}) · generated {at:%d %b %Y %H:%M} UTC · rule set {settings.ruleset}", st["sub"]),
             Spacer(1, 8)]

    # settlement derivation
    story += _h("Settlement", st)
    if calc:
        rows = [["#", "Component", "Basis", "Amount", "Running"]]
        for s in calc.get("steps") or []:
            if s["op"] == "info":
                rows.append([s["n"], s["label"], s["basis"], "Included", ""])
                continue
            amt = money(s["amount"])
            rows.append([s["n"], s["label"], s["basis"], ("- " if s["op"] == "-" else "") + amt, money(s["running"])])
        story.append(_table(rows, [0.3 * inch, 2.2 * inch, 2.6 * inch, 0.95 * inch, 0.95 * inch], st, (3, 4), bold_last=True))
        story.append(Spacer(1, 4))
        story.append(Paragraph(f"Recommended net <b>{res.get('currency', 'USD')} {money(res.get('net'))}</b>. Recoverable depreciation "
                               f"of {money(res.get('recoverable_depreciation_held'))} is held until repairs are documented. "
                               f"{res.get('method', '')}. Calculation {calc.get('id')} ({calc.get('status')}), "
                               f"{calc.get('created_at', '')[:16].replace('T', ' ')} UTC.", st["b"]))
    else:
        story.append(Paragraph("No settlement calculation was approved for this claim.", st["b"]))

    # Statement of Loss and settlement letter (PRD v2.1 §13, §14.1, §23.5)
    sol, letter = view.get("sol") or {}, view.get("letter")
    if sol.get("latest") or letter:
        story += _h("Statement of Loss and settlement letter", st)
        lat = sol.get("latest")
        rows = [["Document", "Reference", "Net payable", "Note"]]
        if lat:
            rows.append(["Statement of Loss " + lat["label"], lat.get("sol_number") or lat["filename"], money(lat["net"]),
                         (sol.get("ambiguity") or "latest version") + f"; {sol['counts']['flag']} flag, {sol['counts']['review']} review"])
        if letter:
            diff = letter.get("difference_vs_sol")
            rows.append(["Settlement letter", letter.get("number") or letter["filename"], money(letter["net"]),
                         f"gross {money(letter['gross'])}; difference from the SOL net {money(diff)}" if diff not in (None, "0.00") else "agrees with the SOL net"])
        story.append(_table(rows, [1.7 * inch, 1.5 * inch, 1.0 * inch, 2.8 * inch], st, (2,)))

    # approvals
    story += _h("Approvals", st)
    chain = calc.get("approvals") or []
    if chain:
        rows = [["Level", "Step", "Decision", "By", "When (UTC)", "Comment", "Authority rule"]]
        for a in chain:
            rows.append([a["level"], a["label"], a["status_label"], a.get("by") or "-", (a.get("decided_at") or "")[:16].replace("T", " "),
                         a.get("comment") or "", a.get("authority_rule") or ""])
        story.append(_table(rows, [0.4 * inch, 1.05 * inch, 0.7 * inch, 0.95 * inch, 0.85 * inch, 1.5 * inch, 1.55 * inch], st))
    else:
        story.append(Paragraph("No approval chain recorded.", st["b"]))

    # payment
    story += _h("Payment", st)
    pays = view.get("payments") or []
    if pays:
        rows = [["Request", "Payee", "Amount", "Status", "External reference", "Paid on", "Evidence"]]
        for p in pays:
            rows.append([p["payment_ref"], p.get("payee") or "-", f"{p.get('currency') or 'USD'} {money(p['amount'])}", p["status_label"],
                         p.get("external_ref") or "-", p.get("paid_on") or "-", p.get("note") or ""])
        story.append(_table(rows, [1.05 * inch, 1.1 * inch, 0.95 * inch, 0.75 * inch, 1.25 * inch, 0.7 * inch, 1.2 * inch], st, (2,)))
    else:
        story.append(Paragraph(view.get("non_payment_reason") or "No settlement payment recorded.", st["b"]))

    # decisions
    decs = db.scalars(select(Decision).where(Decision.claim_id == claim.id, Decision.superseded.is_(False))
                      .order_by(Decision.stage_key, Decision.id)).all()
    if decs:
        names = _subject_names(db, claim)
        story += _h("Reviewer decisions", st)
        rows = [["Stage", "Item", "Decision", "Rationale", "By"]]
        for d in decs:
            u = users.get(d.user_id)
            rows.append([LABELS.get(d.stage_key, d.stage_key), names.get(d.subject) or d.subject.split(":", 1)[-1],
                         d.decision.replace("_", " ").capitalize(), d.rationale or "", u.name if u else d.user_id])
        story.append(_table(rows, [1.0 * inch, 1.2 * inch, 0.9 * inch, 2.8 * inch, 1.1 * inch], st))

    # exceptions and leakage. A rule result the rules retired themselves (its condition went away, or a later pass
    # raised it again under a new key) is not a reviewer decision: the claim pack keeps it, this report leaves it out.
    fs = db.scalars(select(Finding).where(Finding.claim_id == claim.id).order_by(Finding.stage_key, Finding.created_at)).all()
    retired = [f for f in fs if f.status == "resolved" and (f.disposition or {}).get("by") == "system"]
    fs = [f for f in fs if f not in retired]
    money_fs = [f for f in fs if f.stage_key in ("estimate", "supporting") and f.amount is not None]
    if money_fs:
        story += _h("Estimate and invoice variances", st)
        rows = [["Stage", "Variance", "Amount", "Status", "Reviewer note"]]
        for f in money_fs:
            d = f.disposition or {}
            rows.append([LABELS.get(f.stage_key, f.stage_key), f.title, money(d.get("amount") or f.amount), STATUS.get(f.status, f.status),
                         (f"{d.get('by')}: " if d.get("by") and d.get("by") != "system" else "") + (d.get("reason") or "")])
        story.append(_table(rows, [0.95 * inch, 2.75 * inch, 0.8 * inch, 0.7 * inch, 1.8 * inch], st, (2,)))
        story.append(Spacer(1, 3))
        story.append(Paragraph("Variances are potential until a reviewer confirms them; only confirmed estimate variances "
                               "are deducted in the settlement.", st["small"]))
    counts: dict[str, int] = {}
    for f in fs:
        counts[f.status] = counts.get(f.status, 0) + 1
    story += _h("Exceptions", st)
    line = ", ".join(f"{n} {STATUS.get(k, k).lower()}" for k, n in sorted(counts.items())) or "None raised"
    if retired:
        line += (f". {len(retired)} earlier rule result{'s' if len(retired) > 1 else ''} retired by the rules "
                 f"{'are' if len(retired) > 1 else 'is'} kept in the claim pack (findings.json)")
    story.append(Paragraph(line + ".", st["b"]))

    # closure checklist. The view was read before this report existed, so its report line describes the previous
    # report (or none): this document is the current one.
    chk = (view.get("closure") or {}).get("checklist") or []
    if chk:
        story += _h("Closure checklist", st)
        rows = [["Check", "Result", "Detail"]]
        for c in chk:
            if c["key"] == "report":
                rows.append([c["label"], "Met", f"This report, generated {at:%Y-%m-%d %H:%M} UTC"])
            else:
                rows.append([c["label"], "Met" if c["ok"] else "Not met", c.get("detail") or ""])
        story.append(KeepTogether(_table(rows, [2.0 * inch, 0.7 * inch, 4.3 * inch], st)))

    # documents
    # files as received, each split file followed by the documents found inside it (their pages, not a hash of their own)
    docs = [d for d in ordered(list(claim.documents)) if d.status not in ("duplicate", "retired")]

    def _type(d) -> str:
        t = d.effective_type or "unclassified"
        return f"file split into {sum(k.parent_id == d.id for k in docs)} parts" if t == PACKET else t.replace("_", " ")

    rows = [["Document", "Type", "Pages", "SHA-256"]] + [
        [("    " if d.is_segment else "") + d.filename, _type(d), d.page_count,
         f"part of the file above, pp. {d.page_from}-{d.page_to}" if d.is_segment else d.sha256[:20] + "…"] for d in docs]
    story += _h("Documents on file", st)
    story.append(_table(rows, [2.7 * inch, 1.3 * inch, 0.5 * inch, 2.5 * inch], st))
    story.append(Spacer(1, 10))
    story.append(Paragraph("AI proposes, rules validate, people decide. Extracted values cite their source pages; the claim pack "
                           "holds the full audit trail, corrections and decision history. Photo observations describe "
                           "visible damage only and authenticity checks are review signals, not conclusions.", st["small"]))

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(MUTED)
        canvas.drawString(0.7 * inch, 0.45 * inch, f"{claim.id} · final claim report · {settings.ruleset} · {METHOD_NOTE}")
        canvas.drawRightString(LETTER[0] - 0.7 * inch, 0.45 * inch, f"Page {d.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    storage.keep(out)  # on Blob: written once here, uploaded
    return out


METHOD_NOTE = "Demo methodology, pending carrier approval"


FORMULA_START = ("=", "+", "-", "@", chr(9), chr(13))  # a cell starting with these (or tab / CR) can run as a formula


def cell(v) -> str:
    """CSV cell: a leading = + - @ (or tab/CR) gets a quote so a spreadsheet never runs typed text as a formula."""
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in FORMULA_START else s


def _rows_csv(header: list[str], rows: list[list]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    w.writerows([[cell(x) for x in r] for r in rows])
    return buf.getvalue()


def _dump(v) -> str:
    return json.dumps(v, indent=1, default=str, ensure_ascii=False)


def build_pack(db: Session, claim: Claim, view: dict, report_path: Path) -> Path:
    out = report_dir(claim.id) / f"claim_pack_{claim.id}_{now():%Y%m%d_%H%M%S}.zip"
    users = {u.id: u.name for u in db.scalars(select(User))}
    docs = sorted(claim.documents, key=lambda d: d.uploaded_at)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(report_path, "final_report.pdf")
        z.writestr("summary.json", _dump({"claim_id": claim.id, "generated_at": now().isoformat(), "ruleset": settings.ruleset,
                                          "settlement": view.get("calculation"), "payments": view.get("payments"),
                                          "closure": view.get("closure"), "report_sha256": sha256(report_path)}))
        z.writestr("audit_trail.csv", _rows_csv(
            ["id", "at", "actor", "role", "action", "entity", "entity_id", "reason", "before", "after"],
            [[a.id, a.at.isoformat(), a.actor_name, a.actor_role, a.action, a.entity, a.entity_id, a.reason or "",
              _dump(a.before) if a.before is not None else "", _dump(a.after) if a.after is not None else ""]
             for a in db.scalars(select(AuditEvent).where(AuditEvent.claim_id == claim.id).order_by(AuditEvent.id))]))
        z.writestr("decisions.json", _dump([{"stage": d.stage_key, "subject": d.subject, "decision": d.decision, "rationale": d.rationale,
                                             "by": users.get(d.user_id, d.user_id), "superseded": d.superseded, "refs": d.source_refs}
                                            for d in db.scalars(select(Decision).where(Decision.claim_id == claim.id).order_by(Decision.id))]))
        z.writestr("findings.json", _dump([{"id": f.id, "stage": f.stage_key, "code": f.code, "severity": f.severity, "title": f.title,
                                            "detail": f.detail, "amount": f.amount, "status": f.status, "disposition": f.disposition,
                                            "rule_version": f.rule_version, "refs": f.source_refs}
                                           for f in db.scalars(select(Finding).where(Finding.claim_id == claim.id).order_by(Finding.created_at))]))
        calcs = db.scalars(select(Calculation).where(Calculation.claim_id == claim.id).order_by(Calculation.created_at)).all()
        z.writestr("calculations.json", _dump([{"id": c.id, "status": c.status, "ruleset": c.ruleset, "created_by": users.get(c.created_by),
                                                "created_at": c.created_at, "inputs": c.inputs, "steps": c.steps, "result": c.result,
                                                "approvals": [{"level": a.level, "label": a.label, "status": a.status, "by": users.get(a.user_id),
                                                               "comment": a.comment, "decided_at": a.decided_at, "amount": a.amount,
                                                               "authority_rule": a.authority_rule}
                                                              for a in db.scalars(select(Approval).where(Approval.calculation_id == c.id)
                                                                                  .order_by(Approval.level))]} for c in calcs]))
        z.writestr("payments.json", _dump([{"id": p.id, "kind": p.kind, "payment_ref": p.payment_ref, "amount": p.amount, "currency": p.currency,
                                            "payee": p.payee, "status": p.status, "external_ref": p.external_ref, "paid_on": p.paid_on,
                                            "evidence_document_id": p.evidence_document_id, "note": p.note,
                                            "recorded_by": users.get(p.recorded_by), "confirmed_by": users.get(p.confirmed_by),
                                            "created_at": p.created_at, "confirmed_at": p.confirmed_at}
                                           for p in db.scalars(select(Payment).where(Payment.claim_id == claim.id).order_by(Payment.created_at))]))
        outs = db.scalars(select(AIOutput).where(AIOutput.claim_id == claim.id).order_by(AIOutput.created_at)).all()
        z.writestr("ai_outputs.json", _dump([{"id": o.id, "document_id": o.document_id, "stage": o.stage_key, "type": o.output_type,
                                              "key": o.key, "content": o.content, "confidence": o.confidence, "refs": o.source_refs,
                                              "model": o.model_metadata, "review_status": o.review_status} for o in outs]))
        z.writestr("corrections.json", _dump([{"output_id": c.ai_output_id, "entity": c.entity, "field": c.field, "original": c.original_value,
                                               "corrected": c.corrected_value, "reason": c.reason, "by": users.get(c.user_id),
                                               "at": c.created_at}
                                              for c in db.scalars(select(Correction).where(Correction.claim_id == claim.id).order_by(Correction.id))]))
        # PRD v2.1 §23.5: SOL, letter, estimate versions and invoices as structured records
        from app.services.rules import estimate as est_rules
        from app.services.rules import financial as fin_rules
        from app.services.rules import sol as sol_rules

        sb = sol_rules.build(db, claim)
        z.writestr("statement_of_loss.json", _dump({"latest": sb["latest"], "versions": sb["versions"], "bridge": sb["bridge"],
                                                    "ambiguity": sb["ambiguity"], "participation": sb["participation"]}))
        z.writestr("settlement_letter.json", _dump(sb["letter"]))
        z.writestr("estimate_versions.json", _dump([{"label": v["label"], "document_id": v["document"].id,
                                                      "header": {k: est_rules.money(est_rules.hval(v, k)) for k, _ in est_rules.HEADER},
                                                      "lines": len(v["lines"])} for v in est_rules.versions(db, claim)]))
        z.writestr("invoices.json", _dump([{"document_id": i["document"].id, "number": i["number"], "vendor": i["vendor"],
                                             "date": i["date"], "total": i["total"], "lines": len(i["lines"])}
                                            for i in fin_rules.invoices(db, claim)]))
        manifest = []
        for d in docs:
            if d.is_segment:  # a page range of a file already in the pack: listed, not copied again
                manifest.append([d.id, d.filename, d.effective_type, d.status, "", d.page_count,
                                 f"pages {d.page_from}-{d.page_to} of document {d.parent_id}"])
                continue
            name = f"documents/{(d.effective_type or 'unclassified')}/{d.id}_{Path(d.filename).name}"
            try:
                z.write(storage.abs_path(d.storage_path), name)
                manifest.append([d.id, d.filename, d.effective_type, d.status, d.sha256, d.page_count, name])
            except (OSError, ValueError):
                manifest.append([d.id, d.filename, d.effective_type, d.status, d.sha256, d.page_count, "missing from storage"])
        z.writestr("documents/manifest.csv", _rows_csv(["id", "filename", "type", "status", "sha256", "pages", "path"], manifest))
        z.writestr("README.txt", f"Claim pack for {claim.id}, generated {now():%Y-%m-%d %H:%M} UTC under rule set "
                                 f"{settings.ruleset}.\nfinal_report.pdf is the closure report. audit_trail.csv is the append-only "
                                 "event log. Documents are the original uploads; their sha256 is in documents/manifest.csv.\n")
    storage.keep(out)  # on Blob: written once here, uploaded
    return out
