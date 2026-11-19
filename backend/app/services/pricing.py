"""Unit-price references for estimate rate checks (PRD 5.7 EST-04, AC-040).

Two kinds, never mixed up:
- public records (price_records.json; VERSION is its version): unit prices printed in public government records (state
  and public-university contract rate schedules). Each record cites its document, page, the words printed there, the region and the effective date.
  A record can raise a potential variance only under the region policy (REGION_POLICY "same_state_36m": the source
  covers the loss's state and took effect within 36 months of the loss date). Every other record is shown beside the
  line as context and never flags it. Prices are as printed: no unit is converted and nothing is derived. A line's unit
  is read as printed (line_unit): "EA" with "(per 24 hour period)" in its description is a day rate, as Xactimate
  prints one, but an hourly, weekly or monthly price never meets a daily one;
- the demo reference (SOURCE and ITEMS, made up for this build): used only on the seeded demo claim
  (settings.demo_claims), for a line that no applicable public record covers, and labelled as made up wherever it is
  shown. On any other claim such a line is not price-checked: it reads "No public record" (or shows its records as
  context) and is never flagged.
Neither is an approved pricing source (PRD 14.3: which benchmark the carrier licenses is an open decision). A price
above a reference is a potential variance for a person to review, never an inflated charge.
"""
from __future__ import annotations

import json
import re
from datetime import date
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from app.config import settings

RECORDS_PATH = Path(__file__).with_name("price_records.json")
REGION_POLICY = "same_state_36m"
POLICY_MONTHS = 36

SOURCE = {"name": "Demo reference (made up)", "region": "Chicago, IL", "effective": "2026-01-01",
          "note": "Demo reference (made up), not a public or approved source."}

# demo reference: (pattern on the line description, unit, unit price, reference item)
ITEMS: list[tuple[str, str, str, str]] = [
    (r"water extraction", "SF", "1.20", "Water extraction, hard surface"),
    (r"air mover", "EA-DAY", "35.00", "Air mover, per 24 h"),
    (r"dehumidifier", "EA-DAY", "95.00", "Dehumidifier, large, per 24 h"),
    (r"antimicrobial", "SF", "0.45", "Antimicrobial application"),
    (r"drywall.*(replace|tape|finish)", "SF", "4.50", "Drywall replace, tape and finish"),
    (r"drywall.*(remove|dispose)", "SF", "1.10", "Drywall remove and dispose"),
    (r"paint", "SF", "3.00", "Interior paint, walls, 2 coats"),
    (r"ceiling tile", "SF", "3.75", "Acoustic ceiling tile 2x4, replace"),
    (r"baseboard", "LF", "12.00", "Baseboard replace and paint"),
    (r"\blvp\b.*install|install.*\blvp\b", "SF", "10.50", "LVP flooring install, commercial"),
    (r"\blvp\b.*remove|remove.*\blvp\b", "SF", "1.50", "LVP flooring remove"),
    (r"gondola|display fixture", "EA", "1450.00", "Gondola shelving unit, replace"),
    (r"dumpster", "EA", "650.00", "Dumpster, 20 yd, per haul"),
    (r"final clean", "SF", "0.30", "Final construction cleaning"),
]

US_STATES = set("AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC "
                "ND OH OK OR PA PR RI SC SD TN TX UT VT VA WA WV WI WY".split())


@lru_cache(maxsize=1)
def data() -> dict:
    return json.loads(RECORDS_PATH.read_text(encoding="utf-8"))


VERSION = data()["version"]


def sources() -> list[dict]:
    return data()["sources"]


def policy() -> dict:
    return {**data()["region_policy"], "months": POLICY_MONTHS}


def sources_view() -> list[dict]:
    """The public sources for the UI and the API: where each price comes from, and how many records it gives."""
    counts: dict[str, int] = {}
    for r in data()["records"]:
        counts[r["source"]] = counts.get(r["source"], 0) + 1
    keys = ("id", "short", "issuer", "title", "kind", "url", "effective", "effective_note", "region", "retrieved", "sha256",
            "note")
    return [{**{k: s.get(k) for k in keys}, "records": counts.get(s["id"], 0)} for s in sources()]


