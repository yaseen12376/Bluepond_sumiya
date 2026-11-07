"""Document processing jobs: ingest -> classify -> extract | photo -> crosscheck (rules).
Every model result is stored as an AIOutput (PRD 6.1) with source refs, confidence and model metadata.
Re-running a job supersedes earlier outputs; it never edits them."""
from __future__ import annotations

import io

from PIL import Image
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.db import new_id
from app.models import PACKET, AIOutput, Claim, Document, Job, Page
from app.services import audit, intake, segments, storage
from app.services.docs import pages_of
from app.services.jobs import CLASSIFY_PRIORITY, HANDLERS, enqueue, handler, priority_for
from app.vision import document as vdoc
from app.vision import imagecheck
from app.vision import profile as vprofile
from app.vision.document import DocContent, Line
from app.vision.document import Page as VPage
from app.vision.providers.ollama import compact
from app.vision.schemas import CRITICAL, FIELDS
from app.vision.tasks import segment as vseg
from app.vision.tasks.classify import classify, needs_image
from app.vision.tasks.extract import extract, ground, run_model
from app.vision.tasks.photo import analyze_photo

STAGE_FOR_TYPE = {"fnol": "initial_review", "policy": "coverage", "adjuster_report": "adjuster", "photo": "adjuster",
                  "engineering_report": "adjuster", "estimate": "estimate", "invoice": "financials",
                  "correspondence": "financials", "sov": "coverage", "other": "intake"}


def _thumb(img: bytes, path) -> None:
    im = Image.open(io.BytesIO(img)).convert("RGB")
    im.thumbnail((360, 360))
    im.save(path, "JPEG", quality=82)


def content_for(db: Session, doc: Document) -> DocContent:
    """The pages a document's jobs read: its own, or for a segment the parent's pages in its range (real numbers)."""
    pages = []
    for p in pages_of(db, doc):
        path = storage.abs_path(p.image_path)
        lines = [Line(l["id"], l["page"], l["text"], tuple(l["bbox"]), l.get("conf")) for l in (p.lines or [])]
        pages.append(VPage(p.number, p.width, p.height, None, p.source, lines, loader=path.read_bytes, meta=p.meta or {}))
    return DocContent("image" if doc.kind == "image" else "pdf", pages)  # emails, sheets, Word: their reading copy (a PDF)


def _gone(doc: Document | None) -> bool:
    """A job whose document was retired or found to be a repeat while the job waited does nothing."""
    return doc is None or doc.status in ("retired", "duplicate")


def _supersede(db: Session, doc_id: str, types: tuple[str, ...]) -> None:
    db.execute(update(AIOutput).where(AIOutput.document_id == doc_id, AIOutput.output_type.in_(types),
                                      AIOutput.review_status != "superseded").values(review_status="superseded"))


def _meta(extra: dict) -> dict:
    return {"provider": "ollama", **extra}


