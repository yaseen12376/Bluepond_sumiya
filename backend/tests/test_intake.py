"""Intake of emails (.eml), spreadsheets (.xlsx, .csv) and Word files (.docx): what a file is, its reading copy,
email attachments as child documents, and a statement of values read by rules. All data here is synthetic."""
from __future__ import annotations

import io
import re
import sys
import zipfile
from email.message import EmailMessage
from pathlib import Path

import openpyxl
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal, init_db
from app.intake import mail, render, sheets, word
from app.models import AIOutput, Document
from app.services import intake, workflow
from app.services.jobs import HANDLERS, runner
from app.vision.document import load_pdf
from app.vision.providers import ollama
from seed import seed as seedmod

SEED = Path(__file__).resolve().parent.parent / "seed" / "out" / "CLM-78452"


# ---------------------------------------------------------------- synthetic files
def png(w: int = 40, h: int = 20, noise: bool = False) -> bytes:
    im = Image.effect_noise((w, h), 90).convert("RGB") if noise else Image.new("RGB", (w, h), (20, 90, 200))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def sov_rows(total_tiv: float = 3725000.5) -> list[list]:
    return [["Statement of Values - Riverside Retail LLC"], [],
            ["Loc #", "Bldg #", "Street Address", "City", "State", "Zip", "Occupancy", "Building Value", "Contents",
             "Business Income", "TIV"],
            [1, 1, "100 Main St", "Springfield", "IL", "62701", "Retail store", 1500000, 250000, 100000, 1850000],
            [1, 2, "102 Main St", "Springfield", "IL", "62701", "Warehouse", 800000, 400000, None, 1200000],
            ["Subtotal", None, None, None, None, None, None, 2300000, 650000, 100000, 3050000],
            [2, 1, "9 Lake Rd", "Peoria", "IL", "61602", "Office", 600000.5, 50000, 25000, 675000.5],
            ["Total", None, None, None, None, None, None, 2900000.5, 700000, 125000, total_tiv]]


def sov_xlsx() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Notes"
    ws.append(["Values as of 1 Jan 2026"])
    ws.append(["R7 | looks like a row line but is a note"])
    sov = wb.create_sheet("SOV")
    for r in sov_rows():
        sov.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def sov_csv(total_tiv: float) -> bytes:
    return "\n".join(",".join("" if v is None else f'"{v}"' for v in r) for r in sov_rows(total_tiv)).encode()


W_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def make_docx() -> bytes:
    body = ('<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Notice of Loss</w:t></w:r></w:p>'
            '<w:p><w:r><w:t xml:space="preserve">The insured’s roof leaked </w:t></w:r><w:r><w:t>on 2 Nov 2026.</w:t></w:r></w:p>'
            '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Item</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>Amount</w:t></w:r></w:p></w:tc></w:tr>'
            '<w:tr><w:tc><w:p><w:r><w:t>Drywall</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>$1,200.00</w:t></w:r></w:p></w:tc></w:tr>'
            '</w:tbl><w:sectPr/>')
    parts = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/'
                               'package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-'
                               'package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override '
                               'PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.'
                               'wordprocessingml.document.main+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/'
                       'package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/'
                       '2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/document.xml": f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {W_NS}><w:body>{body}</w:body></w:document>',
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, xml in parts.items():
            z.writestr(name, xml)
    return buf.getvalue()


