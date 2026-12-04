"""Render the synthetic CLM-78452 document set + scanned variants + eval ground truth.

Run from backend/:  .venv/Scripts/python -m seed.generate_docs
Output: backend/seed/out/CLM-78452/*.pdf and ground_truth.json
"""
from __future__ import annotations

import io
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import fitz  # PyMuPDF
import numpy as np
from PIL import Image, ImageFilter
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from seed import claim_data as C

OUT = Path(__file__).parent / "out" / C.CLAIM["claim_id"]
HAND_FONT = "Hand"
try:
    pdfmetrics.registerFont(TTFont(HAND_FONT, r"C:\Windows\Fonts\Inkfree.ttf"))
except Exception:  # non-Windows fallback
    HAND_FONT = "Helvetica-Oblique"

SS = getSampleStyleSheet()
H1 = ParagraphStyle("h1", parent=SS["Heading1"], fontSize=15, spaceAfter=6)
H2 = ParagraphStyle("h2", parent=SS["Heading2"], fontSize=11.5, spaceBefore=8, spaceAfter=4)
P = ParagraphStyle("p", parent=SS["BodyText"], fontSize=9, leading=12)
SMALL = ParagraphStyle("s", parent=P, fontSize=7.5, leading=9.5, textColor=colors.HexColor("#444444"))
RIGHT = ParagraphStyle("r", parent=P, alignment=TA_RIGHT)
GRID = TableStyle([
    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#888888")),
    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8edf5")),
    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
])


def money(x: Decimal) -> str:
    return f"${x:,.2f}"


