"""Evidence rules (plan step 3, 19 Nov 2026): review signals from the photo checks and from the damage descriptions
compared across documents. No money effect, and no accusation: a person reads the texts and looks at the photo.

- EVD.text_photo: a photo check does not support, or only partly supports, what a text of the file says about the
  photo (photo-v4's `photo_claim` outputs; each verdict is the code's, from the model's answers). Under claims-v2
  (PHOTO_CHECK=v5, 28 Nov 2026) only "Photo differs" raises it, never "Partly" (extent, severity and count are a
  note, not a prompt); a statement about several photos read as a set raises one finding for the set; a statement
  a reviewer marked "Not an issue" (rejected) raises nothing.
- EVD.cross_doc: documents describe one area and part differently: extent, severity, presence, repair against replace,
  or two measurements (services/descriptions.py, rules only).
- EVD.scope_photo (scope-v1, 1 Dec 2026, PHOTO_SCOPE, off by default): a text replaces an item, or calls its damage
  severe, and every photo of the whole item shows minor damage on a small share of it; or the reverse
  (services/scope_photo.py). Raised from stored item reads only; the share is box geometry."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import AIOutput, Document
from app.services import claims_check as ccs
from app.services import descriptions as ds
from app.services import disc
from app.services import evidence as ev
from app.vision import photo_claims as pc

KIND_LABEL = {"extent": "how much is damaged", "severity": "how bad it is", "presence": "whether the damage is there",
              "action": "repair or replace", "quantity": "the measured quantity"}
MAX_IN_DETAIL = 3


def _photo_name(doc: Document) -> str:
    keys = sorted(ev.photo_keys(doc))
    return f"Photo {', '.join(keys)}" if keys else (doc.filename or "Photo")


def _says_v5(c: dict, names: dict[str, str], db: Session) -> str:
    src = c.get("source") or {}
    did = src.get("document_id")
    if did and did not in names:
        d = db.get(Document, did)
        names[did] = d.filename if d else ""
    where = ", ".join(x for x in (names.get(did) if did else "", f"p. {src['page']}" if src.get("page") else "") if x)
    quote = (c.get("quote") or c.get("says") or "")[:160]
    return f"Text says \"{quote}\"" + (f" ({where})" if where else "")


def text_photo_v5(db: Session, claim_id: str, sink) -> None:
    """claims-v2: one finding per photo with a "Photo differs" statement, one per set statement the photos differ
    from. The detail quotes the text and says what the questions saw, in visual words only."""
    q = select(AIOutput).where(AIOutput.claim_id == claim_id, AIOutput.output_type == "photo_claim",
                               AIOutput.review_status.notin_(("superseded", "rejected")))
    names: dict[str, str] = {}
    by_photo: dict[str, list[AIOutput]] = {}
    for o in db.scalars(q):
        c = o.content or {}
        if c.get("version") == ccs.VERSION and c.get("flag"):
            by_photo.setdefault(o.document_id, []).append(o)
    for photo_id, outs in by_photo.items():
        doc = db.get(Document, photo_id)
        if doc is None or doc.status in ev.INACTIVE:
            continue
        outs.sort(key=lambda o: o.created_at)
        lines = [f"{_says_v5(o.content, names, db)} · {o.content.get('observed') or 'the photo differs'}"
                 for o in outs[:MAX_IN_DETAIL]]
        more = f" (and {len(outs) - MAX_IN_DETAIL} more)" if len(outs) > MAX_IN_DETAIL else ""
        # disc-v1: the first statement next to the photo, for the Supporting page's discrepancies
        c0 = outs[0].content
        src = c0.get("source") or {}
        tref = [{k: v for k, v in src.items() if k in ("document_id", "page", "bbox", "lines")}] if src.get("document_id") else []
        sink.add("adjuster", "EVD.text_photo",
                 f"{_photo_name(doc)}: the photo differs from {len(outs)} statement(s) about it",
                 severity="medium", category="evidence",
                 detail="; ".join(lines) + more + ". A review signal: compare the text with the photo.",
                 refs=[r for o in outs[:MAX_IN_DETAIL] for r in (o.source_refs or [])],
                 data={"photo": photo_id, "claims": [o.id for o in outs], "worst": "not_supported",
                       "version": ccs.VERSION,
                       **disc.payload("photo_text", "What the file says about this photo",
                                      disc.side("The file", names.get(src.get("document_id")) or None,
                                                text=c0.get("quote") or c0.get("says"), refs=tref),
                                      disc.photo_side({"document_id": photo_id, "filename": doc.filename}, None,
                                                      note=c0.get("observed") or "The photo differs"),
                                      f"The photo differs from {len(outs)} statement(s) about it")},
                 key=photo_id)
    for s in ccs.set_findings(db, claim_id):
        if s["verdict"] != "set_not_supported" or s.get("scope") == "each":
            continue  # "each" statements flag the photo that differs, above
        outs = [db.get(AIOutput, oid) for oid in s["outputs"]]
        if any(o is None or o.review_status == "rejected" for o in outs):
            continue
        keys = [k[1:] if k[:1] == "P" and k[1:].isdigit() else k for k in s.get("photos") or []]
        photos = ", ".join(keys[:-1]) + f" and {keys[-1]}" if len(keys) > 1 else "".join(keys) or "these photos"
        seen = ("at least one of the photos plainly shows what the text says is not there" if s.get("assertion") ==
                "absent" else "none of the photos shows it, and at least one shows the part without it")
        sink.add("adjuster", "EVD.text_photo",
                 f"Photos {photos}: the photos differ from a statement about them",
                 severity="medium", category="evidence",
                 detail=f"{_says_v5(outs[0].content, names, db)} · {seen}. A review signal: compare the text with the "
                        "photos.",
                 refs=s.get("refs") or [],
                 data={"set": s["set_key"], "claims": s["outputs"], "worst": "set_not_supported",
                       "version": ccs.VERSION},
                 key=f"set:{s['set_key']}")


def text_photo(db: Session, claim_id: str, sink) -> None:
    if settings.photo_check == "v5":  # the panel shows claims-v2 rows only, and so does the queue
        return text_photo_v5(db, claim_id, sink)
    q = select(AIOutput).where(AIOutput.claim_id == claim_id, AIOutput.output_type == "photo_claim",
                               AIOutput.review_status != "superseded")
    by_photo: dict[str, list[AIOutput]] = {}
    for o in db.scalars(q):
        c = o.content or {}
        if c.get("version") == ccs.VERSION:
            continue  # claims-v2 rows, read only under PHOTO_CHECK=v5
        if c.get("verdict") in ("not_supported", "partly_supported"):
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


def _rooms_judged(db: Session, claim_id: str, sink) -> set:
    """The estimate lines rooms-v1 (ROOMS=on) weighs against the adjuster report's words for their room and item
    (ROOM.scope, consistent or flagged); empty while ROOMS is off."""
    from app.models import Claim
    from app.modules.rooms import checks as room_checks

    return room_checks.covered(db, db.get(Claim, claim_id), sink)["scope"]


def rooms_has_it(d: dict, st: list[dict], judged: set) -> bool:
    """A "repair or replace" difference between an estimate line and the adjuster report that rooms-v1 already weighs
    room by room: not raised a second time. One with any other document (the FNOL, an invoice) stays."""
    if d["kind"] != "action" or not judged:
        return False
    a, b = st[d["a"]], st[d["b"]]
    return any(x["kind"] == "estimate_line" and y["doc_type"] == "adjuster_report"
               and any(r.get("output_id") in judged for r in x["refs"] or []) for x, y in ((a, b), (b, a)))


def cross_doc(db: Session, claim_id: str, sink) -> None:
    view = ds.build(db, claim_id)
    judged = _rooms_judged(db, claim_id, sink)
    for card in view["cards"]:
        st = card["statements"]
        diffs = [d for d in card["differences"] if d["kind"] != "photo" and not rooms_has_it(d, st, judged)]
        if not diffs:
            continue
        kinds = list(dict.fromkeys(d["kind"] for d in diffs))
        parts = []
        refs: list[dict] = []
        for d in diffs[:MAX_IN_DETAIL]:
            a, b = st[d["a"]], st[d["b"]]
            parts.append(f"{a['doc_type_label'] or 'A document'} ({a['document']}): {d['a_says']} — \"{a['says'][:110]}\"; "
                         f"{b['doc_type_label'] or 'another document'} ({b['document']}): {d['b_says']} — "
                         f"\"{b['says'][:110]}\"")
            refs += a["refs"] + b["refs"]
        d0 = diffs[0]  # disc-v1: the first difference's two statements, side by side on the Supporting page
        a0, b0 = st[d0["a"]], st[d0["b"]]
        sink.add("adjuster", "EVD.cross_doc",
                 f"{card['title']}: the documents differ on {', '.join(KIND_LABEL[k] for k in kinds)}",
                 severity="low" if kinds == ["severity"] else "medium", category="scope",
                 detail=" | ".join(parts) + ". A review signal with no money effect.", refs=refs,
                 data={"card": card["key"], "kinds": kinds, "differences": diffs[:10], "version": ds.VERSION,
                       **disc.payload("text_text", card["title"],
                                      disc.side(a0["doc_type_label"] or "A document", a0["document"], text=a0["says"],
                                                refs=a0["refs"], note=d0["a_says"]),
                                      disc.side(b0["doc_type_label"] or "Another document", b0["document"], text=b0["says"],
                                                refs=b0["refs"], note=d0["b_says"]),
                                      f"They differ on {KIND_LABEL[d0['kind']]}"
                                      + (f" (and {len(diffs) - 1} more difference{'s' if len(diffs) > 2 else ''})" if len(diffs) > 1 else ""))},
                 key=card["key"])


def scope_photo(db: Session, claim_id: str, sink) -> None:
    """EVD.scope_photo: the scope a text asks for against the damage every photo of the whole item shows. A review
    signal for the Supporting page; it never names a cause, coverage or fraud."""
    from app.modules.photos import scope_photo as sp

    for r in sp.results(db, claim_id):
        sink.add("adjuster", "EVD.scope_photo", r["title"], severity="medium", category="evidence", detail=r["detail"],
                 refs=r["refs"], data=r["data"], key=r["key"])


def run(db: Session, claim_id: str, sink) -> None:
    text_photo(db, claim_id, sink)
    cross_doc(db, claim_id, sink)
    if settings.photo_scope:
        scope_photo(db, claim_id, sink)
