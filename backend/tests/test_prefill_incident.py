"""prefill-v1.2: the intake reader types a site's incident report and an estimate's header block by rules, reads the
incident's category, occurrence date and narrative, and reads a street whose city line is printed under it.

Synthetic PDFs drawn here (made-up names and places); no model is called."""
from __future__ import annotations

from types import SimpleNamespace

import fitz

from app.modules.intake import prefill
from app.vision.document import load_pdf


def _page(rows: list[tuple[float, float, str]], path, size=9):
    doc = fitz.open()
    pg = doc.new_page(width=612, height=792)
    for x, y, text in rows:
        pg.insert_text((x, y), text, fontsize=size)
    doc.save(path)
    doc.close()
    return load_pdf(path, ocr=False)


def incident(path):
    return _page([
        (250, 24, "Approved Incident Report"),
        (230, 40, "100 Lakeside Plaza Unit 12, Springfield, OH"),
        (22, 110, "Incident Severity : Low"),
        (22, 130, "Incident Number : 778812"),
        (22, 150, "Location : Lakeside Plaza > Level 1 > East Wing"),
        (22, 170, "Incident category : Water (Building)"),
        (22, 190, "Additional Categories: Alarm Activation - Water Flow"),
        (16, 215, "Narrative"),
        (18, 235, "On 3/14/26 at about 0230 am the water flow alarm sounded for the east wing. Security found water coming"),
        (18, 246, "through the ceiling of unit 12 from a failed sprinkler head above the stock room. Maintenance shut the"),
        (18, 257, "zone valve and the tenant was called. Area closed until cleanup is complete."),
        (16, 300, "Date / Location"),
        (22, 320, "Time of Occurrence"),
        (26, 340, "Date : Mar-14-2026"),
        (170, 340, "Day : Sat"),
        (310, 340, "Time : 02:31"),
        (450, 340, "DateTime Submitted :Mar-16-2026"),
        (26, 365, "Incident Status : Approved/Finalized"),
    ], path)


def estimate(path):
    return _page([
        (100, 40, "Northwind Restoration"),
        (80, 110, "Insured:"), (127, 110, "Harbor Goods LLC"),
        (75, 124, "Property:"), (127, 124, "42 Mill Rd"),
        (127, 136, "Lakeview , OH 44101"),
        (70, 160, "Estimator:"), (127, 160, "Dana Field"),
        (45, 190, "Claim Number: 5501234"), (225, 190, "Policy Number:"), (415, 190, "Type of Loss:"),
        (58, 205, "Date of Loss:"), (285, 205, "Date Received:"),
        (50, 220, "Date Inspected:"), (290, 220, "Date Entered:"), (360, 220, "3/20/2026 9:10 AM"),
        (70, 240, "Price List:"), (127, 240, "OHCL8X_MAR26"),
        (74, 255, "Estimate:"), (127, 255, "HARBOR"),
    ], path)


def test_incident_report_is_typed_and_read(tmp_path):
    content = incident(tmp_path / "incident.pdf")
    dt, _ = prefill.rules_type(content)
    assert dt == "incident_report" and prefill.type_label(dt) == "Incident report"
    reads = prefill.read_fields(content, dt)
    assert reads["date_of_loss"]["value"] == "2026-03-14"  # the occurrence date, not the submitted date (Mar-16)
    assert reads["date_of_loss"]["how"] == "below_heading" and len(reads["date_of_loss"]["lines"]) == 2
    assert prefill.form_value("loss_type", reads["loss_type"]) == ("Water Damage", ["Printed “Water (Building)”, shown as Water Damage"])
    desc = reads["loss_description"]["value"]
    assert desc.startswith("On 3/14/26 at about 0230 am") and desc.endswith("until cleanup is complete.")
    assert "date_reported" not in reads and "contact_name" not in reads  # an incident report supplies no notice-only fields


def test_incident_report_fills_the_form(tmp_path):
    content = incident(tmp_path / "incident.pdf")
    s = {"files": [{"key": "f1", "name": "incident.pdf", "status": "read", "doc_type": "incident_report",
                    "doc_label": "Incident report"}],
         "reads": {"f1": prefill.read_fields(content, "incident_report")}, "scan": {}}
    out = prefill.merge(s)
    assert out["loss_date"]["value"] == "2026-03-14" and out["loss_date"]["status"] == "ok"
    assert out["loss_type"]["value"] == "Water Damage" and out["loss_type"]["status"] == "check"
    assert out["description"]["sources"][0]["doc_label"] == "Incident report"


def test_estimate_header_and_city_line(tmp_path):
    content = estimate(tmp_path / "estimate.pdf")
    dt, _ = prefill.rules_type(content)
    assert dt == "estimate"
    reads = prefill.read_fields(content, dt)
    assert reads["property_address"]["value"] == "42 Mill Rd, Lakeview, OH 44101"
    assert len(reads["property_address"]["lines"]) == 2
    assert "policy_number" not in reads and "date_of_loss" not in reads  # printed empty: left for the person


def test_city_line_only_in_the_values_column(tmp_path):
    content = _page([(75, 124, "Property:"), (127, 124, "42 Mill Rd"), (300, 136, "Lakeview , OH 44101")],
                    tmp_path / "other_column.pdf")
    assert prefill.read_fields(content, "fnol")["property_address"]["value"] == "42 Mill Rd"
    content = _page([(75, 124, "Property:"), (127, 124, "42 Mill Rd"), (127, 136, "Suite 4 rear entrance")],
                    tmp_path / "not_a_city.pdf")
    assert prefill.read_fields(content, "fnol")["property_address"]["value"] == "42 Mill Rd"


def test_other_document_stays_other(tmp_path):
    content = _page([(72, 40, "Incident Response Checklist"), (72, 80, "Step 1: call the duty manager"),
                     (72, 95, "Step 2: close the area")], tmp_path / "checklist.pdf")
    assert prefill.rules_type(content)[0] == "other"


def test_one_run():
    c = lambda x0, x1: SimpleNamespace(x0=x0, x1=x1)  # noqa: E731
    assert prefill._one_run([c(0.03, 0.05)])
    assert prefill._one_run([c(0.03, 0.05), c(0.059, 0.96)])  # a paragraph line cut at a wide space
    assert not prefill._one_run([c(0.03, 0.30), c(0.60, 0.90)])  # a second column