def us_date(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%m/%d/%Y")


def long_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return d.strftime("%B ") + str(d.day) + d.strftime(", %Y")


def build(path: Path, story: list, title: str) -> None:
    doc = SimpleDocTemplate(str(path), pagesize=letter, leftMargin=0.7 * inch, rightMargin=0.7 * inch,
                            topMargin=0.6 * inch, bottomMargin=0.6 * inch, title=title)

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.drawString(0.7 * inch, 0.35 * inch, title)
        canvas.drawRightString(letter[0] - 0.7 * inch, 0.35 * inch, f"Page {d.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)


def kv_table(rows, col=(1.9 * inch, 4.9 * inch), value_font=None):
    data = [[Paragraph(f"<b>{k}</b>", P), Paragraph(v if value_font is None else f'<font name="{value_font}" size="11">{v}</font>', P)] for k, v in rows]
    t = Table(data, colWidths=col)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#999999")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f3f5f9"))]))
    return t


# ---------------------------------------------------------------- FNOL
def fnol(path: Path, hand: bool = False) -> None:
    c, hf = C.CLAIM, (HAND_FONT if hand else None)
    box = lambda on: "[X]" if on else "[  ]"  # noqa: E731
    lt = c["loss_type"]
    story = [
        Paragraph("PROPERTY LOSS NOTICE (FIRST NOTICE OF LOSS)", H1),
        Paragraph(f"{c['carrier']} - Commercial Property Claims - Fax (312) 555-0100 - claims@greatlakesmutual.example", SMALL),
        Spacer(1, 8),
        Paragraph("1. Policy and insured", H2),
        kv_table([("Policy number", c["policy_number"]), ("Named insured", c["insured_name"]),
                  ("Mailing address", c["mailing_address"]),
                  ("Property address (loss location)", ", ".join([c["property_address"]["line1"], c["property_address"]["city"], c["property_address"]["state"] + " " + c["property_address"]["postal_code"]])),
                  ("Property type", c["property_type"])], value_font=hf),
        Paragraph("2. Loss details", H2),
        kv_table([("Date of loss", us_date(c["date_of_loss"])), ("Time of loss", c["time_of_loss"] + " AM"),
                  ("Date reported", us_date(c["date_reported"])),
                  ("Loss type", f"{box(lt == 'water')} Water   {box(lt == 'fire')} Fire   {box(lt == 'wind')} Wind   {box(lt == 'hail')} Hail   {box(lt == 'theft')} Theft   {box(False)} Other"),
                  ("Cause of loss (as reported)", c["cause_of_loss"]),
                  ("Estimated amount of loss", money(c["reported_amount"]) + " (insured estimate)"),
                  ("Authorities contacted", c["authorities_contacted"])], value_font=hf),
        Paragraph("3. Description of loss and damage", H2),
        kv_table([("Description", c["description"])], value_font=hf),
        Paragraph("4. Contact", H2),
        kv_table([("Contact name", c["contact_name"]), ("Title", c["contact_role"]), ("Phone", c["contact_phone"]), ("Email", c["contact_email"])], value_font=hf),
        Spacer(1, 10),
        Paragraph("I certify the information above is true to the best of my knowledge.", SMALL),
        kv_table([("Signature", c["contact_name"]), ("Date signed", us_date(c["date_reported"]))], value_font=hf),
    ]
    build(path, story, f"Property Loss Notice - {c['policy_number']}")


# ---------------------------------------------------------------- Policy
def policy(path: Path) -> None:
    p, c = C.POLICY, C.CLAIM
    sched = Table([["Coverage", "Limit of insurance", "Deductible", "Valuation"],
                   ["Building (Location 1)", money(p["limit_building"]), money(p["deductible"]), "Replacement Cost"],
                   ["Business Personal Property (Contents)", money(p["limit_contents"]), "Included above", "Replacement Cost"],
                   ["Total insured limit", money(p["limit_total"]), "per occurrence", ""],
                   ["Business Income", "Not purchased", "-", "-"],
                   ["Fungus, wet rot, bacteria (FM-02)", money(p["mold_sublimit"]) + " sub-limit", "Included above", "-"]],
                  colWidths=[2.4 * inch, 1.6 * inch, 1.3 * inch, 1.5 * inch])
    sched.setStyle(GRID)
    forms = Table([["Form / endorsement", "Title"], ["CP-100 (01/26)", "Commercial Property Coverage Form"]] + [list(e) for e in p["endorsements"]],
                  colWidths=[1.6 * inch, 5.2 * inch])
    forms.setStyle(GRID)
    s = [
        Paragraph(f"{c['carrier']}", SMALL),
        Paragraph("COMMERCIAL PROPERTY POLICY - DECLARATIONS", H1),
        kv_table([("Policy number", p["policy_number"]), ("Named insured", p["named_insured"]), ("Mailing address", c["mailing_address"]),
                  ("Policy period", f"From {long_date(p['period_start'])} to {long_date(p['period_end'])}, 12:01 AM standard time at the insured location"),
                  ("Insured location 1", "123 Lakeview Ave, Chicago, IL 60614 - retail store, joisted masonry, built 2004"),
                  ("Coverage type", p["coverage_type"]), ("Annual premium", "$18,450.00")]),
        Paragraph("Schedule of coverages", H2), sched,
        Paragraph("Forms and endorsements attached", H2), forms,
        Spacer(1, 8), Paragraph("Countersigned by authorized representative: J. Whitman, Underwriting Manager.", SMALL),
        PageBreak(),
        Paragraph("CP-100 COMMERCIAL PROPERTY COVERAGE FORM", H1),
        Paragraph("SECTION A - COVERAGE", H2),
        Paragraph("A.1 We will pay for direct physical loss of or damage to Covered Property at the premises described in the Declarations caused by or resulting from any Covered Cause of Loss.", P),
        Paragraph("A.2 Covered Property includes the Building and Your Business Personal Property, including stock, furniture, fixtures, machinery and equipment, when a Limit of Insurance is shown in the Declarations for that type of property.", P),
        Paragraph("A.3 Covered Causes of Loss means direct physical loss unless the loss is excluded or limited in this policy.", P),
        Paragraph("SECTION B - EXCLUSIONS", H2),
        Paragraph("B.1 We will not pay for loss or damage caused directly or indirectly by any of the following:", P),
        Paragraph("B.1.g Water: (1) flood, surface water, waves, tides, overflow of any body of water; (2) mudslide; (3) water that backs up or overflows from a sewer, drain or sump; (4) underground water pressing on or seeping through foundations, walls or floors.", P),
        Paragraph("B.2 We will not pay for loss or damage caused by or resulting from:", P),
        Paragraph("B.2.d (1) wear and tear; (2) rust, corrosion, decay, deterioration, hidden or latent defect.", P),
        Paragraph("B.2.f Continuous or repeated seepage or leakage of water, or the presence or condensation of humidity, moisture or vapor, that occurs over a period of 14 days or more.", P),
        Paragraph("B.2.k Fungus, wet rot or bacteria, except as provided in endorsement FM-02.", P),
        Paragraph("SECTION C - LIMITS OF INSURANCE", H2),
        Paragraph("C.1 The most we will pay for loss or damage in any one occurrence is the applicable Limit of Insurance shown in the Declarations.", P),
        Paragraph("SECTION D - DEDUCTIBLE", H2),
        Paragraph(f"D.1 In any one occurrence of loss or damage, we will first reduce the amount of loss if required by any Coinsurance Condition or Agreed Value Optional Coverage. If the adjusted amount of loss is less than or equal to the Deductible, we will not pay for that loss. If the adjusted amount of loss exceeds the Deductible, we will then subtract the Deductible ({money(p['deductible'])}) from the adjusted amount of loss.", P),
        Paragraph("SECTION E - LOSS CONDITIONS", H2),
        Paragraph("E.7 Valuation - Replacement Cost. We will not pay on a replacement cost basis for any loss or damage until the lost or damaged property is actually repaired or replaced, and unless the repair or replacement is made as soon as reasonably possible after the loss. Until then we will pay the actual cash value; the difference (recoverable depreciation) is payable when repairs are completed within 180 days.", P),
        Paragraph("E.8 Duties in the event of loss include prompt notice, protecting the property from further damage, and keeping records of expenses for emergency and temporary repairs.", P),
        PageBreak(),
        Paragraph("ENDORSEMENT WD-01 - WATER DAMAGE: SUDDEN AND ACCIDENTAL DISCHARGE", H1),
        Paragraph("This endorsement modifies insurance provided under CP-100.", SMALL),
        Paragraph("1. Covered Causes of Loss include water damage, meaning accidental discharge or leakage of water as the direct result of the breaking apart or cracking of a plumbing, heating, air conditioning or other system or appliance (other than a sump system) that is located on the described premises and contains water.", P),
        Paragraph("2. If loss or damage caused by water damage occurs, we will also pay the cost to tear out and replace any part of the building to repair damage to the system or appliance from which the water escapes. We will not pay the cost to repair any defect that caused the loss.", P),
        Paragraph("3. Emergency water extraction and drying (mitigation) to prevent further damage is included as part of the loss, subject to the Deductible.", P),
        Spacer(1, 10),
        Paragraph("ENDORSEMENT FM-02 - FUNGUS, WET ROT AND BACTERIA: LIMITED COVERAGE", H1),
        Paragraph(f"1. Limited coverage applies to loss or damage by fungus, wet rot or bacteria when it results from a covered water damage loss. The most we will pay is {money(p['mold_sublimit'])} in total in any one policy year, regardless of the number of claims.", P),
        Paragraph("2. This sub-limit includes the cost of removal and testing. It does not increase the Limit of Insurance.", P),
    ]
    build(path, s, f"Commercial Property Policy {p['policy_number']}")


# ---------------------------------------------------------------- Adjuster report
def adjuster(path: Path) -> None:
    a, c = C.ADJUSTER, C.CLAIM
    inv = Table([["ID", "Component", "Location", "Damage observed", "Severity", "Measured", "Photos"]] +
                [[d["id"], Paragraph(d["component"], SMALL), Paragraph(d["location"], SMALL), Paragraph(d["damage_type"], SMALL), d["severity"], d["measured"], ", ".join(d["photos"])] for d in C.DAMAGE_ITEMS],
                colWidths=[0.55 * inch, 1.3 * inch, 1.15 * inch, 1.45 * inch, 0.7 * inch, 0.95 * inch, 0.7 * inch])
    inv.setStyle(GRID)
    photos = Table([["Photo", "Description"],
                    ["P-01", "East wall, sales floor - wet drywall, tide line approx. 4 ft"],
                    ["P-02", "East wall base - swollen baseboard and drywall"],
                    ["P-03", "Stockroom ceiling - stained and sagging tiles"],
                    ["P-04", "Sales floor - cupped LVP planks"],
                    ["P-05", "Gondola shelving bases - swollen particleboard"],
                    ["P-06", "Checkout counter and POS terminals - water intrusion"],
                    ["P-07", "Stockroom - wet cartons and stock"],
                    ["P-08", "Office ceiling tile - old dry ring stain (pre-existing)"],
                    ["P-09", "Utility room - failed copper supply fitting (cause)"]], colWidths=[0.7 * inch, 6.1 * inch])
    photos.setStyle(GRID)
    s = [
        Paragraph(f"{a['organization']} - Independent Adjusters", SMALL),
        Paragraph("FIELD ADJUSTER REPORT", H1),
        kv_table([("Claim number", c["claim_id"]), ("Insured", c["insured_name"]), ("Policy number", c["policy_number"]),
                  ("Loss location", "123 Lakeview Ave, Chicago, IL 60614"), ("Date of loss", long_date(c["date_of_loss"])),
                  ("Adjuster", f"{a['adjuster_name']}, {a['organization']}"), ("Inspection date", long_date(a["inspection_date"])),
                  ("Inspection method", a["inspection_method"])]),
        Paragraph("1. Cause and origin", H2),
        Paragraph(f"Cause of loss: {a['cause_of_loss']}. The failed fitting was retained by the insured. Moisture readings in the utility room and along the east wall were elevated (saturated) on the inspection date, consistent with a recent sudden discharge rather than long-term seepage.", P),
        Paragraph("2. Findings", H2),
        Paragraph(f"Damage scope: {a['damage_scope']}. Compared with the first notice of loss, the scope is expanded: three POS terminals at the checkout counter were found water damaged and were not listed in the original notice.", P),
        Paragraph(f"Pre-existing damage: {a['pre_existing']}.", P),
        Paragraph(f"Further investigation: {a['further_investigation']}.", P),
        Paragraph("3. Damage inventory", H2), inv,
        Paragraph("4. Recommended repair scope", H2),
        Paragraph("Remove and replace wet drywall to 4 ft and baseboards on the east wall, replace stockroom ceiling tiles, remove and replace 1,200 SF of LVP flooring with underlayment, replace 14 gondola shelving units, the checkout counter and three POS terminals, and replace damaged stock per the insured's inventory schedule. Continue drying until readings reach dry standard.", P),
        Paragraph("5. Reserve recommendation", H2),
        kv_table([("Recommended reserve (indemnity)", money(a["recommended_reserve"])), ("Expense reserve", money(a["expense_reserve"])),
                  ("Basis", "Preliminary contractor estimate and inventory schedule; subject to coverage review")]),
        Paragraph("6. Assumptions and limitations", H2),
        Paragraph("Findings are based on visible conditions and moisture readings on the inspection date. Concealed damage behind cabinetry was not inspected. Coverage determinations are reserved to the carrier.", P),
        Paragraph("7. Photo log", H2), photos,
    ]
    build(path, s, f"Field Adjuster Report - {c['claim_id']}")


# ---------------------------------------------------------------- Estimates
def estimate(path: Path, key: str) -> None:
    e, c = C.ESTIMATES[key], C.CLAIM
    t = C.estimate_totals(e["lines"])
    rows = [["#", "Description", "Qty", "Unit", "Unit price", "Total (RCV)", "Dep %", "Depreciation", "ACV"]]
    style = list(GRID.getCommands())
    for sec, name in C.SECTIONS.items():
        sec_lines = [l for l in e["lines"] if l.section == sec]
        if not sec_lines:
            continue
        rows.append([sec, name.upper(), "", "", "", "", "", "", ""])
        style.append(("BACKGROUND", (0, len(rows) - 1), (-1, len(rows) - 1), colors.HexColor("#f6f6f6")))
        style.append(("FONTNAME", (0, len(rows) - 1), (-1, len(rows) - 1), "Helvetica-Bold"))
        for l in sec_lines:
            rows.append([l.code, Paragraph(l.description, SMALL), f"{l.qty:,}", l.unit, money(l.unit_price), money(l.total),
                         f"{l.dep_pct:.0f}%", money(l.depreciation), money(l.acv)])
    tbl = Table(rows, colWidths=[0.35 * inch, 2.15 * inch, 0.55 * inch, 0.5 * inch, 0.75 * inch, 0.8 * inch, 0.45 * inch, 0.75 * inch, 0.8 * inch], repeatRows=1)
    style += [("ALIGN", (2, 1), (-1, -1), "RIGHT"), ("FONTSIZE", (0, 0), (-1, -1), 7.5)]
    tbl.setStyle(TableStyle(style))
    summ = Table([["Line item total", money(t["line_total"])],
                  ["Overhead (10%) and profit (10%) on sections B, C, F", money(t["overhead_profit"])],
                  ["Replacement cost value (RCV)", money(t["rcv"])],
                  ["Less depreciation (recoverable)", f"({money(t['depreciation'])})"],
                  ["Actual cash value (ACV)", money(t["acv"])]], colWidths=[4.6 * inch, 1.6 * inch])
    summ.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey), ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                              ("FONTNAME", (0, 2), (-1, 2), "Helvetica-Bold"), ("FONTNAME", (0, 4), (-1, 4), "Helvetica-Bold")]))
    s = [
        Paragraph(f"{C.CONTRACTOR['name']} - {C.CONTRACTOR['address']} - {C.CONTRACTOR['phone']} - License {C.CONTRACTOR['license']}", SMALL),
        Paragraph("REPAIR ESTIMATE", H1),
        kv_table([("Estimate ID", e["estimate_id"]), ("Version", f"{e['version']} ({'revised' if e['version'] > 1 else 'initial'})"),
                  ("Estimate date", long_date(e["date"])), ("Claim number", c["claim_id"]), ("Insured", c["insured_name"]),
                  ("Property", "123 Lakeview Ave, Chicago, IL 60614"), ("Prepared by", f"{C.CONTRACTOR['name']} for {c['carrier']}")]),
        Spacer(1, 8), tbl, Spacer(1, 8), summ, Spacer(1, 6),
        Paragraph("Unit prices include applicable sales tax. Depreciation is recoverable upon completion of repairs per policy E.7.", SMALL),
    ]
    build(path, s, f"Estimate {e['estimate_id']} v{e['version']}")


