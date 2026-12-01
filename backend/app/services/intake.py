"""Files into a claim: what a file is (sniff), how it becomes a Document (register), and the reading copy of an
email, spreadsheet or Word file (reading_copy) that the viewer, citations and extraction then use like a PDF.

Email attachments become child documents of the email (parent_id = the email; unlike a segment they have their own
bytes and pages) and each goes through intake like an upload. A statement of values (SOV) in a spreadsheet is read by
rules (app.intake.sheets): its outputs carry the sheet row of every value and need no model."""
from __future__ import annotations

import hashlib
import io
import re
import zipfile
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import filetype
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.db import new_id, now
from app.intake import mail, sheets, word
from app.models import AIOutput, Claim, Document, User
from app.services import audit, storage
from app.services.docs import children
from app.services.jobs import enqueue

MAX_BYTES = 60 * 1024 * 1024
MAX_DEPTH = 3  # an email attached to an email attached to an email ...
SOV_VERSION = "sov-v1"
BINARY = {"application/pdf": "pdf", "image/jpeg": "image", "image/png": "image", "image/webp": "image", "image/tiff": "image",
          "image/heic": "image", "image/bmp": "image"}
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
EML = "message/rfc822"
CSV = "text/csv"
COPY_KINDS = ("email", "sheet", "docx")  # read through a reading copy
OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
OLE_HINT = {".msg": "an Outlook .msg file: save the email as .eml (for example forward it as an attachment and save that) "
                    "and upload the .eml",
            ".doc": "an older Word file: save it as .docx or PDF", ".xls": "an older Excel file: save it as .xlsx or .csv"}
_EMAIL_KEYS = ("from:", "to:", "subject:", "date:", "received:", "mime-version:", "message-id:", "return-path:", "content-type:")


class Unsupported(ValueError):
    """A file intake cannot read; the message says what it is and what to do instead."""


def _zip_names(data: bytes) -> list[str]:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            return z.namelist()
    except (zipfile.BadZipFile, OSError):
        return []


def looks_like_email(data: bytes) -> bool:
    head = data[:16384].decode("latin-1", "replace")
    return sum(1 for ln in head.splitlines()[:120] if ln.lower().startswith(_EMAIL_KEYS)) >= 3


def sniff(data: bytes, filename: str = "", content_type: str | None = None) -> tuple[str, str]:
    """(mime, kind) of a file: kind is pdf | image | email | sheet | docx. Raises Unsupported."""
    ext = Path(filename or "").suffix.lower()
    g = filetype.guess(data)
    mime = g.mime if g else (content_type or "")
    if mime in BINARY:
        return mime, BINARY[mime]
    if data[:4] == b"PK\x03\x04":
        names = set(_zip_names(data))
        if "word/document.xml" in names:
            return DOCX, "docx"
        if "xl/workbook.xml" in names:
            return XLSX, "sheet"
        raise Unsupported("a ZIP archive or an Office file other than Word or Excel: upload the files inside it, or a PDF")
    if data[:8] == OLE:
        raise Unsupported(OLE_HINT.get(ext, "an older or encrypted Office file: save it as .docx, .xlsx or PDF"))
    if ext == ".eml" or content_type == EML or not ext:
        if looks_like_email(data):
            return EML, "email"
        if ext == ".eml":
            raise Unsupported("not a readable email: the file has no email headers")
    if (ext in (".csv", ".tsv") or content_type in (CSV, "text/tab-separated-values")) and b"\x00" not in data[:4096]:
        return CSV, "sheet"
    raise Unsupported(f"unsupported type {mime or ext or 'unknown'} (PDF, image, email, Word or Excel expected)")


def dedupe_pool(db: Session, claim_id: str) -> dict[str, Document]:
    """sha256 -> the document a new identical file repeats (retired, failed and repeat documents never count)."""
    docs = db.scalars(select(Document).where(Document.claim_id == claim_id).order_by(Document.uploaded_at)).all()
    out: dict[str, Document] = {}
    for d in docs:
        if d.status not in ("retired", "failed", "duplicate"):
            out.setdefault(d.sha256, d)
    return out


