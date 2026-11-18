"""A4 accuracy layer: the second field reader (labels + kv), the targeted re-read and its routing, the calibrated
confidence (signals, fit, threshold) and the OCR word re-read. Everything is built in code; no model, GPU, real claim
or generated fixture is needed (the PDFs some tests draw are made here)."""
from __future__ import annotations

import io
import json
from types import SimpleNamespace

import fitz
import numpy as np
from PIL import Image, ImageFilter

from app.vision import confidence as cf
from app.vision import document, kv, ocr_reread, reread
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


# ---------------------------------------------------------------- signals
def _field(value, lines, status="verified", kind=None, conf="high", match=1.0):
    return {"value": value, "raw_value": None, "kind": kind, "model_lines": lines, "model_confidence": conf,
            "check": {"status": status, "match": match, "lines": lines, "refs": [], "ocr_conf": None}}


def test_signals_name_the_second_reader_checks_and_other_documents():
    d = doc(page(1, ["ESTIMATE", "Replacement cost value (RCV) | $171,488.00", "Less depreciation | ($15,270.00)",
                     "Actual cash value (ACV) | $156,218.00"]))
    fields = {"rcv": _field("171488.00", ["p1:L2"]), "depreciation": _field("15270.00", ["p1:L3"]),
              "acv": _field("165218.00", ["p1:L4"], status="unverified", match=0.6)}
    ctx = cf.context(d, "estimate", fields)
    s = cf.field_signals("rcv", fields["rcv"], d, "estimate", ctx)
    assert s["ground_verified"] == 1 and s["kv_agree"] == 1 and s["kv_disagree"] == 0
    assert s["check_bad"] == 1 and "is not the ACV" in s["check_note"]  # 171,488 - 15,270 != 165,218
    a = cf.field_signals("acv", fields["acv"], d, "estimate", ctx)
    assert a["kv_disagree"] == 1 and a["kv_raw"] == "$156,218.00" and a["ground_verified"] == 0
    assert a["ocr"] == 0 and a["ocr_doubt"] == 0 and a["blur"] == 0  # a text layer: no OCR signals
    # the same date of loss in another document of the claim agrees; a verified different one disagrees
    fn = doc(page(1, ["Date of loss | 03/05/2026"]))
    f = {"date_of_loss": _field("2026-03-05", ["p1:L1"])}
    ok = cf.field_signals("date_of_loss", f["date_of_loss"], fn, "fnol",
                          cf.context(fn, "fnol", f, peers={"date_of_loss": [("2026-03-05", True, "policy")]}))
    bad = cf.field_signals("date_of_loss", f["date_of_loss"], fn, "fnol",
                           cf.context(fn, "fnol", f, peers={"date_of_loss": [("2026-03-06", True, "policy")]}))
    assert ok["xdoc_agree"] == 1 and bad["xdoc_disagree"] == 1 and bad["xdoc_peer"] == "2026-03-06"
    assert cf.format_ok("contact_phone", "phone", "555-0148") is False
    assert cf.format_ok("date_of_loss", "date", "2026-03-05") and not cf.format_ok("date_of_loss", "date", "1890-01-01")


def test_ocr_signals_take_the_lowest_score_of_the_value_words():
    meta = {"words": [[0, 0.08, 0.30, "Policy number", 0.99], [0, 0.40, 0.60, "PN-456721", 0.71],
                      [0, 0.70, 0.90, "Page 1", 0.55]], "words_v": 1}
    p = page(1, ["Policy number | PN-456721 | Page 1"], source="ocr", meta=meta)
    d = doc(p)
    f = _field("PN-456721", ["p1:L1"], kind="id")
    s = cf.field_signals("policy_number", f, d, "fnol", cf.context(d, "fnol", {"policy_number": f}))
    assert s["ocr"] == 1 and s["ocr_min"] == 0.71 and s["ocr_words"] == ["PN-456721"]  # not the footer's 0.55
    assert abs(s["ocr_doubt"] - 0.29) < 1e-9
    assert cf.quality_blur(7000) == 0 and cf.quality_blur(50) == 1 and 0 < cf.quality_blur(600) < 1
    assert cf.quality_low_contrast(0.6) == 0 and cf.quality_low_contrast(0.05) == 1


