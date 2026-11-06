"""Document classes (PRD 6) and the fields/tables extracted from each. Field kinds come from
grounding.kind_of(name), so naming a field is enough to get the right verification."""
from __future__ import annotations

DOC_TYPES = ["fnol", "policy", "adjuster_report", "estimate", "invoice", "photo", "engineering_report",
             "correspondence", "other"]
DOC_LABELS = {"fnol": "FNOL (first notice of loss)", "policy": "Insurance policy", "adjuster_report": "Adjuster report",
              "estimate": "Repair estimate", "invoice": "Invoice", "photo": "Damage photograph",
              "engineering_report": "Engineering report", "correspondence": "Correspondence / payment record",
              "other": "Other document"}

FIELDS: dict[str, list[tuple[str, str]]] = {
    "fnol": [
        ("claim_number", "claim number, if printed"),
        ("policy_number", "policy number"),
        ("carrier", "insurance company name"),
        ("insured_name", "insured / policyholder name"),
        ("property_address", "loss location: street, city, state and ZIP on one line"),
        ("date_of_loss", "date the loss occurred"),
        ("date_reported", "date the loss was reported"),
        ("loss_type", "type of loss: water, fire, wind, hail, theft or other (the ticked box)"),
        ("cause_of_loss", "cause of loss as written"),
        ("loss_description", "the loss description as written, at most two sentences"),
        ("reported_amount", "estimated / reported loss amount"),
        ("contact_name", "contact person name"),
        ("contact_phone", "contact phone number"),
        ("contact_email", "contact email"),
    ],
    "policy": [
        ("policy_number", "policy number"),
        ("named_insured", "named insured"),
        ("carrier", "insurance company name"),
        ("period_start", "policy period start date"),
        ("period_end", "policy period end date"),
        ("limit_building", "building coverage limit"),
        ("limit_contents", "business personal property / contents limit"),
        ("deductible", "per-occurrence deductible"),
        ("mold_sublimit", "fungus / mold sub-limit"),
        ("valuation", "valuation basis, e.g. Replacement Cost or Actual Cash Value"),
        ("business_income", "business income coverage as written, e.g. Not purchased"),
    ],
    "adjuster_report": [
        ("adjuster_name", "adjuster name"),
        ("organization", "adjusting company"),
        ("inspection_date", "inspection date"),
        ("inspection_method", "inspection method as written"),
        ("loss_location", "loss location / property address as printed in the report header"),
        ("date_of_loss", "date of loss as printed in the report"),
        ("cause_of_loss", "cause of loss as stated by the adjuster"),
        ("damage_scope", "damage scope and affected building components, as written"),
        ("pre_existing", "pre-existing or unrelated damage noted by the adjuster, as written (empty if none)"),
        ("further_investigation", "items the adjuster says need further investigation, as written (empty if none)"),
        ("recommended_scope", "recommended repair scope, at most two sentences"),
        ("recommended_reserve", "recommended (indemnity) reserve amount"),
        ("expense_reserve", "expense reserve amount"),
        ("assumptions", "assumptions and limitations of the inspection, at most two sentences"),
    ],
    "estimate": [
        ("estimate_id", "estimate number / id"),
        ("version", "estimate version, e.g. 2"),
        ("estimate_date", "estimate date"),
        ("vendor", "contractor / company that prepared the estimate"),
        ("rcv", "replacement cost value (RCV) total"),
        ("depreciation", "total depreciation"),
        ("acv", "actual cash value (ACV) total"),
        ("overhead_profit", "overhead and profit amount"),
    ],
    "invoice": [
        ("invoice_number", "invoice number"),
        ("vendor", "company that issued the invoice"),
        ("invoice_date", "invoice date"),
        ("total", "invoice total / amount due"),
        ("reference", "claim, PO or estimate reference, if printed"),
    ],
    "correspondence": [
        ("subject", "subject or title"),
        ("sender", "sender organisation or person"),
        ("letter_date", "document date"),
        ("payment_ref", "payment reference, if this is a payment record"),
        ("amount", "payment amount, if any"),
        ("payment_date", "payment date, if any"),
    ],
    "engineering_report": [
        ("engineer_name", "engineer name"),
        ("organization", "engineering firm"),
        ("inspection_date", "inspection date"),
        ("findings", "key findings as written, at most two sentences"),
    ],
    "other": [("title", "document title"), ("doc_date", "document date"), ("summary", "one-sentence summary")],
}

