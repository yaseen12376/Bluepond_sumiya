"""scope-pages-v1 (6 Dec 2026): every page of a quantity-only repair scope is read for its rows.

CLM-90010's invoice 134281 carries an 18-page Xactimate repair scope printed as DESCRIPTION | QTY only. Its rows have one
column gap ("21. Baseboard - 3 1/4" | 13.89 LF"), and the page router counted a row only with two or more, so 12 of its
17 row pages were sent without asking for the table and 290 of its 384 rows were never read (vision/route.py)."""
from __future__ import annotations

import re

import pytest

from app.config import settings
from app.vision import route
from app.vision.document import DocContent, Line, Page
from app.vision.providers import ollama
from app.vision.tasks import extract as ex

DESCS = [("5/8\" - drywall per LF - up to 4 inches tall", "LF"), ("Seal the floor perimeter w/PVA primer - one coat", "SF"),
         ("Paint the walls - one coat", "SF"), ("Baseboard - 3 1/4\"", "LF"), ("Base shoe", "LF"),
         ("Paint door/window trim & jamb - 1 coat (per side)", "EA"), ("Final cleaning - construction - Commercial", "SF"),
         ("Negative air fan/Air scrubber (24 hr period) - No monit.", "DA"), ("Carpet - Detach & relay", "SF")]
ROW = re.compile(r"^(\d{1,4})\.\s+(.*) \| (-?\d[\d,]*\.\d{2}) ([A-Z]{1,4})$")


def _page(n: int, texts: list[str]) -> Page:
    lines = [Line(f"p{n}:L{i}", n, t, (0.06, 0.02 + 0.022 * i, 0.93, 0.034 + 0.022 * i)) for i, t in enumerate(texts, 1)]
    return Page(n, 1275, 1650, b"", "text", lines)


def _scope_page(n: int, first: int, rows: int) -> Page:
    """A page of a quantity-only scope: letterhead, a room, DESCRIPTION | QTY, numbered rows, a footer."""
    texts = ["First Contractor", "110 Main St", "Springfield, GA 30188", f"Room {n} | Height: 8'", "DESCRIPTION | QTY", "WALLS"]
    for k in range(first, first + rows):
        d, unit = DESCS[k % len(DESCS)]
        texts.append(f"{k}. {d} | {10 + k * 0.37:,.2f} {unit}")
        if k % 7 == 0:
            texts.append("2 hours per day for 5 days while repairs are completed")  # a note under its row
    texts.append(f"671281 | 5/12/2026 | Page: {n}")
    return _page(n, texts)


def _scope_doc() -> tuple[DocContent, int]:
    """An invoice page, a terms page, six scope pages of 14-26 rows, a summary page: 9 pages, like Enclosure 3."""
    pages = [_page(1, ["INVOICE", "Invoice # | 134281 | Date | 6/23/2026", "Job | 00671281 | Terms | Net 30",
                       "Repairs per estimate 671281 | 1.00 | 47,653.74", "Total | | 47,653.74"]),
             _page(2, ["This estimate is based on current market conditions existing as of its date.",
                       "Prices set forth in this estimate are good only for a period of 180 days."])]
    first = 1
    for n, rows in zip(range(3, 9), (19, 17, 25, 26, 14, 22)):
        pages.append(_scope_page(n, first, rows))
        first += rows
    pages.append(_page(9, ["Summary", "Line Item Total | 39,242.73", "Overhead | 3,924.27", "Profit | 3,924.27",
                           "Sales Tax | 562.47", "Replacement Cost Value | $47,653.74", "Net Claim | $47,653.74"]))
    return DocContent("pdf", pages), first - 1


def _items(doc: DocContent) -> dict[str, tuple[int, int]]:
    return {l.id: (l.page, int(ROW.match(l.text).group(1))) for l in doc.lines if ROW.match(l.text)}


@pytest.fixture(autouse=True)
def scope_pages_on(monkeypatch):
    """SCOPE_PAGES is off by default (conftest pins it off); these tests are about the rule with it on."""
    monkeypatch.setenv("SCOPE_PAGES", "on")


def test_switch_off_keeps_the_old_row_rule(monkeypatch):
    """Off (the default): a two-column item row is not a row, so the page routes exactly as before the fix."""
    monkeypatch.setenv("SCOPE_PAGES", "off")
    p = _scope_page(5, 1, 19)
    assert not route.is_table_page(p)
    assert route.table_rows_on(p) == 1  # only the footer's three columns
    assert route.is_table_page(_page(3, ["Item | Qty | Total", "Drywall | 2.00 | 40.00", "Paint | 1.00 | 20.00",
                                         "Trim | 3.00 | 30.00"]))  # three-column rows: unchanged either way