def state_of(address: str | None) -> str | None:
    """The two-letter state of a US address line ("123 Lakeview Ave, Chicago, IL 60614" -> "IL"), else None."""
    t = (address or "").strip()
    m = re.search(r"\b([A-Z]{2})\s+\d{5}(?:-\d{4})?\b", t) or re.search(r",\s*([A-Z]{2})\s*$", t)
    return m.group(1) if m and m.group(1) in US_STATES else None


def months_apart(a: date, b: date) -> int:
    """Whole months between two dates, in either order."""
    a, b = sorted((a, b))
    return (b.year - a.year) * 12 + b.month - a.month - (1 if b.day < a.day else 0)


def applicable(src: dict, loss_state: str | None, loss_date: date | None) -> tuple[bool, str]:
    """(may this source's records flag a line, why) under REGION_POLICY."""
    st = (src.get("region") or {}).get("state")
    if not loss_state:
        return False, "the loss's state is not known"
    if st != loss_state:
        return False, f"{st} record; the loss is in {loss_state}"
    if loss_date is None:
        return False, "the loss date is not known"
    m = months_apart(date.fromisoformat(src["effective"]), loss_date)
    if m > POLICY_MONTHS:
        return False, f"took effect {m} months from the loss date (more than {POLICY_MONTHS})"
    return True, f"{st} record that took effect {m} months from the loss date"


# a day rate printed in the line's own words: "(per 24 hour period)", "(24 hr period)", "per day"
PER_DAY = re.compile(r"\b24\s*-?\s*h(?:ou)?rs?\b|\bper\s+day\b|/\s*day\b", re.I)
DAY_UNITS = {"EA-DAY", "EA/DAY", "DA", "DAY", "DAYS"}


def line_unit(description: str | None, unit: str | None) -> str:
    """A line's unit as printed, in the records' terms: EA-DAY when the line prints a day unit (DA, DAY), or EA with
    the 24-hour period in its description ("Air mover (per 24 hour period) - No monitoring"). Nothing is converted:
    any other unit is returned as printed, so a weekly or hourly line never meets a daily record."""
    u = (unit or "").upper().strip()
    if u in DAY_UNITS or (u == "EA" and PER_DAY.search(description or "")):
        return "EA-DAY"
    return u


def item_for(description: str | None, unit: str | None) -> str | None:
    """The public-record item an estimate line is (same unit as printed, words of the item in its description)."""
    t, u = (description or "").lower(), line_unit(description, unit)
    for key, it in data()["items"].items():
        if it["unit"] == u and re.search(it["match"], t) and not (it.get("exclude") and re.search(it["exclude"], t)):
            return key
    return None


def public_for(description: str | None, unit: str | None, loss_state: str | None = None,
               loss_date: date | None = None) -> dict | None:
    """The public records for a line: their range and count, and each record with its source and whether it applies."""
    key = item_for(description, unit)
    if not key:
        return None
    by_id = {s["id"]: s for s in sources()}
    recs = []
    for r in data()["records"]:
        if r["item"] != key:
            continue
        s = by_id[r["source"]]
        ok, why = applicable(s, loss_state, loss_date)
        recs.append({**r, "applicable": ok, "why": why, "short": s["short"], "issuer": s["issuer"], "title": s["title"],
                     "kind": s["kind"], "url": s["url"], "effective": s["effective"], "region": s["region"]})
    if not recs:
        return None
    prices = [Decimal(r["price"]) for r in recs]
    app = [Decimal(r["price"]) for r in recs if r["applicable"]]
    it = data()["items"][key]
    return {"item": key, "label": it["label"], "unit": it["unit"], "version": VERSION, "policy": REGION_POLICY,
            "low": str(min(prices)), "high": str(max(prices)), "n": len(recs), "sources": len({r["source"] for r in recs}),
            "applicable": len(app), "applicable_high": str(max(app)) if app else None, "records": recs}


