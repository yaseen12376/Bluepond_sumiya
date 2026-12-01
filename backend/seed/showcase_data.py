"""Facts for the synthetic showcase claim CLM-78500 (and the small claims CLM-78501 / CLM-78502).

Every PRD v2.1 rule has something to find in CLM-78500. All names, companies and addresses are invented. Money is
Decimal; the estimates, invoices, statements of loss and the settlement letter are computed here, so what the PDFs
print always adds up. GROUND_TRUTH lists what each rule should find.
"""
from __future__ import annotations

from decimal import Decimal as D

CENT = D("0.01")


def q(x) -> D:
    return D(x).quantize(CENT)


CARRIER = "Great Lakes Mutual Insurance Co."
CARRIER_ADDR = "200 N. LaSalle Street, Suite 1800, Chicago, IL 60601"
CLAIM_ID = "CLM-78500"
POLICY_NO = "PRP-778120"
INSURED_FNOL = "Elmwood Medical Suites LLC"
INSURED_POLICY = "Elmwood Medical Suites, L.L.C. d/b/a Elmwood Dental"
MAILING = "455 Elm Street, Unit 1, Chicago, IL 60614"
LOC1 = "455 Elm Street, Unit 1, Chicago, IL 60614"
LOC2 = "455 Elm Street, Unit 2, Chicago, IL 60614"
DOL = "2026-09-18"
REPORTED = "2026-09-19"
CAUSE = "Escape of water: burst supply pipe above ceiling"
PARTICIPATION = D("50")
REPORTED_AMOUNT = D("85000.00")
CONTACT = {"name": "Daniel Okafor", "role": "Practice Manager", "phone": "(312) 555-0172", "email": "d.okafor@elmwoodmedical.example"}
NARRATIVE = (
    "At about 6:40 AM on Friday, September 18, 2026, the first staff member to arrive found water running from the "
    "ceiling above the reception and waiting area of Unit 2. A supply pipe above the suspended ceiling had burst. The "
    "water was shut off at the building riser at 7:05 AM. Water reached the waiting room carpet, two operatories, the "
    "corridor and the break room, and caused ceiling tiles to fall. The practice closed for the day and called a "
    "mitigation contractor and the building plumber."
)
ADJUSTER = {"name": "Marcus Thorne", "firm": "Prairie State Adjusting Group", "license": "IL-ADJ-440182",
            "phone": "(312) 555-0119", "email": "m.thorne@prairiestate-adjusting.example"}
EXPERT = {"name": "Dana Whitfield, P.E.", "firm": "Whitfield Engineering LLC", "role": "structural engineer",
          "assigned": "2026-09-25", "scope": "ceiling joist assessment", "fee": D("3850.00"), "invoiced": D("4350.00")}

POLICY = {
    "term_start": "2025-10-01", "term_end": "2026-09-30",
    "deductibles": [("Water damage", "$10,000"), ("Wind/Hail", "2% of the insured value at the location"), ("All other perils", "$5,000")],
    "water_deductible": D("10000.00"), "other_deductible": D("5000.00"),
    "building_l1": D("2850000.00"), "contents_l1": D("720000.00"),
    "building_l2": D("1900000.00"), "contents_l2": D("650000.00"),
    "bi_limit": D("1250000.00"),
    "water_backup_sublimit": D("25000.00"),
}

