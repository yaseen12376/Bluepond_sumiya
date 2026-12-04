"""rooms-v1 ledger: the estimate and the adjuster report, each read on its own (est_side, adj_side), lined up room by
room (align) and item by item. The Rooms tab shows it; the room checks (checks.py) decide from it.

An item lines up with a report note when both name the same item, or when one names the family's general part and
the other a part of that family ("flooring wet" and a carpet line; "walls stained" and a drywall line). Counts are
only ever compared item for item."""
from __future__ import annotations

import dataclasses
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Claim, Correction
from app.services import billing
from app.services.docs import pages_of
from app.services.rooms import VERSION, adj_side, align, est_side
from app.services.rules import estimate as est

ALIAS_ENTITY = "room_alias"  # Correction.entity: field = the report room's id, corrected_value = the estimate room's


def same_item(a: str, b: str) -> bool:
    if a == b:
        return True
    fa, fb = billing.FAMILY.get(a), billing.FAMILY.get(b)
    return bool(fa) and fa == fb and (billing.GENERAL.get(a) == fa or billing.GENERAL.get(b) == fb)


def item_rows(lines: list[dict], statements: list[dict]) -> list[dict]:
    """[{"item", "family", "lines": [line i], "notes": [{"statement", "note"}]}] for one room: every item the room's
    estimate lines bill for, with the report's notes on that item."""
    rows: dict[str, dict] = {}
    for l in lines:
        for k in l["items"]:
            if k in ("area", "surface_area", "debris"):
                continue
            r = rows.setdefault(k, {"item": k, "family": billing.FAMILY.get(k), "lines": [], "notes": []})
            if l["i"] not in r["lines"]:
                r["lines"].append(l["i"])
    for s in statements:
        for ni, n in enumerate(s["notes"]):
            for k, r in rows.items():
                if same_item(k, n["item"]):
                    r["notes"].append({"statement": s["i"], "note": ni})
    return list(rows.values())


def build_from(e: dict, a: dict, aliases: dict[str, str] | None = None) -> dict:
    """The ledger from the two separate reads. Pure: no database."""
    est_names = {rid: r["name"] for rid, r in e["rooms"].items()}
    rep_names: dict[str, align.RoomName] = {}
    for s in a["statements"]:
        if s["room"] is not None:
            rep_names.setdefault(s["room"].id, s["room"])
    m = align.match(list(est_names.values()), list(rep_names.values()), aliases)
    rooms = []
    for rid, r in e["rooms"].items():
        pairs = [p for p in m["pairs"] if p["estimate"] == rid]
        rep_ids = {p["report"] for p in pairs}
        stmts = [s for s in a["statements"] if s["room"] is not None and s["room"].id in rep_ids]
        lines = [e["lines"][i] for i in r["lines"] if not e["lines"][i]["excluded"]]
        billed = {k for l in lines for k in l["items"]}
        unbilled = sorted({n["item"] for s in stmts for n in s["notes"]
                           if not any(same_item(k, n["item"]) for k in billed)})
        rooms.append({"id": rid, "name": r["name"], "labels": r["labels"], "sizes": r["sizes"],
                      "subrooms": bool(r.get("subrooms")), "groups": r["groups"],
                      "matched": pairs, "suggested": [x for x in m["suggested"] if x["estimate"] == rid],
                      "lines": [l["i"] for l in lines], "statements": [s["i"] for s in stmts],
                      "items": item_rows(lines, stmts), "report_items_not_billed": unbilled})
    report_only = []
    for rid in m["report_only"]:
        report_only.append({"id": rid, "name": rep_names[rid],
                            "statements": [s["i"] for s in a["statements"] if s["room"] is not None and s["room"].id == rid],
                            "suggested": [x for x in m["suggested"] if x["report"] == rid]})
    lines = e["lines"]
    return {"version": VERSION, "rooms": rooms, "report_only": report_only, "lines": lines,
            "statements": a["statements"], "water": a.get("water") or {}, "photos": {"report": a.get("photos") or []},
            "no_room_lines": e.get("no_room") or [], "basis": e.get("basis") or {},
            "stats": {"estimate_rooms": len(est_names), "report_rooms": len(rep_names), "paired": len(m["pairs"]),
                      "suggested": len(m["suggested"]), "lines": len(lines),
                      "lines_in_rooms": sum(1 for l in lines if l["room"] is not None and not l["excluded"]),
                      "statements": len(a["statements"]),
                      "statements_in_rooms": sum(1 for s in a["statements"] if s["room"] is not None)}}


def room_aliases(db: Session, claim_id: str) -> dict[str, str]:
    """{report room id: estimate room id}: the pairs a reviewer made (the latest per report room; "" unpairs)."""
    out: dict[str, str] = {}
    for c in db.scalars(select(Correction).where(Correction.claim_id == claim_id, Correction.entity == ALIAS_ENTITY)
                        .order_by(Correction.id)):
        out[c.field] = c.corrected_value or ""
    return {k: v for k, v in out.items() if v}


def build(db: Session, claim: Claim) -> dict:
    """The ledger of one claim: the current estimate version (reviewer corrections applied, set-aside lines left out)
    against the adjuster reports."""
    v = est.current_version(db, claim)
    a = adj_side.read(db, claim.id)
    if v is None:
        e = {"lines": [], "rooms": {}, "basis": {}, "no_room": []}
    else:
        v = est.effective(db, claim.id, v)
        e = est_side.read(v, {p.number: p.lines or [] for p in pages_of(db, v["document"])})
    out = build_from(e, a, room_aliases(db, claim.id))
    out["estimate_document"] = v["document"].id if v else None
    out["report_documents"] = a.get("documents") or []
    if v is not None:
        out["photos"]["estimate"] = [{"document_id": ph.id, "parent_id": d.id, "page": (ph.source or {}).get("page"),
                                      "caption": (ph.source or {}).get("caption") or None}
                                     for ph, d in adj_side._figures(db, claim.id, [v["document"]])]
    return out


def jsonable(x):
    """The ledger as JSON: rooms as their view, amounts as strings."""
    if isinstance(x, align.RoomName):
        return x.view()
    if isinstance(x, Decimal):
        return str(x)
    if isinstance(x, dict):
        return {str(k): jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, set, frozenset)):
        return [jsonable(v) for v in x]
    if dataclasses.is_dataclass(x) and not isinstance(x, type):
        return jsonable(dataclasses.asdict(x))
    return x
