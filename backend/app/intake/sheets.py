"""Spreadsheets (.xlsx, .csv): cell values, statement-of-values (SOV) detection, and a reading copy.

An SOV is read by rules, not by a model: the header row is found by its column names (address, city, state,
building / contents / BI values, TIV), and every value keeps its sheet row, so each one can be shown and checked
against the cell it came from (the reading copy prints the row as "R12 | ..."). Formulas are read as their last saved
values; macros never run (openpyxl executes nothing and parses the workbook XML through defusedxml)."""
from __future__ import annotations

import csv
import io
import itertools
import math
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation

from app.intake.render import Writer, clip

MAX_ROWS = 20000
MAX_COLS = 120
HEADER_SCAN = 40
COPY_ROWS = 400  # rows of a sheet that is not an SOV printed in the reading copy

# column name -> SOV field (names compared lower-case with punctuation removed)
SYNONYMS: dict[str, list[str]] = {
    "location_no": ["loc", "loc no", "loc num", "location", "location no", "location number", "site", "site no", "premises",
                    "premises no", "prem no", "loc id", "location id"],
    "building_no": ["bldg", "bldg no", "building no", "building number", "bldg num", "bldg id", "building id"],
    "location_name": ["location name", "site name", "property name", "building name", "premises name"],
    "address": ["address", "street", "street address", "address 1", "address line 1", "location address", "property address",
                "risk address", "physical address"],
    "city": ["city", "town"],
    "state": ["state", "st", "province", "state code"],
    "zip": ["zip", "zip code", "postal code", "postcode", "zipcode"],
    "occupancy": ["occupancy", "occupancy description", "occupancy type", "use", "building use", "description"],
    "construction": ["construction", "construction type", "const", "iso construction", "construction class"],
    "year_built": ["year built", "yr built", "built", "year of construction"],
    "sq_ft": ["sq ft", "square feet", "sqft", "square footage", "total sq ft", "area sq ft", "floor area"],
    "building_value": ["building value", "bldg value", "building limit", "building tiv", "buildings", "building replacement cost",
                       "building rc", "building"],
    "contents_value": ["contents", "contents value", "bpp", "business personal property", "personal property", "contents limit"],
    "bi_value": ["bi", "business income", "bi ee", "business income extra expense", "time element", "business interruption",
                 "bi value", "rents", "rental income"],
    "other_value": ["other", "other property", "edp", "stock", "inventory", "equipment", "machinery"],
    "tiv": ["tiv", "total insured value", "total insured values", "total value", "total tiv", "total"],
}
# Keyword tier, after exact and prefix names: a header that holds all the words of one set, on a column whose values
# are mostly amounts of 1,000 or more. Headers about area, age, counts, rates or codes never qualify.
VALUE_WORDS: list[tuple[str, list[set[str]]]] = [
    ("tiv", [{"tiv"}, {"total", "insured"}, {"total", "value"}, {"total", "values"}]),
    ("bi_value", [{"business", "income"}, {"bi"}, {"rents"}, {"rental"}, {"extra", "expense"}, {"time", "element"},
                  {"interruption"}]),
    ("contents_value", [{"contents"}, {"content"}, {"bpp"}, {"personal", "property"}]),
    ("building_value", [{"building"}, {"buildings"}, {"bldg"}, {"real", "property"}]),
    ("other_value", [{"edp"}, {"electronic"}, {"stock"}, {"inventory"}, {"equipment"}, {"machinery"}, {"fine", "arts"}]),
]
NOT_VALUE = {"sq", "ft", "sqft", "feet", "square", "area", "year", "yr", "built", "age", "stories", "floors", "count", "number",
             "num", "no", "id", "pct", "percent", "rate", "deductible", "ded", "premium", "zip", "code", "lat", "latitude",
             "long", "longitude", "elevation", "factor"}
