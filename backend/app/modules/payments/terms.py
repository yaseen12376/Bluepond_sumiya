"""What property-claim documents print, and where (terms-v1, 6 Dec 2026): a shared glossary for the readers and rules.

Each document kind below is built the same way whoever printed it. The rules that read a field or sort a line ask this
module what a printed label means and which block of the document it belongs to, instead of each keeping its own word
list. Data and pure helpers only: no database, no model. Other modules (the photo session's included) import it
read-only.

Why it exists (CLM-90017, 6 Dec 2026):
- An Xactimate estimate prints its totals in several places. Only the **summary block** ("Summary for Dwelling") holds
  the estimate's own Line Item Total, tax, O&P, RCV, depreciation, ACV, deductible and Net Claim. A room's "Totals:"
  row prints that room's TAX | O&P | TOTAL columns, and a recap row prints a room's or category's subtotal with its
  share of the estimate. The reader took the estimate's depreciation, ACV, line item total and sales tax from a
  room's "Totals:" row (p21), and its O&P from the category recap's "O&P Items Subtotal" (p29).
- An AIA G702/G703 pay application bills by trade category (the estimate's "Recap by Category", to the cent), plus
  O&P and tax as lines of their own, and may carry billing corrections that net to zero. Its category lines were
  compared with the estimate's single line items, so nothing matched and 12 charges ($127,920.20) were flagged.

Grounding (public descriptions of the forms; no claim data was sent anywhere):
- Xactimate reports: Xactware help, "What information is in Estimate reports?" (recaps list line item costs by room or
  category with their percentage of the estimate total, without tax or O&P); sample final-draft reports (GAF, NEDES,
  Travelers, Liberty Mutual, Progressive guides): Line Item Total, Material Sales Tax, Overhead, Profit, Replacement
  Cost Value, Less Depreciation (recoverable / non-recoverable), Actual Cash Value, Less Deductible, Net Claim, "Net
  Claim if Depreciation is Recovered"; Net Claim equals RCV when no depreciation or deductible is printed.
- AIA G702-1992 (Application and Certificate for Payment) lines 1-9 and G703-1992 (Continuation Sheet) columns A-I:
  AIA instructions and contractor guides (Procore, Levelset, Autodesk, Mastt): line 3 = 1 + 2, line 6 = 4 - 5,
  line 8 = 6 - 7, line 9 = 3 - 6; column G = D + E + F, % = G / C, H = C - G.
- ACORD 1 Property Loss Notice: date and time of loss, kind of loss, location of loss, description of loss & damage.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

VERSION = "terms-v1"

# ---------------------------------------------------------------- estimates (Xactimate, Symbility and look-alikes)
# The summary block: the estimate's own totals, one label and one amount a line, under a heading such as "Summary for
# Dwelling", "Summary for Coverage A - Dwelling", "Summary" or "Estimate Summary". Order matters: the first pattern that
# matches a label names it (the recoverable and non-recoverable kinds before plain depreciation).
SUMMARY_LABELS: list[tuple[str, str]] = [
    ("line_item_total", r"line\s+items?\s+total|total\s+line\s+items?"),
    ("subtotal", r"sub-?\s*total"),
    ("sales_tax", r"(?:material\s+)?sales\s+tax|total\s+tax\b.*|material\s+tax|(?:cleaning|labor)\s+(?:mtl\s+)?tax|tax"),
    ("overhead_profit", r"o\s*&\s*p|overhead\s+(?:&|and)\s+profit|overhead\s*/\s*profit"),
    ("overhead", r"overhead"),
    ("profit", r"profit"),
    ("rcv", r"replacement\s+cost\s+value|total\s+replacement\s+cost|replacement\s+cost|rcv|total\s+rcv"),
    ("nonrec_depreciation", r"(?:less\s+)?non-?\s*recoverable\s+depreciation|(?:less\s+)?depreciation\s*\(?non-?\s*recoverable\)?"),
    ("rec_depreciation", r"(?:less\s+|total\s+)?recoverable\s+depreciation|(?:less\s+)?depreciation\s*\(?recoverable\)?"),
    ("depreciation", r"(?:less\s+|total\s+)?depreciation"),
    ("acv", r"actual\s+cash\s+value|acv"),
    ("deductible", r"(?:less\s+)?(?:applied\s+)?deductible"),
    ("prior_payments", r"(?:less\s+)?(?:prior|previous|advance)\s+payments?"),
    ("net_claim_recovered", r"net\s+claim\s+if\s+depreciation\s+is\s+recovered|net\s+if\s+depreciation\s+is\s+recovered"),
    ("net_claim", r"net\s+claim|net\s+estimate|net\s+actual\s+cash\s+value\s+payment|net\s+payment"),
]
# a label may go on with what it applies to: "Overhead (10%) and profit (10%) on sections B, C, F"
# Other estimating programs put "Total" first, or "Total", "Payable", "Amount" or "Due" last ("Actual Cash Value Total",
# "Net Claim Payable").
_SUMMARY_RE = [(k, re.compile(rf"^(?:total\s+)?(?:{p})(?:\s+(?:total|payable|amount|due))?(?:\s+(?:on|for)\b.*)?$", re.I))
               for k, p in SUMMARY_LABELS]

# fields an estimate's reader extracts that belong to the summary block (vision/schemas FIELDS["estimate"])
SUMMARY_FIELDS = ("line_item_total", "sales_tax", "overhead", "profit", "overhead_profit", "rcv", "depreciation",
                  "rec_depreciation", "nonrec_depreciation", "acv", "deductible", "net_claim")
# printed as "(15,270.00)" or "<1,234.56>": a deduction, kept as its magnitude (grounding.canonical does the same)
DEDUCTIONS = {"depreciation", "rec_depreciation", "nonrec_depreciation", "deductible", "prior_payments"}

SUMMARY_HEAD = re.compile(r"(?i)^\s*(?:summary(?:\s+for\b.*)?|estimate\s+summary|claim\s+summary|coverage\s+summary|"
                          r"settlement\s+summary|summary\s+of\s+(?:loss|claim|estimate))\s*:?\s*$")
# "Recap by Room", "Recap by Category", "Recap of Taxes, Overhead and Profit": shares and subtotals, not the summary
RECAP_HEAD = re.compile(r"(?i)^\s*recap\s+(?:by|of)\b")
RECAP_CATEGORY_HEAD = re.compile(r"(?i)^\s*recap\s+by\s+category\b")
RECAP_ROOM_HEAD = re.compile(r"(?i)^\s*recap\s+by\s+room\b")
# A room's, an area's or a level's totals row ("Totals: Bridal Shop Floor | 11,396.41 | 28,670.12 | 183,417.27",
# "Total: 2nd Floor", "Area Subtotal: 1st Floor", "Total: 606"). Its columns are that part's TAX | O&P | TOTAL (or RCV,
# depreciation, ACV): never the estimate's summary.
PART_TOTAL = re.compile(r"(?i)^\s*(?:totals?|area\s+sub-?totals?|level\s+(?:sub-?)?totals?|room\s+totals?|"
                        r"sub-?totals?)\s*:\s*\S")
# The whole estimate's own totals row ("Line Item Totals: FREEHOLD"): estimate-wide, so a value read from it may be
# right; it is not one of the rows rejected below.
ESTIMATE_TOTALS = re.compile(r"(?i)^\s*line\s+item\s+totals?\s*:")
# A recap row ends with its share of the estimate: "PAINTING | 89,026.28 | 27.36%", "O&P Items Subtotal | 254,319.29 |
# 78.16%", "Total | 30,436.76 | 100.00%"
SHARE_END = re.compile(r"\d+(?:\.\d{1,2})?\s*%\s*$")
# what the category recap's own rows are, other than categories
RECAP_SUBTOTAL = re.compile(r"(?i)^\s*(?:(?:non-?)?\s*o\s*&\s*p\s+items\s+)?sub-?\s*total|^\s*subtotal\s+of\s+areas|"
                            r"^\s*area\s+sub-?total")
RECAP_TOTAL = re.compile(r"(?i)^\s*(?:grand\s+)?totals?\s*$")
RECAP_SECTION = re.compile(r"(?i)^\s*(?:non-?\s*)?o\s*&\s*p\s+items\s*$")  # the "O&P Items | Total | %" header row

# ---------------------------------------------------------------- AIA G702 / G703 pay applications
PAY_APP_TITLES = re.compile(r"(?i)application\s+and\s+certificate\s+for\s+payment|continuation\s+sheet|"
                            r"contractor'?s\s+application\s+for\s+payment|schedule\s+of\s+values|pay\s+application")
# G702 lines, as printed ("1. Original Contract Sum ..... $325,401.48"): key -> label pattern
G702_LINES: list[tuple[str, str]] = [
    ("original_contract_sum", r"original\s+contract\s+sum"),
    ("change_orders", r"net\s+change\s+by\s+change\s+orders?"),
    ("contract_sum_to_date", r"contract\s+sum\s+to\s+date"),
    ("completed_stored", r"total\s+completed\s+(?:&|and)\s+stored\s+to\s+date"),
    ("retainage", r"total\s+retainage"),
    ("earned_less_retainage", r"total\s+earned\s+less\s+retainage"),
    ("previous_certificates", r"less\s+previous\s+certificates?\s+for\s+payments?"),
    ("current_payment_due", r"current\s+payment\s+due"),
    ("balance_to_finish", r"balance\s+to\s+finish"),
]
_G702_RE = [(k, re.compile(p, re.I)) for k, p in G702_LINES]
G702_LABEL = {"original_contract_sum": "Original contract sum", "change_orders": "Net change by change orders",
              "contract_sum_to_date": "Contract sum to date", "completed_stored": "Total completed and stored to date",
              "retainage": "Total retainage", "earned_less_retainage": "Total earned less retainage",
              "previous_certificates": "Less previous certificates for payment",
              "current_payment_due": "Current payment due", "balance_to_finish": "Balance to finish"}
# G703 columns, A to I: item no., description of work, scheduled value, work completed from previous application, this
# period, materials presently stored, total completed and stored to date (D+E+F), % (G/C), balance to finish (C-G),
# retainage
G703_COLUMNS = ("item", "description", "scheduled", "previous", "this_period", "stored", "completed", "pct",
                "balance", "retainage")
G703_HEADER = re.compile(r"(?i)scheduled|from\s+previous|this\s+period|presently\s+stored|balance\s+to\s+finish|"
                         r"retainage|description\s+of\s+work")

# ---------------------------------------------------------------- billing corrections and work in progress
# A correction reverses earlier billing: the lines it belongs to net to zero, so together they bill nothing.
CORRECTION_WORDS = re.compile(r"(?i)\b(?:correction|corrected|reversal|reverse[ds]?|re-?class(?:ified)?|void(?:ed)?|"
                              r"credit(?:ed)?|adjustment|back[- ]?out|offset)\b")
# "EOM WIP 1/2/26": end-of-month work in progress, an accounting accrual of unbilled work; it is reversed or billed later
WIP_WORDS = re.compile(r"(?i)\b(?:eom\s+)?wip\b|work\s+in\s+progress")

# ---------------------------------------------------------------- loss notices and incident reports
# The labels a first notice of loss (ACORD 1 and carrier forms) and a security or police incident report print. The
# field readers keep their own detailed lists (vision/labels.py, services/prefill.py); these name the kinds of block.
LOSS_NOTICE_LABELS = {
    "date_of_loss": ("date of loss", "date and time of loss", "loss date", "dol", "date of occurrence"),
    "kind_of_loss": ("kind of loss", "type of loss", "nature of loss", "cause of loss", "peril"),
    "location_of_loss": ("location of loss", "loss location", "loss address", "property address", "premises"),
    "description": ("description of loss", "description of loss & damage", "description of occurrence",
                    "loss description", "remarks"),
    "reported_by": ("reported by", "name of contact", "contact", "caller"),
}
INCIDENT_LABELS = {
    "number": ("incident number", "incident no", "report number", "case number"),
    "category": ("incident category", "incident type", "type of incident", "category of incident"),
    "occurred": ("time of occurrence", "date of incident", "incident date", "date / time"),
    "narrative": ("narrative", "details", "synopsis", "summary of incident"),
    "location": ("location", "incident location", "address"),
}


# ---------------------------------------------------------------- helpers
_AMOUNT = re.compile(r"(?<![\w/])[(<-]?\s*\$?\s*\d{1,3}(?:,\d{3})*(?:\.\d{2})(?!\d)\s*[)>]?|"
                     r"(?<![\w/])[(<-]?\s*\$?\s*\d+\.\d{2}(?!\d)\s*[)>]?")


def cells(text: str | None) -> list[str]:
    """A printed line's cells (the page text separates columns with " | ")."""
    return [c.strip() for c in (text or "").split(" | ")]


