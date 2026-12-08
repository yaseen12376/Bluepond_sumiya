"""Estimate > Rule Checks (the client's "Claim Audit System" prototype, 7 Dec 2026): the ten legacy estimate rules as
categories, each with its flagged line items, and a reviewer's work on them kept as corrections.

- A machine item is a line a rule flagged (its finding, origin "rule"); its values are the estimate's as read, with the
  line corrections the Estimate page saved. A person's item is a manual finding (EST.manual) filed under a rule, holding
  the values that person typed.
- Status is the finding's own decision, so the Review tab and Rule Checks always agree: Pending = open, Potential =
  confirmed (accepted; nothing is deducted here: deducting stays "Confirm and deduct" in Review), Acceptable = resolved,
  no issue. Acceptable and Pending need a reviewer note, as everywhere else.
- Corrected Amount, corrected values, comments and Delete (hidden, with a reason) live in rule_check_edits, never on the
  finding or the estimate. Deleting an item still open resolves it as no issue with the same reason, so nothing stays
  open out of sight.
- Leakage Identified per item (Decimal): 0 when Acceptable; Total − Corrected Amount when one is set (never below 0);
  else the flagged amount. Every change writes an audit row.
"""
from __future__ import annotations

import uuid
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.claims import _decide
from app.api.common import get_claim, j
from app.db import get_db, now
from app.models import Finding, RuleCheckEdit, User
from app.services import audit, workflow
from app.services.auth import can, current_user, require
from app.services.rules import estimate as est
from app.services.rules import finding_id

router = APIRouter(prefix="/api", tags=["rule-checks"])
D0 = Decimal("0")
CENT = Decimal("0.01")

CATEGORIES = [("EST.L01", "Large Exposure Line Items"), ("EST.L02", "Manual Bid / Asterisk Items"),
              ("EST.L03", "Labour Hour Thresholds"), ("EST.L04", "Open Items"), ("EST.L05", "Vendor Administration Expenses"),
              ("EST.L06", "Condition Check"), ("EST.L07", "Specialist Assignment"), ("EST.L08", "O&P Application Accuracy"),
              ("EST.L09", "Tax Application Accuracy"), ("EST.L10", "Carpet Replacement")]
NAMES = dict(CATEGORIES)
ALERTS = {"EST.L01": f"RCV/ACV/TOTAL exceeds the defined {est.usd(est.LARGE_LINE)} threshold. Please Review.",
          "EST.L03": f"Labour hours exceed the configured {est.plain(est.LABOUR_HOURS)}-hour threshold for this trade. Please Review."}
STATUSES = ("Potential", "Acceptable", "Pending")
TO_FINDING = {"Potential": "accepted", "Acceptable": "rejected", "Pending": "open"}
VALUE_KEYS = ("section", "description", "page", "rcv", "acv", "total", "leak")
MONEY_KEYS = ("rcv", "acv", "total", "leak")


def status_of(f: Finding) -> str:
    if f.status == "accepted":
        return "Potential"
    if f.status in ("open", "under_review"):
        return "Pending"
    return "Acceptable"


def dec(v) -> Decimal | None:
    if v is None or v == "":
        return None
    try:
        d = Decimal(str(v).replace(",", "").replace("$", "").strip())
    except InvalidOperation:
        raise HTTPException(400, f"{v!r} is not an amount") from None
    if not d.is_finite():
        raise HTTPException(400, f"{v!r} is not an amount")
    return d.quantize(Decimal("0.01"))


def _clean(values: dict) -> dict:
    """A person's values in the stored shape: amounts as exact strings, the page as a whole number, words trimmed."""
    out: dict = {}
    for k, v in values.items():
        if k not in VALUE_KEYS:
            raise HTTPException(400, f"{k} cannot be set here")
        if k in MONEY_KEYS:
            d = dec(v)
            if d is not None and d < 0:
                raise HTTPException(400, f"{k} cannot be negative")
            out[k] = j(d)
        elif k == "page":
            try:
                out[k] = int(v) if v not in (None, "") else None
            except (TypeError, ValueError):
                raise HTTPException(400, "page must be a whole number") from None
        else:
            out[k] = (str(v).strip()[:240] or None) if v is not None else None
    return out


def leakage(item: dict) -> Decimal:
    if item["status"] == "Acceptable":
        return D0.quantize(CENT)
    total, corr = dec(item.get("total")), dec(item.get("corrected_amount"))
    if corr is not None and total is not None:
        return max(D0, total - corr).quantize(CENT)
    return (dec(item.get("leak")) or D0).quantize(CENT)


