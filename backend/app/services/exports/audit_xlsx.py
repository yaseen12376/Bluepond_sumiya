"""Export Audit Trail .xlsx (PRD v2.1 §15.5, §23.3). One workbook for the filter scope: Claim Summary, Audit Event Log
(every §15.5 column, one row per event, nothing collapsed) and Filters. Text is always written as a string cell so a
value such as =1+1 can never run as a formula; money and Decimals are written as exact text, never as floats."""
from __future__ import annotations

import io
import json
from collections import Counter
from datetime import date, datetime
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy.orm import Session

from app.models import Claim, Document, stage_key
from app.services.auth import role_label
from app.stages import label as stage_label

HEAD_FILL = PatternFill("solid", fgColor="1F2A44")
HEAD_FONT = Font(bold=True, color="FFFFFF")
TS_FMT = "yyyy-mm-dd hh:mm:ss"

EVENT_COLUMNS = ["Timestamp", "Claim", "Insured", "Stage", "Event", "Actor", "Actor type", "Role", "Entity", "Before",
                 "After", "Reason", "Model", "Rule version", "Config version", "Source reference", "Finding ID",
                 "Correlation ID", "Event ID"]
WIDTHS = [20, 12, 22, 26, 28, 20, 10, 14, 24, 38, 38, 36, 16, 14, 16, 34, 14, 18, 9]


def put(ws, row: int, col: int, value, *, fmt: str | None = None, wrap: bool = False):
    """Write one cell. Strings are forced to string type (no formula injection); Decimals keep every digit as text."""
    c = ws.cell(row=row, column=col)
    if value is None:
        return c
    if isinstance(value, bool):
        c.value = "Yes" if value else "No"
        c.data_type = "s"
    elif isinstance(value, Decimal):
        c.value = format(value, "f")
        c.data_type = "s"
        c.alignment = Alignment(horizontal="right")
    elif isinstance(value, int):
        c.value = value
    elif isinstance(value, float):
        c.value = repr(value)
        c.data_type = "s"
    elif isinstance(value, datetime):
        c.value = value
        c.number_format = fmt or TS_FMT
    elif isinstance(value, date):
        c.value = value
        c.number_format = "yyyy-mm-dd"
    else:
        c.value = str(value)
        c.data_type = "s"
    if wrap:
        c.alignment = Alignment(wrap_text=True, vertical="top")
    return c


def header(ws, row: int, names: list[str], widths: list[int] | None = None) -> None:
    for i, n in enumerate(names, 1):
        c = put(ws, row, i, n)
        c.fill, c.font = HEAD_FILL, HEAD_FONT
        c.alignment = Alignment(vertical="center", wrap_text=True)
        if widths:
            ws.column_dimensions[get_column_letter(i)].width = widths[i - 1]


def as_text(v) -> str | None:
    """A before/after payload as full text: scalars as printed, structures as compact JSON (Decimal strings stay exact)."""
    if v is None:
        return None
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False, default=str, sort_keys=True)
    return str(v)


def source_text(ref: dict | None, docs: dict[str, str]) -> str | None:
    if not ref:
        return None
    parts = []
    did = ref.get("document_id")
    if did:
        parts.append(docs.get(did) or did)
    if ref.get("page") is not None:
        parts.append(f"page {ref['page']}")
    for k in ("lines", "line", "row", "image", "bbox"):
        if ref.get(k) not in (None, "", []):
            parts.append(f"{k} {as_text(ref[k])}")
    return " · ".join(parts) or as_text(ref)


def event_row(e, claims: dict[str, Claim], docs: dict[str, str]) -> list:
    c = claims.get(e.claim_id or "")
    role = role_label(e.actor_role) if e.actor_role and e.actor_role != "system" else ("System" if e.actor_type == "system" else e.actor_role)
    ent = " ".join(x for x in (e.entity, e.entity_id) if x) or None
    return [e.at, e.claim_id, c.insured_name if c else None, stage_label(stage_key(e.stage_key)) if e.stage_key else None,
            e.action, e.actor_name, e.actor_type or ("system" if e.actor_role == "system" else "user"), role, ent,
            as_text(e.before), as_text(e.after), e.reason, e.model, e.rule_version, e.config_version,
            source_text(e.source_ref, docs), e.finding_id, e.correlation_id, e.id]


