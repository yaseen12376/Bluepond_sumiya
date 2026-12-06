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
from app.services.docs import children, pages_of, pdf_path
from app.services.jobs import CLASSIFY_PRIORITY, HANDLERS, enqueue, handler, priority_for
from app.modules.photos import photolog  # noqa: F401  (registers the photo_log job, context-v1; PHOTO_PAIRING off by default)
from app.vision import document as vdoc
from app.vision import figures as vfig
from app.vision import imagecheck, ocr_reread
from app.vision import profile as vprofile
from app.vision.document import DocContent, Line
from app.vision.document import Page as VPage
from app.vision.providers.ollama import compact
from app.vision.schemas import CRITICAL, FIELDS
from app.vision.tasks import segment as vseg
from app.vision.tasks.classify import classify, needs_image, photo_check, photo_result
from app.vision.tasks.extract import extract, ground, run_model
from app.vision.tasks.photo import analyze_photo

from app.stages import STAGE_FOR_TYPE  # noqa: E402  (one registry, PRD v2.1 §5)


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
    return DocContent("image" if doc.kind == "image" else "pdf", pages,  # emails, sheets, Word: their reading copy (a PDF)
                      path=pdf_path(db, doc))  # Session A: vision/rows.py's find_tables candidate reads the PDF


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
    pdf = src if doc.kind == "pdf" else None  # the PDF the pages come from (photos are cut from it)
    if doc.kind in intake.COPY_KINDS:  # the reading copy is what the viewer shows and citations point at
        copy, copy_rel, info, extra = intake.reading_copy(doc)
        storage.keep(copy_rel)
        doc.meta = {**info, "copy": copy_rel}
        content = vdoc.load_pdf(copy)
        pdf = copy
    else:
        content = vdoc.load_pdf(src) if doc.kind == "pdf" else vdoc.load_image(src, ocr=True)
    reread = ocr_reread.reread_doc(content)  # a second OCR look at unsure digits; originals kept in the meta
    db.query(Page).filter(Page.document_id == doc.id).delete()
    for p in content.pages:
        fp, rel = storage.derived_path(doc.id, f"p{p.number}.{'jpg' if doc.kind == 'image' else 'png'}")
        fp.write_bytes(p.image)
        tp, trel = storage.derived_path(doc.id, f"t{p.number}.jpg")
        _thumb(p.image, tp)
        storage.keep(rel)  # on Blob: the page image and its thumbnail are uploaded too
        storage.keep(trel)
        db.add(Page(document_id=doc.id, number=p.number, width=p.width, height=p.height, image_path=rel, source=p.source,
                    lines=[l.to_dict() for l in p.lines], meta=p.meta or None))
    doc.page_count, doc.ocr_used = len(content.pages), content.ocr_used
    image_ocr = sum(1 for p in content.pages if (p.meta or {}).get("ocr") == "image")
    if doc.kind == "image":
        data = src.read_bytes()
        meta, qual, ph = imagecheck.metadata(data), imagecheck.quality(data), imagecheck.phash(data)
        claim = db.get(Claim, doc.claim_id)
        doc.meta = {"exif": meta, "quality": qual, "phash": ph, "signals": _image_signals(db, doc, claim, meta, qual, ph)}
    job.message = f"{doc.page_count} page(s) via {'OCR' if doc.ocr_used else 'text layer'}"
    after = {"pages": doc.page_count, "ocr": doc.ocr_used, "image_pages_ocr": image_ocr}
    if reread:
        after["ocr_reread"] = reread
    figs = intake.file_figures(db, doc, pdf, content) if pdf is not None else None
    if figs and (figs["photos"] or figs["documents"]):
        doc.meta = {**(doc.meta or {}), "figures": figs}
        after["figures"] = figs
    if doc.kind in intake.COPY_KINDS:
        job.message = f"{doc.page_count} page(s) in the reading copy"
        after["reading_copy"] = doc.kind
    if figs and figs["photos"]:
        job.message += f"; {figs['photos']} photo(s) found on its pages"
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
    if (doc.source or {}).get("channel") == "figure":
        _figure_typed(db, doc)
        return
    chk = photo_check(content) if doc.kind == "image" else None
    if chk and chk["kind"] == "photo" and not doc.doc_type_corrected:
        _photo_typed(db, doc, chk)
        return
    enqueue_classify(db, doc, content)


