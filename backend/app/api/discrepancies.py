"""The discrepancies a person decides on the Supporting page (disc-v1, 1 Dec 2026).

The user asked for the photos that disagree with the text about them ("the text says replace the whole door, the photo
shows a small stain"), and the documents that describe the damage, its cause or the reports differently, in one place
for a decision. Their choice (1 Dec): damage, cause and reports here; the statement of loss, the settlement letter and
the intake checks stay on their own pages, with a link (`elsewhere`). Invoice leakage (FIN.*) stays in its groups.

Each card is one finding, read from the stored findings of every stage: the rules attach both sides
(`data.compare`, services/disc.py); a finding raised before that falls back to its title, detail and refs. A decision
goes through the usual disposition endpoint, with the finding's own stage permission (`can_act`)."""
from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.claims import finding_view
from app.api.common import get_claim
from app.db import get_db
from app.models import OPEN_FINDING, Finding, User
from app.services import disc
from app.services.auth import STAGE_PERM, can, current_user
from app.stages import label, route

router = APIRouter(prefix="/api", tags=["discrepancies"])

# the differences that stay on their own pages (the user's choice, 1 Dec): counted here, with a link
ELSEWHERE = (("SOL.", "Statement of loss"), ("SET.letter.", "Settlement letter"), ("ICR.", "Initial review checks"))
SEVERITY = {"blocker": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
# what a photo cannot show, said once per card (the reviewer weighs it; never a conclusion)
CANT_SHOW = {
    "photo_text": "A photo shows only what is in frame: not hidden damage, the back or inside of an item, or whether new "
                  "work would match what is left.",
    "PHO.roof_condition": "A photo cannot show a roof's age, replacement year or remaining life.",
    "PHO.scope.paint": "The number of coats cannot be set from a photo.",
}


def kind_of(f: Finding) -> str | None:
    return disc.kind_of(f.code, f.data)


def photo_of(f: Finding) -> str | None:
    """The photo a photo-vs-text card shows: its compare side's photo, else the photo the finding is about."""
    cmp = (f.data or {}).get("compare") or {}
    for s in (cmp.get("right"), cmp.get("left")):
        p = (s or {}).get("photo") or {}
        if p.get("document_id"):
            return p["document_id"]
    return (f.data or {}).get("photo")


def gone(f: Finding) -> bool:
    """The rules resolved it: the difference is no longer there (FindingSink.close_unseen). A person's "resolved" stays."""
    return f.status == "resolved" and (f.disposition or {}).get("by") == "system"


def card(f: Finding, kind: str, user: User, locked: bool) -> dict:
    data = f.data or {}
    cmp = data.get("compare") if data.get("disc") else None  # an older row's compare (ICR, FIN) is another shape
    family = next((k for k in CANT_SHOW if f.code.startswith(k)), kind)
    return {"id": f.id, "kind": kind, "topic": data.get("topic") or f.title, "answer": (cmp or {}).get("why") or f.title,
            "compare": cmp, "finding": finding_view(f), "open": f.status in OPEN_FINDING,
            "stage": f.stage_key, "stage_label": label(f.stage_key), "stage_route": route(f.stage_key),
            "can_act": can(user, STAGE_PERM.get(f.stage_key, "admin.manage")) and not locked,
            "cant_show": CANT_SHOW.get(family) if kind == "photo_text" else None,
            "photo": photo_of(f) if kind == "photo_text" else None, "also": []}


def order(c: dict) -> tuple:
    """Photo vs text first, then the worst, then the largest amount (a Decimal string; never a float), then the oldest."""
    f = c["finding"]
    return (c["kind"] != "photo_text", SEVERITY.get(f["severity"], 5), -Decimal(f["amount"] or 0), f["created_at"] or "")


def together(c: dict) -> tuple | None:
    """The readings one card shows: the photo checks that cite the same photo (EVD.text_photo and EVD.scope_photo), and
    the differences between documents on one topic in one stage (the report check and the report-to-report check both
    raise "Date of loss: 18 Sep against 17 Sep")."""
    if c["kind"] == "photo_text":
        p = c["photo"] if c["finding"]["code"].startswith("EVD.") else None
        return ("photo", p) if p else None
    return ("topic", c["stage"], " ".join(str(c["topic"] or "").lower().split()))


@router.get("/claims/{claim_id}/discrepancies")
def discrepancies(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = get_claim(db, claim_id)
    fs = list(db.scalars(select(Finding).where(Finding.claim_id == claim_id).order_by(Finding.created_at)))
    cards = [card(f, k, user, c.locked) for f in fs if not gone(f) and (k := kind_of(f))]
    # one card per photo, and per topic: the strongest open reading leads, the others ride under `also`, each decided on
    # its own (a decided one stays in the card, with its decision and Reopen). The card keeps its place, its strongest
    # reading's, until every reading on it is decided; then it moves to the decided list
    groups: dict[tuple, list[dict]] = {}
    shown: list[tuple[tuple, dict]] = []
    for x in cards:
        k = together(x)
        if k is None:
            shown.append((order(x), x))
        else:
            groups.setdefault(k, []).append(x)
    for g in groups.values():
        g.sort(key=order)
        lead = next((x for x in g if x["open"]), g[0])
        lead["also"] = [x for x in g if x is not lead]
        shown.append((order(g[0]), lead))
    open_ = [x for _, x in sorted((s for s in shown if s[1]["open"]), key=lambda s: s[0])]
    decided = [x for _, x in sorted((s for s in shown if not s[1]["open"]), key=lambda s: s[0])]
    photo = sum(1 for x in open_ if x["kind"] == "photo_text")
    elsewhere = []
    for prefix, what in ELSEWHERE:
        hits = [f for f in fs if f.code.startswith(prefix) and f.status in OPEN_FINDING]
        if hits:
            elsewhere.append({"label": what, "count": len(hits), "stage": hits[0].stage_key,
                              "stage_label": label(hits[0].stage_key), "stage_route": route(hits[0].stage_key)})
    return {"claim_id": claim_id, "locked": c.locked, "open": open_, "decided": decided,
            # cards, and the decisions they carry (a merged card carries 2+): "3 of 15 decided" counts decisions
            "counts": {"photo_text": photo, "text_text": len(open_) - photo, "open": len(open_), "decided": len(decided),
                       "open_findings": sum(1 for x in cards if x["open"]),
                       "decided_findings": sum(1 for x in cards if not x["open"])},
            "elsewhere": elsewhere}
