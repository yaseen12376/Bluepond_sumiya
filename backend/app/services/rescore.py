"""Score stored extraction outputs again under the current confidence signals and weights (27 Nov 2026).

Why: a field's calibrated confidence is computed once, when its document is extracted, and stored with it. When the
signals or the weights change (signals-v2 fixed false alarms the first real claim showed), the stored scores keep
the old reasons until the document is read again, which costs GPU time and gives new outputs. This scores them again
from what is stored, on the CPU, with no model call:
  - the value, its grounding check, its cited lines and any closer re-read stay exactly as stored (never overwritten);
  - the second reader, the checks between fields, the table rows and the claim's other documents are computed again
    by rules, as the extract job does;
  - the old score moves to content["calibrated_history"]; the new one becomes content["calibrated"] and the output's
    confidence; the review flag follows the new verdict only while nobody has reviewed the output;
  - every document re-scored gets one audit row (`confidence.rescored`, counts only).

    python -m app.services.rescore --claim CLM-90009 [--dry-run]
    python -m app.services.rescore --all [--dry-run]
Back the database up first (the command does, unless --no-backup): data/backups/app-pre-rescore-<time>.db.
"""
from __future__ import annotations

import argparse
import sqlite3
import time
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import now
from app.models import AIOutput, Document
from app.services import audit
from app.vision import confidence as cf
from app.vision import grounding as g


def _fields(outs: list[AIOutput]) -> dict[str, dict]:
    """The extracted fields as the extract job had them, from the stored outputs."""
    out = {}
    for o in outs:
        c = o.content or {}
        out[o.key] = {"value": c.get("value"), "kind": c.get("kind") or g.kind_of(o.key), "check": c.get("check") or {},
                      "model_lines": c.get("model_lines") or [], "model_confidence": c.get("model_confidence"),
                      "raw_value": c.get("raw_value")}
    return out


def rescore_document(db: Session, doc: Document, model: cf.Model | None = None, *, dry_run: bool = False) -> dict:
    """Score one document's stored extraction outputs again. Returns counts: fields scored, verified before and after,
    needing review before and after (unreviewed outputs only)."""
    from app.services.pipeline import _peers, _review, content_for

    model = model or cf.load_weights()
    if model is None:
        raise RuntimeError("no confidence weights fit this code: python -m app.eval.calibrate fit --write")
    outs = list(db.scalars(select(AIOutput).where(AIOutput.document_id == doc.id, AIOutput.output_type == "extraction",
                                                  AIOutput.review_status != "superseded")))
    rep = {"document": doc.id, "fields": 0, "verified_before": 0, "verified_after": 0, "review_before": 0,
           "review_after": 0}
    if not outs:
        return rep
    content, dt = content_for(db, doc), doc.effective_type
    fields = _fields(outs)
    rereads = {o.key: (o.content or {})["reread"] for o in outs
               if ((o.content or {}).get("reread") or {}).get("value") not in (None, "")}
    ctx = cf.context(content, dt, fields, peers=_peers(db, doc), reread=rereads)
    stamp = now().isoformat()
    for o in outs:
        f = fields[o.key]
        if f["value"] in (None, "") or o.key in cf.NARRATIVE:
            continue
        new = cf.score(cf.field_signals(o.key, f, content, dt, ctx), model)
        if new is None:
            continue
        old = (o.content or {}).get("calibrated")
        open_ = o.review_status == "unreviewed"
        rep["fields"] += 1
        rep["verified_before"] += bool(old and old.get("verified"))
        rep["verified_after"] += bool(new["verified"])
        rep["review_before"] += bool(open_ and o.needs_review)
        review = bool(f["value"]) and _review(f, new)
        rep["review_after"] += bool(open_ and review)
        if dry_run:
            continue
        cont = dict(o.content or {})
        if old:
            cont["calibrated_history"] = [*(cont.get("calibrated_history") or []), {**old, "replaced_at": stamp, "by": "rescore"}]
        cont.setdefault("heuristic_confidence", o.confidence)
        cont["calibrated"] = new
        o.content = cont  # a new dict: the JSON column sees the change
        o.confidence = new["p"]
        if open_:
            o.needs_review = review
    if not dry_run and rep["fields"]:
        if doc.status in ("needs_review", "processed"):
            rows = db.scalars(select(AIOutput.id).where(AIOutput.document_id == doc.id, AIOutput.needs_review.is_(True),
                                                        AIOutput.review_status == "unreviewed",
                                                        AIOutput.output_type.in_(("extraction", "line_item")))).first()
            doc.status = "needs_review" if rows else "processed"
        audit.record(db, "confidence.rescored", claim_id=doc.claim_id, entity="document", entity_id=doc.id,
                     before={"verified": rep["verified_before"], "needs_review": rep["review_before"]},
                     after={"verified": rep["verified_after"], "needs_review": rep["review_after"], "fields": rep["fields"],
                            "signals": cf.SIGNALS_VERSION, "weights_fitted": model.meta.get("fitted")},
                     reason="Confidence scored again under the current signals and weights; values unchanged",
                     actor="rescore")
    return rep


def rescore_claim(db: Session, claim_id: str, model: cf.Model | None = None, *, dry_run: bool = False) -> list[dict]:
    from app.services import workflow

    docs = db.scalars(select(Document).where(Document.claim_id == claim_id).order_by(Document.uploaded_at)).all()
    reps = [r for d in docs if (r := rescore_document(db, d, model, dry_run=dry_run))["fields"]]
    if not dry_run and reps:
        workflow.refresh(db, claim_id)
    return reps


def backup() -> Path:
    """A consistent copy of the database this process uses (sqlite's backup API, safe while the server has it open),
    next to it in backups/: data/backups/app-pre-rescore-<time>.db for the real one."""
    from app.db import engine

    src = Path(engine.url.database or Path(settings.data_dir) / "app.db")
    dst = src.parent / "backups" / f"{src.stem}-pre-rescore-{time.strftime('%Y%m%d-%H%M%S')}.db"
    dst.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(src) as s, sqlite3.connect(dst) as d:
        s.backup(d)
    return dst


def main(argv=None) -> None:
    from app.db import SessionLocal
    from app.models import Claim

    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    who = ap.add_mutually_exclusive_group(required=True)
    who.add_argument("--claim", action="append", help="claim id (repeatable)")
    who.add_argument("--all", action="store_true", help="every claim")
    ap.add_argument("--dry-run", action="store_true", help="count what would change; write nothing")
    ap.add_argument("--no-backup", action="store_true")
    a = ap.parse_args(argv)
    model = cf.load_weights()
    if model is None:
        raise SystemExit("no confidence weights fit this code: python -m app.eval.calibrate fit --write")
    if not a.dry_run and not a.no_backup:
        print(f"backup: {backup()}")
    with SessionLocal() as db:
        ids = a.claim or [c.id for c in db.scalars(select(Claim).order_by(Claim.id))]
        for cid in ids:
            reps = rescore_claim(db, cid, model, dry_run=a.dry_run)
            tot = {k: sum(r[k] for r in reps) for k in ("fields", "verified_before", "verified_after", "review_before",
                                                        "review_after")}
            print(f"{cid}: {len(reps)} document(s), {tot['fields']} fields | verified {tot['verified_before']} -> "
                  f"{tot['verified_after']} | needing review {tot['review_before']} -> {tot['review_after']}"
                  f"{' (dry run)' if a.dry_run else ''}")
        if not a.dry_run:
            db.commit()


if __name__ == "__main__":
    main()