def _image_signals(db: Session, doc: Document, claim: Claim, meta: dict, qual: dict, ph: str | None) -> list[dict]:
    """Authenticity and quality signals (review signals, never accusations). A photo printed in a file of this claim
    that is also in another file or upload of the claim is expected (the same photo in the report and the estimate):
    that is an info note. A near-identical photo anywhere else stays a review signal."""
    figure = (doc.source or {}).get("channel") == "figure"
    others, same = {}, {}
    for d in db.scalars(select(Document).where(Document.kind == "image", Document.id != doc.id)):
        if not (d.meta and d.meta.get("phash")):
            continue
        label = f"{d.filename} ({d.claim_id})"
        if d.claim_id == doc.claim_id and (figure or (d.source or {}).get("channel") == "figure"):
            same[label] = d.meta["phash"]
        else:
            others[label] = d.meta["phash"]
    out = imagecheck.signals(meta, qual, claim.loss_date, None, others, ph)
    if figure:
        out = [{**s, "message": "Cut from a page of a file: the photo's own camera details (date, place) are not "
                                "kept in the file."} if s["code"] == "no_metadata" else s for s in out]
    if ph:
        out += [{"code": "same_photo", "severity": "info", "message": f"The same photo as {label}."}
                for label, h in same.items() if imagecheck.hamming(ph, h) <= 6]
    return out


def _figure_typed(db: Session, doc: Document) -> None:
    """A photo cut from a page of a file (intake.file_figures) is a photo by rule: no classifier call."""
    s = doc.source or {}
    rule = s.get("version") or vfig.VERSION
    doc.doc_type, doc.doc_type_confidence = "photo", 0.95
    db.add(AIOutput(id=new_id("AIO"), claim_id=doc.claim_id, stage_key="intake", document_id=doc.id,
                    output_type="classification", key="doc_type",
                    content={"doc_type": "photo", "title": None, "how": "figure", "image": True,
                             "reason": f"A photo printed on page {s.get('page')} of the file it came in"},
                    source_refs=[{"document_id": s.get("parent_id"), "page": s.get("page"), "bbox": s.get("bbox")}],
                    confidence=0.95, model_metadata={"provider": "rules", "rule": rule}, needs_review=False))
    audit.record(db, "document.classified", claim_id=doc.claim_id, entity="document", entity_id=doc.id,
                 after={"doc_type": "photo", "confidence": 0.95, "how": "figure"}, actor=rule)
    route(db, doc)


def _photo_typed(db: Session, doc: Document, chk: dict) -> None:
    """An uploaded image the photo check calls a photo (classify.photo_check: few confident OCR words, not paper) is a
    photo by rule, as a picture cut from a PDF is: no classifier call. Photographed and scanned documents are
    classified by the model as before."""
    r = photo_result(chk)
    doc.doc_type, doc.doc_type_confidence = "photo", r["confidence"]
    db.add(_cls_output(doc, r, {"how": "photo_check", "photo_check": chk}))
    audit.record(db, "document.classified", claim_id=doc.claim_id, entity="document", entity_id=doc.id,
                 after={"doc_type": "photo", "confidence": r["confidence"], "how": "photo_check",
                        "ocr_words": chk["ocr_words"], "paper": chk["paper"]}, actor=chk["rule"])
    route(db, doc)


def enqueue_classify(db: Session, doc: Document, content: DocContent | None = None) -> Job:
    """Classification reads text only unless page 1 is a scan or a photo (classify.needs_image)."""
    content = content or content_for(db, doc)
    img = needs_image(content) if content.pages else True
    return enqueue(db, "classify", doc.claim_id, doc.id, model=settings.model_fast if img else settings.model_text,
                   payload={"setup": "vision" if img else "text"}, priority=CLASSIFY_PRIORITY, message="Waiting to classify")


