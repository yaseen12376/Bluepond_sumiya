"""rooms-v1 (2 Dec 2026; ROOMS, off by default): the estimate and the adjuster report compared room by room, for the
Estimate > Rooms tab.

- GET /api/claims/{id}/rooms: one card per estimate room. Rooms with an open flag come first, then rooms that need a
  pairing, then pairs another rule raises, then decided and checked rooms. Also the report's rooms the estimate does
  not have, the lines and statements the cards point to, and photo-read progress. Read only: the rules run
  (rules/rooms.py) raises the flags and the review list decides them, so each flag carries its finding's id and status.
- POST /api/claims/{id}/rooms/pair: a reviewer pairs a report room with an estimate room, or removes their pairing.
  Stored as a Correction (entity room_alias) with an audit row, then the rules re-run. A suggested pair is confirmed
  in one click; any other pairing needs a reason."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import get_claim, j
from app.config import settings
from app.db import get_db
from app.models import OPEN_FINDING, Claim, Correction, Finding, User
from app.services import audit, workflow
from app.services.auth import current_user, require
from app.services.jobs import enqueue
from app.services.rooms import VERSION as ROOMS_VERSION
from app.services.rooms import brief, checks, photo_room
from app.services.rooms import ledger as lg
from app.services.rules import finding_id

router = APIRouter(prefix="/api", tags=["rooms"])

# needs you (an open flag; a room to pair), raised elsewhere, then done
STATE_ORDER = {"open": 0, "pair": 1, "elsewhere": 2, "decided": 3, "checked": 4, "not_described": 5}
STATE_LABEL = {"open": "Needs you", "pair": "Pair the rooms", "elsewhere": "Raised by another check",
               "decided": "Decided", "checked": "Checked", "not_described": "Not in the adjuster report"}


def _line(l: dict) -> dict:
    return {**checks._line_view(l), "excluded": bool(l.get("excluded")), "items": l.get("items") or []}


def _statement(s: dict) -> dict:
    notes = [{"item": n["item"], "grade": n.get("grade"), "why": n.get("why"), "wet": bool(n.get("wet")),
              "quote": n.get("quote")} for n in s.get("notes") or []]
    return {**checks._stmt_view(s), "room_id": s["room"].id if s.get("room") else None, "notes": notes}


def _flag(f: dict, row: Finding | None, status: dict[str, str], lines: dict | None = None) -> dict:
    """One room flag as the rules computed it, with its finding: `finding_id` and `status` are None until the rules
    have run with ROOMS on. `supersedes`: the EST.L10 findings on the same lines (kept; the list folds the two).
    `check_line`: the "what to check" advice shown, the model's line once it passed its checks, else the template
    (services/rooms/brief.py)."""
    return {"key": f["key"], "code": f["code"], "item": f.get("item"), "severity": f["severity"], "title": f["title"],
            "check_line": brief.line_for(None if row is None else row.id, f["data"], lines),
            "detail": f["detail"], "amount": f["amount"], "refs": f["refs"], "data": f["data"],
            "finding_id": row.id if row else None, "status": row.status if row else None,
            "open": row is None or row.status in OPEN_FINDING, "disposition": row.disposition if row else None,
            "supersedes": [{"finding_id": s, "status": status.get(s)} for s in f["data"].get("supersedes") or []]}


def _state(card: dict, flags: list[dict]) -> str:
    if any(f["open"] for f in flags):
        return "open"
    if not card["matched"]:
        return "pair" if card["suggested"] else "not_described"
    if any(ch.get("by") for c in card["cells"] for ch in c["checks"]):
        return "elsewhere"
    return "decided" if flags else "checked"


def view(db: Session, claim: Claim) -> dict:
    """The Rooms tab's data. Empty, with `enabled` false, while ROOMS is off."""
    photo_state = photo_room.mode()
    if not settings.rooms:
        return {"enabled": False, "version": checks.VERSION, "rooms_version": ROOMS_VERSION, "rooms": [],
                "report_only": [], "lines": [], "statements": [], "no_room_lines": [], "documents": {}, "stats": {},
                "photos": {"state": photo_state}, "water": {}}
    res = checks.for_claim(db, claim)
    led = res["ledger"]
    rows = {f.id: f for f in db.scalars(select(Finding).where(Finding.claim_id == claim.id,
                                                              Finding.code.like("ROOM.%")))}
    sup_ids = {s for f in res["findings"] for s in f["data"].get("supersedes") or []}
    status = {f.id: f.status for f in db.scalars(select(Finding).where(Finding.id.in_(sup_ids)))} if sup_ids else {}
    by_key = {f["key"]: f for f in res["findings"]}
    said = brief.stored(db, claim.id)
    shown = photo_room.notes(db, claim, res)
    rep_label = {s["room"].id: s["room"].label for s in led["statements"] if s.get("room") is not None}
    cards = []
    for c in res["rooms"]:
        flags = [_flag(by_key[k], rows.get(finding_id(claim.id, by_key[k]["code"], k)), status, said)
                 for k in c["flags"]]
        fid = {f["key"]: (f["finding_id"], f["status"]) for f in flags}
        cells = [{**cell, "verdict_label": checks.VERDICT_LABEL[cell["verdict"]],
                  "checks": [{**ch, "finding_id": fid.get(ch["key"], (None, None))[0],
                              "status": fid.get(ch["key"], (None, None))[1]} for ch in cell["checks"]]}
                 for cell in c["cells"]]
        card = {**c, "cells": cells, "flags": flags,
                "matched": [{**p, "report_name": rep_label.get(p["report"])} for p in c["matched"]],
                "suggested": [{**p, "report_name": rep_label.get(p["report"])} for p in c["suggested"]],
                "at_stake": sum((f["amount"] for f in flags if f["amount"] is not None and f["open"]), checks.D0),
                "photos": shown["by_card"].get(c["id"], [])}
        card["state"] = _state(card, flags)
        card["state_label"] = STATE_LABEL[card["state"]]
        cards.append(card)
    cards.sort(key=lambda c: (STATE_ORDER[c["state"]], -len(c["flags"]), -c["at_stake"], c["id"]))
    labels = checks.report_labels(db, led.get("report_documents") or [])
    open_flags = [f for c in cards for f in c["flags"] if f["open"]]
    stats = {**res["stats"], "open_flags": len(open_flags),
             "decided_flags": sum(1 for c in cards for f in c["flags"] if not f["open"]),
             "at_stake": sum((f["amount"] for f in open_flags if f["amount"] is not None), checks.D0),
             "by_state": {s: sum(1 for c in cards if c["state"] == s) for s in STATE_ORDER}}
    photos = led.get("photos") or {}
    return {"enabled": True, "version": checks.VERSION, "rooms_version": ROOMS_VERSION, "rooms": cards,
            "report_only": [{**r, "suggested": [{**p, "report_name": rep_label.get(p["report"])} for p in r["suggested"]]}
                            for r in res["report_only"]],
            "lines": [_line(l) for l in led["lines"]], "statements": [_statement(s) for s in led["statements"]],
            "no_room_lines": led.get("no_room_lines") or [],
            "documents": {"estimate": led.get("estimate_document"),
                          "reports": [{"id": d, "label": labels[d]} for d in led.get("report_documents") or []]},
            "stats": stats, "water": res["water"],
            "photos": {"state": photo_state, "paired": photo_room.paired(), "estimate": len(photos.get("estimate") or []),
                       "report": len(photos.get("report") or []), "read": shown["read"],
                       "unplaced": shown["unplaced"]}}