# ---------------------------------------------------------------- the row rule
def test_a_quantity_only_scope_page_is_a_table_page():
    p = _scope_page(5, 1, 19)
    assert route.is_table_page(p)
    assert route.table_rows_on(p) == 19 + 1  # its 19 rows and the footer's three columns, as before
    assert route.expected_rows(p, "invoice") == 20


def test_summaries_measurements_and_form_lines_are_not_rows():
    for text in ["Line Item Total | $55,552.70", "Overhead (10%) | $6,001.66", "Net Claim | $39,369.34",
                 "Less Deductible | (10,000.00)",
                 "1. Original Contract Sum . . . . . . . . . . . . . . | $325,401.48",  # AIA payment application
                 "6. Total Earned Less Retainage . . . . . . . . . | $309,131.39", "8. Current Payment Due | $309,131.39",
                 "Walls | 352.00 SF", "Floor Perimeter | 44.00 LF", "Walls and Ceiling | 472.00 SF",
                 "Hall | Height: 8'", "Estimate: | 671281", "Date Entered: | 5/8/2026 9:21 AM",
                 "Amount | 1,234.56 USD", "13.89 LF | 13.89 LF"]:
        assert not route._item_row(text), text
    for text in ["21. 5/8\" - drywall per LF - up to 4 inches tall | 13.89 LF", "Paint the walls - one coat | 103.32 SF",
                 "2. Negative air fan/Air scrubber (24 hr period) - No monit. | 6.00 DA", "3. Labor - plumber | 450.00"]:
        assert route._item_row(text), text
    summary = _page(9, ["Line Item Total | 74,684.58", "Material Sales Tax | 1,393.83", "Subtotal | 76,078.41",
                        "Overhead | 7,608.14", "Profit | 7,608.14", "Replacement Cost Value | $91,517.02",
                        "Net Claim | $91,517.02"])
    rooms = _page(10, ["Walls | 352.00 SF", "Ceiling | 120.00 SF", "Floor | 120.00 SF", "Floor Perimeter | 44.00 LF"])
    for p in (summary, rooms):
        assert not route.is_table_page(p) and route.table_rows_on(p) == 0


# ---------------------------------------------------------------- end to end
def test_every_page_of_a_quantity_only_scope_is_read(monkeypatch):
    doc, n_items = _scope_doc()
    items = _items(doc)
    assert len(items) == n_items == 123
    calls: list[dict] = []

    def fake(_self, *, model, system, prompt, schema, images=None, num_predict=None, **kw):
        """A model that lists every scope row it is shown, when it is asked for the table."""
        props = schema["properties"]
        out: dict = {n: {"value": "", "lines": [], "confidence": "low"} for n in props if n != "line_items"}
        rows = []
        if "line_items" in props:
            for lid, text in re.findall(r"^\[(p\d+:L\d+)\] (.*)$", prompt, re.M):
                m = ROW.match(text)
                if m:
                    rows.append({"lines": [lid], "room": "", "description": m.group(2), "qty": m.group(3),
                                 "unit": m.group(4), "unit_price": "", "total": ""})
            out["line_items"] = rows
        calls.append({"ids": set(re.findall(r"\[(p\d+:L\d+)\]", prompt)), "table": "line_items" in props,
                      "num_predict": num_predict, "rows": len(rows)})
        return out, {"model": model, "latency_s": 0.1, "output_tokens": 10}

    monkeypatch.setattr(settings, "extract_sparse", False)
    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", fake)
    res = ex.extract(doc, "invoice", "m", refine=False)

    got = {x for r in res["tables"]["line_items"] for x in r["lines"] if x in items}
    assert got == set(items), f"rows never read on pages {sorted({items[x][0] for x in set(items) - got})}"
    # every item line went to a call that asked for the table: none was shown only for fields
    for c in calls:
        assert c["table"] or not (c["ids"] & set(items))
    # the scope pages are read, the summary page's lines are not taken for rows
    assert {items[x][0] for x in got} == {3, 4, 5, 6, 7, 8}
    assert not any(x.startswith("p9:") for r in res["tables"]["line_items"] for x in r["lines"])
    # each table call has room for the rows it holds: grouped by MAX_TABLE_ROWS, one long page alone
    for c in calls:
        if c["table"] and c["rows"] > route.MAX_TABLE_ROWS:
            assert len({items[x][0] for x in c["ids"] if x in items}) == 1
        if c["table"] and c["rows"]:
            assert c["num_predict"] >= min(4096, 120 + c["rows"] * 140)