# ---------------------------------------------------------------- Invoices
def invoice(path: Path, inv: dict) -> None:
    v, c = inv["vendor"], C.CLAIM
    rows = [["#", "Description", "Qty", "Unit", "Unit price", "Amount"]]
    for i, l in enumerate(inv["lines"], 1):
        rows.append([str(i), Paragraph(l.description, SMALL), f"{l.qty:,}", l.unit, money(l.unit_price), money(l.total)])
    tbl = Table(rows, colWidths=[0.35 * inch, 3.3 * inch, 0.7 * inch, 0.6 * inch, 0.9 * inch, 1.0 * inch], repeatRows=1)
    tbl.setStyle(TableStyle(list(GRID.getCommands()) + [("ALIGN", (2, 1), (-1, -1), "RIGHT")]))
    total = C.invoice_total(inv)
    tot = Table([["Subtotal", money(total)], ["Sales tax", money(Decimal("0.00"))], ["TOTAL DUE", money(total)]], colWidths=[1.6 * inch, 1.2 * inch], hAlign="RIGHT")
    tot.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey), ("ALIGN", (1, 0), (1, -1), "RIGHT"), ("FONTNAME", (0, 2), (-1, 2), "Helvetica-Bold")]))
    s = [
        Paragraph(v["name"], H1), Paragraph(f"{v['address']} - {v['phone']}", SMALL), Spacer(1, 6),
        Paragraph("INVOICE", H2),
        kv_table([("Invoice number", inv["invoice_number"]), ("Invoice date", long_date(inv["date"])),
                  ("Bill to", f"{c['insured_name']}, 123 Lakeview Ave, Chicago, IL 60614"),
                  ("Insurance claim", f"{c['claim_id']} / Policy {c['policy_number']}"), ("Terms", "Net 30")]),
        Spacer(1, 8), tbl, Spacer(1, 6), tot, Spacer(1, 10),
        Paragraph("Please reference the invoice number with payment. Thank you for your business.", SMALL),
    ]
    build(path, s, f"{v['name']} invoice {inv['invoice_number']}")


def payment_advice(path: Path) -> None:
    p, c = C.PRIOR_PAYMENTS[0], C.CLAIM
    s = [Paragraph(c["carrier"], SMALL), Paragraph("PAYMENT ADVICE", H1),
         kv_table([("Payment reference", p["payment_ref"]), ("Payment date", long_date(p["date"])), ("Payment type", p["type"]),
                   ("Amount", money(p["amount"])), ("Payee", c["insured_name"]), ("Claim", c["claim_id"]), ("Policy", c["policy_number"]),
                   ("Status", "Paid - cleared by bank on " + long_date("2026-03-23"))]),
         Spacer(1, 8), Paragraph("This advance is applied against the final settlement of the claim.", P)]
    build(path, s, f"Payment advice {p['payment_ref']}")


# ---------------------------------------------------------------- scanned variants
def scanned_copy(src: Path, dst: Path, seed: int, angle: float, photo: bool = False) -> None:
    rng = np.random.default_rng(seed)
    pdf = fitz.open(src)
    out = fitz.open()
    for page in pdf:
        pix = page.get_pixmap(dpi=200, colorspace=fitz.csGRAY)
        img = Image.frombytes("L", (pix.width, pix.height), pix.samples)
        img = img.rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor=238)
        arr = np.asarray(img).astype(np.float32)
        h, w = arr.shape
        yy, xx = np.mgrid[0:h, 0:w]
        light = 1.0 - (0.10 if photo else 0.04) * (((xx - w * 0.3) / w) ** 2 + ((yy - h * 0.4) / h) ** 2)  # uneven lighting
        arr = arr * light + rng.normal(0, 9 if photo else 6, arr.shape)
        img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.9 if photo else 0.6))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=50 if photo else 62)
        pg = out.new_page(width=page.rect.width * (w / pix.width), height=page.rect.height * (h / pix.height))
        pg.insert_image(pg.rect, stream=buf.getvalue())
    out.save(dst, deflate=True)


