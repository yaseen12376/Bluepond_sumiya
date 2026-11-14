"""A4 accuracy layer: the second field reader (labels + kv), the targeted re-read and its routing, the calibrated
confidence (signals, fit, threshold) and the OCR word re-read. Everything is built in code; no model, GPU, real claim
or generated fixture is needed (the PDFs some tests draw are made here)."""
from __future__ import annotations

from app.vision import kv
from app.vision import labels as lab
from app.vision.document import DocContent, Line, Page


def page(n: int, texts: list[str], source: str = "text", x0: float = 0.08, meta: dict | None = None) -> Page:
    lines = [Line(f"p{n}:L{i}", n, t, (x0, 0.03 * i, 0.92, 0.03 * i + 0.02), None if source == "text" else 0.95)
             for i, t in enumerate(texts, 1)]
    return Page(n, 1275, 1650, b"", source, lines, meta=meta or {})


def doc(*pages: Page) -> DocContent:
    return DocContent("pdf", list(pages))


# ---------------------------------------------------------------- labels
def test_label_normalising_reads_numbers_qualifiers_and_numbering():
    assert lab.norm_label("Policy No.:") == "policy number"
    assert lab.norm_label("Policy #") == "policy number"
    assert lab.norm_label("Cause of loss (as reported)") == "cause of loss"
    assert lab.norm_label("Property address (loss") == "property address"
    assert lab.norm_label("4. Recommended repair scope") == "recommended repair scope"
    assert lab.norm_label("O&P") == "o and p"
    assert lab.match("date_of_loss", "DOL") == "dol"
    assert lab.match("date_of_loss", "Loss Date:") == "loss date"
    assert lab.match("policy_number", "Policy #") == "policy number"
    assert lab.match("policy_number", "Policy period") is None  # a one-word label matches whole cells only
    assert lab.match("overhead_profit", "Overhead (10%) and profit (10%) on sections B, C, F") == "overhead and profit"
    assert lab.match("total", "Subtotal") is None and lab.match("total", "Total EMERGENCY SERVICES") is None
    assert lab.match("loss_description", "Description of loss") is None  # paraphrased fields have no labels


# ---------------------------------------------------------------- the second reader
def _fnol() -> DocContent:
    return doc(page(1, ["PROPERTY LOSS NOTICE", "1. Policy and insured", "Policy number | PN-456721",
                        "Named insured | Riverside Retail LLC", "Date of loss | 03/05/2026", "Date reported | 03/06/2026",
                        "Loss type | [X] Water [ ] Fire [ ] Wind", "Estimated amount of loss | $185,000.00 (insured estimate)",
                        "4. Contact", "Contact name | Maria Lopez", "Phone | (312) 555-0148",
                        "Email | maria.lopez@example.com"]))


def test_second_reader_copies_printed_values_with_their_lines():
    got = kv.read(_fnol(), "fnol")
    assert got["policy_number"].value == "PN-456721" and got["policy_number"].lines == ["p1:L3"]
    assert got["date_of_loss"].value == "2026-03-05" and got["date_of_loss"].raw == "03/05/2026"
    assert got["date_reported"].value == "2026-03-06"
    assert got["loss_type"].value == "water"  # the ticked box
    assert got["reported_amount"].value == "185000.00" and got["reported_amount"].raw == "$185,000.00"
    assert got["contact_name"].value == "Maria Lopez"  # not the "4. Contact" heading
    assert got["contact_phone"].value == "(312) 555-0148"
    assert got["contact_email"].value == "maria.lopez@example.com"
    assert got["policy_number"].bbox == [0.08, 0.09, 0.92, 0.11]