def to_amount(s: str | None) -> Decimal | None:
    """ "$325,401.48" -> 325401.48; "(15,270.00)", "<1,234.56>" and "-303,206.60" -> negative. None if not an amount."""
    if not s or "%" in s:
        return None
    t = s.strip()
    neg = (t.startswith("(") and t.endswith(")")) or (t.startswith("<") and t.endswith(">")) or t.lstrip("$ ").startswith("-")
    t = re.sub(r"[\s$,()<>\-]", "", t)  # only money marks go: "Tile 12.50 sq" is not an amount
    if not re.fullmatch(r"\d+\.\d{2}", t):
        return None
    try:
        d = Decimal(t)
    except InvalidOperation:
        return None
    return -d if neg else d


def amounts(text: str | None) -> list[Decimal]:
    """The money amounts printed on a line, in order (a share like "27.36%" is not one)."""
    out = []
    for m in _AMOUNT.finditer(text or ""):
        tail = (text or "")[m.end():m.end() + 2]
        if tail.lstrip().startswith("%"):
            continue
        a = to_amount(m.group(0))
        if a is not None:
            out.append(a)
    return out


def norm_label(s: str | None) -> str:
    """A printed label for comparison: lower case, no numbering ("1."), no rate ("(10%)", "(Rep-Maint)") or colon."""
    t = (s or "").strip()
    t = re.sub(r"^\s*(?:\d{1,2}|[a-z])[.)]\s+", "", t, flags=re.I)
    t = re.sub(r"\((?:\s*\d+(?:\.\d+)?\s*%\s*)\)", " ", t)
    t = re.sub(r"\s*\.(?:\s*\.)+", " ", t)  # dot leaders
    t = t.replace(":", " ")
    return re.sub(r"\s+", " ", t).strip()


