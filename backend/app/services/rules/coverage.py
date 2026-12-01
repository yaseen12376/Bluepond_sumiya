"""Policy & coverage review (PRD 5.5, COV-01..07; PRD v2.1 §8.2-§8.3). Rules propose a coverage status per damage or expense item and
review each clause's relevance, always with the policy and evidence refs they used. Proposals are recommendations
(AC-028); a reviewer's decision is stored separately in `decisions` and never overwrites the proposal (COV-05)."""
from __future__ import annotations

import re

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Claim
from app.services import facts
from app.services.rules import adjuster as adj_rules
from app.vision import grounding as g

STATUS_LABEL = {"covered": "Covered", "not_covered": "Not covered", "needs_review": "Needs review",
                "not_applicable": "Not applicable"}
CONTENTS = r"inventory|\bstock\b|merchandise|shel(?:f|v)|gondola|display|fixture|furniture|equipment|\bpos\b|terminal|computer|electronic|counter|cartons"
BUILDING = r"drywall|sheet ?rock|\bwalls?\b|ceiling|floor|\blvp\b|carpet|baseboard|trim|insulation|roof|door|window|plumbing|pipe|electrical|hvac"
LIMIT_LABEL = {"limit_building": "Building limit", "limit_contents": "Contents limit", "mold_sublimit": "Fungus sub-limit"}
FLOOD = r"flood|surface water|tide|waves|overflow of|mudslide|back(?:ed|ing)? up|sewer|sump"
MOLD = r"microbial|mold|mould|fung|wet rot|bacteria"
CATEGORY = {"building": ("Building", "limit_building"), "contents": ("Business personal property", "limit_contents"),
            "mitigation": ("Mitigation (part of the loss)", None), "fungus": ("Fungus, wet rot, bacteria", "mold_sublimit"),
            "business_income": ("Business income", None), "split": ("Building / contents split", None)}


def money(v) -> str | None:
    d = g.to_decimal(v)
    return None if d is None else f"${d:,.2f}"


def _refs(*fs) -> list:
    return [r for f in fs if f for r in (f.get("refs") or [])]


def category_of(component: str | None) -> str | None:
    b, c = re.search(BUILDING, component or "", re.I), re.search(CONTENTS, component or "", re.I)
    if b and c:
        return "split"
    return "contents" if c else "building" if b else None


def clause_groups(db: Session, claim_id: str) -> list[dict]:
    """Policy clause rows grouped by reference (an endorsement spans several rows)."""
    groups: dict[str, dict] = {}
    for r in facts.rows(db, claim_id, "policy", "clauses"):
        cells = r.get("cells") or {}
        ref = (cells.get("ref") or "").strip() or f"row {r.get('row')}"
        grp = groups.setdefault(ref, {"ref": ref, "title": None, "parts": [], "refs": []})
        if grp["title"] is None or re.search(r"endorsement", cells.get("title") or "", re.I):
            grp["title"] = cells.get("title")
        grp["parts"].append({"title": cells.get("title"), "summary": cells.get("summary"), "output_id": r["output_id"]})
        grp["refs"] += r.get("refs") or []
    return list(groups.values())


def clause_type(grp: dict) -> str:
    text = " ".join([grp["ref"], grp["title"] or ""] + [p["title"] or "" for p in grp["parts"]]).lower()
    if "exclu" in text:
        return "exclusion"
    if re.match(r"^[a-z]{2,3}-\d+", grp["ref"].lower()) or "endorsement" in text:
        return "endorsement"
    if "deductible" in text:
        return "deductible"
    if "valuation" in text or "replacement cost" in text:
        return "valuation"
    return "condition"


def cause_profile(fn: dict, adj: dict) -> dict:
    use_adj = bool((adj.get("cause_of_loss") or {}).get("value"))
    src = adj.get("cause_of_loss") if use_adj else fn.get("cause_of_loss")
    text = (src or {}).get("value") or ""
    water = bool(re.search(adj_rules.CAUSE_WORDS["water"], text, re.I))
    return {"text": text, "refs": (src or {}).get("refs") or [], "by": "adjuster" if use_adj else "FNOL",
            "water": water, "sudden": water and bool(re.search(adj_rules.SUDDEN, text, re.I)) and not adj_rules._gradual_only(text),
            "gradual": adj_rules._gradual_only(text), "flood": bool(re.search(FLOOD, text, re.I))}