@router.get("/claims/{claim_id}/rooms")
def claim_rooms(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return j(lg.jsonable(view(db, get_claim(db, claim_id))))


class Pair(BaseModel):
    report_room: str
    estimate_room: str | None = None  # None or "" removes the reviewer's pairing (the name match still applies)
    reason: str | None = None


@router.post("/claims/{claim_id}/rooms/pair")
def pair_rooms(claim_id: str, body: Pair, db: Session = Depends(get_db), user: User = Depends(require("estimate.review"))):
    c = get_claim(db, claim_id)
    if not settings.rooms:
        raise HTTPException(409, "Room-by-room checks are off")
    if c.locked:
        raise HTTPException(423, "Claim is closed and locked")
    led = lg.build(db, c)
    report_ids = {s["room"].id for s in led["statements"] if s.get("room") is not None}
    est_ids = {r["id"] for r in led["rooms"]}
    new = (body.estimate_room or "").strip()
    if body.report_room not in report_ids:
        raise HTTPException(400, "The adjuster report has no room with that id")
    if new and new not in est_ids:
        raise HTTPException(400, "The estimate has no room with that id")
    prev = lg.room_aliases(db, claim_id).get(body.report_room, "")
    if prev == new:
        return {"changed": False, "report_room": body.report_room, "estimate_room": new or None}
    suggested = any(x["report"] == body.report_room and x["estimate"] == new
                    for r in led["rooms"] + led["report_only"] for x in r.get("suggested") or [])
    reason = (body.reason or "").strip()
    if not reason:
        if not (new and suggested):
            raise HTTPException(400, "A reason is required to pair rooms the checks did not suggest, or to unpair them")
        reason = "Confirmed the suggested pair"
    db.add(Correction(claim_id=claim_id, ai_output_id=None, entity=lg.ALIAS_ENTITY, field=body.report_room,
                      original_value=prev, corrected_value=new, reason=reason, user_id=user.id))
    audit.record(db, "rooms.paired" if new else "rooms.unpaired", user=user, claim_id=claim_id, entity="room",
                 entity_id=body.report_room, before={"estimate_room": prev or None}, after={"estimate_room": new or None},
                 reason=reason, stage_key="estimate", rule_version=checks.VERSION)
    enqueue(db, "crosscheck", claim_id, message="Re-running rules after a room pairing")
    workflow.refresh(db, claim_id)
    db.commit()
    return {"changed": True, "report_room": body.report_room, "estimate_room": new or None}