def register(db: Session, claim: Claim, filename: str, data: bytes, *, user: User | None = None, parent: Document | None = None,
             source: dict | None = None, sniffed: tuple[str, str] | None = None, pool: dict[str, Document] | None = None,
             order: int = 0) -> Document:
    """A new Document for the file (a repeat of an identical file is kept and marked), and its ingest job."""
    mime, kind = sniffed or sniff(data, filename)
    sha, rel = storage.save_original(data, filename or "upload")
    pool = dedupe_pool(db, claim.id) if pool is None else pool
    dup = pool.get(sha)
    d = Document(id=new_id("DOC"), claim_id=claim.id, filename=(filename or "upload")[:250], sha256=sha, mime=mime, size=len(data),
                 kind=kind, storage_path=rel, uploaded_by=user.id if user else (parent.uploaded_by if parent else None),
                 status="duplicate" if dup else "uploaded", duplicate_of=dup.id if dup else None,
                 status_detail=f"Identical to {dup.filename}"[:300] if dup else None, parent_id=parent.id if parent else None,
                 source=source)
    if parent is not None:
        d.uploaded_at = now() + timedelta(microseconds=order)
    db.add(d)
    db.flush()
    pool.setdefault(sha, d)
    figure = (source or {}).get("channel") == "figure"
    after = {"filename": d.filename, "sha256": sha, "size": d.size, "kind": kind, "duplicate_of": d.duplicate_of}
    if parent is not None:
        after["parent_id" if figure else "email_id"] = parent.id
    event = "document.figure_filed" if figure else "document.attachment_filed" if parent is not None else "document.uploaded"
    audit.record(db, event, user=user, claim_id=claim.id, entity="document", entity_id=d.id, after=after,
                 actor=None if user else "intake")
    if not dup:
        enqueue(db, "ingest", claim.id, d.id, message="Waiting to read pages", priority=3)
    return d


# ---------- reading copies ----------

def reading_copy(doc: Document) -> tuple[Path, str, dict, dict]:
    """(copy path, its storage path, facts for doc.meta, objects for the next step) for an email, sheet or Word file."""
    src = storage.abs_path(doc.storage_path)
    dst, rel = storage.derived_path(doc.id, "copy.pdf")
    data = src.read_bytes()
    if doc.kind == "email":
        p = mail.parse(data)
        dst.write_bytes(mail.reading_copy(p))
        info = {"email": {**p.headers, "body_type": p.body_type, "body_chars": len(p.body), "attachments": len(p.attachments),
                          "inline_images_skipped": p.skipped_inline, "other_parts_skipped": p.skipped_other}}
        return dst, rel, info, {"parsed": p}
    if doc.kind == "sheet":
        shs = sheets.read_csv(data) if doc.mime == CSV else sheets.read_xlsx(data)
        sov = sheets.find_sov(shs)
        if sov:  # the SOV sheet first, so its rows are the first "R<n> |" lines of the copy
            shs = sorted(shs, key=lambda s: s.name != sov.sheet)
        dst.write_bytes(sheets.reading_copy(doc.filename, shs, sov))
        info = {"sheet": {"sheets": len(shs), "hidden_sheets": sum(s.hidden for s in shs), "rows": sum(len(s.rows) for s in shs),
                          "cells": sum(1 for s in shs for r in s.rows for v in r if v), "sov": sov.summary() if sov else None,
                          "reader": "csv" if doc.mime == CSV else "openpyxl"}}
        return dst, rel, info, {"sov": sov}
    if doc.kind == "docx":
        made = word.reading_copy(src, dst, doc.filename, settings.docx_renderer)
        return dst, rel, {"docx": made}, {}
    raise ValueError(f"no reading copy for kind {doc.kind}")


