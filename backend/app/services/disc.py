"""One shape for a discrepancy a person decides on the Supporting page (disc-v1, 1 Dec 2026).

The user asked to see, side by side, where the file disagrees with itself: a photo against the text about it ("the
text says replace the whole door, the photo shows a small stain"), and documents that describe the damage, its cause
or the reports differently. The rules that raise those findings attach `data.disc` ("photo_text" | "text_text"),
`data.topic` (what is compared: "Cause of loss", "Carpet replacement") and `data.compare`, the two-sided shape the
invoice findings already use (rules/financial.py side()): {left, right, why, steps}. A side: who says it (`role`),
the document (`label`, `document_id`), the words (`quote`, clipped) or the values, a `note`, its `refs`, and for a
photo the box the reader kept (`photo`). The view falls back to title, detail and refs for findings raised before.

Payload rules: quotes are clipped to QUOTE_MAX characters; `outcome`, `submitted`, `value` and `reference` are never
keys of this shape, because the rule-check ledger reads them from a finding's data.
"""
from __future__ import annotations

import re

VERSION = "disc-v1"
QUOTE_MAX = 240
REFS_MAX = 6

# The findings the Supporting page lists, by code, for rows raised before `data.disc` (the user's choice, 1 Dec: damage,
# cause and reports here; the statement of loss, the settlement letter and the intake checks stay on their own pages).
PHOTO_CODES = ("PHO.count.", "PHO.scope.carpet", "PHO.scope.paint", "PHO.scope.dishwasher", "PHO.roof_condition",
               "EVD.scope_photo", "EVD.text_photo")
TEXT_CODES = ("ADJ.contradiction.", "ADJ.rpt.", "ADJ.progress.", "ADJ.scope_expanded", "ADJ.scope_missing",
              "ADJ.expert_fee_vs_invoice", "EVD.cross_doc", "EST.X03")
NOT_HERE = ("PHO.scope.dishwasher_overlap",)  # an overlap of two estimate lines: the estimate page's, like EST.X01


def kind_of(code: str, data: dict | None) -> str | None:
    """"photo_text", "text_text", or None when the finding is not a discrepancy for the Supporting page."""
    if code.startswith(NOT_HERE):
        return None
    d = (data or {}).get("disc")
    if d in ("photo_text", "text_text"):
        return d
    return "photo_text" if code.startswith(PHOTO_CODES) else "text_text" if code.startswith(TEXT_CODES) else None


def clip(text, n: int = QUOTE_MAX) -> str | None:
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    return None if not t else t if len(t) <= n else t[: n - 1].rstrip() + "…"


def doc_of(refs) -> str | None:
    return next((r.get("document_id") for r in refs or [] if isinstance(r, dict) and r.get("document_id")), None)


def value(label: str, v, money: bool = False) -> dict:
    return {"label": label, "value": None if v is None else str(v), "money": money, "printed": None}


def side(role: str, label: str | None = None, *, text=None, refs=None, values: list | None = None, note: str | None = None,
         photo: dict | None = None, document_id: str | None = None) -> dict:
    """One side: `role` names who says it ("FNOL", "Adjuster report 2", "Estimate", "Photo")."""
    rs = [r for r in (refs or []) if isinstance(r, dict)][:REFS_MAX]
    out = {"role": role, "label": label or role, "document_id": document_id or doc_of(rs), "lines": [],
           "values": values or [], "note": clip(note, 200), "quote": clip(text), "refs": rs}
    if photo:
        out["photo"] = photo
    return out


def shows(b: dict | None) -> str | None:
    """What a kept damage box shows, in the reader's words: "Water staining on the lower door panel"."""
    if not b:
        return None
    d = str(b.get("description") or "").strip()
    if d:
        return clip(d[:1].upper() + d[1:], 160)
    dmg, comp = str(b.get("damage_type") or "").replace("_", " "), str(b.get("component") or "").replace("_", " ")
    return clip(f"{dmg or 'Visible damage'} on the {comp}" if comp else dmg or None, 160)


def photo_side(p: dict, b: dict | None, *, note: str | None = None, role: str = "Photo", item_box=None,
               share: float | None = None, whole: bool | None = None, item: str | None = None) -> dict:
    """The photo side: the photo, the damage box kept from its reading, what it shows; with a whole-item check, the
    item's box, the damaged share of it and whether the whole item is in frame (rules/evidence.py scope_photo)."""
    ref = {"document_id": p["document_id"], "page": 1, "bbox": (b or {}).get("bbox"),
           **({"observation": b["index"]} if b and b.get("index") is not None else {})}
    return side(role, p.get("filename"), text=shows(b), refs=[ref], note=note, document_id=p["document_id"],
                photo={"document_id": p["document_id"], "box": (b or {}).get("bbox"), "severity": (b or {}).get("severity"),
                       "item_box": item_box, "share": share, "whole": whole, "item": item})


def step(label: str, v, op: str | None = None, result: bool = False) -> dict:
    """One step of how a gap is worked out, in the invoice findings' shape (rules/financial.py step())."""
    return {"label": label, "value": None if v is None else str(v), "unit": None, "qty": False, "op": op, "printed": None,
            "result": result}


def payload(kind: str, topic: str, left: dict, right: dict, why: str | None = None, steps: list | None = None) -> dict:
    """data for a finding: {disc, topic, compare, disc_version}. `kind`: "photo_text" | "text_text"."""
    return {"disc": kind, "topic": topic, "disc_version": VERSION,
            "compare": {"left": left, "right": right, "why": clip(why, 300), "steps": steps or []}}
