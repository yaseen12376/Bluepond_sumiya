"""context-v1 (6 Dec 2026): the checks know what they compare. An invoice whose lines print quantities only is tied to
its backup's own printed grand total, never to amounts made from quantities (CLM-90010: $2,074.32 against $47,653.74);
the total's own row is not a charge, and a printed row the line filter set aside still counts for the page's sum; the
claim and policy numbers are never job ids; a picture of a page already in the file is found as a copy of that page.
"""
from __future__ import annotations

from decimal import Decimal as D
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from app.modules.payments import backup as bk
from app.modules.reading import pagecopy as pcm

DOC = SimpleNamespace(id="DOC-T")


def ln(page: int, i: int, text: str) -> dict:
    return {"id": f"p{page}:L{i}", "text": text}


def line(row: int, page: int, i: int, total, priced=True, desc="Item") -> dict:
    return {"row": row, "description": desc, "total": None if total is None else D(str(total)), "unit_price": None,
            "refs": [{"page": page, "lines": [f"p{page}:L{i}"]}], "priced": priced, "total_status": "verified"}


def test_amounts_are_signed_and_need_cents_or_commas():
    assert bk.amounts("Less NTE discount | (10,162.45)") == [D("-10162.45")]
    assert bk.amounts("Less Depreciation | -52,937.07") == [D("-52937.07")]
    assert bk.amounts("Grand Total | $47,653.74") == [D("47653.74")]
    assert bk.amounts("Qty 12 on 6/3/2026") == []


def test_headers_tell_quantity_only_from_priced():
    q = bk.head_cells("DESCRIPTION | QTY")
    p = bk.head_cells("DESCRIPTION | QTY | REMOVE | REPLACE | TAX | TOTAL")
    assert q and not bk.head_priced(q)
    assert p and bk.head_priced(p)
    assert bk.head_cells("1. Baseboard | 15.90 LF") is None


def _scope(grand: str) -> bk.Pages:
    """CLM-90010's shape: a one-line invoice, then a quantity-only repair scope whose last page prints its grand total."""
    return bk.Pages.from_lines(DOC, {
        1: [ln(1, 1, "Invoice 134281"), ln(1, 2, "Repairs per attached estimate | $47,653.74"), ln(1, 3, "Total Due | $47,653.74")],
        3: [ln(3, 1, "DESCRIPTION | QTY"), ln(3, 2, "1. Baseboard - 3 1/4\" | 15.90 LF"), ln(3, 3, "2. Paint baseboard | 15.90 LF")],
        4: [ln(4, 1, "3. Contents - move out then reset | 2.00 DA"), ln(4, 2, f"Grand Total | ${grand}")],
    })


def _unpriced(pages: bk.Pages) -> list[dict]:
    out = []
    for row, (pg, i) in enumerate([(3, 2), (3, 3), (4, 1)], 1):
        l = line(row, pg, i, None)
        l["priced"] = pages.priced(l["refs"])
        out.append(l)
    return out


def test_quantity_only_scope_ties_to_its_backup_grand_total():
    pages = _scope("47,653.74")
    lines = _unpriced(pages)
    assert all(l["priced"] is False for l in lines)  # read under a quantity-only header: no money
    r = bk.total_check(pages, D("47653.74"), lines, [{"page": 1, "lines": ["p1:L3"]}])
    assert r["ok"] is True and r["basis"] == "backup"
    assert r["backup"]["page"] == 4 and r["unpriced"] == 3
    assert r["label"] == "Grand total on its backup, page 4"


def test_quantity_only_scope_with_another_grand_total_is_a_mismatch():
    pages = _scope("47,000.00")
    r = bk.total_check(pages, D("47653.74"), _unpriced(pages), [{"page": 1, "lines": ["p1:L3"]}])
    assert r["ok"] is False and r["basis"] == "backup_differs"
    assert r["compared"] == D("47000.00")


def test_priced_lines_that_do_not_add_up_still_flag():
    pages = bk.Pages.from_lines(DOC, {1: [ln(1, 1, "DESCRIPTION | QTY | UNIT PRICE | TOTAL"), ln(1, 2, "Drywall | 10 | 10.00 | 100.00"),
                                          ln(1, 3, "Paint | 5 | 10.00 | 50.00"), ln(1, 4, "Invoice Total | $175.00")]})
    lines = [line(1, 1, 2, "100.00"), line(2, 1, 3, "50.00")]
    r = bk.total_check(pages, D("175.00"), lines, [{"page": 1, "lines": ["p1:L4"]}])
    assert r["ok"] is False and r["basis"] == "lines"


