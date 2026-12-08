"""ctx-compare-v1 (8 Dec 2026): the claim record against what the FNOL prints, field by field and role by role.

The claim record is typed or auto-filled at intake; the FNOL is read box by box (form-v1), so every value it gives comes
with the box it is printed in. Each record field is compared only with the FNOL value of the same role (the record's
loss location with the FNOL's LOCATION OF LOSS, never with its mailing address) and in its own kind: dates as dates,
types of loss as perils (Water Damage and "water leaking out of ceiling vents" agree; Fire does not), policy numbers
without punctuation, names without entity suffixes, addresses by number, street, unit and ZIP.

When the two differ, the record's value is looked for on the FNOL's form pages: if it is printed there in a box for
something else (the insured's mailing address, the insured's name, the date reported), the finding names that box, so a
person sees why the record holds it. Rules only; nothing stored changes, and a person decides which value is right
(PRD §6: AI proposes, rules validate, people decide)."""
from __future__ import annotations

import re
from datetime import date

from sqlalchemy.orm import Session

from app.models import Claim, Document
from app.vision import form as formmod
from app.vision.document import DocContent
from app.vision import grounding as g

VERSION = "ctx-compare-v1"

# key, label, the claim record's attribute, the FNOL field, kind, the form role the record's value is judged against
FIELDS = (
    ("policy_number", "Policy number", "policy_number", "policy_number", "id"),
    ("insured", "Insured", "insured_name", "insured_name", "name"),
    ("date_of_loss", "Date of loss", "loss_date", "date_of_loss", "date"),
    ("loss_type", "Type of loss", "loss_type", "loss_type", "peril"),
    ("loss_location", "Loss location", "property_address", "property_address", "address"),
)
PERIL_NAME = {"water": "water", "wind": "wind", "hail": "hail", "fire": "fire", "theft": "theft"}
_DATES = re.compile(r"\b\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\b|\b\d{4}-\d{2}-\d{2}\b|"
                    r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.? \d{1,2},? \d{4}\b", re.IGNORECASE)


def _show(kind: str, v) -> str:
    """A value as the finding says it: dates as "20 Aug 2026"."""
    if kind == "date" and isinstance(v, date):
        return f"{v.day} {v.strftime('%b %Y')}"
    return str(v)


def perils(text: str | None) -> set[str]:
    from app.services.rules.initial import PERIL_WORDS
    return {k for k, pat in PERIL_WORDS.items() if text and re.search(pat, text, re.IGNORECASE)}


def fnol_perils(fn: dict) -> tuple[set[str], str]:
    """The FNOL's type of loss as perils, and the words that say it: its kind of loss first; with none, the cause and
    the description (every peril they name, so "fire sprinkler leak" is both)."""
    from app.services.rules.initial import PERIL_WORDS, _fv
    lt = (_fv(fn, "loss_type") or "").strip()
    if lt.lower() in PERIL_WORDS:
        return {lt.lower()}, lt
    said = " ".join(x for x in (lt, _fv(fn, "cause_of_loss"), _fv(fn, "loss_description")) if x)
    return perils(said), said


def _quote(s: str | None, n: int = 90) -> str:
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def _strip_label(s: formmod.Seg) -> str:
    t = re.sub(r"^\[[x ]\]\s*", "", s.text)
    if s.label and t.lower().startswith(s.label.lower()):
        t = t[len(s.label):].lstrip(" :")
    return t.strip()


def _matches(kind: str, want, text: str) -> bool:
    from app.services.rules.initial import compare_names, same_address
    if not text:
        return False
    if kind == "id":
        core = re.sub(r"[^a-z0-9]", "", str(want).lower())
        if len(core) < 4:
            return False
        toks = [re.escape(t) for t in re.findall(r"[A-Za-z0-9]+", str(want))]
        return re.sub(r"[^a-z0-9]", "", text.lower()) == core or bool(
            re.search(r"(?<![A-Za-z0-9])" + r"\W*".join(toks) + r"(?![A-Za-z0-9])", text, re.IGNORECASE))
    if kind == "date":
        return any(g.parse_date(m.group(0)) == want for m in _DATES.finditer(text))
    if kind == "address":
        return same_address(text, str(want))
    if kind == "name":
        return compare_names(text, str(want))["kind"] in ("exact", "entity", "dba")
    return False


def where_printed(doc: DocContent, kind: str, want, role: str) -> dict | None:
    """Where a value is printed on the FNOL's form pages: {page, label, own, line, box, text}. `own` = the box is the
    role's own box (form.judge says ok). None when it is printed nowhere on a readable form page."""
    hits = []
    for p in doc.pages:
        try:
            f = formmod.read(doc, p.number)
        except Exception:  # noqa: BLE001  (an explanation aid must never break the checks)
            f = None
        if f is None or not f.is_form:
            continue
        for s in f.segs:
            if s.kind not in ("value", "inline"):
                continue
            text = _strip_label(s)
            if not _matches(kind, want, text):
                continue
            ctx = f.context(s)
            own = [t for k, t in ctx if k not in ("section", "stack")]
            label = s.label or (own[0] if own else next((t for _, t in ctx), None))
            hits.append({"page": p.number, "label": label, "own": formmod.judge(role, ctx).outcome == "ok",
                         "line": s.line, "box": s.box, "text": text})
    # a copy in the role's own box is no explanation for a difference; another box is
    return next((h for h in hits if not h["own"]), hits[0] if hits else None)


def unticked(doc: DocContent, peril: str) -> dict | None:
    """The FNOL's checkbox for a peril, when it is printed and not ticked ("[ ] FIRE" under KIND OF LOSS)."""
    from app.services.rules.initial import PERIL_WORDS
    pat = re.compile(PERIL_WORDS[peril], re.IGNORECASE)
    for p in doc.pages:
        try:
            f = formmod.read(doc, p.number)
        except Exception:  # noqa: BLE001
            f = None
        for s in (f.segs if f and f.is_form else []):
            if s.text.startswith("[ ]") and pat.search(s.text[3:]):
                return {"page": p.number, "label": s.text[3:].strip(), "line": s.line, "box": s.box}
    return None



def loss_address(db: Session, claim: Claim) -> str | None:
    """Where the loss happened, documents first: the FNOL's loss location (as read, or as a person corrected it), then
    the adjuster report's, then the claim record's address, which intake may have filled from a mailing box. For the
    rules that take a state, city or jurisdiction from the address (pricing region, labour tax, building codes)."""
    from app.services import facts, pricing
    from app.services.rules.initial import addr_key
    cid = getattr(claim, "id", None)
    for doc_type, name in (("fnol", "property_address"), ("adjuster_report", "loss_location")) if cid else ():
        v = (facts.fields(db, cid, doc_type).get(name) or {}).get("value")
        # a postal address only: a street number or a state ("Freehold Mall > Floor - 2 > DU-1 Corridor" is a spot
        # inside the building, not where the building is)
        if v and (addr_key(str(v))["number"] or pricing.state_of(str(v))):
            return str(v)
    return claim.property_address


def _ref(doc_id: str, hit: dict) -> dict:
    return {"document_id": doc_id, "page": hit["page"], "lines": [hit["line"]], "bbox": hit["box"]}


def compare(db: Session, claim: Claim, fn: dict) -> list[dict]:
    """One row per record field: {key, label, record, document, outcome, kind, reason, refs, where, title}.
    outcome: pass | flag | review | na. Empty when the claim has no FNOL reading."""
    from app.services.rules.initial import _fv, compare_names, same_address
    if not fn:
        return []
    doc_id = next((f.get("document_id") for f in fn.values() if f and f.get("document_id")), None)
    content = None

    def fnol_doc():
        nonlocal content
        if content is None:
            content = False
            d = db.get(Document, doc_id) if doc_id else None
            if d is not None:
                try:
                    from app.services.pipeline import content_for
                    content = content_for(db, d)
                except Exception:  # noqa: BLE001  (no readable file: the comparison stands without the box names)
                    content = False
        return content or None

    rows = []
    for key, label, attr, field, kind in FIELDS:
        rec = getattr(claim, attr, None)
        f = fn.get(field) or {}
        refs = list(f.get("refs") or [])
        row = {"key": key, "label": label, "kind": kind, "record": None if rec in (None, "") else _show(kind, rec),
               "document": None, "outcome": "na", "reason": None, "refs": refs, "where": None, "title": None}
        if kind == "peril":
            want = perils(f"{claim.loss_type or ''} {claim.cause_of_loss or ''}")
            have, said = fnol_perils(fn)
            row["document"] = said or None
            if not want or not have:
                row["reason"] = ("The claim record's type of loss is not one of the configured perils." if rec and not want else
                                 "No type of loss on the claim record." if not want else "The FNOL names no type of loss.")
            elif want & have:
                row["outcome"], row["reason"] = "pass", f"The claim record ({rec}) and the FNOL ({said[:80]}) name the same peril."
            else:
                miss = sorted(want)[0]
                box = unticked(fnol_doc(), miss) if fnol_doc() else None
                desc = _fv(fn, "loss_description")
                how = (f"its kind of loss reads “{said}”" + (f" and it describes “{_quote(desc)}”" if desc else "")
                       if said.lower() in PERIL_NAME else f"it describes “{_quote(said)}”")
                row["outcome"], row["title"] = "flag", "Type of loss differs: claim record vs FNOL"
                row["reason"] = (f"The claim record says {rec}; the FNOL reports a {' and '.join(PERIL_NAME[p] for p in sorted(have))} "
                                 f"loss: {how}." + (f" Its «{box['label']}» box is not ticked." if box else ""))
                if box:
                    row["where"] = {**box, "own": False}
                    row["refs"] = refs + [_ref(doc_id, box)]
            rows.append(row)
            continue
        val = _fv(fn, field)
        row["document"] = None if val in (None, "") else str(val)
        if rec in (None, "") or val in (None, ""):
            row["reason"] = f"No {label.lower()} on the " + ("claim record." if rec in (None, "") else "FNOL.")
            rows.append(row)
            continue
        want = rec if kind != "date" else (rec if isinstance(rec, date) else g.parse_date(rec))
        if kind == "date":
            same, soft = g.parse_date(val) == want, False
        elif kind == "name":
            k = compare_names(str(rec), str(val))["kind"]
            same, soft = k in ("exact", "entity", "dba"), k in ("alias", "similar")
        elif kind == "address":
            same, soft = same_address(str(rec), str(val)), False
        else:
            same, soft = g.same_value(rec, val, "id"), False
        if same:
            row["outcome"], row["reason"] = "pass", f"The claim record and the FNOL give the same {label.lower()}."
            rows.append(row)
            continue
        hit = where_printed(fnol_doc(), kind, want, field) if fnol_doc() else None
        shown = _show(kind, want)
        theirs = _show(kind, g.parse_date(val)) if kind == "date" and g.parse_date(val) else str(val)
        said = f"The claim record has “{shown}”; the FNOL gives “{theirs}” as the {label.lower()}."
        if hit and not hit["own"]:
            said += f" “{shown}” is printed on the FNOL in the «{hit['label']}» box, which is not where the {label.lower()} is printed."
            row["where"] = hit
            row["refs"] = refs + [_ref(doc_id, hit)]
        elif hit:
            said += f" “{shown}” is also printed in the FNOL's «{hit['label']}» box: check which one the FNOL means."
            row["where"] = hit
            row["refs"] = refs + [_ref(doc_id, hit)]
        else:
            said += f" “{shown}” is not printed on the FNOL."
        row["outcome"] = "review" if soft else "flag"
        row["title"] = (f"{label} matches the FNOL only through an alias or close spelling" if soft
                        else f"{label} differs: claim record vs FNOL")
        row["reason"] = said
        rows.append(row)
    return rows
