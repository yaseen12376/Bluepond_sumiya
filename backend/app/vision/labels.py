"""Printed labels of every extracted field (labels-v2, 27 Nov 2026), for the second field reader (vision/kv.py).

labels-v2 (27 Nov): a form's contact block ("Contact Information: name  email  phone  X 1512" on one line) is a label
of all three contact fields. On the first real FNOL the reader knew only "Phone" and "Email", found them in another
block (a reporting adjuster's, on p. 6) and called the right contact phone a misread.

Each field of schemas.FIELDS gets the wordings forms print in front of (or above) its value: carrier FNOL forms and
the ACORD 1 property loss notice ("Date of loss", "DOL", "Loss date"), declarations pages ("Policy No.", "Policy #"),
adjuster reports, estimates (Xactimate's "Date Est. Completed", "Replacement Cost Value") and invoices ("Invoice
Total", "Amount Due"). Labels are compared after `norm_label`: lower case, "&" read as "and", "No." / "#" / "Num" read
as "number", parenthesised qualifiers ("(as reported)", "(RCV)", an unclosed "(loss") and leading numbering ("4.",
"a)") dropped, punctuation removed. A label matches a printed cell exactly; a label of two or more words also
matches the start of a longer cell ("Overhead (10%) and profit (10%) on sections B, C, F"), at most PREFIX_TAIL
words longer.

`role` picks one of several values printed after one label: "Policy period: From January 1, 2026 to December 31,
2026" gives period_start the first date and period_end the second.

Fields whose value is a paraphrase ("at most two sentences") have no labels: a copied label cannot confirm them.
"""
from __future__ import annotations

import re
from functools import lru_cache

VERSION = "labels-v2"
PREFIX_TAIL = 5  # a long label may be followed by this many more words in its cell

_ADDRESS = ["property address", "loss location", "location of loss", "loss address", "address of loss",
            "property location", "risk address", "insured location", "premises address", "location address",
            "address of property", "loss site", "job address", "property"]
_DOL = ["date of loss", "dol", "loss date", "date of occurrence", "occurrence date", "date loss occurred",
        "loss occurred", "date and time of loss", "date time of loss", "incident date", "date of incident",
        "date of damage"]
_CAUSE = ["cause of loss", "cause", "cause of damage", "loss cause", "cause of the loss", "peril", "reported cause"]
_POLICY = ["policy number", "policy", "policy id", "pol number", "policy numbers", "insurance policy number",
           "policy contract number"]
_CLAIM = ["claim number", "claim", "claim id", "claim reference", "claim ref", "carrier claim number",
          "insurance claim number", "claim file number"]
_INSURED = ["named insured", "insured", "insured name", "name of insured", "insureds name", "first named insured",
            "policyholder", "policy holder", "policyholder name", "insured party"]
_CARRIER = ["carrier", "insurer", "insurance company", "insurance carrier", "writing company", "company name insurer",
            "issuing company"]
# a contact block: the name, email and phone printed after one label (each field takes the value of its own kind)
_CONTACT = ["contact information", "contact info", "contact details", "point of contact", "claimant contact",
            "insured contact", "contact for this claim"]

