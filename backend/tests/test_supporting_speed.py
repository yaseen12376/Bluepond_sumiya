"""Supporting Reports & Invoices on a big claim (2 Dec 2026): on CLM-90009 /supporting took 6 s and /financials 8 s.
The charges are now matched through an index of the estimate lines read once (rules/financial.py Lines), the meaning
matrix is stacked once per action (semantic.Pool), /supporting no longer runs the invoice checks it never showed,
settlement.compute reads only the current estimate, and /financials is sent without FastAPI's second encoding pass
(api/common.py JSONBody). Each must give exactly what the code gave before: these tests hold the new paths to the old
ones, copied below as they were in the last commit (d1c7aba)."""
from __future__ import annotations

import random
import re
from datetime import date, datetime
from decimal import Decimal as D

import numpy as np
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from app.api.common import JSONBody
from app.db import SessionLocal
from app.models import Claim
from app.services import settlement as stl
from app.services.rules import estimate as est
from app.services.rules import financial as fin
from app.services.rules import semantic
from app.vision import grounding as g
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_build2 import _doc, _field, _row
from tests.test_build3 import _line, build_claim


# ---------------------------------------------------------------- the code as it was (d1c7aba)
def old_best_match(l, lines):
    lw, la = est.words(l["description"]), est.action(l["description"])
    best, score = None, 0.0
    for e in lines:
        ew = est.words(e["description"])
        s = est.overlap(lw, ew)
        if not (lw & ew) or (la and est.action(e["description"]) and la != est.action(e["description"])):
            continue
        if l["unit"] and e["unit"] and l["unit"] == e["unit"]:
            s += 0.05
        if s > score:
            best, score = e, s
    return (best, score) if score >= fin.MATCH_MIN else (None, score)


def old_lexical(l, lines):
    codes = {g.norm(e["code"]): e for e in lines if e["code"]}
    m = fin.CODE_AT_START.match(l["description"] or "")
    for c in (l.get("code"), m.group(1) if m else None):
        if c and re.search(r"[A-Za-z]", c) and g.norm(c) in codes:
            return codes[g.norm(c)], 1.0, "code"
    nd = g.norm(l["description"] or "")
    same = [e for e in lines if nd and g.norm(e["description"] or "") == nd and fin._compatible(l, e)]
    if same:
        return next((e for e in same if l["unit"] and e["unit"] == l["unit"]), same[0]), 1.0, "description"
    e, score = old_best_match(l, lines)
    return (e, score, "words") if e is not None else (None, score, None)


def old_vectors_best(vectors, text, candidates):
    v = vectors.vec.get(semantic.clean(text))
    if v is None:
        return None
    idx = [i for i, c in enumerate(candidates) if semantic.clean(c) in vectors.vec]
    if not idx:
        return None
    m = np.stack([vectors.vec[semantic.clean(candidates[i])] for i in idx])
    s = m @ v
    j = int(np.argmax(s))
    return idx[j], float(s[j])


def old_meaning(l, lines, vectors):
    if not vectors or not vectors.has(l["description"]):
        return None, None
    ok = [e for e in lines if e["description"] and fin._compatible(l, e)]
    best = old_vectors_best(vectors, l["description"], [e["description"] for e in ok])
    if best and best[1] >= semantic.THRESHOLD:
        return ok[best[0]], round(best[1], 3)
    return None, round(best[1], 3) if best else None


def old_closest(l, lines, n=fin.CLOSEST):
    lw = est.words(l["description"])
    scored = []
    for e in lines:
        s = est.overlap(lw, est.words(e["description"]))
        if s > 0:
            scored.append((s + (0.05 if l["unit"] and e["unit"] == l["unit"] else 0.0), e))
    scored.sort(key=lambda x: -x[0])
    return [{**fin.side_line(e), "score": round(min(s, 1.0), 2)} for s, e in scored[:n]]


def old_cites(text, ident):
    n = g.norm(ident or "")
    return bool(re.search(r"[a-z]", n) and re.search(r"\d", n)) and f" {n} " in f" {g.norm(text or '')} "


# ---------------------------------------------------------------- an estimate with the awkward cases in it
def line(n, code, desc, unit="SF", qty="10", price="2.50"):
    q, p = D(qty), D(price)
    return {"output_id": f"OUT-{n}", "document_id": "DOC-E", "row": n, "code": code, "description": desc, "unit": unit,
            "qty": q, "unit_price": p, "total": q * p, "refs": []}


LINES = [
    line(1, "A1", "Water extraction from carpet"),
    line(2, "A2", "Remove wet drywall"),
    line(3, "A-3", "Install drywall - hung, taped, ready for texture"),
    line(4, None, "Dehumidifier - per 24 hour period", "EA"),
    line(5, None, "Dehumidifier - per 24 hour period", "DA"),  # the same text in another unit
    line(6, None, "Air mover - per 24 hour period", "EA"),
    line(7, None, "Remove baseboard", "LF"),
    line(8, None, "Install baseboard", "LF"),
    line(9, None, "Paint walls - two coats"),
    line(10, None, "Paint ceiling - two coats"),  # ties with line 9 on "paint two coats"
    line(11, "12", "Final cleaning"),  # a bare number for a code
    line(12, None, None, "EA"),  # no description
    line(13, None, "", "EA"),
    line(14, None, "Antimicrobial agent - apply"),
    line(15, None, "Tear out wet carpet pad"),
    line(16, None, "Replace carpet pad"),
    line(17, None, "Water extraction from carpet", "SY"),  # line 1's text again, no code
]