# ----------------------------------------------------------------------------------------------- estimates
TAX_RATE = D("0.1025")  # Chicago sales tax on materials; Illinois does not tax repair labour
# id, room, description, unit, unit price, taxed, O&P, age, life, non-recoverable, condition, qty v1, qty v2, overrides {v1:{}, v2:{}}
_L = [
    # ---- Reception & Waiting Room
    ("r1", "Reception & Waiting Room", "Remove Suspended ceiling tile 2' x 2' - wet", "SF", "0.61", 0, 1, 0, 0, 0, "", 2100, 2400, {}),
    ("r2", "Reception & Waiting Room", "Suspended ceiling tile 2' x 2' - mineral fiber", "SF", "3.85", 1, 1, 6, 15, 0, "Avg.", 2100, 2400,
     {"v2": {"desc": "Suspended ceiling tile 2' x 2' - existing condition poor/subpar (stained, sagging), replaced new",
             "age": 0, "life": 0, "cond": "Poor"}}),
    ("r3", "Reception & Waiting Room", "Remove Carpet - commercial grade", "SF", "0.42", 0, 1, 0, 0, 0, "", 1900, 2400, {}),
    ("r4", "Reception & Waiting Room", "Carpet - commercial grade, replace, incl. pad and seaming", "SF", "5.20", 1, 1, 5, 11, 1, "Avg.", 1900, 2400, {}),
    ("r5", "Reception & Waiting Room", "Seal/prime then paint the walls (2 coats)", "SF", "1.12", 1, 1, 4, 8, 0, "Avg.", 1180, 1180, {}),
    ("r6", "Reception & Waiting Room", "Baseboard - 4 in. rubber cove", "LF", "4.35", 1, 1, 4, 15, 0, "Avg.", 120, 120, {}),
    ("r7", "Reception & Waiting Room", "OPEN ITEM - ceiling fan replacement pending (price TBD)", "EA", "0.00", 0, 0, 0, 0, 0, "", None, 1, {}),
    # ---- Operatories 1-2 and Corridor
    ("o1", "Operatories 1-2 & Corridor", "Remove Drywall - 5/8 in. Type X - wet and below flood cut line", "SF", "0.58", 0, 1, 0, 0, 0, "", 1400, 1600, {}),
    ("o2", "Operatories 1-2 & Corridor", "Drywall - 5/8 in. Type X - hung, taped, floated, ready for paint", "SF", "2.74", 1, 1, 4, 20, 0, "Avg.", 1400, 1600, {}),
    ("o3", "Operatories 1-2 & Corridor", "Seal/prime then paint the walls (2 coats)", "SF", "1.12", 1, 1, 4, 8, 0, "Avg.", 2800, 3200, {}),
    ("o4", "Operatories 1-2 & Corridor", "Paint accent wall - 3 coats", "SF", "1.54", 1, 1, 4, 8, 0, "Avg.", None, 48, {}),
    ("o5", "Operatories 1-2 & Corridor", "Medical-grade welded-seam sheet vinyl flooring", "SF", "6.10", 1, 1, 6, 20, 1, "Avg.", 2000, 2300, {"v1": {"price": "5.60"}}),
    ("o6", "Operatories 1-2 & Corridor", "Base cabinetry - detach & reset incl. plumbing reconnection", "LF", "61.25", 0, 1, 0, 0, 0, "", 18, 18, {}),
    # ---- Break Room
    ("k1", "Break Room", "R&R Dishwasher - 24 in. built-in", "EA", "842.00", 1, 1, 7, 12, 0, "Avg.", 1, 1, {}),
    ("k2", "Break Room", "Detach & Reset Dishwasher", "EA", "96.50", 0, 1, 0, 0, 0, "", None, 1, {}),
    ("k3", "Break Room", "Seal/prime then paint the walls (2 coats)", "SF", "1.12", 1, 1, 4, 8, 0, "Avg.", 380, 380, {}),
    # ---- Mechanical Room
    ("m1", "Mechanical Room", "Water heater - 50 gallon gas - R&R", "EA", "1495.00", 1, 1, 9, 12, 0, "Avg.", 2, 2, {}),
    ("m2", "Mechanical Room", "General laborer - demolition & debris haul, per hour", "HR", "62.00", 0, 1, 0, 0, 0, "", 40, 40, {"v2": {"tax": 1}}),
    ("m3", "Mechanical Room", "Dumpster rental - 30 yard, per load", "EA", "565.00", 0, 1, 0, 0, 0, "", 1, 2, {}),
    # ---- Structural / Ceiling Framing
    ("s1", "Structural / Ceiling Framing", "Carpenter - general framing, per hour", "HR", "95.00", 0, 1, 0, 0, 0, "", 40, 72, {}),
    ("s2", "Structural / Ceiling Framing", "*Ceiling joist sistering and bracing - structural repair (manual bid)", "EA", "11500.00", 0, 1, 0, 0, 0, "", None, 1, {}),
    # ---- General Conditions
    ("g1", "General Conditions", "Specialist assigned - structural engineer (Whitfield Engineering LLC)", "EA", "3850.00", 0, 0, 0, 0, 0, "", None, 1, {}),
    ("g2", "General Conditions", "Project administration / vendor office expense", "EA", "1850.00", 0, 0, 0, 0, 0, "", None, 1, {}),
    ("g3", "General Conditions", "Contents manipulation - move and store medical furniture, per hour", "HR", "48.50", 0, 1, 0, 0, 0, "", 24, None, {}),
    ("g4", "General Conditions", "Anti-microbial treatment - walls (1 coat)", "SF", "0.41", 1, 1, 0, 0, 0, "", 3200, None, {}),
]
ROOM_ORDER = ["Reception & Waiting Room", "Operatories 1-2 & Corridor", "Break Room", "Mechanical Room",
              "Structural / Ceiling Framing", "General Conditions"]
