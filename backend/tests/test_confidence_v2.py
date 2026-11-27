"""signals-v2 (27 Nov 2026): the false alarms the first real claim showed. A contact block printed twice (the
claimant's "Contact Information" and a reporting adjuster's), a phone read with its extension, a cause of loss given
as its cause code, a closer re-read that slips on a digital page, a placeholder in the policy-number box. Everything
is built in code; no model, GPU or real claim is needed."""
from __future__ import annotations

import numpy as np
import pytest

from app.vision import confidence as cf
from app.vision import grounding as g
from app.vision import kv
from app.vision.document import DocContent, Line, Page
from app.vision.tasks import extract as ex


def page(n: int, texts: list[str], source: str = "text") -> Page:
    lines = [Line(f"p{n}:L{i}", n, t, (0.08, 0.03 * i, 0.92, 0.03 * i + 0.02), None if source == "text" else 0.95)
             for i, t in enumerate(texts, 1)]
    return Page(n, 1275, 1650, b"", source, lines, meta={})


def _field(value, lines, status="verified", kind=None, match=1.0, alternatives=None, note=None):
    chk = {"status": status, "match": match, "lines": lines, "refs": [{"page": int(lines[0][1]), "bbox": [0, 0, 1, 1],
                                                                       "lines": lines}] if lines else [], "ocr_conf": None}
    if alternatives is not None:
        chk["alternatives"] = alternatives
    if note:
        chk["note"] = note
    return {"value": value, "raw_value": None, "kind": kind or g.kind_of("x"), "model_lines": lines,
            "model_confidence": "high", "check": chk}


def _two_contacts() -> DocContent:
    """A loss notice that prints the claimant's contact block on p. 2 and a reporting adjuster's on p. 3."""
    return DocContent("pdf", [
        page(1, ["PROPERTY LOSS NOTICE", "Agency | Lakeside Insurance Agency", "Tel | +1 512 555 0177"]),
        page(2, ["Loss details", "CAUSE", "At a fire of a frame house, 1234 Market St. Austin, TX 78701.",
                 "Contact Information: Jane Roe jane.roe@acme.com 512-555-0100 X 1512"]),
        page(3, ["Reporting information", "Adjuster", "Sam Poe", "sam.poe@adjusters.com", "+1 512 555 0199"]),
    ])


MODEL = cf.Model(names=cf.NAMES, w=np.array([{"ground_verified": 1.22, "ground_match": 1.49, "kv_agree": 1.99,
                                               "kv_disagree": -5.73, "format_bad": -1.89, "reread_agree": 4.81}.get(n, 0.0)
                                              for n in cf.NAMES]), b=-0.48, threshold=0.84)


# ---------------------------------------------------------------- comparisons
def test_phones_compare_without_extension_or_country_code():
    assert g.same_value("5125550100", "512-555-0100 X 1512", "phone")
    assert g.same_value("+1 (512) 555-0100", "512.555.0100 ext. 12", "phone")
    assert g.same_value("5125550100x1512", "512-555-0100", "phone")
    assert not g.same_value("5125550100", "512-555-0199", "phone")
    assert cf.format_ok("contact_phone", "phone", "512-555-0100 X 1512")  # an extension is no extra digit
    assert g.score("5125550100", "Jane Roe 512-555-0100 X 1512", "phone") == 1.0


def test_relation_agree_partial_and_cut_short():
    # a cause code agrees with the printed cause that names it first, never one after "no" or behind another cause
    assert kv.relation("Fire", "At a fire of a frame house, 1234 Market St.", "text", "cause_of_loss") == "agree"
    assert kv.relation("Fire damage", "Kitchen fire spread to the attic", "text", "cause_of_loss") == "agree"
    assert kv.relation("Fire", "No fire; water from a burst supply line", "text", "cause_of_loss") == "disagree"
    assert kv.relation("Fire", "Water damage; the fire department was called", "text", "cause_of_loss") == "disagree"
    assert kv.relation("Fire", "At a fire of a frame house", "text", "loss_location") == "disagree"  # causes only
    # a model value the printed text goes on after is cut short: it disagrees, unless only "Inc" or "LLC" follows
    assert kv.relation("Replacement Cost", "Replacement Cost except roof surfacing Actual Cash Value", "text",
                       "valuation") == "disagree"
    assert kv.relation("Lakeshore Adjusting", "Lakeshore Adjusting LLC", "text", "organization") == "agree"
    # the model's text goes on after the printed one (a reader stopped at a cell edge): no evidence either way
    assert kv.relation("1234 Market St Austin TX 78701", "1234 Market St", "text", "loss_location") == "partial"
    assert kv.relation("David Carter", "David Carter, Lakeshore Adjusting Services", "text", "adjuster_name") == "agree"


def test_a_contact_block_is_a_label_of_all_three_contact_fields():
    got = kv.read(_two_contacts(), "fnol")
    assert got["contact_name"].value == "Jane Roe" and got["contact_name"].label == "contact information"
    assert got["contact_email"].value == "jane.roe@acme.com"
    # the agency's "Tel" comes first in reading order; the contact block's phone is another printed instance
    assert kv.compare("5125550100", got["contact_phone"], "contact_phone") == "agree"
    assert kv.compare("+1 512 555 0199", got["contact_phone"], "contact_phone") == "disagree"