def file_attachments(db: Session, email: Document, parsed: mail.Parsed) -> dict:
    """Each attachment of the email becomes a child document (once: a re-read files only new ones)."""
    claim = db.get(Claim, email.claim_id)
    depth = int((email.source or {}).get("depth", 0)) + 1
    known = {k.sha256 for k in children(db, email) if k.status != "retired"}
    pool = dedupe_pool(db, claim.id)
    filed, repeats, not_filed = 0, 0, []
    for i, a in enumerate(parsed.attachments):
        reason = None
        try:
            sniffed = sniff(a.data, a.filename, a.content_type)
        except Unsupported as e:
            sniffed, reason = None, str(e)
        if sniffed and len(a.data) > MAX_BYTES:
            reason = "larger than 60 MB"
        if sniffed and sniffed[1] == "email" and depth > MAX_DEPTH:
            reason = f"an email nested more than {MAX_DEPTH} levels deep"
        if reason:
            not_filed.append({"filename": a.filename, "reason": reason[:200]})
            continue
        if hashlib.sha256(a.data).hexdigest() in known:
            continue
        d = register(db, claim, a.filename, a.data, parent=email, sniffed=sniffed, pool=pool, order=i + 1,
                     source={"channel": "email", "email_id": email.id, "part": a.part, "inline": a.inline,
                             "content_id": a.content_id, "depth": depth})
        filed += 1
        repeats += d.status == "duplicate"
    return {"filed": filed, "repeats": repeats, "not_filed": not_filed}


# ---------- photos printed in a file ----------

FIGURES_MAX = 60  # photos filed per file; beyond this they are counted, not filed (the pages still show them)


def file_figures(db: Session, doc: Document, pdf: Path, content) -> dict:
    """Each photo printed on the file's pages (vision/figures.py, kind "photo") becomes a child document: a JPEG of
    the photo as the page shows it, with its page, box, caption and nearby lines in `source`, so it is analysed and
    reviewed like an uploaded photo and cited back to its page. Filed once: a re-read files only new ones."""
    import fitz

    from app.vision import figures as vfig

    found = [(p.number, f) for p in content.pages for f in (p.meta or {}).get("figures") or []]
    photos = [(n, f) for n, f in found if f.get("kind") == "photo"]
    out = {"version": vfig.VERSION, "photos": len(photos), "documents": len(found) - len(photos), "filed": 0,
           "repeats": 0, "not_filed": max(0, len(photos) - FIGURES_MAX),
           "document_pages": sorted({n for n, f in found if f.get("kind") != "photo"}),
           "on_scans": sum(1 for _, f in photos if f.get("found_by") == "layout")}
    if not photos:
        return out
    claim = db.get(Claim, doc.claim_id)
    known = {((k.source or {}).get("page"), (k.source or {}).get("k")) for k in children(db, doc)
             if (k.source or {}).get("channel") == "figure" and k.status != "retired"}
    per_page: dict[int, int] = {}
    for n, _ in photos:
        per_page[n] = per_page.get(n, 0) + 1
    pool = dedupe_pool(db, claim.id)
    stem = Path(doc.filename or "file").stem[:120]
    with fitz.open(pdf) as pdfdoc:
        for i, (n, f) in enumerate(photos[:FIGURES_MAX]):
            if (n, f["k"]) in known:
                continue
            data = vfig.crop(pdfdoc[n - 1], f["bbox"])
            d = register(db, claim, f"{stem} p{n} photo {f['k']}.jpg", data, parent=doc, sniffed=("image/jpeg", "image"),
                         pool=pool, order=i + 1,
                         source={"channel": "figure", "parent_id": doc.id, "page": n, "k": f["k"], "of": per_page[n],
                                 "bbox": f["bbox"], "caption": f.get("caption") or "",
                                 "caption_lines": f.get("caption_lines") or [], "nearby": f.get("nearby") or [],
                                 "version": vfig.VERSION,
                                 # scan-v1: found by the layout model on a scanned sheet (vision/scan_figures.py)
                                 **({"found_by": f["found_by"], "score": f.get("score"), "within": f.get("within"),
                                     "caption_side": f.get("caption_side")} if f.get("found_by") else {})})
            out["filed"] += 1
            out["repeats"] += d.status == "duplicate"
    return out


# ---------- statement of values: outputs by rules ----------