def charge(code, desc, unit):
    return {"code": code, "description": desc, "unit": unit}


CHARGES = [
    charge("A2", "Tear out drywall", "SF"),  # by its code cell
    charge(None, "A-3 - Hang drywall", "SF"),  # a lettered code opening the description
    charge(None, "(A1) Extract water", "SY"),
    charge("12", "Final clean", "SF"),  # a bare number is the invoice's own row: never a code
    charge(None, "Dehumidifier - per 24 hour period", "DA"),  # the same text: the line in the same unit
    charge(None, "Dehumidifier - per 24 hour period", "HR"),  # no unit matches: the first such line
    charge(None, "dehumidifier per 24-hour period", None),
    charge(None, "Install baseboard", "LF"),
    charge(None, "Remove baseboard and haul", "LF"),  # words, with the other action's line left out
    charge(None, "Paint two coats", "SF"),  # a tie: the first line keeps it
    charge(None, "Paint two coats", None),
    charge(None, "Gutter guard installation", "LF"),  # no word in common
    charge(None, "", "EA"),
    charge(None, None, None),
    charge(None, "Air mover per day", "EA"),
    charge(None, "Antimicrobial application", "SF"),
    charge(None, "Replace wet carpet pad", "SF"),
    charge(None, "Water extraction from carpet", "SY"),
]


def random_charges(n=300, seed=7):
    """Charges made of the estimate's own words, actions and units, so they hit ties, actions and partial overlaps."""
    rnd = random.Random(seed)
    vocab = sorted({w for e in LINES for w in re.findall(r"[A-Za-z]+", e["description"] or "")} | {"replace", "demo", "new", "haul"})
    units = ["SF", "EA", "LF", "DA", "SY", None]
    codes = [None, None, None, "A1", "a2", "12", "B7", "A-3"]
    return [charge(rnd.choice(codes), " ".join(rnd.sample(vocab, rnd.randint(1, 5))), rnd.choice(units)) for _ in range(n)]


def test_the_indexed_matchers_give_the_original_matches():
    ix = fin.Lines(LINES)  # one index for every charge, as build() uses it
    for l in CHARGES + random_charges():
        old = old_lexical(l, LINES)
        for got in (fin.lexical(l, ix), fin.lexical(l, LINES)):
            assert got[0] is old[0] and got[1:] == old[1:], l
        old_b = old_best_match(l, LINES)
        got_b = fin.best_match(l, ix)
        assert got_b[0] is old_b[0] and got_b[1] == old_b[1], l
        assert fin.closest(l, ix) == old_closest(l, LINES), l
        assert fin.closest(l, LINES, n=10) == old_closest(l, LINES, n=10), l


def _unit(text: str) -> np.ndarray:
    r = np.random.default_rng(sum(map(ord, text)) * 7919 + len(text)).normal(size=32)
    return (r / np.linalg.norm(r)).astype(np.float32)


def _vectors(close: dict[str, str], skip: set[str] = frozenset()) -> semantic.Vectors:
    """Vectors for every text but `skip`: its own random direction, or almost its partner's for a text in `close`."""
    v = semantic.Vectors(None, [])  # no model and no database: the vectors are set below
    texts = {e["description"] for e in LINES if e["description"]} | {c["description"] for c in CHARGES if c["description"]}
    for t in texts - set(skip):
        u = _unit(close[t]) + 0.15 * _unit(t) if t in close else _unit(t)
        v.vec[semantic.clean(t)] = (u / np.linalg.norm(u)).astype(np.float32)
    return v


def test_matching_by_meaning_gives_the_original_line_and_score():
    close = {"Gutter guard installation": "Install baseboard", "Antimicrobial application": "Antimicrobial agent - apply",
             "Air mover per day": "Air mover - per 24 hour period", "Final clean": "Final cleaning"}
    vec = _vectors(close, skip={"Paint ceiling - two coats"})  # a line without a vector is not a candidate
    other = _vectors({"Gutter guard installation": "Final cleaning"})
    ix = fin.Lines(LINES)
    hits = 0
    for vs in (vec, other, vec):  # another set of vectors on the same index is not answered from the first one's pool
        for l in CHARGES:
            old = old_meaning(l, LINES, vs)
            for got in (fin.meaning(l, ix, vs), fin.meaning(l, LINES, vs)):
                assert got[0] is old[0] and got[1] == old[1], l
            hits += old[0] is not None
    assert hits >= 4  # the close pairs clear the threshold: the matches compared are real ones
    assert fin.meaning(CHARGES[0], ix, None) == (None, None)
    assert fin.meaning(CHARGES[0], ix, semantic.Vectors(None, [])) == (None, None)  # no vectors at all