# ---------------------------------------------------------------- the lines listed (services/linekinds.py)
# On CLM-90010 the reader returned 405 rows from all 17 pages, yet lines-v1 listed 149: a quantity-only row has no amount,
# so a row whose reading left out its "21." was "blank" (no amount, no code) and set aside, though the line it cites
# prints the number. Shapes below are the real rows' (cells as read, cited lines as printed).
def test_a_quantity_only_row_citing_its_printed_number_is_listed():
    from app.services import linekinds as lk

    drywall = {"room": "WALLS", "description": "5/8\" - drywall per LF - up to 4 inches tall", "qty": "13.89", "unit": "LF"}
    assert lk.row_kind(drywall, "21. 5/8\" - drywall per LF - up to 4 inches tall | 13.89 LF") == "line"
    cleaning = {"room": "GENERALS", "description": "Final cleaning - construction - Commercial", "qty": "34.57", "unit": "SF"}
    assert lk.row_kind(cleaning, "GENERALS\n27. Final cleaning - construction - Commercial | 34.57 SF") == "line"
    paint = {"description": "Paint the walls - one coat", "qty": "93.71", "unit": "SF"}
    assert lk.row_kind(paint, "6. Paint the walls - one coat | 93.71 SF\nEntry | Height: 8'") == "line"  # was "measure"
    # still set aside: no quantity, headings, room lines, the summary's coverage grid, a $0.00 line
    assert lk.row_kind({"description": "Light will have to be detached and reset to replace drywall"},
                       "Light will have to be detached and reset to replace drywall") == "blank"
    assert lk.row_kind({}, "DESCRIPTION | QTY\nWALLS") == "blank"
    assert lk.row_kind({"description": "Height: 8'"}, "Kitchen | Height: 8'") == "measure"
    assert lk.row_kind({"description": "Unit 1011", "total": "14300.96"},
                       "Unit 1011 | 14,300.96 | 36.44% | 17,380.57 | 36.47%") == "recap"
    assert lk.row_kind({"description": "Mask and prep", "qty": "1.00", "total": "0.00"}, "13. Mask and prep | 1.00 EA") == "zero"
    assert lk.row_kind({"description": "Fill holes", "qty": "7.00"}, "Living Room | Height: 8' 21. Fill holes | 7.00 EA") == "measure"
    # cited lines joined one per line read exactly as the old " | " join for every other kind
    for cells, lines in [({"description": "Unit 713", "total": "7868.53"}, ["Unit 713 | 7,868.53 | 20.05%"]),
                         ({"description": "Totals: Kitchen", "total": "281.68"}, ["Totals: Kitchen | 0.37 | 281.68"]),
                         ({}, ["Missing Wall | 3' 10\" X 8'", "Opens into KITCHEN"])]:
        assert lk.row_kind(cells, "\n".join(lines)) == lk.row_kind(cells, " | ".join(lines))


def test_switch_off_keeps_the_old_listing(monkeypatch):
    from app.services import linekinds as lk

    monkeypatch.setenv("SCOPE_PAGES", "off")
    row = {"room": "WALLS", "description": "Paint the walls - one coat", "qty": "103.32", "unit": "SF"}
    assert lk.row_kind(row, "23. Paint the walls - one coat | 103.32 SF") == "blank"


def test_a_row_citing_its_number_is_not_extra_on_a_numbered_estimate():
    """On a numbered estimate whose numbered lines add up to its total, rows without a number are "extra". A row whose
    amount was not read but whose cited line prints its number is a numbered line the reading missed: it stays."""
    from decimal import Decimal

    from app.services import linekinds as lk

    priced = [({"code": str(i), "description": f"Item {i}", "qty": "1", "total": "10.00"}, f"{i}. Item {i} | 1.00 | 10.00", False)
              for i in range(1, 5)]
    missed = ({"description": "Mask and prep", "qty": "2.00", "unit": "EA"}, "5. Mask and prep | 2.00 EA", False)
    stray = ({"description": "Dumpster", "total": "9.00"}, "Dumpster | 9.00", False)
    kinds = lk.classify([*priced, missed, stray], [Decimal("40.00")])
    assert kinds == ["line"] * 4 + ["line", "extra"]