PLACE_WORDS = ({"loc"}, {"location"}, {"site"}, {"premises"}, {"campus"}, {"facility"})
MONEY_FIELDS = ("building_value", "contents_value", "bi_value", "other_value", "tiv")
WHERE_FIELDS = ("address", "city", "state", "zip")
SHOWN = ("location_no", "building_no", "address", "city", "state", "zip", "occupancy", "building_value", "contents_value",
         "bi_value", "tiv")
LABEL = {"location_no": "Loc", "building_no": "Bldg", "location_name": "Name", "address": "Address", "city": "City",
         "state": "State", "zip": "ZIP", "occupancy": "Occupancy", "construction": "Construction", "year_built": "Year built",
         "sq_ft": "Sq ft", "building_value": "Building", "contents_value": "Contents", "bi_value": "BI", "other_value": "Other",
         "tiv": "TIV"}
_TOTAL = re.compile(r"(grand )?totals?:?")
_SUBTOTAL = re.compile(r"sub ?-?totals?:?")


@dataclass
class Sheet:
    name: str
    rows: list[list[str]]  # cell text, row-major; index 0 is sheet row 1
    hidden: bool = False


@dataclass
class Sov:
    sheet: str
    header_row: int  # 1-based sheet row of the (last) header row
    columns: dict[str, int]  # field -> 0-based column
    headers: dict[str, str]  # field -> the column's own name
    items: list[dict] = field(default_factory=list)  # {"row": n, "cells": {field: value}}
    totals: dict[str, str] = field(default_factory=dict)  # field -> amount printed on the totals row
    totals_row: int | None = None
    subtotal_rows: int = 0
    unmapped: int = 0
    # how the value columns were chosen: {"method": "sum" | "names", "rows_adding_up", "rows", "other_sets"}
    values: dict = field(default_factory=dict)

    def sums(self) -> dict[str, str]:
        out = {}
        for f in MONEY_FIELDS:
            vals = [Decimal(m) for it in self.items if (m := money(it["cells"].get(f, ""))) is not None]
            if vals:
                out[f] = f"{sum(vals, Decimal('0')):.2f}"
        return out

    def cells(self, row: int) -> str:
        """The cells read on one sheet row in A1 notation, e.g. SOV!A5:K5 (the name quoted as Excel quotes it)."""
        cols = sorted(self.columns.values())
        a, b = col_letter(cols[0]), col_letter(cols[-1])
        name = self.sheet if re.fullmatch(r"[A-Za-z_][\w.]*", self.sheet) else "'" + self.sheet.replace("'", "''") + "'"
        return f"{name}!{a}{row}" if a == b else f"{name}!{a}{row}:{b}{row}"

    def summary(self) -> dict:
        return {"sheet": self.sheet, "header_row": self.header_row, "columns": sorted(self.columns), "unmapped_columns": self.unmapped,
                "locations": len(self.items), "totals_row": self.totals_row, "totals": self.totals, "sums": self.sums(),
                "subtotal_rows": self.subtotal_rows, "values": self.values}


def col_letter(i: int) -> str:
    """A 0-based column index as its letters: 0 -> A, 25 -> Z, 26 -> AA."""
    s, i = "", i + 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, datetime):
        return v.date().isoformat() if not (v.hour or v.minute) else v.isoformat(sep=" ", timespec="minutes")
    if isinstance(v, (date, time)):
        return v.isoformat()
    if isinstance(v, float):
        if not math.isfinite(v):
            return ""
        return str(int(v)) if v == int(v) and abs(v) < 1e15 else f"{Decimal(repr(v)):f}".rstrip("0").rstrip(".")
    return " ".join(str(v).split())


def read_xlsx(data: bytes) -> list[Sheet]:
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    out = []
    try:
        for ws in wb.worksheets:
            rows = []
            for r in ws.iter_rows(values_only=True, max_col=MAX_COLS):
                rows.append([_cell(v) for v in r])
                if len(rows) >= MAX_ROWS:
                    break
            while rows and not any(rows[-1]):
                rows.pop()
            out.append(Sheet(ws.title, rows, ws.sheet_state != "visible"))
    finally:
        wb.close()
    return out