def test_the_label_settles_two_printed_contacts():
    d = _two_contacts()
    got = kv.read(d, "fnol")
    assert kv.label_settles("contact_name", "Jane Roe", ["Sam Poe"], got["contact_name"])
    assert not kv.label_settles("contact_name", "Sam Poe", ["Jane Roe"], got["contact_name"])
    assert not kv.label_settles("contact_name", "Jane Roe", ["Sam Poe"], None)
    # extraction: two verified candidates from two page groups; the one after the field's label wins, no conflict
    lmap, ordered = d.line_map(), d.lines
    a = ex._check_field("contact_name", {"value": "Jane Roe", "lines": ["p2:L4"], "confidence": "high"}, d, lmap, ordered)
    b = ex._check_field("contact_name", {"value": "Sam Poe", "lines": ["p3:L3"], "confidence": "high"}, d, lmap, ordered)
    assert a["check"]["status"] == b["check"]["status"] == "verified"
    win = ex._pick("contact_name", [b, a], {}, got["contact_name"])
    assert win["value"] == "Jane Roe" and win["check"]["status"] == "verified"
    assert win["check"]["alternatives"][0]["value"] == "Sam Poe" and "p. 3" in win["check"]["note"]
    # without the second reader it stays a conflict for a person
    assert ex._pick("contact_name", [b, a], {}, None)["check"]["status"] == "conflict"


# ---------------------------------------------------------------- conflicts in the score
def test_a_conflict_is_grounded_never_verified_and_says_what_else_is_printed():
    # both dates are printed after the field's label, so the label cannot say which one is the field's
    d = DocContent("pdf", [page(1, ["Inspection date | 03/09/2026"]), page(2, ["Inspection date | 03/12/2026"])])
    alt = [{"value": "2026-03-12", "lines": ["p2:L1"], "refs": [{"page": 2, "bbox": [0, 0, 1, 1], "lines": ["p2:L1"]}]}]
    f = _field("2026-03-09", ["p1:L1"], status="conflict", kind="date", alternatives=alt)
    s = cf.field_signals("inspection_date", f, d, "adjuster_report", cf.context(d, "adjuster_report", {"inspection_date": f}))
    assert s["ground_verified"] == 1 and s["ground_match"] == 1.0  # found where it was cited
    assert s["kv_agree"] == 1 and s["conflict"] == 1 and not s["settled_by_label"]
    out = cf.score(s, MODEL)
    assert out["p"] > 0.84 and not out["verified"] and out["conflict"]
    assert out["failed"][0] == "Also printed on p. 2: “2026-03-12”; a person picks the right one"
    assert "Not found on the line the model cited" not in out["failed"]
    # one printed after the label and one printed elsewhere: the label settles it
    d2 = DocContent("pdf", [page(1, ["Inspection date | 03/09/2026"]), page(2, ["Re-inspected 03/12/2026"])])
    s2 = cf.field_signals("inspection_date", f, d2, "adjuster_report",
                          cf.context(d2, "adjuster_report", {"inspection_date": f}))
    assert s2["settled_by_label"] and s2["conflict"] == 0 and cf.score(s2, MODEL)["verified"]


def test_a_conflict_the_label_settles_is_scored_like_any_value():
    d = _two_contacts()
    alt = [{"value": "sam.poe@adjusters.com", "lines": ["p3:L4"], "refs": [{"page": 3, "bbox": [0, 0, 1, 1]}]}]
    f = _field("jane.roe@acme.com", ["p2:L4"], status="conflict", kind="email", alternatives=alt)
    ctx = cf.context(d, "fnol", {"contact_email": f})
    s = cf.field_signals("contact_email", f, d, "fnol", ctx)
    assert s["settled_by_label"] and s["conflict"] == 0 and s["kv_agree"] == 1
    out = cf.score(s, MODEL)
    assert out["verified"] and not out["conflict"] and out["settled_by_label"]


def test_a_rule_conflict_without_alternatives_gives_its_own_note():
    d = DocContent("pdf", [page(1, ["Policy number | PN-456721"])])
    f = _field("PN-456721", ["p1:L1"], status="conflict", kind="id",
               note="Same value as the policy number; the claim number is probably not printed here")
    out = cf.score(cf.field_signals("claim_number", f, d, "fnol", cf.context(d, "fnol", {"claim_number": f})), MODEL)
    assert not out["verified"] and out["failed"][0].startswith("Same value as the policy number")