_ROW = re.compile(r"^R(\d+) \|")
TABLE_COLS = ("location_no", "building_no", "address", "city", "state", "zip", "occupancy", "building_value", "contents_value",
              "bi_value", "tiv")
TOTAL_FIELDS = {"total_tiv": "tiv", "total_building": "building_value", "total_contents": "contents_value", "total_bi": "bi_value"}


def _row_lines(content) -> dict[int, list[tuple[int, object]]]:
    """Sheet row -> [(page, Line)] of its reading-copy row (a row too wide for the page continues on the next line)."""
    out: dict[int, list] = {}
    sheet_heads, cur = 0, None
    for p in content.pages:
        for ln in p.lines:
            if ln.text.startswith("Sheet: "):
                sheet_heads += 1
                cur = None
                continue
            if sheet_heads != 1:  # only the first sheet section: the SOV sheet
                continue
            m = _ROW.match(ln.text)
            if m:
                cur = int(m.group(1))
                out.setdefault(cur, []).append((p.number, ln))
            elif cur is not None and not ln.text.startswith(("Row |", "Statement of values")):
                out[cur].append((p.number, ln))
    return out


def _parts_sum(cells: dict, parts: list[str]) -> Decimal | None:
    vals = [Decimal(m) for f in parts if (m := sheets.money(cells.get(f, ""))) is not None]
    return sum(vals, Decimal("0")) if vals else None


def _refs(doc_id: str, hits: list[tuple[int, object]]) -> list[dict]:
    by_page: dict[int, list] = {}
    for page, ln in hits:
        by_page.setdefault(page, []).append(ln)
    refs = []
    for page, lns in sorted(by_page.items()):
        bb = [min(l.bbox[0] for l in lns), min(l.bbox[1] for l in lns), max(l.bbox[2] for l in lns), max(l.bbox[3] for l in lns)]
        refs.append({"document_id": doc_id, "page": page, "bbox": [round(v, 4) for v in bb], "lines": [l.id for l in lns]})
    return refs


def _cell_refs(doc_id: str, hits: list[tuple[int, object]], cells: str) -> list[dict]:
    """Refs to one sheet row's reading-copy lines that also name the sheet cells they stand for (SOV!A5:K5)."""
    return [{**r, "cell": cells} for r in _refs(doc_id, hits)]