LABELS: dict[str, list[str]] = {
    # FNOL / loss notice
    "claim_number": _CLAIM,
    "policy_number": _POLICY,
    "carrier": _CARRIER,
    "insured_name": _INSURED,
    "property_address": _ADDRESS,
    "date_of_loss": _DOL,
    "date_reported": ["date reported", "reported date", "date of report", "report date", "reported on",
                      "date notified", "notice date", "date first reported", "fnol date", "date of notice",
                      "notification date", "date claim reported"],
    "loss_type": ["loss type", "type of loss", "kind of loss", "loss category", "peril type", "claim type"],
    "cause_of_loss": _CAUSE,
    "reported_amount": ["estimated amount of loss", "estimated loss", "estimated loss amount", "amount of loss",
                        "loss estimate", "loss amount", "estimated damage", "estimated damages", "reported amount",
                        "claimed amount", "amount claimed", "estimate of loss", "estimated value of loss"],
    "contact_name": ["contact name", "contact", "contact person", "name of contact", "primary contact",
                     "contact for inspection", "person to contact", *_CONTACT],
    "contact_phone": ["phone", "contact phone", "telephone", "tel", "phone number", "telephone number",
                      "contact telephone", "mobile", "cell", "cell phone", "business phone", "primary phone",
                      "contact", *_CONTACT],
    "contact_email": ["email", "e mail", "email address", "e mail address", "contact email", "contact", *_CONTACT],
    # policy declarations
    "named_insured": _INSURED,
    "period_start": ["effective date", "policy effective date", "inception date", "effective", "policy period",
                     "period", "coverage period", "term", "policy term"],
    "period_end": ["expiration date", "expiry date", "policy expiration date", "expiration", "expires",
                   "policy period", "period", "coverage period", "term", "policy term"],
    "limit_building": ["building", "building limit", "limit building", "building coverage", "coverage a building",
                       "coverage a dwelling", "dwelling", "building limit of insurance"],
    "limit_contents": ["business personal property", "bpp", "contents", "contents limit", "personal property",
                       "coverage c", "coverage c personal property", "business personal property limit"],
    "deductible": ["deductible", "per occurrence deductible", "deductible amount", "all other perils deductible",
                   "aop deductible", "ded", "policy deductible", "less deductible"],
    "mold_sublimit": ["fungus wet rot bacteria", "fungus wet rot and bacteria", "mold sublimit", "mold sub limit",
                      "mold", "fungus", "fungi", "mold fungus sublimit", "limited fungi coverage",
                      "fungi wet rot bacteria", "mold limit"],
    "valuation": ["valuation", "valuation basis", "loss settlement", "valuation method", "loss valuation"],
    "business_income": ["business income", "business interruption", "bi", "loss of income",
                        "business income coverage", "business income and extra expense"],
    # adjuster report
    "adjuster_name": ["adjuster", "adjuster name", "field adjuster", "independent adjuster", "inspected by",
                      "adjuster assigned", "claims adjuster"],
    "organization": ["adjusting company", "adjusting firm", "organization", "firm", "agency", "engineering firm"],
    "inspection_date": ["inspection date", "date of inspection", "date inspected", "inspected on",
                        "site inspection date", "inspection", "date of site visit", "site visit"],
    "inspection_method": ["inspection method", "method of inspection", "inspection type", "type of inspection"],
    "loss_location": _ADDRESS,
    "damage_scope": ["damage scope", "scope of damage", "extent of damage", "damages observed"],
    "pre_existing": ["pre existing damage", "pre existing", "prior damage", "unrelated damage",
                     "pre existing conditions"],
    "further_investigation": ["further investigation", "items for further investigation", "pending investigation",
                              "further investigation required"],
    "recommended_reserve": ["recommended reserve", "reserve", "indemnity reserve", "loss reserve",
                            "recommended indemnity reserve", "reserve indemnity"],
    "expense_reserve": ["expense reserve", "expense", "lae reserve", "adjusting expense reserve",
                        "expense reserve lae"],
    # estimate
    "estimate_id": ["estimate id", "estimate number", "estimate", "estimate name", "estimate ref",
                    "estimate reference", "file number"],
    "version": ["version", "revision", "rev", "estimate version", "revision number", "version number"],
    "estimate_date": ["estimate date", "date of estimate", "date est completed", "date estimate completed",
                      "date completed", "date prepared", "prepared on", "estimate completed"],
    "vendor": ["prepared by", "contractor", "vendor", "contractor name", "company", "estimator company", "remit to",
               "from", "vendor name", "issued by"],
    "rcv": ["replacement cost value", "rcv", "total rcv", "rcv total", "replacement cost", "total replacement cost",
            "replacement cost total"],
    "depreciation": ["less depreciation", "depreciation", "total depreciation", "recoverable depreciation",
                     "less recoverable depreciation", "depreciation total"],
    "acv": ["actual cash value", "acv", "total acv", "acv total", "actual cash value total"],
    "overhead_profit": ["overhead and profit", "o and p", "op", "overhead profit", "overhead and profit total"],
    # invoice
    "invoice_number": ["invoice number", "invoice", "invoice id", "inv number", "bill number", "invoice ref"],
    "invoice_date": ["invoice date", "date of invoice", "date", "billing date", "date issued", "issue date",
                     "inv date"],
    "total": ["total due", "invoice total", "amount due", "balance due", "total amount due", "grand total", "total",
              "total amount", "invoice amount", "amount payable", "please pay"],
    "reference": ["reference", "insurance claim", "claim reference", "po number", "purchase order", "job number",
                  "work order", "estimate reference", "your reference", "customer reference"],
    # correspondence / payment record
    "subject": ["subject", "re", "regarding"],
    "sender": ["from", "sender", "sent by"],
    "letter_date": ["date", "letter date", "dated", "date sent", "sent"],
    "payment_ref": ["payment reference", "payment ref", "payment number", "payment id", "check number",
                    "cheque number", "transaction reference", "eft reference", "remittance number"],
    "amount": ["amount", "payment amount", "amount paid", "check amount", "net payment", "total paid"],
    "payment_date": ["payment date", "date paid", "paid on", "check date", "date of payment", "issue date"],
    # engineering report
    "engineer_name": ["engineer", "engineer name", "prepared by", "professional engineer", "inspected by"],
    # statement of values (spreadsheets are read by rules; kept for completeness)
    "total_tiv": ["total tiv", "total insured value", "tiv total"],
    "total_building": ["total building", "building total"],
    "total_contents": ["total contents", "contents total", "total bpp"],
    "total_bi": ["total bi", "total business income", "bi total"],
    # other
    "title": ["title", "document title"],
    "doc_date": ["date", "document date", "dated"],
}

