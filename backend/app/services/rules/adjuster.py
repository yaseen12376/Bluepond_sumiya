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
from app.services import disc, facts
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
    if settings.ctx_compare and not same:  # ctx-compare-v1: one address written two ways ("Dr." / "Drive", no ZIP)
        from app.services.rules.initial import same_address
        same = same_address(a, b)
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


def inventory_subjects(db: Session, claim_id: str) -> list[str]:
    """The decision subject of each inventory item, as `build` lists them, without the photo matching: what
    workflow.stage_counts counts for the adjuster stage (calm review, 2 Dec 2026)."""
    return [it["subject"] for it in item_rows([_row(r) for r in facts.rows(db, claim_id, "adjuster_report", "damage_items")])]


def build(db: Session, claim: Claim) -> dict:
    fn, adj = facts.fields(db, claim.id, "fnol"), facts.fields(db, claim.id, "adjuster_report")
    items = item_rows([_row(r) for r in facts.rows(db, claim.id, "adjuster_report", "damage_items")])
    obs = photo_observations(db, claim.id)
    pre_text = (adj.get("pre_existing") or {}).get("value")
    filenames = [d.filename.upper() for d in db.scalars(select(Document).where(Document.claim_id == claim.id, Document.kind == "image"))]
    held = held_photo_keys(db, claim.id)
    inventory = []
    # each observation's terms, read once rather than once per item (76 items x 30 observations on CLM-90009)
    obs_terms = [terms(o["component"]) | {t for lab in o["labels"] for t in terms(lab)} for o in obs]
    for it in items:
        v = it["values"]
        it_terms = terms(v.get("component"))
        sugg = sorted((o for o, ot in zip(obs, obs_terms) if it_terms & ot), key=lambda o: -(o["confidence"] or 0))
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


def _run_core(db: Session, claim_id: str, sink, multi: bool = False) -> None:
    claim = db.get(Claim, claim_id)
    if not facts.docs_of(db, claim_id, "adjuster_report"):
        return
    b = build(db, claim)
    for c in b["comparison"]:
        if multi and c["key"] in ("cause", "scope", "location", "circumstances"):
            continue  # with several reports each one is compared on its own (analyse_reports), so a finding names its report
        refs = c["fnol"]["refs"] + c["adjuster"]["refs"]
        # disc-v1: both sides for the Supporting page's discrepancies (services/disc.py)
        both = disc.payload("text_text", c["label"], disc.side("FNOL", text=c["fnol"]["text"], refs=c["fnol"]["refs"]),
                            disc.side("Adjuster report", text=c["adjuster"]["text"], refs=c["adjuster"]["refs"]), c["summary"])
        if c["outcome"] == "contradiction":
            sink.add("adjuster", f"ADJ.contradiction.{c['key']}", f"FNOL vs adjuster: {c['label'].lower()} contradicts",
                     severity="high", category="comparison", detail=c["summary"], refs=refs, key=c["key"], data=both)
        elif c["outcome"] in ("expanded", "missing"):
            sink.add("adjuster", f"ADJ.scope_{c['outcome']}", "Damage scope expanded beyond the FNOL" if c["outcome"] == "expanded"
                     else "FNOL damage missing from the adjuster inventory", severity="medium", category="comparison",
                     detail=c["summary"], refs=refs, data={"details": c["details"], **both})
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


# ======================================================================================================================
# PRD v2.1 §9 (several adjuster reports) and §10.2-10.3 (photo scope prompts). Pure helpers take field dicts
# ({name: {"value", "refs"}}, as facts.fields / facts.doc_fields return them) so they can be tested without a database.
# ======================================================================================================================
GENERIC = {"report", "reports", "assigned", "engineering", "engineer", "services", "service", "group", "company", "restoration",
           "associates", "limited", "llc", "inc", "corp", "construction", "consulting", "consultants", "dated",
           "preliminary", "interim", "final", "supplemental", "adjuster", "adjusting", "from", "with", "that", "this",
           "invoice", "structural", "claim", "the", "and", "for", "pending", "awaited", "awaiting"}
ROLE_WORDS = r"engineer|plumber|hygienist|surveyor|architect|contractor|specialist|consultant|inspector|appraiser|" \
             r"restoration|mitigation|adjuster|investigator|electrician|roofer|technician|expert|forensic"
NONE_TEXT = re.compile(r"\s*(none|n/?a|nil|-|not applicable|no reports?)\.?\s*", re.I)
BAND = RESERVE_BAND_PCT


def _ntokens(text: str | None) -> set[str]:
    """Distinguishing words (names, firms) of a text: 4+ letters, not a generic report/firm word."""
    return {w for w in re.findall(r"[a-z]{4,}", (text or "").lower()) if w not in GENERIC}


