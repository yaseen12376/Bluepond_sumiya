"""rooms-v1 (2 Dec 2026): the estimate and the adjuster report, each read on its own, then lined up room by room and
item by item (the client's 2 Dec spec). Rules only in this package: what a document says is read with the existing
word lists (services/billing.py for work and items, vision/photo_claims.py for damage and severity words,
services/descriptions.py for area words); no model is asked to compare anything.

- est_side: every estimate line, its room (the room cell when it names a room, else the room heading printed above it),
  its work family (replace, remove, reset, clean ...), its quantity and its coats of paint;
- adj_side: every statement of the adjuster report (damage-inventory rows, report lines, photo captions), its room,
  the items it names, the condition it describes, the counts it states and the water category;
- align: which printed names are rooms and the ladder that pairs an estimate room with a report room;
- checks: the decision tables (D1 scope vs condition, D2 counts, D3 overlapping work, D4 paint vs damage);
- ledger: the room-by-room view the Rooms tab shows and the rule (rules/rooms.py) reads.

Off unless ROOMS=on (config.py): a server restart never picks up half-finished work. Photo checks come later
(ROOM_PHOTO) and stay notes until they pass a held-out test. Flags are prompts for review, never findings of
overcharging, and the amount on a flag is what is at stake, not a saving.

modules-v2 (6 Dec 2026): moved here from app/services/rooms/ (that name still works). MODULE below
describes the module for Admin > Modules."""
from __future__ import annotations

from app.config import settings
from app.modules.base import Module, Part

VERSION = "rooms-v1"


def enabled() -> bool:
    return bool(getattr(settings, "rooms", False))


MODULE = Module(
    key="rooms",
    label="Rooms",
    about="The estimate and the adjuster report checked room by room: counts, paint coats, scope and overlapping work.",
    screens="Rooms tab of the Estimate stage",
    parts=(
        Part("ROOMS", "Room-by-room checks", "Each room's estimate lines are checked against the report's words for it.",
             attr="rooms", note="Count and paint checks raise flags; scope and overlap show as notes only (they failed "
             "their held-out check)."),
        Part("ROOM_PHOTO", "Room photos", "Each room's photos are read for the surfaces the estimate repairs. \"shadow\" "
             "shows them as notes only; \"on\" lets photo check A raise flags.", choices=("off", "shadow", "on"),
             attr="room_photo", note="Photo check A passed its never-seen test: 96 of 100 flags right."),
    ),
)