def read_csv(data: bytes) -> list[Sheet]:
    text = data.decode("utf-8-sig", "replace")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = []
    for r in csv.reader(io.StringIO(text), dialect):
        rows.append([" ".join(c.split()) for c in r[:MAX_COLS]])
        if len(rows) >= MAX_ROWS:
            break
    return [Sheet("CSV", rows)]


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", s.lower())).strip()


def money(s: str) -> str | None:
    """Canonical amount ("1234.50") of a cell that holds only an amount, else None."""
    t = re.sub(r"[,$\s]|usd", "", str(s).lower())
    neg = t.startswith("(") and t.endswith(")")
    t = t.strip("()")
    if not re.fullmatch(r"-?\d+(\.\d+)?", t or "x"):
        return None
    try:
        d = Decimal(t)
    except InvalidOperation:
        return None
    return f"{-d if neg else d:.2f}"


def _shape(vals: list[str]) -> dict[str, float]:
    """Shares of a column's filled cells: amounts, amounts of 1,000 or more, small whole numbers, words."""
    n = len(vals) or 1
    nums = [Decimal(m) for v in vals if (m := money(v)) is not None]
    return {"money": len(nums) / n, "big": sum(1 for x in nums if abs(x) >= 1000) / n,
            "small_int": sum(1 for x in nums if abs(x) < 1000 and x == x.to_integral_value()) / n,
            "text": sum(bool(re.search(r"[a-z]{3,}", v.lower())) for v in vals) / n}


def _match(n: str, shape: dict[str, float] | None = None) -> tuple[str | None, int]:
    """(field, strength): 3 for an exact column name, 2 for a name that starts with one ("Building Value 2024"),
    1 for a header holding a field's keywords on a column whose values fit the field."""
    for f, syn in SYNONYMS.items():
        if n in syn:
            return f, 3
    for f, syn in SYNONYMS.items():
        if any(n.startswith(s + " ") for s in syn if len(s) > 3):
            return f, 2
    words = set(n.split())
    if shape and not words & NOT_VALUE and shape["money"] >= 0.6 and shape["big"] >= 0.5:
        for f, sets in VALUE_WORDS:
            if any(s <= words for s in sets):
                return f, 1
    if shape and any(s <= words for s in PLACE_WORDS) and not words & {"address", "street", "city", "state", "zip", "county"}:
        if shape["small_int"] >= 0.6:
            return "location_no", 1
        if shape["text"] >= 0.6 or "name" in words:
            return "location_name", 1
    return None, 0


def _column(rows_below: list[list[str]], j: int) -> list[str]:
    return [r[j] for r in rows_below[:30] if j < len(r) and r[j]]


def _map(header: list[str], rows_below: list[list[str]]) -> tuple[dict[str, int], dict[str, str]]:
    found = []
    for j, h in enumerate(header):
        if _norm(h):
            vals = _column(rows_below, j)
            found.append((j, h, vals, *_match(_norm(h), _shape(vals) if vals else None)))
    has_address = any(f == "address" for *_, f, _ in found)
    cands = []
    for j, h, vals, f, strength in found:
        if f == "building_value" and _norm(h) in ("building", "bldg", "buildings"):  # a number, a count, or a value?
            small = sum(1 for v in vals if (m := money(v)) is not None and abs(Decimal(m)) < 1000)
            if vals and small >= 0.6 * len(vals):
                f = None if _norm(h) == "buildings" else "building_no"
        if f == "location_no" and vals and sum(bool(re.search(r"[a-z]{3,}", v.lower())) for v in vals) >= 0.6 * len(vals):
            f = "location_name" if has_address else "address"  # a "Location" column of names or street addresses
        if f in MONEY_FIELDS and vals and _shape(vals)["money"] < 0.6:
            f = None  # a value column must hold amounts
        if f:
            cands.append((strength, -j, f, j, h))
    cols, names = {}, {}
    for _, _, f, j, h in sorted(cands, reverse=True):  # exact names first, then leftmost
        if f not in cols and j not in cols.values():
            cols[f], names[f] = j, h
    return cols, names