def _invoice_35081(total: str) -> tuple[bk.Pages, list[dict]]:
    """Invoice 35081's shape: room lines, an Overhead row the line filter set aside, and the TOTAL row read as a line."""
    pages = bk.Pages.from_lines(DOC, {
        1: [ln(1, 1, "Unit 602 Main Level | 100.00"), ln(1, 2, "Unit 502 Main Level | 50.00"), ln(1, 3, "Overhead | 25.00 | 25.00"),
            ln(1, 4, f"OWNER AGREES ... | TOTAL | ${total}")],
        2: [ln(2, 1, "Adjuster summary | 144,000.00")],
    })
    lines = [line(1, 1, 1, "100.00"), line(2, 1, 2, "50.00"), line(3, 1, 4, total), line(4, 2, 1, "144000.00")]
    return pages, lines


def test_total_row_is_not_a_charge_and_a_printed_row_set_aside_still_counts():
    pages, lines = _invoice_35081("175.00")
    r = bk.total_check(pages, D("175.00"), lines, [{"page": 1, "lines": ["p1:L4"]}])
    assert r["ok"] is True and r["basis"] == "lines_on_page_plus_printed"
    assert "Overhead" in r["label"] and r["compared"] == D("175.00")


def test_a_real_mismatch_is_not_explained_away_by_a_printed_row():
    pages, lines = _invoice_35081("675.00")  # the H1-mod shape: the total raised by $500
    r = bk.total_check(pages, D("675.00"), lines, [{"page": 1, "lines": ["p1:L4"]}])
    assert r["ok"] is not True


def test_claim_and_policy_numbers_are_not_job_ids():
    fields = {"reference": {"value": "CLM-78452 / Policy PN-456721"}}
    assert bk.job_ids(None, fields, skip={"CLM-78452", "PN-456721"}) == []
    assert bk.same_job([], ["EST20260312"], (0, 2))["verdict"] == "unknown"


def test_two_job_numbers_with_no_work_in_common_are_different_jobs():
    assert bk.same_job(["671281"], ["671198MIT"], (0, 63))["verdict"] == "different"
    assert bk.same_job(["671281"], [bk.norm_id("00671281")], (0, 63))["verdict"] == "same"  # ids come normalized
    assert bk.same_job(["671281"], ["671198MIT"], (40, 63))["verdict"] == "same_work"


def test_switches_are_off_by_default(monkeypatch):
    monkeypatch.delenv("INVOICE_CONTEXT", raising=False)
    monkeypatch.delenv("PAGE_COPY", raising=False)
    assert not bk.on() and not pcm.on()


# ---------------------------------------------------------------- page copies

def _page(lines: list[str], seed: int) -> np.ndarray:
    """A white letter page with a header rule and text rows."""
    rng = np.random.default_rng(seed)
    g = np.full((1650, 1275), 255, np.uint8)
    cv2.rectangle(g, (90, 90), (300, 160), 0, -1)
    cv2.line(g, (90, 200), (1185, 200), 0, 3)
    for i, t in enumerate(lines):
        y = 280 + i * 60
        cv2.putText(g, t, (100, y), cv2.FONT_HERSHEY_SIMPLEX, 1.1, 0, 2)
        cv2.putText(g, f"{rng.integers(1, 999)}.{rng.integers(10, 99)}", (1000, y), cv2.FONT_HERSHEY_SIMPLEX, 1.1, 0, 2)
    return g


@pytest.fixture
def pool(monkeypatch):
    words = ["Tear out baseboard", "Air mover per day", "Dehumidifier 70 ppd", "Water extraction carpet", "Drywall 2 ft cut",
             "Insulation bag", "Clean and treat", "Antimicrobial", "Contents move out", "Floor protection"]
    pages = {1: _page(words, 1), 2: _page(words[::-1], 2), 3: _page(words[3:] + words[:3], 3)}
    shots = {f"p{n}": pcm.shot(g) for n, g in pages.items()}
    monkeypatch.setattr(pcm, "page_shot", lambda path: shots.get(path))
    targets = [pcm.Target("DOC-PDF", "scope.pdf", n, f"p{n}") for n in pages]
    return pages, targets, words


def test_a_small_jpeg_picture_of_a_page_is_that_page(pool):
    pages, targets, _ = pool
    small = cv2.resize(pages[2], (280, 362), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 70])
    r = pcm.match(pcm.shot(cv2.imdecode(buf, cv2.IMREAD_GRAYSCALE)), targets)
    assert r["of"] == "DOC-PDF" and r["page"] == 2 and r["bad_tiles"] == 0


