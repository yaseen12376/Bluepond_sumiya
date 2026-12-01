"""Document classes (PRD 6) and the fields/tables extracted from each. Field kinds come from
grounding.kind_of(name), so naming a field is enough to get the right verification."""
from __future__ import annotations

DOC_TYPES = ["fnol", "policy", "adjuster_report", "estimate", "invoice", "photo", "engineering_report",
             "correspondence", "sov", "endorsement", "supporting_report", "statement_of_loss", "settlement_letter",
             "other"]  # PRD v2.1 §7.3 adds sov .. settlement_letter (classify-v5)
DOC_LABELS = {"fnol": "FNOL (first notice of loss)", "policy": "Insurance policy", "adjuster_report": "Adjuster report",
              "estimate": "Repair estimate", "invoice": "Invoice", "photo": "Damage photograph",
              "engineering_report": "Engineering report", "correspondence": "Correspondence / payment record",
              "sov": "Statement of values (SOV)", "endorsement": "Policy endorsement",
              "supporting_report": "Supporting report", "statement_of_loss": "Statement of Loss",
              "settlement_letter": "Settlement letter", "other": "Other document"}
# supporting_report's report_kind values (PRD v2.1 §12.1)
REPORT_KINDS = ["plumber", "fire", "police", "weather", "engineering", "mold", "technician", "flood", "impact", "drying",
                "other"]
