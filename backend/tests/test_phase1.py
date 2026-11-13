"""Phase 1 (speed + accuracy): provider options and cut-off salvage, page routing and grouping, the table skip,
home-page conflicts, classification priors, sign-aware money and whole-token ids, job priority affinity.
All fixtures are built in code; no model, GPU or real claim data is used."""
from __future__ import annotations

import json

import pytest

from app.config import settings
from app.models import Job
from app.services import jobs as jobsmod
from app.vision import grounding as g
from app.vision import route
from app.vision.document import DocContent, Line, Page
from app.vision.providers import ollama
from app.vision.providers.ollama import OllamaProvider, salvage_json
from app.vision.tasks import classify as cls
from app.vision.tasks import extract as ex


def page(n: int, texts: list[str], source: str = "text") -> Page:
    lines = [Line(f"p{n}:L{i}", n, t, (0.08, 0.03 * i, 0.92, 0.03 * i + 0.02), None if source == "text" else 0.95)
             for i, t in enumerate(texts, 1)]
    return Page(n, 1275, 1650, b"", source, lines)


def doc(*pages: Page) -> DocContent:
    return DocContent("pdf", list(pages))


# ---------------------------------------------------------------- provider
def test_salvage_keeps_complete_fields_and_rows():
    data, partial = salvage_json('{"a": {"value": "1", "lines": ["p1:L1"]}, "b": {"value": "2", "li')
    assert data == {"a": {"value": "1", "lines": ["p1:L1"]}} and partial == ["b"]
    data, partial = salvage_json('{"a": {"value": "1", "lines": []}, "line_items": [{"x": 1}, {"x": 2}, {"x": ')
    assert data["line_items"] == [{"x": 1}, {"x": 2}] and partial == ["line_items"]
    assert salvage_json("not json") == ({}, [])
    assert salvage_json('{"a": 1}') == ({"a": 1}, [])


class _Resp:
    def __init__(self, body: dict, status: int = 200):
        self._b, self.status_code, self.text = body, status, json.dumps(body)

    def json(self):
        return self._b


def test_chat_json_fixed_options_and_salvage(monkeypatch):
    sent = {}

    def fake_post(url, json=None, timeout=None):  # noqa: A002
        if url.endswith("/api/show"):
            return _Resp({"capabilities": ["completion", "vision"]})
        sent.update(json)
        return _Resp({"message": {"content": '{"policy_number": {"value": "PN-1", "lines": ["p1:L1"], "confidence": "high"}, "carr'},
                      "done_reason": "length", "eval_count": 300, "eval_duration": 6e9, "prompt_eval_count": 900})

    p = OllamaProvider("http://ollama.test")
    monkeypatch.setattr(ollama.httpx, "post", fake_post)
    monkeypatch.setattr(p, "ensure_only", lambda m: None)
    monkeypatch.setattr(p, "_fits", lambda m, need: (True, 4000))
    data, meta = p.chat_json(model="m", system="s", prompt="x", schema={"type": "object"}, task="extract", num_predict=321)
    o = sent["options"]
    assert o["temperature"] == settings.temperature and o["presence_penalty"] == 0 and o["repeat_penalty"] == 1
    assert o["top_k"] == 20 and o["top_p"] == 0.95 and o["num_ctx"] == settings.num_ctx and o["num_predict"] == 321
    assert "think" not in sent  # this model has no thinking capability: Ollama would answer 400
    assert data == {"policy_number": {"value": "PN-1", "lines": ["p1:L1"], "confidence": "high"}}
    assert meta["salvaged"] == [] and meta["done_reason"] == "length" and meta["tok_s"] == 50.0  # cut inside a key name


def test_forced_layers_step_down_when_the_card_is_short(monkeypatch):
    p = OllamaProvider("http://ollama.test")
    monkeypatch.setattr(settings, "gpu_layers", {"m": [(33, 3900), (32, 2800)]})
    monkeypatch.setattr(p, "_fits", lambda m, need: (True, 4096))
    assert p.options("m", images=False, num_predict=None)["num_gpu"] == 33 and p.fallback is None
    monkeypatch.setattr(p, "_fits", lambda m, need: (need <= 3000, 3200))
    assert p.options("m", images=True, num_predict=None)["num_gpu"] == 32 and p.fallback["layers"] == 32
    monkeypatch.setattr(p, "_fits", lambda m, need: (False, 2100))
    assert "num_gpu" not in p.options("m", images=True, num_predict=None)
    assert p.fallback["need_mb"] == 3900 and p.fallback["free_mb"] == 2100 and p.fallback["layers"] is None