def sov_outputs(db: Session, doc: Document, sov: sheets.Sov, content) -> dict:
    """Classification, totals and one location row per SOV row, each citing its reading-copy lines. Values are the
    cells as read; totals are added up with Decimal and compared with the sheet's own totals row."""
    db.execute(update(AIOutput).where(AIOutput.document_id == doc.id, AIOutput.output_type.in_(
        ("classification", "segmentation", "extraction", "line_item")), AIOutput.review_status != "superseded")
        .values(review_status="superseded"))
    rows = _row_lines(content)
    parts = [f for f in ("building_value", "contents_value", "bi_value", "other_value") if f in sov.columns]
    meta = {"provider": "rules", "model": "rules", "prompt_version": SOV_VERSION, "reader": (doc.meta or {}).get("sheet", {}).get("reader"),
            "sheet_header_row": sov.header_row, "columns": sorted(sov.columns), "value_columns": sov.values}
    if "tiv" in sov.columns and parts:  # how many rows print a TIV equal to their building + contents + BI + other
        meta["tiv_equals_parts_rows"] = sum(
            1 for it in sov.items if (t := sheets.money(it["cells"].get("tiv", ""))) is not None
            and (s := _parts_sum(it["cells"], parts)) is not None and abs(s - Decimal(t)) <= Decimal("0.01"))
    n = len(sov.items)
    db.add(AIOutput(id=new_id("AIO"), claim_id=doc.claim_id, stage_key="intake", document_id=doc.id, output_type="classification",
                    key="doc_type", content={"doc_type": "sov", "title": "Statement of values", "how": "rules",
                                             "reason": f"{n} location rows under a header with address and value columns "
                                                       f"(sheet row {sov.header_row})"},
                    source_refs=_refs(doc.id, [h for it in sov.items[:1] for h in rows.get(it["row"], [])]) or
                    [{"document_id": doc.id, "page": 1}], confidence=1.0, model_metadata=meta, needs_review=False))
    all_hits = [h for it in sov.items for h in rows.get(it["row"], [])]
    sums, review = sov.sums(), 0
    total_hits = rows.get(sov.totals_row, []) if sov.totals_row else []
    total_refs = _cell_refs(doc.id, total_hits, sov.cells(sov.totals_row)) if total_hits else []

    def field(key: str, value, status: str, note: str, refs: list[dict], alts: list | None = None) -> None:
        nonlocal review
        flag = status not in ("verified", "computed")
        review += flag
        check = {"status": status, "note": note, **({"alternatives": alts} if alts else {})}
        db.add(AIOutput(id=new_id("AIO"), claim_id=doc.claim_id, stage_key="initial_review", document_id=doc.id, output_type="extraction",
                        key=key, content={"value": value, "kind": "money" if key.startswith("total_") else "text", "doc_type": "sov",
                                          "check": check, "method": "rules"},
                        source_refs=refs, confidence=1.0 if not flag else 0.6, model_metadata=meta, needs_review=flag))

    field("locations", str(n), "computed", f"{n} location rows read from the sheet", _refs(doc.id, all_hits))
    v = sov.values or {}
    parts_txt = " + ".join(sheets.LABEL[f].lower() if f != "bi_value" else "BI" for f in parts)
    agree = (f" {parts_txt[:1].upper() + parts_txt[1:]} equals the TIV on {meta['tiv_equals_parts_rows']} of {n} rows."
             if "tiv_equals_parts_rows" in meta else "")
    for key, col in TOTAL_FIELDS.items():
        printed, added = sov.totals.get(col), sums.get(col)
        if col == "tiv" and added is None and parts:  # no TIV column: building + contents + BI + other
            added = f"{sum((Decimal(sums[f]) for f in parts if f in sums), Decimal('0')):.2f}"
        if printed is None and added is None:
            continue
        extra = agree if col == "tiv" else ""
        if col == "tiv" and v.get("other_sets"):  # e.g. two years of values side by side: a person picks the current one
            field(key, printed or added, "conflict", f"Another set of value columns also adds up to its own TIV on "
                  f"{v['other_set_rows']} rows (for example another year or valuation). The set read is the one that adds "
                  f"up on most rows ({v['rows_adding_up']} of {v['rows']}); check that it is the current one.{extra}",
                  total_refs or _refs(doc.id, all_hits))
        elif printed is not None and added is not None and abs(Decimal(printed) - Decimal(added)) <= Decimal("0.01"):
            field(key, printed, "verified", f"The totals row matches the sum of the {n} location rows.{extra}",
                  total_refs)
        elif printed is not None:
            field(key, printed, "conflict", f"The totals row says {sheets.amount(printed)}; the {n} location rows add up to "
                  f"{sheets.amount(added) if added else 'nothing'}.{extra}", total_refs,
                  [{"value": added, "note": "sum of the location rows"}] if added else None)
        else:
            how = "summed over" if col in sov.columns else "building + contents + BI + other, summed over"
            field(key, added, "computed", f"Added up by rules: {how} {n} location rows (the sheet has no totals row).{extra}",
                  _refs(doc.id, all_hits))
    for i, it in enumerate(sov.items, 1):
        cells = {c: it["cells"].get(c) for c in TABLE_COLS if it["cells"].get(c)}
        arith = {}
        if "tiv" in sov.columns and parts and (t := sheets.money(it["cells"].get("tiv", ""))) is not None:
            s = _parts_sum(it["cells"], parts)
            if s is not None:  # shown next to the row; a row that does not add up is a signal, not a correction
                arith = {"calc": f"{s:.2f}", "ok": abs(s - Decimal(t)) <= Decimal("0.01"), "rule": f"{parts_txt} = TIV"}
        db.add(AIOutput(id=new_id("AIO"), claim_id=doc.claim_id, stage_key="initial_review", document_id=doc.id, output_type="line_item",
                        key=f"locations[{i}]", content={"table": "locations", "row": i, "sheet_row": it["row"], "doc_type": "sov",
                                                        "cells": cells, "cell_checks": {c: "verified" for c in cells},
                                                        "arith": arith, "method": "rules"},
                        source_refs=_cell_refs(doc.id, rows.get(it["row"], []), sov.cells(it["row"])), confidence=1.0,
                        model_metadata=meta,
                        needs_review=False))
    doc.doc_type, doc.doc_type_confidence = "sov", 1.0
    doc.status = "needs_review" if review else "processed"
    audit.record(db, "document.sov_read", claim_id=doc.claim_id, entity="document", entity_id=doc.id, actor=SOV_VERSION,
                 after={"locations": n, "totals_row": sov.totals_row, "needs_review": review, "cited_rows": len(rows)})
    return {"locations": n, "needs_review": review, "cited_rows": sum(1 for it in sov.items if it["row"] in rows)}


