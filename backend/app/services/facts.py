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
    return _summary_rule(db, docs, res) if doc_type == "estimate" else res


def _summary_rule(db: Session, docs: dict[str, Document], res: dict[str, dict]) -> dict[str, dict]:
    """summary-v1 (SUMMARY_BLOCK, services/estsummary.py): an estimate's summary fields read from a room's totals row or
    a recap row are re-picked from its summary block, or left for a person. Each field is judged on its own document."""
    from app.modules.payments import estsummary

    if not estsummary.on():
        return res
    out = dict(res)
    for did in {f["document_id"] for f in res.values()}:
        mine = {k: f for k, f in res.items() if f["document_id"] == did}
        out.update(estsummary.apply(db, docs.get(did), mine))
    return out


def doc_fields(db: Session, d: Document) -> dict[str, dict]:
    """Fields of one document (corrections applied), e.g. one estimate version among several."""
    outs = db.scalars(select(AIOutput).where(AIOutput.document_id == d.id, AIOutput.output_type == "extraction",
                                             AIOutput.review_status != "superseded")).all()
    corr = corrections_for(db, [o.id for o in outs])
    users = {u.id: u for u in db.scalars(select(User))}
    res = {o.key: output_view(o, d, corr.get(o.id, []), users) for o in outs}
    return _summary_rule(db, {d.id: d}, res) if d.effective_type == "estimate" else res


def value(db: Session, claim_id: str, doc_type: str, name: str):
    f = fields(db, claim_id, doc_type).get(name)
    return f["value"] if f else None


MONEY_CELLS = ("unit_price", "total", "rcv", "acv", "amount")


def drawing_pages(db: Session, docs) -> set[tuple[str, int]]:
    """(document id, page number) of the drawings among these documents' pages: a floor-plan sketch is context for an
    estimate, never a table (vision/pagetext.is_drawing on the stored text, cite-v1)."""
    from app.services.docs import pages_of
    from app.vision.pagetext import drawing_page

    return {(d.id, p.number) for d in docs for p in pages_of(db, d) if drawing_page({"lines": p.lines})}


def sketch_pages(db: Session, d: Document) -> dict | None:
    """A document's drawing pages, for the screens' note that they are context, not lines (cite-v1):
    {"document_id", "pages" (real page numbers, also for a segment), "kind": "floor_plan" | "drawing"}; None if none."""
    from app.services.docs import pages_of
    from app.vision.pagetext import drawing_kind

    found = [(p.number, k) for p in pages_of(db, d) if (k := drawing_kind({"lines": p.lines}))]
    if not found:
        return None
    return {"document_id": d.id, "pages": [n for n, _ in found],
            "kind": "floor_plan" if any(k == "floor_plan" for _, k in found) else "drawing"}


def from_drawing(o: AIOutput, drawn: set[tuple[str, int]]) -> bool:
    """A row read only from drawing pages, with no amount: a sketch's label ("Tub/Shower", "Fridge"), not a line.
    The reader made 92 such rows from CLM-90010's sketch pages (30 Nov); one was flagged as out of scope. The stored
    output is kept; it is not listed, checked or added up as a line."""
    pages = {((r or {}).get("document_id") or o.document_id, (r or {}).get("page")) for r in o.source_refs or ()
             if isinstance(r, dict)}
    if not pages or not pages <= drawn:
        return False
    cells = o.content.get("cells") or {}
    return not any((c.get("value") if isinstance(c, dict) else c) for c in (cells.get(k) for k in MONEY_CELLS))


def printed_totals(db: Session, d: Document) -> list:
    """The printed totals a document's line items may add up to, for linekinds' tie-out: an estimate's line item total,
    it plus the sales tax, the RCV and the RCV less O&P (a report's TOTAL column may or may not carry the tax); an
    invoice's total."""
    from app.vision.grounding import to_decimal

    f = doc_fields(db, d)
    v = {k: to_decimal((f.get(k) or {}).get("value")) for k in ("line_item_total", "sales_tax", "rcv", "overhead_profit", "total")}
    out = [v["line_item_total"], v["rcv"], v["total"]]
    if v["line_item_total"] is not None and v["sales_tax"] is not None:
        out.append(v["line_item_total"] + v["sales_tax"])
    if v["rcv"] is not None and v["overhead_profit"] is not None:
        out.append(v["rcv"] - v["overhead_profit"])
    return [x for x in out if x is not None]