CLS_KEYS = ("doc_type", "title", "reason", "keyword_prior", "model_confidence", "family_counts", "image", "fnol", "overruled")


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
            wording = part.doc_type if part.how == "family" else None
            if part.result is None:
                part.result = classify(DocContent(content.kind, content.pages[idx[part.start]: idx[part.end] + 1]))
                plan["calls"] += 1
            t = part.result["doc_type"]
            t = "other" if t == "photo" else t
            if wording and wording != t and pp[idx[part.start]].title_type == wording:
                # the part's pages carry its type's wording and its first page opens with that type's title: the page
                # wording keeps the label, and the model's other reading sends the part to review
                part.result = {**part.result, "doc_type": wording, "overruled": t, "review": True,
                               "confidence": min(float(part.result["confidence"]), 0.6),
                               "reason": f"The part opens with a {wording} title and its pages carry {wording} wording; "
                                         f"the model answered {t}."}
                t = wording
            part.doc_type, part.confidence = t, float(part.result["confidence"])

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
    email = doc.kind == "email"
    db.commit()
    r = classify(content, email=email)  # an email is scored on its own body, never on what it has attached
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
    if t == "photo" and doc.kind != "image":
        # a file of photos (a PDF, or a Word file's reading copy): each photo on its pages was filed as a photo of its
        # own at ingest and is analysed on its own; the file's bytes are not one image
        n = ((doc.meta or {}).get("figures") or {}).get("photos", 0)
        doc.status = "processed"
        doc.status_detail = f"{n} photo(s) on its pages are analysed one by one" if n else "No photos found on its pages"
    elif t == "photo":
        enqueue(db, "photo", doc.claim_id, doc.id, model=settings.model_photo, payload={"setup": "vision"},
                priority=priority_for("photo"), message="Waiting for photo analysis")
    elif t in FIELDS:  # photo pages are not read for fields (route.select_pages), so they do not call for the vision model
        scans = any(p.source in ("ocr", "none") and not vfig.photo_page(p) for p in content_for(db, doc).pages)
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
    cal = _confidence(db, doc, content, dt, r)
    _supersede(db, doc.id, ("extraction", "line_item"))
    stage = STAGE_FOR_TYPE.get(dt, "intake")
    meta = _meta({"model": r["model"], "models": r["models"], "prompt_version": r["prompt_version"], "latency_s": r["latency_s"],
                  "calls": len(r["calls"]), "ocr_used": r["ocr_used"], "pages_read": len(r["pages_read"]),
                  "table_method": r["table_method"], "temperature": settings.temperature,
                  "tokens_in": sum(c.get("prompt_tokens") or 0 for c in r["calls"]),
                  "tokens_out": sum(c.get("output_tokens") or 0 for c in r["calls"])})
    for name, f in r["fields"].items():
        check = {k: f["check"].get(k) for k in ("status", "match", "ocr_conf", "note", "alternatives") if f["check"].get(k) is not None}
        if f["check"].get("rejected"):  # form-v1: the answers the box check did not take, with the box and lines they came from
            check["rejected"] = [{k: x.get(k) for k in ("value", "box", "reason", "lines", "refs")} for x in f["check"]["rejected"]]
        content_ = {"value": f["value"], "kind": f["kind"], "doc_type": dt, "check": check,
                    "model_lines": f["model_lines"], "model_confidence": f["model_confidence"]}
        if f.get("raw_value") is not None:
            content_["raw_value"] = f["raw_value"]  # the model's own text, kept next to the canonical value
        extra = cal.get(name) or {}
        c = extra.get("calibrated")
        if extra.get("reread"):
            content_["reread"] = extra["reread"]  # a signal only: the extracted value stays as read
        confidence, review = f["confidence"], f["review"]
        if c is not None:  # Verified = calibrated p over the threshold whose held-out precision is >= 0.99
            content_["calibrated"] = c
            content_["heuristic_confidence"] = f["confidence"]
            confidence = c["p"]
            review = _review(f, c)
        db.add(AIOutput(id=new_id("AIO"), claim_id=doc.claim_id, stage_key=stage, document_id=doc.id, output_type="extraction",
                        key=name, content=content_,
                        source_refs=[{"document_id": doc.id, **ref} for ref in f["check"].get("refs") or []],
                        confidence=confidence, model_metadata=meta, needs_review=bool(f["value"]) and review))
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
    scored = {n: v["calibrated"] for n, v in cal.items() if v.get("calibrated")}
    if scored:  # the calibrated count replaces the grounding count in the summary
        s = {**s, "verified": sum(1 for c in scored.values() if c["verified"]), "grounded": s["verified"],
             "calibrated": len(scored),
             "needs_review": sum(1 for n, f in r["fields"].items()
                                 if f["value"] and (_review(f, scored[n]) if n in scored else f["review"]))}
    rereads = [v["reread"] for v in cal.values() if v.get("reread")]
    if rereads:
        s = {**s, "reread": len(rereads), "reread_disagree": sum(1 for x in rereads if x.get("status") == "disagree")}
    doc.status = "needs_review" if (s["needs_review"] or s["rows_needing_review"]) else "processed"
    job.payload = {**(job.payload or {}), "pages": doc.page_count, "rows_read": r.get("rows_read"),
                   "calls": [compact(m) for m in r["calls"]] + [x["meta"] for x in rereads if x.get("meta")]}
    job.message = f"{s['found']}/{s['fields']} fields found, {s['verified']} verified" + (f", {s['rows']} table rows" if s["rows"] else "")
    audit.record(db, "document.extracted", claim_id=doc.claim_id, entity="document", entity_id=doc.id, after=s, actor=r["model"])
    enqueue(db, "crosscheck", doc.claim_id, message="Waiting for rule checks")
    from app.services import evidence

    evidence.queue_evidence(db, doc.claim_id)  # new text may describe photos already checked
    if settings.second_opinion and CRITICAL.get(dt):
        enqueue(db, "second_opinion", doc.claim_id, doc.id, model=settings.model_second, priority=7,
                message="Waiting for second opinion")


