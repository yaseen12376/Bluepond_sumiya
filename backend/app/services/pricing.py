"""Unit-price reference for estimate rate checks (PRD 5.7 EST-04, AC-040).

DEMO DATA, not an approved pricing source: which benchmark the carrier licenses is an open decision (PRD 14.3).
Every comparison discloses this reference's name, region, effective date and unit, and a price above it is shown as a
potential variance for a person to review, never as an inflated charge.
"""
from __future__ import annotations

import re
from decimal import Decimal

SOURCE = {"name": "Demo unit-price reference", "region": "Chicago, IL", "effective": "2026-01-01",
          "note": "Demo data for this build, not an approved pricing source."}

# (pattern on the line description, unit, unit price, reference item)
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


def reference_for(description: str | None, unit: str | None) -> dict | None:
    t = (description or "").lower()
    u = (unit or "").upper()
    for pat, ref_unit, price, label in ITEMS:
        if ref_unit == u and re.search(pat, t):
            return {"label": label, "unit": ref_unit, "unit_price": Decimal(price), **SOURCE}
    return None