def kinds_of(db: Session, docs: dict[str, Document], outs: list[AIOutput]) -> dict[str, str]:
    """{output id: kind} for these table rows (services/linekinds.py, lines-v1): "line" or what the row really is (a
    recap row, a totals line, a sketch label ...). Read from the row's own cells and the printed text it cites."""
    from app.services import linekinds as lk
    from app.services.docs import pages_of
    from app.vision.pagetext import drawing_page

    by_doc: dict[str, list[AIOutput]] = {}
    for o in outs:
        by_doc.setdefault(o.document_id, []).append(o)
    out: dict[str, str] = {}
    for doc_id, group in by_doc.items():
        text, drawn = {}, set()
        for p in pages_of(db, docs[doc_id]):
            if drawing_page({"lines": p.lines}):
                drawn.add((doc_id, p.number))
            for ln in p.lines or []:
                text[ln.get("id")] = ln.get("text") or ""
        rows = []
        for o in group:
            refs = [r for r in o.source_refs or () if isinstance(r, dict)]
            # one cited line per text line: linekinds.flat reads it as before, cited_number sees where each line starts
            cited = "\n".join(text.get(i, "") for r in refs for i in r.get("lines") or [])
            rows.append((o.content.get("cells") or {}, cited, bool(drawn) and from_drawing(o, drawn)))
        kinds = [lk.row_kind(c, t, s) for c, t, s in rows]
        if any(k == "line" and not lk.numbered(c) for (c, _, _), k in zip(rows, kinds)):
            kinds = lk.classify(rows, printed_totals(db, docs[doc_id]))
        out.update({o.id: k for o, k in zip(group, kinds)})
    return out


# the priced tables lines-v1 sorts into lines and the rest; every other table (an adjuster report's damage items, a
# policy's clauses, an SOV's locations) is listed as read: its rows carry no amounts and are not line items
LINE_TABLES = {("estimate", "line_items"), ("invoice", "line_items")}


def _table_rows(db: Session, claim_id: str, doc_type: str, table: str):
    docs = {d.id: d for d in docs_of(db, claim_id, doc_type)}
    if not docs:
        return docs, [], {}
    outs = [o for o in db.scalars(select(AIOutput).where(AIOutput.document_id.in_(docs), AIOutput.output_type == "line_item",
                                                         AIOutput.review_status != "superseded"))
            if o.content.get("table") == table]
    return docs, outs, (kinds_of(db, docs, outs) if outs and (doc_type, table) in LINE_TABLES else {})


def set_aside(db: Session, claim_id: str, doc_type: str, table: str = "line_items") -> dict[str, dict[str, int]]:
    """{document id: {kind: rows}} of the rows that are not line items (lines-v1), for the screens' "not counted as
    lines" note. The rows are stored as read; they are only kept off the lists."""
    _, outs, kinds = _table_rows(db, claim_id, doc_type, table)
    out: dict[str, dict[str, int]] = {}
    for o in outs:
        k = kinds.get(o.id, "line")
        if k != "line":
            per = out.setdefault(o.document_id, {})
            per[k] = per.get(k, 0) + 1
    return out


def rows(db: Session, claim_id: str, doc_type: str, table: str = "line_items") -> list[dict]:
    """The line items of the claim's documents of this type: every row the reader made, except those lines-v1 sets
    aside as not line items (recap and totals rows, measurements, sketch labels, $0 rows ...; set_aside counts them)."""
    docs, outs, kinds = _table_rows(db, claim_id, doc_type, table)
    if not docs:
        return []
    res = []
    for o in sorted(outs, key=lambda x: (docs[x.document_id].uploaded_at, x.content.get("row", 0))):
        if kinds.get(o.id, "line") != "line":
            continue
        res.append({"output_id": o.id, "document_id": o.document_id, "document_name": docs[o.document_id].filename,
                    "row": o.content.get("row"), "cells": o.content.get("cells", {}), "cell_checks": o.content.get("cell_checks", {}),
                    "arith": o.content.get("arith", {}), "refs": refs_of(o), "confidence": o.confidence,
                    "needs_review": o.needs_review and o.review_status == "unreviewed", "review_status": o.review_status,
                    "method": o.content.get("method", "model"), "sheet_row": o.content.get("sheet_row")})
    return res
