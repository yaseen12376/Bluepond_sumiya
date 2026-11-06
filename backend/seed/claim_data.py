"""Canonical, internally consistent demo claim CLM-78452 (PRD Appendix A, reconciled).

Single source of truth for the synthetic documents, the eval ground truth and the DB seed.
All money is Decimal. Assertions at import time guarantee the numbers reconcile:
  estimate v2: RCV 182,400.00 / depreciation 18,240.00 / ACV 164,160.00
  invoices billed 176,200.00, potential leakage 12,500.00 (5,000 qty / 3,500 price / 2,000 dup / 2,000 scope)
  settlement (RS-DEMO-1): 164,160 - 25,000 - 10,000 - 6,200 = 122,960.00
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal as D

CLAIM = {
    "claim_id": "CLM-78452",
    "carrier": "Great Lakes Mutual Insurance Co.",
    "policy_number": "PN-456721",
    "insured_name": "Riverside Retail LLC",
    "mailing_address": "123 Lakeview Ave, Chicago, IL 60614",
    "property_address": {"line1": "123 Lakeview Ave", "city": "Chicago", "state": "IL", "postal_code": "60614", "country": "US"},
    "property_type": "Commercial - retail store",
    "date_of_loss": "2026-03-05",
    "time_of_loss": "07:15",
    "date_reported": "2026-03-06",
    "loss_type": "water",
    "cause_of_loss": "Pipe burst in utility room",
    "contact_name": "Maria Lopez",
    "contact_role": "Store Manager",
    "contact_phone": "(312) 555-0148",
    "contact_email": "maria.lopez@riversideretail.example",
    "reported_amount": D("185000.00"),
    "currency": "USD",
    "description": (
        "On the morning of March 5, 2026 staff found water flowing from a burst supply pipe in the rear "
        "utility room. Water spread across the sales floor and stockroom, soaking drywall, ceiling tiles, "
        "LVP flooring, display shelving, the checkout counter and stock. Water supply shut off at 7:40 AM "
        "and a mitigation vendor was called the same day."
    ),
    "authorities_contacted": "None (no injuries, no police report)",
}

POLICY = {
    "policy_number": "PN-456721",
    "named_insured": "Riverside Retail LLC",
    "period_start": "2026-01-01",
    "period_end": "2026-12-31",
    "property_type": "Commercial",
    "coverage_type": "Building + Contents",
    "limit_building": D("3500000.00"),
    "limit_contents": D("1500000.00"),
    "limit_total": D("5000000.00"),
    "deductible": D("25000.00"),
    "mold_sublimit": D("25000.00"),
    "valuation": "Replacement Cost (depreciation recoverable on completed repair within 180 days)",
    "business_income": "Not purchased",
    "endorsements": [
        ("WD-01", "Water Damage - Sudden and Accidental Discharge"),
        ("FM-02", "Fungus, Wet Rot and Bacteria - Limited Coverage ($25,000 sub-limit)"),
    ],
}

ADJUSTER = {
    "adjuster_name": "David Carter",
    "organization": "Lakeshore Adjusting Services",
    "inspection_date": "2026-03-07",
    "inspection_method": "On-site inspection with moisture meter and photographs",
    "cause_of_loss": "Pipe burst (confirmed) - failed copper supply line fitting in utility room",
    "damage_scope": "Walls, flooring, ceiling tiles, fixtures and equipment (POS terminals added)",
    "recommended_reserve": D("170000.00"),
    "expense_reserve": D("2500.00"),
    "pre_existing": "Dry brown ring stain on office ceiling tile, unrelated to this loss (old, no moisture reading)",
    "further_investigation": "Possible moisture behind checkout counter cabinetry; recommend moisture mapping after removal",
}

# Damage inventory (adjuster). measured = adjuster-measured quantity used by the estimate scope check.
DAMAGE_ITEMS = [
    {"id": "DMG-01", "component": "Drywall (lower 4 ft)", "location": "Sales floor - east wall", "damage_type": "Water saturation, swelling", "severity": "moderate", "measured": "2,000 SF", "photos": ["P-01", "P-02"], "coverage": "Building"},
    {"id": "DMG-02", "component": "Ceiling tiles", "location": "Stockroom", "damage_type": "Water staining, sagging", "severity": "moderate", "measured": "640 SF", "photos": ["P-03"], "coverage": "Building"},
    {"id": "DMG-03", "component": "LVP flooring", "location": "Sales floor", "damage_type": "Cupping and plank separation", "severity": "severe", "measured": "1,200 SF", "photos": ["P-04"], "coverage": "Building"},
    {"id": "DMG-04", "component": "Baseboards", "location": "Sales floor perimeter", "damage_type": "Swelling, delamination", "severity": "moderate", "measured": "445 LF", "photos": ["P-02"], "coverage": "Building"},
    {"id": "DMG-05", "component": "Display shelving (gondolas)", "location": "Sales floor", "damage_type": "Swollen particleboard bases", "severity": "moderate", "measured": "14 EA", "photos": ["P-05"], "coverage": "Contents"},
    {"id": "DMG-06", "component": "Checkout counter and POS terminals", "location": "Front of store", "damage_type": "Water intrusion, electrical damage", "severity": "moderate", "measured": "1 counter, 3 POS", "photos": ["P-06"], "coverage": "Contents"},
    {"id": "DMG-07", "component": "Retail inventory", "location": "Stockroom", "damage_type": "Wet cartons and stock", "severity": "severe", "measured": "per inventory schedule", "photos": ["P-07"], "coverage": "Contents"},
    {"id": "DMG-08", "component": "Office ceiling tile", "location": "Office", "damage_type": "Old dry stain (pre-existing)", "severity": "minor", "measured": "1 tile", "photos": ["P-08"], "coverage": "Needs review"},
]


@dataclass
class Line:
    code: str
    section: str
    description: str
    qty: D
    unit: str
    unit_price: D
    dep_pct: D = D("0")
    flags: list[str] = field(default_factory=list)

    @property
    def total(self) -> D:
        return (self.qty * self.unit_price).quantize(D("0.01"))

    @property
    def depreciation(self) -> D:
        return (self.total * self.dep_pct / D(100)).quantize(D("0.01"))

    @property
    def acv(self) -> D:
        return self.total - self.depreciation


SECTIONS = {
    "A": "Water mitigation",
    "B": "Walls and ceilings",
    "C": "Flooring",
    "D": "Fixtures and equipment",
    "E": "Inventory",
    "F": "General conditions",
}
OP_SECTIONS = ("B", "C", "F")  # overhead 10% + profit 10% on contractor repair sections
OP_RATE = D("0.20")


def _estimate_v2_lines() -> list[Line]:
    L = Line
    return [
        L("A1", "A", "Water extraction - hard surface", D(1800), "SF", D("1.20")),
        L("A2", "A", "Air mover (per 24 hr period)", D(72), "EA-DAY", D("35.00")),
        L("A3", "A", "Dehumidifier - large (per 24 hr period)", D(18), "EA-DAY", D("95.00")),
        L("A4", "A", "Antimicrobial application", D(1800), "SF", D("0.45")),
        L("A5", "A", "Moisture mapping and monitoring", D(4), "DAY", D("250.00")),
        L("B1", "B", "Drywall - remove and dispose (wet, lower 4 ft)", D(2000), "SF", D("1.10")),
        L("B2", "B", "Drywall - replace, tape and finish", D(2000), "SF", D("4.50")),
        L("B3", "B", "Interior painting - walls, 2 coats", D(2400), "SF", D("3.00"), flags=["quantity"]),
        L("B4", "B", "Ceiling tile - replace 2x4 acoustic", D(640), "SF", D("3.75"), D(20)),
        L("B5", "B", "Baseboard - replace and paint", D(445), "LF", D("12.00"), D(25)),
        L("C1", "C", "LVP flooring - remove", D(1200), "SF", D("1.50")),
        L("C2", "C", "Flooring - LVP install, commercial grade", D(1200), "SF", D("12.00"), D(25), flags=["price"]),
        L("C3", "C", "Underlayment / moisture barrier", D(1200), "SF", D("1.25"), D(25)),
        L("C4", "C", "Floor prep and leveling", D(1200), "SF", D("1.75")),
        L("D1", "D", "Display fixture - gondola shelving, replace", D(14), "EA", D("1450.00"), D(30)),
        L("D2", "D", "Checkout counter - laminate, replace", D(1), "EA", D("12800.00"), D(30)),
        L("D3", "D", "POS terminal - replace (water damaged)", D(3), "EA", D("2100.00"), D(40)),
        L("D4", "D", "Equipment relocation (move-out and reset)", D(1), "EA", D("3500.00"), flags=["scope"]),
        L("E1", "E", "Damaged retail inventory (per schedule INV-A)", D(1), "LS", D("69212.00")),
        L("F1", "F", "Dumpster / debris removal", D(2), "EA", D("650.00")),
        L("F2", "F", "Final cleaning", D(6000), "SF", D("0.30")),
        L("F3", "F", "Temporary protection and containment", D(1), "LS", D("1200.00")),
        L("F4", "F", "Debris removal - haul-off (lump sum)", D(1), "LS", D("1500.00"), flags=["duplicate"]),
    ]


def _estimate_v1_lines() -> list[Line]:
    lines = [l for l in _estimate_v2_lines() if l.code not in ("D3", "F4")]
    for l in lines:
        l.flags = []
        if l.code == "B3":
            l.qty = D(2000)
        if l.code == "C2":
            l.unit_price = D("10.50")
        if l.code == "E1":
            l.unit_price = D("70000.00")
    return lines


def estimate_totals(lines: list[Line]) -> dict[str, D]:
    line_total = sum((l.total for l in lines), D("0"))
    op_base = sum((l.total for l in lines if l.section in OP_SECTIONS), D("0"))
    op = (op_base * OP_RATE).quantize(D("0.01"))
    rcv = line_total + op
    dep = sum((l.depreciation for l in lines), D("0"))
    return {"line_total": line_total, "op_base": op_base, "overhead_profit": op, "rcv": rcv, "depreciation": dep, "acv": rcv - dep}


ESTIMATES = {
    "v1": {"estimate_id": "EST-2026-0312", "version": 1, "date": "2026-03-10", "lines": _estimate_v1_lines()},
    "v2": {"estimate_id": "EST-2026-0312", "version": 2, "date": "2026-03-14", "lines": _estimate_v2_lines()},
}
CONTRACTOR = {"name": "Lakeview Restoration & Builders Inc.", "address": "4410 N Western Ave, Chicago, IL 60625", "phone": "(312) 555-0190", "license": "IL-GC-104772"}
MITIGATION_VENDOR = {"name": "AquaDry Mitigation Co.", "address": "2050 W Fulton St, Chicago, IL 60612", "phone": "(312) 555-0133"}
SUPPLIER = {"name": "Midwest Retail Supply", "address": "900 Industrial Pkwy, Elk Grove Village, IL 60007", "phone": "(847) 555-0172"}

# Demo price reference (NOT an approved pricing source; PRD 14.3 open decision).
PRICE_REFERENCE = {"C2": (D("10.50"), "Demo reference list - Chicago IL, Q1 2026")}
# Adjuster-measured quantities for the scope/quantity check.
MEASURED_QTY = {"B3": (D(2000), "Adjuster report DMG-01: 2,000 SF affected wall area")}


@dataclass
class InvLine:
    description: str
    qty: D
    unit: str
    unit_price: D
    est_code: str | None  # matching estimate line, None = not in estimate

    @property
    def total(self) -> D:
        return (self.qty * self.unit_price).quantize(D("0.01"))


def _inv(desc, qty, unit, price, code):
    return InvLine(desc, D(qty), unit, D(price), code)


INVOICES = [
    {
        "file": "invoice_aquadry_INV-M-1045.pdf", "vendor": MITIGATION_VENDOR, "invoice_number": "INV-M-1045", "date": "2026-03-12",
        "lines": [
            _inv("Water extraction - hard surface", 1800, "SF", "1.20", "A1"),
            _inv("Air mover (per 24 hr period)", 96, "EA-DAY", "35.00", "A2"),
            _inv("Dehumidifier - large (per 24 hr period)", 22, "EA-DAY", "95.00", "A3"),
            _inv("Antimicrobial application", 1800, "SF", "0.45", "A4"),
            _inv("Moisture mapping and monitoring", 4, "DAY", "250.00", "A5"),
        ],
    },
    {
        "file": "invoice_lakeview_INV-C-2210.pdf", "vendor": CONTRACTOR, "invoice_number": "INV-C-2210", "date": "2026-04-02",
        "lines": [
            _inv("Drywall - remove and dispose", 2000, "SF", "1.10", "B1"),
            _inv("Drywall - replace, tape and finish", 2160, "SF", "4.50", "B2"),
            _inv("Interior painting - walls, 2 coats", 2400, "SF", "3.00", "B3"),
            _inv("Ceiling tile - replace 2x4 acoustic", 640, "SF", "3.75", "B4"),
            _inv("Baseboard - replace and paint", 445, "LF", "12.00", "B5"),
            _inv("LVP flooring - remove", 1200, "SF", "1.50", "C1"),
            _inv("Flooring - LVP install, commercial grade", 1450, "SF", "12.00", "C2"),
            _inv("Underlayment / moisture barrier", 1200, "SF", "1.25", "C3"),
            _inv("Floor prep and leveling", 1200, "SF", "1.75", "C4"),
            _inv("Display fixture - gondola shelving", 14, "EA", "1700.00", "D1"),
            _inv("Checkout counter - laminate", 1, "EA", "12800.00", "D2"),
            _inv("POS terminal - replace", 3, "EA", "2100.00", "D3"),
            _inv("Equipment relocation (move-out and reset)", 1, "EA", "3500.00", "D4"),
            _inv("Exterior signage replacement", 1, "EA", "2000.00", None),
            _inv("Dumpster / debris removal", 2, "EA", "650.00", "F1"),
            _inv("Final cleaning", 6200, "SF", "0.30", "F2"),
            _inv("Temporary protection and containment", 1, "LS", "1200.00", "F3"),
            _inv("Overhead and profit (per estimate EST-2026-0312 v2)", 1, "LS", "10348.00", "OP"),
        ],
    },
    {
        "file": "invoice_lakeview_INV-C-2216.pdf", "vendor": CONTRACTOR, "invoice_number": "INV-C-2216", "date": "2026-04-05",
        "lines": [_inv("Debris haul-off and dumpster service", 1, "LS", "2000.00", "F1")],
        "duplicate_of": "INV-C-2210",
    },
    {
        "file": "invoice_midwest_INV-S-88231.pdf", "vendor": SUPPLIER, "invoice_number": "INV-S-88231", "date": "2026-03-28",
        "lines": [
            _inv("Replacement inventory - apparel (per schedule INV-A)", 1, "LS", "31407.00", "E1"),
            _inv("Replacement inventory - home goods (per schedule INV-A)", 1, "LS", "20605.00", "E1"),
        ],
    },
]

PRIOR_PAYMENTS = [{"payment_ref": "PAY-77105", "date": "2026-03-20", "amount": D("10000.00"), "type": "Advance payment", "verified": True}]
APPROVED_ADJUSTMENTS = [  # reviewer-confirmed estimate discrepancies (RCV of non-depreciated lines)
    {"est_code": "B3", "category": "quantity", "amount": D("1200.00"), "reason": "Painting 2,400 SF vs 2,000 SF measured"},
    {"est_code": "D4", "category": "out_of_scope", "amount": D("3500.00"), "reason": "Equipment relocation not in adjuster scope"},
    {"est_code": "F4", "category": "duplicate", "amount": D("1500.00"), "reason": "Duplicates F1 debris removal"},
]
SETTLEMENT_PAYMENT_REF = "PAY-89321"
RULESET = "RS-DEMO-1"


def invoice_total(inv) -> D:
    return sum((l.total for l in inv["lines"]), D("0"))


def leakage() -> dict[str, D]:
    """Potential leakage by category: invoice lines vs estimate v2 (investigative, not savings)."""
    est = {l.code: l for l in ESTIMATES["v2"]["lines"]}
    out = {"quantity": D(0), "price": D(0), "duplicate": D(0), "out_of_scope": D(0)}
    for inv in INVOICES:
        if inv.get("duplicate_of"):
            out["duplicate"] += invoice_total(inv)
            continue
        for l in inv["lines"]:
            if l.est_code is None:
                out["out_of_scope"] += l.total
                continue
            e = est.get(l.est_code)
            if e is None or l.est_code == "E1":
                continue
            if l.qty > e.qty:
                out["quantity"] += ((l.qty - e.qty) * e.unit_price).quantize(D("0.01"))
            if l.unit_price > e.unit_price:
                out["price"] += ((l.unit_price - e.unit_price) * min(l.qty, e.qty)).quantize(D("0.01"))
    return out


def settlement() -> dict[str, D]:
    t = estimate_totals(ESTIMATES["v2"]["lines"])
    prior = sum((p["amount"] for p in PRIOR_PAYMENTS if p["verified"]), D(0))
    adj = sum((a["amount"] for a in APPROVED_ADJUSTMENTS), D(0))
    return {"acv": t["acv"], "deductible": POLICY["deductible"], "prior_payments": prior, "adjustments": adj,
            "net": t["acv"] - POLICY["deductible"] - prior - adj, "recoverable_depreciation_held": t["depreciation"]}


# ---- reconciliation guarantees (PRD Appendix A implementation note) ----
_t2 = estimate_totals(ESTIMATES["v2"]["lines"])
assert _t2["rcv"] == D("182400.00"), _t2
assert _t2["depreciation"] == D("18240.00"), _t2
assert _t2["acv"] == D("164160.00"), _t2
assert sum((invoice_total(i) for i in INVOICES), D(0)) == D("176200.00")
_lk = leakage()
assert _lk == {"quantity": D("5000.00"), "price": D("3500.00"), "duplicate": D("2000.00"), "out_of_scope": D("2000.00")}, _lk
assert settlement()["net"] == D("122960.00"), settlement()
