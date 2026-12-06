"""form-v1 (vision/form.py): a form page read box by box, and the rule that a value belongs to the box it is printed in.

The test form copies the layout that failed on CLM-90010's ACORD loss notice (5 Dec): the insured's mailing address
sits in a tall box whose second line shares a visual row with the empty DATE OF BIRTH and FEIN boxes beside it, so the
stored line reads "Provo, UT 84604 | DATE OF BIRTH | FEIN" and the extractor took the mailing address as the loss
location. The real LOCATION OF LOSS box is further down. An agency block carries a phone and a customer id that look
like the claim contact's phone and the policy number."""
from __future__ import annotations

import fitz
import pytest

from app.config import settings
from app.vision import form as F
from app.vision.document import load_pdf
from app.vision.tasks import extract as ex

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


def _tick(pg, x, y, text, ticked):
    pg.draw_rect(fitz.Rect(x, y, x + 7, y + 7), width=0.6)
    if ticked:
        pg.insert_text((x + 1.3, y + 6.2), "X", fontname="helv", fontsize=7)
    pg.insert_text((x + 10, y + 6.5), text, fontname="helv", fontsize=7)


@pytest.fixture(scope="module")
def acord(tmp_path_factory):
    return load_pdf(build_acord(tmp_path_factory.mktemp("form") / "loss_notice.pdf"), ocr=False)


def build_acord(path):
    pdf = fitz.open()
    pg = pdf.new_page(width=612, height=792)
    _heading(pg, (40, 30, 572, 52), "PROPERTY LOSS NOTICE", 14)
    _box(pg, (40, 52, 240, 80), "POLICY NUMBER", ["CPP-0916235-01"])
    _box(pg, (240, 52, 400, 80), "AGENCY CUSTOMER ID", ["PEAKCAP-01"])
    _box(pg, (400, 52, 572, 80), "DATE OF LOSS (MM/DD/YYYY)", ["05/04/2026"])
    _heading(pg, (40, 80, 572, 96), "INSURED")
    _box(pg, (40, 96, 572, 116), "NAME OF INSURED", ["ENTITY 001 INC"])
    _box(pg, (40, 116, 300, 150), "INSURED'S MAILING ADDRESS", ["4956 North 300 West", "Provo, UT 84604"])
    _box(pg, (300, 116, 572, 138), "PRIMARY PHONE #", ["(801) 555-0100"])
    for r, lab in (((300, 138, 436, 150), "DATE OF BIRTH"), ((436, 138, 572, 150), "FEIN")):
        pg.draw_rect(fitz.Rect(*r), width=0.7)
        pg.insert_text((r[0] + 3, 145), lab, fontname=LAB[0], fontsize=LAB[1])
    _heading(pg, (40, 150, 572, 166), "LOSS")
    _box(pg, (40, 166, 400, 200), "LOCATION OF LOSS",
         inline=[("STREET:", "5850 Hillandale Drive", 32), ("CITY, STATE, ZIP:", "Lithonia, GA 30058", 60)])
    _box(pg, (400, 166, 572, 200), "KIND OF LOSS")
    _tick(pg, 404, 180, "WATER", True)
    _tick(pg, 470, 180, "FIRE", False)
    # ACORD's agency block: an AGENCY box with its own CONTACT NAME and PHONE boxes stacked under it
    _box(pg, (40, 200, 300, 222), "AGENCY", ["Acme Insurance Agency"])
    _box(pg, (40, 222, 300, 244), "CONTACT NAME", ["Dana Broker"])
    _box(pg, (40, 244, 300, 262), inline=[("PHONE (A/C, No, Ext):", "(248) 827-5600", 70)])
    _box(pg, (300, 200, 572, 222), "CARRIER", ["Lloyds of London"])
    _box(pg, (300, 222, 572, 262), "LINE OF BUSINESS", ["COMMERCIAL PROPERTY"])
    _heading(pg, (40, 262, 572, 278), "CONTACT")
    _box(pg, (40, 278, 300, 302), "NAME OF CONTACT", ["Pilar Hagey"])
    _box(pg, (300, 278, 572, 302), "CONTACT PHONE", ["(734) 209-0255"])
    pdf.save(path)
    pdf.close()
    return path


def _line(doc, text):
    return next(l for l in doc.lines if text in l.text)


def test_stored_line_crosses_boxes(acord):
    """The failure this fixes: the grouping by visual rows merges the mailing line with the boxes beside it."""
    ln = _line(acord, "Provo, UT 84604")
    assert "DATE OF BIRTH" in ln.text