def test_layers_are_chosen_after_the_previous_model_is_unloaded(monkeypatch):
    """A model still loaded holds compute buffers that /api/ps does not report. Checked before the unload, they read as
    another app's VRAM and the forced layers step down for nothing (13 Nov: the photo 4B ran half on the CPU after the
    2B). The check runs after the unload, on a fresh nvidia-smi read."""
    state = {"loaded": [{"name": "other", "size_vram": 1701 * 2**20}]}
    sent = {}

    def fake_get(url, timeout=None):
        return _Resp({"models": state["loaded"]})

    def fake_post(url, json=None, timeout=None):  # noqa: A002
        if url.endswith("/api/show"):
            return _Resp({"capabilities": ["completion", "vision"]})
        if url.endswith("/api/generate"):  # keep_alive 0: unload
            state["loaded"] = [m for m in state["loaded"] if m["name"] != json["model"]]
            return _Resp({})
        sent.update(json)
        return _Resp({"message": {"content": "{}"}, "done_reason": "stop", "eval_count": 10, "eval_duration": 1e9,
                      "prompt_eval_count": 50})

    # the card: 2720 MiB used while "other" (1701 MiB of weights, the rest buffers) is loaded, 8 MiB once it is gone
    monkeypatch.setattr(ollama, "_nvidia_smi", lambda: {"used_mb": 2720 if state["loaded"] else 8, "total_mb": 4096,
                                                         "util_pct": 0})
    monkeypatch.setattr(ollama.httpx, "get", fake_get)
    monkeypatch.setattr(ollama.httpx, "post", fake_post)
    monkeypatch.setattr(ollama.time, "sleep", lambda s: None)
    monkeypatch.setattr(settings, "gpu_layers", {"vl": [(37, 3900), (33, 2700)]})
    p = OllamaProvider("http://ollama.test")
    assert p._fits("vl", 3900)[0] is False  # while "other" is loaded, its buffers look taken by another app
    p.chat_json(model="vl", system="s", prompt="x", schema={"type": "object"}, images=[b"img"], task="photo")
    assert state["loaded"] == [] and sent["options"]["num_gpu"] == 37 and p.fallback is None


def test_a_model_left_loaded_by_another_process_gets_its_planned_layers(monkeypatch):
    """A new process (the next eval, a restarted server) holds no placement for a model another process left loaded:
    that model's own buffers read as taken (14 Nov: the figure eval ran the 4B at 33 layers after the photo eval). When
    the planned step does not fit, the model is unloaded and the card checked again; when it fits, nothing reloads."""
    state = {"loaded": [{"name": "vl", "size_vram": 3300 * 2**20}], "unloaded": []}
    sent = {}

    def fake_get(url, timeout=None):
        return _Resp({"models": state["loaded"]})

    def fake_post(url, json=None, timeout=None):  # noqa: A002
        if url.endswith("/api/show"):
            return _Resp({"capabilities": ["completion", "vision"]})
        if url.endswith("/api/generate"):
            state["unloaded"].append(json["model"])
            state["loaded"] = [m for m in state["loaded"] if m["name"] != json["model"]]
            return _Resp({})
        sent.update(json)
        return _Resp({"message": {"content": "{}"}, "done_reason": "stop", "eval_count": 10, "eval_duration": 1e9,
                      "prompt_eval_count": 50})

    used = {"vl": 3900, "small": 2900}  # nvidia-smi with the model loaded: weights plus buffers /api/ps does not report
    monkeypatch.setattr(ollama, "_nvidia_smi", lambda: {"used_mb": sum(used[m["name"]] for m in state["loaded"]) or 8,
                                                         "total_mb": 4096, "util_pct": 0})
    monkeypatch.setattr(ollama.httpx, "get", fake_get)
    monkeypatch.setattr(ollama.httpx, "post", fake_post)
    monkeypatch.setattr(ollama.time, "sleep", lambda s: None)
    monkeypatch.setattr(settings, "gpu_layers", {"vl": [(37, 3900), (33, 2700)], "small": [(32, 2800)]})
    p = OllamaProvider("http://ollama.test")
    p.chat_json(model="vl", system="s", prompt="x", schema={"type": "object"}, images=[b"img"], task="photo")
    assert state["unloaded"] == ["vl"] and sent["options"]["num_gpu"] == 37 and p.fallback is None
    state.update(loaded=[{"name": "small", "size_vram": 2500 * 2**20}], unloaded=[])
    p.chat_json(model="small", system="s", prompt="x", schema={"type": "object"}, task="extract")
    assert state["unloaded"] == [] and sent["options"]["num_gpu"] == 32  # fits as it is: no reload


