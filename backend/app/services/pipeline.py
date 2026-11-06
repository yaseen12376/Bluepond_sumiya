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
from app.models import AIOutput, Claim, Document, Job, Page
from app.services import audit, storage
from app.services.jobs import HANDLERS, enqueue, handler
from app.vision import document as vdoc
from app.vision import imagecheck
from app.vision.document import DocContent, Line
from app.vision.document import Page as VPage
from app.vision.schemas import CRITICAL, FIELDS
from app.vision.tasks.classify import classify
from app.vision.tasks.extract import extract, ground, run_model
from app.vision.tasks.photo import analyze_photo

STAGE_FOR_TYPE = {"fnol": "initial_review", "policy": "coverage", "adjuster_report": "adjuster", "photo": "adjuster",
                  "engineering_report": "adjuster", "estimate": "estimate", "invoice": "financials",
                  "correspondence": "financials", "other": "intake"}


def _thumb(img: bytes, path) -> None:
    im = Image.open(io.BytesIO(img)).convert("RGB")
    im.thumbnail((360, 360))
    im.save(path, "JPEG", quality=82)


def content_for(doc: Document) -> DocContent:
    pages = []
    for p in doc.pages:
        img = storage.abs_path(p.image_path).read_bytes()
        lines = [Line(l["id"], l["page"], l["text"], tuple(l["bbox"]), l.get("conf")) for l in (p.lines or [])]
        pages.append(VPage(p.number, p.width, p.height, img, p.source, lines))
    return DocContent(doc.kind, pages)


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
    job.message = "Reading pages"
    db.commit()
    content = vdoc.load_pdf(src) if doc.kind == "pdf" else vdoc.load_image(src, ocr=True)
    db.query(Page).filter(Page.document_id == doc.id).delete()
    for p in content.pages:
        fp, rel = storage.derived_path(doc.id, f"p{p.number}.{'png' if doc.kind == 'pdf' else 'jpg'}")
        fp.write_bytes(p.image)
        _thumb(p.image, storage.derived_path(doc.id, f"t{p.number}.jpg")[0])
        db.add(Page(document_id=doc.id, number=p.number, width=p.width, height=p.height, image_path=rel, source=p.source,
                    lines=[l.to_dict() for l in p.lines]))
    doc.page_count, doc.ocr_used = len(content.pages), content.ocr_used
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
    audit.record(db, "document.ingested", claim_id=doc.claim_id, entity="document", entity_id=doc.id,
                 after={"pages": doc.page_count, "ocr": doc.ocr_used})
    enqueue(db, "classify", doc.claim_id, doc.id, model=settings.model_fast, message="Waiting to classify")


@handler("classify")
def classify_job(db: Session, job: Job) -> None:
    doc = db.get(Document, job.document_id)
    content = content_for(doc)
    db.commit()
    r = classify(content, job.model)
    doc = db.get(Document, job.document_id)
    doc.doc_type, doc.doc_type_confidence = r["doc_type"], r["confidence"]
    _supersede(db, doc.id, ("classification",))
    db.add(AIOutput(id=new_id("AIO"), claim_id=doc.claim_id, stage_key="intake", document_id=doc.id,
                    output_type="classification", key="doc_type",
                    content={k: r[k] for k in ("doc_type", "title", "reason", "keyword_prior", "model_confidence")},
                    source_refs=[{"document_id": doc.id, "page": 1}], confidence=r["confidence"],
                    model_metadata=_meta(r["meta"]), needs_review=r["review"]))
    job.message = f"Classified as {r['doc_type']} ({r['confidence']:.0%})"
    audit.record(db, "document.classified", claim_id=doc.claim_id, entity="document", entity_id=doc.id,
                 after={"doc_type": r["doc_type"], "confidence": r["confidence"]}, actor=r["meta"]["model"])
    route(db, doc)


def route(db: Session, doc: Document) -> None:
    t = doc.effective_type
    if t == "photo":
        enqueue(db, "photo", doc.claim_id, doc.id, model=settings.model_photo, message="Waiting for photo analysis")
    elif t in FIELDS:
        enqueue(db, "extract", doc.claim_id, doc.id, model=settings.model_extract, message="Waiting for extraction")
    else:
        doc.status = "processed"


@handler("extract")
def extract_job(db: Session, job: Job) -> None:
    doc = db.get(Document, job.document_id)
    content, dt = content_for(doc), doc.effective_type
    db.commit()
    r = extract(content, dt, job.model)
    doc = db.get(Document, job.document_id)
    _supersede(db, doc.id, ("extraction", "line_item"))
    stage = STAGE_FOR_TYPE.get(dt, "intake")
    meta = _meta({"model": r["model"], "prompt_version": r["prompt_version"], "latency_s": r["latency_s"],
                  "calls": len(r["calls"]), "ocr_used": r["ocr_used"],
                  "tokens_out": sum(c.get("output_tokens") or 0 for c in r["calls"])})
    for name, f in r["fields"].items():
        db.add(AIOutput(id=new_id("AIO"), claim_id=doc.claim_id, stage_key=stage, document_id=doc.id, output_type="extraction",
                        key=name, content={"value": f["value"], "kind": f["kind"], "doc_type": dt,
                                           "check": {k: f["check"].get(k) for k in ("status", "match", "ocr_conf")},
                                           "model_lines": f["model_lines"], "model_confidence": f["model_confidence"]},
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
    dt = doc.effective_type
    outs = {o.key: o for o in db.scalars(select(AIOutput).where(AIOutput.document_id == doc.id, AIOutput.output_type == "extraction",
                                                               AIOutput.review_status != "superseded"))}
    crit = [f for f in CRITICAL.get(dt, []) if f in outs]
    content = content_for(doc)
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
