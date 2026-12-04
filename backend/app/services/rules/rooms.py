"""rooms-v1 as rules (ROOMS=on): the room checks (services/rooms/checks.py) as findings and check-ledger rows.

Every flag is a review prompt in the Estimate stage, category "room". That is no leakage category (api/settlement.py
LEAKAGE) and no estimate adjustment (services/settlement.adjustments takes EST.* only), so a room flag never counts as
leakage or moves the settlement: its amount is what the questioned lines put at stake. "Cannot tell" is never a
flag: it is an "unable" row here and a chip on the room card. Off, the module adds nothing, and the room flags of an
earlier run close as "Condition no longer present" (FindingSink.close_unseen), decided ones kept."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Claim
from app.services.rooms import checks

STAGE = "estimate"
NA = {checks.SCOPE: "No room has a replacement of carpet, flooring, walls or a ceiling",
      checks.COUNT: "No room has an item billed by the each (EA)",
      checks.OVERLAP: "No room has two lines in it",
      checks.PAINT: "No room has a paint line with its coats, or its area and the room's size, printed"}
MAX_REASONS = 3


def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else many or one + 's'}"


def ledger_rows(res: dict) -> list[dict]:
    """The check-ledger rows of the codes that raised no flag: pass (compared, none flagged), unable (only "cannot
    tell"), or na (nothing to compare). A code that raised flags has its rows from the findings themselves."""
    flagged = {f["code"] for f in res["findings"]}
    unsure: dict[str, list[str]] = {code: [] for code in checks.FLAG_CODES}
    for card in res["rooms"]:
        label = card["name"].label if hasattr(card["name"], "label") else str(card["name"])
        for c in card["cells"]:
            for chk in c["checks"]:
                if chk["code"] in unsure and chk["verdict"] == "cannot_tell":
                    unsure[chk["code"]].append(f"{label}, {c['name']}: {chk['why']}")
    rows = []
    for code in checks.FLAG_CODES:
        if code in flagged:
            continue
        n, why = res["stats"]["evaluated"][code], unsure[code]
        if n:
            outcome = "pass"
            reason = f"{_plural(n, 'estimate line')} compared room by room; none flagged"
            if why:
                reason += f". {_plural(len(why), 'item')} could not be told"
        elif why:
            outcome = "unable"
            reason = "Could not be told: " + "; ".join(why[:MAX_REASONS]) + (
                f"; and {len(why) - MAX_REASONS} more" if len(why) > MAX_REASONS else "")
        else:
            outcome, reason = "na", NA[code]
        rows.append({"check_id": code, "label": checks.LABELS[code], "outcome": outcome, "value": n or None,
                     "reason": reason, "refs": None})
    return rows


def run(db: Session, claim_id: str, sink) -> None:
    if not settings.rooms:
        return
    claim = db.get(Claim, claim_id)
    if claim is None:
        return
    res = checks.for_claim(db, claim, sink)
    for f in res["findings"]:
        sink.add(STAGE, f["code"], f["title"], severity=f["severity"], category=f["category"], detail=f["detail"],
                 refs=f["refs"], data=f["data"], amount=f["amount"], key=f["key"])
    for row in ledger_rows(res) + res["checks"]:
        sink.check(STAGE, row["check_id"], row["label"], row["outcome"], value=row.get("value"),
                   reason=row["reason"], refs=row.get("refs") or None)