ROOM_DIMS = {
    "Reception & Waiting Room": "Height: 9'    1,180.00 SF Walls    2,400.00 SF Ceiling    3,580.00 SF Walls & Ceiling    2,400.00 SF Floor",
    "Operatories 1-2 & Corridor": "Height: 9'    3,200.00 SF Walls    2,300.00 SF Ceiling    5,500.00 SF Walls & Ceiling    2,300.00 SF Floor",
    "Break Room": "Height: 9'    380.00 SF Walls    160.00 SF Ceiling    540.00 SF Walls & Ceiling    160.00 SF Floor",
    "Mechanical Room": "Height: 10'    0.00 SF Walls    90.00 SF Ceiling    90.00 SF Walls & Ceiling    90.00 SF Floor",
    "Structural / Ceiling Framing": "Height: 9'    0.00 SF Walls    2,400.00 SF Ceiling    2,400.00 SF Walls & Ceiling    0.00 SF Floor",
    "General Conditions": "Project level items",
}

ESTIMATES = {
    "v1": {"id": "PSA-78500-E1", "label": "Original", "date": "2026-09-24", "op_rate": D("0.20"), "overhead_pct": "10", "profit_pct": "10"},
    "v2": {"id": "PSA-78500-E2", "label": "Revised", "date": "2026-10-08", "op_rate": D("0.25"), "overhead_pct": "12.5", "profit_pct": "12.5"},
}
ESTIMATE_DEDUCTIBLE = POLICY["water_deductible"]


def estimate_lines(ver: str) -> list[dict]:
    """The estimate's lines with their arithmetic: RCV = qty x price + tax + O&P; depreciation by age/life."""
    rate = ESTIMATES[ver]["op_rate"]
    out, n = [], 0
    for room in ROOM_ORDER:
        for lid, r, desc, unit, price, taxed, op, age, life, nonrec, cond, q1, q2, over in _L:
            if r != room:
                continue
            qty = q1 if ver == "v1" else q2
            if qty is None:
                continue
            o = over.get(ver, {})
            desc, price = o.get("desc", desc), o.get("price", price)
            taxed, age, life, cond = o.get("tax", taxed), o.get("age", age), o.get("life", life), o.get("cond", cond)
            n += 1
            qd = D(qty)
            base = q(qd * D(price))
            tax = q(base * TAX_RATE) if taxed else D("0.00")
            opv = q((base + tax) * rate) if op else D("0.00")
            rcv = base + tax + opv
            pct = min(80, int(round(D(age) / D(life) * 100))) if life > 1 and age else 0
            dep = q(rcv * pct / 100)
            out.append({"n": n, "id": lid, "room": room, "description": desc, "qty": f"{qd:,.2f}", "qty_raw": qd, "unit": unit,
                        "unit_price": f"{D(price):.2f}", "base": base, "tax": tax, "op": opv, "total": rcv, "age_life": f"{age}/{life} yrs",
                        "cond": cond, "dep_pct": pct, "depreciation": dep, "acv": rcv - dep, "nonrec": bool(nonrec)})
    return out