def _review(f: dict, c: dict) -> bool:
    """A calibrated field goes to a person below the threshold, and always when two printed values conflict and the
    field's label does not settle which is its (a score from before signals-v2 has no "conflict": the check decides)."""
    conflict = c.get("conflict")
    if conflict is None:
        conflict = f["check"]["status"] == "conflict"
    return not c["verified"] or bool(conflict)


def _peers(db: Session, doc: Document) -> dict:
    """The values the claim's other documents give for the fields printed in several of them (claim and policy
    number, date of loss, insured, address): the confidence engine's cross-document signal."""
    from app.vision import confidence as cf

    out: dict = {}
    q = select(AIOutput).where(AIOutput.claim_id == doc.claim_id, AIOutput.output_type == "extraction",
                               AIOutput.document_id != doc.id, AIOutput.review_status != "superseded",
                               AIOutput.key.in_(sorted(cf._XDOC)))
    for o in db.scalars(q):
        c = o.content or {}
        if c.get("value") in (None, ""):
            continue
        out.setdefault(o.key, []).append((c["value"], (c.get("check") or {}).get("status") == "verified", o.document_id))
    return out


def _confidence(db: Session, doc: Document, content: DocContent, dt: str, r: dict) -> dict:
    """Per field: the calibrated confidence (vision/confidence.py; None until app/vision/confidence_v1.json is fitted)
    and, for the values its signals dispute, a closer re-read of the cited region (vision/reread.py, at most
    reread.MAX_PER_DOC short calls). {field: {"calibrated": {...}, "reread": {...}}}. Never fails the extraction."""
    from app.vision import confidence as cf

    fields = r.get("fields") or {}
    if not fields:
        return {}
    try:  # vision/confidence.assess: the same re-read and verdict app.eval measures
        return cf.assess(content, dt, fields, peers=_peers(db, doc), rows_result=r.get("rows_result"),
                         reread=settings.reread)
    except Exception as e:  # noqa: BLE001  (the extraction stands; its grounding check decides review)
        import logging

        logging.getLogger(__name__).warning("confidence for %s failed: %s: %s", doc.id, type(e).__name__, e)
    return {}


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
    ctx = photo_context(db, doc)
    if settings.photo_pipeline == "v5":  # quick look, full read when needed, close-up check (services/photos.py)
        from app.services import photos

        return photos.photo_job(db, job, doc, data, ctx)
    if settings.photo_check == "v4":  # each claim of the texts that describe the photo (services/evidence.py)
        from app.services import evidence

        return evidence.photo_job(db, job, doc, data, ctx)
    db.commit()
    r = analyze_photo(data, job.model, context=ctx)
    doc = db.get(Document, job.document_id)
    _supersede(db, doc.id, ("image_observation",))
    obs = r["observations"]
    conf = round(sum(o["confidence"] for o in obs) / len(obs), 3) if obs else None
    db.add(AIOutput(id=new_id("AIO"), claim_id=doc.claim_id, stage_key="adjuster", document_id=doc.id,
                    output_type="image_observation", key="photo", content={k: v for k, v in r.items() if k != "meta"},
                    source_refs=photo_refs(doc, obs),
                    confidence=conf, model_metadata=_meta(r["meta"]), needs_review=r["review"]))
    doc.status = "needs_review" if r["review"] else "processed"
    job.message = f"{len(obs)} damage observation(s)" + ("; the caption does not match what is visible"
                                                       if r["caption_match"] in ("no", "partly") else "")
    audit.record(db, "photo.analyzed", claim_id=doc.claim_id, entity="document", entity_id=doc.id,
                 after={"observations": len(obs), "guardrail_flags": len(r["guardrail_flags"]),
                        "caption_match": r["caption_match"]}, actor=r["meta"]["model"])
    enqueue(db, "crosscheck", doc.claim_id, message="Waiting for rule checks")