def test_the_pool_answers_as_vectors_best_did():
    vec = _vectors({})
    cands = [e["description"] or "" for e in LINES] + ["a text with no vector"]
    pool = vec.pool(cands)
    for t in [c["description"] for c in CHARGES if c["description"]] + ["unknown text"]:
        assert pool.best(t) == old_vectors_best(vec, t, cands) == vec.best(t, cands)
    assert vec.pool([]).best("Install baseboard") is None and vec.pool(["no vector"]).best("Install baseboard") is None


def test_a_damage_id_is_cited_as_before():
    cases = [("See DMG-03 and photo 4", "DMG-03"), ("dmg 03 wall", "DMG-03"), ("DMG-030", "DMG-03"), ("3 coats", "3"),
             ("Item A1 then", "a1"), ("A-1 wall", "A1"), (None, "DMG-03"), ("DMG-03", None), ("", ""), ("DMG 3", 3),
             ("x DMG-03", "DMG-03 "), ("Living room (DMG-12)", "dmg-12"), ("DMG-12", "DMG")]
    for text, ident in cases:
        assert est._cites(text, ident) == old_cites(text, ident), (text, ident)
    assert est._cites("See DMG-03 and photo 4", "DMG-03") and not est._cites("3 coats", "3")


def test_pending_invoices_are_every_invoice_without_estimate_lines():
    invs = [{"number": "P-1"}, {"number": None}]
    assert fin.pending_invoices(invs, []) == ["P-1", None]
    assert fin.pending_invoices(invs, [LINES[0]]) == []
    assert fin.pending_invoices([], []) == []


def test_json_body_sends_the_bytes_fastapi_sends():
    content = {"money": "1234.50", "d": D("12.30"), "n": D("5"), "day": date(2026, 12, 2), "at": datetime(2026, 12, 2, 3, 42, 7),
               "nested": [{"x": (1, 2), "ok": True, "none": None, "f": 0.1}], "text": "Café – 2 m² “quoted”", 1: "int key",
               "set": {"b"}, "empty": {}}
    assert JSONBody(content).body == JSONResponse(jsonable_encoder(content)).body
    assert JSONBody(content).headers["content-type"] == "application/json"


def test_the_screens_read_the_estimate_the_checks_run_on(client):  # noqa: F811
    build_claim(client, "CLM-SPD1")
    with SessionLocal() as db:
        c = db.get(Claim, "CLM-SPD1")
        built = est.build(db, c)["current"]
        cur = est.current_version(db, c)
        assert cur["document"].id == built["document"].id and cur["label"] == built["label"]
        assert [x["output_id"] for x in cur["lines"]] == [x["output_id"] for x in built["lines"]] and cur["lines"]
        # the settlement as it was worked out before (from est.build) and now (its own read, or the one passed in)
        assert stl.compute(db, c) == stl.compute(db, c, built) == stl.compute(db, c, fin.build(db, c)["estimate"])
        db.rollback()


def test_supporting_says_which_invoices_wait_without_running_the_invoice_checks(client, monkeypatch):  # noqa: F811
    login(client, "sam")
    cid = client.post("/api/claims", json={"id": "CLM-SPD2", "insured_name": "Invoice First Co", "loss_date": "2026-09-18",
                                           "loss_type": "water"}).json()["id"]
    with SessionLocal() as db:
        inv = _doc(db, cid, "invoice", "plumber_invoice.pdf")
        db.flush()
        for k, v, kind in [("invoice_number", "P-9", "text"), ("vendor", "Pipe Pros", "text"), ("total", "1200.00", "money")]:
            _field(db, inv, "supporting", k, v, kind)
        _row(db, inv, "supporting", "line_items", 1, {"description": "Replace supply fitting", "qty": "1", "unit": "EA",
                                                       "unit_price": "1200.00", "total": "1200.00"})
        db.commit()
    assert client.get(f"/api/claims/{cid}/financials").json()["pending_reconciliation"] is True

    def no_checks(*a, **k):
        raise AssertionError("/supporting ran the invoice checks")

    monkeypatch.setattr(fin, "build", no_checks)
    assert client.get(f"/api/claims/{cid}/supporting").json()["pending_reconciliation"] == ["P-9"]
    with SessionLocal() as db:  # an estimate with a line: nothing waits any more
        e = _doc(db, cid, "estimate", "estimate_v1.pdf")
        db.flush()
        _field(db, e, "estimate", "version", "1", "number")
        _line(db, e, "estimate", 1, {"code": "P1", "description": "Replace supply fitting", "qty": "1", "unit": "EA",
                                     "unit_price": "1100.00", "total": "1100.00"})
        db.commit()
    assert client.get(f"/api/claims/{cid}/supporting").json()["pending_reconciliation"] == []
    monkeypatch.undo()
    assert client.get(f"/api/claims/{cid}/financials").json()["pending_reconciliation"] is False
