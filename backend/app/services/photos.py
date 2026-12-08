"""Photo results for reviewers and for the rules downstream (photo-v5, 26 Nov 2026; vision/tasks/photo_v5.py).

- kept(): the boxes the rules and cards may use. A photo a reviewer rejected ("No damage here") gives none; photo-v5's
  unsure boxes count only once a reviewer accepts the photo ("Looks right"); a box a reviewer dismissed never counts.
  Readers: rules/adjuster.photo_observations (and through it coverage's mould check and the inventory suggestions),
  insights (the photo card and raw_count) and the claim summary's photo sentence (api/review.summary).
- derive(): the fields GET /claims/{id}/photos adds to each photo (group, area, verdict, severity, checks, agreement,
  caption_mismatch), stored by photo-v5 and derived for photo-v3 results.
- dismiss(): a reviewer sets one box aside. Stored as a Correction (field "observation:<n>"); the machine output is
  never edited, and an audit event records who, when and why.
- strip_headings(), shown_caption(): a filed figure's caption or nearby rows that are its file's page heading or footer
  (a row printed at the same place on 3 or more pages) are dropped at photo time and in GET /claims/{id}/photos, for
  figures filed before load_pdf set them aside. The stored source is not changed.
- photo_job(): the photo job when PHOTO_PIPELINE=v5. A copy of a photo of the same claim already read by photo-v5
  (pHash distance <= 6) reuses that result and never goes to review.
"""
from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AIOutput, Correction, Document, Job, Page
from app.vision import figures as vfig
from app.vision import imagecheck

DISMISSED = "dismissed"
COPY_DISTANCE = 6  # pHash bits: the same picture (services/evidence.COPY_DISTANCE)
SEVERITY = {"minor": 1, "moderate": 2, "severe": 3}
GROUPS = ("damage", "look", "context")


# ---------------------------------------------------------------- what downstream may use
def dismissed(db: Session, output_ids) -> dict[str, set[int]]:
    """{output id: the indexes of its boxes a reviewer dismissed}."""
    ids = [i for i in output_ids if i]
    if not ids:
        return {}
    out: dict[str, set[int]] = {}
    for c in db.scalars(select(Correction).where(Correction.ai_output_id.in_(ids), Correction.entity == "ai_output",
                                                 Correction.field.like("observation:%")).order_by(Correction.id)):
        try:
            n = int(c.field.split(":", 1)[1])
        except ValueError:
            continue
        if c.corrected_value == DISMISSED:
            out.setdefault(c.ai_output_id, set()).add(n)
    return out


def kept(content: dict | None, review_status: str, gone=frozenset()) -> list[tuple[int, dict]]:
    """(index, box) of the boxes the rules may use: none from a rejected or superseded output; photo-v5's unsure boxes
    only after a reviewer accepted or corrected the photo; never a dismissed box. photo-v3 boxes (no check) all count,
    as before."""
    if review_status in ("rejected", "superseded"):
        return []
    accepted = review_status in ("accepted", "corrected")
    return [(i, o) for i, o in enumerate((content or {}).get("observations") or [])
            if i not in gone and (o.get("check") in (None, "kept") or accepted)]


def kept_outputs(db: Session, outputs) -> list[tuple[AIOutput, int, dict]]:
    """kept() over several photo outputs, with their dismissed boxes looked up once."""
    outputs = list(outputs)
    gone = dismissed(db, [o.id for o in outputs])
    return [(o, i, b) for o in outputs for i, b in kept(o.content, o.review_status, gone.get(o.id, set()))]


# ---------------------------------------------------------------- the reviewer's view
def _label(v: str | None) -> str:
    from app.vision import photo_claims as pc

    return pc.DAMAGE_LABEL.get(v or "", (v or "damage").replace("_", " "))


def _part(v: str | None) -> str:
    from app.vision.tasks.photo_v5 import PART_LABEL

    return PART_LABEL.get(v or "", (v or "surface").replace("_", " "))