def _is_sov(cols: dict[str, int]) -> bool:
    return sum(k in cols for k in WHERE_FIELDS) >= 2 and any(k in cols for k in MONEY_FIELDS) and len(cols) >= 4


PARTS = ("building_value", "contents_value", "bi_value", "other_value")


def _value_columns(header: list[str], rows: list[list[str]]) -> dict[str, list[int]]:
    """Columns that could hold each value field: named like it (exact name, prefix or keywords) and holding amounts."""
    out: dict[str, list[int]] = {f: [] for f in MONEY_FIELDS}
    for j, h in enumerate(header):
        n = _norm(h)
        words = set(n.split())
        vals = [r[j] for r in rows if j < len(r) and r[j]]
        if not n or not vals or words & NOT_VALUE or _shape(vals)["money"] < 0.6:
            continue
        f = _match(n)[0]
        if f not in MONEY_FIELDS:
            f = next((fld for fld, sets in VALUE_WORDS if any(s <= words for s in sets)), None)
        if f == "building_value" and n == "buildings" and _shape(vals)["small_int"] >= 0.6:
            f = None  # a count of buildings
        if f:
            out[f].append(j)
    return out


def _cents(v: str) -> int:
    m = money(v)
    return int(Decimal(m) * 100) if m is not None else 0


def value_sets(header: list[str], rows: list[list[str]]) -> list[tuple[int, dict[str, int]]]:
    """Value columns chosen by arithmetic: for each TIV column, the building / contents / BI / other columns whose sum
    equals it, to the cent, on the most rows that print a TIV. Returns (rows adding up, {field: column}), best first."""
    cand = _value_columns(header, rows)
    num = {j: [_cents(r[j]) if j < len(r) else 0 for r in rows] for f in MONEY_FIELDS for j in cand[f]}
    out = []
    for t in cand["tiv"]:
        live = [i for i, x in enumerate(num[t]) if x > 0]
        if not live:
            continue
        best = None
        for combo in itertools.product(*[[None, *[j for j in cand[f] if j != t]] for f in PARTS]):
            picked = [j for j in combo if j is not None]
            if not picked or len(set(picked)) < len(picked):
                continue
            ok = sum(1 for i in live if sum(num[j][i] for j in picked) == num[t][i])
            key = (ok, -len(picked), max(picked))  # most rows; then fewer columns; then the later columns
            if best is None or key > best[0]:
                best = (key, {**{f: j for f, j in zip(PARTS, combo) if j is not None}, "tiv": t})
        if best and best[0][0]:
            out.append((best[0][0], best[1], len(live)))
    out.sort(key=lambda x: (x[0] / x[2], max(x[1].values())), reverse=True)
    return out  # [(rows adding up, {field: column}, rows that print a TIV)]