def test_a_look_alike_page_with_other_labels_is_not_linked(pool):
    _, targets, words = pool
    other = _page(["Paint walls 2 coats", "Mask and prep", "Prime drywall"] + words[3:], 1)  # page 1's layout, other words
    r = pcm.match(pcm.shot(other), targets)
    assert r["of"] is None


def test_a_photo_is_not_a_page(pool):
    _, targets, _ = pool
    rng = np.random.default_rng(5)
    photo = cv2.GaussianBlur(rng.integers(0, 255, (900, 1200), dtype=np.uint8), (0, 0), 6)
    assert pcm.match(pcm.shot(photo), targets)["of"] is None


def test_copies_a_page_needs_the_switch_and_no_dismissal(monkeypatch):
    from app.models import Document

    d = Document(id="DOC-P", claim_id="C", filename="18.png", sha256="x", size=1, kind="image", storage_path="x",
                 status="processed", meta={"page_copy": {"of": "DOC-PDF", "page": 18, "version": pcm.VERSION}})
    monkeypatch.setenv("PAGE_COPY", "off")
    assert not d.copies_a_page and d.active
    monkeypatch.setenv("PAGE_COPY", "on")
    assert d.copies_a_page and not d.active
    d.meta = {"page_copy": {**d.meta["page_copy"], "dismissed": {"by": "R", "reason": "a different page"}}}
    assert not d.copies_a_page and d.active


# ---------------------------------------------------------------- photo-log pairing (suggestions only)

def test_log_rows_are_cut_at_their_own_number():
    from app.modules.photos import photolog as pl

    merged = "Office ceiling tile - old dry ring stain (pre-existing) P-09 | Utility room - failed copper supply fitting"
    assert pl.entry_text(pl.own_part(merged, "P9")) == "Utility room - failed copper supply fitting"
    assert pl.entry_text(pl.own_part("Water pooled in the pit (Photo 3).", "P3")) == "Water pooled in the pit."
    assert pl.entry_text("P-01 | East wall, sales floor - wet drywall") == "East wall, sales floor - wet drywall"


def test_the_assignment_solver_finds_the_cheapest_one_to_one():
    import itertools
    import random

    from app.modules.photos import photolog as pl

    rng = random.Random(6)
    for _ in range(200):
        n, m = rng.randint(1, 4), rng.randint(4, 7)
        cost = [[rng.uniform(-5, 5) for _ in range(m)] for _ in range(n)]
        col, total = pl._min_assign(cost)
        best = min(sum(cost[r][c] for r, c in enumerate(p)) for p in itertools.permutations(range(m), n))
        assert len(set(col)) == n and abs(total - best) < 1e-9


def test_an_entry_goes_to_the_photo_that_fits_it_and_both_bars_must_hold():
    from app.modules.photos import photolog as pl

    picks = lambda answers, **kw: [s for s, _ in pl.assign(answers, **kw)]
    assert picks([{"A": 0.99, "B": 0.005, "none": 0.005}]) == ["A"]
    # a look-alike photo with no entry loses the entry to the photo it belongs to
    assert picks([{"A": 0.97, "none": 0.03}, {"A": 0.99, "none": 0.01}]) == [None, "A"]
    assert picks([{"A": 0.6, "B": 0.35, "none": 0.05}]) == [None]  # under P_MIN
    assert picks([{"none": 0.8, "A": 0.2}]) == [None]
    # two photos almost equally sure of one entry: the assignment's margin is too thin to suggest either
    assert picks([{"A": 0.98, "none": 0.02}, {"A": 0.981, "none": 0.019}]) == [None, None]
    # a pair a reviewer rejected is never suggested again
    assert picks([{"A": 0.99, "B": 0.005, "none": 0.005}], forbid={(0, "A")}) == [None]
    assert pl.assign([]) == [] and picks([{}]) == [None]


def test_the_app_decides_as_the_scored_eval_did_on_dev():
    """photolog.assign must give the decisions photo_pairing_v2 scored (V1-assign, fit frozen 6 Dec 12:15)."""
    import json

    from app.eval import photo_pairing as v1, photo_pairing_v2 as v2
    from app.modules.photos import photolog as pl

    path = v1.OUT / "pairing_dev_qwen3-vl_4b-instruct.json"
    if not path.exists():
        pytest.skip("the dev answers are not on this machine")
    rows = json.loads(path.read_text(encoding="utf-8"))["rows"]
    want = v1.decide(v2.assign_rows(rows), pl.P_MIN, pl.MARGIN)
    got: dict[int, str | None] = {}
    for log in dict.fromkeys(r["log"] for r in rows):
        idx = [i for i, r in enumerate(rows) if r["log"] == log]
        for i, (s, _) in zip(idx, pl.assign([rows[i]["p"] for i in idx])):
            got[i] = s
    assert [got[i] for i in range(len(rows))] == want
    s = v1.score(v2.assign_rows(rows), pl.P_MIN, pl.MARGIN)
    assert (s["suggestions"], s["right"]) == (58, 53)