# ---------- PRD v2.1 §7.2 bulk upload and the Ambiguous Intake queue ----------

def auto_submit(db: Session, claim: Claim, *, user: User | None = None, source: str = "bulk upload") -> bool:
    """The same step as POST /claims/{id}/submit (a new claim with documents moves to intake processing), for uploads
    and mail that file by themselves. True when the claim was moved."""
    if claim.status != "new" or not db.scalar(select(Document.id).where(Document.claim_id == claim.id).limit(1)):
        return False
    claim.status = "intake_processing"
    n = len(db.scalars(select(Document.id).where(Document.claim_id == claim.id)).all())
    audit.record(db, "claim.intake_submitted", user=user, claim_id=claim.id, entity="claim", entity_id=claim.id,
                 after={"documents": n, "via": source}, actor=None if user else "intake")
    from app.services import workflow  # late: workflow imports services that import this module

    workflow.refresh(db, claim.id)
    return True


def open_claim(db: Session, claim_id: str, user: User, *, note: str, create: bool = True) -> tuple[Claim, bool]:
    """The claim with this number, or (when `create`) a provisional one made through the same endpoint function the
    New claim form uses, so numbering rules, the audit row and the stage rows stay in one place. (claim, created)."""
    from fastapi import HTTPException

    from app.api import claims as claims_api  # late: the api layer imports this module

    c = db.get(Claim, claim_id)
    if c is not None:
        if c.removed_at:
            raise HTTPException(410, f"Claim {claim_id} was removed. Restore it from the Removed list in Claims.")
        if c.locked:
            raise HTTPException(423, f"Claim {claim_id} is closed and locked")
        return c, False
    if not create:
        raise HTTPException(404, f"Claim {claim_id} not found")
    made = claims_api.create_claim(claims_api.ClaimIn(id=claim_id, description=note), db, user)
    return db.get(Claim, made["id"]), True


def named_claims(filename: str, data: bytes) -> list[str]:
    """Claim numbers a file names in its name or in the text layer of its first PDF pages (cheap, no model)."""
    from app.intake import claimno

    text = [("filename", filename), ("attachment", claimno.pdf_text(data))]
    return [c["claim_id"] for c in claimno.find(text, lambda cid: False)]