# ---------------------------------------------------------------- ground truth
def ground_truth() -> dict:
    c, p, a = C.CLAIM, C.POLICY, C.ADJUSTER
    t2, t1 = C.estimate_totals(C.ESTIMATES["v2"]["lines"]), C.estimate_totals(C.ESTIMATES["v1"]["lines"])
    s = lambda x: str(x)  # noqa: E731
    fnol_fields = {"policy_number": c["policy_number"], "insured_name": c["insured_name"],
                   "property_address": "123 Lakeview Ave, Chicago, IL 60614", "date_of_loss": c["date_of_loss"],
                   "date_reported": c["date_reported"], "loss_type": c["loss_type"], "cause_of_loss": c["cause_of_loss"],
                   "reported_amount": s(c["reported_amount"]), "contact_name": c["contact_name"],
                   "contact_phone": c["contact_phone"], "contact_email": c["contact_email"]}

    def est(key, t):
        e = C.ESTIMATES[key]
        return {"estimate_id": e["estimate_id"], "version": e["version"], "estimate_date": e["date"], "vendor": C.CONTRACTOR["name"],
                "rcv": s(t["rcv"]), "depreciation": s(t["depreciation"]), "acv": s(t["acv"]), "overhead_profit": s(t["overhead_profit"]),
                "line_items": [{"code": l.code, "description": l.description, "qty": s(l.qty), "unit": l.unit, "unit_price": s(l.unit_price), "total": s(l.total)} for l in e["lines"]]}

    docs = [
        {"file": "fnol.pdf", "doc_type": "fnol", "fields": fnol_fields},
        {"file": "fnol_scanned.pdf", "doc_type": "fnol", "fields": fnol_fields, "scanned": True},
        {"file": "policy.pdf", "doc_type": "policy", "fields": {
            "policy_number": p["policy_number"], "named_insured": p["named_insured"], "period_start": p["period_start"], "period_end": p["period_end"],
            "limit_building": s(p["limit_building"]), "limit_contents": s(p["limit_contents"]), "deductible": s(p["deductible"]),
            "mold_sublimit": s(p["mold_sublimit"])}},
        {"file": "adjuster_report.pdf", "doc_type": "adjuster_report", "fields": {
            "adjuster_name": a["adjuster_name"], "organization": a["organization"], "inspection_date": a["inspection_date"],
            "cause_of_loss": "Pipe burst", "recommended_reserve": s(a["recommended_reserve"]),
            "expense_reserve": s(a["expense_reserve"]), "loss_location": "123 Lakeview Ave, Chicago, IL 60614",
            "date_of_loss": C.CLAIM["date_of_loss"]},
            "damage_items": [{k: d[k] for k in ("id", "component", "location", "severity", "measured")} for d in C.DAMAGE_ITEMS]},
        {"file": "estimate_v1.pdf", "doc_type": "estimate", "fields": {k: v for k, v in est("v1", t1).items() if k != "line_items"}, "line_items": est("v1", t1)["line_items"]},
        {"file": "estimate_v2.pdf", "doc_type": "estimate", "fields": {k: v for k, v in est("v2", t2).items() if k != "line_items"}, "line_items": est("v2", t2)["line_items"]},
        {"file": "payment_advice.pdf", "doc_type": "correspondence", "fields": {"payment_ref": "PAY-77105", "amount": "10000.00", "payment_date": "2026-03-20"}},
    ]
    for inv in C.INVOICES:
        f = {"invoice_number": inv["invoice_number"], "vendor": inv["vendor"]["name"], "invoice_date": inv["date"], "total": s(C.invoice_total(inv))}
        li = [{"description": l.description, "qty": s(l.qty), "unit": l.unit, "unit_price": s(l.unit_price), "total": s(l.total)} for l in inv["lines"]]
        docs.append({"file": inv["file"], "doc_type": "invoice", "fields": f, "line_items": li})
        if inv["invoice_number"] == "INV-S-88231":
            docs.append({"file": "invoice_midwest_INV-S-88231_photo.pdf", "doc_type": "invoice", "fields": f, "line_items": li, "scanned": True})
    return {"claim_id": c["claim_id"], "documents": docs,
            "expected": {"leakage": {k: s(v) for k, v in C.leakage().items()}, "settlement": {k: s(v) for k, v in C.settlement().items()}}}


# ---------------------------------------------------------------- FNOL fixtures (vision/fnol.py, classify-v3)
# A separate set with its own answer key (out/FNOL/fnol_fixtures.json), so the 12-document eval above is unchanged:
# the four forms a first notice of loss takes in real claim files, and four documents that only look like one.
# Everything here is made up: names, numbers, addresses and companies.
FNOL_OUT = Path(__file__).parent / "out" / "FNOL"
FX = {"insured": "Harbor Point Bakery LLC", "policy": "CPP-2041187", "claim": "NM-26-004471",
      "address": "4410 W Irving Park Rd, Chicago, IL 60641", "carrier": "Northline Mutual Insurance",
      "loss_date": "04/12/2026", "reported": "04/13/2026", "contact": "Dana Ortiz", "phone": "(312) 555-0187",
      "cause": "Frozen sprinkler branch line burst above the kitchen",
      "description": "Water came through the kitchen ceiling and spread to the front of house. Ceiling tiles, "
                     "drywall and the vinyl floor are wet; the walk-in cooler was moved."}


def _grid(rows, widths):
    t = Table([[Paragraph(str(c), P) for c in r] for r in rows], colWidths=widths)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.6, colors.HexColor("#666666")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("FONTSIZE", (0, 0), (-1, -1), 8.5)]))
    return t


def fx_loss_notice_form(path: Path) -> None:
    """A property loss notice form: capitals, boxes, ticked kind of loss."""
    s = [Paragraph("PROPERTY LOSS NOTICE", H1), Paragraph(f"DATE (MM/DD/YYYY): {FX['reported']}", SMALL), Spacer(1, 6),
         _grid([["AGENCY", "Lakeshore Brokers, 200 N LaSalle St, Chicago, IL 60601"],
                ["CARRIER", FX["carrier"]], ["POLICY NUMBER", FX["policy"]],
                ["NAME OF INSURED", FX["insured"]], ["MAILING ADDRESS", FX["address"]]], (1.9 * inch, 4.9 * inch)),
         Spacer(1, 6), Paragraph("LOSS", H2),
         _grid([["DATE OF LOSS AND TIME", f"{FX['loss_date']} 06:40 AM"], ["LOCATION OF LOSS", FX["address"]],
                ["KIND OF LOSS", "[ ] FIRE  [X] WATER  [ ] WIND  [ ] HAIL  [ ] THEFT  [ ] OTHER"],
                ["DESCRIPTION OF LOSS & DAMAGE", FX["description"]],
                ["POLICE OR FIRE DEPARTMENT CONTACTED", "Chicago Fire Department, report 26-118842"],
                ["ESTIMATED AMOUNT OF LOSS", "$48,000.00 (insured's estimate)"]], (1.9 * inch, 4.9 * inch)),
         Spacer(1, 6), Paragraph("CONTACT", H2),
         _grid([["CONTACT NAME", f"{FX['contact']}, property manager"], ["PHONE", FX["phone"]],
                ["REPORTED BY", "Marcus Lee, Lakeshore Brokers"], ["REPORTED TO", f"{FX['carrier']} claims, by email"]],
               (1.9 * inch, 4.9 * inch))]
    build(path, s, "Property loss notice")


def fx_carrier_report(path: Path, title: str = "Claims intake") -> None:
    """A carrier's first notice report (2 pages): the intake screen printed."""
    s = [Paragraph(f"{FX['carrier']} - Claims Intake", SMALL), Paragraph("FIRST NOTICE OF LOSS REPORT", H1),
         kv_table([("Claim number", FX["claim"]), ("Date reported", FX["reported"]), ("Reported by", f"{FX['contact']} (property manager)"),
                   ("Policy number", FX["policy"]), ("Insured", FX["insured"]), ("Loss date", FX["loss_date"]),
                   ("Loss time", "6:40 AM"), ("Cause of loss", FX["cause"]), ("Loss location", FX["address"]),
                   ("Loss description", FX["description"]), ("Insured contact", f"{FX['contact']}, {FX['phone']}")]),
         PageBreak(), Paragraph("Intake notes", H2),
         Paragraph("Caller confirmed the water is shut off and a mitigation company is on site. The insured asks for an "
                   "adjuster visit this week. No injuries reported.", P),
         Paragraph("Assignment: a field adjuster is assigned within one business day.", P)]
    build(path, s, title)


def fx_email(path: Path) -> None:
    """An email from the broker reporting the loss (no attachments)."""
    from email.message import EmailMessage
    from email.utils import format_datetime
    from datetime import datetime, timezone

    m = EmailMessage()
    m["From"] = "Marcus Lee <mlee@lakeshore-brokers.example>"
    m["To"] = "Northline Claims <newclaims@northline.example>"
    m["Subject"] = "New claim - water loss at 4410 W Irving Park Rd"
    m["Date"] = format_datetime(datetime(2026, 4, 13, 8, 5, tzinfo=timezone.utc))
    m.set_content(f"Hello Claims Team,\n\nWe would like to report a new claim on behalf of our insured, {FX['insured']} "
                  f"(policy {FX['policy']}).\n\nDate of loss: April 12, 2026, about 6:40 AM\nLoss location: {FX['address']}\n"
                  f"Cause of loss: {FX['cause'].lower()}\nWhat happened: {FX['description']}\n"
                  f"On site: {FX['contact']}, {FX['phone']}\n\nPlease open a claim and send us the claim number.\n\n"
                  "Thank you,\nMarcus Lee\nLakeshore Brokers\n")
    path.write_bytes(bytes(m))


