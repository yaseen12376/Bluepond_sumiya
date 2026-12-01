"""Fewer false findings (B4): duplicates are looked for within a room or section, a line is out of scope only when its
damage id, description, words and meaning all fail to match, and the charges of one invoice that are not in the
estimate are one finding. The embedding model is never loaded: conftest sets SCOPE_EMBED=off, and the tests that match
by meaning fake the model call (a vector per text) and the safety check."""
from __future__ import annotations

import hashlib
from decimal import Decimal as D
from types import SimpleNamespace

import httpx
import numpy as np
import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.models import AIOutput, Embedding, Finding
from app.services.rules import estimate as est
from app.services.rules import financial as fin
from app.services.rules import finding_id, run_all, semantic
from app.vision.providers import ollama
from seed import claim_data as CD
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_build3 import build_claim

HDR = "Description | Qty | Unit | Unit price | Total"


@pytest.fixture(autouse=True, scope="module")
def _demo_claims():
    """CLM-RP1 is built from the demo's ground truth (build_claim), so the made-up demo price list checks it as it
    checks the seeded demo claim (settings.demo_claims; on any other claim only public records check a price)."""
    from app.config import settings

    old = settings.demo_claims
    settings.demo_claims = old | {"CLM-RP1"}
    yield
    settings.demo_claims = old


def _l(row, code, desc, unit="SF", qty="10", price="2.00", room=None, ids=None):
    qn, p = D(qty), D(price)
    return {"output_id": None, "document_id": "DOC-E", "row": row, "refs": [{"page": 1, "lines": ids or []}], "code": code,
            "description": desc, "unit": unit, "room": room, "qty": qn, "unit_price": p, "total": qn * p, "dep_pct": None,
            "depreciation": None, "acv": qn * p, "arith_ok": True, "method": "layout", "needs_review": False,
            "review_status": "unreviewed"}


def _dups(lines, **kw):
    fl, _, _ = est.flags({"lines": lines}, [], {}, None, **kw)
    return [(f["code"], f["other"]["code"], f["rule"]) for f in fl if f["category"] == "duplicate"]


# ---------------------------------------------------------------- duplicates within a room or section
def test_duplicates_are_looked_for_within_a_room():
    lines = [_l(1, "1", "Remove baseboard - 3 1/4 inch", room="Kitchen"), _l(2, "2", "Remove baseboard - 3 1/4 inch", room="Bedroom 1"),
             _l(3, "3", "Remove baseboard - 3 1/4 inch", room="kitchen"), _l(4, "4", "Remove baseboard - 3 1/4 inch")]
    groups, basis = est.grouping(None, {"lines": lines})
    assert basis == "room" and groups == {1: "kitchen", 2: "bedroom 1", 3: "kitchen"}
    d = _dups(lines, groups=groups, basis=basis)
    # 3 repeats 1 in the kitchen; 2 is in another room; 4 has no room, so it is compared with every line
    assert [(a, b) for a, b, _ in d] == [("3", "1"), ("4", "1")]
    # bills-v1 (1 Dec 2026): the rule says what matched, the same work on the same item, not "near-duplicate" words
    assert d[0][2] == "The same work on the same item, in the same room" and d[1][2] == "The same work on the same item"


def test_lines_on_different_building_parts_are_not_duplicates():
    lines = [_l(1, "1", "Seal and paint walls - two coats", room="Kitchen"),
             _l(2, "2", "Seal and paint ceiling - two coats", room="Kitchen"),  # same work on another part
             _l(3, "3", "Seal and paint walls - two coats", room="Kitchen"),  # the walls again
             _l(4, "4", "Paint walls and ceiling - two coats", room="Kitchen"),  # covers the walls of line 1 as well
             _l(5, "5", "Remove shelving - closet", room="Kitchen"), _l(6, "6", "Remove shelves - closet", room="Kitchen")]
    groups, basis = est.grouping(None, {"lines": lines})
    assert [(a, b) for a, b, _ in _dups(lines, groups=groups, basis=basis)] == [("3", "1"), ("4", "1"), ("6", "5")]
    assert est.parts("Walls, ceilings and vanities") == {"wall", "ceiling", "vanity"}
    assert not est.parts("Dumpster / debris removal") and not est.parts("Debris removal - haul-off (lump sum)")