def test_the_job_assigns_across_the_claim_and_keeps_reviewer_rejections(tmp_path, monkeypatch):
    """A new photo that fits entry A better takes it from an earlier photo (whose open suggestion is re-written, with
    no model call), and a photo whose pair with B a reviewer rejected is not given B again."""
    from datetime import datetime

    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import sessionmaker

    import app.db as appdb
    from app.models import AIOutput
    from app.modules.photos import photolog as pl

    eng = create_engine(f"sqlite:///{(tmp_path / 'pairing.db').as_posix()}")
    appdb.Base.metadata.create_all(eng)
    db = sessionmaker(eng, expire_on_commit=False)()
    cid = "CLM-PAIR"
    entries = [{"key": "P1", "text": "Stockroom ceiling", "document_id": "DOC-LOG", "page": 2, "lines": [3], "bbox": None},
               {"key": "P2", "text": "Sales floor", "document_id": "DOC-LOG", "page": 2, "lines": [4], "bbox": None}]
    photos = [SimpleNamespace(primary=SimpleNamespace(id=f"DOC-PH{i}", storage_path=f"PH{i}"), keys=[]) for i in range(3)]
    fp = pl.fingerprint(entries)

    def out(oid, doc, letter, p, status, at):
        db.add(AIOutput(id=oid, claim_id=cid, document_id=doc, output_type="suggestion",
                        key=pl.PREFIX + ({"A": "P1", "B": "P2"}.get(letter) or "-"), review_status=status,
                        content={"key": {"A": "P1", "B": "P2"}.get(letter), "letter": letter, "p": p, "entries_fp": fp},
                        model_metadata={"model": "m"}, created_at=datetime(2026, 12, 6, 9, at)))

    out("AIO-PH0", "DOC-PH0", "A", {"A": 0.99, "B": 0.005, "none": 0.005}, "unreviewed", 0)
    out("AIO-PH1-OLD", "DOC-PH1", "B", {"B": 0.99, "none": 0.01}, "rejected", 0)
    out("AIO-PH1", "DOC-PH1", None, {"B": 0.99, "none": 0.01}, "unreviewed", 1)
    db.commit()

    asked_photos = []

    class FakeProvider:
        def probe(self, *, model, prompt, options, images, task):
            asked_photos.append(images[0].decode())
            return {"answer": "A", "p": {"A": 0.999, "B": 0.0005, "none": 0.0005}}, {"model": model}

    monkeypatch.setenv("PHOTO_PAIRING", "on")
    monkeypatch.setattr(pl, "work", lambda _db, _cid: (entries, photos))
    monkeypatch.setattr("app.services.storage.abs_path", lambda p: SimpleNamespace(read_bytes=lambda: p.encode()))
    monkeypatch.setattr("app.vision.document.image_for_model", lambda data, side: (data, 1, 1))
    monkeypatch.setattr("app.vision.providers.ollama.OllamaProvider", FakeProvider)
    job = SimpleNamespace(claim_id=cid, message=None)
    pl.photo_log_job(db, job)
    db.commit()

    assert asked_photos == ["PH2"]  # only the new photo is asked; the others take part with their stored answers
    live = pl.asked(db, cid)
    assert live["DOC-PH2"].content["key"] == "P1" and live["DOC-PH2"].needs_review
    assert live["DOC-PH0"].content["key"] is None and live["DOC-PH0"].model_metadata["reassigned_from"] == "AIO-PH0"
    assert db.get(AIOutput, "AIO-PH0").review_status == "superseded"
    assert live["DOC-PH1"].id == "AIO-PH1"  # its rejected pair with B stays out: nothing re-written
    assert db.get(AIOutput, "AIO-PH1-OLD").review_status == "rejected"
    assert len(db.scalars(select(AIOutput)).all()) == 5
    assert "1 earlier answer(s) re-assigned" in job.message
    db.close()
    eng.dispose()


def test_the_question_lists_entries_by_letter_and_offers_none():
    from app.modules.photos import photolog as pl

    prompt, options = pl.pairing_question(["Stockroom ceiling - stained tiles", "Sales floor - cupped planks"])
    assert options == ["A", "B", "none"]
    assert "A. Stockroom ceiling - stained tiles" in prompt and "answer none" in prompt


def test_pairing_is_off_by_default(monkeypatch):
    from app.modules.photos import photolog as pl

    monkeypatch.delenv("PHOTO_PAIRING", raising=False)
    assert not pl.on()