def derive(content: dict | None, meta: dict | None = None) -> dict:
    """group (damage, look, context; None when not analysed), area, verdict (one plain sentence), severity (highest
    kept), checks (one entry per step), agreement, and caption_mismatch (the photo shows damage its caption does not
    fit: the one case where the caption is worth showing next to the verdict). photo-v5 stores them; for photo-v3 they
    are derived: one full read, a photo with boxes is damage, or look when its caption does not match (a no or a
    partly), a box could not be placed or the guardrail removed words; no boxes is context."""
    if not content:
        return {"group": None, "area": None, "verdict": None, "severity": None, "checks": [], "agreement": None,
                "caption_mismatch": None}
    if content.get("pipeline") == "v5":
        return {k: content.get(k) for k in ("group", "area", "verdict", "severity", "checks", "agreement")} | {
            "checks": content.get("checks") or [], "caption_mismatch": bool(content.get("caption_mismatch"))}
    obs = content.get("observations") or []
    meta = meta or {}
    match = content.get("caption_match")
    if not obs:
        group = "context"
    elif match in ("no", "partly") or content.get("guardrail_flags") or any(o.get("bbox") is None for o in obs):
        group = "look"
    else:
        group = "damage"
    sev = max((o.get("severity") for o in obs if o.get("severity") in SEVERITY), key=SEVERITY.get, default=None)
    seen = list(dict.fromkeys(f"{_label(o.get('damage_type'))} on the {_part(o.get('component'))}" for o in obs))
    if group == "damage":
        verdict = "Visible damage: " + "; ".join(seen[:3]) + ("; and more" if len(seen) > 3 else "") + "."
    elif group == "look":
        why = ("the caption does not match what the photo shows" if match in ("no", "partly") else
               "an area of damage could not be placed on the photo" if any(o.get("bbox") is None for o in obs) else
               "some of the model's words were removed by the guardrail")
        verdict = f"Needs a look: {why}."
    else:
        subject = (content.get("subject") or "").rstrip(".")
        verdict = "No damage visible" + (f" ({subject})" if subject else "") + "."
    n = len(obs)
    checks = [{"step": "full_read", "model": meta.get("model"), "answer": f"{n} area{'' if n == 1 else 's'} marked",
               "seconds": meta.get("latency_s")}]
    return {"group": group, "area": content.get("area") or None, "verdict": verdict, "severity": sev, "checks": checks,
            "agreement": "One full read; no second step checked it (photo-v3).",
            "caption_mismatch": bool(obs) and match in ("no", "partly")}


def dismiss(db: Session, o: AIOutput, n: int, reason: str, user) -> bool:
    """Set box n of a photo output aside: a Correction and an audit event; the output itself is not changed. False
    when it was already dismissed."""
    from app.services import audit

    if n in dismissed(db, [o.id]).get(o.id, set()):
        return False
    box = ((o.content or {}).get("observations") or [])[n]
    db.add(Correction(claim_id=o.claim_id, ai_output_id=o.id, entity="ai_output", field=f"observation:{n}",
                      original_value=json.dumps(box, default=str)[:4000], corrected_value=DISMISSED, reason=reason,
                      user_id=user.id))
    audit.record(db, "photo.observation_dismissed", user=user, claim_id=o.claim_id, entity="ai_output", entity_id=o.id,
                 before={"observation": n, "component": box.get("component"), "damage_type": box.get("damage_type"),
                         "severity": box.get("severity"), "bbox": box.get("bbox")},
                 after={"observation": n, "dismissed": True}, reason=reason)
    return True


# ---------------------------------------------------------------- page headings of filed figures
_RUNNING: dict[str, list[tuple[str, float]]] = {}


def running_rows_of(db: Session, doc_id: str | None) -> list[tuple[str, float]]:
    """The page headings and footers of a stored file (rows at the same place on 3 or more pages), cached per file."""
    if not doc_id:
        return []
    if doc_id not in _RUNNING:
        pages = db.scalars(select(Page).where(Page.document_id == doc_id).order_by(Page.number)).all()
        rows = vfig.running_rows([[(l.get("text"), l.get("bbox")) for l in p.lines or []
                                   if isinstance(l, dict) and l.get("bbox")] for p in pages])
        if not pages:
            return rows  # not read yet: nothing to keep
        _RUNNING[doc_id] = rows
    return _RUNNING[doc_id]


def _keys(text: str | None) -> list[str]:
    return vfig._row_key(text).split()


def _run_of(words: list[str], row: list[str]) -> bool:
    """`words` (row keys) are a contiguous run of `row`'s."""
    n = len(words)
    return n > 0 and any(row[i:i + n] == words for i in range(len(row) - n + 1))


def _page_lines(db: Session, doc_id: str | None, page: int) -> list[dict]:
    p = db.scalars(select(Page).where(Page.document_id == doc_id, Page.number == page)).first() if doc_id else None
    return [l for l in (p.lines or []) if isinstance(l, dict) and l.get("bbox")] if p else []


