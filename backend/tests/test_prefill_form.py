"""prefill-v1.1: the intake auto-fill's rules reader on a form page (services/prefill.py with vision/form.py).

The test form copies the rows of CLM-90010's ACORD 1 notice that the reader got wrong on 5 Dec: box titles printed side
by side ("LOCATION OF LOSS" beside "POLICE OR FIRE DEPARTMENT CONTACTED", "CARRIER" beside "NAIC CODE", "NAME OF
INSURED" beside "INSURED'S MAILING ADDRESS") are stored as one line, and the reader took the next box's title as the
value. An agency block carries a phone that looks like the claim contact's. A plain declarations page reads the same
with the check on."""
from __future__ import annotations

import fitz
import pytest

from app.config import settings
from app.modules.intake import prefill
from app.vision.document import load_pdf

LAB, VAL = ("hebo", 6), ("helv", 9)


def _box(pg, r, label=None, values=(), inline=()):
    pg.draw_rect(fitz.Rect(*r), width=0.7)
    x, y = r[0] + 3, r[1] + 7
    if label:
        pg.insert_text((x, y), label, fontname=LAB[0], fontsize=LAB[1])
    for i, v in enumerate(values):
        pg.insert_text((x, y + 11 * (i + 1)), v, fontname=VAL[0], fontsize=VAL[1])
    for i, (lab, v, dx) in enumerate(inline):
        yy = y + 11 * (len(values) + i + 1)
        pg.insert_text((x, yy), lab, fontname=LAB[0], fontsize=LAB[1])
        pg.insert_text((x + dx, yy), v, fontname=VAL[0], fontsize=VAL[1])


def _heading(pg, r, text, size=12):
    pg.draw_rect(fitz.Rect(*r), width=0.7)
    pg.insert_text((r[0] + 3, r[3] - 3), text, fontname="hebo", fontsize=size)


def build(path):
    pdf = fitz.open()
    pg = pdf.new_page(width=612, height=792)
    _heading(pg, (40, 30, 572, 52), "PROPERTY LOSS NOTICE", 14)
    # ACORD's agency block: an AGENCY box with its own CONTACT NAME and PHONE boxes stacked under it
    _box(pg, (40, 52, 300, 80), "AGENCY", ["Assured Partners"])
    _box(pg, (40, 80, 300, 102), "CONTACT NAME", ["Dana Broker"])
    _box(pg, (40, 102, 300, 120), inline=[("PHONE (A/C, No, Ext):", "(248) 827-5600", 70)])
    _box(pg, (300, 52, 572, 80), "DATE OF LOSS AND TIME", ["05/04/2026"])
    _box(pg, (300, 80, 440, 102), "CARRIER", ["Lloyds of London"])
    _box(pg, (440, 80, 572, 102), "NAIC CODE")
    _box(pg, (300, 102, 572, 120), "AGENCY CUSTOMER ID", ["PEAKCAP-01"])
    _box(pg, (40, 120, 572, 142), "POLICY NUMBER", ["CPP-0916235-01"])
    _heading(pg, (40, 142, 572, 158), "INSURED")
    _box(pg, (40, 158, 300, 192), "NAME OF INSURED (First, Middle, Last)", ["", "ENTITY 001 INC"])
    _box(pg, (300, 158, 572, 192), "INSURED'S MAILING ADDRESS", ["4956 North 300 West", "Provo, UT 84604"])
    _heading(pg, (40, 192, 572, 208), "CONTACT")
    _box(pg, (40, 208, 300, 230), "NAME OF CONTACT (First, Middle, Last)", ["Pilar Hagey"])
    _box(pg, (300, 208, 572, 230), "CONTACT'S MAILING ADDRESS", ["4956 North 300 West"])
    _heading(pg, (40, 230, 572, 246), "LOSS")
    _box(pg, (40, 246, 330, 282), "LOCATION OF LOSS",
         inline=[("STREET:", "5850 Hillandale Drive", 32), ("CITY, STATE, ZIP:", "Lithonia, GA 30058", 60)])
    _box(pg, (330, 246, 572, 282), "POLICE OR FIRE DEPARTMENT CONTACTED")
    pdf.save(path)
    pdf.close()
    return path