def make_eml(extra: list[tuple[str, str, bytes]] | None = None, big_inline: bool = False) -> bytes:
    m = EmailMessage()
    m["From"] = "Pat Adjuster <pat@example.com>"
    m["To"] = "claims@example.com"
    m["Subject"] = "Loss notice and statement of values"
    m["Date"] = "Fri, 06 Nov 2026 10:15:00 -0500"
    m["Message-ID"] = "<intake-test-1@example.com>"
    m.set_content("Hello team,\nPlease find the loss notice attached — it’s urgent.\nThanks")
    m.add_alternative("<html><body><p>Hello team,</p><p>Please find the loss notice attached &mdash; it&rsquo;s urgent.</p>"
                      "<img src=\"cid:logo1\"></body></html>", subtype="html")
    m.get_payload()[1].add_related(png(), maintype="image", subtype="png", cid="<logo1>")
    if big_inline:
        m.get_payload()[1].add_related(png(400, 400, noise=True), maintype="image", subtype="png", cid="<photo1>")
    m.add_attachment((SEED / "fnol.pdf").read_bytes(), maintype="application", subtype="pdf", filename="fnol.pdf")
    m.add_attachment(sov_xlsx(), maintype="application",
                     subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet", filename="sov.xlsx")
    m.add_attachment(b"PK\x03\x04" + b"\x00" * 60, maintype="application", subtype="zip", filename="photos.zip")
    m.add_attachment(b"BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n", maintype="text", subtype="calendar", filename="invite.ics")
    for name, ctype, data in extra or []:
        a, b = ctype.split("/")
        m.add_attachment(data, maintype=a, subtype=b, filename=name)
    return m.as_bytes()


# ---------------------------------------------------------------- units
def test_sniff_kinds():
    pdf = (SEED / "fnol.pdf").read_bytes()
    assert intake.sniff(pdf, "a.pdf") == ("application/pdf", "pdf")
    assert intake.sniff(png(), "a.png")[1] == "image"
    assert intake.sniff(make_eml(), "mail.eml") == (intake.EML, "email")
    assert intake.sniff(make_eml(), "")[1] == "email"  # no extension: recognised by its headers
    assert intake.sniff(sov_xlsx(), "s.xlsx") == (intake.XLSX, "sheet")
    assert intake.sniff(sov_csv(1), "s.csv") == (intake.CSV, "sheet")
    assert intake.sniff(make_docx(), "n.docx") == (intake.DOCX, "docx")
    for data, name, hint in [(b"PK\x03\x04" + b"\x00" * 40, "x.zip", "ZIP"), (intake.OLE + b"\x00" * 100, "m.msg", ".eml"),
                             (intake.OLE + b"\x00" * 100, "d.doc", ".docx"), (b"hello", "notes.eml", "no email headers"),
                             (b"\x00\x01binary", "x.bin", "unsupported")]:
        with pytest.raises(intake.Unsupported, match=re.escape(hint)):
            intake.sniff(data, name)


def test_email_parse_and_reading_copy(tmp_path):
    p = mail.parse(make_eml(big_inline=True))
    assert p.headers["subject"] == "Loss notice and statement of values" and p.headers["date"].startswith("2026-11-06")
    assert p.body_type == "plain" and "’s urgent" in p.body
    names = [a.filename for a in p.attachments]
    assert names[0].endswith(".png") and names[1:] == ["fnol.pdf", "sov.xlsx", "photos.zip"]  # the big inline photo is filed
    assert p.skipped_inline == 1 and p.skipped_other == 1  # the logo; the calendar invite
    path = tmp_path / "copy.pdf"
    path.write_bytes(mail.reading_copy(p))
    text = "\n".join(ln.text for pg in load_pdf(path).pages for ln in pg.lines)
    assert "From: Pat Adjuster <pat@example.com>" in text and "Subject: Loss notice and statement of values" in text
    assert "it’s urgent" in text and "—" in text  # Unicode survives in the text layer
    assert "Attachments (4)" in text


def test_html_only_email_and_nested_message():
    inner = EmailMessage()
    inner["From"], inner["Subject"] = "a@example.com", "Earlier note"
    inner.set_content("inner text")
    m = EmailMessage()
    m["From"], m["To"], m["Subject"], m["Date"] = "b@example.com", "c@example.com", "Fwd", "Fri, 06 Nov 2026 10:15:00 -0500"
    m.set_content("<html><head><style>p{}</style></head><body><p>Table:</p><table><tr><td>Roof</td><td>$900</td></tr></table>"
                  "<script>x()</script></body></html>", subtype="html")
    m.add_attachment(inner)
    p = mail.parse(m.as_bytes())
    assert p.body_type == "html" and "Roof" in p.body and "$900" in p.body and "x()" not in p.body and "p{}" not in p.body
    assert [a.filename for a in p.attachments] == ["attached message.eml"]
    assert intake.sniff(p.attachments[0].data, p.attachments[0].filename)[1] == "email"


def test_sov_detected_by_rules(tmp_path):
    shs = sheets.read_xlsx(sov_xlsx())
    sov = sheets.find_sov(shs)
    assert sov and sov.sheet == "SOV" and sov.header_row == 3
    assert {"location_no", "building_no", "address", "city", "state", "zip", "occupancy", "building_value", "contents_value",
            "bi_value", "tiv"} <= set(sov.columns)
    assert [it["row"] for it in sov.items] == [4, 5, 7] and sov.subtotal_rows == 1 and sov.totals_row == 8
    assert sov.totals == {"building_value": "2900000.50", "contents_value": "700000.00", "bi_value": "125000.00", "tiv": "3725000.50"}
    assert sov.sums() == sov.totals
    assert sov.items[2]["cells"]["building_value"] == "600000.50" and sov.items[0]["cells"]["zip"] == "62701"
    # an estimate export is not an SOV; a "Location" column of names maps to the address when there is none
    est = sheets.Sheet("Est", [["Room", "Description", "Qty", "Unit Price", "Total"], ["Kitchen", "Drywall", "10", "2.5", "25"]])
    assert sheets.detect_sov(est) is None
    named = sheets.Sheet("S", [["Location", "City", "State", "TIV"], ["Main Warehouse", "Peoria", "IL", "500000"]])
    assert sheets.detect_sov(named).columns["address"] == 0
    # two value sets side by side (two years): the set that adds up is read, and the second complete set is reported;
    # a "Buildings" count column is never taken for the building value
    two = sheets.Sheet("S", [["Address", "City", "State", "Buildings", "2025 Building Value", "2025 Contents", "2025 TIV",
                              "2026 Building Value", "2026 Contents", "2026 TIV"],
                             ["1 A St", "X", "IL", "2", "1000", "500", "1500", "1100", "550", "1650"],
                             ["2 B St", "Y", "IL", "1", "2000", "0", "2000", "2100", "0", "2100"]])
    s2 = sheets.detect_sov(two)
    assert s2.values == {"method": "sum", "rows_adding_up": 2, "rows": 2, "other_sets": 1, "other_set_rows": 2}
    assert (s2.columns["building_value"], s2.columns["contents_value"], s2.columns["tiv"]) == (7, 8, 9)
    assert sov.values["method"] == "sum" and sov.values["rows_adding_up"] == 5  # 3 locations + subtotal + totals rows
    # citations name the cells read, in A1 notation, with the sheet name quoted when Excel would quote it
    assert sov.cells(4) == "SOV!A4:K4" and [sheets.col_letter(i) for i in (0, 25, 26, 701, 702)] == ["A", "Z", "AA", "ZZ", "AAA"]
    assert sheets.detect_sov(sheets.Sheet("Values '26", two.rows)).cells(2) == "'Values ''26'!A2:J2"


def test_render_wraps_wide_lines(tmp_path):
    w = render.Writer("Header", font_size=9)
    long = " | ".join(f"cell {i} with some words" for i in range(30))
    w.line(long)
    w.para("word " * 400)
    path = tmp_path / "r.pdf"
    path.write_bytes(w.finish())
    lines = [ln for pg in load_pdf(path).pages for ln in pg.lines]
    assert all(ln.bbox[2] <= 0.97 for ln in lines)  # nothing runs off the page
    assert " ".join(ln.text for ln in lines).count("with some words") == 30


def test_docx_plain_reader(tmp_path):
    kinds = [k for k, t in word.blocks(make_docx()) if t]
    assert kinds == ["h", "p", "tr", "tr"]
    src, dst = tmp_path / "n.docx", tmp_path / "n.pdf"
    src.write_bytes(make_docx())
    made = word.reading_copy(src, dst, "n.docx", renderer="python")
    assert made["renderer"] == "python"
    text = " ".join(ln.text for pg in load_pdf(dst).pages for ln in pg.lines)
    assert "Notice of Loss" in text and "insured’s roof leaked on 2 Nov 2026." in text and "Drywall | $1,200.00" in text


def _word_installed() -> bool:
    if sys.platform != "win32":
        return False
    import winreg
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"Word.Application\CLSID"))
        return True
    except OSError:
        return False