def estimate_totals(ver: str) -> dict:
    lines = estimate_lines(ver)
    s = lambda k, f=lambda r: True: sum((r[k] for r in lines if f(r)), D("0.00"))  # noqa: E731
    op = s("op")
    overhead = q(op / 2)
    dep_rec, dep_non = s("depreciation", lambda r: not r["nonrec"]), s("depreciation", lambda r: r["nonrec"])
    rcv = s("total")
    acv = rcv - dep_rec - dep_non
    t = {"line_item_total": s("base"), "overhead": overhead, "profit": op - overhead, "op": op, "sales_tax": s("tax"), "rcv": rcv,
         "dep_recoverable": dep_rec, "dep_nonrecoverable": dep_non, "dep_total": dep_rec + dep_non, "acv": acv,
         "deductible": ESTIMATE_DEDUCTIBLE, "net_claim": acv - ESTIMATE_DEDUCTIBLE, "lines": len(lines)}
    assert t["line_item_total"] + t["overhead"] + t["profit"] + t["sales_tax"] == rcv
    return t


EST = {v: estimate_totals(v) for v in ESTIMATES}

# ----------------------------------------------------------------------------------------------- invoices
# (section, [(date, code, description, unit, qty, price)]) -- same ledger layout the row reader knows
MITIGATION = {
    "vendor": "DryRight Restoration", "addr": "1180 Industrial Parkway, Elk Grove Village, IL 60007    (847) 555-0166",
    "no": "DR-26-20931", "date": "2026-09-26", "bill_to": INSURED_FNOL, "job": LOC2,
    "sections": [
        ("EMERGENCY SERVICES", [("09/19/26", "ES100", "Emergency service call - after hours", "EA", "1", "325.00"),
                                ("09/19/26", "ES110", "Water extraction from carpeted floor", "SF", "1,800", "0.96"),
                                ("09/19/26", "ES130", "Content manipulation - per hour", "HR", "6", "48.50")]),
        ("EQUIPMENT", [(f"09/{d}/26", code, desc, "DAY", qty, price) for d in (19, 20, 21, 22, 23)
                       for code, desc, qty, price in (("EQ201", "Air mover (per 24 hour period) - no monitoring", "12", "31.00"),
                                                      ("EQ210", "Dehumidifier (per 24 hour period) - XLarge", "5", "112.50"))]),
        ("LABOR", [("09/19/26", "LB300", "Water mitigation technician - regular hours", "HR", "16", "62.00"),
                   ("09/20/26", "LB300", "Water mitigation technician - regular hours", "HR", "12", "62.00"),
                   ("09/21/26", "LB300", "Water mitigation technician - regular hours", "HR", "8", "62.00")]),
        ("MONITORING", [(f"09/{d}/26", "MN500", "Moisture monitoring and documentation - daily visit", "EA", "1", "95.00") for d in (19, 20, 21)]),
    ],
}
DUP_LINE = ("10/06/26", "DR200", "Drywall - 5/8 in. Type X - hung, taped, floated", "SF", "1,600", "2.74")
CONTRACTOR_A = {
    "vendor": "Northshore Build & Restore Inc.", "addr": "3340 W. Peterson Avenue, Chicago, IL 60659    (773) 555-0124",
    "no": "NB-26-4410", "date": "2026-10-14", "bill_to": INSURED_FNOL, "job": LOC2,
    "sections": [
        ("DEMOLITION", [("10/05/26", "DM100", "Remove Drywall - 5/8 in. Type X - wet", "SF", "1,600", "0.58"),
                        ("10/05/26", "DM110", "Remove Suspended ceiling tile 2' x 2' - wet", "SF", "2,400", "0.61")]),
        ("DRYWALL AND PAINT", [DUP_LINE,
                               ("10/07/26", "PT300", "Seal/prime then paint the walls (2 coats)", "SF", "3,200", "1.12")]),
        ("FRAMING", [("10/08/26", "CP400", "Carpenter - general framing, per hour", "HR", "72", "95.00")]),
    ],
}
CONTRACTOR_B = {
    "vendor": "Ridgeline Interior Contractors, Inc.", "addr": "815 Rogers Avenue, Skokie, IL 60076    (847) 555-0187",
    "no": "RI-26-1187", "date": "2026-10-20", "bill_to": INSURED_FNOL, "job": LOC2,
    "sections": [
        ("FLOORING", [("10/12/26", "FL100", "Medical-grade welded-seam sheet vinyl flooring", "SF", "2,300", "6.10"),
                      ("10/13/26", "FL200", "Carpet - commercial grade, incl. pad and seaming", "SF", "1,800", "5.20")]),
        ("DRYWALL", [DUP_LINE]),  # the same charge, line for line, that invoice NB-26-4410 already billed
        ("FIXTURES", [("10/15/26", "FX100", "Base cabinetry - detach & reset", "LF", "18", "61.25"),
                      ("10/15/26", "FX210", "R&R Dishwasher - 24 in. built-in", "EA", "1", "842.00")]),
    ],
}
ENGINEER = {
    "vendor": "Whitfield Engineering LLC", "addr": "77 W. Wacker Drive, Suite 910, Chicago, IL 60601    (312) 555-0151",
    "no": "WE-26-077", "date": "2026-10-12", "bill_to": CARRIER, "job": LOC2,
    "sections": [
        ("PROFESSIONAL SERVICES", [("09/29/26", "PE100", "Site inspection - ceiling joist assessment, per hour", "HR", "8", "285.00"),
                                   ("10/02/26", "PE110", "Structural analysis and report preparation, per hour", "HR", "6", "285.00")]),
        ("EXPENSES", [("09/29/26", "EX900", "Travel and equipment charge", "EA", "1", "360.00")]),
    ],
}