def bulk_upload(db: Session, claim_number: str, files: list[tuple[str, bytes, str | None]], user: User) -> dict:
    """One claim number and a batch of files. Every file gets its own outcome and one bad file never blocks the rest:
    filed | duplicate | unreadable | conflict (the file names another claim: held in the Ambiguous queue, not filed)
    | failed. The claim is submitted for processing once at least one file is filed."""
    from fastapi import HTTPException

    from app.intake import claimno
    from app.models import IntakeItem
    from app.services import workflow

    cid = claimno.normalise(claim_number)
    if not claimno.valid_format(cid):
        raise HTTPException(400, "Enter the claim number, for example CLM-78452")
    claim, created = open_claim(db, cid, user, note="Provisional claim created from a bulk upload: its details come from the "
                                                    "documents once they are read.")
    batch_started = now()
    results: list[dict] = []
    pool = dedupe_pool(db, cid)
    for name, data, ctype in files:
        res = {"filename": name, "size": len(data), "outcome": "failed", "message": "", "document_id": None, "detected": []}
        try:
            if not data:
                res.update(outcome="unreadable", message="The file is empty")
                audit.record(db, "intake.file_rejected", user=user, claim_id=cid, entity="file", entity_id=name[:60],
                             after={"filename": name}, reason=res["message"])
            elif len(data) > MAX_BYTES:
                res.update(outcome="unreadable", message="Larger than 60 MB")
                audit.record(db, "intake.file_rejected", user=user, claim_id=cid, entity="file", entity_id=name[:60],
                             after={"filename": name, "size": len(data)}, reason=res["message"])
            else:
                sniffed = sniff(data, name, ctype)
                others = [c for c in named_claims(name, data)]
                if others and cid not in others:
                    sha, rel = storage.save_original(data, name)
                    item = IntakeItem(id=new_id("INT"), channel="upload", status="ambiguous",
                                      reason=f"The document names {', '.join(others)}, not {cid}", sha256=sha, sender=user.name,
                                      subject=name[:500], received_at=now(),
                                      attachments=[{"filename": name, "size": len(data), "mime": sniffed[0], "sha256": sha}],
                                      candidates=[{"claim_id": c, "where": "attachment", "also": [], "known": db.get(Claim, c) is not None}
                                                  for c in others], storage_path=rel)
                    db.add(item)
                    audit.record(db, "intake.claim_conflict", user=user, claim_id=cid, entity="intake_item", entity_id=item.id,
                                 after={"filename": name, "entered": cid, "document_names": others}, reason=item.reason)
                    res.update(outcome="conflict", message=item.reason, detected=others, item_id=item.id)
                else:
                    d = register(db, claim, name, data, user=user, sniffed=sniffed, pool=pool)
                    res.update(document_id=d.id, outcome="duplicate" if d.status == "duplicate" else "filed",
                               message=d.status_detail or "Filed; being read")
        except Unsupported as e:
            res.update(outcome="unreadable", message=str(e)[:300])
            audit.record(db, "intake.file_rejected", user=user, claim_id=cid, entity="file", entity_id=name[:60],
                         after={"filename": name}, reason=res["message"])
        except Exception as e:  # noqa: BLE001  (one bad file must not block the others)
            db.rollback()
            res.update(outcome="failed", message=f"{type(e).__name__}: {e}"[:300])
            claim = db.get(Claim, cid) or claim
            pool = dedupe_pool(db, cid)
        res["needs_action"] = res["outcome"] != "filed"
        results.append(res)
        db.commit()
    filed = sum(r["outcome"] in ("filed", "duplicate") for r in results)
    submitted = False
    if filed:
        submitted = auto_submit(db, db.get(Claim, cid), user=user)
    workflow.refresh(db, cid)
    counts = {k: sum(r["outcome"] == k for r in results) for k in ("filed", "duplicate", "unreadable", "conflict", "failed")}
    audit.record(db, "intake.bulk_upload", user=user, claim_id=cid, entity="claim", entity_id=cid,
                 after={"files": len(results), "claim_created": created, "submitted": submitted, **counts})
    db.commit()
    return {"claim_id": cid, "claim_created": created, "submitted": submitted, "since": batch_started.isoformat(),
            "counts": counts, "files": results}


def item_file(db: Session, item, claim: Claim, user: User | None) -> Document:
    """File what an Ambiguous Intake item holds into the claim: an email as an email document (its attachments are
    filed when it is read), an uploaded file as itself. Used by assign and create-claim."""
    data = storage.abs_path(item.storage_path).read_bytes()
    if item.channel == "upload":
        name = ((item.attachments or [{}])[0].get("filename")) or "upload"
    else:
        name = (re.sub(r"[^\w.\- ]+", "_", item.subject or "email").strip()[:80] or "email") + ".eml"
    src = {"channel": "email" if item.channel != "upload" else "upload", "intake_item": item.id, "message_id": item.message_id,
           "from": item.sender, "subject": item.subject, "received_at": item.received_at.isoformat() if item.received_at else None}
    return register(db, claim, name, data, user=user, source={k: v for k, v in src.items() if v is not None})