def test_without_rooms_or_sections_every_line_is_compared_as_before():
    v2 = [_l(n, x.code, x.description, x.unit, str(x.qty), str(x.unit_price)) for n, x in enumerate(CD.ESTIMATES["v2"]["lines"], 1)]
    assert est.grouping(None, {"lines": v2}) == ({}, None)
    assert _dups(v2) == [("F4", "F1", "The same work on the same item")]  # the planted duplicate: debris hauled twice
    lines = [_l(1, "1", "Remove baseboard"), _l(2, "2", "Remove baseboard"), _l(3, "3", "Remove baseboard")]
    assert [(a, b) for a, b, _ in _dups(lines)] == [("2", "1"), ("3", "1")]


def _page(n, texts):
    return [{"id": f"p{n}:L{k}", "page": n, "text": t, "bbox": [0.1, 0.02 * k, 0.9, 0.02 * k + 0.015]} for k, t in enumerate(texts)]


def _rows(pages, descs):
    """Rows for the page lines that read as line items ("<desc> | 10 | SF ..."), in order."""
    out = []
    for n in sorted(pages):
        for ln in pages[n]:
            if " | 10 | SF" in ln["text"]:
                out.append(_l(len(out) + 1, str(len(out) + 1), descs[len(out)], ids=[ln["id"]]))
    return out


def test_sections_come_from_headers_printed_again_and_capital_headings():
    item = "{} | 10 | SF | 2.00 | 20.00"
    pages = {
        1: _page(1, ["Acme Restoration estimate", "Claim 123", HDR] + [item.format(f"r{i}") for i in range(6)]
                 + ["Bedroom", "Height: 8 ft", HDR] + [item.format(f"r{i}") for i in range(6, 10)] + ["ACME RESTORATION INC"]),
        2: _page(2, ["Acme Restoration estimate", HDR] + [item.format(f"r{i}") for i in range(10, 13)]
                 + ["C | FLOORING"] + [item.format(f"r{i}") for i in range(13, 16)] + ["ACME RESTORATION INC"]),
        3: _page(3, ["Acme Restoration estimate", HDR] + [item.format(f"r{i}") for i in range(16, 19)] + ["ACME RESTORATION INC"]),
    }
    fill = iter(["Paint ceiling flat", "Install door casing", "Replace outlet cover", "Clean window glass",
                 "Detach smoke detector", "Seal grout lines", "Mask cabinets carefully", "Hang wallpaper border",
                 "Caulk bathtub edge", "Sand hardwood boards", "Prime metal railing", "Adjust closet shelf",
                 "Tape drywall seams", "Mount towel bar", "Patch stucco crack"])
    same = "Remove baseboard - 3 1/4 inch"
    descs = [same] + [next(fill) for _ in range(5)] + [same] + [next(fill) for _ in range(5)] + [same, same] \
        + [next(fill) for _ in range(5)]
    lines = _rows(pages, descs)
    assert len(lines) == 19
    sec = est.sections(pages, lines)
    # page 1: the header under "Bedroom" starts a section (the first header only opens the table); page 2 opens with
    # the header again (the table carries on); "C | FLOORING" starts one; the footer repeated in capitals is not one
    assert [sec[l["row"]] for l in lines] == [0] * 6 + [1] * 7 + [2] * 6
    no_caps = est.sections(pages, lines, headings=False)
    assert [no_caps[l["row"]] for l in lines] == [0] * 6 + [1] * 13
    # rows 1, 7, 13 and 14 say the same thing: 13 repeats 7 in the Bedroom section; 7 and 14 each open a section
    d = _dups(lines, groups=sec, basis="section")
    assert [(a, b) for a, b, _ in d] == [("13", "7")] and d[0][2].endswith("in the same section of the estimate")
    assert [(a, b) for a, b, _ in _dups(lines)] == [("7", "1"), ("13", "1"), ("14", "1")]  # before B4
    # a split finer than SECTION_MIN_MEDIAN rows per section is noise: not used
    choppy = {1: _page(1, [HDR] + [t for i in range(8) for t in (item.format(f"r{i}"), "SEE NOTE BELOW")])}
    assert est.sections(choppy, _rows(choppy, [f"Item {i} work" for i in range(8)])) == {}
    # rows without line ids cannot be placed: no sections
    assert est.sections(pages, [{**l, "refs": [{"page": 1}]} for l in lines]) == {}