# What each class means, for the classifier's prompt (classify-v4). DOC_LABELS stay the short names the app shows.
DOC_DESCRIPTIONS = {
    "fnol": "FNOL (first notice of loss): the first report of the loss to the insurer - a property loss notice form "
            "(such as ACORD 1), a carrier's or TPA's first-notice / new-claim report, or an email or letter that reports "
            "a new loss",
    "policy": "Insurance policy: declarations, coverage forms, endorsements and schedules of the policy",
    "adjuster_report": "Adjuster report: an adjuster's or adjusting firm's field inspection, preliminary, supplemental, "
                       "status or final report (damage inventory, reserves or Estimate of Loss, cause and scope notes, "
                       "experts it assigned), with its photo log. A report that assigns or mentions an engineer is still "
                       "an adjuster report",
    "estimate": "Repair estimate: a contractor's or estimator's priced scope of repairs, with line items, RCV/ACV and "
                "depreciation (the estimate itself, not a letter that encloses or mentions one)",
    "invoice": "Invoice: a vendor's or contractor's bill for work done or goods supplied, with an amount due (the bill "
               "itself, not a letter about one)",
    "photo": "Damage photograph: a photo of the property or of the damage (not a photo of a document)",
    "engineering_report": "Engineering report: a report written and signed by the engineer or expert themself (their "
                          "findings on cause, structure or building systems), not an adjuster's report that assigns one",
    "correspondence": "Correspondence / payment record: letters and emails that do not report the loss for the first "
                      "time (acknowledgements, requests, status updates, cover letters that enclose or mention an "
                      "estimate, invoice or report), payment advices and remittances",
    "sov": "Statement of values (SOV): the schedule of insured locations and buildings with their values",
    "endorsement": "Policy endorsement: a stand-alone change to the policy (added or deleted locations, coverage or "
                   "deductible changes) with its own endorsement number and effective date",
    "supporting_report": "Supporting report: a trade or official report on the loss that is not the adjuster's or an "
                         "estimate - plumber or leak-detection report, drying / moisture log, fire or police report, "
                         "weather report, mold assessment, technician report",
    "statement_of_loss": "Statement of Loss: the carrier's or adjuster's loss summary that bridges the estimate to the "
                         "amount payable (deductible, depreciation, prior payments, net claim)",
    "settlement_letter": "Settlement letter: the letter that offers or confirms the settlement amount to the insured or "
                         "payee, with gross / net amounts and release terms",
    "other": "Other document: anything not listed above",
}
# Types found by rules, not offered to the classifier model (its prompt and classes stay as measured): a statement of
# values is recognised in a spreadsheet by its columns. A person can still set these types on any document.
RULE_TYPES: dict[str, str] = {}  # sov was rules-only before PRD v2.1; a spreadsheet SOV is still found by its columns
TYPE_LABELS = {**DOC_LABELS, **RULE_TYPES}
ALL_TYPES = [*DOC_TYPES[:-1], *RULE_TYPES, DOC_TYPES[-1]]  # "other" stays last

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
        ("participation_pct", "the carrier's participation / share percentage, if printed"),
        ("deductible_water", "water damage deductible, if different from the per-occurrence deductible"),
        ("deductible_wind_hail", "wind / hail deductible, if printed"),
        ("deductibles_by_peril", "every peril-specific deductible as written, semicolon separated"),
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
        ("report_number", "report number / id, e.g. AR-2"),
        ("report_sequence", "which report this is (1 for the first or preliminary report, 2 for the next, ...)"),
        ("report_date", "report date"),
        ("participation_pct", "the carrier's participation / share percentage the report applies, if stated"),
        ("estimate_of_loss", "the adjuster's estimate of loss amount, if stated"),
        ("experts", "each expert or vendor retained as \"name, firm, discipline, fee $amount\" (fee only if stated), "
                    "with a semicolon only between different experts"),
        ("referenced_reports", "other reports the adjuster cites or awaits, semicolon separated"),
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
        ("overhead", "overhead amount, if printed separately"),
        ("profit", "profit amount, if printed separately"),
        ("line_item_total", "line item total before overhead, profit and tax"),
        ("sales_tax", "sales tax total"),
        ("rec_depreciation", "recoverable depreciation total"),
        ("nonrec_depreciation", "non-recoverable depreciation total"),
        ("deductible", "deductible applied, if printed"),
        ("net_claim", "net claim amount, if printed"),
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
    "sov": [
        ("locations", "number of location / building rows listed"),
        ("total_tiv", "total insured value (TIV) of all locations"),
        ("total_building", "total building value"),
        ("total_contents", "total contents / business personal property value"),
        ("total_bi", "total business income value"),
    ],
    "endorsement": [
        ("endorsement_number", "endorsement number(s)"),
        ("policy_number", "policy number"),
        ("effective_date", "endorsement effective date"),
        ("change_summary", "what the endorsement changes (locations added or deleted, coverage, deductibles), as written"),
        ("location_address", "location address the endorsement adds, deletes or changes, if any"),
    ],
    "supporting_report": [
        ("report_kind", "kind of report: plumber, fire, police, weather, engineering, mold, technician, flood, impact, "
                        "drying or other"),
        ("report_number", "report number / id"),
        ("company", "company or agency that issued the report"),
        ("author", "author / technician name"),
        ("report_date", "report date"),
        ("cause_stated", "cause of loss as stated in the report, if any"),
        ("findings", "key findings as written, at most two sentences"),
        ("readings", "moisture readings or measurements as written, at most two sentences (empty if none)"),
        ("equipment_days", "drying equipment and days as written (empty if none)"),
    ],
    "statement_of_loss": [
        ("sol_number", "statement of loss number / id"),
        ("sol_version", "version or status as printed, e.g. Preliminary or Final"),
        ("sol_date", "statement date"),
        ("estimate_basis_amount", "replacement cost (RCV) or estimate amount the statement starts from"),
        ("rec_depreciation", "recoverable depreciation"),
        ("nonrec_depreciation", "non-recoverable depreciation"),
        ("deductible", "deductible applied"),
        ("participation_pct", "participation / share percentage applied, if any"),
        ("prior_payments", "prior payments deducted"),
        ("expenses_total", "invoices / expenses added, if any"),
        ("net_payable", "net amount payable"),
    ],
    "settlement_letter": [
        ("letter_number", "letter number / reference"),
        ("letter_date", "letter date"),
        ("payee", "payee(s) as written"),
        ("gross_amount", "gross settlement amount"),
        ("deductible", "deductible stated"),
        ("prior_payments", "prior payments stated"),
        ("net_payable", "net settlement amount"),
        ("release_terms", "release or acceptance terms, at most two sentences"),
        ("sol_reference", "statement of loss the letter refers to, if any"),
    ],
    "other": [("title", "document title"), ("doc_date", "document date"), ("summary", "one-sentence summary")],
}

