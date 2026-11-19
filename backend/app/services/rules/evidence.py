"""Evidence rules (plan step 3, 19 Nov 2026): review signals from the photo checks and from the damage descriptions
compared across documents. No money effect, and no accusation: a person reads the texts and looks at the photo.

- EVD.text_photo: a photo check does not support, or only partly supports, what a text of the file says about the
  photo (photo-v4's `photo_claim` outputs; each verdict is the code's, from the model's answers).
- EVD.cross_doc: documents describe one area and part differently: extent, severity, presence, repair against replace,
  or two measurements (services/descriptions.py, rules only)."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AIOutput, Document
from app.services import descriptions as ds
from app.services import evidence as ev
from app.vision import photo_claims as pc

KIND_LABEL = {"extent": "how much is damaged", "severity": "how bad it is", "presence": "whether the damage is there",
              "action": "repair or replace", "quantity": "the measured quantity"}
MAX_IN_DETAIL = 3


def _photo_name(doc: Document) -> str:
    keys = sorted(ev.photo_keys(doc))
    return f"Photo {', '.join(keys)}" if keys else (doc.filename or "Photo")


def text_photo(db: Session, claim_id: str, sink) -> None:
    q = select(AIOutput).where(AIOutput.claim_id == claim_id, AIOutput.output_type == "photo_claim",
                               AIOutput.review_status != "superseded")
    by_photo: dict[str, list[AIOutput]] = {}
    for o in db.scalars(q):
        if (o.content or {}).get("verdict") in ("not_supported", "partly_supported"):
            by_photo.setdefault(o.document_id, []).append(o)
    for photo_id, outs in by_photo.items():
        doc = db.get(Document, photo_id)
        if doc is None or doc.status in ev.INACTIVE:
            continue
        outs.sort(key=lambda o: (o.content.get("verdict") != "not_supported", o.created_at))
        worst = outs[0].content["verdict"]
        lines = [f"Text says {pc.asserted_text(o.content.get('attribute') or '', o.content.get('asserted') or '')}"
                 f" · photo shows {o.content.get('observed') or o.content['verdict'].replace('_', ' ')}"
                 for o in outs[:MAX_IN_DETAIL]]
        more = f" (and {len(outs) - MAX_IN_DETAIL} more)" if len(outs) > MAX_IN_DETAIL else ""
        sink.add("adjuster", "EVD.text_photo",
                 f"{_photo_name(doc)}: the photo does not bear out {len(outs)} statement(s) about it",
                 severity="medium" if worst == "not_supported" else "low", category="evidence",
                 detail="; ".join(lines) + more + ". A review signal: compare the text with the photo.",
                 refs=[r for o in outs[:MAX_IN_DETAIL] for r in (o.source_refs or [])],
                 data={"photo": photo_id, "claims": [o.id for o in outs], "worst": worst, "version": ev.VERSION},
                 key=photo_id)


def cross_doc(db: Session, claim_id: str, sink) -> None:
    view = ds.build(db, claim_id)
    for card in view["cards"]:
        diffs = [d for d in card["differences"] if d["kind"] != "photo"]
        if not diffs:
            continue
        kinds = list(dict.fromkeys(d["kind"] for d in diffs))
        st = card["statements"]
        parts = []
        refs: list[dict] = []
        for d in diffs[:MAX_IN_DETAIL]:
            a, b = st[d["a"]], st[d["b"]]
            parts.append(f"{a['doc_type_label'] or 'A document'} ({a['document']}): {d['a_says']} — \"{a['says'][:110]}\"; "
                         f"{b['doc_type_label'] or 'another document'} ({b['document']}): {d['b_says']} — "
                         f"\"{b['says'][:110]}\"")
            refs += a["refs"] + b["refs"]
        sink.add("adjuster", "EVD.cross_doc",
                 f"{card['title']}: the documents differ on {', '.join(KIND_LABEL[k] for k in kinds)}",
                 severity="low" if kinds == ["severity"] else "medium", category="scope",
                 detail=" | ".join(parts) + ". A review signal with no money effect.", refs=refs,
                 data={"card": card["key"], "kinds": kinds, "differences": diffs[:10], "version": ds.VERSION},
                 key=card["key"])


def run(db: Session, claim_id: str, sink) -> None:
    text_photo(db, claim_id, sink)
    cross_doc(db, claim_id, sink)