def test_page_quality_tells_a_sharp_page_from_a_blurred_one():
    pdf = fitz.open()
    pg = pdf.new_page(width=612, height=792)
    for i in range(30):
        pg.insert_text((50, 60 + 22 * i), f"Line {i}: Replacement cost value $171,488.00 dated 03/05/2026", fontsize=10)
    pix = pg.get_pixmap(dpi=150)
    sharp_png = pix.tobytes("png")
    img = Image.open(io.BytesIO(sharp_png)).convert("L")
    buf = io.BytesIO()
    img.filter(ImageFilter.GaussianBlur(1.6)).save(buf, "PNG")
    sharp = cf.page_quality(Page(1, pix.width, pix.height, sharp_png, "ocr", []))
    blurred = cf.page_quality(Page(1, pix.width, pix.height, buf.getvalue(), "ocr", []))
    assert sharp["sharpness"] > 5 * blurred["sharpness"]
    assert cf.quality_blur(blurred["sharpness"]) > cf.quality_blur(sharp["sharpness"])


# ---------------------------------------------------------------- calibration
def _examples(n_ok=300, seed=0):
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n_ok + 40):
        wrong = i >= n_ok
        x = {n: 0.0 for n in cf.NAMES}
        x["ground_verified"] = 1.0 if (not wrong or rng.random() < 0.5) else 0.0
        x["ground_match"] = x["ground_verified"]
        x["kv_agree"] = 1.0 if (not wrong and rng.random() < 0.7) else 0.0
        x["kv_disagree"] = 1.0 if (wrong and rng.random() < 0.6) else 0.0
        x["ocr"] = 1.0 if rng.random() < 0.4 else 0.0
        x["ocr_doubt"] = x["ocr"] * (rng.uniform(0.2, 0.5) if wrong else rng.uniform(0.0, 0.08))
        x["model_doubt"] = 1.0 if rng.random() < 0.03 else 0.0  # the model's rating carries nothing here
        x["xdoc_agree"] = 1.0 if (wrong and rng.random() < 0.3) else 0.0  # pulls the wrong way: must stay at 0
        out.append(cf.Example(x=x, y=0 if wrong else 1, group=f"g{i % 12}", field="f", kind="money",
                              status="verified" if x["ground_verified"] else "unverified", key=f"k{i}", set="s"))
    return out


def test_fit_respects_signs_and_learns_the_disagreement():
    ex = _examples()
    X = np.array([[e.x[n] for n in cf.NAMES] for e in ex])
    y = np.array([e.y for e in ex], dtype=float)
    w, b = cf.fit(X, y, cf.SIGNS, l2=1.0)
    W = dict(zip(cf.NAMES, w))
    assert W["kv_disagree"] < -1 and W["ocr_doubt"] < 0 and W["kv_agree"] > 0 and W["ground_verified"] > 0
    assert W["xdoc_agree"] == 0  # its data says "agreement means wrong": the sign constraint holds it at 0
    assert all(s * v >= -1e-9 for s, v in zip(cf.SIGNS, w))
    assert W["reread_agree"] == 0 and W["blur"] == 0  # constant features get no weight


def test_threshold_is_the_lowest_with_the_target_precision():
    p = np.array([0.99, 0.98, 0.97, 0.96, 0.95, 0.94, 0.5, 0.4])
    y = np.array([1, 1, 1, 0, 1, 1, 0, 1], dtype=float)
    # p >= 0.97: 3/3; p >= 0.96: 3/4; p >= 0.94: 5/6 -> only 0.97 and above reach precision 1.0
    assert cf.pick_threshold(p, y, target=0.99, min_n=1) == 0.97
    assert cf.pick_threshold(p, y, target=0.8, min_n=1) == 0.94
    assert cf.pick_threshold(p, y, target=0.99, min_n=5) == 1.01  # not enough values above any threshold
    assert cf.wilson_low(99, 100) < 0.99 < 1 and cf.ece(np.array([0.9, 0.9]), np.array([1.0, 1.0])) == 0.1