def detect_sov(sheet: Sheet) -> Sov | None:
    best = None
    for i in range(min(HEADER_SCAN, len(sheet.rows))):
        for span in (1, 2):  # a header can sit on two rows ("Building" over "Value")
            rows = sheet.rows[i:i + span]
            if len(rows) < span or not any(rows[0]):
                continue
            width = max(len(r) for r in rows)
            header = [" ".join(r[j] for r in rows if j < len(r) and r[j]).strip() for j in range(width)]
            cols, names = _map(header, sheet.rows[i + span:i + span + 40])
            if _is_sov(cols) and (best is None or len(cols) > best[0]):
                best = (len(cols), i + span, cols, names, header)
    if not best:
        return None
    _, first_data, cols, names, header = best
    body = [r for r in sheet.rows[first_data:first_data + 2000] if any(r)]
    sets = value_sets(header, body)
    values: dict = {"method": "names"}
    if sets and sets[0][0] >= 0.6 * sets[0][2]:  # a set of value columns adds up to a TIV column on most rows
        ok, chosen, rows_tiv = sets[0]
        for f in MONEY_FIELDS:  # those are the value columns; name-only guesses are dropped
            cols.pop(f, None)
            names.pop(f, None)
        cols.update(chosen)
        names.update({f: header[j] for f, j in chosen.items()})
        others = [s for s in sets[1:] if s[0] >= 0.6 * s[2] and not set(s[1].values()) & set(chosen.values())]
        values = {"method": "sum", "rows_adding_up": ok, "rows": rows_tiv, "other_sets": len(others),
                  "other_set_rows": others[0][0] if others else None}
    sov = Sov(sheet.name, first_data, cols, names, unmapped=sum(1 for j, h in enumerate(header) if h and j not in cols.values()),
              values=values)
    for k in range(first_data, len(sheet.rows)):
        r = sheet.rows[k]
        cells = {f: (r[j] if j < len(r) else "") for f, j in cols.items()}
        filled = {f: v for f, v in cells.items() if v}
        if not filled:
            continue
        labels = [v.lower() for v in r if v]
        if any(_SUBTOTAL.fullmatch(v) for v in labels):
            sov.subtotal_rows += 1
            continue
        if any(_TOTAL.fullmatch(v) for v in labels):
            for f in MONEY_FIELDS:
                if f in cols and (m := money(cells.get(f, ""))) is not None:
                    sov.totals[f] = m
            sov.totals_row = k + 1
            continue
        has_value = any(money(cells.get(f, "")) is not None for f in MONEY_FIELDS if f in cols)
        has_place = any(cells.get(f) for f in ("address", "location_no", "location_name", "city"))
        if not (has_value and has_place):
            continue
        for f in MONEY_FIELDS:
            if f in filled and (m := money(filled[f])) is not None:
                filled[f] = m
        sov.items.append({"row": k + 1, "cells": filled})
    return sov if sov.items else None


def find_sov(sheets: list[Sheet]) -> Sov | None:
    """The SOV of a workbook: the sheet with the most location rows (visible sheets first)."""
    found = [s for s in (detect_sov(sh) for sh in sorted(sheets, key=lambda x: x.hidden)) if s]
    return max(found, key=lambda s: len(s.items)) if found else None


def amount(v: str) -> str:
    return f"{Decimal(v):,.2f}"


def row_line(row: int, cells: dict[str, str]) -> str:
    parts = [f"R{row}"]
    for f in SHOWN:
        v = cells.get(f, "")
        if v and f in MONEY_FIELDS and money(v) is not None:
            v = amount(money(v))
        parts.append(clip(v, 44 if f == "address" else 22) if v else "-")
    return " | ".join(parts)


def reading_copy(name: str, sheets: list[Sheet], sov: Sov | None) -> bytes:
    w = Writer(f"Spreadsheet - {clip(name, 100)}", font_size=7, landscape=True)
    for sh in sheets:
        w.line(f"Sheet: {sh.name}" + (" (hidden)" if sh.hidden else "") + f" - {len(sh.rows)} rows", bold=True, size=9)
        if sov and sh.name == sov.sheet:
            w.para("Statement of values. Columns read: " + "; ".join(f"{LABEL[f]} = {sov.headers[f]}" for f in sov.columns)
                   + f". Header row {sov.header_row}; R<n> is the sheet row.", size=7)
            w.line(" | ".join(["Row"] + [LABEL[f] for f in SHOWN]), bold=True)
            for it in sov.items:
                w.line(row_line(it["row"], it["cells"]))
            if sov.totals:
                w.line(f"R{sov.totals_row} | Totals row | " + " | ".join(f"{LABEL[f]} {amount(v)}" for f, v in sov.totals.items()),
                       bold=True)
        else:
            for k, r in enumerate(sh.rows[:COPY_ROWS], 1):
                vals = [clip(v, 30) for v in r if v][:16]
                if vals:
                    w.line(f"R{k} | " + " | ".join(vals))
            if len(sh.rows) > COPY_ROWS:
                w.line(f"... {len(sh.rows) - COPY_ROWS} more rows in the original file")
        w.space(1.5)
    return w.finish()