TABLES: dict[str, tuple[str, str, list[tuple[str, str]]]] = {
    "estimate": ("line_items", "every priced line item row of the estimate table, in order",
                 [("code", "line code, e.g. A1"), ("room", "room or section heading the row is listed under, if any"),
                  ("description", "description"), ("qty", "quantity"), ("unit", "unit"),
                  ("unit_price", "unit price"), ("tax", "sales tax of the line, if printed"),
                  ("op", "overhead and profit (O&P) of the line, if printed"), ("total", "line total (RCV)"),
                  ("dep_pct", "depreciation percent, if printed"),
                  ("depreciation", "line depreciation amount, if printed"), ("acv", "line actual cash value (ACV), if printed")]),
    "invoice": ("line_items", "every charge row of the invoice table, in order",
                [("room", "section heading the row is listed under, if any"), ("description", "description"),
                 ("qty", "quantity"), ("unit", "unit"), ("unit_price", "unit price"), ("total", "line amount")]),
    "adjuster_report": ("damage_items", "every row of the damage inventory table",
                        [("id", "damage id, e.g. DMG-01"), ("component", "damaged component"), ("location", "location / room"),
                         ("damage_type", "damage observed, as written"), ("severity", "severity as written"),
                         ("measured", "measured quantity with its unit, as written"), ("photo_refs", "photo ids, e.g. P-01")]),
    "policy": ("clauses", "the coverage sections, exclusions, conditions and endorsements that mention water, mold/fungus, "
               "deductible, valuation or business income",
               [("ref", "section or endorsement reference, e.g. B.1.g or WD-01"), ("title", "heading"),
                ("summary", "one sentence faithful to the wording")]),
    "sov": ("locations", "every location row of the statement of values",
            [("location_no", "location number"), ("building_no", "building number"), ("address", "street address"),
             ("city", "city"), ("state", "state"), ("zip", "ZIP code"), ("occupancy", "occupancy"),
             ("building_value", "building value"), ("contents_value", "contents value"), ("bi_value", "business income value"),
             ("tiv", "total insured value")]),
}

# fields re-checked by the second-opinion model; disagreement forces review
CRITICAL = {
    "fnol": ["policy_number", "insured_name", "date_of_loss", "reported_amount"],
    "policy": ["policy_number", "period_start", "period_end", "limit_building", "limit_contents", "deductible"],
    "adjuster_report": ["inspection_date", "recommended_reserve"],
    "estimate": ["rcv", "depreciation", "acv"],
    "invoice": ["invoice_number", "invoice_date", "total"],
    "correspondence": ["payment_ref", "amount", "payment_date"],
    "statement_of_loss": ["deductible", "prior_payments", "net_payable"],
    "settlement_letter": ["gross_amount", "net_payable"],
}

CONF = {"type": "string", "enum": ["high", "medium", "low"]}


def field_schema() -> dict:
    return {"type": "object", "properties": {"value": {"type": "string"}, "lines": {"type": "array", "items": {"type": "string"}},
                                             "confidence": CONF}, "required": ["value", "lines", "confidence"]}


def _table_schema(doc_type: str) -> tuple[str, dict]:
    tname, _, cols = TABLES[doc_type]
    row = {"type": "object", "properties": {"lines": {"type": "array", "items": {"type": "string"}},
                                            **{c: {"type": "string"} for c, _ in cols}},
           "required": ["lines", *[c for c, _ in cols]]}
    return tname, {"type": "array", "items": row}