def ledger_total(inv: dict) -> D:
    return sum((q(D(qty.replace(",", "")) * D(price)) for _s, rows in inv["sections"] for _d, _c, _x, _u, qty, price in rows), D("0.00"))


INV = {k: ledger_total(v) for k, v in (("mitigation", MITIGATION), ("contractor_a", CONTRACTOR_A), ("contractor_b", CONTRACTOR_B), ("engineer", ENGINEER))}
assert INV["engineer"] == EXPERT["invoiced"]
UNSUPPORTED_DAYS = [(d, q(D("12") * D("31.00") + D("5") * D("112.50"))) for d in ("09/22/26", "09/23/26")]
UNSUPPORTED_TOTAL = sum((x for _d, x in UNSUPPORTED_DAYS), D("0.00"))
DUP_AMOUNT = q(D("1600") * D("2.74"))

PAYMENT = {"no": "PAY-88310", "date": "2026-09-30", "amount": D("15000.00"), "method": "ACH", "type": "Advance payment"}

# ----------------------------------------------------------------------------------------------- statements of loss
SOL_DEDUCTIBLE_PRINTED = D("5000.00")  # the policy's water deductible is $10,000


def sol(ver: str) -> dict:
    est = EST["v1" if ver == "v1" else "v2"]
    expenses = [("DryRight Restoration - mitigation (DR-26-20931)", INV["mitigation"])]
    if ver == "v2":
        expenses.append(("Whitfield Engineering LLC (WE-26-077)", INV["engineer"]))
    exp_total = sum((a for _l, a in expenses), D("0.00"))
    net_loss = est["acv"] - SOL_DEDUCTIBLE_PRINTED + exp_total
    carrier_share = q(net_loss * PARTICIPATION / 100)
    net = carrier_share - PAYMENT["amount"]
    return {"rcv": est["rcv"], "dep_rec": est["dep_recoverable"], "dep_non": est["dep_nonrecoverable"], "acv": est["acv"],
            "deductible": SOL_DEDUCTIBLE_PRINTED, "expenses": expenses, "expenses_total": exp_total, "net_loss": net_loss,
            "participation": PARTICIPATION, "carrier_share": carrier_share, "prior_payment": PAYMENT["amount"], "net": net}