def test_a_room_printed_again_further_on_is_its_own_group():
    """Rows with a room cell on printed pages that split into sections are grouped by both: a room name printed again in
    a later section (a supplement or a second copy in the same file) is not compared with the first one."""
    item = "{} | 10 | SF | 2.00 | 20.00"
    pages = {
        1: _page(1, ["Acme Restoration estimate", "Claim 123", HDR] + [item.format(f"r{i}") for i in range(4)]
                 + ["Bedroom", "Height: 8 ft", HDR] + [item.format(f"r{i}") for i in range(4, 8)]),
        2: _page(2, ["Acme Restoration estimate", HDR, "SUPPLEMENT 1"] + [item.format(f"r{i}") for i in range(8, 12)]),
    }
    same = "Remove baseboard - 3 1/4 inch"
    descs = [same, "Paint ceiling flat", "Install door casing", "Replace outlet cover", "Clean window glass",
             "Detach smoke detector", "Seal grout lines", "Mask cabinets carefully", same, same, "Hang wallpaper border",
             "Caulk bathtub edge"]
    lines = _rows(pages, descs)
    for l, room in zip(lines, ["Kitchen"] * 4 + ["Bedroom"] * 4 + ["Kitchen"] * 4, strict=True):
        l["room"] = room
    groups, basis = est.grouping(None, {"lines": lines}, pages=pages)
    assert basis == "room"
    assert [groups[l["row"]] for l in lines] == [("kitchen", 0)] * 4 + [("bedroom", 1)] * 4 + [("kitchen", 2)] * 4
    d = _dups(lines, groups=groups, basis=basis)
    # 10 repeats 9 in the supplement's kitchen; 9 is the same work as 1, but printed in another section
    assert [(a, b) for a, b, _ in d] == [("10", "9")] and d[0][2].endswith("in the same room")
    # by the room name alone the supplement's lines repeat the first kitchen's (the 19 Nov replay's 222 flags)
    rooms, _ = est.grouping(None, {"lines": lines})
    assert [(a, b) for a, b, _ in _dups(lines, groups=rooms, basis="room")] == [("9", "1"), ("10", "1")]


def _ver(label, version, field):
    return {"label": label, "version": version, "fields": {"version": field} if field else {},
            "document": SimpleNamespace(id=f"DOC-{label}", filename=f"{label}.pdf", page_from=1)}


def test_an_estimate_order_that_is_not_confirmed_goes_to_a_person():
    def field(value, status, **kw):
        return {"value": value, "corrected_value": None, "review_status": "unreviewed", "check": {"status": status},
                "calibrated": None, "refs": [], **kw}

    assert est.version_order([_ver("v1", 1, field("1", "verified")), _ver("v2", 2, field("2", "relocated"))]) is None
    assert est.version_order([_ver("v1", 1, field("1", "conflict", calibrated={"verified": True})),
                              _ver("v2", 2, field("2", "verified"))]) is None
    # not read, or read but not found on the page (the CLM-90009 replay and its first run)
    order = est.version_order([_ver("Estimate 1", None, field(None, "missing")), _ver("v2", 2, field("2", "conflict")),
                               _ver("Estimate 3", None, None)])
    assert [v["label"] for v in order["unsure"]] == ["Estimate 1", "v2", "Estimate 3"] and not order["same"]
    # a person's correction or acceptance settles a number
    assert est.version_order([_ver("v1", 1, field("1", "missing", corrected_value="1")),
                              _ver("v2", 2, field("2", "conflict", review_status="accepted"))]) is None
    # two estimates with the same number cannot be ordered by it
    order = est.version_order([_ver("v2", 2, field("2", "verified")), _ver("v2", 2, field("2", "verified"))])
    assert not order["unsure"] and len(order["same"]) == 1
    # one estimate: nothing to order
    assert est.version_order([_ver("Estimate 1", None, None)]) is None