def extraction_schema(doc_type: str, fields: list[str] | None = None, with_table: bool = True) -> dict:
    """One object per call: the requested fields (all of the type's fields when `fields` is None), then the type's
    table when `with_table`. The table comes last, so an answer cut off mid-table still has every field."""
    names = [n for n, _ in FIELDS.get(doc_type, FIELDS["other"])] if fields is None else list(fields)
    props = {n: field_schema() for n in names}
    req = list(names)
    if with_table and doc_type in TABLES:
        tname, ts = _table_schema(doc_type)
        props[tname] = ts
        req.append(tname)
    return {"type": "object", "properties": props, "required": req}


def sparse_schema(doc_type: str, fields: list[str], with_table: bool = True) -> dict:
    """EXTRACT_SPARSE: only the fields a page group prints, as a list, so a group that prints two of fourteen fields
    writes two entries instead of fourteen empty ones."""
    item = {"type": "object", "properties": {"field": {"type": "string", "enum": list(fields)}, "value": {"type": "string"},
                                             "lines": {"type": "array", "items": {"type": "string"}}, "confidence": CONF},
            "required": ["field", "value", "lines", "confidence"]}
    props: dict = {"found": {"type": "array", "items": item}}
    req = ["found"]
    if with_table and doc_type in TABLES:
        tname, ts = _table_schema(doc_type)
        props[tname] = ts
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
    "subject": {"type": "string"},  # photo-v3: what the photo shows, in a few words
    "image_kind": {"type": "string", "enum": ["damage_photo", "document", "diagram", "other"]},
    "caption_match": {"type": "string", "enum": ["yes", "partly", "no", "unclear", "none"]},
    "caption_note": {"type": "string"},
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
    # summary before limitations, and at most 6 of them: Qwen3-VL repeated a limitation until the output cap, so the
    # summary after it was never written (14 Nov, 2 of 8 eval photos). Answers that end normally give 2 to 6
    "summary": {"type": "string"},
    "limitations": {"type": "array", "maxItems": 6, "items": {"type": "string"}}},
    "required": ["subject", "image_kind", "caption_match", "caption_note", "is_damage_photo", "area", "image_quality",
                 "observations", "summary", "limitations"]}


# photo-v4 (19 Nov 2026, vision/photo_claims.py): the photo is described blind (no caption, no claim text), then
# claims the description cannot settle are asked as neutral questions. Extent is a coarse share of what is in frame.
EXTENT_ENUM = ["none", "under 10%", "10-50%", "50-90%", "all visible", "unclear"]
YES_NO = {"type": "string", "enum": ["yes", "no", "unclear"]}
BOX = {"type": "array", "items": {"type": "integer"}, "minItems": 4, "maxItems": 4}
PHOTO_DESCRIBE_SCHEMA = {"type": "object", "properties": {
    "subject": {"type": "string"},
    "image_kind": {"type": "string", "enum": ["damage_photo", "document", "diagram", "other"]},
    "framing": {"type": "string", "enum": ["wide", "medium", "close_up"]},
    "image_quality": {"type": "string", "enum": ["good", "fair", "poor"]},
    "area": {"type": "string"},
    "components": {"type": "array", "maxItems": 6, "items": {"type": "object", "properties": {
        "name": {"type": "string", "enum": COMPONENTS}, "fully_in_frame": YES_NO},
        "required": ["name", "fully_in_frame"]}},
    "conditions": {"type": "array", "maxItems": 6, "items": {"type": "object", "properties": {
        "component": {"type": "string", "enum": COMPONENTS},
        "type": {"type": "string", "enum": DAMAGE_TYPES},
        "extent_in_frame": {"type": "string", "enum": EXTENT_ENUM},
        "count": {"type": "integer"},
        "visual_severity": {"type": "string", "enum": ["minor", "moderate", "severe"]},
        "description": {"type": "string"},
        "box_2d": BOX},
        "required": ["component", "type", "extent_in_frame", "count", "visual_severity", "description", "box_2d"]}},
    "summary": {"type": "string"},
    "not_visible": {"type": "array", "maxItems": 4, "items": {"type": "string"}}},
    "required": ["subject", "image_kind", "framing", "image_quality", "area", "components", "conditions", "summary",
                 "not_visible"]}