SOL = {"v1": sol("v1"), "v2": sol("v2")}
LETTER_ADJUSTMENT = D("1250.00")
LETTER = {"gross": SOL["v2"]["carrier_share"], "prior_payment": PAYMENT["amount"], "adjustment": LETTER_ADJUSTMENT,
          "net": SOL["v2"]["net"] - LETTER_ADJUSTMENT}
assert LETTER["gross"] - LETTER["prior_payment"] - LETTER["adjustment"] == LETTER["net"]

# ----------------------------------------------------------------------------------------------- small claims
SMALL_CLAIMS = {
    "CLM-78501": {
        "policy_no": "PRP-778201", "insured_fnol": "Birchwood Family Dental LLC", "insured_policy": "Birchwood Family Dental LLC",
        "address": "1200 Maple Avenue, Evanston, IL 60201", "dol": "2026-03-02", "reported": "2026-03-03",
        "term": ("2025-03-01", "2026-02-28"), "loss_type": "water", "cause": "Escape of water: frozen supply line burst",
        "amount": D("18400.00"), "contact": "Lena Brandt", "phone": "(847) 555-0133", "email": "l.brandt@birchwooddental.example",
        "narrative": "A frozen supply line burst in the storage room on the night of March 1-2, 2026 and wet the corridor floor and two walls.",
        "why": "ineligible candidate: date of loss 2026-03-02 is after the policy term ended 2026-02-28"},
    "CLM-78502": {
        "policy_no": "PRP-778202", "insured_fnol": "Lakeshore Orthopedic Group LLC", "insured_policy": "Lakeshore Orthopaedic Associates, P.C.",
        "address": "900 N. Michigan Avenue, Suite 400, Chicago, IL 60611", "dol": "2026-06-10", "reported": "2026-06-11",
        "term": ("2026-06-01", "2027-05-31"), "loss_type": "water", "cause": "Escape of water: sprinkler head discharge",
        "amount": D("42500.00"), "contact": "Rita Alvarez", "phone": "(312) 555-0188", "email": "r.alvarez@lakeshoreortho.example",
        "narrative": "A sprinkler head in the imaging suite discharged during maintenance and wet the floor and equipment room.",
        "why": "needs review: date of loss is 9 days after inception; FNOL insured name differs from the policy named insured"},
}