def test_page_reads_as_form_with_boxes_and_checkboxes(acord):
    f = F.read(acord, 1)
    assert f is not None and f.is_form
    view = "\n".join(F.page_view(acord, 1))
    assert "[x] WATER" in view and "[ ] FIRE" in view
    assert "«INSURED'S MAILING ADDRESS" in view
    assert "LOCATION OF LOSS" in view


def test_mailing_address_is_not_the_loss_location(acord):
    ids = [_line(acord, "4956 North 300 West").id, _line(acord, "Provo, UT 84604").id]
    v = F.check_value(acord, "property_address", "4956 North 300 West, Provo, UT 84604", ids)
    assert v.outcome == "bad" and "MAILING" in v.label


def test_location_of_loss_box_is_the_loss_location(acord):
    ids = [_line(acord, "5850 Hillandale Drive").id, _line(acord, "Lithonia").id]
    v = F.check_value(acord, "property_address", "5850 Hillandale Drive, Lithonia, GA 30058", ids)
    assert v.outcome == "ok" and "LOCATION OF LOSS" in v.label


def test_look_alike_fields(acord):
    pol = _line(acord, "CPP-0916235-01").id
    assert F.check_value(acord, "policy_number", "PEAKCAP-01", [pol]).outcome == "bad"  # agency customer id
    assert F.check_value(acord, "policy_number", "CPP-0916235-01", [pol]).outcome == "ok"
    agency_phone = _line(acord, "(248) 827-5600").id
    assert F.check_value(acord, "contact_phone", "(248) 827-5600", [agency_phone]).outcome == "bad"
    assert F.check_value(acord, "contact_name", "Dana Broker", [_line(acord, "Dana Broker").id]).outcome == "bad"
    assert F.check_value(acord, "contact_name", "Pilar Hagey", [_line(acord, "Pilar Hagey").id]).outcome == "ok"
    assert F.check_value(acord, "claim_number", "8", [pol]).outcome == "bad"  # a page mark is not an identifier
    assert F.check_value(acord, "carrier", "Lloyds of London", [_line(acord, "Lloyds").id]).outcome == "ok"
    assert F.check_value(acord, "carrier", "Acme Insurance Agency", [_line(acord, "Acme").id]).outcome == "bad"
    assert F.check_value(acord, "insured_name", "ENTITY 001 INC", [_line(acord, "ENTITY 001").id]).outcome == "ok"


def test_judge_nearest_label_decides():
    assert F.judge("property_address", [("box", "LOCATION OF LOSS"), ("stack", "INSURED'S MAILING ADDRESS")]).outcome == "ok"
    assert F.judge("property_address", [("box", "INSURED'S MAILING ADDRESS"), ("stack", "LOCATION OF LOSS")]).outcome == "bad"
    # a box stacked under another party's box is that party's, unless the box names the field's own role (form-v1.1)
    assert F.judge("contact_name", [("box", "CONTACT NAME"), ("stack", "AGENCY")]).outcome == "bad"
    assert F.judge("contact_phone", [("row", "PHONE (A/C, No, Ext)"), ("stack", "CONTACT NAME"), ("stack", "AGENCY")]).outcome == "bad"
    assert F.judge("property_address", [("box", "LOSS LOCATION"), ("stack", "MORTGAGEE")]).outcome == "ok"
    assert F.judge("insured_name", [("box", "NAME OF INSURED"), ("stack", "CARRIER")]).outcome == "ok"
    assert F.judge("insured_name", [("box", "INSURED'S AGENT")]).outcome == "bad"
    # form-v1.2: the party's block ends at a box for another field; a prior claim number is not the claim number
    assert F.judge("contact_email", [("box", "CONTACT E-MAIL"), ("stack", "ESTIMATED LOSS"), ("stack", "LOAN NO."),
                                     ("stack", "LIENHOLDER")]).outcome == "ok"
    assert F.judge("contact_email", [("inline", "E-MAIL ADDRESS"), ("stack", "PHONE (A/C, No, Ext)"),
                                     ("stack", "CONTACT NAME"), ("stack", "AGENCY")]).outcome == "bad"
    assert F.judge("claim_number", [("inline", "Prior Claim #")]).outcome == "bad"
    # a section decides only when no nearer label names a purpose
    assert F.judge("property_address", [("box", "REMARKS"), ("section", "LOCATION OF LOSS")]).outcome == "ok"
    assert F.judge("property_address", [("box", "ADDRESS"), ("section", "AGENCY")]).outcome == "bad"
    assert F.judge("property_address", [("box", "REMARKS"), ("section", "LOSS")]).outcome == "unknown"