@handler("ingest")
def ingest(db: Session, job: Job) -> None:
    doc = db.get(Document, job.document_id)
    src = storage.abs_path(doc.storage_path)
    doc.status = "processing"
    job.message = {"email": "Reading the email", "sheet": "Reading the spreadsheet", "docx": "Making a reading copy"}.get(
        doc.kind, "Reading pages")
    db.commit()
    extra: dict = {}
    if doc.kind in intake.COPY_KINDS:  # the reading copy is what the viewer shows and citations point at
        copy, copy_rel, info, extra = intake.reading_copy(doc)
        doc.meta = {**info, "copy": copy_rel}
        content = vdoc.load_pdf(copy)
    else:
        content = vdoc.load_pdf(src) if doc.kind == "pdf" else vdoc.load_image(src, ocr=True)
    db.query(Page).filter(Page.document_id == doc.id).delete()
    for p in content.pages:
        fp, rel = storage.derived_path(doc.id, f"p{p.number}.{'jpg' if doc.kind == 'image' else 'png'}")
        fp.write_bytes(p.image)
        _thumb(p.image, storage.derived_path(doc.id, f"t{p.number}.jpg")[0])
        db.add(Page(document_id=doc.id, number=p.number, width=p.width, height=p.height, image_path=rel, source=p.source,
                    lines=[l.to_dict() for l in p.lines], meta=p.meta or None))
    doc.page_count, doc.ocr_used = len(content.pages), content.ocr_used
    image_ocr = sum(1 for p in content.pages if (p.meta or {}).get("ocr") == "image")
    if doc.kind == "image":
        data = src.read_bytes()
        meta, qual, ph = imagecheck.metadata(data), imagecheck.quality(data), imagecheck.phash(data)
        claim = db.get(Claim, doc.claim_id)
        others = {f"{d.filename} ({d.claim_id})": d.meta["phash"] for d in
                  db.scalars(select(Document).where(Document.kind == "image", Document.id != doc.id))
                  if d.meta and d.meta.get("phash")}
        doc.meta = {"exif": meta, "quality": qual, "phash": ph,
                    "signals": imagecheck.signals(meta, qual, claim.loss_date, None, others, ph)}
    job.message = f"{doc.page_count} page(s) via {'OCR' if doc.ocr_used else 'text layer'}"
    after = {"pages": doc.page_count, "ocr": doc.ocr_used, "image_pages_ocr": image_ocr}
    if doc.kind in intake.COPY_KINDS:
        job.message = f"{doc.page_count} page(s) in the reading copy"
        after["reading_copy"] = doc.kind
    if doc.kind == "email":
        filed = intake.file_attachments(db, doc, extra["parsed"])
        doc.meta = {**doc.meta, "email": {**doc.meta["email"], **filed}}
        after["attachments_filed"], after["attachments_not_filed"] = filed["filed"], len(filed["not_filed"])
        job.message += f"; {filed['filed']} attachment(s) filed"
    audit.record(db, "document.ingested", claim_id=doc.claim_id, entity="document", entity_id=doc.id, after=after)
    if doc.kind == "sheet" and extra.get("sov") and doc.doc_type_corrected in (None, "sov"):
        r = intake.sov_outputs(db, doc, extra["sov"], content)
        job.message = f"Statement of values: {r['locations']} location rows read by rules"
        enqueue(db, "crosscheck", doc.claim_id, message="Waiting for rule checks")
        return
    enqueue_classify(db, doc, content)


def enqueue_classify(db: Session, doc: Document, content: DocContent | None = None) -> Job:
    """Classification reads text only unless page 1 is a scan or a photo (classify.needs_image)."""
    content = content or content_for(db, doc)
    img = needs_image(content) if content.pages else True
    return enqueue(db, "classify", doc.claim_id, doc.id, model=settings.model_fast if img else settings.model_text,
                   payload={"setup": "vision" if img else "text"}, priority=CLASSIFY_PRIORITY, message="Waiting to classify")


CLS_KEYS = ("doc_type", "title", "reason", "keyword_prior", "model_confidence", "family_counts", "image")


def _cls_output(doc: Document, r: dict, extra: dict | None = None) -> AIOutput:
    return AIOutput(id=new_id("AIO"), claim_id=doc.claim_id, stage_key="intake", document_id=doc.id,
                    output_type="classification", key="doc_type", content={**{k: r.get(k) for k in CLS_KEYS}, **(extra or {})},
                    source_refs=[{"document_id": doc.id, "page": doc.page_from or 1}], confidence=r["confidence"],
                    model_metadata=_meta(r["meta"]), needs_review=r["review"])


def _plan_split(content: DocContent) -> dict | None:
    """Find the documents inside a long file (model calls run here, outside any open transaction). Every part is then
    classified on its own pages, and parts that turn out to belong together are joined again."""
    pp = vprofile.profile(content, [p.meta for p in content.pages])
    plan = vseg.plan(content, pp, classify)
    parts = plan["parts"]
    if len(parts) < 2:
        return None
    idx = {p.number: i for i, p in enumerate(content.pages)}

    def settle(ps: list[vseg.Part]) -> None:
        for part in ps:
            if part.result is None:
                part.result = classify(DocContent(content.kind, content.pages[idx[part.start]: idx[part.end] + 1]))
                plan["calls"] += 1
            t = part.result["doc_type"]
            part.doc_type, part.confidence = ("other" if t == "photo" else t), float(part.result["confidence"])

    for _ in range(3):
        settle(parts)
        joined = vseg.join(parts)
        if len(joined) == len(parts):
            break
        parts = joined
    settle(parts)
    if len(parts) < 2:
        return None
    plan["parts"], plan["profile"] = parts, vprofile.summary(pp)
    return plan


