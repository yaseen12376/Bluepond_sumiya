"""Adjuster findings review (PRD 5.6, ADJ-01..07): FNOL vs adjuster comparison, damage inventory with photo
evidence, reserve review and evidence gaps. Deterministic and cited: every outcome carries the FNOL and adjuster
source refs it was computed from. Nothing here changes claim data or decides coverage."""
from __future__ import annotations

import re
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import AIOutput, Claim, Document
from app.services import facts
from app.services.rules.initial import CAUSE_WORDS
from app.vision import grounding as g

RESERVE_BAND_PCT = Decimal("10")  # RS-DEMO-1: reserve vs reported/estimated amount, flag outside +/-10 %
# Component vocabulary shared by the FNOL narrative, the adjuster inventory and photo labels (canonical term, pattern).
VOCAB = [
    ("drywall", r"drywall|sheet ?rock|gypsum|plaster ?board|\bwalls?\b"),
    ("ceiling", r"ceiling"),
    ("flooring", r"floor|\blvp\b|vinyl plank|laminate|carpet|hardwood"),
    ("baseboard", r"baseboard|skirting|base trim"),
    ("shelving", r"shel(?:f|v)|gondola|\bracks?\b"),
    ("counter", r"counter|cabinet"),
    ("terminal", r"\bpos\b|terminal|register|computer|electronic"),
    ("inventory", r"inventory|\bstock\b|merchandise|cartons|goods"),
    ("insulation", r"insulation"),
    ("door", r"\bdoors?\b"),
    ("window", r"window"),
    ("roof", r"roof"),
    ("furniture", r"furniture|\bdesks?\b|chairs?"),
    ("equipment", r"equipment|appliance|machine"),
    # photo-v5 parts (26 Nov 2026): an appliance still counts as equipment, so photo-v3's "equipment" keeps matching
    ("appliance", r"appliance|refrigerator|fridge|freezer|washer|dryer|dishwasher|oven|stove|microwave"),
    ("elevator", r"elevator|\blifts?\b"),
]
SUDDEN = r"burst|sudden|ruptur|broke|fail|accidental|discharge"
GRADUAL = r"long[- ]term|continuous|repeated|seep|gradual|wear and tear|deteriorat"
PRE_EXISTING = r"pre-?existing|\bprior\b|\bold\b|unrelated"
NOT_INSPECTED = r"not (?:been )?inspected|not accessible|could not (?:be )?(?:inspect|access)|not visible"
STOP = {"with", "from", "into", "this", "that", "were", "have", "about", "approx", "lower", "upper", "area", "room"}
OUTCOME_LABEL = {"match": "Matches", "expanded": "Expanded", "missing": "Missing item", "contradiction": "Contradiction",
                 "unclear": "Needs review", "unavailable": "Not available"}


def terms(text: str | None) -> set[str]:
    t = (text or "").lower().replace("_", " ")
    return {name for name, pat in VOCAB if re.search(pat, t)}


def _tokens(text: str | None) -> set[str]:
    return {w for w in re.findall(r"[a-z]{4,}", (text or "").lower()) if w not in STOP}


def _cats(text: str | None) -> set[str]:
    return {k for k, pat in CAUSE_WORDS.items() if re.search(pat, text or "", re.I)}


def _gradual_only(text: str | None) -> bool:
    return bool(re.search(GRADUAL, text or "", re.I)) and not re.search(SUDDEN, text or "", re.I)


def short(text: str | None, n: int = 90) -> str:
    """First sentence, cut at a word boundary."""
    t = re.split(r"(?<=[.;])\s", (text or "").strip(), maxsplit=1)[0].rstrip(".;")
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "…"


def _side(f: dict | None) -> dict:
    return {"text": (f or {}).get("value"), "refs": (f or {}).get("refs") or []}


def _row(r: dict) -> dict:
    c = {k: (v or {}).get("value") if isinstance(v, dict) else v for k, v in (r.get("cells") or {}).items()}
    return {**r, "values": c}