def test_heading_and_header_shapes():
    assert est.heading("C | FLOORING") and est.heading("KITCHEN") and est.heading("BEDROOM 2")
    for t in ("Kitchen", "TOTALS: KITCHEN", "PAGE 2", "345.33 SF WALLS 1,234.56", "DESCRIPTION QTY UNIT PRICE TOTAL",
              "NOTE: SEE PHOTOS", "KITCHEN (CONTINUED)", "AB"):
        assert not est.heading(t), t
    assert est.colhdr(HDR) and est.colhdr("DESCRIPTION QTY REMOVE REPLACE TAX O&P TOTAL") and not est.colhdr("Total: 1,200.00")


# ---------------------------------------------------------------- out of scope only when nothing matches
def _item(i, comp, pre=False):
    return {"item_id": i, "subject": f"dmg:{i}", "values": {"component": comp}, "pre_existing": pre, "refs": []}


INVENTORY = [_item("DMG-01", "Drywall (lower 4 ft)"), _item("DMG-02", "Display shelving (gondolas)"), _item("7", "Roof shingles")]


def _scope(lines, vectors=None):
    fl, _, scope = est.flags({"lines": lines}, INVENTORY, {}, None, vectors=vectors)
    return {r["code"]: r for r in scope}, {f["code"]: f for f in fl if f["category"] == "out_of_scope"}


def test_scope_matches_by_damage_id_description_and_words():
    rows, oos = _scope([_l(1, "1", "Item per adjuster DMG-02, reset"), _l(2, "7", "Tarp the opening"),
                        _l(3, "3", "R&R sheetrock"), _l(4, "4", "Display shelving (gondolas) - reset and level"),
                        _l(5, "5", "Equipment relocation (move-out and reset)"), _l(6, "6", "Seal 7 openings")])
    assert {k: (r["status"], r["match"]) for k, r in rows.items()} == {
        "1": ("in_scope", "code"), "7": ("no_match", None), "3": ("in_scope", "words"), "4": ("in_scope", "description"),
        "5": ("no_match", None), "6": ("no_match", None)}
    # a bare number is never read as a damage id: line 7 and "Seal 7 openings" stay flagged
    assert set(oos) == {"7", "5", "6"}
    assert oos["5"]["rule"] == "Estimate line without a matching damage item (by damage id, description or words)"


def _fake_model(monkeypatch, close: dict[str, str], calls: list | None = None):
    """Matching by meaning on, with a fake model: every text gets its own random direction, except the texts in `close`
    (text -> partner), which get almost their partner's (cosine about 0.98)."""
    monkeypatch.setenv("SCOPE_EMBED", "on")
    monkeypatch.setattr(semantic, "unsafe", lambda: None)

    def base(t):
        r = np.random.default_rng(int(hashlib.sha1(t.encode()).hexdigest()[:8], 16)).normal(size=64)
        return r / np.linalg.norm(r)

    def embed(texts):
        if calls is not None:
            calls.append(len(texts))
        out = []
        for t in texts:
            v = base(close[t]) + 0.2 * base(t) if t in close else base(t)
            out.append((v / np.linalg.norm(v)).astype(np.float32))
        return out

    monkeypatch.setattr(semantic, "cpu_embed", embed)
    # the provider's embed() unloads every other model first: it must never be used here
    monkeypatch.setattr(ollama.OllamaProvider, "embed", lambda *a, **k: (_ for _ in ()).throw(AssertionError("provider embed")))
    monkeypatch.setattr(ollama.OllamaProvider, "ensure_only", lambda *a, **k: (_ for _ in ()).throw(AssertionError("ensure_only")))