def test_box_text_for_the_viewer(acord):
    lid = _line(acord, "Provo, UT 84604").id
    text, box, label = F.box_text(acord, lid, "4956 North 300 West, Provo, UT 84604")
    assert text == "Provo, UT 84604" and "MAILING" in label
    ln = _line(acord, "Provo, UT 84604")
    assert box[2] < ln.bbox[2]  # the piece is narrower than the merged line


def test_check_field_rejects_value_from_the_wrong_box(acord, monkeypatch):
    lmap, ordered = acord.line_map(), acord.lines
    ids = [_line(acord, "4956 North 300 West").id, _line(acord, "Provo, UT 84604").id]
    cand = {"value": "4956 North 300 West, Provo, UT 84604", "lines": ids, "confidence": "high"}
    monkeypatch.setattr(settings, "form_check", False)
    off = ex._check_field("property_address", cand, acord, lmap, ordered, doc_type="fnol")
    assert off["value"] and "form" not in off  # off: nothing changes
    monkeypatch.setattr(settings, "form_check", True)
    on = ex._check_field("property_address", cand, acord, lmap, ordered, doc_type="fnol")
    assert on["value"] is None and on["raw_value"] == cand["value"]  # not taken, and not lost
    assert on["check"]["status"] == "missing" and "MAILING" in on["check"]["rejected"][0]["box"]
    assert "Not taken" in on["check"]["note"] and on["form"]["outcome"] == "bad"
    good = {"value": "5850 Hillandale Drive, Lithonia, GA 30058",
            "lines": [_line(acord, "5850 Hillandale Drive").id, _line(acord, "Lithonia").id]}
    ok = ex._check_field("property_address", good, acord, lmap, ordered, doc_type="fnol")
    assert ok["value"] and ok["form"]["outcome"] == "ok"
    # callers without a document or a type keep working
    assert ex._check_field("property_address", cand, None, lmap, ordered)["value"]
    assert ex._check_field("property_address", cand, acord, lmap, ordered)["value"]


def test_rejected_answers_kept_and_asked_again(acord, monkeypatch):
    monkeypatch.setattr(settings, "form_check", True)
    lmap, ordered = acord.line_map(), acord.lines
    ids = [_line(acord, "4956 North 300 West").id, _line(acord, "Provo, UT 84604").id]
    raws = [{"property_address": {"value": "4956 North 300 West, Provo, UT 84604", "lines": ids}},
            {"property_address": {"value": "", "lines": []}}]
    res = ex.ground(raws, acord, "fnol", only_fields=["property_address"])
    f = res["fields"]["property_address"]
    assert f["value"] is None and f["check"]["rejected"][0]["value"].startswith("4956")
    calls = ex.refine_calls(acord, "fnol", res)
    asked = [c for c in calls if "property_address" in c.fields]
    assert asked and "INSURED'S MAILING ADDRESS" in asked[0].note and "own box" in asked[0].note
    assert ex._check_field("property_address", raws[0]["property_address"], acord, lmap, ordered, doc_type="fnol")


def test_loss_box_that_points_to_the_mailing_address(tmp_path):
    """"Same as mailing address" in the LOCATION OF LOSS box: the mailing address is the loss location (form-v1.1)."""
    path = tmp_path / "same.pdf"
    pdf = fitz.open()
    pg = pdf.new_page(width=612, height=792)
    _heading(pg, (40, 30, 572, 52), "PROPERTY LOSS NOTICE", 14)
    _box(pg, (40, 52, 300, 74), "CARRIER", ["Great Lakes Home Insurance"])
    _box(pg, (300, 52, 572, 74), "POLICY NUMBER", ["GLH-30418877"])
    _box(pg, (40, 74, 300, 96), "NAME OF INSURED", ["Nora Lindqvist"])
    _box(pg, (300, 74, 572, 96), "DATE OF LOSS", ["12/01/2026"])
    _box(pg, (40, 96, 572, 130), "INSURED'S MAILING ADDRESS", ["1550 Lakeshore Dr", "Madison, WI 53703"])
    _heading(pg, (40, 130, 572, 146), "LOSS")
    _box(pg, (40, 146, 572, 172), "LOCATION OF LOSS", ["Same as mailing address"])
    pdf.save(path)
    pdf.close()
    doc = load_pdf(path, ocr=False)
    ids = [_line(doc, "1550 Lakeshore").id, _line(doc, "Madison").id]
    v = F.check_value(doc, "property_address", "1550 Lakeshore Dr, Madison, WI 53703", ids)
    assert v.outcome == "ok" and "loss location box says" in v.reason
    # the insured stacked under the carrier's box is still the insured
    assert F.check_value(doc, "insured_name", "Nora Lindqvist", [_line(doc, "Nora").id]).outcome == "ok"
    # and on the main test form, where the loss box is filled, the mailing address stays ruled out
    path2 = build_acord(tmp_path / "acord.pdf")
    acord = load_pdf(path2, ocr=False)
    ids = [_line(acord, "4956 North 300 West").id, _line(acord, "Provo, UT 84604").id]
    assert F.check_value(acord, "property_address", "4956 North 300 West, Provo, UT 84604", ids).outcome == "bad"


