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
overcharging, and the amount on a flag is what is at stake, not a saving."""
from __future__ import annotations

from app.config import settings

VERSION = "rooms-v1"


def enabled() -> bool:
    return bool(getattr(settings, "rooms", False))