# which printed value after the label is the field's: index into the values of its kind found in the cell
ROLE = {("period_start", "policy period"): 0, ("period_end", "policy period"): 1,
        ("period_start", "period"): 0, ("period_end", "period"): 1,
        ("period_start", "coverage period"): 0, ("period_end", "coverage period"): 1,
        ("period_start", "term"): 0, ("period_end", "term"): 1,
        ("period_start", "policy term"): 0, ("period_end", "policy term"): 1}

# labels that stand for their field on any document: a cell printing one of them is a label, never another
# field's value (on a policy, "Replacement Cost" under "Valuation" is a value; rcv is no policy field)
COMMON = ["claim_number", "policy_number", "insured_name", "named_insured", "date_of_loss", "property_address",
          "loss_location", "contact_name", "contact_phone", "contact_email", "invoice_number", "estimate_id",
          "payment_ref"]

# paraphrased fields ("at most two sentences"): the reader leaves them alone
PARAPHRASE = {"loss_description", "recommended_scope", "assumptions", "findings", "summary"}

# a field's labels never stand for another value printed under a longer, more specific label
EXCLUDE = {
    "date_of_loss": ["date of loss report"],
    "total": ["subtotal", "sub total", "total tax", "tax total", "total paid", "total credits"],
    "property_address": ["property type", "property damage"],
    "loss_location": ["property type", "property damage"],
    "deductible": ["deductible waived"],
    "reserve": [],
}


_NUMBER_WORDS = re.compile(r"\b(?:no|num|nbr|nr)\b\.?|#")
_PAREN = re.compile(r"\([^)]*\)|\([^)]*$|\[[^\]]*\]")
_ENUM = re.compile(r"^\s*(?:\d{1,2}|[a-z]|[ivx]{1,4})[.)]\s+", re.I)


@lru_cache(maxsize=65536)
def norm_label(text: str) -> str:
    """'Policy No.:' -> 'policy number'; 'Cause of loss (as reported)' -> 'cause of loss'; '4. Recommended repair
    scope' -> 'recommended repair scope'; 'O&P' -> 'o and p'; 'Pre-existing damage' -> 'pre existing damage'."""
    t = str(text or "")
    t = _ENUM.sub("", t)
    t = _PAREN.sub(" ", t)
    t = t.replace("&", " and ").replace("'s ", "s ").replace("’s ", "s ")
    t = _NUMBER_WORDS.sub(" number ", t.lower())
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return " ".join(t.split())


_NORM: dict[str, list[str]] = {}


def labels_for(field: str) -> list[str]:
    """The field's labels, normalised, longest first (so 'policy number' is tried before 'policy')."""
    if field not in _NORM:
        out = list(dict.fromkeys(norm_label(x) for x in LABELS.get(field, []) if norm_label(x)))
        _NORM[field] = sorted(out, key=lambda s: (-len(s.split()), -len(s)))
    return _NORM[field]


@lru_cache(maxsize=262144)
def match(field: str, cell_text: str, prefix: bool = True) -> str | None:
    """The field's label that the printed cell `cell_text` is, or None. Exact after normalising; with `prefix`, a
    label of two or more words also matches the start of a cell that runs at most PREFIX_TAIL words further (the
    reader allows that only for fields whose value has a shape of its own: amounts, dates, identifiers)."""
    c = norm_label(cell_text)
    if not c or field in PARAPHRASE:
        return None
    for ex in EXCLUDE.get(field, []):
        if c == ex or c.startswith(ex + " "):
            return None
    for lab in labels_for(field):
        if c == lab:
            return lab
        if prefix and len(lab.split()) >= 2 and c.startswith(lab + " ") and len(c.split()) - len(lab.split()) <= PREFIX_TAIL:
            return lab
    return None


@lru_cache(maxsize=1)
def _all_labels() -> tuple[frozenset[str], tuple[str, ...]]:
    every = {norm_label(x) for xs in LABELS.values() for x in xs} - {""}
    return frozenset(every), tuple(sorted(x for x in every if len(x.split()) >= 2))


@lru_cache(maxsize=65536)
def is_label(cell_text: str) -> bool:
    """Whether a printed cell is the label of any field (a label next to a label is not its value)."""
    c = norm_label(cell_text)
    if not c:
        return False
    exact, multi = _all_labels()
    if c in exact:
        return True
    n = len(c.split())
    return any(c.startswith(x + " ") and n - len(x.split()) <= PREFIX_TAIL for x in multi)


def any_label(cell_text: str, fields=None) -> bool:
    """Whether a printed cell is a label: of any of `fields`, or of any field at all when `fields` is None."""
    if fields is None:
        return is_label(cell_text)
    return any(match(f, cell_text) for f in fields)


def role(field: str, label: str) -> int:
    return ROLE.get((field, label), 0)