# ----------------------------------------------------------------------------------------------- what each rule should find
GROUND_TRUTH = {
    "claim_id": CLAIM_ID,
    "eligibility": {
        "date_of_loss_in_term": True, "timing_review_final_30_days": True, "term": (POLICY["term_start"], POLICY["term_end"]),
        "named_insured_alias_variance": [INSURED_FNOL, INSURED_POLICY], "business_income_section": "present in the policy; must be ignored",
        "water_deductible": POLICY["water_deductible"], "location_not_on_sov": LOC2, "location_added_by": "END-03 effective 2026-06-01",
        "exclusions_in_play": ["long-term seepage / repeated leakage over 14 days (Report 2 cause wording)", "wear and tear"]},
    "participation": {"fnol": D("50"), "policy": D("50"), "report_1": D("50"), "report_2": D("60"), "mismatch": ["adjuster_report_2.pdf"]},
    "report_conflicts": {
        "date_of_loss": {"fnol": DOL, "report_1": DOL, "report_2": "2026-09-17"},
        "cause": {"report_1": "burst supply pipe", "report_2": "long-term leak at supply line fitting", "material_change": True},
        "estimate_of_loss": {"report_1": D("96000.00"), "report_2": D("112500.00")},
        "missing_referenced_document": "moisture mapping report by DryRight Restoration (referenced by Report 1, not supplied)"},
    "expert": {"name": EXPERT["name"], "firm": EXPERT["firm"], "assigned": EXPERT["assigned"], "report_fee": EXPERT["fee"],
               "invoice": EXPERT["invoiced"], "fee_variance": EXPERT["invoiced"] - EXPERT["fee"]},
    "estimate_triggers": {  # legacy triggers, with the version they appear in
        "1_rcv_over_10000": {"versions": ["v2"], "lines": [l["description"] for l in estimate_lines("v2") if l["total"] > 10000]},
        "2_manual_bid_with_op": {"versions": ["v2"], "lines": ["*Ceiling joist sistering and bracing - structural repair (manual bid)"]},
        "3_labour_72_hours": {"versions": ["v2"], "lines": ["Carpenter - general framing, per hour (72 HR; v1 had 40 HR)"]},
        "4_open_item": {"versions": ["v2"], "lines": ["OPEN ITEM - ceiling fan replacement pending (price TBD)"]},
        "5_unsupported_admin": {"versions": ["v2"], "lines": ["Project administration / vendor office expense"]},
        "6_poor_condition_full_value": {"versions": ["v2"], "lines": ["Suspended ceiling tile ... existing condition poor/subpar ... replaced new (0% depreciation)"]},
        "7_specialist_assigned": {"versions": ["v2"], "lines": ["Specialist assigned - structural engineer (Whitfield Engineering LLC)"]},
        "8_op_12_5_plus_12_5": {"versions": ["v2"], "note": "overhead 12.5% + profit 12.5% = 25% (v1: 10% + 10%)"},
        "9_tax_on_labour": {"versions": ["v2"], "lines": ["General laborer - demolition & debris haul, per hour (v1 untaxed)"]},
        "10_carpet_replacement": {"versions": ["v1", "v2"], "lines": ["Carpet - commercial grade, replace, incl. pad and seaming"]}},
    "estimate_other": {
        "dishwasher_both_rr_and_detach_reset": {"versions": ["v2"]}, "two_water_heaters": {"qty": 2},
        "carpenter_rate_per_hour": D("95.00"), "painting_3_coats_small_area": "Paint accent wall - 3 coats, 48 SF (v2)",
        "v2_vs_v1": {"added": ["r7", "o4", "k2", "s2", "g1", "g2"], "removed": ["g3", "g4"],
                     "changed": ["quantities of r1-r4, o1-o3, o5, m3, s1", "o5 unit price 5.60 -> 6.10", "m2 sales tax added", "r2 depreciation removed", "O&P 20% -> 25%"]}},
    "estimate_totals": {k: {a: b for a, b in v.items()} for k, v in EST.items()},
    "invoices": {
        "mitigation_days_billed": 5, "drying_log_days": 3, "unsupported_days": UNSUPPORTED_DAYS, "unsupported_total": UNSUPPORTED_TOTAL,
        "duplicate_charge": {"invoices": ["NB-26-4410", "RI-26-1187"], "line": DUP_LINE[2], "amount": DUP_AMOUNT},
        "engineer_invoice_vs_report_fee": (INV["engineer"], EXPERT["fee"]),
        "totals": dict(INV),
        "engineer_fee_in_estimate_and_sol": "Specialist line in estimate v2 and the invoice in SOL v2 (possible double count)"},
    "payments": {"advance": PAYMENT["amount"], "id": PAYMENT["no"]},
    "statement_of_loss": {"v1": {k: v for k, v in SOL["v1"].items()}, "v2": {k: v for k, v in SOL["v2"].items()},
                          "deductible_printed": SOL_DEDUCTIBLE_PRINTED, "deductible_policy_water": POLICY["water_deductible"],
                          "deductible_mismatch": POLICY["water_deductible"] - SOL_DEDUCTIBLE_PRINTED},
    "settlement_letter": {**LETTER, "difference_vs_sol_v2_net": SOL["v2"]["net"] - LETTER["net"]},
    "equipment_drying": {"dehumidifiers": 5, "air_movers": 12, "log_days": 3},
    "small_claims": {k: v["why"] for k, v in SMALL_CLAIMS.items()},
    "emails": {"claim_78500_invoice.eml": "routes to CLM-78500 by subject", "unknown_claim.eml": "no claim number -> ambiguous queue"},
}