def test_loss_address_split_over_stacked_boxes(tmp_path):
    """form-v1.3: STREET in the LOCATION OF LOSS box and CITY, STATE, ZIP in an untitled box under it. Beside the
    street, a BILLING ADDRESS box in the same city; beside the city, a "FIRE DEPARTMENT CONTACTED" box. The view keeps
    the two halves together; the answer cited by its street line alone is read whole from its own boxes (the billing
    box sharing the city does not rule it out); "CONTACTED" is not a contact box; the mailing address stays out."""
    path = tmp_path / "split.pdf"
    pdf = fitz.open()
    pg = pdf.new_page(width=612, height=792)
    _heading(pg, (40, 30, 572, 52), "PROPERTY LOSS NOTICE", 14)
    _box(pg, (40, 52, 300, 74), "NAME OF INSURED", ["Harbor Light Dental PC"])
    _box(pg, (300, 52, 572, 74), "POLICY NUMBER", ["HLD-4410082"])
    _box(pg, (40, 74, 572, 108), "INSURED'S MAILING ADDRESS", ["77 Front St", "Bangor, ME 04401"])
    _heading(pg, (40, 108, 572, 124), "LOSS")
    _box(pg, (40, 124, 300, 146), "LOCATION OF LOSS", inline=[("STREET:", "310 Harlow St", 32)])
    _box(pg, (300, 124, 572, 146), "BILLING ADDRESS", ["Bangor, ME 04402"])
    _box(pg, (40, 146, 300, 168), inline=[("CITY, STATE, ZIP:", "Bangor, ME 04401", 60)])
    _box(pg, (300, 146, 572, 168), "FIRE DEPARTMENT CONTACTED", ["Bangor FD"])
    _heading(pg, (40, 168, 572, 184), "CONTACT")
    _box(pg, (40, 184, 300, 206), "NAME OF CONTACT", ["Ines Duarte"])
    _box(pg, (300, 184, 572, 206), "CONTACT PHONE", ["(207) 555-0148"])
    pdf.save(path)
    pdf.close()
    doc = load_pdf(path, ocr=False)
    view = F.page_view(doc, 1)
    street = next(i for i, s in enumerate(view) if "310 Harlow St" in s)
    assert "CITY, STATE, ZIP" in view[street + 1] and "Bangor, ME 04401" in view[street + 1]
    street_line = _line(doc, "310 Harlow")
    assert "Bangor, ME 04402" in street_line.text  # the stored line runs into the billing box
    v = F.check_value(doc, "property_address", "310 Harlow St, Bangor, ME 04401", [street_line.id])
    assert v.outcome == "ok" and "LOCATION OF LOSS" in v.label
    ids = [_line(doc, "77 Front St").id, _line(doc, "Bangor, ME 04401").id]
    assert F.check_value(doc, "property_address", "77 Front St, Bangor, ME 04401", ids).outcome == "bad"
    assert F.check_value(doc, "property_address", "310 Harlow St, Bangor, ME 04402", [street_line.id]).outcome == "bad"
    # "CONTACTED" names the fire department's box, not the claim contact's
    assert F.check_value(doc, "contact_name", "Bangor FD", [_line(doc, "Bangor FD").id]).outcome != "ok"
    assert F.check_value(doc, "contact_name", "Ines Duarte", [_line(doc, "Ines Duarte").id]).outcome == "ok"