def _norm(text: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _int(f: dict | str | None) -> int | None:
    v = f.get("value") if isinstance(f, dict) else f
    m = re.search(r"\d+", str(v or ""))
    return int(m.group()) if m else None


def _pct(f: dict | None) -> Decimal | None:
    v = (f or {}).get("value")
    if v in (None, ""):
        return None
    d = g.to_decimal(v)
    return d if d is not None and Decimal(0) <= d <= Decimal(100) else None


def _money(f: dict | None) -> Decimal | None:
    return g.to_decimal((f or {}).get("value")) if f else None


def _fmt_pct(d: Decimal | None) -> str:
    return "—" if d is None else f"{d.normalize():f}%"


def _moved(d: Decimal) -> str:
    """A signed amount as printed: "+$16,500.00", "-$250.00"."""
    return f"{'-' if d < 0 else '+'}${abs(d):,.2f}"


def _fee_gap(v: Decimal | None) -> str:
    """The expert-fee card's one line (the variance is the invoice minus the stated fee): "The invoice is $500.00 more
    than the fee the report states"."""
    if not v:
        return "The invoice differs from the fee the report states"
    return f"The invoice is ${abs(v):,.2f} {'more' if v > 0 else 'less'} than the fee the report states"


def _sentence(parts: list[str], head: str) -> str:
    """"Newly named: Dana Whitfield, P.E." (a name that ends in a full stop gets no second one)."""
    s = head + ", ".join(parts)
    return s if s.endswith(".") else s + "."


def _refs(*fs: dict | None) -> list:
    return [r for f in fs for r in ((f or {}).get("refs") or [])]


def _split_list(text: str | None) -> list[str]:
    if not text or NONE_TEXT.fullmatch(text):
        return []
    items = [re.sub(r"(?<![A-Z]\.[A-Z])\.$", "", p.strip()).strip() for p in re.split(r";|\n", text)]
    return [p for p in items if p and not NONE_TEXT.fullmatch(p)]


# ---------------------------------------------------------------- report set
def report_label(seq: int | None, number: str | None = None) -> str:
    return f"Report {seq}" if seq else (number or "Report")


def report_docs(db: Session, claim_id: str) -> list[dict]:
    """The claim's adjuster reports in sequence order: {doc, fields, seq, key, label, number, date}. A report with no stated
    sequence takes it from its number ("AR-2"), else its position by upload."""
    out = []
    for d in facts.docs_of(db, claim_id, "adjuster_report"):
        f = facts.doc_fields(db, d)
        seq = _int(f.get("report_sequence"))
        if seq is None:
            m = re.search(r"(\d+)\s*$", str((f.get("report_number") or {}).get("value") or ""))
            seq = int(m.group(1)) if m else None
        out.append({"doc": d, "fields": f, "seq": seq})
    out.sort(key=lambda r: (r["seq"] is None, r["seq"] or 0, r["doc"].uploaded_at))
    used: set[int] = set()
    for i, r in enumerate(out):
        if r["seq"] is None or r["seq"] in used:
            r["seq"] = max(used | {0}) + 1
        used.add(r["seq"])
        r["key"] = f"r{r['seq']}"
        r["number"] = (r["fields"].get("report_number") or {}).get("value")
        r["date"] = (r["fields"].get("report_date") or {}).get("value") or (r["fields"].get("inspection_date") or {}).get("value")
        r["label"] = report_label(r["seq"], r["number"])
    return out


# ---------------------------------------------------------------- FNOL vs one report
def compare_participation(ref: dict | None, ref_name: str, adj: dict | None) -> dict:
    a, b = _pct(ref), _pct(adj)
    base = {"key": "participation", "label": "Participation", "fnol": {**_side(ref), "name": ref_name}, "adjuster": _side(adj), "details": []}
    if b is None:
        return {**base, "outcome": "unavailable", "summary": "Participation is not stated in the report."}
    if a is None:
        return {**base, "outcome": "unavailable", "summary": "No participation percentage on the policy or FNOL to compare with."}
    if a == b:
        return {**base, "outcome": "match", "summary": f"Both give {_fmt_pct(a)}."}
    return {**base, "outcome": "contradiction", "summary": f"The {ref_name} gives {_fmt_pct(a)}; the report gives {_fmt_pct(b)}."}


def compare_report(fnol: dict, policy: dict, rep: dict, items: list[dict]) -> list[dict]:
    """FNOL (and policy schedule for participation) against one report: cause, date of loss, participation, location, scope."""
    ref = (fnol.get("participation_pct") if _pct(fnol.get("participation_pct")) is not None else policy.get("participation_pct"))
    ref_name = "FNOL" if ref is fnol.get("participation_pct") and ref else "policy schedule"
    rows = [compare_cause(fnol.get("cause_of_loss"), rep.get("cause_of_loss")),
            compare_circumstances(fnol.get("date_of_loss"), rep.get("date_of_loss")),
            compare_participation(ref, ref_name, rep.get("participation_pct")),
            compare_location(fnol.get("property_address"), rep.get("loss_location")),
            compare_scope(fnol.get("loss_description"), items, rep.get("damage_scope"))]
    for r in rows:
        r["outcome_label"] = OUTCOME_LABEL[r["outcome"]]
        r["wording_differs"] = bool(r["fnol"].get("text") and r["adjuster"].get("text")
                                    and _norm(r["fnol"]["text"]) != _norm(r["adjuster"]["text"]))
    return rows


# ---------------------------------------------------------------- progression (Report N -> N+1)
def _changed(a: str | None, b: str | None) -> bool:
    return _norm(a) != _norm(b)


def progression(prev: dict, cur: dict) -> list[dict]:
    """What changed from one report's fields to the next report's: cause, date of loss, participation, Estimate of Loss,
    reserves, scope, recommendations, investigation, experts and referenced reports. `material` = a change a reviewer must
    look at (a different cause, a sudden event turned gradual, another date or share, an Estimate of Loss moved past the band)."""
    def side(f):
        return {"text": (f or {}).get("value"), "refs": (f or {}).get("refs") or []}

    def row(key, label, kind, a, b, material=False, summary=None):
        ch = _changed(side(a)["text"], side(b)["text"]) if kind == "text" else side(a)["text"] != side(b)["text"]
        return {"key": key, "label": label, "before": side(a), "after": side(b), "changed": bool(ch),
                "material": bool(ch and material), "summary": summary if ch else "Unchanged."}

    rows = []
    a, b = prev.get("cause_of_loss"), cur.get("cause_of_loss")
    ta, tb = (a or {}).get("value"), (b or {}).get("value")
    mat = bool(ta and tb and _changed(ta, tb) and ((_cats(ta) and _cats(tb) and not _cats(ta) & _cats(tb))
                                                    or (re.search(SUDDEN, ta, re.I) and _gradual_only(tb))
                                                    or (_gradual_only(ta) and re.search(SUDDEN, tb, re.I) and not _gradual_only(tb))))
    rows.append(row("cause", "Cause of loss", "text", a, b, mat,
                    "The stated cause moved from a sudden event to gradual or repeated leakage." if mat and re.search(SUDDEN, ta or "", re.I)
                    else "The stated cause changed." if mat else "The cause wording changed; the category is the same."))
    a, b = prev.get("date_of_loss"), cur.get("date_of_loss")
    da, db_ = g.parse_date((a or {}).get("value")), g.parse_date((b or {}).get("value"))
    rows.append(row("date_of_loss", "Date of loss", "text", a, b, True,
                    f"Date of loss moved from {da} to {db_}." if da and db_ else "Date of loss changed."))
    a, b = prev.get("participation_pct"), cur.get("participation_pct")
    rows.append(row("participation", "Participation", "text", a, b, True,
                    f"Participation moved from {_fmt_pct(_pct(a))} to {_fmt_pct(_pct(b))}."))
    a, b = prev.get("estimate_of_loss"), cur.get("estimate_of_loss")
    xa, xb = _money(a), _money(b)
    pct = ((xb - xa) / xa * 100).quantize(Decimal("0.1")) if xa and xb is not None else None
    ch = xa != xb if xa is not None and xb is not None else _changed((a or {}).get("value"), (b or {}).get("value"))
    r = {"key": "estimate_of_loss", "label": "Estimate of Loss", "before": side(a), "after": side(b), "changed": bool(ch),
         "material": bool(ch and pct is not None and abs(pct) > BAND), "delta": None if xa is None or xb is None else f"{xb - xa:.2f}",
         "delta_pct": None if pct is None else f"{pct}",
         "summary": "Unchanged." if not ch else (f"Estimate of Loss moved by {_moved(xb - xa)}" + (f" ({pct:+}%)." if pct is not None else "."))
         if xa is not None and xb is not None else "Estimate of Loss changed."}
    rows.append(r)
    for key, label in (("recommended_reserve", "Recommended reserve"), ("expense_reserve", "Expense reserve")):
        a, b = prev.get(key), cur.get(key)
        xa, xb = _money(a), _money(b)
        ch = xa != xb if xa is not None and xb is not None else _changed((a or {}).get("value"), (b or {}).get("value"))
        rows.append({"key": key, "label": label, "before": side(a), "after": side(b), "changed": bool(ch), "material": False,
                     "summary": f"Moved by {_moved(xb - xa)}." if ch and xa is not None and xb is not None else "Changed." if ch else "Unchanged."})
    a, b = prev.get("damage_scope"), cur.get("damage_scope")
    added = sorted(terms((b or {}).get("value")) - terms((a or {}).get("value")))
    rows.append(row("damage_scope", "Damage scope", "text", a, b, bool(added),
                    ("Scope now also names " + ", ".join(added) + ".") if added else "The scope wording changed."))
    for key, label in (("recommended_scope", "Recommended repair scope"), ("further_investigation", "Further investigation")):
        rows.append(row(key, label, "text", prev.get(key), cur.get(key), False, "The wording changed."))
    ea = {_norm(e["name"]) for e in parse_experts((prev.get("experts") or {}).get("value"))}
    eb = {_norm(e["name"]): e["name"] for e in parse_experts((cur.get("experts") or {}).get("value"))}
    new = sorted(eb[k] for k in eb if k not in ea)
    gone = sorted(k for k in ea if k not in eb)
    rows.append({"key": "experts", "label": "Experts", "before": side(prev.get("experts")), "after": side(cur.get("experts")),
                 "changed": bool(new or gone), "material": bool(new),
                 "summary": _sentence(new, "Newly named: ") if new else "An expert is no longer listed." if gone else "Unchanged."})
    rows.append(row("referenced_reports", "Referenced reports", "text", prev.get("referenced_reports"), cur.get("referenced_reports"),
                    False, "The list of referenced reports changed."))
    return rows


# ---------------------------------------------------------------- experts and fees (§9.4)
CREDENTIAL = r"p\.?\s?e\.?|ph\.?\s?d\.?|cih|cmr|ciec|aia|s\.?e\.?"
FIRM = r"\b(llc|inc|ltd|llp|pllc|corp|co|company|group|associates|partners)\b\.?"


def parse_experts(text: str | None) -> list[dict]:
    """"Dana Whitfield, P.E. (Structural engineer) - fee $3,850.00; DryRight Restoration, mitigation, $9,500" ->
    [{name, role, fee, fee_text, raw}]. The raw text is always kept; fee is a Decimal string or None."""
    out = []
    for raw in _split_list(text):
        fee_m = re.search(r"\$\s?([\d,]+(?:\.\d{1,2})?)|(?:fee|invoice|billed|charge)\w*\s*(?:of|:|-|is)?\s*([\d,]{3,}(?:\.\d{1,2})?)", raw, re.I)
        bare = None if fee_m else re.search(r"(?<![\w.,-])(\d{1,3}(?:,\d{3})*\.\d{2}|\d+\.\d{2})(?![\d.])", raw)
        fee = g.to_decimal(fee_m.group(1) or fee_m.group(2)) if fee_m else g.to_decimal(bare.group(1)) if bare else None
        head = re.sub(r"\(?\s*(?:report\s+|assignment\s+|estimated\s+)?fees?\s*[:\-]?\s*(?:of\s+)?\$?\s?[\d,]+(?:\.\d{1,2})?\)?", " ", raw, flags=re.I)
        head = re.sub(r"\$\s?[\d,]+(?:\.\d{1,2})?", " ", head)
        if bare:  # the reader's "name, firm, discipline, 3850.00"
            head = head.replace(bare.group(1), " ")
        parts = [p.strip(" ,:-") for p in re.split(r"\s[-\u2013\u2014]\s|\(|\)|\s:\s", head) if p.strip(" ,:-")]
        name = parts[0] if parts else raw
        if len(parts) == 1 and name.count(",") >= 2:  # "Name, P.E., Firm LLC, Discipline": name (+ credential), then the rest
            chunks = [c.strip() for c in name.split(",") if c.strip()]
            k = 2 if len(chunks) > 1 and re.fullmatch(CREDENTIAL, chunks[1], re.I) else 1
            name, rest = ", ".join(chunks[:k]), chunks[k:]
            parts = [name, *sorted(rest, key=lambda c: bool(re.search(FIRM, c, re.I)))]  # the discipline before the firm
        role = next((p for p in parts[1:] if re.search(ROLE_WORDS, p, re.I)), None)
        if role is None and len(parts) > 1:
            role = parts[1]
        if role is None:  # "Name, Role" with the role after the last comma
            tail = name.rsplit(",", 1)
            if len(tail) == 2 and re.search(ROLE_WORDS, tail[1], re.I):
                name, role = tail[0].strip(), tail[1].strip()
        role = re.sub(r",?\s*assigned.*$", "", role, flags=re.I).strip(" ,") if role else role
        out.append({"name": name.strip(" ,"), "role": role, "fee": None if fee is None else f"{fee:.2f}", "raw": raw,
                    "key": re.sub(r"[^a-z]+", "", name.lower())[:24] or "expert"})
    return out


def match_by_tokens(expert: dict, candidates: list[tuple[object, str]], need: int = 1):
    """The candidate (obj, text) whose text shares the most distinguishing words with the expert's name and raw text."""
    mine = _ntokens(expert["name"]) | _ntokens(expert["raw"])
    best, score = None, 0
    for obj, text in candidates:
        n = len(mine & _ntokens(text))
        if n > score:
            best, score = obj, n
    return best if score >= need else None


def expert_panel(rep: dict, invoices: list[dict], deliverables: list[dict]) -> list[dict]:
    """One row per expert a report names: the fee the report states, the expert's invoice when one is in the file and the
    difference, and whether the expert's own report is in the file. Nothing is inferred about appointment or payment."""
    rows = []
    for e in parse_experts((rep.get("experts") or {}).get("value")):
        inv = match_by_tokens(e, [(i, f"{i['vendor']} {i['filename']}") for i in invoices])
        dlv = match_by_tokens(e, [(d, d["text"]) for d in deliverables])
        fee, tot = g.to_decimal(e["fee"]), g.to_decimal(inv["total"]) if inv else None
        if inv is None:
            outcome = "no_invoice"
        elif fee is None:
            outcome = "no_fee"
        elif tot is None:
            outcome = "no_invoice"
        else:
            outcome = "match" if abs(tot - fee) < Decimal("0.005") else "differs"
        rows.append({**e, "refs": (rep.get("experts") or {}).get("refs") or [], "invoice": inv,
                     "variance": f"{tot - fee:.2f}" if fee is not None and tot is not None else None, "outcome": outcome,
                     "deliverable": None if dlv is None else {k: dlv[k] for k in ("document_id", "filename")}})
    return rows


def invoice_rows(db: Session, claim_id: str) -> list[dict]:
    out = []
    for d in facts.docs_of(db, claim_id, "invoice"):
        f = facts.doc_fields(db, d)
        out.append({"document_id": d.id, "filename": d.filename, "vendor": (f.get("vendor") or {}).get("value") or "",
                    "total": (f.get("total") or {}).get("value"), "number": (f.get("invoice_number") or {}).get("value"),
                    "refs": (f.get("total") or {}).get("refs") or []})
    return out


def deliverable_rows(db: Session, claim_id: str, skip: set[str]) -> list[dict]:
    """Reports in the file that are not adjuster reports (engineer's, plumber's, drying log ...), with the words that name them."""
    out = []
    for t in ("engineering_report", "supporting_report", "other"):
        for d in facts.docs_of(db, claim_id, t):
            if d.id in skip:
                continue
            f = facts.doc_fields(db, d)
            text = " ".join(str((f.get(k) or {}).get("value") or "") for k in
                            ("company", "author", "engineer_name", "report_kind", "report_number", "title", "firm")) + " " + d.filename
            out.append({"document_id": d.id, "filename": d.filename, "text": text, "doc_type": t})
    return out


# ---------------------------------------------------------------- referenced reports (§9.2)
def referenced_status(rep: dict, others: list[dict], deliverables: list[dict]) -> list[dict]:
    """Each report the adjuster cites: present in the file or not. `others` = the claim's other adjuster reports
    ({seq, number, label, doc}); a citation matches one by "Report N" / its number, any other report by 2+ distinguishing words."""
    out = []
    for item in _split_list((rep.get("referenced_reports") or {}).get("value")):
        nums = {int(n) for n in re.findall(r"report\s*(?:no\.?\s*|#\s*)?(\d+)", item, re.I)}
        codes = {_norm(c) for c in re.findall(r"\b[A-Z]{1,4}-\d+\b", item)}
        present = None
        for o in others:
            if (o["seq"] in nums) or (o.get("number") and _norm(o["number"]) in codes):
                present = {"document_id": o["doc"].id, "filename": o["doc"].filename, "label": o["label"]}
                break
        if present is None and not nums and not codes:
            words = _ntokens(item)
            best = max(deliverables, key=lambda d: len(words & _ntokens(d["text"])), default=None)
            if best and len(words & _ntokens(best["text"])) >= 2:
                present = {"document_id": best["document_id"], "filename": best["filename"], "label": best["filename"]}
        out.append({"text": item, "present": present is not None, "document": present,
                    "refs": (rep.get("referenced_reports") or {}).get("refs") or [],
                    "key": re.sub(r"[^a-z0-9]+", "", item.lower())[:24]})
    return out


# ---------------------------------------------------------------- the whole §9 analysis (one source for the view and the rules)
def estimate_totals(db: Session, claim_id: str) -> dict | None:
    est = latest_estimate(db, claim_id)
    if not est:
        return None
    doc, f = est
    return {"document_id": doc.id, "filename": doc.filename, "version": (f.get("version") or {}).get("value"),
            "rcv": (f.get("rcv") or {}).get("value"), "acv": (f.get("acv") or {}).get("value"),
            "refs": (f.get("rcv") or {}).get("refs") or []}


def analyse_reports(db: Session, claim: Claim) -> dict:
    """Everything §9.3 shows, per report: header, FNOL differences, Estimate of Loss, experts, referenced reports, and between
    reports the progression. Each row that deserves a finding carries `raise` {code, key, severity, title, detail}; each row
    that is evaluated carries the same data for the check ledger (a pass too)."""
    cid = claim.id
    reps = report_docs(db, cid)
    fnol, pol = facts.fields(db, cid, "fnol"), facts.fields(db, cid, "policy")
    rows_all = facts.rows(db, cid, "adjuster_report", "damage_items")
    invoices = invoice_rows(db, cid)
    dlv = deliverable_rows(db, cid, {r["doc"].id for r in reps})
    reports, latest = [], reps[-1]["seq"] if reps else None
    for r in reps:
        f, label = r["fields"], r["label"]
        items = item_rows([_row(x) for x in rows_all if x["document_id"] == r["doc"].id])
        diff = compare_report(fnol, pol, f, items)
        for d in diff:
            d["raise"] = None
            if d["outcome"] in ("contradiction", "expanded", "missing"):
                refs = d["fnol"]["refs"] + d["adjuster"]["refs"]
                sev = "high" if d["outcome"] == "contradiction" else "medium"
                src = d["fnol"].get("name") or "FNOL"
                d["raise"] = {"code": f"ADJ.rpt.{d['key']}", "key": r["key"], "severity": sev, "refs": refs,
                              "title": f"{label}: {d['label'].lower()} differs from the {src}"
                                       if d["outcome"] == "contradiction" else f"{label}: damage scope {d['outcome']} against the FNOL",
                              "detail": f"{label} ({r['doc'].filename}). {d['summary']}",
                              "data": disc.payload("text_text", d["label"],
                                                   disc.side(src[:1].upper() + src[1:], text=d["fnol"]["text"], refs=d["fnol"]["refs"]),
                                                   disc.side(label, r["doc"].filename, text=d["adjuster"]["text"],
                                                             refs=d["adjuster"]["refs"], document_id=r["doc"].id), d["summary"])}
        eol = _money(f.get("estimate_of_loss"))
        experts = expert_panel(f, invoices, dlv)
        refd = referenced_status(f, [o for o in reps if o is not r], dlv)
        reports.append({
            "key": r["key"], "seq": r["seq"], "label": label, "document_id": r["doc"].id, "filename": r["doc"].filename,
            "pages": r["doc"].page_count, "number": r["number"], "date": r["date"], "adjuster": (f.get("adjuster_name") or {}).get("value"),
            "organization": (f.get("organization") or {}).get("value"), "status": "latest" if r["seq"] == latest else "superseded",
            "vs_fnol": diff, "experts": experts, "referenced": refd,
            "estimate_of_loss": {"value": None if eol is None else f"{eol:.2f}", "refs": (f.get("estimate_of_loss") or {}).get("refs") or []},
            "fields": {k: {"value": v.get("value"), "refs": v.get("refs") or []} for k, v in f.items()
                       if k in ("cause_of_loss", "date_of_loss", "participation_pct", "loss_location", "damage_scope",
                                "recommended_reserve", "expense_reserve", "recommended_scope", "further_investigation")}})
    steps = []
    for a, b in zip(reps, reps[1:]):
        rows = progression(a["fields"], b["fields"])
        for x in rows:
            x["raise"] = None
            if x["material"]:
                x["raise"] = {"code": f"ADJ.progress.{x['key']}", "key": f"{a['key']}-{b['key']}", "severity": "medium",
                              "refs": x["before"]["refs"] + x["after"]["refs"],
                              "title": f"{b['label']} changes {x['label'].lower()} from {a['label']}",
                              "detail": f"{a['label']} to {b['label']}: {x['summary']}",
                              "data": disc.payload("text_text", x["label"],
                                                   disc.side(a["label"], a["doc"].filename, text=x["before"]["text"],
                                                             refs=x["before"]["refs"], document_id=a["doc"].id),
                                                   disc.side(b["label"], b["doc"].filename, text=x["after"]["text"],
                                                             refs=x["after"]["refs"], document_id=b["doc"].id), x["summary"])}
        steps.append({"from": a["key"], "to": b["key"], "label": f"{a['label']} to {b['label']}", "rows": rows})
    miss, seen = [], set()
    for rp in reports:
        for rf in rp["referenced"]:
            rf["report"] = rp["label"]
            rf["raise"] = None
            if not rf["present"] and rf["key"] not in seen:
                seen.add(rf["key"])
                rf["raise"] = {"code": "ADJ.missing_report", "key": rf["key"], "severity": "medium", "refs": rf["refs"],
                               "title": f"{rp['label']} cites a report that is not in the file",
                               "detail": f"{rp['label']} refers to: {rf['text']}. No matching document is in the claim file; request it."}
                miss.append(rf)
        for ex in rp["experts"]:
            ex["raise"] = None
            if ex["outcome"] == "differs":
                inv = ex["invoice"]
                ex["raise"] = {"code": "ADJ.expert_fee_vs_invoice", "key": ex["key"], "severity": "medium", "refs": ex["refs"] + inv["refs"],
                               "amount": ex["variance"], "title": f"{ex['name']}: invoice differs from the fee in {rp['label']}",
                               "detail": f"{rp['label']} states a fee of {ex['fee']}; the invoice ({inv['filename']}) totals {inv['total']}, "
                                         f"a difference of {ex['variance']}. A reviewer confirms which figure stands.",
                               "data": disc.payload(
                                   "text_text", f"{ex['name']}'s fee",
                                   disc.side(rp["label"], rp["filename"], values=[disc.value("Fee stated", ex["fee"], True)],
                                             refs=ex["refs"], document_id=rp["document_id"]),
                                   disc.side("Invoice", inv["filename"], values=[disc.value("Invoice total", inv["total"], True)],
                                             refs=inv["refs"]),
                                   _fee_gap(g.to_decimal(ex["variance"])),
                                   [disc.step("Invoice total", inv["total"]), disc.step("Fee stated", ex["fee"], "−"),
                                    disc.step("Difference", ex["variance"], "=", result=True)])}
            elif ex["outcome"] in ("no_invoice", "no_fee") or ex["deliverable"] is None:
                gaps = [t for t, ok in (("no invoice from the expert is in the file", ex["invoice"] is not None),
                                        ("the expert's own report is not in the file", ex["deliverable"] is not None)) if not ok]
                if gaps:
                    ex["raise"] = {"code": "ADJ.expert_support_missing", "key": ex["key"], "severity": "low", "refs": ex["refs"],
                                   "title": f"{ex['name']} is named in {rp['label']} without supporting documents",
                                   "detail": f"{rp['label']} names {ex['name']}" + (f" with a fee of {ex['fee']}" if ex["fee"] else "")
                                             + f"; {' and '.join(gaps)}. This does not show whether the expert was formally appointed or paid."}
    totals = estimate_totals(db, cid)
    return {"reports": reports, "progression": steps, "missing_reports": miss,
            "estimate_of_loss": {"items": [{"report": r["label"], "key": r["key"], **r["estimate_of_loss"]} for r in reports],
                                 "estimate": totals,
                                 "note": "The Estimate of Loss is the adjuster's own scalar figure. It is not the Estimate Report's line items or RCV/ACV totals."},
            "rule_version": settings.ruleset}


def _emit_reports(a: dict, sink, multi: bool) -> None:
    """Ledger rows for the §9 analysis: every comparison is a check, a pass included; findings carry refs."""
    def finish(stage, rid, label, raised, outcome, value=None, reference=None, refs=None, reason=None):
        if raised:
            sink.add(stage, raised["code"], raised["title"], severity=raised["severity"], category="comparison",
                     detail=raised["detail"], refs=raised["refs"], key=raised["key"], amount=Decimal(raised["amount"]) if raised.get("amount") else None,
                     data={"submitted": value, "reference": reference, **(raised.get("data") or {})})
        else:
            sink.check(stage, rid, label, outcome, value=value, reference=reference, refs=refs, reason=reason)

    for rp in a["reports"]:
        for d in rp["vs_fnol"]:
            if not multi and d["key"] in ("cause", "date_of_loss", "circumstances", "location", "scope"):
                if d["outcome"] in ("match", "unavailable"):  # a single report keeps its older findings; its passes join the ledger
                    sink.check("adjuster", f"ADJ.rpt.{d['key']}[{rp['key']}]", f"FNOL vs {rp['label']}: {d['label'].lower()}",
                               "pass" if d["outcome"] == "match" else "unable", value=d["adjuster"].get("text"), reference=d["fnol"].get("text"),
                               refs=d["fnol"]["refs"] + d["adjuster"]["refs"], reason=d["summary"])
                continue
            out = {"match": "pass", "unavailable": "unable"}.get(d["outcome"], "flag")
            finish("adjuster", f"ADJ.rpt.{d['key']}[{rp['key']}]", f"FNOL vs {rp['label']}: {d['label'].lower()}", d["raise"], out,
                   d["adjuster"].get("text"), d["fnol"].get("text"), d["fnol"]["refs"] + d["adjuster"]["refs"], d["summary"])
        eol = rp["estimate_of_loss"]
        sink.check("adjuster", f"ADJ.eol[{rp['key']}]", f"{rp['label']}: Estimate of Loss stated", "pass" if eol["value"] else "missing",
                   value=eol["value"], reference=None, refs=eol["refs"],
                   reason="Tracked as the adjuster's own figure, separate from the estimate totals." if eol["value"] else "No Estimate of Loss read from the report.")
        for ex in rp["experts"]:
            fin = ex["raise"]
            sink.check("adjuster", f"ADJ.expert[{ex['key']}][{rp['key']}]", f"{rp['label']}: {ex['name']} fee vs invoice",
                       {"match": "pass", "differs": "flag"}.get(ex["outcome"], "review"),
                       value=ex["fee"], reference=ex["invoice"]["total"] if ex["invoice"] else None, refs=ex["refs"],
                       reason={"match": "The invoice total equals the stated fee.", "differs": "The invoice total differs from the stated fee.",
                               "no_invoice": "No invoice from this expert is in the file.", "no_fee": "No fee stated in the report."}[ex["outcome"]])
            if fin:
                sink.add("adjuster", fin["code"], fin["title"], severity=fin["severity"], category="experts", detail=fin["detail"],
                         refs=fin["refs"], key=fin["key"], amount=Decimal(fin["amount"]) if fin.get("amount") else None, check=False,
                         data=fin.get("data"))
        for rf in rp["referenced"]:
            if rf["present"] or not rf["raise"]:
                sink.check("adjuster", f"ADJ.referenced[{rf['key']}]", f"{rp['label']} cites: {rf['text'][:80]}",
                           "pass" if rf["present"] else "review", value=rf["text"], refs=rf["refs"],
                           reason="The cited report is in the file." if rf["present"] else "Cited again; already raised.")
            else:
                sink.add("adjuster", rf["raise"]["code"], rf["raise"]["title"], severity="medium", category="evidence",
                         detail=rf["raise"]["detail"], refs=rf["refs"], key=rf["raise"]["key"])
    for st in a["progression"]:
        for x in st["rows"]:
            if x["raise"]:
                sink.add("adjuster", x["raise"]["code"], x["raise"]["title"], severity="medium", category="progression",
                         detail=x["raise"]["detail"], refs=x["raise"]["refs"], key=x["raise"]["key"], data=x["raise"].get("data"))
            else:
                sink.check("adjuster", f"ADJ.progress.{x['key']}[{st['from']}-{st['to']}]", f"{st['label']}: {x['label'].lower()}",
                           "review" if x["changed"] else "pass", value=x["after"]["text"], reference=x["before"]["text"],
                           refs=x["before"]["refs"] + x["after"]["refs"], reason=x["summary"])


# ======================================================================================================================
# Photos (PRD v2.1 §10.2-10.3): scope and count prompts. Visible conditions only: never cause, age, safety or coverage.
# ======================================================================================================================
LIMITED_AREA = 0.35  # a box smaller than this share of the photo is "limited" visible damage


def _box_area(b) -> float | None:
    try:
        return max(0.0, (b[2] - b[0]) * (b[3] - b[1]))
    except (TypeError, IndexError):
        return None


def photo_texts(db: Session, claim_id: str) -> list[dict]:
    """Per analysed photo: its subject/summary words and its boxes the rules may use (services/photos.kept)."""
    from app.services import photos

    docs = {d.id: d for d in db.scalars(select(Document).where(Document.claim_id == claim_id, Document.kind == "image"))}
    outs = db.scalars(select(AIOutput).where(AIOutput.claim_id == claim_id, AIOutput.output_type == "image_observation",
                                             AIOutput.review_status != "superseded")).all()
    by: dict[str, dict] = {}
    for o in outs:
        d = docs.get(o.document_id)
        if d:
            c = o.content or {}
            by[d.id] = {"document_id": d.id, "filename": d.filename, "output_id": o.id, "boxes": [],
                        "text": " ".join(str(c.get(k) or "") for k in ("subject", "summary", "area")), "analysed": True}
    for o, i, ob in photos.kept_outputs(db, outs):
        p = by.get(o.document_id)
        if p:
            p["boxes"].append({"index": i, "component": ob.get("component") or "", "damage_type": ob.get("damage_type") or "",
                               "description": ob.get("description") or "", "bbox": ob.get("bbox"), "severity": ob.get("severity")})
    return list(by.values())


def _box_text(b: dict) -> str:
    return f"{b['component']} {b['damage_type']} {b['description']}".lower()


def _pref(p: dict, b: dict | None = None) -> dict:
    return {"document_id": p["document_id"], "page": 1, "bbox": (b or {}).get("bbox"), **({"observation": b["index"]} if b else {})}


def roof_year(db: Session, claim_id: str) -> dict | None:
    """The roof replacement/build year the SOV prints ("Roof replaced: 2021"), with its source line."""
    from app.models import Page

    for d in facts.docs_of(db, claim_id, "sov"):
        for pg in db.scalars(select(Page).where(Page.document_id == d.id).order_by(Page.number)):
            lines = pg.lines or []
            for i, ln in enumerate(lines):
                m = re.search(r"roof\s*(?:replaced|replacement|year|installed|built|updated)[^0-9]{0,12}((?:19|20)\d{2})", ln.get("text") or "", re.I)
                nxt = lines[i + 1] if i + 1 < len(lines) else None
                if not m and re.search(r"roof\s*(?:replaced|replacement|year|installed|built|updated)", ln.get("text") or "", re.I) and nxt:
                    m = re.search(r"\b((?:19|20)\d{2})\b", nxt.get("text") or "")
                if m:
                    used = [x for x in (ln, nxt) if x and re.search(m.group(1), x.get("text") or "")]
                    return {"year": int(m.group(1)), "document_id": d.id,
                            "refs": [{"document_id": d.id, "page": pg.number, "bbox": x.get("bbox"), "lines": [x.get("id")]} for x in used[:1]]}
    return None


WEATHERED = r"weather|deteriorat|worn|moss|curl|granule|missing shingle|cracked shingle|blister|ponding|corrosion|rust|fading|aged"


def scope_prompts(lines: list[dict], photos: list[dict], roof: dict | None, loss_year: int | None,
                  covered: dict | None = None) -> list[dict]:
    """Review prompts where what the images show and what the estimate scopes differ (PRD §10.3). `lines` = estimate rows
    ({values, refs, ...}); `photos` = photo_texts(). Each prompt: {code, key, severity, title, detail, refs, outcome}. The wording
    says "not evidenced in the supplied images", never that something does not exist, and never states cause, age or safety.
    `covered`: the lines rooms-v1 judged room by room ({"scope" | "count" | "paint": output ids}, rooms.checks.covered):
    the carpet, water-heater count and paint prompts, which ask the same question of any photo in any room, step back
    for those lines (ROOMS=on only), so one line never carries both."""
    out: list[dict] = []
    analysed = bool(photos)
    covered = covered or {}

    def judged(kind: str, ln: dict) -> bool:
        return ln.get("output_id") in covered.get(kind, ())
    desc = lambda ln: str(ln["values"].get("description") or "")  # noqa: E731
    qty = lambda ln: g.to_decimal(ln["values"].get("qty"))  # noqa: E731

    def boxes(pat: str):
        return [(p, b) for p in photos for b in p["boxes"] if re.search(pat, _box_text(b))]

    def lref(ln):
        return list(ln.get("refs") or [])

    # disc-v1: the two sides a reviewer sees on the Supporting page, the estimate line and the photo with its box
    def est_side(ln):
        q, u = ln["values"].get("qty"), ln["values"].get("unit")
        return disc.side("Estimate", text=desc(ln), refs=lref(ln),
                         values=[disc.value("Quantity", f"{q} {u or ''}".strip())] if q not in (None, "") else [])

    def pho(hits, note):
        if not hits:
            return disc.side("Photos", note=note)
        p, b = max(hits, key=lambda h: _box_area(h[1]["bbox"]) or 0)
        return disc.photo_side(p, b, note=note)

    # count evidence: a repeated item the estimate lists more of than the images evidence
    for ln in lines:
        if re.search(r"water\s*heater", desc(ln), re.I) and (qty(ln) or 0) >= 2 and analysed and not judged("count", ln):
            n = int(qty(ln))
            per = {}
            for p in photos:
                c = sum(1 for b in p["boxes"] if re.search(r"water\s*heater", _box_text(b)))
                if c or re.search(r"water\s*heater", p["text"], re.I):
                    per[p["document_id"]] = max(c, 1)
            seen = max(per.values(), default=0)
            refs = lref(ln) + [_pref(p) for p in photos if p["document_id"] in per][:3]
            if seen < n:
                wh = [(p, b) for p in photos if p["document_id"] in per for b in p["boxes"]
                      if re.search(r"water\s*heater", _box_text(b))]
                first = next((p for p in photos if p["document_id"] in per), None)
                right = pho(wh, f"{seen} evidenced in the supplied images") if wh else (
                    disc.photo_side(first, None, note=f"{seen} evidenced in the supplied images") if first
                    else disc.side("Photos", note="None evidenced in the supplied images"))
                out.append({"code": "PHO.count.water_heater", "key": "", "severity": "low", "outcome": "review", "refs": refs,
                            "data": disc.payload("photo_text", "Water heaters", est_side(ln), right,
                                                 f"The estimate lists {n}; the photos evidence {seen if seen else 'none'}"),
                            "title": f"Estimate lists {n} water heaters; {seen if seen else 'none'} evidenced in the supplied images",
                            "detail": (f"The estimate line \"{desc(ln)[:80]}\" lists {n} units. {seen} {'is' if seen == 1 else 'are'} evidenced in the supplied images; "
                                       "the other unit is not evidenced in the supplied images. It may appear in another image or report, so this is an "
                                       "evidence gap for review, not a conclusion that it does not exist.")})
            else:
                out.append({"code": "PHO.count.water_heater", "key": "", "severity": "info", "outcome": "pass", "refs": refs,
                            "title": f"{n} water heaters evidenced in the supplied images", "detail": ""})
    # carpet: replacement line against the visible staining
    for ln in lines:
        d = desc(ln)
        if re.search(r"carpet", d, re.I) and re.search(r"replace|r&r|remove (?:and|&) replace|new", d, re.I) and not re.search(r"clean", d, re.I) and analysed \
                and not judged("scope", ln):
            hits = boxes(r"carpet|(?=.*floor)(?=.*stain)")
            areas = [a for _, b in hits if (a := _box_area(b["bbox"])) is not None]
            refs = lref(ln) + [_pref(p, b) for p, b in hits][:3]
            if not hits:
                out.append({"code": "PHO.scope.carpet", "key": "none", "severity": "low", "outcome": "review", "refs": refs,
                            "data": disc.payload("photo_text", "Carpet replacement", est_side(ln),
                                                 pho([], "No supplied photo was read as showing visible carpet or floor-covering damage"),
                                                 "The estimate replaces carpet; no photo shows carpet damage"),
                            "title": "Carpet replacement: carpet damage is not evidenced in the supplied images",
                            "detail": f"The estimate line \"{d[:80]}\" replaces carpet; no supplied image was read as showing visible carpet or floor-covering damage. "
                                      "Review whether the images supplied are the right ones; this is not a conclusion about the carpet."})
            elif areas and max(areas) < LIMITED_AREA:
                out.append({"code": "PHO.scope.carpet", "key": "limited", "severity": "low", "outcome": "review", "refs": refs,
                            "data": disc.payload("photo_text", "Carpet replacement", est_side(ln),
                                                 pho(hits, "Staining visible over a limited area of the photo"),
                                                 "The estimate replaces the carpet; the photos show staining over a limited area"),
                            "title": "Carpet replacement line against limited visible staining",
                            "detail": f"The estimate line \"{d[:80]}\" replaces carpet; the images show visible staining over a limited area. Review whether full "
                                      "replacement is supported by the image set. Cleaning versus replacement also depends on material, backing and professional evidence."})
            else:
                out.append({"code": "PHO.scope.carpet", "key": "ok", "severity": "info", "outcome": "pass", "refs": refs, "title": "Carpet scope", "detail": ""})
    # paint: coats against the area
    for ln in lines:
        d = desc(ln)
        m = re.search(r"(\d+|two|three|four)\s*[- ]?coats?", d, re.I)
        n = {"two": 2, "three": 3, "four": 4}.get((m.group(1) if m else "").lower()) or (int(m.group(1)) if m and m.group(1).isdigit() else 0)
        if re.search(r"paint", d, re.I) and n >= 3 and not judged("paint", ln):
            q, unit = qty(ln), str(ln["values"].get("unit") or "").upper()
            small = q is not None and unit in ("SF", "SQ FT", "SQFT") and q <= 150
            refs = lref(ln) + [_pref(p, b) for p, b in boxes(r"wall|drywall|paint|ceiling")][:2]
            out.append({"code": "PHO.scope.paint", "key": "", "severity": "low" if small else "info", "outcome": "review" if small else "pass", "refs": refs,
                        **({"data": disc.payload("photo_text", "Paint coats", est_side(ln),
                                                 pho(boxes(r"wall|drywall|paint|ceiling"),
                                                     "The number of coats cannot be set from a photo; compare the visible surface damage"),
                                                 f"{n} coats proposed over a small area")} if small else {}),
                        "title": f"Paint scope: {n} coats over {q} {unit}".strip() if small else "Paint scope",
                        "detail": (f"The estimate line \"{d[:80]}\" proposes {n} coats over a small area. Compare with the visible surface damage in the images; "
                                   "the number of coats cannot be set from an image alone.") if small else ""})
    # dishwasher: removal and replacement against detach and reset
    dws = [ln for ln in lines if re.search(r"dishwasher", desc(ln), re.I)]
    if dws:
        rr = [ln for ln in dws if re.search(r"replace|r&r|remove (?:and|&) replace", desc(ln), re.I) and not re.search(r"detach|d&r|reset", desc(ln), re.I)]
        dr = [ln for ln in dws if re.search(r"detach|d&r|reset", desc(ln), re.I)]
        if rr and dr:
            out.append({"code": "PHO.scope.dishwasher_overlap", "key": "", "severity": "low", "outcome": "review", "refs": lref(rr[0]) + lref(dr[0]),
                        "title": "Dishwasher: remove-and-replace and detach-and-reset both listed",
                        "detail": "The estimate lists the dishwasher under both operations. Review whether they overlap (same item, room and scope); "
                                  "they are not labelled duplicates until that is confirmed."})
        if rr and analysed:
            hits = boxes(r"dishwasher|appliance")
            refs = lref(rr[0]) + [_pref(p, b) for p, b in hits][:2]
            if not hits:
                out.append({"code": "PHO.scope.dishwasher", "key": "", "severity": "low", "outcome": "review", "refs": refs,
                            "data": disc.payload("photo_text", "Dishwasher replacement", est_side(rr[0]),
                                                 pho([], "No supplied photo was read as showing visible impact to the dishwasher itself"),
                                                 "The estimate replaces the dishwasher; no photo shows visible impact to it"),
                            "title": "Dishwasher replacement: visible impact is not evidenced in the supplied images",
                            "detail": "The estimate replaces the dishwasher. The supplied images were read as showing the floor or cabinets near it, not visible impact to "
                                      "the dishwasher itself. Review remove-and-replace against detach-and-reset. Internal condition cannot be judged from an exterior photograph."})
            else:
                out.append({"code": "PHO.scope.dishwasher", "key": "", "severity": "info", "outcome": "pass", "refs": refs, "title": "Dishwasher scope", "detail": ""})
    # roof year on the SOV against the visible condition
    if roof and analysed:
        hits = [(p, b) for p, b in boxes(r"roof") if re.search(WEATHERED, _box_text(b))]
        recent = loss_year is None or loss_year - roof["year"] <= 10
        if hits and recent:
            out.append({"code": "PHO.roof_condition", "key": "", "severity": "low", "outcome": "review",
                        "refs": roof["refs"] + [_pref(p, b) for p, b in hits][:3],
                        "data": disc.payload("photo_text", "Roof condition",
                                             disc.side("SOV", text=f"Roof year {roof['year']}", refs=roof["refs"]),
                                             pho(hits, "A photo cannot show the roof's age or replacement year"),
                                             f"The SOV records a roof year of {roof['year']}; the photos show visible weathering"),
                        "title": "Roof: visual condition appears inconsistent with the recorded roof information",
                        "detail": f"The SOV records a roof year of {roof['year']}. The images show visible weathering on the roof. Review required. "
                                  "The images cannot show the roof's age, replacement year or remaining life."})
        else:
            out.append({"code": "PHO.roof_condition", "key": "", "severity": "info", "outcome": "pass", "refs": roof["refs"], "title": "Roof condition", "detail": ""})
    return out


def photo_scope(db: Session, claim: Claim, sink=None) -> list[dict]:
    from app.modules.rooms import checks as room_checks  # rooms-v1 imports the estimate rules, which import these

    est = latest_estimate(db, claim.id)
    lines = []
    if est:
        lines = [_row(r) for r in facts.rows(db, claim.id, "estimate") if r["document_id"] == est[0].id]
    d = g.parse_date((facts.fields(db, claim.id, "fnol").get("date_of_loss") or {}).get("value"))
    return scope_prompts(lines, photo_texts(db, claim.id), roof_year(db, claim.id), d.year if d else None,
                         covered=room_checks.covered(db, claim, sink))


def photos_relevant(db: Session, claim_id: str) -> dict:
    """Photos tied to a finding (PRD §10.1): {document_id: [{finding_id, code, title, severity, status, stage, disc}]}. Every
    other photo stays behind "All photos". Reads the open findings of every stage, so other modules' findings that cite a
    photo count. `stage` and `disc` say where each is decided (calm review, 2 Dec 2026): its stage's page, or Supporting
    for a discrepancy (disc.kind_of, the rule the Brief's cards use)."""
    from app.models import OPEN_FINDING, Finding
    from app.services import disc

    imgs = {d.id for d in db.scalars(select(Document).where(Document.claim_id == claim_id, Document.kind == "image"))}
    out: dict[str, list[dict]] = {}
    for f in db.scalars(select(Finding).where(Finding.claim_id == claim_id, Finding.status.in_(OPEN_FINDING))):
        for did in dict.fromkeys(r.get("document_id") for r in (f.source_refs or []) if isinstance(r, dict)):
            if did in imgs:
                out.setdefault(did, []).append({"finding_id": f.id, "code": f.code, "title": f.title, "severity": f.severity, "status": f.status,
                                                "stage": f.stage_key, "disc": disc.kind_of(f.code, f.data) is not None})
    return out


def _emit_photos(db: Session, claim: Claim, sink) -> None:
    for p in photo_scope(db, claim, sink):
        if p["outcome"] == "pass":
            sink.check("adjuster", p["code"] + (f"[{p['key']}]" if p["key"] else ""), p["title"], "pass", refs=p["refs"])
        else:
            sink.add("adjuster", p["code"], p["title"], severity=p["severity"], category="photos", detail=p["detail"], refs=p["refs"],
                     key=p["key"], data=p.get("data"))


def run(db: Session, claim_id: str, sink) -> None:
    claim = db.get(Claim, claim_id)
    if not facts.docs_of(db, claim_id, "adjuster_report"):
        return
    a = analyse_reports(db, claim)
    multi = len(a["reports"]) > 1
    _run_core(db, claim_id, sink, multi)
    _emit_reports(a, sink, multi)
    _emit_photos(db, claim, sink)