def summary_key(label: str | None) -> str | None:
    """What a summary block's label means: "Replacement Cost Value" -> "rcv", "Less Depreciation (recoverable)" ->
    "rec_depreciation", "Total Tax(Rep-Maint)" -> "sales_tax". None for anything else."""
    t = norm_label(label)
    t = re.sub(r"\s*\((?:rep-?maint|rcv|acv|\d+(?:\.\d+)?%)\)\s*$", "", t, flags=re.I).strip()
    if not t:
        return None
    for k, rx in _SUMMARY_RE:
        if rx.match(t):
            return k
    return None


def part_total(text: str | None) -> bool:
    """A room's, area's or level's totals row: its amounts are that part's, never the estimate's summary."""
    t = text or ""
    return bool(PART_TOTAL.match(t)) and not ESTIMATE_TOTALS.match(t)


def share_line(text: str | None) -> bool:
    """A recap row: an amount and its share of the estimate ("CLEANING | 51,979.00 | 15.97%")."""
    t = (text or "").strip()
    return bool(SHARE_END.search(t)) and bool(amounts(t))


def part_row(text: str | None) -> str | None:
    """Why a printed line cannot hold an estimate's summary value: "part_total" (a room's or area's totals row) or
    "recap_share" (a recap row with its share), else None."""
    if part_total(text):
        return "part_total"
    if share_line(text):
        return "recap_share"
    return None


def g702_key(text: str | None) -> str | None:
    """Which G702 line a printed line is ("6. Total Earned Less Retainage ..... | $309,131.39" -> earned_less_retainage)."""
    t = norm_label(text)
    for k, rx in _G702_RE:
        if rx.search(t):
            if k == "balance_to_finish" and re.search(r"(?i)\|\s*balance\b|\(c\s*-\s*g\)", text or ""):
                return None  # the G703 column heading, not line 9
            return k
    return None


def same_category(a: str | None, b: str | None) -> bool:
    """Two printed trade-category names are the same category: equal after normalising, or one cut short ("HAZARDOUS
    MATERIAL REMEDIATI" for "HAZARDOUS MATERIAL REMEDIATION", a column too narrow for the name)."""
    x, y = (re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip() for s in (a, b))
    if not x or not y:
        return False
    if x == y:
        return True
    short, long_ = sorted((x, y), key=len)
    return len(short) >= 12 and long_.startswith(short)