def test_form_rule_leaves_room_for_a_fields_fallback():
    """form-v1.3: the form rule's "own box empty -> \"\"" must not cancel loss_type's fallback to the description."""
    assert "unless that field's description names another place to look" in ex.FORM_RULE
    assert "DESCRIPTION OF LOSS" in ex.FORM_HINTS["fnol"]["loss_type"]


def test_answer_turned_down_stays_turned_down(acord, monkeypatch):
    """form-v1.4: a re-ask that gives the mailing address again, citing the empty-looking LOCATION OF LOSS label line
    (so no piece there holds it), is still not taken; a right answer from the re-ask is."""
    monkeypatch.setattr(settings, "form_check", True)
    mailing = [_line(acord, "4956 North 300 West").id, _line(acord, "Provo, UT 84604").id]
    label_line = _line(acord, "LOCATION OF LOSS").id
    bad = "4956 North 300 West, Provo, UT 84604"
    raws = [{"property_address": {"value": bad, "lines": mailing}},
            {"property_address": {"value": bad.upper(), "lines": [label_line]}}]
    f = ex.ground(raws, acord, "fnol", only_fields=["property_address"])["fields"]["property_address"]
    assert f["value"] is None and f["raw_value"] == bad.upper() and f["check"]["status"] == "missing"
    assert "MAILING" in f["check"]["note"] and f["check"]["rejected"][0]["value"] == bad
    good = {"value": "5850 Hillandale Drive, Lithonia, GA 30058",
            "lines": [_line(acord, "5850 Hillandale Drive").id, _line(acord, "Lithonia").id]}
    f = ex.ground([raws[0], {"property_address": good}], acord, "fnol", only_fields=["property_address"])
    assert f["fields"]["property_address"]["value"].startswith("5850 Hillandale")


def _unticked_form(path):
    pdf = fitz.open()
    pg = pdf.new_page(width=612, height=792)
    _heading(pg, (40, 30, 572, 52), "PROPERTY LOSS NOTICE", 14)
    _box(pg, (40, 52, 300, 74), "NAME OF INSURED", ["Odessa Grain Co-op"])
    _box(pg, (300, 52, 572, 74), "POLICY NUMBER", ["OGC-FP-118830"])
    _box(pg, (40, 74, 300, 108), "LOCATION OF LOSS", inline=[("STREET:", "2 Elevator Rd", 32)])
    _box(pg, (300, 74, 572, 108), "MAILING ADDRESS", ["PO Box 18", "Odessa, WA 99159"])
    _box(pg, (40, 108, 300, 130), inline=[("CITY, STATE, ZIP:", "Odessa, WA 99159", 60)])
    _box(pg, (300, 108, 572, 130), "DATE OF LOSS", ["06/14/2026"])
    _box(pg, (40, 130, 572, 160), "KIND OF LOSS")  # its title on its own row, the options under it, none ticked
    for i, opt in enumerate(["FIRE", "HAIL", "WIND"]):
        _tick(pg, 60 + 60 * i, 145, opt, False)
    _box(pg, (40, 160, 572, 186), "DESCRIPTION OF LOSS", ["Hail broke the skylights over the seed store."])
    pdf.save(path)
    pdf.close()
    return load_pdf(path, ocr=False)


def test_empty_field_with_a_filled_own_box_is_asked_again(tmp_path, monkeypatch):
    """form-v1.4: the loss location and the loss type came back "" though the LOCATION OF LOSS box is filled and the
    loss is described with no KIND OF LOSS box ticked: both are asked once more, told which box to read."""
    doc = _unticked_form(tmp_path / "unticked.pdf")
    pages = [p.number for p in doc.pages]
    assert F.filled_own_box(doc, "property_address", pages) == (1, "LOCATION OF LOSS")
    assert F.described_kind(doc, pages) == (1, "DESCRIPTION OF LOSS")
    assert "«KIND OF LOSS" in "\n".join(F.page_view(doc, 1))  # the options carry their box's title
    raws = [{"property_address": {"value": "", "lines": []}, "loss_type": {"value": "", "lines": []}}]
    monkeypatch.setattr(settings, "form_check", False)
    res = ex.ground(raws, doc, "fnol", only_fields=["property_address", "loss_type"])
    assert not any({"property_address", "loss_type"} & set(c.fields) for c in ex.refine_calls(doc, "fnol", res))
    monkeypatch.setattr(settings, "form_check", True)
    res = ex.ground(raws, doc, "fnol", only_fields=["property_address", "loss_type"])
    asked = [c for c in ex.refine_calls(doc, "fnol", res) if "property_address" in c.fields]
    assert asked and "loss_type" in asked[0].fields and asked[0].pages == [1]
    assert "«LOCATION OF LOSS» box is filled in" in asked[0].note and "«DESCRIPTION OF LOSS»" in asked[0].note
    # a field already found, or a form whose loss box is empty, asks nothing more
    found = [{"property_address": {"value": "2 Elevator Rd, Odessa, WA 99159",
                                   "lines": [_line(doc, "2 Elevator Rd").id, _line(doc, "Odessa, WA 99159").id]},
              "loss_type": {"value": "hail", "lines": [_line(doc, "Hail broke").id]}}]
    res = ex.ground(found, doc, "fnol", only_fields=["property_address", "loss_type"])
    assert not any({"property_address", "loss_type"} & set(c.fields) for c in ex.refine_calls(doc, "fnol", res))