def fx_letter(path: Path, sender: str, subject: str, opening: str, body: list[str]) -> None:
    s = [Paragraph(f"<b>{sender}</b>", P), Paragraph("100 W Monroe St, Chicago, IL 60603", SMALL), Spacer(1, 10),
         Paragraph("April 20, 2026", P), Spacer(1, 8), Paragraph(f"<b>{subject}</b>", P), Spacer(1, 8), Paragraph(opening, P)]
    s += [Paragraph(b, P) for b in body] + [Spacer(1, 10), Paragraph("Sincerely,", P), Paragraph("Jordan Pike", P)]
    build(path, s, subject[:60])


def fx_estimate(path: Path) -> None:
    rows = [["Code", "Description", "Qty", "Unit", "Unit price", "Total"],
            ["W1", "Water extraction - kitchen", "620", "SF", "$1.10", "$682.00"],
            ["W2", "Air mover (per 24 hr)", "18", "EA", "$32.00", "$576.00"],
            ["C1", "Remove and replace ceiling tile", "640", "SF", "$4.85", "$3,104.00"],
            ["F1", "Vinyl plank flooring", "520", "SF", "$7.25", "$3,770.00"]]
    s = [Paragraph("Ridgeline Restoration Inc.", SMALL), Paragraph("ESTIMATE", H1),
         kv_table([("Estimate number", "RR-26-0412"), ("Insured", FX["insured"]), ("Claim", FX["claim"])]), Spacer(1, 6),
         _grid(rows, (0.5 * inch, 2.9 * inch, 0.6 * inch, 0.5 * inch, 1.0 * inch, 1.2 * inch)), PageBreak(),
         Paragraph("Estimate totals", H2), kv_table([("RCV", "$8,132.00"), ("Depreciation", "$0.00"), ("ACV", "$8,132.00")])]
    build(path, s, "Estimate RR-26-0412")


def fx_invoice(path: Path) -> None:
    s = [Paragraph("Rapid Dry Services", SMALL), Paragraph("INVOICE", H1),
         kv_table([("Invoice number", "RD-55180"), ("Bill to", FX["insured"]), ("Invoice date", "04/16/2026")]), Spacer(1, 6),
         _grid([["Description", "Qty", "Unit price", "Total"], ["Emergency water extraction", "1", "$1,450.00", "$1,450.00"],
                ["Dehumidifier rental (3 days)", "3", "$125.00", "$375.00"]], (3.4 * inch, 0.6 * inch, 1.2 * inch, 1.2 * inch)),
         PageBreak(), Paragraph("Payment terms", H2), Paragraph("Amount due: $1,825.00 within 30 days.", P)]
    build(path, s, "Invoice RD-55180")


def fx_adjuster_status(path: Path) -> None:
    """A field adjuster's status report whose page 2 has a section about the first notice: not a first notice."""
    s = [Paragraph("FIELD ADJUSTER STATUS REPORT", H1),
         kv_table([("Claim number", FX["claim"]), ("Insured", FX["insured"]), ("Date of loss", FX["loss_date"]),
                   ("Date reported", FX["reported"]), ("Cause of loss", FX["cause"]), ("Loss location", FX["address"])]),
         Paragraph("Inspection completed on 04/15/2026 with the property manager.", P), PageBreak(),
         Paragraph("First Notice of Loss", H2),
         Paragraph("The broker emailed the carrier the morning after the loss, and the claim was set up the same day. The "
                   "account given at intake matches what was seen on site.", P),
         Paragraph("Scope observed", H2), Paragraph("Kitchen ceiling, front-of-house flooring and the walk-in cooler pad.", P),
         PageBreak(), Paragraph("Recommendations", H2), Paragraph("Reserve at $52,000 pending the contractor's estimate.", P)]
    build(path, s, "Field adjuster status report")


def fx_policy_page(path: Path) -> None:
    """A policy's loss conditions with claim reporting instructions: not a first notice."""
    s = [Paragraph("COMMERCIAL PROPERTY POLICY", H1), Paragraph("E. LOSS CONDITIONS", H2),
         Paragraph("3. Duties In The Event Of Loss Or Damage. You must see that the following are done: (1) Notify the "
                   "police if a law may have been broken. (2) Give us prompt notice of the loss or damage, including a "
                   "description of the property involved. (3) As soon as possible, give us a description of how, when and "
                   "where the loss or damage occurred.", P),
         Paragraph("HOW TO REPORT A CLAIM", H2),
         Paragraph("To report a claim, call 1-800-555-0142 or email newclaims@northline.example. Have your policy "
                   "number, the date of loss, the loss location and a description of the damage ready.", P)]
    build(path, s, "Commercial property policy - loss conditions")


def fnol_fixtures(out: Path = FNOL_OUT) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    fx_loss_notice_form(out / "fnol_loss_notice_form.pdf")
    fx_carrier_report(out / "fnol_carrier_report.pdf")
    fx_email(out / "fnol_email.eml")
    parts = out / "_parts"
    parts.mkdir(exist_ok=True)
    fx_letter(parts / "a.pdf", "Lakeshore Brokers", f"Re: {FX['insured']} - claim documents",
              "Dear Claims Team,", ["Enclosed please find the intake report, the contractor's estimate and the invoice for "
                                    "the emergency services, for your file."])
    fx_carrier_report(parts / "b.pdf")
    fx_estimate(parts / "c.pdf")
    fx_invoice(parts / "d.pdf")
    packet = fitz.open()
    for name in ("a", "b", "c", "d"):
        with fitz.open(parts / f"{name}.pdf") as part:
            packet.insert_pdf(part)
    packet.save(out / "packet_with_fnol.pdf")
    packet.close()
    for f in parts.iterdir():
        f.unlink()
    parts.rmdir()
    fx_letter(out / "neg_cover_letter.pdf", "Ridgeline Restoration Inc.",
              f"Re: Claim {FX['claim']} - Date of Loss {FX['loss_date']} - Repair estimate", "Dear Ms. Ortiz,",
              [f"Enclosed is our estimate for the water damage repairs at {FX['address']}. The date of loss was April 12, "
               "2026, and our crew has been on site since April 13.", "Please call us with any questions about the scope."])
    fx_letter(out / "neg_acknowledgement.pdf", FX["carrier"],
              f"Re: Acknowledgement of your notice of loss - Claim {FX['claim']}", f"Dear {FX['insured']},",
              [f"We have received your notice of loss for the water damage on April 12, 2026. Date of loss: {FX['loss_date']}. "
               f"Loss location: {FX['address']}.", "An adjuster will contact you within one business day."])
    fx_adjuster_status(out / "neg_adjuster_status.pdf")
    fx_policy_page(out / "neg_policy_reporting.pdf")
    key = {"version": "fnol-fixtures-1", "fixtures": [
        {"file": "fnol_loss_notice_form.pdf", "fnol": True, "doc_type": "fnol", "form": "loss notice form"},
        {"file": "fnol_carrier_report.pdf", "fnol": True, "doc_type": "fnol", "form": "carrier FNOL report"},
        {"file": "fnol_email.eml", "fnol": True, "doc_type": "fnol", "form": "email reporting the loss"},
        {"file": "packet_with_fnol.pdf", "fnol": True, "doc_type": "packet", "form": "FNOL pages in a bigger PDF",
         "fnol_pages": [2, 3]},
        {"file": "neg_cover_letter.pdf", "fnol": False, "doc_type": "correspondence"},
        {"file": "neg_acknowledgement.pdf", "fnol": False, "doc_type": "correspondence"},
        {"file": "neg_adjuster_status.pdf", "fnol": False, "doc_type": "adjuster_report"},
        {"file": "neg_policy_reporting.pdf", "fnol": False, "doc_type": "policy"}]}
    (out / "fnol_fixtures.json").write_text(json.dumps(key, indent=2), encoding="utf-8")
    return key


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    fnol(OUT / "fnol.pdf")
    fnol(OUT / "_fnol_hand.pdf", hand=True)
    scanned_copy(OUT / "_fnol_hand.pdf", OUT / "fnol_scanned.pdf", seed=7, angle=0.8)
    (OUT / "_fnol_hand.pdf").unlink()
    policy(OUT / "policy.pdf")
    adjuster(OUT / "adjuster_report.pdf")
    estimate(OUT / "estimate_v1.pdf", "v1")
    estimate(OUT / "estimate_v2.pdf", "v2")
    for inv in C.INVOICES:
        invoice(OUT / inv["file"], inv)
    scanned_copy(OUT / "invoice_midwest_INV-S-88231.pdf", OUT / "invoice_midwest_INV-S-88231_photo.pdf", seed=11, angle=-2.2, photo=True)
    payment_advice(OUT / "payment_advice.pdf")
    (OUT / "ground_truth.json").write_text(json.dumps(ground_truth(), indent=2), encoding="utf-8")
    for f in sorted(OUT.iterdir()):
        print(f"{f.name:45s} {f.stat().st_size / 1024:8.1f} KB")
    fnol_fixtures()
    print(f"FNOL fixtures: {len(list(FNOL_OUT.iterdir())) - 1} files in {FNOL_OUT.name}/ (answer key fnol_fixtures.json)")