# ---------------------------------------------------------------- comparison (ADJ-04, AC-032)
def compare_cause(fnol: dict | None, adj: dict | None) -> dict:
    a, b = (fnol or {}).get("value"), (adj or {}).get("value")
    base = {"key": "cause", "label": "Cause of loss", "fnol": _side(fnol), "adjuster": _side(adj), "details": []}
    if not a or not b:
        return {**base, "outcome": "unavailable", "summary": "Cause not stated in " + ("the FNOL" if not a else "the adjuster report") + "."}
    ca, cb = _cats(a), _cats(b)
    if ca and cb and not (ca & cb):
        return {**base, "outcome": "contradiction",
                "summary": f"FNOL reports a {'/'.join(sorted(ca))} loss; the adjuster describes {'/'.join(sorted(cb))}."}
    if re.search(SUDDEN, a, re.I) and _gradual_only(b):
        return {**base, "outcome": "contradiction",
                "summary": "FNOL describes a sudden event; the adjuster describes gradual or repeated leakage."}
    if ca & cb:
        confirmed = " The adjuster states it is confirmed." if re.search(r"confirm", b, re.I) else ""
        return {**base, "outcome": "match", "summary": f"Both describe a {'/'.join(sorted(ca & cb))} loss.{confirmed}"}
    return {**base, "outcome": "unclear", "summary": "The causes could not be compared automatically; reviewer to compare."}


def compare_scope(fnol_desc: dict | None, items: list[dict], scope_field: dict | None = None) -> dict:
    """Items the adjuster lists that the FNOL never mentions are additions (expanded scope); components the FNOL
    mentions that no inventory item covers are omissions (missing item)."""
    base = {"key": "scope", "label": "Damage scope", "fnol": _side(fnol_desc),
            "adjuster": {"text": (scope_field or {}).get("value") or f"{len(items)} damage item(s) in the inventory",
                         "refs": ((scope_field or {}).get("refs") or []) + [r for i in items for r in i.get("refs", [])][:6]}}
    text = (fnol_desc or {}).get("value")
    if not text or not items:
        return {**base, "details": [], "outcome": "unavailable",
                "summary": "No FNOL description." if not text else "No damage inventory extracted from the adjuster report."}
    fnol_terms, fnol_tokens, covered, details = terms(text), _tokens(text), set(), []
    for it in items:
        comp = it["values"].get("component") or ""
        covered |= terms(comp)
        for part in re.split(r"\band\b|,|/|&|\+", re.sub(r"\(.*?\)", " ", comp)):
            if not part.strip():
                continue
            pt = terms(part)
            known = bool(pt & fnol_terms) if pt else bool(_tokens(part) & fnol_tokens)
            if not known:
                details.append({"kind": "added", "item": it["values"].get("id"), "text": part.strip(), "refs": it.get("refs", [])})
    for t in sorted(fnol_terms - covered):
        details.append({"kind": "missing", "item": None, "text": t, "refs": (fnol_desc or {}).get("refs") or []})
    added = [d for d in details if d["kind"] == "added"]
    missing = [d for d in details if d["kind"] == "missing"]
    if missing:
        outcome = "missing"
    elif added:
        outcome = "expanded"
    else:
        outcome = "match"
    bits = []
    if added:
        bits.append("adjuster adds " + ", ".join(f"{d['text']} ({d['item']})" if d["item"] else d["text"] for d in added))
    if missing:
        bits.append("FNOL mentions " + ", ".join(d["text"] for d in missing) + " with no matching inventory item")
    joined = "; ".join(bits) + "."
    summary = joined[0].upper() + joined[1:] if bits else "Every inventory item matches a component named in the FNOL."
    return {**base, "details": details, "outcome": outcome, "summary": summary}