def test_reask_names_the_fields_own_box(acord, monkeypatch):
    """form-v1.5 (FORM_NAME_BOXES): the agency's phone given as the contact phone is turned down, and the re-ask names
    the contact's own phone box; with the switch off the note is word for word as before."""
    monkeypatch.setattr(settings, "form_check", True)
    raws = [{"contact_phone": {"value": "(248) 827-5600", "lines": [_line(acord, "(248) 827-5600").id]}}]

    def note(on):
        monkeypatch.setattr(settings, "form_name_boxes", on)
        res = ex.ground(raws, acord, "fnol", only_fields=["contact_phone"])
        assert res["fields"]["contact_phone"]["value"] is None
        return next(c for c in ex.refine_calls(acord, "fnol", res) if "contact_phone" in c.fields).note

    off, on = note(False), note(True)
    assert "own box, or" in off and "«CONTACT PHONE» box" not in off
    assert on.replace(" (the «CONTACT PHONE» box)", "") == off
    assert ex._form_tag().endswith("+named-boxes")
    # the agency's CONTACT NAME box (stacked under AGENCY) and the CONTACT heading are not the contact's own box
    assert F.own_boxes(acord, "contact_name", "text", [1]) == [(1, "NAME OF CONTACT")]


def test_other_partys_box_is_never_named(tmp_path):
    """form-v1.5: an additional insured's box, a TPA's claim number, or an e-mail box for a name is never named:
    naming none leaves the re-ask as it was, naming the wrong one would point the model at it."""
    path = tmp_path / "parties.pdf"
    pdf = fitz.open()
    pg = pdf.new_page(width=612, height=792)
    _heading(pg, (40, 30, 572, 52), "PROPERTY LOSS NOTICE", 14)
    _box(pg, (40, 52, 300, 74), "NAMED INSURED", ["Copper Mesa Holdings LLC"])
    _box(pg, (300, 52, 572, 74), "ADDITIONAL INSURED", ["First Valley Bank"])
    _box(pg, (40, 74, 300, 96), "TPA CLAIM #", ["CP-26-55710"])
    _box(pg, (300, 74, 572, 96), "CONTACT E-MAIL", ["r.alvarez@coppermesa.com"])
    pdf.save(path)
    pdf.close()
    doc = load_pdf(path, ocr=False)
    assert F.own_boxes(doc, "insured_name", "text", [1]) == [(1, "NAMED INSURED")]
    assert F.own_boxes(doc, "claim_number", "id", [1]) == []
    assert F.own_boxes(doc, "contact_name", "text", [1]) == []
    assert F.own_boxes(doc, "contact_email", "email", [1]) == [(1, "CONTACT E-MAIL")]


def test_plain_page_is_not_a_form(tmp_path):
    path = tmp_path / "letter.pdf"
    pdf = fitz.open()
    pg = pdf.new_page(width=612, height=792)
    for i, t in enumerate(["Dear Sir,", "We write about the water damage at the insured property.",
                           "The loss location is 12 Elm Street, Springfield, IL 62701.", "Yours faithfully,"]):
        pg.insert_text((60, 80 + 16 * i), t, fontname="helv", fontsize=10)
    pdf.save(path)
    pdf.close()
    doc = load_pdf(path, ocr=False)
    assert F.page_view(doc, 1) is None
    lid = _line(doc, "12 Elm Street").id
    v = F.check_value(doc, "property_address", "12 Elm Street, Springfield, IL 62701", [lid])
    assert v is None or v.outcome != "bad"  # prose is never ruled out by the box rule