# ================================================================ tables set (14 Nov 2026)
# Line-item tables shaped like the real files that took hours (CLM-90009): Xactimate-style estimates in both column
# layouts (RCV / ACV with depreciation, and remove / replace), a multi-page invoice ledger with dates and sections,
# and a scan of the first estimate. Every name and amount is made up. `python -m seed.generate_docs --set tables`
# writes backend/seed/out/TABLES/*.pdf and ground_truth.json (`python -m app.eval --set tables` scores them).
TABLES_OUT = Path(__file__).parent / "out" / "TABLES"
CENT = Decimal("0.01")


def _q(x) -> Decimal:
    return Decimal(x).quantize(CENT)


def _m(x: Decimal) -> str:
    return f"{x:,.2f}"


def _wrap(text: str, font: str, size: float, width: float) -> list[str]:
    out, cur = [], ""
    for w in text.split():
        t = f"{cur} {w}".strip()
        if pdfmetrics.stringWidth(t, font, size) <= width or not cur:
            cur = t
        else:
            out.append(cur)
            cur = w
    return out + ([cur] if cur else [])


class _Sheet:
    """A canvas that writes rows top to bottom and starts a new page (header repeated) when it runs out of room."""

    def __init__(self, path: Path, title: str, footer: str, header):
        from reportlab.pdfgen import canvas

        self.c = canvas.Canvas(str(path), pagesize=letter)
        self.c.setTitle(title)
        self.footer, self.header, self.page, self.y = footer, header, 1, letter[1] - 40
        self.on_new_page = None

    def _foot(self) -> None:
        self.c.setFont("Helvetica", 7)
        self.c.drawString(36, 28, self.footer)
        self.c.drawRightString(letter[0] - 36, 28, f"Page: {self.page}")

    def need(self, h: float) -> None:
        if self.y - h < 50:
            self._foot()
            self.c.showPage()
            self.page += 1
            self.y = letter[1] - 40
            self.header(self)
            if self.on_new_page:
                self.on_new_page(self)

    def text(self, x: float, s: str, font: str = "Helvetica", size: float = 7.5, right: bool = False) -> None:
        self.c.setFont(font, size)
        (self.c.drawRightString if right else self.c.drawString)(x, self.y, s)

    def down(self, h: float) -> None:
        self.y -= h

    def close(self) -> None:
        self._foot()
        self.c.save()


IN = '"'  # the inch mark in descriptions
XACT_ROOMS = [
    ("Kitchen", "Height: 8'    352.00 SF Walls    120.00 SF Ceiling    472.00 SF Walls & Ceiling    120.00 SF Floor", [
        (f"Remove Drywall - 1/2{IN} - hung, taped, floated, ready for paint, wet and below flood cut line", "96.00", "SF", "0.52", 0, 0, 25, "", False),
        (f"Drywall - 1/2{IN} - hung, taped, floated, ready for paint", "96.00", "SF", "2.31", 1, 4, 25, "Avg.", False),
        ("Seal/prime then paint the walls (2 coats)", "352.00", "SF", "1.08", 1, 4, 15, "Avg.", False),
        (f"Baseboard - 3 1/4{IN} MDF", "44.00", "LF", "3.97", 1, 8, 25, "Avg.", False),
        ("Paint baseboard - two coats", "44.00", "LF", "1.42", 1, 8, 15, "Avg.", False),
        ("Base cabinetry - lower (base) units, detach & reset including plumbing reconnection", "12.00", "LF", "61.25", 0, 0, 1, "", False),
        ("Vinyl floor covering (sheet goods)", "120.00", "SF", "4.66", 1, 6, 20, "Avg.", True),
    ]),
    ("Laundry Room", "Height: 8'    224.00 SF Walls    48.00 SF Ceiling    272.00 SF Walls & Ceiling    48.00 SF Floor", [
        (f"Remove Drywall - 1/2{IN} - hung, taped, floated, ready for paint", "64.00", "SF", "0.52", 0, 0, 25, "", False),
        (f"Drywall - 1/2{IN} - hung, taped, floated, ready for paint", "64.00", "SF", "2.31", 1, 4, 25, "Avg.", False),
        ("Seal/prime then paint the walls (2 coats)", "224.00", "SF", "1.08", 1, 4, 15, "Avg.", False),
        ("Washing machine - remove & reset", "1.00", "EA", "48.36", 0, 0, 1, "", False),
        ("Dryer - remove & reset", "1.00", "EA", "39.72", 0, 0, 1, "", False),
    ]),
    ("Hallway", "Height: 8'    288.00 SF Walls    54.00 SF Ceiling    342.00 SF Walls & Ceiling    54.00 SF Floor", [
        ("Remove Carpet pad", "54.00", "SF", "0.29", 0, 0, 10, "", False),
        ("Carpet pad - 8 lb. rebond", "54.00", "SF", "0.78", 1, 3, 10, "Avg.", False),
        ("Carpet - mid grade, including tack strip, seaming and stretching to the adjoining rooms", "60.00", "SF", "3.61", 1, 3, 10, "Avg.", False),
        ("Seal/prime then paint the walls (2 coats)", "288.00", "SF", "1.08", 1, 4, 15, "Avg.", False),
        (f"Baseboard - 3 1/4{IN} MDF", "36.00", "LF", "3.97", 1, 8, 25, "Avg.", False),
    ]),
    ("Bedroom 2", "Height: 8'    384.00 SF Walls    144.00 SF Ceiling    528.00 SF Walls & Ceiling    144.00 SF Floor", [
        ("Remove Carpet", "144.00", "SF", "0.37", 0, 0, 10, "", False),
        ("Remove Carpet pad", "144.00", "SF", "0.29", 0, 0, 10, "", False),
        ("Carpet pad - 8 lb. rebond", "144.00", "SF", "0.78", 1, 3, 10, "Avg.", False),
        ("Carpet - mid grade, including tack strip, seaming and stretching", "158.00", "SF", "3.61", 1, 3, 10, "Avg.", False),
        ("Seal the walls w/anti-microbial coating (1 coat)", "384.00", "SF", "0.41", 1, 0, 1, "", False),
        ("Seal/prime then paint the walls (2 coats)", "384.00", "SF", "1.08", 1, 4, 15, "Avg.", False),
        ("Closet shelf and rod - detach & reset", "6.00", "LF", "9.85", 0, 0, 1, "", False),
        ("Final cleaning - construction - Residential", "144.00", "SF", "0.27", 0, 0, 1, "", False),
    ]),
    ("Main Level Bath", "Height: 8'    192.00 SF Walls    40.00 SF Ceiling    232.00 SF Walls & Ceiling    40.00 SF Floor", [
        ("Vanity - detach & reset", "1.00", "EA", "142.88", 0, 0, 1, "", False),
        ("Toilet - detach & reset", "1.00", "EA", "196.40", 0, 0, 1, "", False),
        ("Tile floor covering - ceramic, including mortar bed preparation and grout sealing", "40.00", "SF", "11.72", 1, 9, 30, "Avg.", True),
        ("Seal/prime then paint the walls (2 coats)", "192.00", "SF", "1.08", 1, 4, 15, "Avg.", False),
    ]),
]
TAX_RATE, OP_RATE = Decimal("0.0725"), Decimal("0.20")