def build(db: Session, claim: Claim) -> dict:
    fn, pol = facts.fields(db, claim.id, "fnol"), without_bi(facts.fields(db, claim.id, "policy"))
    a = adj_rules.build(db, claim) if facts.docs_of(db, claim.id, "adjuster_report") else None
    adj = a["fields"] if a else {}
    cause = cause_profile(fn, adj)
    clauses = [c for c in clause_groups(db, claim.id) if not is_bi(clause_text(c))]  # PRD v2.1 §8.4
    by_type = {}
    for c in clauses:
        c["type"] = clause_type(c)
        by_type.setdefault(c["type"], []).append(c)
    endorsement = lambda pat: next((c for c in clauses if c["type"] == "endorsement" and re.search(pat, " ".join(  # noqa: E731
        [c["title"] or ""] + [p["summary"] or "" for p in c["parts"]]), re.I)), None)
    wd, fm = endorsement(r"water|discharge"), endorsement(MOLD)
    dl = g.parse_date((fn.get("date_of_loss") or {}).get("value"))
    ps, pe = (g.parse_date((pol.get(k) or {}).get("value")) for k in ("period_start", "period_end"))
    term = {"loss_date": dl and dl.isoformat(), "start": ps and ps.isoformat(), "end": pe and pe.isoformat(),
            "inside": bool(dl and ps and pe and ps <= dl <= pe) if dl and ps and pe else None,
            "refs": _refs(fn.get("date_of_loss"), pol.get("period_start"), pol.get("period_end"))}
    mold_obs = [o for o in (adj_rules.photo_observations(db, claim.id)) if any(re.search(MOLD, lab or "", re.I) for lab in o["labels"])]

    def limit(cat: str) -> dict | None:
        key = CATEGORY[cat][1]
        f = pol.get(key) if key else None
        return {"label": LIMIT_LABEL.get(key, key.replace("_", " ").capitalize()),
                "amount": f.get("value"), "refs": f.get("refs") or []} if f and f.get("value") else None

    def propose(cat: str | None, pre: bool, extra_refs: list) -> dict:
        refs = cause["refs"] + extra_refs
        if term["inside"] is False:
            return {"status": "needs_review", "refs": refs + term["refs"],
                    "rationale": "Loss date falls outside the policy term; coverage is a reviewer decision."}
        if pre:
            return {"status": "needs_review", "refs": refs,
                    "rationale": "The adjuster notes this damage as pre-existing or unrelated. It is not excluded automatically; "
                                 "the reviewer decides (AC-034)."}
        if cat is None:
            return {"status": "needs_review", "refs": refs, "rationale": "No coverage category could be proposed for this item."}
        if cat == "split":
            return {"status": "needs_review", "refs": refs,
                    "rationale": "The item mixes building parts and business property; split it between the two limits."}
        if cause["flood"]:
            return {"status": "needs_review", "refs": refs + _refs(*[{"refs": c["refs"]} for c in by_type.get("exclusion", [])]),
                    "rationale": "The cause mentions flood, surface water or back-up; a water exclusion may apply."}
        if cause["gradual"]:
            return {"status": "needs_review", "refs": refs, "rationale": "The cause reads as repeated or long-term leakage; "
                                                                         "the continuous-seepage exclusion may apply."}
        if cause["sudden"] and wd:
            return {"status": "covered", "refs": refs + wd["refs"][:2],
                    "rationale": f"{cause['by'].capitalize()} describes a sudden discharge ({adj_rules.short(cause['text'])}); endorsement "
                                 f"{wd['ref']} covers sudden and accidental discharge. Within the {CATEGORY[cat][0].lower()} cover."}
        if cause["sudden"]:
            return {"status": "needs_review", "refs": refs, "rationale": "Sudden water discharge, but no water-damage wording "
                                                                         "was extracted from the policy to cite."}
        return {"status": "needs_review", "refs": refs, "rationale": "Cause of loss is not established enough to propose coverage."}

    items = []
    for it in (a["inventory"] if a else []):
        v = it["values"]
        cat = category_of(v.get("component"))
        items.append({"subject": it["subject"], "source": "adjuster", "item_id": v.get("id"), "label": v.get("component"),
                      "location": v.get("location"), "detail": v.get("damage_type"), "category": cat,
                      "category_label": CATEGORY[cat][0] if cat else "Unassigned", "limit": limit(cat) if cat else None,
                      "evidence_refs": it.get("refs") or [], "proposal": propose(cat, it["pre_existing"], it.get("refs") or [])})
    if mold_obs:
        refs = [{"document_id": o["document_id"], "page": 1, "bbox": o["bbox"]} for o in mold_obs[:4]]
        rationale = (f"{len(mold_obs)} photo observation(s) show possible microbial growth (AI observation, unreviewed). "
                     + (f"Endorsement {fm['ref']} limits fungus, wet rot and bacteria cover"
                        + (f" to {money(limit('fungus')['amount'])}" if limit("fungus") else "") + "; the general fungus exclusion applies "
                        "except as the endorsement provides." if fm else "No fungus wording was extracted from the policy."))
        items.append({"subject": "photo:microbial", "source": "photo", "item_id": None, "label": "Possible microbial growth",
                      "location": ", ".join(sorted({o["filename"] for o in mold_obs})), "detail": "Visible in photos; not confirmed",
                      "category": "fungus", "category_label": CATEGORY["fungus"][0], "limit": limit("fungus"),
                      "evidence_refs": refs, "proposal": {"status": "needs_review", "rationale": rationale,
                                                          "refs": refs + (fm["refs"][:2] if fm else []) + _refs(pol.get("mold_sublimit"))}})
    desc = fn.get("loss_description") or {}
    if re.search(r"mitigat|extraction|dry(?:ing)? out|dehumid", desc.get("value") or "", re.I):
        mit = next((p for c in clauses for p in c["parts"] if re.search(r"mitigat|extraction", (p["title"] or "") + (p["summary"] or ""), re.I)), None)
        items.append({"subject": "expense:mitigation", "source": "fnol", "item_id": None, "label": "Emergency mitigation",
                      "location": "Water extraction and drying", "detail": "Mentioned in the FNOL", "category": "mitigation",
                      "category_label": CATEGORY["mitigation"][0], "limit": None, "evidence_refs": desc.get("refs") or [],
                      "proposal": {"status": "covered" if (mit and cause["sudden"]) else "needs_review", "refs": (desc.get("refs") or []) + (wd["refs"][:3] if wd else []),
                                   "rationale": (f"{mit['summary']} (endorsement {wd['ref'] if wd else 'wording'})" if mit else
                                                 "Mitigation is reported; no mitigation wording was extracted to cite.")}})
    for i in items:
        i["proposal"]["label"] = STATUS_LABEL[i["proposal"]["status"]]
        i["proposal"]["rule"] = settings.ruleset

    pre_items = [i for i in (a["inventory"] if a else []) if i["pre_existing"]]
    for c in clauses:
        text = " ".join([c["title"] or ""] + [p["summary"] or "" for p in c["parts"]])
        rel, note = "not_indicated", "Nothing in the extracted cause or evidence points to this clause."
        if c["type"] == "exclusion" and re.search(MOLD, text, re.I):
            rel, note = ("potential", f"{len(mold_obs)} photo observation(s) show possible microbial growth.") if mold_obs else (rel, note)
        elif c["type"] == "exclusion" and re.search(FLOOD, text, re.I):
            rel, note = ("potential", "The cause mentions flood, surface water or back-up.") if cause["flood"] else (
                rel, f"Reported cause is {adj_rules.short(cause['text'], 70).lower() or 'not stated'}; no flood, surface water or back-up is reported.")
        elif c["type"] == "exclusion" and re.search(r"seep|repeated|continuous", text, re.I):
            if cause["gradual"]:
                rel, note = "potential", "The cause reads as repeated or long-term leakage."
            elif pre_items:
                rel, note = "potential", ("Pre-existing staining is noted (" + ", ".join(str(i["item_id"]) for i in pre_items)
                                          + "); the reviewer may consider whether it reflects earlier leakage.")
            else:
                note = f"{cause['by'].capitalize()} describes a sudden discharge, not repeated seepage."
        elif c["type"] == "endorsement" and c is wd:
            rel, note = ("supports", "Sudden and accidental discharge matches the reported cause.") if cause["sudden"] else (
                "potential", "Water wording exists; the cause does not clearly read as a sudden discharge.")
        elif c["type"] == "endorsement" and c is fm:
            rel, note = ("applies", "Caps any fungus, wet rot or bacteria amount; photos show possible microbial growth.") if mold_obs else (
                "not_indicated", "No microbial growth is visible in the analysed photos.")
        elif c["type"] in ("deductible", "valuation"):
            rel, note = "applies", "Applies to every covered amount in the settlement calculation."
        c["relevance"], c["note"] = rel, note

    counts: dict[str, int] = {}
    for i in items:
        counts[i["proposal"]["status"]] = counts.get(i["proposal"]["status"], 0) + 1
    return {"policy": pol, "term": term, "cause": cause, "items": items, "clauses": clauses, "counts": counts,
            "mold_observations": mold_obs, "fm": fm, "rule_version": settings.ruleset}