def compare_location(fnol: dict | None, adj: dict | None) -> dict:
    a, b = (fnol or {}).get("value"), (adj or {}).get("value")
    base = {"key": "location", "label": "Property location", "fnol": _side(fnol), "adjuster": _side(adj), "details": []}
    if not a or not b:
        return {**base, "outcome": "unavailable", "summary": "Address not available in " + ("the FNOL." if not a else "the adjuster report.")}
    same = g.same_value(a, b, "text")
    return {**base, "outcome": "match" if same else "contradiction",
            "summary": "Same property address." if same else "The adjuster report names a different address."}


def compare_circumstances(fnol: dict | None, adj: dict | None) -> dict:
    a, b = g.parse_date((fnol or {}).get("value")), g.parse_date((adj or {}).get("value"))
    base = {"key": "circumstances", "label": "Date of loss", "fnol": _side(fnol), "adjuster": _side(adj), "details": []}
    if not a or not b:
        return {**base, "outcome": "unavailable", "summary": "Date of loss not available on both documents."}
    if a == b:
        return {**base, "outcome": "match", "summary": f"Both give {a.isoformat()}."}
    return {**base, "outcome": "contradiction", "summary": f"FNOL gives {a.isoformat()}; the adjuster report gives {b.isoformat()}."}


# ---------------------------------------------------------------- reserve (ADJ-05, AC-033)
def variance(amount: Decimal, other: Decimal) -> dict:
    diff = amount - other
    pct = (diff / other * 100).quantize(Decimal("0.1")) if other else None
    return {"variance": f"{diff:.2f}", "variance_pct": None if pct is None else f"{pct}",
            "within": pct is not None and abs(pct) <= RESERVE_BAND_PCT}


def reserve_review(adj: dict, fnol: dict, est: tuple[Document, dict] | None, currency: str) -> dict:
    f = adj.get("recommended_reserve")
    amount = g.to_decimal((f or {}).get("value"))
    out = {"amount": None if amount is None else f"{amount:.2f}", "currency": currency, "refs": (f or {}).get("refs") or [],
           "expense": (adj.get("expense_reserve") or {}).get("value"), "expense_refs": (adj.get("expense_reserve") or {}).get("refs") or [],
           "date": (adj.get("inspection_date") or {}).get("value"), "basis": "Adjuster's recommended indemnity reserve",
           "band_pct": f"{RESERVE_BAND_PCT}", "rule_version": settings.ruleset, "comparisons": [],
           "note": "A reserve is an estimate of exposure. It is not an approved settlement amount."}
    if amount is None:
        return out
    rep = fnol.get("reported_amount")
    rv = g.to_decimal((rep or {}).get("value"))
    if rv:
        out["comparisons"].append({"label": "Insured's reported amount (FNOL)", "amount": f"{rv:.2f}", "refs": rep.get("refs") or [],
                                   **variance(amount, rv)})
    if est:
        doc, flds = est
        rcv = flds.get("rcv")
        ev = g.to_decimal((rcv or {}).get("value"))
        if ev:
            ver = (flds.get("version") or {}).get("value")
            out["comparisons"].append({"label": f"Estimate RCV ({doc.filename}{', v' + str(ver) if ver else ''})", "amount": f"{ev:.2f}",
                                       "refs": rcv.get("refs") or [], **variance(amount, ev)})
    return out


def latest_estimate(db: Session, claim_id: str) -> tuple[Document, dict] | None:
    best = None
    for d in facts.docs_of(db, claim_id, "estimate"):
        flds = doc_fields(db, d)
        ver = g.to_decimal((flds.get("version") or {}).get("value")) or Decimal(0)
        if best is None or (ver, d.uploaded_at) > best[0]:
            best = ((ver, d.uploaded_at), d, flds)
    return (best[1], best[2]) if best else None


doc_fields = facts.doc_fields