# ---------------------------------------------------------------- routing and grouping
def _filler(n: int, words: int = 160) -> list[str]:
    return [f"Clause {n}.{i} " + "lorem ipsum dolor sit amet " * (words // 5 // 8) for i in range(8)]


def test_text_groups_are_capped_by_characters_and_scans_by_two():
    d = doc(*[page(i, _filler(i)) for i in range(1, 11)], page(11, ["scan line"], "ocr"), page(12, ["scan"], "ocr"),
            page(13, ["scan 3"], "ocr"))
    calls = route.plan_calls(d, "estimate", [p.number for p in d.pages])
    text = [c for c in calls if not c.images]
    imgs = [c for c in calls if c.images]
    assert max(len(c.pages) for c in text) > 2  # the old code capped text-only groups at 2 pages
    for c in text:
        assert sum(route._chars(p) for p in d.pages if p.number in c.pages) <= route.MAX_GROUP_CHARS or len(c.pages) == 1
    assert [c.pages for c in imgs] == [[11, 12], [13]]
    assert calls.index(imgs[0]) > calls.index(text[-1])  # text calls run first
    assert all(c.num_predict >= 384 for c in calls)


def _policy() -> DocContent:
    pages = [page(1, ["Great Lakes Mutual Insurance Co.", "Dear policyholder, enclosed is your policy."] + ["text"] * 8),
             page(2, ["Table of contents"] + ["Section"] * 9),
             page(3, ["COMMERCIAL PROPERTY DECLARATIONS", "Policy Number: PN-456721", "Named Insured: Riverside Retail LLC",
                      "Policy Period: 01/01/2026 to 01/01/2027", "Deductible: $2,500 per occurrence", "Building limit: $3,500,000"])]
    for n in range(4, 15):
        lines = [f"FORM CP {n:02d} - GENERAL PROVISIONS", "The insurer will pay for direct physical loss."] + ["text"] * 6
        if n == 9:
            lines = ["WATER DAMAGE ENDORSEMENT WD-01", "For example, if your deductible is $5,000 and the loss is $8,000,",
                     "we pay $3,000. Water damage exclusions apply.", "Deductible: $5,000 applies to this endorsement"]
        if n == 12:
            lines = ["FUNGUS, WET ROT OR BACTERIA - LIMITED COVERAGE", "Mold sublimit $25,000 annual aggregate"]
        pages.append(page(n, lines))
    return doc(*pages)


def test_policy_routing_reads_declarations_and_clause_pages_only():
    d = _policy()
    sel = route.select_pages(d, "policy")
    assert {1, 2, 3, 9, 12} <= set(sel) and len(sel) < len(d.pages)
    assert route.home_pages(d, "policy")["deductible"] == 3  # declarations beat the endorsement
    other = doc(*[page(i, ["text"] * 5) for i in range(1, 20)])
    assert route.select_pages(other, "other") == [1, 2]


def test_home_page_settles_two_verified_values_else_conflict():
    d = _policy()
    raws = [{"deductible": {"value": "2500.00", "lines": ["p3:L5"], "confidence": "high"}},
            {"deductible": {"value": "5000.00", "lines": ["p9:L4"], "confidence": "high"}}]
    f = ex.ground(raws, d, "policy", pages=[p.number for p in d.pages])["fields"]["deductible"]
    assert f["value"] == "2500.00" and f["check"]["status"] == "verified" and not f["review"]
    assert f["check"]["alternatives"][0]["value"] == "5000.00"
    f = ex.ground(raws, d, "policy", home={}, pages=[p.number for p in d.pages])["fields"]["deductible"]
    assert f["check"]["status"] == "conflict" and f["review"] and len(f["check"]["alternatives"]) == 1


def _estimate() -> DocContent:
    rows = [f"A{i} | Drywall repair room {i} | {i}.00 | SF | $10.00 | ${i * 10}.00 | 10% | $1.00 | $9.00" for i in range(1, 6)]
    return doc(page(1, ["ESTIMATE EST-4471 Version: 2", "Prepared by Lakeview Builders"] + rows +
                    ["Total RCV $150.00", "Less depreciation (recoverable) ($15.00)", "ACV $135.00"]))


def test_text_layer_table_is_not_requested_from_the_model(monkeypatch):
    seen = []

    def fake(self, *, model, system, prompt, schema, images=None, **kw):
        seen.append(schema)
        return {n: {"value": "", "lines": [], "confidence": "high"} for n in schema["properties"]}, {"model": model, "latency_s": 0.1}

    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", fake)
    r = ex.extract(_estimate(), "estimate", "m", refine=False)
    assert seen and all("line_items" not in s["properties"] for s in seen)
    assert r["table_method"] == "layout" and len(r["tables"]["line_items"]) == 5


def test_cut_off_answer_is_split_never_resent(monkeypatch):
    d = doc(*[page(i, [f"Invoice number INV-{i}", "Vendor Acme"] + ["x"] * 4) for i in range(1, 5)])
    asked = []

    def fake(self, *, model, system, prompt, schema, images=None, **kw):
        names = [k for k in schema["properties"]]
        pages = sorted({int(x.split(":")[0][1:]) for x in __import__("re").findall(r"\[(p\d+:L\d+)\]", prompt)})
        asked.append((tuple(pages), tuple(names)))
        if len(asked) == 1:  # the first answer is cut off after one field
            return {"invoice_number": {"value": "INV-1", "lines": ["p1:L1"], "confidence": "high"}}, \
                {"model": model, "latency_s": 1, "salvaged": ["vendor"]}
        return {n: {"value": "", "lines": [], "confidence": "high"} for n in names}, {"model": model, "latency_s": 1}

    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", fake)
    calls = [route.Call(pages=[1, 2, 3, 4], images=False, fields=["invoice_number", "vendor"], table=False, num_predict=400)]
    raws, metas = ex.run_calls(d, "invoice", calls, text_model="m", vision_model="m")
    assert len(asked) == len(set(asked)) == 3  # never the same request twice
    assert asked[1] == ((1, 2), ("vendor",)) and asked[2] == ((3, 4), ("vendor",))
    assert metas[0]["split_into"] == 2


# ---------------------------------------------------------------- grounding: signs and ids
def _lm(*texts: str):
    lines = [Line(f"p1:L{i}", 1, t, (0, 0, 1, 0.1)) for i, t in enumerate(texts, 1)]
    return {l.id: l for l in lines}, lines


def test_deductions_are_magnitudes_and_other_money_keeps_its_sign():
    lm, ordered = _lm("Total RCV $182,400.00", "Less depreciation (recoverable) ($15,270.00)")
    d = ex._check_field("depreciation", {"value": "-15270.00", "lines": ["p1:L2"], "confidence": "high"}, None, lm, ordered)
    assert d["value"] == "15270.00" and d["raw_value"] == "-15270.00" and d["check"]["status"] == "verified"
    d = ex._check_field("depreciation", {"value": "15270.00", "lines": ["p1:L2"]}, None, lm, ordered)
    assert d["value"] == "15270.00" and d["check"]["status"] == "verified"
    r = ex._check_field("rcv", {"value": "-182400.00", "lines": ["p1:L1"]}, None, lm, ordered)
    assert r["check"]["status"] == "unverified" and r["review"]  # a sign the page does not print
    assert g.signed_numbers_in("PN-456721 on 2026-03-05: ($1,200.00) and -$50.00") == [456721, 2026, 3, 5, -1200, -50]


def test_identifier_must_be_a_whole_printed_token():
    lm, ordered = _lm("Payment reference: PAY-77105", "Amount paid: $10,000.00")
    p = ex._check_field("payment_ref", {"value": "77105", "lines": ["p1:L1"]}, None, lm, ordered)
    assert p["check"]["status"] == "partial" and p["review"] and p["check"]["refs"]
    w = ex._check_field("payment_ref", {"value": "PAY-77105", "lines": ["p1:L1"]}, None, lm, ordered)
    assert w["check"]["status"] == "verified"
    lm2, ordered2 = _lm("Policy No. PN 456721")
    assert ex._check_field("policy_number", {"value": "PN-456721", "lines": ["p1:L1"]}, None, lm2, ordered2)["check"]["status"] == "verified"


def test_stats_count_cited_apart_from_verified():
    res = {"fields": {"a": {"value": "x", "check": {"status": "verified"}, "review": False},
                      "b": {"value": "y", "check": {"status": "cited"}, "review": False}}, "tables": {}}
    s = ex._stats(res)
    assert s["verified"] == 1 and s["cited"] == 1


# ---------------------------------------------------------------- classification
def _fake_cls(answer: str, conf: str = "high", log: list | None = None):
    def fake(self, *, model, system, prompt, schema, images=None, **kw):
        if log is not None:
            log.append({"model": model, "images": images})
        return {"doc_type": answer, "confidence": conf, "title": "t", "reason": "r"}, {"model": model, "latency_s": 0.1}
    return fake


def test_classification_is_text_only_for_digital_pages(monkeypatch):
    log = []
    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", _fake_cls("invoice", log=log))
    d = doc(page(1, ["INVOICE INV-C-2210", "Bill to: Riverside Retail", "Amount due $1,500.00", "a", "b", "c"]))
    r = cls.classify(d)
    assert log[0]["images"] is None and log[0]["model"] == settings.model_text
    assert r["doc_type"] == "invoice" and r["keyword_prior"] == "invoice" and r["confidence"] >= 0.95


def test_long_document_priors_and_review(monkeypatch):
    plain = doc(*[page(i, ["Lorem ipsum"] * 8) for i in range(1, 9)])
    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", _fake_cls("invoice"))
    r = cls.classify(plain)
    assert r["keyword_prior"] is None and r["confidence"] <= 0.75 and r["review"]
    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", _fake_cls("other"))
    assert cls.classify(plain)["review"]  # a long document typed "other" always gets a person's look
    pol = doc(page(1, ["Dear customer, thank you for choosing us"] + ["x"] * 7),
              *[page(i, ["SECTION I - PROPERTY", "This policy covers the named insured during the policy period."] + ["x"] * 6)
                for i in range(2, 9)])
    assert cls.keyword_prior(pol) == "policy"  # one type's wording on >= 60% of the pages


# ---------------------------------------------------------------- jobs
def test_gpu_lane_keeps_the_loaded_setup_within_two_priority_steps():
    def job(i, prio, model, setup):
        return Job(id=i, kind="extract", lane="gpu", claim_id="C", model=model, priority=prio, payload={"setup": setup})

    queue = [job(1, 2, "vl", "vision"), job(2, 3, "txt", "text"), job(3, 6, "txt", "text")]
    assert jobsmod.pick(queue, "gpu", ("txt", "text")).id == 2  # one step behind: no reload
    queue = [job(1, 2, "vl", "vision"), job(3, 6, "txt", "text")]
    assert jobsmod.pick(queue, "gpu", ("txt", "text")).id == 1  # too far behind: the urgent job wins
    assert jobsmod.priority_for("fnol") < jobsmod.priority_for("policy") < jobsmod.priority_for("estimate") \
        < jobsmod.priority_for("correspondence") < jobsmod.priority_for("other")


def test_page_images_are_read_only_when_used():
    reads = []
    p = Page(1, 10, 10, None, "text", [], loader=lambda: reads.append(1) or b"png")
    d = DocContent("pdf", [p])
    assert d.text() == "" and not reads
    assert p.image == b"png" and p.image == b"png" and reads == [1]


@pytest.mark.parametrize("spec,expected", [("qwen3.5:4b=33:3900/32:2800,x=37:3200",
                                            {"qwen3.5:4b": [(33, 3900), (32, 2800)], "x": [(37, 3200)]}),
                                           ("", {}), ("bad", {})])
def test_gpu_layers_setting(spec, expected):
    from app.config import _layers

    assert _layers(spec) == expected