def _caption_by_lines(db: Session, source: dict, rows) -> tuple[str, list] | None:
    """By position, as filing does since 26 Nov (document._headings_aside): the caption without the words that came
    from its own lines that are page headings or footers, and the ids of its lines left. A figure filed earlier can
    hold just the words of the heading printed over it, which the text check (without_running) misses: on CLM-90009,
    2 words of a 6-word heading (27 Nov: 63 of 127 photos). None when none of its lines is a heading, or when the words
    left cannot be traced to its other lines (the text check applies then)."""
    ids = list(source.get("caption_lines") or [])
    if not ids or not rows:
        return None
    lines = [l for l in _page_lines(db, source.get("parent_id"), source.get("page") or 1) if l.get("id") in ids]
    heads = [l for l in lines if vfig.is_running(l.get("text"), l["bbox"], rows)]
    if not heads:
        return None
    rest = [l for l in lines if l not in heads]
    if not rest:  # every word of the caption came from a heading
        return "", []
    words = (source.get("caption") or "").split()
    ck = [vfig._row_key(w) for w in words]
    hk, ok = [_keys(l.get("text")) for l in heads], [_keys(l.get("text")) for l in rest]
    for n in range(len(ck) - 1, 0, -1):  # the heading's words at the start or the end; the rest is the caption's own
        if any(_run_of(ck[:n], h) for h in hk) and any(_run_of(ck[n:], o) for o in ok):
            return " ".join(words[n:]), [l["id"] for l in rest]
        if any(_run_of(ck[-n:], h) for h in hk) and any(_run_of(ck[:-n], o) for o in ok):
            return " ".join(words[:-n]), [l["id"] for l in rest]
    return None


def _nearby_without_heading(db: Session, source: dict, rows, texts: list[str]) -> list[str]:
    """The texts printed above a figure without those that are a piece of a page heading or footer printed in the band
    they were read from (figures.NEARBY_GAP above the photo), by position as for the caption."""
    box = source.get("bbox")
    if not texts or not box or not rows:
        return texts
    y0 = box[1]
    above = [_keys(l.get("text")) for l in _page_lines(db, source.get("parent_id"), source.get("page") or 1)
             if y0 - vfig.NEARBY_GAP <= l["bbox"][3] <= y0 + 0.004 and vfig.is_running(l.get("text"), l["bbox"], rows)]
    return [t for t in texts if not any(_run_of(_keys(t), h) for h in above)] if above else texts


def shown_caption(db: Session, source: dict) -> tuple[str, list, bool]:
    """A filed figure's caption as a reviewer should see it: without its file's page heading or footer. Returns the
    caption, its line ids (none once the caption was only a heading) and whether a heading was removed."""
    cap = (source or {}).get("caption") or ""
    lines = (source or {}).get("caption_lines") or []
    rows = running_rows_of(db, (source or {}).get("parent_id")) if cap else []
    if not rows:
        return cap, lines, False
    by_lines = _caption_by_lines(db, source, rows)
    if by_lines is not None:
        return by_lines[0], by_lines[1], by_lines[0] != cap
    shown = vfig.without_running(cap, rows)
    return shown, (lines if shown else []), shown != cap


def strip_headings(db: Session, doc: Document, ctx: dict) -> dict:
    """The photo's context without its file's page heading or footer as caption or nearby text."""
    if (ctx or {}).get("where") != "figure":
        return ctx
    src = doc.source or {}
    rows = running_rows_of(db, src.get("parent_id"))
    if not rows:
        return ctx
    cap0, near0 = ctx.get("caption") or "", list(ctx.get("nearby") or [])
    by_lines = _caption_by_lines(db, src, rows) if cap0 == (src.get("caption") or "") else None  # not yet stripped
    cap = by_lines[0] if by_lines is not None else vfig.without_running(cap0, rows)
    near = _nearby_without_heading(db, src, rows, [t for t in (vfig.without_running(x, rows) for x in near0) if t])
    if cap == cap0 and near == near0:
        return ctx
    return {**ctx, "caption": cap, "nearby": near, "heading_removed": True}


# ---------------------------------------------------------------- the photo-v5 job
def printed_lines(db: Session, doc: Document) -> list[dict]:
    """The photo's own OCR rows (ingest reads them into its page 1)."""
    p = db.scalars(select(Page).where(Page.document_id == doc.id, Page.number == 1)).first()
    return [{"text": l.get("text"), "conf": l.get("conf")} for l in (p.lines or []) if isinstance(l, dict)] if p else []


def copy_source(db: Session, doc: Document) -> tuple[Document, AIOutput] | None:
    """An earlier photo of the claim that is the same picture (pHash) and already has a photo-v5 result in force."""
    ph = (doc.meta or {}).get("phash")
    if not ph:
        return None
    q = (select(AIOutput, Document).join(Document, AIOutput.document_id == Document.id)
         .where(AIOutput.claim_id == doc.claim_id, AIOutput.output_type == "image_observation",
                AIOutput.review_status.notin_(("superseded", "rejected")), Document.id != doc.id)
         .order_by(Document.uploaded_at))
    for o, d in db.execute(q):
        other = (d.meta or {}).get("phash")
        if (o.content or {}).get("pipeline") == "v5" and not (o.content or {}).get("copy_of") and other \
                and imagecheck.hamming(ph, other) <= COPY_DISTANCE:
            return d, o
    return None