def photo_context(db: Session, doc: Document) -> dict:
    """What the photo analysis is told about where a photo sits (tasks/photo.py, photo-v3): only the file's own words
    (caption, lines printed above it) and its place, never the claim's reported loss, cause or coverage."""
    s = doc.source or {}
    if s.get("channel") != "figure":
        return {"where": "upload", "filename": doc.filename}
    parent = db.get(Document, s.get("parent_id"))
    page = s.get("page") or 1
    holder = parent
    if parent is not None:  # a split file: the part that holds the page says what the document is
        holder = next((k for k in children(db, parent) if k.is_segment and k.status != "retired"
                       and k.page_from <= page <= (k.page_to or k.page_from)), parent)
    t = holder.effective_type if holder is not None else None
    ctx = {"where": "figure", "doc_type": None if t in (None, PACKET, "photo") else t,  # "photo": a file of photos says nothing more
           "filename": parent.filename if parent is not None else None, "page": page, "k": s.get("k"),
           "of": s.get("of") or 1, "caption": s.get("caption") or "", "nearby": s.get("nearby") or []}
    from app.services import photos

    return photos.strip_headings(db, doc, ctx)  # a figure filed before load_pdf set page headings aside


def photo_refs(doc: Document, obs: list[dict]) -> list[dict]:
    """Each observation's box on the photo; for a photo printed in a file, also the same box on that file's page."""
    refs = [{"document_id": doc.id, "page": 1, "bbox": o["bbox"], "observation": i} for i, o in enumerate(obs) if o["bbox"]]
    s = doc.source or {}
    fb = s.get("bbox")
    if s.get("channel") != "figure" or not fb:
        return refs
    w, h = fb[2] - fb[0], fb[3] - fb[1]
    for i, o in enumerate(obs):
        b = o["bbox"]
        box = [round(fb[0] + b[0] * w, 4), round(fb[1] + b[1] * h, 4), round(fb[0] + b[2] * w, 4), round(fb[1] + b[3] * h, 4)] \
            if b else fb
        refs.append({"document_id": s.get("parent_id"), "page": s.get("page"), "bbox": box, "observation": i,
                     "via": "figure"})
    if not obs:
        refs.append({"document_id": s.get("parent_id"), "page": s.get("page"), "bbox": fb, "via": "figure"})
    return refs


@handler("crosscheck")
def crosscheck_job(db: Session, job: Job) -> None:
    from app.services.rules import run_all

    n = run_all(db, job.claim_id)
    job.message = f"{n} open finding(s)"
    if photolog.on():  # which photo-log entry each unnumbered photo is: suggested for a reviewer (off by default)
        photolog.queue(db, job.claim_id)
    if settings.photo_scope:  # scope-v1: the item reads the whole-item check still needs (off by default)
        from app.modules.photos import scope_photo

        scope_photo.queue_reads(db, job.claim_id)
    if settings.rooms:  # rooms-v1: the photos still to read room by room (ROOM_PHOTO), the flags' "what to check" lines
        from app.modules.rooms import brief, photo_room

        photo_room.queue_reads(db, job.claim_id)
        brief.queue(db, job.claim_id)


@handler("item_box")
def item_box_job(db: Session, job: Job) -> None:
    """scope-v1: a blind read of each photo for the item a text sizes up (services/scope_photo.py), then a rule pass."""
    from app.modules.photos import scope_photo

    reads, stored = scope_photo.read_missing(db, job.claim_id, job.model)
    job.message = f"Looked for the item in {stored} photo(s), {reads} new read(s)"
    if stored:
        enqueue(db, "crosscheck", job.claim_id, message="Waiting for rule checks")


def _failed(db: Session, job: Job) -> None:
    if job.document_id:
        doc = db.get(Document, job.document_id)
        if doc:
            doc.status, doc.status_detail = "failed", (job.message or "")[:300]
            audit.record(db, f"{job.kind}.failed", claim_id=job.claim_id, entity="document", entity_id=doc.id,
                         after={"error": job.message})


for _k in ("ingest", "classify", "extract", "photo", "second_opinion"):
    HANDLERS[f"{_k}:failed"] = _failed