@pytest.mark.skipif(not _word_installed(), reason="Microsoft Word is not installed")
def test_docx_by_word(tmp_path):
    src, dst = tmp_path / "n.docx", tmp_path / "n.pdf"
    src.write_bytes(make_docx())
    made = word.reading_copy(src, dst, "n.docx", renderer="word")
    assert made["renderer"] == "word", made
    text = " ".join(ln.text for pg in load_pdf(dst).pages for ln in pg.lines)
    assert "Notice of Loss" in text and "Drywall" in text


# ---------------------------------------------------------------- pipeline + API
def fake_chat_json(self, *, model, system, prompt, schema, images=None, **kw):
    props = schema["properties"]
    if "doc_type" in props:
        head = re.search(r"--- page \d+ ---\n((?:.*\n){1,3})", prompt)
        line = (head.group(1) if head else prompt[:200]).lower()
        dt = "fnol" if "loss notice" in line or "notice of loss" in line else "other"
        return {"doc_type": dt, "confidence": "high", "title": line[:40], "reason": "title"}, {"model": model, "latency_s": 0.1}
    return {n: {"value": "", "lines": [], "confidence": "low"} for n in props if n != "found"}, {"model": model, "latency_s": 0.1}


def drain(db):
    while True:
        job = runner._next(db, "cpu") or runner._next(db, "gpu")
        if not job:
            return
        HANDLERS[job.kind](db, job)
        job.status = "done"
        db.commit()
        workflow.refresh(db, job.claim_id)
        db.commit()