def run(db: Session, claim_id: str, sink) -> None:
    claim = db.get(Claim, claim_id)
    if not facts.docs_of(db, claim_id, "policy"):
        return
    b = build(db, claim)
    mold = next((i for i in b["items"] if i["subject"] == "photo:microbial"), None)
    if mold and b["fm"]:
        lim = mold["limit"]
        sink.add("initial_review", "COV.mold_sublimit", "Possible microbial growth: fungus sub-limit may apply", severity="medium",
                 category="coverage", detail=mold["proposal"]["rationale"] + " Reviewer decides; nothing is excluded automatically.",
                 refs=mold["proposal"]["refs"], data={"limit": lim["amount"] if lim else None, "endorsement": b["fm"]["ref"]})


# ---------------------------------------------------------------- PRD v2.1 §8.2 peril check, §8.4 Business Income
BI_RE = r"business income|business interruption|loss of rents?|rental income|rental value|bi"
BI_FIELDS = {"business_income", "total_bi", "bi_value", "bi_limit"}
# perils an exclusion or limitation can name. "water" is deliberately absent: almost every loss in this book is a water
# loss, so only the specific water perils (flood, sewer back-up, seepage) can match an exclusion.
PERILS = {
    "flood": FLOOD, "sewer": r"sewer|drains?|sump|back(?:ed|ing)? up", "mold": MOLD,
    "seepage": r"seep|repeated(?:ly)? leak|continuous|long[- ]term|gradual|over (?:a )?(?:period|time)|14 days",
    "wear": r"wear and tear|deteriorat|corrosion|rust|age[- ]related", "earthquake": r"earthquake|earth movement|landslide|sinkhole",
    "freeze": r"freez|frozen", "fire": r"fire|smoke|burn|flame|lightning", "wind": r"wind|tornado|hurricane|gust",
    "hail": r"hail", "theft": r"theft|burglar|stolen|break-?in|vandal", "collapse": r"collaps",
}
# Exclusions whose application depends on facts (duration, ensuing loss, condition): ambiguous wording goes to a person
# (PRD v2.1 §8.2), the others are an excluded-peril candidate.
AMBIGUOUS_PERILS = {"seepage", "wear", "mold", "collapse", "sewer"}
PERIL_LABEL = {"flood": "flood / surface water", "sewer": "sewer or drain back-up", "mold": "fungus / mould", "seepage": "continuous seepage",
               "wear": "wear and tear", "earthquake": "earth movement", "freeze": "freezing", "fire": "fire", "wind": "wind",
               "hail": "hail", "theft": "theft", "collapse": "collapse"}