def test_calibrate_reports_held_out_precision_and_explains_failures():
    rep = cf.calibrate(_examples(), target=0.99, l2=1.0)
    h = rep["held_out"]
    assert rep["examples"] == 340 and rep["errors"] == 40 and rep["groups"] == 12
    assert h["precision"] is None or h["precision"] >= 0.99
    assert 0 < h["coverage"] < 1 and h["ece"] < 0.1 and h["auc"] > 0.9
    assert rep["today"]["precision"] < h["precision"]  # grounding alone verifies some wrong values
    model = cf.Model(names=cf.NAMES, w=np.array([rep["weights"][n] for n in cf.NAMES]), b=rep["bias"],
                     threshold=rep["threshold"])
    sig = {"status": "verified", "kind": "money", "kv_raw": "$156,218.00", **{n: 0.0 for n in cf.NAMES},
           "ground_verified": 1.0, "ground_match": 1.0, "kv_disagree": 1.0}
    out = cf.score(sig, model)
    assert not out["verified"] and out["failed"][0] == "The value printed after its label reads “$156,218.00”"
    ok = cf.score({**sig, "kv_disagree": 0.0, "kv_agree": 1.0}, model)
    assert ok["verified"] and ok["failed"] == [] and ok["x"]["kv_agree"] == 1.0


def test_a_value_its_rules_reject_is_never_verified():
    w = np.array([{"ground_verified": 5.0, "check_bad": -1.0}.get(n, 0.0) for n in cf.NAMES])
    model = cf.Model(names=cf.NAMES, w=w, b=0.0, threshold=0.9)
    sig = {"status": "verified", "kind": "money", **{n: 0.0 for n in cf.NAMES}, "ground_verified": 1.0,
           "check_bad": 1.0, "check_note": "RCV 182,400.00 - depreciation 182,400.00 is not the ACV 164,160.00"}
    out = cf.score(sig, model)
    assert out["p"] > 0.9 and not out["verified"] and out["veto"] == ["check_bad"]
    assert "is not the ACV" in out["failed"][0]  # the broken rule is the first reason shown
    ok = cf.score({**sig, "check_bad": 0.0}, model)
    assert ok["verified"] and ok["veto"] == [] and ok["failed"] == []


def test_a_value_short_of_the_threshold_says_why():
    """A carrier printed in a letterhead has no label for the second reader: grounding is its only support. Below the
    threshold the review names the missing confirmation instead of showing no reason."""
    w = np.array([{"ground_verified": 1.22, "ground_match": 1.49, "kv_agree": 1.99, "xdoc_agree": 2.38}.get(n, 0.0)
                  for n in cf.NAMES])
    model = cf.Model(names=cf.NAMES, w=w, b=-0.48, threshold=0.942)
    sig = {"field": "carrier", "status": "verified", "kind": "text", "kv": "missing", **{n: 0.0 for n in cf.NAMES},
           "ground_verified": 1.0, "ground_match": 1.0, "kind_text": 1.0}
    out = cf.score(sig, model)
    assert 0.9 < out["p"] < 0.942 and not out["verified"] and out["failed"] == ["No printed label confirms it"]
    pn = cf.score({**sig, "field": "policy_number", "kind": "id", "kind_text": 0.0}, model)
    assert pn["failed"] == ["No other document of the claim confirms it", "No printed label confirms it"]  # largest first
    bare = cf.score({**sig, "field": "a_field_without_labels"}, model)
    assert bare["failed"] == ["Only its cited line supports it (score 0.90, Verified from 0.94)"]
    assert cf.score({**sig, "kv": "agree", "kv_agree": 1.0}, model)["failed"] == []  # Verified: nothing to say