def test_second_reader_inline_colon_below_and_roles():
    d = doc(page(1, ["DECLARATIONS", "Policy No.: HP-5508-221", "Policy period | From January 1, 2026 to December 31, 2026",
                     "Coverage | Limit of insurance | Deductible | Valuation",
                     "Building (Location 1) | $3,500,000.00 | $25,000.00 | Replacement Cost",
                     "Cause of loss: Pipe burst - failed fitting in utility room."]))
    got = kv.read(d, "policy")
    assert got["policy_number"].value == "HP-5508-221" and got["policy_number"].how == "inline"
    assert got["period_start"].value == "2026-01-01" and got["period_end"].value == "2026-12-31"
    assert got["limit_building"].value == "3500000.00" and got["limit_building"].how == "same_line"
    assert got["deductible"].value == "25000.00" and got["deductible"].how == "below"  # the column header's value
    assert got["deductible"].lines == ["p1:L4", "p1:L5"]
    assert got["valuation"].value == "Replacement Cost"


def test_table_headers_and_titles_are_never_labels():
    d = doc(page(1, ["FIELD ADJUSTER REPORT", "Adjuster | David Carter, Lakeshore Adjusting Services",
                     "# | Description | Qty | Unit | Unit price | Total (RCV) | Depreciation | ACV",
                     "1 | Remove drywall | 2,000 | SF | 1.10 | 2,200.00 | 0.00 | 2,200.00",
                     "Actual cash value (ACV) | $156,218.00", "Less depreciation (recoverable) | ($15,270.00)"]))
    est = kv.read(d, "estimate")
    assert est["acv"].value == "156218.00"  # not the first row's ACV under the column header
    assert est["depreciation"].value == "15270.00" and est["depreciation"].raw == "($15,270.00)"  # a magnitude
    assert kv.read(d, "adjuster_report")["adjuster_name"].value == "David Carter, Lakeshore Adjusting Services"


def test_compare_agree_disagree_missing():
    d = _fnol()
    got = kv.read(d, "fnol")
    assert kv.compare("2026-03-05", got["date_of_loss"], "date_of_loss") == "agree"
    assert kv.compare("03/05/2026", got["date_of_loss"], "date_of_loss") == "agree"
    assert kv.compare("2026-03-06", got["date_of_loss"], "date_of_loss") == "disagree"
    assert kv.compare("PN 456721", got["policy_number"], "policy_number") == "agree"
    assert kv.compare("PN-456712", got["policy_number"], "policy_number") == "disagree"
    assert kv.compare("", got["policy_number"], "policy_number") == "disagree"  # printed, but the model found nothing
    assert kv.compare("Maria", None, "contact_name") == "missing"
    assert kv.compare("3125550148", got["contact_phone"], "contact_phone") == "agree"
    assert kv.compare("-15270.00", "15270.00", "depreciation") == "agree"  # deductions compare as magnitudes
    # a text value agrees with the printed cell or its leading segments, never a later segment
    assert kv.compare("David Carter", "David Carter, Lakeshore Adjusting Services", "adjuster_name") == "agree"
    assert kv.compare("Lakeview Builders Inc.", "Lakeview Builders Inc. for Great Lakes Mutual", "vendor") == "agree"
    assert kv.compare("Great Lakes Mutual", "Lakeview Builders Inc. for Great Lakes Mutual", "vendor") == "disagree"


def test_second_reader_on_ocr_words_uses_their_positions():
    # an OCR page: the words' x-ranges come from the page meta, so a value below its label is found by position
    meta = {"words": [[0, 0.10, 0.30, "DATE OF LOSS", 0.99], [0, 0.55, 0.80, "POLICY NUMBER", 0.98],
                      [1, 0.10, 0.24, "03/05/2026", 0.97], [1, 0.55, 0.70, "PN-456721", 0.62]], "words_v": 1}
    p = page(1, ["DATE OF LOSS | POLICY NUMBER", "03/05/2026 | PN-456721"], source="ocr", meta=meta)
    got = kv.read(doc(p), "fnol")
    assert got["date_of_loss"].value == "2026-03-05" and got["date_of_loss"].how == "below"
    assert got["policy_number"].value == "PN-456721" and got["policy_number"].value_box[0] == 0.55