@pytest.fixture(scope="module")
def notice(tmp_path_factory):
    return load_pdf(build(tmp_path_factory.mktemp("prefill_form") / "LossNotice.pdf"), ocr=False)


def _values(content, monkeypatch, on: bool) -> dict:
    monkeypatch.setattr(settings, "form_check", on)
    content.__dict__.pop("_forms", None)
    return {k: r["value"] for k, r in prefill.read_fields(content, "fnol").items()}


def test_rows_cross_box_edges(notice):
    """The failure: the stored line joins the loss box's title with the next box's title."""
    assert any(ln.text == "LOCATION OF LOSS | POLICE OR FIRE DEPARTMENT CONTACTED" for ln in notice.lines)


def test_without_the_check_the_next_boxs_title_is_read(notice, monkeypatch):
    """Today's reading (FORM_CHECK off), kept as it was: the next box's title fills the Property Address."""
    got = _values(notice, monkeypatch, False)
    assert got["property_address"] == "POLICE OR FIRE DEPARTMENT CONTACTED"


def test_form_page_takes_values_from_their_own_boxes(notice, monkeypatch):
    got = _values(notice, monkeypatch, True)
    # the loss box's rows, read whole (STREET, then CITY, STATE, ZIP), not the next box's title
    assert got["property_address"] == "5850 Hillandale Drive, Lithonia, GA 30058"
    # no box title is a value; the agency's phone is not the claim contact's
    titles = {"POLICE OR FIRE DEPARTMENT CONTACTED", "NAIC CODE", "INSURED'S MAILING ADDRESS",
              "CONTACT'S MAILING ADDRESS", "AGENCY CUSTOMER ID"}
    assert not titles & {str(v) for v in got.values()}
    assert got.get("contact_phone") != "(248) 827-5600"
    assert got.get("carrier") in (None, "Lloyds of London")
    assert got.get("insured_name") in (None, "ENTITY 001 INC")


def test_turned_down_reading_never_hides_a_right_one(notice, monkeypatch):
    """Readings the check keeps are the ones the reader gave without it: it only takes wrong ones away (and makes the
    loss address whole)."""
    off, on = _values(notice, monkeypatch, False), _values(notice, monkeypatch, True)
    for k, v in on.items():
        if k != "property_address":
            assert off.get(k) == v


def test_plain_page_reads_the_same(tmp_path, monkeypatch):
    doc = fitz.open()
    pg = doc.new_page(width=612, height=792)
    pg.insert_text((72, 72), "FIRST NOTICE OF LOSS", fontsize=14)
    y = 110
    for label, value in [("Claim Number", "CLM-55120"), ("Policy Number", "PN-456721"),
                         ("Insured", "Lakeview Holdings LLC"), ("Property Address", "123 Lakeview Ave, Chicago, IL 60614"),
                         ("Date of Loss", "03/05/2026"), ("Cause of Loss", "Burst supply line"),
                         ("Contact Phone", "(312) 555-0144"), ("Contact Email", "ops@lakeview.example")]:
        pg.insert_text((72, y), label, fontsize=10)
        pg.insert_text((300, y), value, fontsize=10)
        y += 20
    path = tmp_path / "notice.pdf"
    doc.save(path)
    doc.close()
    content = load_pdf(path, ocr=False)
    off, on = _values(content, monkeypatch, False), _values(content, monkeypatch, True)
    assert on == off
    assert on["property_address"] == "123 Lakeview Ave, Chicago, IL 60614"


def test_letterhead_suffix_is_read_whole():
    m = prefill.INSURER.search("Summit Ridge Insurance Company - Commercial Property Claims")
    assert m and m.group(1) == "Summit Ridge Insurance Company"
    m = prefill.INSURER.search("Great Lakes Mutual Insurance Co. - Claims")
    assert m and m.group(1) == "Great Lakes Mutual Insurance Co."