# ---------------------------------------------------------------- inventory, photos and gaps (ADJ-02/03/06, AC-034)
def photo_observations(db: Session, claim_id: str) -> list[dict]:
    """The boxes the photo analysis kept (services/photos.kept): none from a photo a reviewer rejected ("No damage
    here"), photo-v5's unsure boxes only once a reviewer accepted the photo, never a box a reviewer dismissed."""
    from app.services import photos

    docs = {d.id: d for d in db.scalars(select(Document).where(Document.claim_id == claim_id, Document.kind == "image"))}
    out = []
    outs = db.scalars(select(AIOutput).where(AIOutput.claim_id == claim_id, AIOutput.output_type == "image_observation",
                                             AIOutput.review_status != "superseded")).all()
    for o, i, ob in photos.kept_outputs(db, outs):
        d = docs.get(o.document_id)
        if d:
            labels = [ob.get("damage_type") or ""] + [a.get("damage_type") or "" for a in ob.get("also") or []]
            out.append({"document_id": d.id, "filename": d.filename, "thumb": f"/files/documents/{d.id}/thumb/1",
                        "observation": i, "component": ob.get("component"), "damage_type": ob.get("damage_type"),
                        "labels": labels, "severity": ob.get("severity"), "bbox": ob.get("bbox"),
                        "confidence": ob.get("confidence"), "output_id": o.id, "review_status": o.review_status})
    return out


def is_pre_existing(values: dict, pre_text: str | None) -> bool:
    own = " ".join(str(values.get(k) or "") for k in ("component", "location", "damage_type"))
    if re.search(PRE_EXISTING, own, re.I):
        return True
    if not pre_text or re.fullmatch(r"\s*(none|n/?a|-)?\s*", pre_text, re.I):
        return False
    comp_hit = bool(terms(values.get("component")) & terms(pre_text)) or bool(_tokens(values.get("component")) & _tokens(pre_text))
    return comp_hit and bool(_tokens(values.get("location")) & _tokens(pre_text))


def photo_ids(values: dict) -> list[str]:
    return re.findall(r"[A-Z]{1,3}-?\d{1,3}", str(values.get("photo_refs") or "").upper())


_PHOTO_PREFIX = {"", "P", "PH", "PIC", "IMG"}  # "P-01", "PH 1", "Photo 1", "Pic 1" and "IMG 1" all name photo 1
_REF = re.compile(r"\b([A-Z]{1,3})-?(\d{1,3})\b")
_CAPTION_REF = re.compile(r"\b(?:PHOTO(?:GRAPH)?|PIC(?:TURE)?|IMAGE|IMG)\s*(?:NO\.?\s*|#\s*)?[-:]?\s*([A-Z]{0,3})-?(\d{1,3})\b")


def photo_key(letters: str, digits: str) -> str:
    """One spelling for a photo reference: P-01, P1, PH-1 and "Photo 1" are all P1; other prefixes keep theirs."""
    letters = letters.upper()
    return f"{'P' if letters in _PHOTO_PREFIX else letters}{int(digits)}"


def held_photo_keys(db: Session, claim_id: str) -> set[str]:
    """The photo references the claim's photos carry: a reference in the file name of an uploaded photo, or the
    "Photo N" / "P-01" label printed with a photo in a file (intake.file_figures keeps the caption)."""
    out: set[str] = set()
    for d in db.scalars(select(Document).where(Document.claim_id == claim_id, Document.kind == "image")):
        s = d.source or {}
        if s.get("channel") == "figure":
            out |= {photo_key(a, n) for a, n in _CAPTION_REF.findall(str(s.get("caption") or "").upper())}
        else:
            out |= {photo_key(a, n) for a, n in _REF.findall(re.sub(r"[_.]", " ", (d.filename or "").upper()))}
    return out


