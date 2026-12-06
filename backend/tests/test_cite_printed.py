"""The evidence viewer's box match spells a stored amount the way the cited lines print it (documents.as_printed)."""
from app.api.documents import as_printed


def test_amount_spelled_as_printed():
    v = "Water damage: 10000; Wind/Hail: 2% of the insured value; All other perils: 5000"
    lines = ["Water damage | $10,000", "Wind/Hail | 2% of the insured value", "All other perils | $5,000"]
    assert as_printed(v, lines) == "Water damage: 10,000; Wind/Hail: 2% of the insured value; All other perils: 5,000"


def test_numbers_printed_without_separators_stay():
    # a ZIP, a year and a policy number are printed as they are stored
    v = "5850 Hillandale Drive, Lithonia, GA 30058"
    assert as_printed(v, ["STREET: 5850 Hillandale Drive", "Lithonia, GA 30058 | REPORT NUMBER"]) == v
    assert as_printed("2026-05-04", ["05/04/2026"]) == "2026-05-04"
    assert as_printed("PRP-778202", ["Policy number: PRP-778202"]) == "PRP-778202"


def test_already_formatted_and_decimals():
    assert as_printed("$10,000.00", ["$10,000.00"]) == "$10,000.00"
    assert as_printed("10000.00", ["Total $10,000.00"]) == "10,000.00"