# ---------------------------------------------------------------- re-read and format
def test_a_reread_slip_on_a_digital_page_is_no_disagreement():
    d = _two_contacts()
    f = _field("jane.roe@acme.com", ["p2:L4"], kind="email")
    slip = {"value": "jane.rae@acme.com", "raw": "jane.rae@acme.com", "status": "disagree"}
    s = cf.field_signals("contact_email", f, d, "fnol", cf.context(d, "fnol", {"contact_email": f},
                                                                     reread={"contact_email": slip}))
    assert s["reread"] == "misread" and s["reread_disagree"] == 0 and s["reread_agree"] == 0
    # another value that IS printed in the crop is a real disagreement
    other = {"value": "sam.poe@adjusters.com", "raw": "sam.poe@adjusters.com", "status": "disagree"}
    f3 = _field("jane.roe@acme.com", ["p2:L4", "p3:L4"], kind="email")
    s3 = cf.field_signals("contact_email", f3, d, "fnol", cf.context(d, "fnol", {"contact_email": f3},
                                                                       reread={"contact_email": other}))
    assert s3["reread"] == "disagree" and s3["reread_disagree"] == 1
    # on a scan the same slip counts: OCR text is not exact
    scan = DocContent("pdf", [page(1, ["Email | jane.roe@acme.com"], source="ocr")])
    f2 = _field("jane.roe@acme.com", ["p1:L1"], kind="email")
    s2 = cf.field_signals("contact_email", f2, scan, "fnol", cf.context(scan, "fnol", {"contact_email": f2},
                                                                         reread={"contact_email": slip}))
    assert s2["reread"] == "disagree" and s2["reread_disagree"] == 1


def test_a_placeholder_says_it_is_one():
    assert cf.format_note("policy_number", "id", "Per Attached Schedule") == \
        "“Per Attached Schedule” is placeholder text, not a policy number"
    assert cf.format_note("policy_number", "id", "Blanket") == "“Blanket” has no digits, so it is not a policy number"
    d = DocContent("pdf", [page(1, ["POLICY NUMBER | Per Attached Schedule"]), page(2, ["Policy number: ARMB123456-25"])])
    f = _field("Per Attached Schedule", ["p1:L1"], kind="id")
    out = cf.score(cf.field_signals("policy_number", f, d, "fnol", cf.context(d, "fnol", {"policy_number": f})), MODEL)
    assert not out["verified"] and out["veto"] == ["format_bad"]
    assert out["failed"][0] == "“Per Attached Schedule” is placeholder text, not a policy number"
    assert "ARMB123456-25" in out["failed"][1]  # the number printed after its label
    # ... which a reviewer can take with one click: offered with where it is printed, never applied
    lv = out["label_value"]
    assert lv["value"] == "ARMB123456-25" and lv["page"] == 2 and lv["lines"] == ["p2:L1"] and len(lv["bbox"]) == 4
    good = _field("ARMB123456-25", ["p2:L1"], kind="id")
    ok = cf.score(cf.field_signals("policy_number", good, d, "fnol", cf.context(d, "fnol", {"policy_number": good})), MODEL)
    assert ok["verified"] and ok["label_value"] is None
    # free text after a label can be any words: it stays a reason, never a one-click value
    p = DocContent("pdf", [page(1, ["Valuation: At time of loss, the basis of adjustment shall be as follows:",
                                    "Replacement cost new"])])
    t = _field("Actual Cash Value", ["p1:L2"], kind="text", status="unverified", match=0.0)
    out = cf.score(cf.field_signals("valuation", t, p, "policy", cf.context(p, "policy", {"valuation": t})), MODEL)
    assert out["x"].get("kv_disagree") == 1.0  # the label was read, and prints something else
    assert not out["verified"] and out["label_value"] is None


@pytest.mark.parametrize("legible", [True, False])
def test_a_reread_value_counts_whatever_its_legible_flag(tmp_path, legible):
    import fitz
    from types import SimpleNamespace

    from app.vision import document, reread

    pdf = fitz.open()
    pg = pdf.new_page(width=612, height=792)
    pg.insert_text((50, 80), "Contact Information: Jane Roe jane.roe@acme.com 512-555-0100 X 1512", fontsize=10)
    path = tmp_path / "doc.pdf"
    pdf.save(path)
    d = document.load_pdf(path, ocr=False)
    ln = d.pages[0].lines[0]
    f = _field("5125550100", [ln.id], kind="phone", status="unverified", match=0.0)
    sig = cf.field_signals("contact_phone", f, d, "fnol", cf.context(d, "fnol", {"contact_phone": f}))
    chat = lambda **kw: ({"value": "512-555-0100 X 1512", "label": "Contact Information:", "legible": legible},  # noqa: E731
                         {"model": kw["model"]})
    r = reread.reread_field(d, "fnol", "contact_phone", f, sig, provider=SimpleNamespace(chat_json=chat))
    assert r["status"] == "agree" and r["legible"] is legible


def test_weights_from_before_the_hold_rule_are_not_used(tmp_path):
    import json

    rng = np.random.default_rng(0)
    exs = [cf.Example(x={**{n: 0.0 for n in cf.NAMES}, "ground_verified": 1.0, "kv_disagree": float(i % 5 == 0)},
                      y=int(i % 5 != 0 or rng.random() < 0.05), group=f"g{i % 12}") for i in range(400)]
    path = cf.save_weights(cf.calibrate(exs, target=0.95, l2=1.0), tmp_path / "w.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["hold"] == ["conflict"] and cf.load_weights(path) is not None
    old = {k: v for k, v in data.items() if k != "hold"}
    assert cf.mismatch(old) and "hold" in cf.mismatch(old)