def _machine_values(f: Finding, line: dict | None, hit: dict | None) -> dict:
    if line:
        page = next((r.get("page") for r in line.get("refs") or [] if r.get("page")), None)
        total = line.get("total") if isinstance(line.get("total"), Decimal) else None
        return {"section": line.get("room") or None, "description": f"{est.lid(line)}. {line.get('description') or ''}".strip(),
                "page": page, "rcv": j(total), "acv": j(line.get("acv") if isinstance(line.get("acv"), Decimal) else None),
                "total": j(total), "leak": j(f.amount)}
    page = next((r.get("page") for r in (f.source_refs or []) if r.get("page")), None)
    return {"section": None, "description": (hit or {}).get("title") or f.title, "page": page, "rcv": None, "acv": None,
            "total": None, "leak": j(f.amount)}


def _item(f: Finding, base: dict, edit: RuleCheckEdit | None, note: str | None) -> dict:
    vals = {**base, **((edit.values or {}) if edit else {})}
    corrected = {k: {"machine": base.get(k), "value": v} for k, v in ((edit.values or {}) if edit else {}).items() if base.get(k) != v}
    item = {"id": f.id, "kind": "person" if f.code == "EST.manual" else "machine", "rule": (f.data or {}).get("rule") or f.code,
            **vals, "corrected_amount": j(edit.corrected_amount) if edit else None, "status": status_of(f),
            "finding_status": f.status, "note": note, "refs": f.source_refs or [], "corrected": corrected,
            "comments": list(edit.comments or []) if edit else [], "hidden": bool(edit and edit.hidden_at),
            "hidden_reason": edit.hidden_reason if edit else None, "decided_by": (f.disposition or {}).get("by")}
    item["leakage"] = j(leakage(item))
    return item


def build(db: Session, claim_id: str) -> dict:
    c = get_claim(db, claim_id)
    vs = est.versions(db, c)
    fs = {f.id: f for f in db.scalars(select(Finding).where(Finding.claim_id == claim_id, Finding.stage_key == "estimate"))}
    edits = {e.finding_id: e for e in db.scalars(select(RuleCheckEdit).where(RuleCheckEdit.claim_id == claim_id))}
    per: dict[str, list[dict]] = {code: [] for code, _ in CATEGORIES}
    if vs:
        r = est.review(db, c, vs[-1])
        lines = {l["output_id"]: l for l in r["version"]["lines"]}
        for rule in r["rules"]:
            if rule["id"] not in per:
                continue
            for h in rule["hits"]:
                f = fs.get(finding_id(claim_id, rule["id"], h["key"]))
                if f is None or (f.status == "resolved" and (f.disposition or {}).get("by") == "system"):
                    continue
                base = _machine_values(f, lines.get(h["output_id"] or ""), h)
                per[rule["id"]].append(_item(f, base, edits.get(f.id), h.get("detail")))
    for f in fs.values():  # a person's items, filed under a rule
        rule = (f.data or {}).get("rule")
        if f.code == "EST.manual" and rule in per:
            base = {k: (f.data or {}).get("item", {}).get(k) for k in VALUE_KEYS}
            per[rule].append(_item(f, base, edits.get(f.id), f.detail))
    cats = []
    for code, name in CATEGORIES:
        items = per[code]
        shown = [i for i in items if not i["hidden"]]
        n = {s: sum(i["status"] == s for i in shown) for s in STATUSES}
        cats.append({"code": code, "name": name, "items": items, "count": len(shown), "hidden": len(items) - len(shown),
                     "leakage": j(sum((dec(i["leakage"]) or D0 for i in shown), D0).quantize(CENT)), "counts": n,
                     "status": "Draft" if not shown else ("Pending" if n["Pending"] else "Reviewed"),
                     "alert": ALERTS.get(code) if any(i["kind"] == "machine" for i in shown) else None})
    return {"claim_id": c.id, "locked": c.locked, "version": vs[-1]["label"] if vs else None, "categories": cats,
            "leakage": j(sum((dec(x["leakage"]) or D0 for x in cats), D0).quantize(CENT)), "statuses": list(STATUSES)}