def item_rows(rows: list[dict]) -> list[dict]:
    """Extracted table rows -> inventory items. Stored machine values stay exactly as extracted; this only decides how rows
    are presented.
    - A row with no cell read at all is skipped.
    - An id-less row of one or two short cells right after an item is a wrapped cell from the line above (a PDF table that
      breaks "Sales floor - east wall" over two lines). It is shown on that item as `continuation`, not as an item.
    - Every other row is an item with a unique decision subject: `item:<id>`, or `row:<output id>` when no id was read."""
    out, seen = [], set()
    for it in rows:
        filled = {k: x for k, x in it["values"].items() if x not in (None, "")}
        if not filled:
            continue
        if not filled.get("id") and out and len(filled) <= 2 and all(len(str(x)) <= 40 for x in filled.values()):
            out[-1].setdefault("continuation", []).append(
                {"text": " ".join(str(x) for x in filled.values()), "columns": list(filled), "output_id": it.get("output_id"),
                 "refs": it.get("refs") or []})
            continue
        subject = f"item:{filled['id']}" if filled.get("id") else f"row:{it.get('output_id') or it.get('row')}"
        if subject in seen:
            subject = f"row:{it.get('output_id') or it.get('row')}"
        seen.add(subject)
        out.append({**it, "subject": subject, "continuation": []})
    return out


def item_label(i: dict) -> str:
    v = i["values"]
    return str(v.get("id") or v.get("component") or f"Row {i.get('row')}")


def build(db: Session, claim: Claim) -> dict:
    fn, adj = facts.fields(db, claim.id, "fnol"), facts.fields(db, claim.id, "adjuster_report")
    items = item_rows([_row(r) for r in facts.rows(db, claim.id, "adjuster_report", "damage_items")])
    obs = photo_observations(db, claim.id)
    pre_text = (adj.get("pre_existing") or {}).get("value")
    filenames = [d.filename.upper() for d in db.scalars(select(Document).where(Document.claim_id == claim.id, Document.kind == "image"))]
    held = held_photo_keys(db, claim.id)
    inventory = []
    for it in items:
        v = it["values"]
        it_terms = terms(v.get("component"))
        sugg = sorted((o for o in obs if it_terms & (terms(o["component"]) | {t for lab in o["labels"] for t in terms(lab)})),
                      key=lambda o: -(o["confidence"] or 0))
        seen, picks = set(), []
        for o in sugg:  # at most one observation per photo, three photos per item
            if o["document_id"] not in seen and len(picks) < 3:
                seen.add(o["document_id"])
                picks.append(o)
        refs = photo_ids(v)
        inventory.append({**it, "item_id": v.get("id"), "photo_ids": refs,
                          "photo_ids_in_file": [p for p in refs if any(p in fn_ for fn_ in filenames)
                                                or any(photo_key(a, n) in held for a, n in _REF.findall(p))],
                          "pre_existing": is_pre_existing(v, pre_text), "suggested_photos": picks})
    comparison = [compare_cause(fn.get("cause_of_loss"), adj.get("cause_of_loss")),
                  compare_scope(fn.get("loss_description"), items, adj.get("damage_scope")),
                  compare_location(fn.get("property_address"), adj.get("loss_location")),
                  compare_circumstances(fn.get("date_of_loss"), adj.get("date_of_loss"))]
    for c in comparison:
        c["outcome_label"] = OUTCOME_LABEL[c["outcome"]]
    gaps = []
    unlinked = sorted({p for i in inventory for p in i["photo_ids"] if p not in i["photo_ids_in_file"]})
    if unlinked:
        cited_by = [i for i in inventory if set(i["photo_ids"]) & set(unlinked)]
        gaps.append({"code": "photo_refs_missing", "severity": "medium", "title": "Adjuster photos not in the claim file",
                     "detail": f"The inventory cites {', '.join(unlinked)} ({len(cited_by)} item(s)); no uploaded photo carries these "
                               "references. Request the adjuster's photo set, or link uploaded photos to items.",
                     "refs": [r for i in cited_by for r in i.get("refs", [])][:8]})
    no_photo = [i for i in inventory if not i["photo_ids"] and not i["suggested_photos"]]
    if no_photo:
        gaps.append({"code": "items_without_photos", "severity": "medium", "title": "Damage items without photo evidence",
                     "detail": ", ".join(item_label(i) for i in no_photo)
                               + (" cites" if len(no_photo) == 1 else " cite") + " no photo and match" + ("es" if len(no_photo) == 1 else "")
                               + " no uploaded photo.",
                     "refs": [r for i in no_photo for r in i.get("refs", [])][:8]})
    fi = adj.get("further_investigation")
    if fi and fi.get("value") and not re.fullmatch(r"\s*(none|n/?a|-)\s*", fi["value"], re.I):
        gaps.append({"code": "further_investigation", "severity": "medium", "title": "Further investigation recommended",
                     "detail": fi["value"], "refs": fi.get("refs") or []})
    asm = adj.get("assumptions")
    if asm and re.search(NOT_INSPECTED, asm.get("value") or "", re.I):
        gaps.append({"code": "not_inspected", "severity": "low", "title": "Areas not inspected",
                     "detail": asm["value"], "refs": asm.get("refs") or []})
    report = next(iter(facts.docs_of(db, claim.id, "adjuster_report")), None)
    return {"fields": adj, "inventory": inventory, "comparison": comparison, "gaps": gaps, "report": report,
            "reserve": reserve_review(adj, fn, latest_estimate(db, claim.id), claim.currency or "USD"),
            "photos": list({o["document_id"]: {k: o[k] for k in ("document_id", "filename", "thumb")} for o in obs}.values()),
            "rule_version": settings.ruleset}