PHOTO_TAG_SCHEMA = {"type": "object", "properties": {  # the quick tag for photos no text describes (about 40 tokens)
    "subject": {"type": "string"}, "image_kind": {"type": "string", "enum": ["damage_photo", "document", "diagram", "other"]},
    "damage_visible": YES_NO, "components": {"type": "array", "maxItems": 3, "items": {"type": "string", "enum": COMPONENTS}}},
    "required": ["subject", "image_kind", "damage_visible", "components"]}


def photo_verify_schema(kinds: list[str]) -> dict:
    """One answer per question q1..qn, shaped by the question's kind (photo_claims.settle asks them)."""
    shapes = {
        "present": YES_NO,
        "opposite": YES_NO,
        "damage": {"type": "array", "maxItems": 3, "items": {"type": "string", "enum": [*DAMAGE_TYPES, "none", "unclear"]}},
        "extent": {"type": "object", "properties": {"share": {"type": "string", "enum": EXTENT_ENUM}, "whole_in_frame": YES_NO,
                                                    "box_2d": BOX}, "required": ["share", "whole_in_frame", "box_2d"]},
        "count": {"type": "string"},
    }
    props = {f"q{i}": shapes[k] for i, k in enumerate(kinds, 1)}
    return {"type": "object", "properties": props, "required": list(props)}


# photo-v5 (26 Nov 2026, tasks/photo_v5.py): the quick look's scene, parts a claim file shows that photo-v3 had no word
# for (an elevator door was filed as "electrical"), the full read judging first (damage_visible before anything else),
# and the close-up check's two answers per crop. photo-v3 keeps COMPONENTS and PHOTO_SCHEMA unchanged
COMPONENTS_V5 = [c for c in COMPONENTS if c != "other"] + ["elevator", "appliance", "furniture", "other"]
SCENES = ["close_up", "room", "exterior", "document_sign", "equipment", "other"]
PHOTO_QUICK_SCHEMA = {"type": "object", "properties": {
    "subject": {"type": "string"}, "scene": {"type": "string", "enum": SCENES}, "damage_visible": YES_NO},
    "required": ["subject", "scene", "damage_visible"]}
PHOTO_V5_SCHEMA = {"type": "object", "properties": {
    "damage_visible": YES_NO,
    "subject": {"type": "string"},
    "scene": {"type": "string", "enum": SCENES},
    "caption_match": {"type": "string", "enum": ["yes", "partly", "no", "unclear", "none"]},
    "caption_note": {"type": "string"},
    "area": {"type": "string"},
    "image_quality": {"type": "string", "enum": ["good", "fair", "poor"]},
    "observations": {"type": "array", "maxItems": 6, "items": {"type": "object", "properties": {
        "component": {"type": "string", "enum": COMPONENTS_V5},
        "damage_type": {"type": "string", "enum": DAMAGE_TYPES},
        "severity": {"type": "string", "enum": ["minor", "moderate", "severe"]},
        "description": {"type": "string"},
        "box_2d": BOX,
        "confidence": CONF}, "required": ["component", "damage_type", "severity", "description", "box_2d", "confidence"]}},
    "summary": {"type": "string"},
    "limitations": {"type": "array", "maxItems": 6, "items": {"type": "string"}}},
    "required": ["damage_visible", "subject", "scene", "caption_match", "caption_note", "area", "image_quality",
                 "observations", "summary", "limitations"]}


def photo_check_schema(n: int) -> dict:
    """The close-up check: for crop i, c{i}_damage (up to 3 damage types, or none, or unclear) and c{i}_clean."""
    props: dict = {}
    for i in range(1, n + 1):
        props[f"c{i}_damage"] = {"type": "array", "maxItems": 3,
                                 "items": {"type": "string", "enum": [*DAMAGE_TYPES, "none", "unclear"]}}
        props[f"c{i}_clean"] = YES_NO
    return {"type": "object", "properties": props, "required": list(props)}
