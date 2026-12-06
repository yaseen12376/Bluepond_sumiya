"""The Leadership Dashboard as an .xlsx (all pages, 5 Dec 2026: the dashboard's Export button). One workbook per request,
built from the same summary the page shows, for the same reporting period: Summary, By category, By month, By adjuster.
Money stays exact (Decimal text, never floats); potential leakage is labelled as potential, never savings."""
from __future__ import annotations

import io
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Font

from app.services.exports.audit_xlsx import header, put

TITLE = Font(bold=True, size=13)


def _money(v: str | None) -> Decimal | None:
    return Decimal(v) if v not in (None, "") else None


def build(s: dict) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    p = s.get("period") or {}
    period = f"{p.get('from') or 'start'} to {p.get('to') or 'today'}" if (p.get("from") or p.get("to")) else "All claims"
    put(ws, 1, 1, "Leadership dashboard").font = TITLE
    put(ws, 2, 1, f"Period (day received): {period} · as of {s['as_of']} UTC · rules {s['ruleset']} · "
                  f"currency {', '.join(s['currencies'])} · Business Income not included")
    k, lk = s["kpis"], s["leakage"]
    rows = [
        ("Total claims", k["claims"]["value"]), ("Open claims", k["claims"]["open"]), ("Closed claims", k["claims"]["closed"]),
        ("Needs review", k["needs_review"]["value"]), ("Needs review, past the turnaround", k["needs_review"]["overdue"]),
        ("Ineligible / hold", k["ineligible_hold"]["value"]), ("Processing issues", k["processing_issues"]["value"]),
        ("Reopened claims", k["reopened"]["value"]), ("Open exposure (reported)", _money(k["open_exposure"]["amount"])),
        ("Potential leakage (not savings)", _money(lk["identified"])), ("Under review", _money(lk["under_review"])),
        ("Confirmed with an adjustment", _money(lk["addressed"])), ("Accepted, no adjustment", _money(lk["accepted_no_adjustment"])),
        ("Dismissed", _money(lk["dismissed"])), ("Findings with an amount", lk["counts"]["findings"]),
    ]
    header(ws, 4, ["Figure", "Value"], [42, 22])
    for i, (label, v) in enumerate(rows, 5):
        put(ws, i, 1, label)
        put(ws, i, 2, v)

    ws = wb.create_sheet("By category")
    header(ws, 1, ["Category", "Potential", "Under review", "Confirmed", "Accepted, no adjustment", "Dismissed", "Open findings"],
           [30, 16, 16, 16, 22, 14, 14])
    for i, r in enumerate(s["by_category"], 2):
        for col, v in enumerate((r["label"], _money(r["identified"]), _money(r["under_review"]), _money(r["addressed"]),
                                 _money(r["accepted_no_adjustment"]), _money(r["dismissed"]), r["open_findings"]), 1):
            put(ws, i, col, v)

    ws = wb.create_sheet("By month")
    header(ws, 1, ["Month received", "Claims", "Potential", "Confirmed"], [16, 10, 16, 16])
    for i, r in enumerate(s["trend"], 2):
        for col, v in enumerate((r["month"], r["claims"], _money(r["identified"]), _money(r["addressed"])), 1):
            put(ws, i, col, v)

    ws = wb.create_sheet("By adjuster")
    header(ws, 1, ["Adjuster", "Claims", "Open", "Needs review", "Flags", "Potential", "Confirmed", "Median days to close"],
           [24, 10, 10, 14, 10, 16, 16, 20])
    for i, r in enumerate(s["by_adjuster"], 2):
        for col, v in enumerate((r["name"], r["claims"], r["open"], r["needs_review"], r["flags"], _money(r["identified"]),
                                 _money(r["addressed"]), r["median_cycle_days"]), 1):
            put(ws, i, col, v)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