def _split(db: Session, doc: Document, r: dict, plan: dict) -> list[Document]:
    """The file becomes a packet; each part a child document that is classified, checked for repeats and routed."""
    segments.retire_children(db, doc, "Replaced by a new split")
    parts = plan["parts"]
    doc.doc_type, doc.doc_type_confidence = PACKET, round(min(p.confidence for p in parts), 3)
    doc.status, doc.status_detail = "processed", f"Split into {len(parts)} documents"
    kids = segments.create_children(db, doc, parts)
    db.add(AIOutput(id=new_id("AIO"), claim_id=doc.claim_id, stage_key="intake", document_id=doc.id,
                    output_type="segmentation", key="parts",
                    content={"whole_doc_type": r["doc_type"], "raw_parts": plan["raw"], "profile": plan["profile"],
                             "parts": [{**p.to_dict(), "document_id": k.id} for p, k in zip(parts, kids)]},
                    source_refs=[{"document_id": doc.id, "page": p.start} for p in parts], confidence=doc.doc_type_confidence,
                    model_metadata={"provider": "rules", "prompt_version": vseg.PROMPT_VERSION,
                                    "profile_version": vprofile.PROFILE_VERSION, "classifier_calls": plan["calls"]},
                    needs_review=any(p.confidence < 0.8 or p.how == "capped" for p in parts)))
    for k, p in zip(kids, parts):
        db.add(_cls_output(k, p.result, {"segment": p.to_dict()}))
        dup = segments.duplicate_of(db, k)
        if dup:
            k.status, k.duplicate_of, k.status_detail = "duplicate", dup.id, f"Same pages as {dup.filename}"[:300]
        else:
            route(db, k)
    audit.record(db, "document.split", claim_id=doc.claim_id, entity="document", entity_id=doc.id, actor=vseg.PROMPT_VERSION,
                 after={"whole_doc_type": r["doc_type"], "parts": [{"document_id": k.id, "pages": [k.page_from, k.page_to],
                                                                      "doc_type": k.doc_type, "status": k.status} for k in kids]})
    return kids


@handler("classify")
def classify_job(db: Session, job: Job) -> None:
    doc = db.get(Document, job.document_id)
    if _gone(doc):
        job.message = "Skipped: the document is no longer active"
        return
    content = content_for(db, doc)
    # a person's type correction ("treat as one document") is never overruled by a new split
    can_split = (settings.segment and doc.kind == "pdf" and not doc.parent_id and not doc.doc_type_corrected
                 and len(content.pages) >= vseg.MIN_PAGES)
    db.commit()
    r = classify(content)
    plan = _plan_split(content) if can_split else None
    doc = db.get(Document, job.document_id)
    if _gone(doc):
        return
    _supersede(db, doc.id, ("classification", "segmentation"))
    db.add(_cls_output(doc, r))
    calls = [compact(r["meta"])] + [compact(p.result["meta"]) for p in (plan or {}).get("parts", []) if p.result]
    job.payload = {**(job.payload or {}), "calls": calls, "pages": doc.page_count}
    if plan:
        kids = _split(db, doc, r, plan)
        job.message = f"Split into {len(kids)} documents ({plan['calls']} classifier calls)"
        return
    if segments.retire_children(db, doc, "The file is now read as one document"):
        doc.status_detail = None
    doc.doc_type, doc.doc_type_confidence = r["doc_type"], r["confidence"]
    job.message = f"Classified as {r['doc_type']} ({r['confidence']:.0%})"
    audit.record(db, "document.classified", claim_id=doc.claim_id, entity="document", entity_id=doc.id,
                 after={"doc_type": r["doc_type"], "confidence": r["confidence"]}, actor=r["meta"]["model"])
    route(db, doc)


def _rules_sov(doc: Document) -> bool:
    """A spreadsheet whose statement of values the rules read (its outputs come from the cells, never from a model)."""
    return doc.effective_type == "sov" and doc.kind == "sheet" and bool(((doc.meta or {}).get("sheet") or {}).get("sov"))