def build(db: Session, events: list, filters: dict, exporter, exported_at: datetime) -> bytes:
    """events: AuditEvent rows in the order to show them (already limited to the user's permitted scope)."""
    claim_ids = {e.claim_id for e in events if e.claim_id}
    claims = {c.id: c for c in db.query(Claim).filter(Claim.id.in_(claim_ids))} if claim_ids else {}
    doc_ids = {(e.source_ref or {}).get("document_id") for e in events if isinstance(e.source_ref, dict)} - {None}
    docs = {d.id: d.filename for d in db.query(Document).filter(Document.id.in_(doc_ids))} if doc_ids else {}

    wb = Workbook()
    # ---- Claim Summary
    ws = wb.active
    ws.title = "Claim Summary"
    header(ws, 1, ["Claim", "Insured", "Status", "Events", "User events", "System events", "First event", "Last event",
                   "Corrections / changes", "Finding events", "Approvals / settlement events"],
           [14, 26, 18, 9, 11, 13, 20, 20, 20, 14, 26])
    by_claim: dict[str, list] = {}
    for e in events:
        by_claim.setdefault(e.claim_id or "(no claim)", []).append(e)
    r = 2
    for cid in sorted(by_claim):
        ev = by_claim[cid]
        c = claims.get(cid)
        acts = Counter(e.action for e in ev)
        put(ws, r, 1, cid)
        put(ws, r, 2, c.insured_name if c else None)
        put(ws, r, 3, c.status.replace("_", " ").title() if c else None)
        put(ws, r, 4, len(ev))
        put(ws, r, 5, sum(1 for e in ev if (e.actor_type or "user") == "user"))
        put(ws, r, 6, sum(1 for e in ev if e.actor_type == "system"))
        put(ws, r, 7, min(e.at for e in ev))
        put(ws, r, 8, max(e.at for e in ev))
        put(ws, r, 9, sum(n for a, n in acts.items() if "correct" in a or "change" in a or "update" in a))
        put(ws, r, 10, sum(n for a, n in acts.items() if a.startswith("finding")))
        put(ws, r, 11, sum(n for a, n in acts.items() if a.startswith(("approval", "settlement", "payment", "calculation"))))
        r += 1
    put(ws, r + 1, 1, "Total events")
    put(ws, r + 1, 4, len(events))
    ws.freeze_panes = "A2"

    # ---- Audit Event Log (oldest first inside the file so the sequence reads in order)
    lg = wb.create_sheet("Audit Event Log")
    header(lg, 1, EVENT_COLUMNS, WIDTHS)
    for i, e in enumerate(sorted(events, key=lambda x: (x.claim_id or "", x.at, x.id)), 2):
        for j, v in enumerate(event_row(e, claims, docs), 1):
            put(lg, i, j, v, wrap=j in (10, 11, 12, 16))
    lg.freeze_panes = "C2"
    lg.auto_filter.ref = f"A1:{get_column_letter(len(EVENT_COLUMNS))}{max(len(events) + 1, 2)}"

    # ---- Filters
    fs = wb.create_sheet("Filters")
    header(fs, 1, ["Item", "Value"], [26, 70])
    rows = [("Exported by", f"{exporter.name} ({role_label(exporter.role)})"), ("Exported at", exported_at),
            ("Events in file", len(events)), ("Claims in file", len(by_claim))]
    for k, lab in (("claims", "Claim(s)"), ("date_from", "From date"), ("date_to", "To date"), ("stage", "Stage"),
                   ("action", "Event type"), ("actor", "Actor"), ("status", "Status")):
        v = filters.get(k)
        if isinstance(v, (list, tuple)):
            v = ", ".join(map(str, v))
        rows.append((lab, v if v not in (None, "") else "All"))
    for i, (k, v) in enumerate(rows, 2):
        put(fs, i, 1, k)
        put(fs, i, 2, v)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