TABLES: dict[str, tuple[str, str, list[tuple[str, str]]]] = {
    "estimate": ("line_items", "every priced line item row of the estimate table, in order",
                 [("code", "line code, e.g. A1"), ("description", "description"), ("qty", "quantity"), ("unit", "unit"),
                  ("unit_price", "unit price"), ("total", "line total (RCV)"), ("dep_pct", "depreciation percent, if printed"),
                  ("depreciation", "line depreciation amount, if printed"), ("acv", "line actual cash value (ACV), if printed")]),
    "invoice": ("line_items", "every charge row of the invoice table, in order",
                [("description", "description"), ("qty", "quantity"), ("unit", "unit"), ("unit_price", "unit price"),
                 ("total", "line amount")]),
    "adjuster_report": ("damage_items", "every row of the damage inventory table",
                        [("id", "damage id, e.g. DMG-01"), ("component", "damaged component"), ("location", "location / room"),
                         ("damage_type", "damage observed, as written"), ("severity", "severity as written"),
                         ("measured", "measured quantity with its unit, as written"), ("photo_refs", "photo ids, e.g. P-01")]),
    "policy": ("clauses", "the coverage sections, exclusions, conditions and endorsements that mention water, mold/fungus, "
               "deductible, valuation or business income",
               [("ref", "section or endorsement reference, e.g. B.1.g or WD-01"), ("title", "heading"),
                ("summary", "one sentence faithful to the wording")]),
}

# fields re-checked by the second-opinion model; disagreement forces review
CRITICAL = {
    "fnol": ["policy_number", "insured_name", "date_of_loss", "reported_amount"],
    "policy": ["policy_number", "period_start", "period_end", "limit_building", "limit_contents", "deductible"],
    "adjuster_report": ["inspection_date", "recommended_reserve"],
    "estimate": ["rcv", "depreciation", "acv"],
    "invoice": ["invoice_number", "invoice_date", "total"],
    "correspondence": ["payment_ref", "amount", "payment_date"],
}

CONF = {"type": "string", "enum": ["high", "medium", "low"]}


def field_schema() -> dict:
    return {"type": "object", "properties": {"value": {"type": "string"}, "lines": {"type": "array", "items": {"type": "string"}},
                                             "confidence": CONF}, "required": ["value", "lines", "confidence"]}


def extraction_schema(doc_type: str, fields: list[str] | None = None, with_table: bool = True) -> dict:
    names = fields or [n for n, _ in FIELDS.get(doc_type, FIELDS["other"])]
    props = {n: field_schema() for n in names}
    req = list(names)
    if with_table and doc_type in TABLES and not fields:
        tname, _, cols = TABLES[doc_type]
        row = {"type": "object", "properties": {"lines": {"type": "array", "items": {"type": "string"}},
                                                **{c: {"type": "string"} for c, _ in cols}},
               "required": ["lines", *[c for c, _ in cols]]}
        props[tname] = {"type": "array", "items": row}
        req.append(tname)
    return {"type": "object", "properties": props, "required": req}


CLASSIFY_SCHEMA = {"type": "object", "properties": {
    "doc_type": {"type": "string", "enum": DOC_TYPES}, "confidence": CONF,
    "title": {"type": "string"}, "reason": {"type": "string"}}, "required": ["doc_type", "confidence", "title", "reason"]}

DAMAGE_TYPES = ["water_staining", "standing_water", "wet_saturated_material", "swelling_warping", "delamination_peeling",
                "possible_microbial_growth", "cracking", "sagging_collapse", "rust_corrosion", "burn_char", "soot_smoke_staining",
                "broken_shattered", "missing_material", "debris", "other"]
COMPONENTS = ["ceiling", "wall", "floor", "baseboard_trim", "door", "window", "cabinet_counter", "fixture", "shelving",
              "equipment", "inventory_contents", "roof", "plumbing", "electrical", "hvac", "signage", "exterior", "other"]

PHOTO_SCHEMA = {"type": "object", "properties": {
    "is_damage_photo": {"type": "boolean"},
    "area": {"type": "string"},
    "image_quality": {"type": "string", "enum": ["good", "fair", "poor"]},
    "observations": {"type": "array", "maxItems": 6, "items": {"type": "object", "properties": {
        "component": {"type": "string", "enum": COMPONENTS},
        "damage_type": {"type": "string", "enum": DAMAGE_TYPES},
        "severity": {"type": "string", "enum": ["minor", "moderate", "severe"]},
        "description": {"type": "string"},
        "box_2d": {"type": "array", "items": {"type": "integer"}, "minItems": 4, "maxItems": 4},
        "confidence": CONF}, "required": ["component", "damage_type", "severity", "description", "box_2d", "confidence"]}},
    "limitations": {"type": "array", "items": {"type": "string"}},
    "summary": {"type": "string"}},
    "required": ["is_damage_photo", "area", "image_quality", "observations", "limitations", "summary"]}
