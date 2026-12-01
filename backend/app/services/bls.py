"""BLS OEWS labour benchmarks (PRD v2.1 §19): load wages for one metro area from the saved public-API response, map an
estimate labour line to a SOC code, and compare its hourly rate. A benchmark signal only: it never reduces an amount,
never states an overcharge, and says "Benchmark unavailable" when there is no comparable public figure.

OEWS measures employee wages, not a contractor's burdened charge-out rate (PRD §19.2), so a line is flagged only when
it is a clear outlier: above the 90th percentile by a configurable margin (WAGE_OUTLIER_MARGIN_PCT, default 50).

Refresh: `python -m app.services.bls fetch` (2 public API v1 requests, no key, 22 series each) rewrites the data file.
Series id: OEUM + area (7 digits) + industry 000000 + SOC (6) + datatype 03 mean, 08 median, 09 p75, 10 p90 (hourly)."""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy.orm import Session

from app.db import now
from app.models import WageBenchmark

DATA = Path(__file__).resolve().parent.parent / "data" / "standards" / "bls_oews_chicago_2025.json"
API = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
AREA = "16980"
DATATYPES = {"03": "hourly_mean", "08": "hourly_median", "09": "hourly_p75", "10": "hourly_p90"}
VERSION = "bls-bench-v1"

# SOC -> (occupation, keywords in an estimate labour line)
SOCS: dict[str, tuple[str, tuple[str, ...]]] = {
    "47-2031": ("Carpenters", ("carpent", "framing", "framer", "trim", "finish carpentry")),
    "47-2081": ("Drywall and Ceiling Tile Installers", ("drywall", "sheetrock", "gypsum", "ceiling tile")),
    "47-2141": ("Painters, Construction and Maintenance", ("paint", "primer", "priming")),
    "47-2152": ("Plumbers, Pipefitters, and Steamfitters", ("plumb", "pipefit", "pipe repair")),
    "47-2111": ("Electricians", ("electric",)),
    "47-2042": ("Floor Layers, Except Carpet, Wood, and Hard Tiles", ("flooring", "floor layer", "vinyl", "laminate", "hardwood")),
    "47-2181": ("Roofers", ("roof", "shingle")),
    "47-2061": ("Construction Laborers", ("laborer", "labourer", "general labor", "demolition", "demo", "cleanup", "clean-up", "debris", "tear out", "tear-out")),
    "47-2044": ("Tile and Stone Setters", ("tile", "stone setter")),
    "47-2131": ("Insulation Workers, Floor, Ceiling, and Wall", ("insulation", "insulator")),
    "49-9021": ("Heating, Air Conditioning, and Refrigeration Mechanics and Installers", ("hvac", "heating", "air conditioning", "furnace", "refrigeration")),
}
HOURLY_UNITS = {"HR", "HRS", "HOUR", "HOURS", "H"}


def outlier_margin_pct() -> Decimal:
    return Decimal(os.environ.get("WAGE_OUTLIER_MARGIN_PCT", "50"))


def series_ids() -> list[str]:
    return [f"OEUM{int(AREA):07d}000000{soc.replace('-', '')}{dt}" for soc in SOCS for dt in DATATYPES]


def parse_response(responses: list[dict]) -> dict[str, dict]:
    """{soc: {hourly_mean, hourly_median, hourly_p75, hourly_p90}} (strings, as printed) from API responses."""
    out: dict[str, dict] = {}
    for resp in responses:
        for s in (resp.get("Results") or {}).get("series", []):
            sid = s.get("seriesID", "")
            m = re.fullmatch(r"OEUM\d{7}000000(\d{6})(\d{2})", sid)
            if not m or m.group(2) not in DATATYPES or not s.get("data"):
                continue
            soc = f"{m.group(1)[:2]}-{m.group(1)[2:]}"
            out.setdefault(soc, {"series": []})[DATATYPES[m.group(2)]] = s["data"][0]["value"]
            out[soc]["series"].append(sid)
    return out