@router.get("/claims/{claim_id}/rule-checks")
def rule_checks(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    out = build(db, claim_id)
    return {**out, "can_edit": can(user, "estimate.review") and not out["locked"]}


def _open_claim(db: Session, claim_id: str):
    c = get_claim(db, claim_id)
    if c.locked:
        raise HTTPException(423, "Claim is closed and locked")
    return c


def _finding(db: Session, claim_id: str, fid: str) -> Finding:
    f = db.get(Finding, fid)
    if f is None or f.claim_id != claim_id or not (f.code in NAMES or (f.code == "EST.manual" and (f.data or {}).get("rule") in NAMES)):
        raise HTTPException(404, "That line item is not in Rule Checks on this claim")
    return f


def _edit(db: Session, f: Finding) -> RuleCheckEdit:
    e = db.get(RuleCheckEdit, f.id)
    if e is None:
        e = RuleCheckEdit(finding_id=f.id, claim_id=f.claim_id)
        db.add(e)
    return e


def _current(db: Session, claim_id: str, fid: str) -> dict:
    """The item as the table shows it now (one rebuild; the screens refetch the whole list anyway)."""
    for cat in build(db, claim_id)["categories"]:
        for i in cat["items"]:
            if i["id"] == fid:
                return i
    raise HTTPException(404, "That line item is not in Rule Checks on this claim")


class NewItem(BaseModel):
    rule: str
    description: str
    section: str | None = None
    page: int | None = None
    rcv: str | None = None
    acv: str | None = None
    total: str | None = None
    leak: str | None = None
    corrected_amount: str | None = None


@router.post("/claims/{claim_id}/rule-checks/items")
def add_item(claim_id: str, body: NewItem, db: Session = Depends(get_db), user: User = Depends(require("estimate.review"))):
    """Add Line Item: a person's own flagged line under a rule, filed as a manual finding (open) with their values."""
    c = _open_claim(db, claim_id)
    if body.rule not in NAMES:
        raise HTTPException(400, "Unknown rule category")
    if not body.description.strip():
        raise HTTPException(400, "A line item needs a description")
    vals = _clean({k: getattr(body, k) for k in VALUE_KEYS})
    vals["total"] = vals.get("total") or vals.get("rcv")
    corr = dec(body.corrected_amount)
    if corr is not None and corr < 0:
        raise HTTPException(400, "The corrected amount cannot be negative")
    vs = est.versions(db, c)
    refs = [{"document_id": vs[-1]["document"].id, "page": vals.get("page") or 1}] if vs else []
    fid = finding_id(claim_id, "EST.manual", uuid.uuid4().hex[:10])
    db.add(Finding(id=fid, claim_id=claim_id, stage_key="estimate", code="EST.manual", category="manual", severity="medium",
                   title=vals["description"][:240], detail=f"Added under {NAMES[body.rule]} in Rule Checks", source_refs=refs,
                   data={"manual": True, "rule": body.rule, "item": vals, "config_version": est.CONFIG_VERSION},
                   amount=dec(vals.get("leak")), origin="manual", rule_version=est.CONFIG_VERSION, status="open"))
    if corr is not None:
        db.add(RuleCheckEdit(finding_id=fid, claim_id=claim_id, corrected_amount=corr, updated_by=user.id))
    audit.record(db, "rulecheck.item_added", user=user, claim_id=claim_id, entity="finding", entity_id=fid,
                 after={"rule": body.rule, **vals, "corrected_amount": j(corr)}, stage_key="estimate", finding_id=fid,
                 source_ref=refs[0] if refs else None, config_version=est.CONFIG_VERSION)
    workflow.refresh(db, claim_id)
    db.commit()
    return _current(db, claim_id, fid)


class ItemPatch(BaseModel):
    values: dict | None = None
    corrected_amount: str | None = None
    reason: str | None = None


@router.patch("/claims/{claim_id}/rule-checks/items/{fid}")
def correct_item(claim_id: str, fid: str, body: ItemPatch, db: Session = Depends(get_db), user: User = Depends(require("estimate.review"))):
    """Edit: the values shown and the Corrected Amount, kept beside the item (the finding and the estimate stay as read)."""
    _open_claim(db, claim_id)
    f = _finding(db, claim_id, fid)
    before = _current(db, claim_id, fid)
    e = _edit(db, f)
    if body.values is not None:
        e.values = {**(e.values or {}), **_clean(body.values)}
    if "corrected_amount" in body.model_fields_set:
        corr = dec(body.corrected_amount)
        if corr is not None and corr < 0:
            raise HTTPException(400, "The corrected amount cannot be negative")
        e.corrected_amount = corr
    e.updated_by = user.id
    db.flush()
    after = _current(db, claim_id, fid)
    keys = [*VALUE_KEYS, "corrected_amount", "leakage"]
    changed = {k: after.get(k) for k in keys if before.get(k) != after.get(k)}
    if not changed:
        db.rollback()
        return before
    audit.record(db, "rulecheck.item_corrected", user=user, claim_id=claim_id, entity="finding", entity_id=fid,
                 before={k: before.get(k) for k in changed}, after=changed, reason=(body.reason or "").strip() or None,
                 stage_key="estimate", finding_id=fid, config_version=est.CONFIG_VERSION)
    if f.status == "accepted" and before["leakage"] != after["leakage"]:  # a Potential item carries its leakage as confirmed
        _decide(db, f, user, "accepted", (f.disposition or {}).get("reason") or "", amount=dec(after["leakage"]))
    db.commit()
    return _current(db, claim_id, fid)


class StatusBody(BaseModel):
    ids: list[str]
    status: str
    reason: str = ""


@router.post("/claims/{claim_id}/rule-checks/status")
def set_status(claim_id: str, body: StatusBody, db: Session = Depends(get_db), user: User = Depends(require("estimate.review"))):
    """Status for one item or Approve All: each item's finding gets its own decision and audit row, sharing one group id."""
    _open_claim(db, claim_id)
    if body.status not in STATUSES:
        raise HTTPException(400, f"Status must be one of {', '.join(STATUSES)}")
    if not body.ids:
        raise HTTPException(400, "Pick at least one line item")
    reason = body.reason.strip()
    if body.status != "Potential" and len(reason) < 3:
        raise HTTPException(400, "A reviewer note is required")
    want = TO_FINDING[body.status]
    group = "GRP-" + uuid.uuid4().hex[:10].upper()
    cur = {i["id"]: i for cat in build(db, claim_id)["categories"] for i in cat["items"]}
    changed = 0
    for fid in dict.fromkeys(body.ids):
        f = _finding(db, claim_id, fid)
        if status_of(f) == body.status:
            continue
        amount = None
        if want == "accepted":  # the item's leakage as it stands, its Corrected Amount included
            amount = leakage({**cur.get(fid, {}), "status": "Potential"}) if fid in cur else f.amount
        _decide(db, f, user, want, reason, amount=amount, group=group)
        changed += 1
    workflow.refresh(db, claim_id)
    db.commit()
    return {"changed": changed, "group": group}


class CommentBody(BaseModel):
    text: str


@router.post("/claims/{claim_id}/rule-checks/items/{fid}/comments")
def add_comment(claim_id: str, fid: str, body: CommentBody, db: Session = Depends(get_db), user: User = Depends(require("estimate.review"))):
    _open_claim(db, claim_id)
    f = _finding(db, claim_id, fid)
    text = body.text.strip()
    if not text:
        raise HTTPException(400, "Write a comment first")
    e = _edit(db, f)
    c = {"text": text[:1000], "by": user.name, "user_id": user.id, "at": now().isoformat()}
    e.comments = [*(e.comments or []), c]  # a new list, so the change is saved
    e.updated_by = user.id
    audit.record(db, "rulecheck.comment_added", user=user, claim_id=claim_id, entity="finding", entity_id=fid,
                 after={"comment": c["text"]}, stage_key="estimate", finding_id=fid)
    db.commit()
    return _current(db, claim_id, fid)


class HideBody(BaseModel):
    ids: list[str]
    reason: str = ""
    hidden: bool = True


@router.post("/claims/{claim_id}/rule-checks/hide")
def hide_items(claim_id: str, body: HideBody, db: Session = Depends(get_db), user: User = Depends(require("estimate.review"))):
    """Delete / Delete All: hidden with a reason, never removed. An item still open is resolved as no issue with the same
    reason. Restore shows it again (its decision stays as it is)."""
    _open_claim(db, claim_id)
    reason = body.reason.strip()
    if body.hidden and len(reason) < 3:
        raise HTTPException(400, "Say why these line items are deleted")
    group = "GRP-" + uuid.uuid4().hex[:10].upper()
    n = 0
    for fid in dict.fromkeys(body.ids):
        f = _finding(db, claim_id, fid)
        e = _edit(db, f)
        if bool(e.hidden_at) == body.hidden:
            continue
        if body.hidden:
            e.hidden_at, e.hidden_by, e.hidden_reason = now(), user.id, reason[:300]
            if f.status in ("open", "under_review"):
                _decide(db, f, user, "rejected", reason, group=group)
        else:
            e.hidden_at, e.hidden_by, e.hidden_reason = None, None, None
        e.updated_by = user.id
        audit.record(db, "rulecheck.item_hidden" if body.hidden else "rulecheck.item_restored", user=user, claim_id=claim_id,
                     entity="finding", entity_id=fid, before={"hidden": not body.hidden}, after={"hidden": body.hidden},
                     reason=reason or None, stage_key="estimate", finding_id=fid, correlation_id=group)
        n += 1
    workflow.refresh(db, claim_id)
    db.commit()
    return {"changed": n, "group": group}