def photo_job(db: Session, job: Job, doc: Document, data: bytes, ctx: dict) -> None:
    from app.db import new_id
    from app.services import audit
    from app.services.jobs import enqueue
    from app.services.pipeline import _meta, _supersede, photo_refs
    from app.vision.tasks import photo_v5

    ctx = strip_headings(db, doc, ctx)
    printed = printed_lines(db, doc)
    src = copy_source(db, doc)
    first = ({**src[1].content, "meta": src[1].model_metadata or {}}, src[0].id) if src else None
    db.commit()  # no transaction held open across the model calls
    if first:
        r = photo_v5.reuse(first[0], ctx, copy_of=first[1])
    else:
        r = photo_v5.analyze_photo_v5(data, context=ctx, printed=printed, read_model=job.model)
    doc = db.get(Document, job.document_id)
    _supersede(db, doc.id, ("image_observation",))
    shown = r["observations"]
    conf = round(sum(o["confidence"] for o in shown) / len(shown), 3) if shown else None
    db.add(AIOutput(id=new_id("AIO"), claim_id=doc.claim_id, stage_key="adjuster", document_id=doc.id,
                    output_type="image_observation", key="photo", content={k: v for k, v in r.items() if k != "meta"},
                    source_refs=photo_refs(doc, shown), confidence=conf, model_metadata=_meta(r["meta"]),
                    needs_review=r["review"]))
    doc.status = "needs_review" if r["review"] else "processed"
    job.message = r["verdict"][:300]
    audit.record(db, "photo.analyzed", claim_id=doc.claim_id, entity="document", entity_id=doc.id,
                 after={"pipeline": "v5", "group": r["group"], "observations": len(shown), "withheld": len(r["withheld"]),
                        "guardrail_flags": len(r["guardrail_flags"]), "caption_match": r["caption_match"],
                        "copy_of": r.get("copy_of"), "heading_removed": bool(ctx.get("heading_removed"))},
                 actor=r["meta"].get("model"))
    enqueue(db, "crosscheck", doc.claim_id, message="Waiting for rule checks")
    from app.services import claims_check

    claims_check.queue(db, doc.claim_id)  # claims-v2 (PHOTO_CHECK=v5): the statements of the texts about the photo


# ---------------------------------------------------------------- unreadable-v1 (PHOTO_UNREADABLE)
READABILITY = ("bw_pct", "white_pct", "colour", "edge_pct", "unreadable")


def mark_unreadable(db: Session, claim_id: str | None = None, redo: bool = False) -> dict:
    """Measure imagecheck.readability for the photos filed before unreadable-v1 (intake measures every new one), into
    meta.quality beside the other quality measurements. Photos already measured are skipped, so a second run does
    nothing; redo measures them again (after a change of the rule). No model and no machine output touched; one audit
    row per run. The caller commits. {"measured", "unreadable", "missing" (no file to measure)}.
        .venv/Scripts/python -m app.services.photos unreadable [CLAIM_ID] [--redo]"""
    from app.services import audit, storage

    q = select(Document).where(Document.kind == "image")
    if claim_id:
        q = q.where(Document.claim_id == claim_id)
    out = {"measured": 0, "unreadable": 0, "missing": 0}
    for d in db.scalars(q.order_by(Document.id)):
        qual = (d.meta or {}).get("quality") or {}
        if ("unreadable" in qual and not redo) or not d.storage_path:
            continue
        p = storage.abs_path(d.storage_path)
        if not p.exists():
            out["missing"] += 1
            continue
        got = imagecheck.quality(p.read_bytes())
        d.meta = {**(d.meta or {}), "quality": {**qual, **{k: got[k] for k in READABILITY}}}  # a new dict: JSON change seen
        out["measured"] += 1
        out["unreadable"] += bool(got["unreadable"])
    if out["measured"]:
        audit.record(db, "photos.readability_measured", claim_id=claim_id, entity="claim" if claim_id else None,
                     entity_id=claim_id, after={**out, "redo": redo}, rule_version=imagecheck.UNREADABLE_VERSION)
    return out


if __name__ == "__main__":
    import sys

    from app.db import SessionLocal

    args = [a for a in sys.argv[1:] if a != "--redo"]
    if not args or args[0] != "unreadable":
        sys.exit("usage: python -m app.services.photos unreadable [CLAIM_ID] [--redo]")
    with SessionLocal() as s:
        print(json.dumps(mark_unreadable(s, args[1] if len(args) > 1 else None, redo="--redo" in sys.argv)))
        s.commit()