def route(db: Session, doc: Document) -> None:
    t = doc.effective_type
    if _rules_sov(doc):
        # a statement of values the rules found is read again by the rules, not by a model
        enqueue(db, "ingest", doc.claim_id, doc.id, message="Reading the statement of values again", priority=3)
        return
    if t == "photo":
        enqueue(db, "photo", doc.claim_id, doc.id, model=settings.model_photo, payload={"setup": "vision"},
                priority=priority_for("photo"), message="Waiting for photo analysis")
    elif t in FIELDS:
        scans = any(p.source in ("ocr", "none") for p in pages_of(db, doc))
        enqueue(db, "extract", doc.claim_id, doc.id, model=settings.model_vision if scans else settings.model_text,
                payload={"setup": "vision" if scans else "text"}, priority=priority_for(t), message="Waiting for extraction")
    else:
        doc.status = "processed"


def _progress(job_id: int):
    """Write a running job's progress line from its own short session (the job's session is idle during model calls)."""
    from app.db import SessionLocal

    def report(msg: str) -> None:
        try:
            with SessionLocal() as s:
                s.execute(update(Job).where(Job.id == job_id, Job.status == "running").values(message=msg[:300]))
                s.commit()
        except Exception:  # noqa: BLE001  (progress is best effort; never fail the job for it)
            pass
    return report


@handler("extract")
def extract_job(db: Session, job: Job) -> None:
    doc = db.get(Document, job.document_id)
    if _gone(doc):
        job.message = "Skipped: the document is no longer active"
        return
    if _rules_sov(doc):  # queued before the type became SOV: the rules' reading stands
        job.message = "Skipped: the statement of values is read by rules"
        return
    content, dt = content_for(db, doc), doc.effective_type
    db.commit()
    r = extract(content, dt, progress=_progress(job.id))
    doc = db.get(Document, job.document_id)
    if _gone(doc):
        return
    _supersede(db, doc.id, ("extraction", "line_item"))
    stage = STAGE_FOR_TYPE.get(dt, "intake")
    meta = _meta({"model": r["model"], "models": r["models"], "prompt_version": r["prompt_version"], "latency_s": r["latency_s"],
                  "calls": len(r["calls"]), "ocr_used": r["ocr_used"], "pages_read": len(r["pages_read"]),
                  "table_method": r["table_method"], "temperature": settings.temperature,
                  "tokens_in": sum(c.get("prompt_tokens") or 0 for c in r["calls"]),
                  "tokens_out": sum(c.get("output_tokens") or 0 for c in r["calls"])})
    for name, f in r["fields"].items():
        check = {k: f["check"].get(k) for k in ("status", "match", "ocr_conf", "note", "alternatives") if f["check"].get(k) is not None}
        content_ = {"value": f["value"], "kind": f["kind"], "doc_type": dt, "check": check,
                    "model_lines": f["model_lines"], "model_confidence": f["model_confidence"]}
        if f.get("raw_value") is not None:
            content_["raw_value"] = f["raw_value"]  # the model's own text, kept next to the canonical value
        db.add(AIOutput(id=new_id("AIO"), claim_id=doc.claim_id, stage_key=stage, document_id=doc.id, output_type="extraction",
                        key=name, content=content_,
                        source_refs=[{"document_id": doc.id, **ref} for ref in f["check"].get("refs") or []],
                        confidence=f["confidence"], model_metadata=meta, needs_review=bool(f["value"]) and f["review"]))
    for tname, rows in r["tables"].items():
        for row in rows:
            db.add(AIOutput(id=new_id("AIO"), claim_id=doc.claim_id, stage_key=stage, document_id=doc.id,
                            output_type="line_item", key=f"{tname}[{row['row']}]",
                            content={"table": tname, "row": row["row"], "doc_type": dt,
                                     "cells": {c: v["value"] for c, v in row["cells"].items()},
                                     "cell_checks": {c: v["check"]["status"] for c, v in row["cells"].items()},
                                     "arith": row["arith"], "method": row.get("method", "model")},
                            source_refs=[{"document_id": doc.id, **ref} for ref in row["refs"]],
                            confidence=row["confidence"], model_metadata=meta, needs_review=row["review"]))
    s = r["summary"]
    doc.status = "needs_review" if (s["needs_review"] or s["rows_needing_review"]) else "processed"
    job.payload = {**(job.payload or {}), "calls": [compact(m) for m in r["calls"]], "pages": doc.page_count}
    job.message = f"{s['found']}/{s['fields']} fields found, {s['verified']} verified" + (f", {s['rows']} table rows" if s["rows"] else "")
    audit.record(db, "document.extracted", claim_id=doc.claim_id, entity="document", entity_id=doc.id, after=s, actor=r["model"])
    enqueue(db, "crosscheck", doc.claim_id, message="Waiting for rule checks")
    if settings.second_opinion and CRITICAL.get(dt):
        enqueue(db, "second_opinion", doc.claim_id, doc.id, model=settings.model_second, priority=7,
                message="Waiting for second opinion")