def _xact_lines(fmt: str, rooms: list | None = None) -> list[dict]:
    """The line items with their arithmetic: RCV = qty x price + tax + O&P (price = remove + replace in "rr")."""
    out, n = [], 0
    for room, _dims, items in rooms or XACT_ROOMS:
        for desc, qty, unit, price, material, age, life, cond, nonrec in items:
            n += 1
            q, p = Decimal(qty), Decimal(price)
            low = desc.lower()
            remove = replace = None
            if fmt == "rr":
                if low.startswith("remove"):
                    remove, replace = p, Decimal("0.00")
                elif "detach & reset" in low or "remove & reset" in low:
                    remove = _q(p * Decimal("0.35"))
                    replace = p - remove
                else:
                    remove, replace = Decimal("0.00"), p
            base = _q(q * p)
            tax = _q(base * TAX_RATE) if material else Decimal("0.00")
            op = _q((base + tax) * OP_RATE)
            rcv = base + tax + op
            pct = min(80, int(round(Decimal(age) / Decimal(life) * 100))) if life > 1 and age else 0
            dep = _q(rcv * pct / 100)
            row = {"n": n, "room": room, "description": desc, "qty": qty, "unit": unit, "unit_price": f"{p:.2f}", "tax": tax,
                   "op": op, "total": rcv, "age_life": f"{age}/{life} yrs", "cond": cond, "dep_pct": pct, "depreciation": dep,
                   "acv": rcv - dep, "nonrec": nonrec, "remove": remove, "replace": replace}
            out.append(row)
    return out


def xact_estimate(path: Path, fmt: str, rooms: list | None = None, head: dict | None = None) -> dict:
    """fmt "rcv": DESCRIPTION QUANTITY UNIT PRICE TAX O&P RCV AGE/LIFE COND. DEP % DEPREC. ACV (rooms, room totals,
    line item totals). fmt "rr": DESCRIPTION QTY REMOVE REPLACE TAX O&P TOTAL. Quantity and unit print together.
    `rooms` replaces XACT_ROOMS (tests plant lines in it; the tables set always uses XACT_ROOMS). `head` replaces the
    printed heading: {"vendor", "address", "est_id", "dated" (MM/DD/YYYY), "estimate_date" (ISO), "fields": [(label,
    value)]} (the rooms showcase, seed/generate_rooms.py); left out, the heading is the tables set's."""
    rooms = rooms or XACT_ROOMS
    lines = _xact_lines(fmt, rooms)
    head = head or {}
    est_id = head.get("est_id") or ("NGS-WTR-0714" if fmt == "rcv" else "NGS-WTR-0714-RR")
    vendor, dated = head.get("vendor", "Harborline Restoration Group"), head.get("dated", "07/02/2026")
    if fmt == "rcv":
        cols = [("QUANTITY", 262), ("UNIT PRICE", 300), ("TAX", 330), ("O&P", 364), ("RCV", 406), ("AGE/LIFE", 444),
                ("COND.", 452), ("DEP %", 500), ("DEPREC.", 540), ("ACV", 576)]
        desc_w = 158
    else:
        cols = [("QTY", 330), ("REMOVE", 380), ("REPLACE", 430), ("TAX", 470), ("O&P", 515), ("TOTAL", 576)]
        desc_w = 220
    tx = dict(cols)

    def header(s: _Sheet) -> None:
        s.text(36, vendor, "Helvetica-Bold", 8)
        s.text(576, est_id, "Helvetica", 7, right=True)
        s.down(16)
        s.text(50, "DESCRIPTION", "Helvetica-Bold", 7)
        for name, x in cols:
            s.text(x, name, "Helvetica-Bold", 7, right=name != "COND.")
        s.down(4)
        s.c.setLineWidth(0.4)
        s.c.line(36, s.y, 576, s.y)
        s.down(10)

    s = _Sheet(path, f"Estimate {est_id}", f"{est_id}    {dated}", header)
    s.text(36, vendor, "Helvetica-Bold", 13)
    s.down(14)
    s.text(36, head.get("address", "2210 Quarry Road, Aurora, IL 60504    (630) 555-0148    License 104-022817"),
           "Helvetica", 7.5)
    s.down(20)
    for k, v in head.get("fields") or [
            ("Insured:", "Northgate Storage Partners LLC"), ("Property:", "77 Foundry Lane, Aurora, IL 60505"),
            ("Claim Number:", "CLM-61377"), ("Policy Number:", "HP-5508-221"), ("Date of Loss:", "06/14/2026"),
            ("Estimate:", est_id), ("Price List:", "ILCH8X_JUN26"), ("Date Est. Completed:", "07/02/2026")]:
        s.text(36, k, "Helvetica-Bold", 8)
        s.text(140, v, "Helvetica", 8)
        s.down(11)
    s.down(10)
    header(s)
    room_now = {"name": None}

    def cont(sh: _Sheet) -> None:
        if room_now["name"]:
            sh.text(36, f"CONTINUED - {room_now['name']}", "Helvetica-Bold", 8)
            sh.down(12)

    s.on_new_page = cont

    def totals_line(label: str, t: dict) -> None:
        s.text(50, label, "Helvetica-Bold", 7.5)
        s.text(tx["TAX"], _m(t["tax"]), "Helvetica-Bold", right=True)
        s.text(tx["O&P"], _m(t["op"]), "Helvetica-Bold", right=True)
        if fmt == "rcv":
            s.text(tx["RCV"], _m(t["total"]), "Helvetica-Bold", right=True)
            s.text(tx["DEPREC."], f"({_m(t['depreciation'])})", "Helvetica-Bold", right=True)
            s.text(tx["ACV"], _m(t["acv"]), "Helvetica-Bold", right=True)
        else:
            s.text(tx["TOTAL"], _m(t["total"]), "Helvetica-Bold", right=True)

    for room, dims, _items in rooms:
        rows = [r for r in lines if r["room"] == room]
        room_now["name"] = None
        s.need(40)
        s.down(4)
        s.text(36, room, "Helvetica-Bold", 9)
        room_now["name"] = room
        s.down(10)
        s.text(50, dims, "Helvetica", 6.5)
        s.down(12)
        for r in rows:
            wrapped = _wrap(r["description"], "Helvetica", 7.5, desc_w)
            s.need(10 * len(wrapped) + 2)
            s.text(36, f"{r['n']}.")
            s.text(50, wrapped[0])
            if fmt == "rcv":
                dep = f"<{_m(r['depreciation'])}>" if r["nonrec"] else f"({_m(r['depreciation'])})"
                vals = [f"{r['qty']} {r['unit']}", r["unit_price"], _m(r["tax"]), _m(r["op"]), _m(r["total"]), r["age_life"],
                        r["cond"] or None, f"{r['dep_pct']}%", dep, _m(r["acv"])]
            else:
                vals = [f"{r['qty']} {r['unit']}", _m(r["remove"]), _m(r["replace"]), _m(r["tax"]), _m(r["op"]), _m(r["total"])]
            for (name, x), v in zip(cols, vals):
                if v is not None:
                    s.text(x, v, right=name != "COND.")
            for extra in wrapped[1:]:
                s.down(9.5)
                s.text(50, extra)
            s.down(11)
        s.need(14)
        s.c.setLineWidth(0.3)
        s.c.line(300, s.y + 8, 576, s.y + 8)
        totals_line(f"Totals: {room}", {k: sum((r[k] for r in rows), Decimal(0)) for k in ("tax", "op", "total", "depreciation", "acv")})
        s.down(16)
    room_now["name"] = None
    g_ = {k: sum((r[k] for r in lines), Decimal(0)) for k in ("tax", "op", "total", "depreciation", "acv")}
    s.need(110)
    totals_line(f"Line Item Totals: {est_id}", g_)
    s.down(26)
    s.text(36, "Summary for Dwelling", "Helvetica-Bold", 9)
    s.down(13)
    deductible = Decimal("2500.00")
    summary = [("Line Item Total", g_["total"] - g_["op"]), ("Overhead & Profit", g_["op"]), ("Replacement Cost Value", g_["total"])]
    if fmt == "rcv":
        summary += [("Less Depreciation", -g_["depreciation"]), ("Actual Cash Value", g_["acv"]), ("Less Deductible", -deductible),
                    ("Net Claim", g_["acv"] - deductible)]
    for k, v in summary:
        s.text(50, k, "Helvetica", 8)
        s.text(400, f"({_m(-v)})" if v < 0 else f"${_m(v)}", "Helvetica", 8, right=True)
        s.down(11)
    s.close()
    fields = {"estimate_id": est_id, "estimate_date": head.get("estimate_date", "2026-07-02"), "vendor": vendor,
              "rcv": str(g_["total"]), "overhead_profit": str(g_["op"])}
    if fmt == "rcv":
        fields.update(depreciation=str(g_["depreciation"]), acv=str(g_["acv"]))
    keys = (["room", "description", "qty", "unit", "unit_price", "tax", "op", "total", "dep_pct", "depreciation", "acv"]
            if fmt == "rcv" else ["room", "description", "qty", "unit", "unit_price", "tax", "op", "total"])
    items = [{k: (r[k] if isinstance(r[k], str) else str(r[k])) for k in keys} for r in lines]
    return {"doc_type": "estimate", "fields": fields, "line_items": items}