def _demo_for(description: str | None, unit: str | None) -> dict | None:
    t = (description or "").lower()
    u = line_unit(description, unit)
    for pat, ref_unit, price, label in ITEMS:
        if ref_unit == u and re.search(pat, t):
            return {"label": label, "unit": ref_unit, "unit_price": Decimal(price), **SOURCE}
    return None


def demo_list_for(claim_id: str | None) -> bool:
    """May the made-up demo list check this claim's lines? Only on the seeded demo claim (settings.demo_claims)."""
    return claim_id in settings.demo_claims


def reference_for(description: str | None, unit: str | None, loss_state: str | None = None,
                  loss_date: date | None = None, demo_list: bool = False) -> dict | None:
    """What a line's unit price is checked against (None when nothing covers the line):
    - basis "public": the highest applicable public record (a price above every record that may flag);
    - basis "demo": the demo reference, when no applicable public record covers the line and `demo_list` is set (the
      seeded demo claim only, demo_list_for);
    - basis "context": public records exist but none may flag and the demo list has nothing or may not be used, so
      there is no check.
    `public` carries the line's public records (applicable and context) in every case."""
    pub = public_for(description, unit, loss_state, loss_date)
    if pub and pub["applicable"]:
        app = [r for r in pub["records"] if r["applicable"]]
        return {"basis": "public", "label": pub["label"], "unit": pub["unit"], "unit_price": Decimal(pub["applicable_high"]),
                "name": "Public records", "region": loss_state, "effective": max(r["effective"] for r in app),
                "note": f"Highest of {len(app)} applicable public record(s); not an approved pricing source.",
                "public": pub, "version": VERSION}
    demo = _demo_for(description, unit) if demo_list else None
    if demo:
        return {**demo, "basis": "demo", "public": pub, "version": VERSION}
    if pub:
        return {"basis": "context", "label": pub["label"], "unit": pub["unit"], "unit_price": None,
                "name": "Public records (context only)", "region": None, "effective": None,
                "note": "No record applies under the region policy.", "public": pub, "version": VERSION}
    return None


def source_text(ref: dict) -> str:
    """The comparison source named in a finding: each applicable record (issuer, title, page, vendor, effective date,
    state), or the demo reference with its own label."""
    if ref.get("basis") != "public":
        return f"{ref['name']}, {ref['region']}, effective {ref['effective']} ({ref['note']})"
    seen, parts = set(), []
    for r in ref["public"]["records"]:
        if r["applicable"] and (r["source"], r["page"], r["vendor"]) not in seen:
            seen.add((r["source"], r["page"], r["vendor"]))
            parts.append(f"{r['issuer']}, {r['title']}, p. {r['page']} ({r['vendor']}), effective {r['effective']}, "
                         f"{r['region']['state']}")
    return "; ".join(parts) + f" [{VERSION}, {REGION_POLICY}; public records, not an approved pricing source]"


def coverage() -> dict:
    """The public records by item and state (plan step 4's coverage table): for each item, the states with records,
    how many records from how many sources, their price range and the newest effective date."""
    by_id = {x["id"]: x for x in sources()}
    cells: dict[tuple[str, str], dict] = {}
    for r in data()["records"]:
        src = by_id[r["source"]]
        c = cells.setdefault((r["item"], src["region"]["state"]), {"prices": [], "sources": set(), "effective": []})
        c["prices"].append(Decimal(r["price"]))
        c["sources"].add(r["source"])
        c["effective"].append(src["effective"])
    states = sorted({st for _, st in cells})
    items = [{"item": k, "label": it["label"], "unit": it["unit"]} for k, it in data()["items"].items()]
    return {"version": VERSION, "policy": REGION_POLICY, "items": items, "states": states,
            "cells": [{"item": k, "state": st, "records": len(c["prices"]), "sources": len(c["sources"]),
                       "low": str(min(c["prices"])), "high": str(max(c["prices"])), "newest": max(c["effective"])}
                      for (k, st), c in sorted(cells.items())]}
