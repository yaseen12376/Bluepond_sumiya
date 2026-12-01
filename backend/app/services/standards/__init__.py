"""Industry standards layer (PRD v2.1 §18): catalogue, versioned check mappings, peril activation and the jurisdiction
registry. Catalogue and mappings cite standards by edition and topic only; no protected text is stored (§18.7)."""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Jurisdiction, Standard, StandardMapping

CATALOGUE = Path(__file__).resolve().parent.parent.parent / "data" / "standards" / "catalogue.json"
NOT_VERIFIED = "Code reference not verified"

PERIL_WORDS = {
    "water": r"water|pipe|burst|leak|plumb|sewer|overflow|supply line|\bprv\b|flood",
    "mold": r"mold|mould|mildew|fung|microbial",
    "fire": r"\bfire\b|smoke|soot|char\b|burn",
}
NFIP_WORDS = r"\bnfip\b|\bsfip\b|national flood insurance|standard flood insurance|write.your.own"
CODE_WORDS = r"code upgrade|building code|ordinance (or|and) law|\bpermit\b|code compliance|per code|code required"
STANDARD_FOR = {"water": "IICRC-S500", "mold": "IICRC-S520", "fire": "IICRC-S700"}


def _date(s: str | None) -> date | None:
    return date.fromisoformat(s) if s else None


def load_catalogue(db: Session, path: Path | None = None) -> dict:
    """Idempotent seed of standards, mappings (id = <mapping>@<version>) and jurisdictions from the JSON file. Edits made
    in the database to a row's approval stay; everything else is refreshed from the file. Returns counts."""
    doc = json.loads((path or CATALOGUE).read_text(encoding="utf-8"))
    ver = doc["version"]
    for s in doc["standards"]:
        row = db.get(Standard, s["id"]) or Standard(id=s["id"], title=s["title"])
        db.add(row)
        row.title, row.edition, row.status_note = s["title"], s.get("edition"), s.get("status_note")
        row.status_date, row.source_url = _date(s.get("status_date")), s.get("source_url")
        row.license_status, row.applies_to, row.mapping_version = s.get("license_status"), s.get("applies_to"), ver
    for m in doc["mappings"]:
        mid = f"{m['id']}@{ver}"
        row = db.get(StandardMapping, mid) or StandardMapping(id=mid, standard_id=m["standard_id"], version=ver,
                                                              check_id=m["check_id"], intent=m["intent"])
        db.add(row)
        row.standard_id, row.version, row.check_id, row.intent = m["standard_id"], ver, m["check_id"], m["intent"]
        row.section_ref, row.required_evidence = m.get("section_ref"), m.get("required_evidence")
        row.output_type, row.limitations = m.get("output_type", "review"), m.get("limitations")
        if row.active is None:
            row.active = True
    for j in doc["jurisdictions"]:
        row = db.get(Jurisdiction, j["id"]) or Jurisdiction(id=j["id"], name=j["name"])
        db.add(row)
        for k in ("name", "state", "county", "city", "zip_prefixes", "codes", "verified", "note", "labor_taxable", "tax_note", "bls_area"):
            setattr(row, k, j.get(k))
        row.verified_at = _date(j.get("verified_at"))
    db.flush()
    return {"standards": len(doc["standards"]), "mappings": len(doc["mappings"]), "jurisdictions": len(doc["jurisdictions"])}


def activated(peril_text: str, policy_text: str = "", estimate_text: str = "") -> list[str]:
    """Standard ids activated for a claim (PRD §18.2-§18.6): by peril words; NFIP only when the policy/program says
    NFIP or SFIP (never for a private flood policy); the code/AHJ layer when estimate lines mention code upgrades."""
    ids = [STANDARD_FOR[p] for p, rx in PERIL_WORDS.items() if re.search(rx, peril_text or "", re.I)]
    if re.search(NFIP_WORDS, policy_text or "", re.I):
        ids.append("FEMA-NFIP")
    if re.search(CODE_WORDS, estimate_text or "", re.I):
        ids.append("ICC-AHJ")
    return ids


def mappings_for(db: Session, standard_id: str) -> list[StandardMapping]:
    return list(db.scalars(select(StandardMapping).where(StandardMapping.standard_id == standard_id, StandardMapping.active.is_(True))
                           .order_by(StandardMapping.id)))


def mapping_for(db: Session, check_id: str) -> StandardMapping | None:
    return db.scalars(select(StandardMapping).where(StandardMapping.check_id == check_id, StandardMapping.active.is_(True))
                      .order_by(StandardMapping.version.desc())).first()


def jurisdiction_for(db: Session, address: str | None) -> dict:
    """The registry row for an address (Chicago first, then the state), else an unverified placeholder."""
    a = address or ""
    rows = list(db.scalars(select(Jurisdiction)))
    zip_m = re.search(r"\b(\d{5})\b", a)
    z = zip_m.group(1) if zip_m else ""
    state_m = re.search(r",\s*([A-Z]{2})\b", a)
    st = state_m.group(1) if state_m else None
    best = None
    for j in rows:
        if j.city and j.city.lower() in a.lower() and (not j.state or not st or j.state == st):
            best = j
            break
    if best is None and st:
        best = next((j for j in rows if j.state == st and not j.city), None)
    if best is None:
        return {"id": None, "name": None, "verified": False, "label": NOT_VERIFIED, "codes": [], "labor_taxable": None}
    return {"id": best.id, "name": best.name, "verified": bool(best.verified), "codes": best.codes or [],
            "label": None if best.verified else NOT_VERIFIED, "note": best.note, "labor_taxable": best.labor_taxable,
            "tax_note": best.tax_note, "bls_area": best.bls_area, "zip": z}


def tech_ref(db: Session, check_id: str) -> dict | None:
    """A short technical-reference label for a check, for UI chips: standard, edition, topic citation and limits."""
    m = mapping_for(db, check_id)
    if m is None:
        return None
    s = db.get(Standard, m.standard_id)
    return {"check_id": check_id, "mapping": m.id, "standard_id": m.standard_id, "standard": s.title if s else m.standard_id,
            "edition": s.edition if s else None, "section_ref": m.section_ref, "intent": m.intent, "limitations": m.limitations,
            "licence": s.license_status if s else None}