def run(db: Session, claim_id: str, sink) -> None:
    claim = db.get(Claim, claim_id)
    if not facts.docs_of(db, claim_id, "adjuster_report"):
        return
    b = build(db, claim)
    for c in b["comparison"]:
        refs = c["fnol"]["refs"] + c["adjuster"]["refs"]
        if c["outcome"] == "contradiction":
            sink.add("adjuster", f"ADJ.contradiction.{c['key']}", f"FNOL vs adjuster: {c['label'].lower()} contradicts",
                     severity="high", category="comparison", detail=c["summary"], refs=refs, key=c["key"])
        elif c["outcome"] in ("expanded", "missing"):
            sink.add("adjuster", f"ADJ.scope_{c['outcome']}", "Damage scope expanded beyond the FNOL" if c["outcome"] == "expanded"
                     else "FNOL damage missing from the adjuster inventory", severity="medium", category="comparison",
                     detail=c["summary"], refs=refs, data={"details": c["details"]})
    for i in b["inventory"]:
        if i["pre_existing"]:
            v = i["values"]
            pre = b["fields"].get("pre_existing") or {}
            sink.add("adjuster", "ADJ.pre_existing", f"Pre-existing damage noted: {v.get('id')} {v.get('component')}",
                     severity="medium", category="scope", key=str(v.get("id")),
                     detail=(pre.get("value") or "The adjuster marks this item as pre-existing.")
                     + " Flagged for review; it is not excluded automatically.", refs=(i.get("refs") or []) + (pre.get("refs") or []))
    for gp in b["gaps"]:
        sink.add("adjuster", f"ADJ.gap.{gp['code']}", gp["title"], severity=gp["severity"], category="evidence",
                 detail=gp["detail"], refs=gp["refs"])
    r = b["reserve"]
    for c in r["comparisons"]:
        if not c["within"]:
            sink.add("adjuster", "ADJ.reserve_variance", f"Reserve differs from {c['label']} by {c['variance_pct']} %",
                     severity="medium", category="reserve", key=c["label"], amount=Decimal(c["variance"]),
                     detail=f"Recommended reserve {r['amount']} vs {c['amount']}; band is +/-{r['band_pct']} % ({r['rule_version']}).",
                     refs=r["refs"] + c["refs"])
