"""Estimate findings export .xlsx (PRD v2.1 §23.2). One workbook for one claim and one estimate version: Summary, Addressed
findings, Open findings and Line items. A valid file is produced when there are zero Addressed findings. Every text cell is
typed as a string (`data_type = "s"`) so a value such as =1+1 never runs as a formula; money and other Decimals are written as
exact text, never as floats, so full precision survives (PRD §23.2 "retain full-precision numeric values")."""
from __future__ import annotations

import io
from datetime import date, datetime
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import OPEN_FINDING, Claim, Finding
from app.services.rules import estimate as est

HEAD_FILL = PatternFill("solid", fgColor="1F2A44")
HEAD_FONT = Font(bold=True, color="FFFFFF")
FINDING_COLS = ["Finding ID", "Rule", "Title", "Severity", "Status", "Treatment", "Line", "Value", "Reference", "Amount",
                "Decided by", "Decided at", "Reason", "Source", "Detail", "Origin"]
FINDING_W = [16, 12, 44, 10, 16, 12, 8, 14, 14, 14, 18, 20, 40, 22, 70, 9]
LINE_COLS = ["Version", "Line", "Room", "Description", "Qty", "Unit", "Unit price", "Tax", "O&P", "Total (RCV)", "Depreciation %",
             "Depreciation", "Depreciation type", "ACV", "Set aside", "Corrected fields", "Source"]
LINE_W = [8, 6, 24, 58, 10, 6, 12, 12, 12, 14, 12, 14, 16, 14, 9, 18, 22]


def put(ws, row: int, col: int, value, *, wrap: bool = False):
    """One cell. Strings are typed as strings; Decimals keep every digit as text; None leaves the cell empty."""
    c = ws.cell(row=row, column=col)
    if value is None:
        return c
    if isinstance(value, bool):
        c.value, c.data_type = ("Yes" if value else "No"), "s"
    elif isinstance(value, Decimal):
        c.value, c.data_type = format(value, "f"), "s"
        c.alignment = Alignment(horizontal="right")
    elif isinstance(value, int):
        c.value = value
    elif isinstance(value, float):
        c.value, c.data_type = repr(value), "s"
    elif isinstance(value, (datetime, date)):
        c.value, c.data_type = value.isoformat(sep=" ", timespec="seconds") if isinstance(value, datetime) else value.isoformat(), "s"
    else:
        c.value, c.data_type = str(value), "s"
    if wrap:
        c.alignment = Alignment(wrap_text=True, vertical="top")
    return c


def _head(ws, cols: list[str], widths: list[int], row: int = 1) -> None:
    for i, (h, w) in enumerate(zip(cols, widths), 1):
        c = put(ws, row, i, h)
        c.fill, c.font = HEAD_FILL, HEAD_FONT
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = ws.cell(row=row + 1, column=1)


def _src(refs: list | None) -> str | None:
    r = (refs or [None])[0]
    return None if not r else f"{r.get('document_id') or ''} p.{r.get('page') or '?'}"


def _finding_row(ws, row: int, f: Finding) -> None:
    d = f.disposition or {}
    data = f.data or {}
    vals = [f.id, data.get("rule") or f.code, f.title, f.severity, f.status, d.get("treatment"), data.get("line"),
            data.get("submitted"), data.get("reference"), f.amount, d.get("by"), d.get("at"), d.get("reason"), _src(f.source_refs),
            f.detail, f.origin]
    for i, v in enumerate(vals, 1):
        put(ws, row, i, v, wrap=i in (3, 13, 15))


def build(db: Session, claim: Claim, version: str | None = None) -> tuple[bytes, dict]:
    """The workbook bytes and a small summary {version, addressed, open, lines}."""
    vs = est.versions(db, claim)
    v = next((x for x in vs if x["label"] == version), None) if version else None
    v = v or (vs[-1] if vs else None)
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    fs = list(db.scalars(select(Finding).where(Finding.claim_id == claim.id, Finding.stage_key == "estimate").order_by(Finding.created_at)))
    addressed = [f for f in fs if f.status not in OPEN_FINDING]
    open_ = [f for f in fs if f.status in OPEN_FINDING]
    r = est.review(db, claim, v) if v else None
    t = r["totals"] if r else {}
    rows = [("Claim", claim.id), ("Insured", claim.insured_name), ("Estimate version", v["label"] if v else "No estimate"),
            ("Estimate document", v["document"].filename if v else None),
            ("Estimate ID", ((v["fields"].get("estimate_id") or {}).get("value") if v else None)),
            ("Rule configuration", est.CONFIG_VERSION), ("Addressed findings", len(addressed)), ("Open findings", len(open_)),
            ("Line items", len(v["lines"]) if v else 0)]
    for label, key in (("RCV", "rcv"), ("Recoverable depreciation", "rec_depreciation"), ("Non-recoverable depreciation", "nonrec_depreciation"),
                       ("Total depreciation", "depreciation"), ("ACV", "acv"), ("Overhead and profit", "op"), ("Sales tax", "sales_tax"),
                       ("Deductible", "deductible"), ("Net claim", "net_claim")):
        if t.get(key, {}).get("value") is not None:
            rows.append((label, Decimal(t[key]["value"])))
    if r and r["eol"]["status"] != "missing":
        rows.append(("Estimate of Loss (adjuster report)", Decimal(r["eol"]["value"])))
        rows.append(("Estimate of Loss check", {"match": "Matches on the same basis", "mismatch": "Differs on the same basis",
                                                "unable": "Unable to Verify"}[r["eol"]["status"]]))
    for i, (k, val) in enumerate(rows, 1):
        put(ws, i, 1, k).font = Font(bold=True)
        put(ws, i, 2, val)
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 52

    wa = wb.create_sheet("Addressed findings")
    _head(wa, FINDING_COLS, FINDING_W)
    if addressed:
        for i, f in enumerate(addressed, 2):
            _finding_row(wa, i, f)
    else:
        put(wa, 2, 1, "No findings have been addressed yet.").font = Font(italic=True)
    wo = wb.create_sheet("Open findings")
    _head(wo, FINDING_COLS, FINDING_W)
    if open_:
        for i, f in enumerate(open_, 2):
            _finding_row(wo, i, f)
    else:
        put(wo, 2, 1, "No open findings.").font = Font(italic=True)

    wl = wb.create_sheet("Line items")
    _head(wl, LINE_COLS, LINE_W)
    lines = r["version"]["lines"] if r else []
    for i, l in enumerate(lines, 2):
        vals = [v["label"], l["code"], l.get("room"), l["description"], l["qty"], l.get("unit"), l["unit_price"], l.get("tax"), l.get("op"),
                l["total"], l["dep_pct"], l["depreciation"],
                {"recoverable": "Recoverable ( )", "non_recoverable": "Non-recoverable < >"}.get(l.get("dep_kind") or "", "Not verified" if l["depreciation"] else None),
                l["acv"], bool(l.get("excluded")), ", ".join(l.get("corrected") or []) or None, _src(l["refs"])]
        for c, val in enumerate(vals, 1):
            put(wl, i, c, val, wrap=c == 4)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue(), {"version": v["label"] if v else None, "addressed": len(addressed), "open": len(open_), "lines": len(lines)}