def test_weights_fitted_under_another_rule_are_not_used(tmp_path):
    """The threshold is picked under one verdict rule (the veto) for one set of signals; a weights file from another
    rule or other signals is ignored (the grounding check decides review, as without weights) until it is refitted."""
    path = cf.save_weights(cf.calibrate(_examples(), target=0.99, l2=1.0), tmp_path / "ok.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["veto"] == list(cf.VETO) and cf.load_weights(path) is not None
    for name, change in [("pre_veto", {"veto": None}), ("other_rule", {"veto": ["check_bad"]}),
                         ("other_labels", {"labels_version": "labels-v0"}), ("other_kv", {"kv_version": "kv-v0"}),
                         ("unknown", {"features": data["features"] + ["gut_feeling"],
                                      "weights": {**data["weights"], "gut_feeling": 1.0}})]:
        p = tmp_path / f"{name}.json"
        p.write_text(json.dumps({k: v for k, v in {**data, **change}.items() if v is not None}), encoding="utf-8")
        assert cf.mismatch(json.loads(p.read_text(encoding="utf-8"))) and cf.load_weights(p) is None, name


def test_corrections_become_examples_without_text():
    ex = cf.examples_from_corrections([{"x": {"kv_disagree": 1, "ground_verified": 1}, "correct": False, "group": "CLM-1",
                                        "field": "acv"}])
    assert ex[0].y == 0 and ex[0].x["kv_disagree"] == 1.0 and ex[0].x["ocr"] == 0.0 and ex[0].group == "CLM-1"


def test_free_text_that_starts_with_its_key_is_labelled_right():
    # the adjuster report prints more than the answer key: a reviewer would accept it
    assert cf.label_right("Pipe burst (confirmed) - failed copper supply line fitting", "Pipe burst", "text")
    assert not cf.label_right("Pipe", "Pipe burst", "text") and not cf.label_right("Burst pipe", "Pipe burst", "text")
    assert not cf.label_right("Fire (kitchen)", "Fi", "text")  # a key this short proves nothing
    assert cf.label_right("156218.00", "156218.00", "money") and not cf.label_right("156278.00", "156218.00", "money")


def test_counterfactuals_are_the_wrong_values_a_reader_gives():
    d = doc(page(1, ["ESTIMATE", "Replacement cost value (RCV) | $171,488.00", "Actual cash value (ACV) | $156,218.00",
                     "Less depreciation | ($15,270.00)"]))
    f = _field("156218.00", ["p1:L3"], kind="money")
    got = {c["counterfactual"]: c for c in cf.counterfactuals("acv", f, "156218.00", d)}
    other, mis = got["other_value"], got["misread"]
    # the nearest other amount on the page, cited where it is printed: grounding alone verifies it
    assert other["value"] == "171488.00" and other["model_lines"] == ["p1:L2"] and other["check"]["status"] == "verified"
    # one middle digit misread (1 -> 7): grounding does not find it on the cited line
    assert mis["value"] == "156278.00" and mis["check"]["status"] not in ("verified", "relocated")
    assert cf.counterfactuals("cause_of_loss", _field("Pipe burst", ["p1:L1"], kind="text"), "Pipe burst", d) == []
    # in the calibration examples, both are wrong values of their own set, held out with the document's family
    rec = {"key": "short:estimate.pdf", "doc_type": "estimate", "family": "estimate", "set": "short",
           "fields": {"acv": f}, "gt": {"acv": "156218.00"}}
    ex = cf.examples_from_records([(rec, d)])
    assert [(e.y, e.set) for e in ex] == [(1, "short"), (0, "counterfactual"), (0, "counterfactual")]
    assert {e.key for e in ex[1:]} == {"short:estimate.pdf#other_value", "short:estimate.pdf#misread"}
    assert all(e.group == "estimate" for e in ex)
    assert len(cf.examples_from_records([(rec, d)], counterfactual=False)) == 1


# ---------------------------------------------------------------- targeted re-read
def _pdf(tmp_path, rows: list[str]):
    pdf = fitz.open()
    pg = pdf.new_page(width=612, height=792)
    for i, t in enumerate(rows):
        pg.insert_text((50, 80 + 24 * i), t, fontsize=10)
    path = tmp_path / "doc.pdf"
    pdf.save(path)
    return path


def test_reread_routing():
    base = {"value": "156218.00", "has_region": True, "narrative": False, "ground_verified": 1.0, "ocr": 0.0,
            "ocr_min": None}
    assert not reread.wanted(base)
    assert reread.wanted({**base, "kv_disagree": 1.0})
    assert reread.wanted({**base, "ground_verified": 0.0})
    assert reread.wanted({**base, "ocr": 1.0, "ocr_min": 0.72})
    assert not reread.wanted({**base, "ocr": 1.0, "ocr_min": 0.95})
    assert not reread.wanted({**base, "kv_disagree": 1.0, "narrative": True})
    assert not reread.wanted({**base, "kv_disagree": 1.0, "has_region": False})
    sigs = {"a": {**base, "ocr": 1.0, "ocr_min": 0.8}, "b": {**base, "kv_disagree": 1.0}, "c": base,
            "d": {**base, "check_bad": 1.0}}
    assert reread.plan(sigs) == ["b", "d", "a"] and reread.plan(sigs, limit=1) == ["b"]


def test_reread_field_reads_the_cited_region_at_300_dpi(tmp_path):
    path = _pdf(tmp_path, ["ESTIMATE SUMMARY", "Replacement cost value | $171,488.00",
                           "Actual cash value (ACV) | $156,218.00"])
    d = document.load_pdf(path, ocr=False)
    acv_line = next(ln for ln in d.pages[0].lines if "Actual" in ln.text)
    f = _field("165218.00", [acv_line.id], status="unverified", match=0.6)
    sig = cf.field_signals("acv", f, d, "estimate", cf.context(d, "estimate", {"acv": f}))
    assert reread.wanted(sig)
    calls = []

    def chat_json(**kw):
        calls.append(kw)
        return ({"value": "$156,218.00", "label": "Actual cash value (ACV)", "legible": True},
                {"model": kw["model"], "latency_s": 0.4})

    r = reread.reread_field(d, "estimate", "acv", f, sig, provider=SimpleNamespace(chat_json=chat_json))
    assert r["value"] == "156218.00" and r["status"] == "disagree" and r["agrees_with"] == "kv"
    assert r["model"] == reread.MODEL and r["meta"]["model"] == reread.MODEL and calls[0]["num_predict"] == 200
    assert calls[0]["task"] == "reread" and len(calls[0]["images"]) == 1
    ref = r["source_refs"][0]
    assert ref["page"] == 1 and ref["dpi"] == 300 and acv_line.id in ref["lines"]
    w, h = r["crop_px"]
    assert w > 1.5 * h and h < 300  # one line and its label, not the page
    # the re-read result becomes a signal of the field
    s2 = cf.field_signals("acv", f, d, "estimate", cf.context(d, "estimate", {"acv": f}, reread={"acv": r}))
    assert s2["reread_disagree"] == 1 and s2["reread_value"] == "$156,218.00"


# ---------------------------------------------------------------- OCR re-read of unsure digits
def test_ocr_reread_cuts_unsure_digits_and_keeps_the_originals(tmp_path, monkeypatch):
    # a second line, so the page has the words a text layer needs (document.MIN_TEXT_WORDS) and keeps its lines
    path = _pdf(tmp_path, ["Invoice total | $9,420.00", "Lakeview Restoration LLC, 2210 Quarry Road, Aurora IL"])
    d = document.load_pdf(path, ocr=False)
    p = d.pages[0]
    ln = p.lines[0]
    p.lines[0] = Line(ln.id, 1, "Invoice total | $9,428.00", ln.bbox, 0.8)
    p.meta = {"words": [[0, 0.08, 0.2, "Invoice total", 0.99], [0, 0.22, 0.34, "$9,428.00", 0.61]], "words_v": 1}
    words = ocr_reread.unsure_words(p)
    assert [w.text for w in words] == ["$9,428.00"]  # the sure label is left alone
    seen = []

    class Engine:
        def recognize_txt(self, imgs):
            seen.extend(imgs)
            return SimpleNamespace(txts=("$9,420.00",), scores=[0.97])

    monkeypatch.setattr(document, "_ocr_engine", lambda: Engine())
    res = ocr_reread.reread_words(d, p, words)
    assert res[0]["new"] == "$9,420.00" and res[0]["accept"] and res[0]["dpi"] == 300
    assert seen[0].ndim == 3 and seen[0].shape[2] == 3 and seen[0].shape[0] < 120  # one word, at 300 DPI
    assert ocr_reread.apply(p, res) == 1
    assert p.lines[0].text == "Invoice total | $9,420.00" and p.meta["words"][1][3:] == ["$9,420.00", 0.97]
    assert p.meta["words_reread"][0]["old"] == "$9,428.00" and p.meta["words_reread"][0]["old_score"] == 0.61
    # a reading that is not clearly better, or changes the token's shape, is not accepted
    assert not ocr_reread._shape_ok("$9,428.00", "Total") and ocr_reread._shape_ok("03/05/2026", "03/06/2026")