def test_scope_by_meaning_after_words_fail_and_its_cache(monkeypatch):
    calls: list = []
    _fake_model(monkeypatch, {"Reset store fixtures": "Display shelving (gondolas)"}, calls)
    lines = [_l(1, "1", "Reset store fixtures"), _l(2, "2", "Equipment relocation (move-out and reset)"), _l(3, "3", "R&R sheetrock")]
    with SessionLocal() as db:
        vec = est.scope_vectors(db, lines, INVENTORY, compute=True)
        db.commit()
        # only the lines words cannot match, and the damage items, are embedded
        assert vec.wanted == 2 + len(INVENTORY) and vec.computed == vec.wanted and sum(calls) == vec.wanted
        rows, oos = _scope(lines, vec)
        assert rows["1"]["status"] == "in_scope" and rows["1"]["match"] == "meaning" and rows["1"]["similarity"] >= semantic.THRESHOLD
        assert "check the link" in rows["1"]["note"] and rows["1"]["items"][0]["item_id"] == "DMG-02"
        assert set(oos) == {"2"} and oos["2"]["rule"].endswith("description or words, or by meaning)")
        assert rows["3"]["match"] == "words" and rows["3"]["similarity"] is None
        # the screens read the cache only: same answer, no model call
        cached = est.scope_vectors(db, lines, INVENTORY, compute=False)
        assert sum(calls) == vec.wanted and cached.computed == 0 and _scope(lines, cached)[0]["1"]["match"] == "meaning"
        stored = db.scalars(select(Embedding)).all()
        assert len(stored) >= vec.wanted and all(e.dim == 64 and len(e.vector) == 64 * 4 for e in stored)
        assert not any("Reset" in e.key for e in stored)  # only a hash of the text is kept
    # SCOPE_EMBED=cached: vectors already stored are used, nothing new is computed
    monkeypatch.setenv("SCOPE_EMBED", "cached")
    with SessionLocal() as db:
        v = est.scope_vectors(db, lines + [_l(4, "4", "Brand new unmatched text")], INVENTORY, compute=True)
        assert v.computed == 0 and v.has("Reset store fixtures") and not v.has("Brand new unmatched text")
    monkeypatch.setenv("SCOPE_EMBED", "off")
    assert est.scope_vectors(None, lines, INVENTORY, compute=True) is None


def test_a_copy_without_the_embeddings_table_gets_it_inside_the_rule_run(tmp_path):
    """A database opened without init_db (counts on a copy): the table is made on the session's own connection. On a
    second connection it would wait on the rule run's open write until SQLite gave up ("database is locked")."""
    from sqlalchemy import create_engine, inspect, text
    from sqlalchemy.orm import Session as Sess

    eng = create_engine(f"sqlite:///{(tmp_path / 'copy.db').as_posix()}", connect_args={"timeout": 1})
    with eng.begin() as c:
        c.execute(text("CREATE TABLE findings_copy (x INTEGER)"))
    with Sess(eng) as db:
        db.execute(text("INSERT INTO findings_copy VALUES (1)"))  # the findings the rule run has written by then
        assert semantic.cached(db, {"R&R sheetrock"}) == {}
        db.commit()
    assert "embeddings" in inspect(eng).get_table_names()
    eng.dispose()


# ---------------------------------------------------------------- the model is called only when that is safe
def _ps(monkeypatch, models, free_mb=8000, taken=False):
    monkeypatch.setattr(semantic, "_lock_taken", lambda: taken)
    monkeypatch.setattr(semantic, "_free_ram_mb", lambda: free_mb)
    monkeypatch.setattr(httpx, "get", lambda url, **k: httpx.Response(200, json={"models": models}, request=httpx.Request("GET", url)))