LEDGER = [
    ("EMERGENCY SERVICES", [("07/15/26", "ES100", "Emergency service call - after hours", "EA", "1", "325.00"),
                            ("07/15/26", "ES110", "Water extraction from carpeted floor", "SF", "1,240", "0.96"),
                            ("07/15/26", "ES120", "Water extraction from hard surface floor", "SF", "410", "0.62"),
                            ("07/15/26", "ES130", "Content manipulation - per hour", "HR", "6", "48.50")]),
    ("EQUIPMENT", [(f"07/{d}/26", code, desc, "DAY", qty, price) for d in (15, 16, 17, 18, 19)
                   for code, desc, qty, price in (("EQ201", "Air mover (per 24 hour period) - no monitoring", "14", "31.00"),
                                                  ("EQ210", "Dehumidifier (per 24 hour period) - XLarge - No monitoring", "3", "112.50"),
                                                  ("EQ220", "Air scrubber (per 24 hour period) - Large", "1", "88.00"))]),
    ("LABOR", [("07/16/26", "LB300", "Water mitigation technician - regular hours", "HR", "16", "62.00"),
               ("07/17/26", "LB300", "Water mitigation technician - regular hours", "HR", "12", "62.00"),
               ("07/18/26", "LB310", "Water mitigation supervisor - regular hours", "HR", "4", "78.00"),
               ("07/19/26", "LB300", "Water mitigation technician - after hours, weekend rate", "HR", "6", "93.00")]),
    ("CONSUMABLES", [("07/16/26", "CN400", "Apply anti-microbial agent to the surface area", "SF", "1,650", "0.28"),
                     ("07/16/26", "CN410", "Containment barrier/airlock/decon. chamber", "SF", "180", "1.14"),
                     ("07/17/26", "CN420", "Bag/box disposal of saturated materials, per bag", "EA", "22", "7.40"),
                     ("07/19/26", "CN430", "Peel & seal zipper (heavy duty)", "EA", "2", "16.85")]),
    ("MONITORING", [(f"07/{d}/26", "MN500", "Moisture monitoring and documentation - daily visit", "EA", "1", "95.00")
                    for d in (16, 17, 18, 19)]),
]


def ledger_invoice(path: Path) -> dict:
    """A mitigation company's invoice ledger: DATE ITEM DESCRIPTION UNIT QUANTITY PRICE TOTAL, sections with their own
    totals, over several pages with the header repeated, then subtotal, tax and invoice total."""
    cols = [("DATE", 36, False), ("ITEM", 82, False), ("DESCRIPTION", 122, False), ("UNIT", 352, False),
            ("QUANTITY", 420, True), ("PRICE", 486, True), ("TOTAL", 576, True)]

    def header(s: _Sheet) -> None:
        s.text(36, "Riverbend Mitigation Services, Inc.", "Helvetica-Bold", 8)
        s.text(576, "Invoice RMS-26-04417", "Helvetica", 7, right=True)
        s.down(16)
        for name, x, right in cols:
            s.text(x, name, "Helvetica-Bold", 7, right=right)
        s.down(4)
        s.c.setLineWidth(0.4)
        s.c.line(36, s.y, 576, s.y)
        s.down(10)

    s = _Sheet(path, "Invoice RMS-26-04417", "Riverbend Mitigation Services, Inc.    RMS-26-04417", header)
    s.text(36, "Riverbend Mitigation Services, Inc.", "Helvetica-Bold", 13)
    s.down(14)
    s.text(36, "940 Mill Race Drive, Joliet, IL 60431    (815) 555-0193", "Helvetica", 7.5)
    s.down(18)
    s.text(36, "INVOICE", "Helvetica-Bold", 11)
    s.down(14)
    for k, v in [("Invoice Number:", "RMS-26-04417"), ("Invoice Date:", "07/22/2026"), ("Bill To:", "Northgate Storage Partners LLC"),
                 ("Claim Number:", "CLM-61377"), ("Job Address:", "77 Foundry Lane, Aurora, IL 60505"), ("Terms:", "Net 30")]:
        s.text(36, k, "Helvetica-Bold", 8)
        s.text(130, v, "Helvetica", 8)
        s.down(11)
    s.down(8)
    header(s)
    items, sub = [], Decimal(0)
    for section, rows in LEDGER:
        s.need(30)
        s.down(3)
        s.text(122, section, "Helvetica-Bold", 8)
        s.down(12)
        sec_total = Decimal(0)
        for day, code, desc, unit, qty, price in rows:
            total = _q(Decimal(qty.replace(",", "")) * Decimal(price))
            s.need(11)
            for (name, x, right), v in zip(cols, (day, code, desc, unit, qty, price, _m(total))):
                s.text(x, v, right=right)
            s.down(11)
            sec_total += total
            items.append({"room": section, "description": desc, "qty": qty.replace(",", ""), "unit": unit, "unit_price": price,
                          "total": str(total)})
        s.need(14)
        s.text(122, f"Total {section}", "Helvetica-Bold", 7.5)
        s.text(576, _m(sec_total), "Helvetica-Bold", right=True)
        s.down(16)
        sub += sec_total
    s.need(50)
    for k, v in [("Subtotal", sub), ("Sales Tax (exempt)", Decimal("0.00")), ("Invoice Total", sub)]:
        s.text(420, k, "Helvetica-Bold", 8)
        s.text(576, f"${_m(v)}", "Helvetica-Bold", 8, right=True)
        s.down(12)
    s.close()
    return {"doc_type": "invoice", "fields": {"invoice_number": "RMS-26-04417", "vendor": "Riverbend Mitigation Services, Inc.",
                                              "invoice_date": "2026-07-22", "total": str(sub)}, "line_items": items}


def tables_main() -> None:
    TABLES_OUT.mkdir(parents=True, exist_ok=True)
    docs = [{"file": "xact_rcv_estimate.pdf", **xact_estimate(TABLES_OUT / "xact_rcv_estimate.pdf", "rcv")},
            {"file": "xact_rr_estimate.pdf", **xact_estimate(TABLES_OUT / "xact_rr_estimate.pdf", "rr")},
            {"file": "ledger_invoice.pdf", **ledger_invoice(TABLES_OUT / "ledger_invoice.pdf")}]
    scanned_copy(TABLES_OUT / "xact_rcv_estimate.pdf", TABLES_OUT / "xact_rcv_estimate_scanned.pdf", seed=23, angle=0.4)
    docs.append({**docs[0], "file": "xact_rcv_estimate_scanned.pdf", "scanned": True})
    (TABLES_OUT / "ground_truth.json").write_text(json.dumps({"claim_id": "TABLES", "documents": docs}, indent=2), encoding="utf-8")
    for f in sorted(TABLES_OUT.iterdir()):
        print(f"{f.name:45s} {f.stat().st_size / 1024:8.1f} KB")


if __name__ == "__main__":
    import sys

    tables_main() if "--set" in sys.argv and sys.argv[sys.argv.index("--set") + 1] == "tables" else main()