@handler("second_opinion")
def second_opinion_job(db: Session, job: Job) -> None:
    from app.vision import grounding as g

    doc = db.get(Document, job.document_id)
    if _gone(doc):
        job.message = "Skipped: the document is no longer active"
        return
    dt = doc.effective_type
    outs = {o.key: o for o in db.scalars(select(AIOutput).where(AIOutput.document_id == doc.id, AIOutput.output_type == "extraction",
                                                               AIOutput.review_status != "superseded"))}
    crit = [f for f in CRITICAL.get(dt, []) if f in outs]
    content = content_for(db, doc)
    db.commit()
    raws, metas = run_model(content, dt, job.model, only_fields=crit)
    other = ground(raws, content, dt, only_fields=crit)["fields"]
    disagree = []
    for f in crit:
        o = outs[f]
        agree = g.same_value(o.content.get("value"), other[f]["value"], o.content.get("kind", "text"))
        o.content = {**o.content, "second_opinion": {"model": job.model, "value": other[f]["value"], "agree": agree}}
        if not agree:
            o.needs_review = True
            disagree.append(f)
        elif o.confidence is not None and o.content["check"]["status"] == "verified":
            o.confidence = round(min(0.99, o.confidence + 0.05), 3)
    job.message = f"Second opinion: {len(crit) - len(disagree)}/{len(crit)} critical fields agree"
    audit.record(db, "document.second_opinion", claim_id=doc.claim_id, entity="document", entity_id=doc.id,
                 after={"agree": len(crit) - len(disagree), "disagree": disagree}, actor=job.model)


@handler("photo")
def photo_job(db: Session, job: Job) -> None:
    doc = db.get(Document, job.document_id)
    if _gone(doc):
        job.message = "Skipped: the document is no longer active"
        return
    data = storage.abs_path(doc.storage_path).read_bytes()
    db.commit()
    r = analyze_photo(data, job.model)
    doc = db.get(Document, job.document_id)
    _supersede(db, doc.id, ("image_observation",))
    obs = r["observations"]
    conf = round(sum(o["confidence"] for o in obs) / len(obs), 3) if obs else None
    db.add(AIOutput(id=new_id("AIO"), claim_id=doc.claim_id, stage_key="adjuster", document_id=doc.id,
                    output_type="image_observation", key="photo", content={k: v for k, v in r.items() if k != "meta"},
                    source_refs=[{"document_id": doc.id, "page": 1, "bbox": o["bbox"], "observation": i}
                                 for i, o in enumerate(obs) if o["bbox"]],
                    confidence=conf, model_metadata=_meta(r["meta"]), needs_review=r["review"]))
    doc.status = "needs_review" if r["review"] else "processed"
    job.message = f"{len(obs)} damage observation(s)"
    audit.record(db, "photo.analyzed", claim_id=doc.claim_id, entity="document", entity_id=doc.id,
                 after={"observations": len(obs), "guardrail_flags": len(r["guardrail_flags"])}, actor=r["meta"]["model"])
    enqueue(db, "crosscheck", doc.claim_id, message="Waiting for rule checks")


@handler("crosscheck")
def crosscheck_job(db: Session, job: Job) -> None:
    from app.services.rules import run_all

    n = run_all(db, job.claim_id)
    job.message = f"{n} open finding(s)"


def _failed(db: Session, job: Job) -> None:
    if job.document_id:
        doc = db.get(Document, job.document_id)
        if doc:
            doc.status, doc.status_detail = "failed", (job.message or "")[:300]
            audit.record(db, f"{job.kind}.failed", claim_id=job.claim_id, entity="document", entity_id=doc.id,
                         after={"error": job.message})


for _k in ("ingest", "classify", "extract", "photo", "second_opinion"):
    HANDLERS[f"{_k}:failed"] = _failed