def is_bi(text: str | None) -> bool:
    return bool(re.search(BI_RE, text or "", re.I))


def without_bi(fields: dict) -> dict:
    """Policy / FNOL facts without Business Income content (PRD v2.1 §8.4): no BI field reaches an output or a metric."""
    return {k: v for k, v in fields.items() if k not in BI_FIELDS and not is_bi(str(v.get("value") or "")) or k == "named_insured"}


def clause_text(c: dict) -> str:
    return " ".join([c.get("title") or ""] + [p.get("summary") or "" for p in c["parts"]])


def perils_in(text: str | None) -> set[str]:
    return {k for k, pat in PERILS.items() if re.search(pat, text or "", re.I)}


def peril_check(cause: str | None, clauses: list[dict], endorsements: list[dict]) -> dict:
    """The reported cause against the policy's exclusion / limitation clauses and the endorsements effective on the date
    of loss. Returns {outcome: pass | flag | review | unable, reason, perils, clause, refs}. Only a cause the clauses name
    specifically is flagged; ambiguous wording is a review; nothing is ever decided from the absence of a clause."""
    if not (cause or "").strip():
        return {"outcome": "unable", "reason": "No cause of loss was read from the FNOL.", "perils": [], "clause": None, "refs": []}
    if not clauses and not endorsements:
        return {"outcome": "unable", "reason": "No exclusion or endorsement wording was read from the policy, so the cause cannot "
                "be checked against it.", "perils": sorted(perils_in(cause)), "clause": None, "refs": []}
    reported = perils_in(cause)
    hits = []
    for c in clauses:
        if c["type"] not in ("exclusion", "condition", "endorsement"):
            continue
        text = clause_text(c)
        common = reported & perils_in(text)
        if not common:
            continue
        limits = c["type"] == "endorsement" or bool(re.search(r"sub-?limit|limitation|limited to|except as", text, re.I))
        hits.append({"ref": c["ref"], "title": c["title"], "perils": sorted(common), "kind": "limitation" if limits else "exclusion",
                     "text": " ".join(p["summary"] or "" for p in c["parts"]).strip(), "refs": c["refs"][:3]})
    for e in endorsements:
        if e.get("effective_on_dol") is False:
            continue
        common = reported & perils_in(e.get("summary"))
        if common:
            hits.append({"ref": e.get("number") or e.get("filename"), "title": "Endorsement " + (e.get("number") or ""), "perils": sorted(common),
                         "kind": "limitation", "text": e.get("summary") or "", "refs": e.get("refs", [])[:3]})
    if not hits:
        return {"outcome": "pass", "perils": sorted(reported), "clause": None, "refs": [],
                "reason": "No exclusion, limitation or endorsement wording in the policy names the reported cause."}
    excl = [h for h in hits if h["kind"] == "exclusion"]
    lim = [h for h in hits if h["kind"] == "limitation"]
    top = (excl or lim)[0]
    names = ", ".join(PERIL_LABEL.get(p, p) for p in top["perils"])
    refs = [r for h in hits for r in h["refs"]]
    if excl and not lim and not (set(top["perils"]) <= AMBIGUOUS_PERILS):
        return {"outcome": "flag", "perils": top["perils"], "clause": top, "refs": refs,
                "reason": f"The reported cause reads as {names}; {top['ref']} ({top['title']}) excludes it. Excluded-peril candidate: "
                          "a coverage reviewer decides before any adverse action."}
    why = ("a limitation or endorsement may change how it applies" if lim else "the exclusion depends on facts the FNOL does not settle")
    return {"outcome": "review", "perils": top["perils"], "clause": top, "refs": refs,
            "reason": f"The reported cause touches {names} ({top['ref']}, {top['title']}); {why}. Ambiguous wording goes to coverage review."}