def fetch(path: Path = DATA) -> int:  # pragma: no cover - network; run by hand
    """At most 2 public API v1 requests (44 series). Saves the raw responses and the parsed table. Returns SOCs found."""
    import urllib.request
    ids = series_ids()
    responses = []
    for chunk in (ids[:22], ids[22:]):
        body = json.dumps({"seriesid": chunk, "startyear": "2025", "endyear": "2025"}).encode()
        req = urllib.request.Request(API, data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            responses.append(json.loads(r.read()))
    occ = parse_response(responses)
    doc = {"source": "BLS OEWS", "reference_period": "May 2025", "area_code": AREA,
           "area_name": "Chicago-Naperville-Elgin, IL-IN-WI", "api": API,
           "status": "retrieved" if occ else "not_retrieved",
           "status_note": None if occ else "; ".join(m for r in responses for m in r.get("message", [])),
           "retrieved_at": datetime.utcnow().isoformat(timespec="seconds") + "Z", "occupations": occ, "responses": responses}
    path.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    return len(occ)


def load_wages(db: Session, path: Path | None = None) -> int:
    """Idempotent: upsert one wage_benchmarks row per SOC from the saved file (works offline). Returns rows present."""
    p = path or DATA
    if not p.exists():
        return 0
    doc = json.loads(p.read_text(encoding="utf-8"))
    period, area = doc.get("reference_period", "May 2025"), str(doc.get("area_code", AREA))
    try:
        at = datetime.fromisoformat((doc.get("retrieved_at") or "").rstrip("Z"))
    except ValueError:
        at = now()
    n = 0
    for soc, v in (doc.get("occupations") or {}).items():
        rid = f"{area}:{soc}:{period}"
        row = db.get(WageBenchmark, rid)
        if row is None:
            row = WageBenchmark(id=rid, area_code=area, soc_code=soc, occupation=SOCS.get(soc, (soc,))[0], reference_period=period)
            db.add(row)
        row.area_name = doc.get("area_name")
        row.occupation = SOCS.get(soc, (row.occupation,))[0]
        for col in ("hourly_mean", "hourly_median", "hourly_p75", "hourly_p90"):
            setattr(row, col, Decimal(str(v[col])) if v.get(col) not in (None, "", "-") else None)
        row.source = doc.get("source", "BLS OEWS")
        row.series = v.get("series")
        row.retrieved_at = at
        n += 1
    db.flush()
    return n


def map_trade(description: str | None) -> tuple[str, str] | None:
    """(SOC, confidence) for a labour line by keyword; None when no trade is named. Confidence: high when one SOC
    matches, medium when several do (the first by catalogue order is used and the others are reported by the caller)."""
    t = (description or "").lower()
    hits = [soc for soc, (_, kws) in SOCS.items() if any(k in t for k in kws)]
    if not hits:
        return None
    return hits[0], ("high" if len(hits) == 1 else "medium")


def is_hourly(unit: str | None) -> bool:
    return (unit or "").strip().upper().rstrip(".") in HOURLY_UNITS


def benchmark_for(db: Session, soc: str, area: str = AREA) -> WageBenchmark | None:
    from sqlalchemy import select
    q = select(WageBenchmark).where(WageBenchmark.area_code == area, WageBenchmark.soc_code == soc).order_by(WageBenchmark.reference_period.desc())
    return db.scalars(q).first()


def compare(rate: Decimal, bench: WageBenchmark | None, margin_pct: Decimal | None = None) -> dict:
    """{status: outlier|within|unavailable, ...}. Outlier only when the hourly rate exceeds the 90th percentile by more
    than the margin. Never a recommendation to reduce an amount."""
    if bench is None or bench.hourly_p90 is None:
        return {"status": "unavailable", "text": "Benchmark unavailable"}
    m = outlier_margin_pct() if margin_pct is None else margin_pct
    limit = bench.hourly_p90 * (Decimal(100) + m) / Decimal(100)
    over = (rate / bench.hourly_p90 - 1) * 100
    ref = (f"BLS OEWS, {bench.reference_period}, {bench.area_name or bench.area_code}, {bench.occupation} ({bench.soc_code}), "
           f"hourly 90th percentile ${bench.hourly_p90:.2f} (median ${(bench.hourly_median or 0):.2f})")
    out = {"status": "outlier" if rate > limit else "within", "rate": format(rate, "f"), "p90": format(bench.hourly_p90, "f"),
           "over_p90_pct": format(over.quantize(Decimal("0.1")), "f"), "margin_pct": format(m, "f"), "limit": format(limit, "f"),
           "reference": ref, "soc": bench.soc_code, "occupation": bench.occupation}
    out["text"] = (f"Labour rate ${rate:.2f}/hr is {over:.0f}% above the local 90th-percentile wage for the mapped trade. "
                   f"Reference: {ref}. Comparison basis: labour-only hourly wage, not a burdened contractor rate. "
                   "Review scope, skill level and contractor charge basis.")
    return out


if __name__ == "__main__":  # pragma: no cover
    if sys.argv[1:] == ["fetch"]:
        print("SOC codes retrieved:", fetch())