def test_the_embedding_model_runs_only_on_the_cpu_and_only_when_safe(monkeypatch):
    gpu_model = {"name": "qwen3.5:4b", "model": "qwen3.5:4b", "size_vram": 2_700_000_000}
    _ps(monkeypatch, [gpu_model])
    assert semantic.unsafe() is None
    _ps(monkeypatch, [gpu_model], taken=True)
    assert "GPU lock" in semantic.unsafe()
    _ps(monkeypatch, [gpu_model], free_mb=900)
    assert "RAM" in semantic.unsafe()  # Ollama would unload the GPU model to make room
    _ps(monkeypatch, [gpu_model, {"name": "gemma4:12b", "model": "gemma4:12b", "size_vram": 0}])
    assert "2 other models" in semantic.unsafe()
    _ps(monkeypatch, [gpu_model, {"name": "bge-m3:latest", "model": "bge-m3:latest", "size_vram": 1_000_000}])
    assert "on the GPU" in semantic.unsafe()
    _ps(monkeypatch, [gpu_model, {"name": "bge-m3:latest", "model": "bge-m3:latest", "size_vram": 0}], free_mb=100)
    assert semantic.unsafe() is None  # already loaded on the CPU: nothing new is loaded

    def down(url, **k):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(httpx, "get", down)
    assert semantic.unsafe() == "Ollama is not running"
    sent = []

    def post(url, json=None, **k):
        sent.append(json)
        return httpx.Response(200, json={"embeddings": [[3.0, 4.0]] * len(json["input"])}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    v = semantic.cpu_embed(["a", "b"])
    assert sent[0]["options"] == {"num_gpu": 0} and sent[0]["model"] == semantic.model() and sent[0]["input"] == ["a", "b"]
    assert np.allclose(v[0], [0.6, 0.8])  # unit length
    monkeypatch.setattr(httpx, "post", lambda url, **k: (_ for _ in ()).throw(httpx.ConnectError("refused")))
    assert semantic.cpu_embed(["a"]) is None  # words and codes only, then


def test_lock_taken_means_another_process(monkeypatch):
    import os

    from app import gpu_lock

    monkeypatch.setattr(gpu_lock, "enabled", lambda: True)
    monkeypatch.setattr(gpu_lock, "read", lambda: {"pid": 1, "token": "other", "owner": "eval"})
    assert semantic._lock_taken()
    monkeypatch.setattr(gpu_lock, "read", lambda: {"pid": os.getpid(), "token": "x"})
    assert not semantic._lock_taken()
    monkeypatch.setattr(gpu_lock, "read", lambda: None)
    assert not semantic._lock_taken()


# ---------------------------------------------------------------- invoices: tiers, one finding per invoice
def test_invoice_charges_match_by_code_description_then_words():
    elines = [_l(1, "A1", "Water extraction - hard surface"), _l(2, "2", "Paint walls - 2 coats"),
              _l(3, "F2", "Final cleaning"), _l(4, "F5", "Final cleaning", unit="EA")]
    by = lambda d, **k: fin.lexical({**_l(9, None, d), **k}, elines)  # noqa: E731
    assert by("A1 - extraction")[0]["code"] == "A1" and by("A1 - extraction")[2] == "code"
    assert by("2 coats of paint on walls")[2] == "words"  # "2" is a row number, not a line code
    e, _, how = by("Final cleaning", unit="EA")
    assert how == "description" and e["code"] == "F5"  # the same unit breaks the tie
    assert by("Exterior signage replacement")[0] is None


def test_one_not_in_estimate_finding_per_invoice(client, monkeypatch):  # noqa: F811
    cid = "CLM-RP1"
    build_claim(client, cid)
    f = client.get(f"/api/claims/{cid}/financials").json()
    oos = [x for x in f["flags"] if x["category"] == "out_of_scope"]
    inv = next(d for d in f["invoices"] if d["number"] == "INV-C-2210")
    assert len(oos) == 1 and oos[0]["row"] is not None and oos[0]["finding"]["id"] == finding_id(
        cid, "FIN.out_of_scope", f"{inv['document_id']}:0:out_of_scope")
    assert oos[0]["finding"]["amount"] == "2000.00" and oos[0]["finding"]["data"]["lines"] == 1
    assert "One finding covers" not in oos[0]["detail"]
    # two more charges of INV-C-2210 no estimate line matches: still one finding, with the count and the sum
    renamed = {"Final cleaning": "Gutter guard installation", "Floor prep and leveling": "Rooftop unit service"}
    with SessionLocal() as db:
        for o in db.scalars(select(AIOutput).where(AIOutput.claim_id == cid, AIOutput.document_id == inv["document_id"],
                                                   AIOutput.output_type == "line_item")):
            d = o.content["cells"]["description"]
            if d in renamed:
                o.content = {**o.content, "cells": {**o.content["cells"], "description": renamed[d]}}
        run_all(db, cid)
        db.commit()
        fs = db.scalars(select(Finding).where(Finding.claim_id == cid, Finding.code == "FIN.out_of_scope",
                                              Finding.status == "open")).all()
        assert len(fs) == 1 and fs[0].data["lines"] == 3 and fs[0].amount == D("5960.00")  # 2,000 + 1,860 + 2,100
        assert fs[0].title == "INV-C-2210: 3 charges are not in the estimate" and "not a saving" in fs[0].detail
    f = client.get(f"/api/claims/{cid}/financials").json()
    oos = [x for x in f["flags"] if x["category"] == "out_of_scope"]
    assert len(oos) == 3 and len({x["finding"]["id"] for x in oos}) == 1 and all(x["row"] for x in oos)  # each line marked
    assert all("One finding covers the 3 such charges" in x["detail"] for x in oos)
    assert {c["category"]: c["potential"] for c in f["leakage"]["by_category"]}["out_of_scope"] == "5960.00"
    cards = {c["code"]: c for c in client.get(f"/api/claims/{cid}/insights").json()}
    assert cards["FIN.out_of_scope"]["count"] == 3 and cards["FIN.out_of_scope"]["amount"] == "5960.00"

    # by meaning: "Gutter guard installation" reads like "Final cleaning" to the (fake) model. The flag clears, and the
    # charge never feeds the quantity check (6,200 SF billed against 6,000 SF would be one if matched by words)
    _fake_model(monkeypatch, {"Gutter guard installation": "Final cleaning"})
    with SessionLocal() as db:
        run_all(db, cid)
        db.commit()
        fs = db.scalars(select(Finding).where(Finding.claim_id == cid, Finding.status == "open",
                                              Finding.code.in_(("FIN.out_of_scope", "FIN.quantity")))).all()
        oos_f = [x for x in fs if x.code == "FIN.out_of_scope"]
        assert len(oos_f) == 1 and oos_f[0].data["lines"] == 2 and oos_f[0].amount == D("4100.00")
        assert not any("F2" in (x.title or "") for x in fs if x.code == "FIN.quantity")
    monkeypatch.setattr(semantic, "cpu_embed", lambda texts: (_ for _ in ()).throw(AssertionError("a screen called the model")))
    f = client.get(f"/api/claims/{cid}/financials").json()
    r = next(x for x in f["reconciliation"] if x["line"]["description"] == "Gutter guard installation")
    assert r["status"] == "match" and r["how"] == "meaning" and r["estimate"]["code"] == "F2" and r["score"] >= semantic.THRESHOLD
    assert len([x for x in f["flags"] if x["category"] == "out_of_scope"]) == 2
    # the estimate checks are unchanged: the planted lines still flag
    e = client.get(f"/api/claims/{cid}/estimate").json()
    assert {(x["category"], x["code"]) for x in e["flags"]} == {("quantity", "B3"), ("price", "C2"), ("out_of_scope", "D4"),
                                                               ("duplicate", "F4")}