@pytest.fixture(scope="module")
def client():
    init_db()
    with SessionLocal() as db:
        seedmod.seed_users(db)
        db.commit()
    from app.main import app
    with TestClient(app) as c:
        yield c


def test_email_sheet_and_word_intake(client, monkeypatch):
    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", fake_chat_json)
    monkeypatch.setattr(ollama.OllamaProvider, "ensure_only", lambda self, m: None)
    monkeypatch.setattr(settings, "docx_renderer", "python")
    assert client.post("/api/auth/login", json={"username": "hannah", "password": "test-pass"}).status_code == 200
    cid = client.post("/api/claims", json={"id": "CLM-INT1", "insured_name": "Riverside Retail LLC"}).json()["id"]
    bad = client.post(f"/api/claims/{cid}/documents", files=[("files", ("ok.pdf", (SEED / "fnol.pdf").read_bytes(), "application/pdf")),
                                                             ("files", ("mail.msg", intake.OLE + b"\x00" * 64, "application/octet-stream"))])
    assert bad.status_code == 415 and ".eml" in bad.json()["detail"]
    with SessionLocal() as db:  # nothing of a rejected batch is filed
        assert not db.scalars(select(Document).where(Document.claim_id == cid)).all()
    r = client.post(f"/api/claims/{cid}/documents", files=[
        ("files", ("notice.eml", make_eml(), "message/rfc822")),
        ("files", ("values.csv", sov_csv(3725001), "text/csv")),
        ("files", ("letter.docx", make_docx(), intake.DOCX))])
    assert r.status_code == 200, r.text
    assert [d["kind"] for d in r.json()] == ["email", "sheet", "docx"]
    assert client.post(f"/api/claims/{cid}/submit").status_code == 200
    with SessionLocal() as db:
        drain(db)
    docs = client.get(f"/api/claims/{cid}/documents").json()
    by = {d["filename"]: d for d in docs}
    email = by["notice.eml"]
    assert email["has_copy"] and email["pages"] >= 1 and email["meta"]["email"]["filed"] == 2
    assert email["meta"]["email"]["not_filed"][0]["filename"] == "photos.zip"
    assert email["meta"]["email"]["inline_images_skipped"] == 1 and email["meta"]["email"]["other_parts_skipped"] == 1
    kids = [d for d in docs if d["parent_id"] == email["id"]]
    assert [k["filename"] for k in kids] == ["fnol.pdf", "sov.xlsx"]  # listed right after the email
    assert [d["filename"] for d in docs][:3] == ["notice.eml", "fnol.pdf", "sov.xlsx"]
    assert all(k["source"]["channel"] == "email" and not k["is_segment"] for k in kids)
    pdf, sov = kids
    assert pdf["doc_type"] == "fnol" and pdf["pages"] >= 1
    assert sov["doc_type"] == "sov" and sov["doc_type_label"] == "Statement of values (SOV)" and sov["status"] == "processed"
    assert client.get(f"/files/documents/{email['id']}/copy").headers["content-type"] == "application/pdf"
    assert client.get(f"/files/documents/{email['id']}/original").content.startswith(b"From:")
    assert client.get(f"/files/documents/{pdf['id']}/copy").status_code == 404
    with SessionLocal() as db:
        outs = {o.key: o for o in db.scalars(select(AIOutput).where(AIOutput.document_id == sov["id"],
                                                                     AIOutput.review_status != "superseded"))}
        assert outs["doc_type"].content["how"] == "rules" and outs["doc_type"].model_metadata["provider"] == "rules"
        tiv = outs["total_tiv"]
        assert tiv.content["value"] == "3725000.50" and tiv.content["check"]["status"] == "verified" and not tiv.needs_review
        assert tiv.source_refs and tiv.source_refs[0]["lines"]  # cites the totals row of the reading copy
        rows = sorted((o for o in outs.values() if o.output_type == "line_item"), key=lambda o: o.content["row"])
        assert [o.content["sheet_row"] for o in rows] == [4, 5, 7]
        assert rows[2].content["cells"]["tiv"] == "675000.50" and all(o.source_refs for o in rows)
        page_lines = {ln["id"]: ln["text"] for p in db.get(Document, sov["id"]).pages for ln in p.lines}
        assert all(page_lines[o.source_refs[0]["lines"][0]].startswith(f"R{o.content['sheet_row']} |") for o in rows)
        assert [o.source_refs[0]["cell"] for o in rows] == ["SOV!A4:K4", "SOV!A5:K5", "SOV!A7:K7"]
        assert tiv.source_refs[0]["cell"] == "SOV!A8:K8"
        assert tiv.model_metadata["tiv_equals_parts_rows"] == 3
        csv_doc = db.get(Document, by["values.csv"]["id"])
        csv_tiv = db.scalars(select(AIOutput).where(AIOutput.document_id == csv_doc.id, AIOutput.key == "total_tiv",
                                                    AIOutput.review_status != "superseded")).one()
        assert csv_tiv.content["check"]["status"] == "conflict" and csv_tiv.needs_review and csv_doc.status == "needs_review"
        assert csv_tiv.content["check"]["alternatives"][0]["value"] == "3725000.50"
        assert csv_tiv.source_refs[0]["cell"] == "CSV!A8:K8"
    word_doc = by["letter.docx"]
    assert word_doc["kind"] == "docx" and word_doc["meta"]["docx"]["renderer"] == "python" and word_doc["pages"] >= 1
    stage = client.get(f"/api/claims/{cid}/stage/initial_review").json()
    g = next(x for x in stage["groups"] if x["doc_type"] == "sov" and x["document"]["id"] == sov["id"])
    assert g["table"] == "locations" and g["rows_total"] == 3 and {f["name"] for f in g["fields"]} >= {"total_tiv", "locations"}
    # the same PDF uploaded on its own repeats the attachment; reading the email again files nothing new
    dup = client.post(f"/api/claims/{cid}/documents", files=[("files", ("fnol copy.pdf", (SEED / "fnol.pdf").read_bytes(),
                                                                         "application/pdf"))]).json()[0]
    assert dup["status"] == "duplicate" and dup["duplicate_of"] == pdf["id"]
    assert client.post(f"/api/documents/{email['id']}/reprocess").status_code == 200
    with SessionLocal() as db:
        drain(db)
    again = [d for d in client.get(f"/api/claims/{cid}/documents").json() if d["parent_id"] == email["id"]]
    assert [(k["id"], k["status"] != "retired") for k in again] == [(k["id"], True) for k in kids]
    # a person can set the SOV type; reading the sheet again by rules keeps their correction
    fix = client.patch(f"/api/documents/{by['values.csv']['id']}/type", json={"doc_type": "other", "reason": "test"})
    assert fix.status_code == 200 and fix.json()["doc_type"] == "other"
    assert client.patch(f"/api/documents/{by['values.csv']['id']}/type", json={"doc_type": "sov", "reason": "test"}).status_code == 200
    with SessionLocal() as db:
        drain(db)
        assert db.get(Document, by["values.csv"]["id"]).effective_type == "sov"
        n = db.scalars(select(AIOutput).where(AIOutput.document_id == by["values.csv"]["id"], AIOutput.output_type == "line_item",
                                              AIOutput.review_status != "superseded")).all()
        assert len(n) == 3 and all(o.content["method"] == "rules" for o in n)
