"""Render the synthetic showcase claim CLM-78500, the small claims CLM-78501 / CLM-78502 and two sample emails.

Run from backend/:  .venv/Scripts/python -m seed.generate_showcase
Output: backend/seed/out/CLM-78500/*.pdf (+ ground_truth.json), backend/samples/inbox/small_claims/CLM-785xx/*.pdf and
backend/samples/inbox/*.eml. Reuses the fonts, sheet helper and styles of seed/generate_docs.py. All parties are invented.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from decimal import Decimal as D
from email.message import EmailMessage
from email.utils import format_datetime, make_msgid
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from seed import showcase_data as S
from seed.generate_docs import GRID, H1, H2, P, RIGHT, SMALL, _m, _q, _Sheet, _wrap, money

HERE = Path(__file__).parent
OUT = HERE / "out" / S.CLAIM_ID
INBOX = HERE.parent / "samples" / "inbox"
SMALL_OUT = INBOX / "small_claims"


# ---------------------------------------------------------------- helpers
def e(x) -> str:
    return escape(str(x))


def kv(rows, col=(2.0 * inch, 4.8 * inch)) -> Table:
    """label: value rows."""
    data = [[Paragraph(f"<b>{e(k)}:</b>", P), Paragraph(e(v), P)] for k, v in rows]
    t = Table(data, colWidths=col)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#999999")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f3f5f9"))]))
    return t


def tbl(rows, widths, right=(), bold_last=False) -> Table:
    data = []
    for i, r in enumerate(rows):
        data.append([Paragraph(f"<b>{e(c)}</b>" if i == 0 else e(c), RIGHT if j in right else P) for j, c in enumerate(r)])
    t = Table(data, colWidths=widths, repeatRows=1)
    st = TableStyle(list(GRID.getCommands()))
    if bold_last:
        st.add("BACKGROUND", (0, len(rows) - 1), (-1, len(rows) - 1), colors.HexColor("#f3f5f9"))
    t.setStyle(st)
    return t


def para(text: str, style=P) -> Paragraph:
    return Paragraph(e(text), style)


def build(path: Path, story: list, title: str, docno: str, issuer: str, dated: str) -> None:
    """A page with a header (issuer, document number, date) and a footer (title, page number)."""
    doc = SimpleDocTemplate(str(path), pagesize=letter, leftMargin=0.7 * inch, rightMargin=0.7 * inch, topMargin=0.85 * inch,
                            bottomMargin=0.65 * inch, title=title)

    def page(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica-Bold", 8)
        canvas.drawString(0.7 * inch, letter[1] - 0.45 * inch, issuer)
        canvas.setFont("Helvetica", 8)
        canvas.drawRightString(letter[0] - 0.7 * inch, letter[1] - 0.45 * inch, f"{docno}  |  {dated}")
        canvas.setStrokeColor(colors.HexColor("#999999"))
        canvas.line(0.7 * inch, letter[1] - 0.52 * inch, letter[0] - 0.7 * inch, letter[1] - 0.52 * inch)
        canvas.setFont("Helvetica", 7)
        canvas.drawString(0.7 * inch, 0.38 * inch, f"{title}  -  {docno}")
        canvas.drawRightString(letter[0] - 0.7 * inch, 0.38 * inch, f"Page {d.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=page, onLaterPages=page)


# ---------------------------------------------------------------- claim documents
def fnol(path: Path) -> None:
    c = S.CONTACT
    story = [
        Paragraph("PROPERTY LOSS NOTICE (FIRST NOTICE OF LOSS)", H1),
        para(f"{S.CARRIER} - Commercial Property Claims - {S.CARRIER_ADDR}", SMALL), Spacer(1, 8),
        Paragraph("1. Claim, policy and insured", H2),
        kv([("Notice number", "FNOL-78500-01"), ("Claim number", S.CLAIM_ID), ("Policy number", S.POLICY_NO),
            ("Named insured", S.INSURED_FNOL), ("Mailing address", S.MAILING), ("Property type", "Commercial - medical office building"),
            ("Program participation", f"{S.PARTICIPATION}% (shared / layered program)")]),
        Paragraph("2. Loss details", H2),
        kv([("Date of loss", S.DOL), ("Date reported", S.REPORTED), ("Loss location", S.LOC2 + " (Unit 2)"), ("Loss type", "Water"),
            ("Cause of loss (as reported)", S.CAUSE), ("Reported amount", money(S.REPORTED_AMOUNT) + " (insured estimate)"),
            ("Authorities contacted", "None (no injuries, no police report)")]),
        Paragraph("3. Description of loss and damage", H2), kv([("Narrative", S.NARRATIVE)]),
        Paragraph("4. Contact", H2),
        kv([("Contact name", c["name"]), ("Title", c["role"]), ("Phone", c["phone"]), ("Email", c["email"])]),
        Spacer(1, 10), para("I certify the information above is true to the best of my knowledge.", SMALL),
        kv([("Signed by", c["name"]), ("Date signed", S.REPORTED)]),
    ]
    build(path, story, "Property Loss Notice", "FNOL-78500-01", S.CARRIER, S.REPORTED)


def policy(path: Path) -> None:
    p = S.POLICY
    sched = tbl([["Coverage", "Limit of insurance", "Valuation"],
                 ["Building - Location 1 (Unit 1)", money(p["building_l1"]), "Replacement Cost"],
                 ["Business Personal Property - Location 1", money(p["contents_l1"]), "Replacement Cost"],
                 ["Water backup and sump overflow", money(p["water_backup_sublimit"]) + " sub-limit (see END-04)", "Actual Cash Value"]],
                [2.8 * inch, 2.3 * inch, 1.7 * inch])
    ded = tbl([["Peril", "Deductible"]] + [list(x) for x in p["deductibles"]], [3.0 * inch, 3.8 * inch])
    bi = tbl([["Business Income section", "Limit"], ["Business Income and Extra Expense", money(p["bi_limit"])],
              ["Waiting period", "72 hours"], ["Period of restoration", "12 months"]], [3.0 * inch, 3.8 * inch])
    story = [
        para(f"{S.CARRIER} - {S.CARRIER_ADDR}", SMALL),
        Paragraph("COMMERCIAL PROPERTY POLICY - DECLARATIONS", H1),
        kv([("Policy number", S.POLICY_NO), ("Named insured", S.INSURED_POLICY), ("Mailing address", S.MAILING),
            ("Policy period", f"From {p['term_start']} to {p['term_end']}, 12:01 AM standard time at the insured location"),
            ("Policy term start", p["term_start"]), ("Policy term end", p["term_end"]),
            ("Insured location 1", f"{S.LOC1} - medical office, masonry non-combustible"),
            ("Program participation", f"{S.PARTICIPATION}% (shared / layered program)"), ("Annual premium", "$41,880.00")]),
        Paragraph("Schedule of coverages", H2), sched,
        Paragraph("Deductibles by peril", H2), ded,
        Paragraph("Perils covered", H2),
        para("This policy insures against direct physical loss caused by fire, lightning, windstorm or hail, explosion, smoke, "
             "vandalism, theft, and sudden and accidental discharge or leakage of water or steam from a plumbing, heating or "
             "sprinkler system (escape of water)."),
        Paragraph("Exclusions", H2),
        para("We do not pay for loss caused by or resulting from: (a) wear and tear, rust, corrosion, deterioration or latent defect; "
             "(b) long-term seepage or repeated leakage of water over a period of 14 days or more; (c) mold, fungus, wet or dry rot, "
             "except for the limited coverage of $25,000 provided by endorsement FM-02; (d) flood, surface water and earth movement; "
             "(e) neglect to use reasonable means to save and preserve property after a loss."),
        Paragraph("Business Income coverage", H2), bi,
        para("Business Income and Extra Expense are insured under a separate section of this policy and are not part of the "
             "property damage claim.", SMALL),
        Paragraph("Forms and endorsements attached", H2),
        tbl([["Form / endorsement", "Title"], ["CP-100 (01/25)", "Commercial Property Coverage Form"],
             ["FM-02", "Fungus, Wet Rot and Bacteria - Limited Coverage"], ["PL-07", "Shared Participation Program Schedule"]],
            [1.6 * inch, 5.2 * inch]),
        Spacer(1, 8), para("Countersigned by authorized representative: R. Delgado, Underwriting Manager.", SMALL),
    ]
    build(path, story, "Commercial Property Policy - Declarations", "POL-" + S.POLICY_NO, S.CARRIER, p["term_start"])


def sov(path: Path) -> None:
    p = S.POLICY
    tiv = p["building_l1"] + p["contents_l1"]
    story = [
        Paragraph("STATEMENT OF VALUES", H1),
        kv([("Document number", "SOV-PRP-778120-2025"), ("Policy number", S.POLICY_NO), ("Named insured", S.INSURED_POLICY),
            ("Valuation date", "2025-09-12"), ("Prepared by", "Lakefront Risk Advisors (broker)")]),
        Paragraph("Schedule of locations", H2),
        tbl([["Loc", "Address", "Building value", "Contents value", "Total insured value"],
             ["1", S.LOC1, money(p["building_l1"]), money(p["contents_l1"]), money(tiv)]],
            [0.4 * inch, 2.4 * inch, 1.3 * inch, 1.3 * inch, 1.4 * inch], right=(2, 3, 4)),
        Paragraph("Location 1 - construction and protection", H2),
        kv([("Location", S.LOC1), ("Construction", "Masonry non-combustible, steel roof deck"), ("Year built", "1998"),
            ("Roof replaced", "2021"), ("Occupancy", "Medical and dental office (multi-tenant, owner-occupied)"),
            ("Stories", "2"), ("Square footage", "14,400 SF"), ("Sprinklers", "Wet system, full coverage"),
            ("Alarm", "Central station, fire and burglary")]),
        Spacer(1, 10), para("Locations not listed above are not scheduled. Values are reported by the insured and are the basis "
                            "for the limits shown on the declarations.", SMALL),
    ]
    build(path, story, "Statement of Values", "SOV-PRP-778120-2025", "Lakefront Risk Advisors", "2025-09-12")


def endorsement(path: Path) -> None:
    p = S.POLICY
    story = [
        Paragraph("POLICY ENDORSEMENTS", H1),
        kv([("Policy number", S.POLICY_NO), ("Named insured", S.INSURED_POLICY), ("Endorsement effective date", "2026-06-01"),
            ("Issued", "2026-06-04")]),
        Paragraph("Endorsement END-03 - Additional location", H2),
        kv([("Endorsement number", "END-03"), ("Effective", "2026-06-01"), ("Change", "Adds Location 2 to the schedule of locations"),
            ("Location 2", S.LOC2), ("Occupancy", "Medical office - dental and general practice suite"),
            ("Building value", money(p["building_l2"])), ("Contents value", money(p["contents_l2"])),
            ("Construction", "Masonry non-combustible"), ("Additional premium", "$9,640.00")]),
        para("All other terms and conditions of the policy remain unchanged.", SMALL),
        Paragraph("Endorsement END-04 - Water backup sublimit", H2),
        kv([("Endorsement number", "END-04"), ("Effective", "2026-06-01"),
            ("Water backup sublimit", money(p["water_backup_sublimit"]) + " per occurrence, annual aggregate $25,000"),
            ("Applies to", "Loss caused by water that backs up through sewers or drains or overflows from a sump")]),
        para("This sublimit is part of, and not in addition to, the limits shown on the declarations.", SMALL),
        Spacer(1, 10), para("Authorized representative: R. Delgado, Underwriting Manager.", SMALL),
    ]
    build(path, story, "Endorsements END-03 and END-04", "END-03", S.CARRIER, "2026-06-04")


def adjuster_1(path: Path) -> None:
    a = S.ADJUSTER
    inv = tbl([["Room", "Damage observed", "Extent"],
               ["Reception & Waiting Room", "Ceiling tiles fallen and stained, carpet saturated", "2,400 SF ceiling / 1,800 SF floor"],
               ["Operatories 1-2", "Drywall wet to 24 in., flooring wet", "900 SF drywall / 1,100 SF floor"],
               ["Corridor", "Ceiling stained, wall base swollen", "320 LF"],
               ["Break Room", "Dishwasher and lower cabinets wet", "1 appliance / 18 LF"],
               ["Mechanical Room", "Two water heaters submerged at base", "2 units"]], [1.8 * inch, 3.3 * inch, 1.7 * inch])
    photos = tbl([["Photo", "File", "Description"],
                  ["1", "ceiling_water_damage.jpg", "Reception ceiling, brown staining and blistering"],
                  ["2", "ceiling_sheetrock_peeling.jpg", "Operatory ceiling, paint peeling"],
                  ["3", "water_damage_ed.jpg", "Corridor ceiling corner"],
                  ["4", "fema_cutting_damaged_sheetrock.jpg", "Drywall removal in progress"],
                  ["5", "navy_flooded_storage_room.jpg", "Wet storage room floor"],
                  ["6", "mammoth_cave_hotel_water_damage.jpg", "Break room wall and ceiling corner"]],
                 [0.6 * inch, 2.8 * inch, 3.4 * inch])
    story = [
        Paragraph("PRELIMINARY REPORT (REPORT 1)", H1),
        kv([("Report number", "AR-1"), ("Report date", "2026-09-22"), ("Claim number", S.CLAIM_ID), ("Policy number", S.POLICY_NO),
            ("Insured", S.INSURED_FNOL), ("Loss location", S.LOC2), ("Prepared by", f"{a['name']}, {a['firm']}"),
            ("License", a["license"]), ("Date of loss", S.DOL), ("Program participation", f"{S.PARTICIPATION}%")]),
        Paragraph("Cause of loss", H2),
        kv([("Cause", "Burst supply pipe above the suspended ceiling"),
            ("Findings", "Water escaped suddenly from a 3/4 in. copper supply line above the reception ceiling and ran down "
                         "through the ceiling grid. No prior leak history was reported by the insured.")]),
        Paragraph("Damage inventory by room", H2), inv,
        Paragraph("Moisture mapping", H2),
        para("Moisture readings and the affected-area map are in the moisture mapping report by DryRight Restoration (attached)."),
        Paragraph("Estimate of loss", H2),
        kv([("Estimate of Loss", money(D("96000.00"))), ("Basis", "Preliminary, pending contractor estimate"),
            ("Program participation", f"{S.PARTICIPATION}%")]),
        Paragraph("Photo log", H2), photos,
        Spacer(1, 8), para("Reserve recommendation to follow once the repair estimate is received.", SMALL),
    ]
    build(path, story, "Preliminary Report (Report 1)", "AR-1", a["firm"], "2026-09-22")


def adjuster_2(path: Path) -> None:
    a, x = S.ADJUSTER, S.EXPERT
    story = [
        Paragraph("SUPPLEMENTAL REPORT (REPORT 2)", H1),
        kv([("Report number", "AR-2"), ("Report date", "2026-10-06"), ("Claim number", S.CLAIM_ID), ("Policy number", S.POLICY_NO),
            ("Insured", S.INSURED_FNOL), ("Loss location", S.LOC2), ("Prepared by", f"{a['name']}, {a['firm']}"),
            ("License", a["license"]), ("Date of loss", "2026-09-17"), ("Program participation", "60%"),
            ("References", "Preliminary Report (Report 1), AR-1, dated 2026-09-22")]),
        Paragraph("Cause of loss", H2),
        kv([("Cause", "Long-term leak at supply line fitting"),
            ("Findings", "Further inspection and the plumber's findings show mineral deposits and corrosion at the compression "
                         "fitting. The leak appears to have been developing for some time before the final failure. This "
                         "supersedes the cause stated in Report 1.")]),
        Paragraph("Expert assigned", H2),
        kv([("Expert", x["name"]), ("Firm", x["firm"]), ("Discipline", x["role"].capitalize()), ("Assigned", x["assigned"]),
            ("Scope", x["scope"]), ("Fee", money(x["fee"]))]),
        Paragraph("Estimate of loss", H2),
        kv([("Estimate of Loss", money(D("112500.00"))), ("Basis", "Revised after repair estimate and engineer assignment"),
            ("Previous estimate", "Report 1 (AR-1): $96,000.00"), ("Program participation", "60%")]),
        Paragraph("Status", H2),
        para("Mitigation is complete. Repair is in progress. The structural engineer is assessing the ceiling joists above the "
             "reception area. Coverage position is reserved pending the engineer's report."),
    ]
    build(path, story, "Supplemental Report (Report 2)", "AR-2", a["firm"], "2026-10-06")


def plumber(path: Path) -> None:
    story = [
        Paragraph("PLUMBING INSPECTION AND REPAIR REPORT", H1),
        kv([("Report number", "CPM-26-3318"), ("Report date", "2026-09-21"), ("Contractor", "Calumet Plumbing & Mechanical, Inc."),
            ("License", "IL-058-204417"), ("Claim number", S.CLAIM_ID), ("Property", S.LOC2),
            ("Repair date", "2026-09-19"), ("Plumber invoice ref", "PLB-INV-2291")]),
        Paragraph("Source of the leak", H2),
        kv([("Source", "Failed compression fitting on a 3/4 in. copper supply line above the reception ceiling"),
            ("Observations", "The fitting separated at the nut. Green and white mineral deposits were present on the threads and "
                             "the pipe wall near the fitting. The line was pressure tested after repair at 80 psi."),
            ("Repair", "Cut out and replaced the fitting and 4 ft of copper line, new isolation valve installed")]),
        para("This report describes the plumbing findings only and makes no statement on coverage.", SMALL),
    ]
    build(path, story, "Plumbing Inspection and Repair Report", "CPM-26-3318", "Calumet Plumbing & Mechanical, Inc.", "2026-09-21")


def drying_log(path: Path) -> None:
    days = [("2026-09-19", "Day 1", [("Reception ceiling", "92%"), ("Operatory 1 wall", "78%"), ("Corridor floor", "64%")]),
            ("2026-09-20", "Day 2", [("Reception ceiling", "61%"), ("Operatory 1 wall", "52%"), ("Corridor floor", "41%")]),
            ("2026-09-21", "Day 3", [("Reception ceiling", "24%"), ("Operatory 1 wall", "19%"), ("Corridor floor", "15%")])]
    rows = [["Date", "Day", "Dehumidifiers", "Air movers", "Technician"]] + [[d, n, "5", "12", "M. Reyes"] for d, n, _r in days]
    readings = [["Date", "Location", "Moisture content", "Dry standard"]] + [[d, loc, v, "15%"] for d, _n, r in days for loc, v in r]
    story = [
        Paragraph("DAILY DRYING LOG", H1),
        kv([("Log number", "DRL-78500"), ("Claim number", S.CLAIM_ID), ("Job site", S.LOC2), ("Contractor", "DryRight Restoration"),
            ("Equipment placed", "2026-09-19"), ("Equipment removed", "2026-09-21"), ("Drying days", "3")]),
        Paragraph("Equipment on site", H2), tbl(rows, [1.3 * inch, 0.8 * inch, 1.5 * inch, 1.4 * inch, 1.8 * inch]),
        Paragraph("Moisture readings", H2), tbl(readings, [1.3 * inch, 2.6 * inch, 1.6 * inch, 1.3 * inch]),
        para("Structural drying goals were met on 2026-09-21 and the equipment was removed that day.", SMALL),
    ]
    build(path, story, "Daily Drying Log", "DRL-78500", "DryRight Restoration", "2026-09-21")


# ---------------------------------------------------------------- ledger invoices (rows the row reader knows)
def ledger(path: Path, inv: dict, title: str | None = None, tax: D = D("0.00")) -> D:
    """DATE ITEM DESCRIPTION UNIT QUANTITY PRICE TOTAL, sections with their own totals, then subtotal, tax and invoice total."""
    cols = [("DATE", 36, False), ("ITEM", 82, False), ("DESCRIPTION", 122, False), ("UNIT", 352, False),
            ("QUANTITY", 420, True), ("PRICE", 486, True), ("TOTAL", 576, True)]

    def header(s: _Sheet) -> None:
        s.text(36, inv["vendor"], "Helvetica-Bold", 8)
        s.text(576, f"Invoice {inv['no']}", "Helvetica", 7, right=True)
        s.down(16)
        for name, x, right in cols:
            s.text(x, name, "Helvetica-Bold", 7, right=right)
        s.down(4)
        s.c.setLineWidth(0.4)
        s.c.line(36, s.y, 576, s.y)
        s.down(10)

    s = _Sheet(path, title or f"Invoice {inv['no']}", f"{inv['vendor']}    {inv['no']}    {inv['date']}", header)
    s.text(36, inv["vendor"], "Helvetica-Bold", 13)
    s.down(14)
    s.text(36, inv["addr"], "Helvetica", 7.5)
    s.down(18)
    s.text(36, "INVOICE", "Helvetica-Bold", 11)
    s.down(14)
    for k, v in [("Invoice Number:", inv["no"]), ("Invoice Date:", inv["date"]), ("Bill To:", inv["bill_to"]), ("Claim Number:", S.CLAIM_ID),
                 ("Job Address:", inv["job"]), ("Terms:", "Net 30")]:
        s.text(36, k, "Helvetica-Bold", 8)
        s.text(130, v, "Helvetica", 8)
        s.down(11)
    s.down(8)
    header(s)
    sub = D("0.00")
    for section, rows in inv["sections"]:
        s.need(30)
        s.down(3)
        s.text(122, section, "Helvetica-Bold", 8)
        s.down(12)
        sec = D("0.00")
        for day, code, desc, unit, qty, price in rows:
            total = _q(D(qty.replace(",", "")) * D(price))
            wrapped = _wrap(desc, "Helvetica", 7.5, 222)
            s.need(10 * len(wrapped) + 2)
            for (name, x, right), v in zip(cols, (day, code, wrapped[0], unit, qty, price, _m(total))):
                s.text(x, v, right=right)
            for extra in wrapped[1:]:
                s.down(9.5)
                s.text(122, extra)
            s.down(11)
            sec += total
        s.need(14)
        s.text(122, f"Total {section}", "Helvetica-Bold", 7.5)
        s.text(576, _m(sec), "Helvetica-Bold", right=True)
        s.down(16)
        sub += sec
    s.need(50)
    total = sub + tax
    for k, v in [("Subtotal", sub), ("Sales Tax", tax), ("Invoice Total", total)]:
        s.text(420, k, "Helvetica-Bold", 8)
        s.text(576, f"${_m(v)}", "Helvetica-Bold", 8, right=True)
        s.down(12)
    s.close()
    return total


def payment_advice(path: Path) -> None:
    p = S.PAYMENT
    story = [
        Paragraph("PAYMENT ADVICE", H1), para(f"{S.CARRIER} - Claims Payments - {S.CARRIER_ADDR}", SMALL), Spacer(1, 8),
        kv([("Payment number", p["no"]), ("Payment date", p["date"]), ("Payment type", p["type"]), ("Claim number", S.CLAIM_ID),
            ("Policy number", S.POLICY_NO), ("Payee", S.INSURED_FNOL), ("Amount", money(p["amount"])), ("Method", p["method"] + " transfer"),
            ("Remarks", "Advance against the final settlement of the claim; to be credited in the statement of loss.")]),
    ]
    build(path, story, "Payment Advice", p["no"], S.CARRIER, p["date"])


def sol_doc(path: Path, ver: str) -> None:
    s = S.SOL[ver]
    est = S.ESTIMATES["v1" if ver == "v1" else "v2"]
    final = ver == "v2"
    rows = [["Item", "Amount"],
            [f"Replacement Cost Value (estimate {est['id']}, {est['label']}, {est['date']})", money(s["rcv"])],
            ["Less Depreciation (recoverable)", f"({money(s['dep_rec'])})"],
            ["Less Non-recoverable Depreciation", f"({money(s['dep_non'])})"],
            ["Actual Cash Value", money(s["acv"])],
            ["Less Deductible", f"({money(s['deductible'])})"]]
    for label, amt in s["expenses"]:
        rows.append([f"Plus invoice / expense: {label}", money(amt)])
    rows += [["Net loss amount", money(s["net_loss"])],
             [f"Carrier share at {s['participation']}% participation", money(s["carrier_share"])],
             ["Less prior payment (PAY-88310, 2026-09-30)", f"({money(s['prior_payment'])})"],
             ["Net amount payable", money(s["net"])]]
    story = [
        Paragraph("STATEMENT OF LOSS", H1),
        kv([("Document number", f"SOL-78500-{ver.upper()}"), ("Version", "1" if ver == "v1" else "2"),
            ("Status", "Final" if final else "Preliminary"), ("Date", "2026-10-22" if final else "2026-10-01"),
            ("Claim number", S.CLAIM_ID), ("Policy number", S.POLICY_NO), ("Insured", S.INSURED_FNOL), ("Loss location", S.LOC2),
            ("Date of loss", S.DOL), ("Estimate basis", f"{est['id']} ({est['label']}, {est['date']})"),
            ("Deductible applied", money(s["deductible"])), ("Program participation", f"{s['participation']}%")]),
        Paragraph("Calculation", H2), tbl(rows, [5.0 * inch, 1.8 * inch], right=(1,), bold_last=True),
        Spacer(1, 8),
        para("Preliminary statement. It will be replaced by the final statement once the revised estimate is agreed." if not final
             else "Final statement of loss. Supersedes SOL-78500-V1.", SMALL),
    ]
    build(path, story, f"Statement of Loss - {'Final' if final else 'Preliminary'}", f"SOL-78500-{ver.upper()}", S.CARRIER,
          "2026-10-22" if final else "2026-10-01")


def settlement_letter(path: Path) -> None:
    L = S.LETTER
    rows = [["Settlement breakdown", "Amount"], ["Gross settlement (carrier share)", money(L["gross"])],
            ["Less advance payment PAY-88310", f"({money(L['prior_payment'])})"],
            ["Less administrative adjustment", f"({money(L['adjustment'])})"], ["Net settlement payable", money(L["net"])]]
    story = [
        para(f"{S.CARRIER} - {S.CARRIER_ADDR}", SMALL), Spacer(1, 6),
        Paragraph("SETTLEMENT LETTER", H1),
        kv([("Reference", "SL-78500-01"), ("Date", "2026-10-26"), ("Claim number", S.CLAIM_ID), ("Policy number", S.POLICY_NO),
            ("Payee", S.INSURED_FNOL), ("Gross amount", money(L["gross"])), ("Net amount", money(L["net"]))]),
        Spacer(1, 8),
        para(f"Dear {S.CONTACT['name']},"),
        Spacer(1, 4),
        para(f"We have completed our review of claim {S.CLAIM_ID} for the water loss at {S.LOC2} on {S.DOL}. Based on the statement of "
             f"loss we offer to settle the claim for the net amount of {money(L['net'])}, payable to {S.INSURED_FNOL}."),
        Paragraph("Breakdown", H2), tbl(rows, [5.0 * inch, 1.8 * inch], right=(1,), bold_last=True),
        Paragraph("Release and acceptance", H2),
        para("Payment of the net amount is made in full and final settlement of the property damage claim stated above, subject to the "
             "terms of the policy. By signing below, the insured accepts the settlement and releases the carrier from further "
             "liability for this loss, except for recoverable depreciation that becomes payable on completion of repairs, within 180 "
             "days. This offer remains open for 30 days from the date of this letter."),
        Spacer(1, 10),
        kv([("Accepted by (name)", ""), ("Signature", ""), ("Date", "")]),
        Spacer(1, 8), para("Sincerely, Claims Department, " + S.CARRIER, SMALL),
    ]
    build(path, story, "Settlement Letter", "SL-78500-01", S.CARRIER, "2026-10-26")


# ---------------------------------------------------------------- Xactimate-style estimate (rows.py reads it)
def estimate(path: Path, ver: str) -> dict:
    meta, lines, t = S.ESTIMATES[ver], S.estimate_lines(ver), S.EST[ver]
    est_id = meta["id"]
    cols = [("QUANTITY", 262), ("UNIT PRICE", 300), ("TAX", 330), ("O&P", 364), ("RCV", 406), ("AGE/LIFE", 444),
            ("COND.", 452), ("DEP %", 500), ("DEPREC.", 540), ("ACV", 576)]
    tx = dict(cols)
    desc_w = 158

    def header(sh: _Sheet) -> None:
        sh.text(36, S.ADJUSTER["firm"], "Helvetica-Bold", 8)
        sh.text(576, est_id, "Helvetica", 7, right=True)
        sh.down(16)
        sh.text(50, "DESCRIPTION", "Helvetica-Bold", 7)
        for name, x in cols:
            sh.text(x, name, "Helvetica-Bold", 7, right=name != "COND.")
        sh.down(4)
        sh.c.setLineWidth(0.4)
        sh.c.line(36, sh.y, 576, sh.y)
        sh.down(10)

    sh = _Sheet(path, f"Estimate {est_id}", f"{est_id}    {meta['date']}    {meta['label']}", header)
    sh.text(36, S.ADJUSTER["firm"], "Helvetica-Bold", 13)
    sh.down(14)
    sh.text(36, "125 S. Clark Street, Suite 2200, Chicago, IL 60603    (312) 555-0119    License IL-ADJ-FIRM-7731", "Helvetica", 7.5)
    sh.down(20)
    for k, v in [("Insured:", S.INSURED_FNOL), ("Property:", S.LOC2), ("Claim Number:", S.CLAIM_ID), ("Policy Number:", S.POLICY_NO),
                 ("Date of Loss:", S.DOL), ("Estimate:", f"{est_id} ({meta['label']})"), ("Price List:", "ILCH8X_SEP26"),
                 ("Date Est. Completed:", meta["date"]), ("Deductible:", money(t["deductible"]))]:
        sh.text(36, k, "Helvetica-Bold", 8)
        sh.text(140, v, "Helvetica", 8)
        sh.down(11)
    sh.down(10)
    header(sh)
    room_now = {"name": None}

    def cont(s2: _Sheet) -> None:
        if room_now["name"]:
            s2.text(36, f"CONTINUED - {room_now['name']}", "Helvetica-Bold", 8)
            s2.down(12)

    sh.on_new_page = cont

    def totals_line(label: str, tot: dict) -> None:
        sh.text(50, label, "Helvetica-Bold", 7.5)
        sh.text(tx["TAX"], _m(tot["tax"]), "Helvetica-Bold", right=True)
        sh.text(tx["O&P"], _m(tot["op"]), "Helvetica-Bold", right=True)
        sh.text(tx["RCV"], _m(tot["total"]), "Helvetica-Bold", right=True)
        sh.text(tx["DEPREC."], f"({_m(tot['depreciation'])})", "Helvetica-Bold", right=True)
        sh.text(tx["ACV"], _m(tot["acv"]), "Helvetica-Bold", right=True)

    sums = lambda rows: {k: sum((r[k] for r in rows), D("0.00")) for k in ("tax", "op", "total", "depreciation", "acv")}  # noqa: E731
    for room in S.ROOM_ORDER:
        rows = [r for r in lines if r["room"] == room]
        if not rows:
            continue
        room_now["name"] = None
        sh.need(40)
        sh.down(4)
        sh.text(36, room, "Helvetica-Bold", 9)
        room_now["name"] = room
        sh.down(10)
        sh.text(50, S.ROOM_DIMS[room], "Helvetica", 6.5)
        sh.down(12)
        for r in rows:
            wrapped = _wrap(r["description"], "Helvetica", 7.5, desc_w)
            sh.need(10 * len(wrapped) + 2)
            sh.text(36, f"{r['n']}.")
            sh.text(50, wrapped[0])
            dep = f"<{_m(r['depreciation'])}>" if r["nonrec"] else f"({_m(r['depreciation'])})"
            vals = [f"{r['qty']} {r['unit']}", r["unit_price"], _m(r["tax"]), _m(r["op"]), _m(r["total"]), r["age_life"],
                    r["cond"] or None, f"{r['dep_pct']}%", dep, _m(r["acv"])]
            for (name, x), v in zip(cols, vals):
                if v is not None:
                    sh.text(x, v, right=name != "COND.")
            for extra in wrapped[1:]:
                sh.down(9.5)
                sh.text(50, extra)
            sh.down(11)
        sh.need(14)
        sh.c.setLineWidth(0.3)
        sh.c.line(300, sh.y + 8, 576, sh.y + 8)
        totals_line(f"Totals: {room}", sums(rows))
        sh.down(16)
    room_now["name"] = None
    sh.need(30)
    totals_line(f"Line Item Totals: {est_id}", sums(lines))
    # summary page
    sh._foot()
    sh.c.showPage()
    sh.page += 1
    sh.y = letter[1] - 50
    sh.text(36, f"Summary for Dwelling - {est_id} ({meta['label']})", "Helvetica-Bold", 10)
    sh.down(8)
    sh.text(36, f"Overhead {meta['overhead_pct']}% + Profit {meta['profit_pct']}% = {D(meta['overhead_pct']) + D(meta['profit_pct'])}%", "Helvetica", 7.5)
    sh.down(16)
    summary = [("Line Item Total", t["line_item_total"]), (f"Overhead ({meta['overhead_pct']}%)", t["overhead"]),
               (f"Profit ({meta['profit_pct']}%)", t["profit"]), ("Sales Tax", t["sales_tax"]), ("Replacement Cost Value", t["rcv"]),
               ("Less Depreciation (recoverable)", -t["dep_recoverable"]), ("Less Non-recoverable Depreciation", -t["dep_nonrecoverable"]),
               ("Actual Cash Value", t["acv"]), ("Less Deductible", -t["deductible"]), ("Net Claim", t["net_claim"])]
    for k, v in summary:
        sh.text(50, k, "Helvetica-Bold" if k in ("Replacement Cost Value", "Actual Cash Value", "Net Claim") else "Helvetica", 8)
        sh.text(400, f"({_m(-v)})" if v < 0 else f"${_m(v)}", "Helvetica", 8, right=True)
        sh.down(12)
    sh.down(10)
    sh.text(36, "Depreciation shown in parentheses is recoverable; depreciation shown in angle brackets <...> is non-recoverable.", "Helvetica", 6.5)
    sh.down(9)
    sh.text(36, "An asterisk (*) before a description marks a manual bid.", "Helvetica", 6.5)
    sh.close()
    return {k: str(v) for k, v in t.items()}


# ---------------------------------------------------------------- small claims, emails
def small_claim(folder: Path, cid: str) -> None:
    d = S.SMALL_CLAIMS[cid]
    folder.mkdir(parents=True, exist_ok=True)
    story = [
        Paragraph("PROPERTY LOSS NOTICE (FIRST NOTICE OF LOSS)", H1),
        para(f"{S.CARRIER} - Commercial Property Claims - {S.CARRIER_ADDR}", SMALL), Spacer(1, 8),
        kv([("Notice number", "FNOL-" + cid[4:] + "-01"), ("Claim number", cid), ("Policy number", d["policy_no"]),
            ("Named insured", d["insured_fnol"]), ("Property address (loss location)", d["address"]), ("Date of loss", d["dol"]),
            ("Date reported", d["reported"]), ("Loss type", "Water"), ("Cause of loss (as reported)", d["cause"]),
            ("Estimated amount of loss", money(d["amount"]) + " (insured estimate)"), ("Contact name", d["contact"]),
            ("Phone", d["phone"]), ("Email", d["email"])]),
        Paragraph("Description of loss", H2), kv([("Narrative", d["narrative"])]),
    ]
    build(folder / "fnol.pdf", story, "Property Loss Notice", "FNOL-" + cid[4:] + "-01", S.CARRIER, d["reported"])
    story = [
        para(S.CARRIER, SMALL), Paragraph("COMMERCIAL PROPERTY POLICY - DECLARATIONS", H1),
        kv([("Policy number", d["policy_no"]), ("Named insured", d["insured_policy"]), ("Mailing address", d["address"]),
            ("Policy period", f"From {d['term'][0]} to {d['term'][1]}, 12:01 AM standard time"),
            ("Policy term start", d["term"][0]), ("Policy term end", d["term"][1]), ("Coverage type", "Building + Contents")]),
        Paragraph("Deductibles by peril", H2),
        tbl([["Peril", "Deductible"], ["Water damage", "$10,000"], ["Wind/Hail", "2% of the insured value"], ["All other perils", "$5,000"]],
            [3.0 * inch, 3.8 * inch]),
        Paragraph("Exclusions", H2),
        para("Wear and tear; long-term seepage or repeated leakage over 14 days or more; mold except limited coverage; flood."),
    ]
    build(folder / "policy.pdf", story, "Commercial Property Policy - Declarations", "POL-" + d["policy_no"], S.CARRIER, d["term"][0])


def eml(path: Path, *, subject: str, sender: str, to: str, body: str, attach: tuple[str, bytes] | None, domain: str, sent: datetime) -> None:
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = sender, to, subject
    m["Date"] = format_datetime(sent)
    m["Message-ID"] = make_msgid(idstring=path.stem, domain=domain)
    m.set_content(body)
    if attach:
        m.add_attachment(attach[1], maintype="application", subtype="pdf", filename=attach[0])
    path.write_bytes(m.as_bytes())


# ---------------------------------------------------------------- main
def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    OUT.mkdir(parents=True, exist_ok=True)
    INBOX.mkdir(parents=True, exist_ok=True)
    fnol(OUT / "fnol.pdf")
    policy(OUT / "policy.pdf")
    sov(OUT / "sov.pdf")
    endorsement(OUT / "endorsement_END-03.pdf")
    adjuster_1(OUT / "adjuster_report_1.pdf")
    adjuster_2(OUT / "adjuster_report_2.pdf")
    plumber(OUT / "plumber_report.pdf")
    drying_log(OUT / "drying_log.pdf")
    est = {v: estimate(OUT / f"estimate_{v}.pdf", v) for v in ("v1", "v2")}
    ledger(OUT / "invoice_mitigation.pdf", S.MITIGATION)
    ledger(OUT / "invoice_contractor_A.pdf", S.CONTRACTOR_A)
    ledger(OUT / "invoice_contractor_B.pdf", S.CONTRACTOR_B)
    ledger(OUT / "invoice_engineer.pdf", S.ENGINEER)
    payment_advice(OUT / "payment_advice.pdf")
    sol_doc(OUT / "sol_v1.pdf", "v1")
    sol_doc(OUT / "sol_v2.pdf", "v2")
    settlement_letter(OUT / "settlement_letter.pdf")
    gt = json.loads(json.dumps(S.GROUND_TRUTH, default=str))
    (OUT / "ground_truth.json").write_text(json.dumps(gt, indent=2, ensure_ascii=False), encoding="utf-8")
    for cid in S.SMALL_CLAIMS:
        small_claim(SMALL_OUT / cid, cid)
    # emails
    eml(INBOX / "claim_78500_invoice.eml", subject="Invoice for CLM-78500", sender="Ridgeline Interior Contractors <billing@ridgeline-interiors.example>",
        to="claims@greatlakesmutual.example", domain="ridgeline-interiors.example",
        sent=datetime(2026, 10, 20, 14, 5, tzinfo=timezone.utc),
        body="Hello,\n\nPlease find attached our invoice RI-26-1187 for the interior work at 455 Elm Street, Unit 2, Chicago, IL "
             "(claim CLM-78500, Elmwood Medical Suites LLC).\n\nRegards,\nAccounts Receivable\nRidgeline Interior Contractors, Inc.\n",
        attach=("invoice_contractor_B.pdf", (OUT / "invoice_contractor_B.pdf").read_bytes()))
    unknown = {"vendor": "Windy City HVAC Services", "addr": "4500 S. Archer Avenue, Chicago, IL 60632    (773) 555-0102", "no": "WC-26-0831",
               "date": "2026-10-18", "bill_to": "Property owner", "job": "Chicago, IL",
               "sections": [("SERVICE", [("10/16/26", "HV100", "Emergency HVAC service call", "EA", "1", "275.00"),
                                         ("10/16/26", "HV110", "Technician labor, per hour", "HR", "3", "98.00")])]}
    tmp = OUT.parent / "_unknown_invoice.pdf"
    ledger(tmp, unknown)
    blob = tmp.read_bytes()
    tmp.unlink()
    eml(INBOX / "unknown_claim.eml", subject="Invoice - service call 10/16", sender="Windy City HVAC Services <office@windycity-hvac.example>",
        to="claims@greatlakesmutual.example", domain="windycity-hvac.example", sent=datetime(2026, 10, 18, 16, 40, tzinfo=timezone.utc),
        body="Hi,\n\nAttached is our invoice for the service call last week. Please process payment.\n\nThanks,\nWindy City HVAC Services\n",
        attach=("invoice_WC-26-0831.pdf", blob))
    for f in sorted(OUT.iterdir()):
        print(f"{f.name:34s} {f.stat().st_size / 1024:7.1f} KB")
    print({v: (t["rcv"], t["acv"], t["net_claim"]) for v, t in est.items()})


if __name__ == "__main__":
    main()
