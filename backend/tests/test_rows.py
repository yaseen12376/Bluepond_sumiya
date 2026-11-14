"""Session A (A2/A3): table rows read by rules (vision/rows.py), what is left to the model, cut-off salvage, and
call checkpoints. Fixtures are built in code or by seed/generate_docs.py's table generators into a temp folder; no
model, GPU or real claim data is used (the model is a fake that records what it was sent)."""
from __future__ import annotations

import re
from decimal import Decimal

import pytest

from app.eval.__main__ import match_rows
from app.vision import document, route
from app.vision import rows as tablerows
from app.vision import tables as layout
from app.vision.document import DocContent, Line, Page
from app.vision.providers import ollama
from app.vision.tasks import extract as ex


@pytest.fixture(scope="module")
def tables(tmp_path_factory):
    """The table set's digital fixtures: Xactimate-style estimates in both column layouts and an invoice ledger."""
    from seed import generate_docs as gen

    out = tmp_path_factory.mktemp("tables")
    made = {"rcv": ("xact_rcv_estimate.pdf", lambda p: gen.xact_estimate(p, "rcv")),
            "rr": ("xact_rr_estimate.pdf", lambda p: gen.xact_estimate(p, "rr")),
            "ledger": ("ledger_invoice.pdf", gen.ledger_invoice)}
    return {k: (out / f, make(out / f)) for k, (f, make) in made.items()}


def _match(res_rows, gt):
    m = match_rows(res_rows, gt["line_items"])
    return m["matched"], m["gt_rows"], m["cells_ok"], m["cells"]


class Fake:
    """A stand-in model: records each call's prompt and schema, answers from `answer(n, prompt, schema)`."""

    def __init__(self, answer=None):
        self.calls: list[dict] = []
        self.answer = answer or (lambda n, prompt, schema: ({}, {}))

    def __call__(self, *, model, system, prompt, schema, images=None, num_predict=None, **kw):
        self.calls.append({"prompt": prompt, "schema": schema, "num_predict": num_predict})
        out, meta = self.answer(len(self.calls), prompt, schema)
        return out, {"model": model, "latency_s": 0.1, **meta}


def _use(monkeypatch, fake: Fake) -> None:
    """Answer every model call with `fake`. Patched on the class, as the other test files do: patching the shared
    provider instance leaves an instance attribute behind (monkeypatch restores the bound method onto the instance),
    which hides every later class-level fake, so later tests would call the real Ollama."""
    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", lambda _self, **kw: fake(**kw))


def _ids(prompt: str) -> set[str]:
    return set(re.findall(r"\[(p\d+:L\d+)\]", prompt))


# ---------------------------------------------------------------- the reader
@pytest.mark.parametrize("kind", ["rcv", "rr", "ledger"])
def test_rows_read_the_table_fixtures_exactly(tables, kind):
    path, gt = tables[kind]
    doc = document.load_pdf(path)
    r = tablerows.read(doc, gt["doc_type"])
    matched, n, ok, cells = _match(r.rows, gt)
    assert (matched, ok) == (n, cells) and n >= 29
    assert not r.pages_open and r.pages_done == {p.number for p in doc.pages if r.found.get(p.number)}
    assert r.totals["ok"] and r.subtotals and all(s["ok"] for s in r.subtotals)
    lmap = doc.line_map()
    for row in r.rows:  # every row cites the lines it came from, and every cell is verified on them
        assert row["lines"] and all(x in lmap for x in row["lines"]) and not row["review"]
        assert all(c["check"]["status"] == "verified" for c in row["cells"].values())
    rooms = {row["cells"]["room"]["value"] for row in r.rows}
    assert rooms == {x["room"] for x in gt["line_items"]}  # room and section headings fill the room column


def test_scanned_estimate_is_read_from_its_ocr_word_boxes(tables, tmp_path):
    pytest.importorskip("rapidocr")
    from seed import generate_docs as gen

    src, gt = tables["rcv"]
    scan = tmp_path / "scan.pdf"
    gen.scanned_copy(src, scan, seed=23, angle=0.4)
    doc = document.load_pdf(scan)
    assert all(p.source == "ocr" for p in doc.pages) and all((p.meta or {}).get("words") for p in doc.pages)
    r = tablerows.read(doc, "estimate")
    matched, n, ok, cells = _match(r.rows, gt)
    assert (matched, ok) == (n, cells)
    assert not r.pages_open and r.totals["ok"]


def test_the_ocr_decision_is_made_per_page():
    """The older text-layer parser used to give up on a whole document when one page was OCR'd."""
    text = [Line(f"p1:L{i}", 1, t, (0.08, 0.03 * i, 0.92, 0.03 * i + 0.02)) for i, t in enumerate([
        "ESTIMATE E-1", "A1 | Drywall patch | 10 | SF | $2.50 | $25.00", "A2 | Paint walls | 120 | SF | $1.25 | $150.00",
        "A3 | Baseboard | 24 | LF | $3.10 | $74.40"], 1)]
    scan = [Line("p2:L1", 2, "Photo sheet: north wall", (0.1, 0.1, 0.9, 0.12), 0.91)]
    doc = DocContent("pdf", [Page(1, 1275, 1650, b"", "text", text), Page(2, 1275, 1650, b"", "ocr", scan)])
    assert doc.ocr_used
    out = layout.grounded_rows(doc, ["code", "description", "qty", "unit", "unit_price", "total"])
    assert out and [r["cells"]["total"]["value"] for r in out] == ["25.00", "150.00", "74.40"]
    assert all(not r["review"] for r in out)


def _ruled_pdf(path):
    import fitz

    d = fitz.open()
    pg = d.new_page(width=612, height=792)
    xs = [50, 300, 360, 420, 500, 570]
    data = [("Drywall patch", "10", "SF", "2.50", "25.00"), ("Paint walls", "120", "SF", "1.25", "150.00"),
            ("Baseboard", "24", "LF", "3.10", "74.40")]
    pg.insert_text((50, 70), "ESTIMATE E-1", fontsize=12)
    for i, r in enumerate([("DESCRIPTION", "QTY", "UNIT", "UNIT PRICE", "TOTAL")] + data):
        for x, t in zip(xs, r):
            pg.insert_text((x + 4, 100 + 20 * i + 14), t, fontsize=9)
    for i in range(len(data) + 2):
        pg.draw_line((50, 100 + 20 * i), (570, 100 + 20 * i))
    for x in xs:
        pg.draw_line((x, 100), (x, 100 + 20 * (len(data) + 1)))
    d.save(path)
    d.close()


def test_find_tables_is_the_second_candidate(tmp_path):
    path = tmp_path / "ruled.pdf"
    _ruled_pdf(path)
    doc = document.load_pdf(path)
    first = tablerows.read(doc, "estimate")
    assert first.method == {1: "words"} and len(first.rows) == 3 and not first.pages_open
    # the word positions are lost (every word at one spot): the words find the header but no row, and PyMuPDF's
    # table finder, reading the PDF's ruling lines, reconciles the page instead
    p = doc.pages[0]
    p.meta["words"] = [[li, 0.10, 0.10 + 0.004 * len(t), t, c] for li, _x0, _x1, t, c in p.meta["words"]]
    second = tablerows.read(doc, "estimate")
    assert second.method == {1: "find_tables"} and not second.pages_open
    assert [r["cells"]["total"]["value"] for r in second.rows] == ["25.00", "150.00", "74.40"]
    assert all(r["arith"]["ok"] for r in second.rows)
    assert tablerows.read(DocContent("pdf", doc.pages), "estimate").pages_open == {1}  # no PDF known: no candidate


def test_hours_are_the_quantity_of_a_labour_line():
    row = tablerows._Row({"description": "Technician", "hours": "8.0", "unit_price": "65.00", "total": "520.00"},
                         ["p1:L4"], 1, None, {}, None)
    row.arith = tablerows.check(row.values)
    out = tablerows._out(1, row, DocContent("pdf", []))
    assert row.arith["ok"] and out["cells"]["qty"]["value"] == "8.00" and out["cells"]["qty"]["check"]["derived"] == "hours"


# ---------------------------------------------------------------- what the model is asked
def test_reconciled_table_pages_skip_the_model(tables, monkeypatch):
    path, gt = tables["rcv"]
    doc = document.load_pdf(path)
    fake = Fake()
    _use(monkeypatch, fake)
    res = ex.extract(doc, "estimate", "m", refine=False)
    assert fake.calls and all("line_items" not in c["schema"]["properties"] for c in fake.calls)
    row_lines = {x for r in res["tables"]["line_items"] for x in r["lines"]}
    assert not any(_ids(c["prompt"]) & row_lines for c in fake.calls)  # the rows' lines are not resent for fields
    matched, n, ok, cells = _match(res["tables"]["line_items"], gt)
    assert (matched, ok) == (n, cells)
    assert res["table_method"] == "rows" and res["rows_read"]["rows_ok"] == n
    first = res["tables"]["line_items"][0]["cells"]
    assert {"room", "tax", "op", "total", "acv"} <= set(first)


def _tamper(doc: DocContent, rows_to_break: int):
    """Change the printed total of the first `rows_to_break` rows (line text and word box), so their arithmetic fails."""
    r = tablerows.read(doc, "invoice")
    p = doc.pages[0]
    broken = []
    for row in r.rows[:rows_to_break]:
        lid = row["lines"][0]
        li = next(i for i, ln in enumerate(p.lines) if ln.id == lid)
        old = row["cells"]["total"]["value"]
        new = f"{Decimal(old) + Decimal('7.00'):,.2f}"
        printed = f"{Decimal(old):,.2f}"
        ln = p.lines[li]
        k = ln.text.rfind(printed)  # the total is the last amount (a quantity-1 row prints its price the same)
        p.lines[li] = Line(ln.id, ln.page, ln.text[:k] + new + ln.text[k + len(printed):], ln.bbox, ln.conf)
        w = max((w for w in p.meta["words"] if w[0] == li and w[3].lstrip("$") == printed), key=lambda w: w[1])
        w[3] = new
        broken.append(lid)
    return broken, [x for row in r.rows[rows_to_break:] for x in row["lines"]]


def test_an_open_table_page_goes_to_the_model_aligned_under_its_header(tables, monkeypatch):
    path, _gt = tables["ledger"]
    doc = document.load_pdf(path)
    broken, good = _tamper(doc, 1)
    plan = ex.table_plan(doc, "invoice")
    assert plan["table_pages"] == {1} and plan["expected"][1] >= 1

    def answer(n, prompt, schema):
        if "line_items" not in schema["properties"]:
            return {}, {}
        return {"line_items": [{"description": "x", "qty": "", "unit": "", "unit_price": "", "total": "", "room": "",
                                "lines": broken}]}, {}

    fake = Fake(answer)
    _use(monkeypatch, fake)
    res = ex.extract(doc, "invoice", "m", refine=False)
    tcalls = [c for c in fake.calls if "line_items" in c["schema"]["properties"]]
    assert len(tcalls) == 1
    sent = _ids(tcalls[0]["prompt"])
    assert set(broken) <= sent and not sent & set(good)  # only the row that does not check out is asked for
    assert "column position" in tcalls[0]["prompt"]
    header = next(ln for ln in doc.pages[0].lines if ln.id in plan["headers"][1] or "DESCRIPTION" in ln.text.upper())
    assert f"[{header.id}]" in tcalls[0]["prompt"]  # the page's own header line comes with it
    got = res["tables"]["line_items"]
    assert len(got) == len(tablerows.read(doc, "invoice").rows)
    assert [r["method"] for r in got].count("model") == 1


def test_a_long_open_page_is_chunked_with_the_header_repeated(tables, monkeypatch):
    path, _gt = tables["ledger"]
    doc = document.load_pdf(path)
    _tamper(doc, 31)  # no row checks out: 31 rows for the model, more than one answer holds
    plan = ex.table_plan(doc, "invoice")
    calls = ex.plan_model_calls(doc, "invoice", route.select_pages(doc, "invoice", done=plan["done"], skip=plan["skip"]), plan)
    tcalls = [c for c in calls if c.table]
    assert len(tcalls) >= 2 and all(c.num_predict <= 4096 for c in tcalls)
    assert tcalls[0].fields and not tcalls[1].fields  # the fields are asked once
    second = doc.text(pages=tcalls[1].pages, aligned=tcalls[1].aligned)
    assert second.startswith("[header from p. 1]")


def test_a_policy_clause_table_is_sized_by_its_clauses():
    texts = ["SECTION B - EXCLUSIONS", "B.1.g Water: flood, surface water, waves or tides;", "overflow of any body of water.",
             "B.2.d Wear and tear, rust or corrosion.", "B.2.k Fungus, wet rot or bacteria, except as in FM-02.",
             "SECTION D - DEDUCTIBLE", "D.1 We will first subtract the Deductible from the loss.", "E.8 Duties after loss."]
    p = Page(2, 1275, 1650, b"", "text", [Line(f"p2:L{i}", 2, t, (0.08, 0.03 * i, 0.92, 0.03 * i + 0.02))
                                          for i, t in enumerate(texts, 1)])
    assert route.table_rows_on(p) == 0
    assert route.clause_rows_on(p) == 5  # both sections, B.1.g, B.2.k, D.1 (B.2.d and E.8 name no clause keyword)
    assert route.expected_rows(p, "policy") == 5 and route.expected_rows(p, "invoice") == 0
    calls = route.plan_calls(DocContent("pdf", [p]), "policy", [2])
    assert calls[0].table and calls[0].num_predict >= route._budget(len(calls[0].fields), True, 5, 0, route._chars(p))
    # form prose with no reference: one row per sentence-ended paragraph that names a keyword
    prose = ["COMMON POLICY CONDITIONS", "This endorsement modifies insurance provided under the coverage form; all other",
             "terms remain unchanged.", "We will pay for direct physical loss of or damage to Covered Property at the",
             "premises described in the Declarations.", "Exclusions: we will not pay for loss or damage caused directly",
             "or indirectly by any of the following."]
    q = Page(3, 1275, 1650, b"", "text", [Line(f"p3:L{i}", 3, t, (0.08, 0.03 * i, 0.92, 0.03 * i + 0.02))
                                          for i, t in enumerate(prose, 1)])
    assert route.clause_rows_on(q) == 2  # the conditions heading with its endorsement sentence, and the exclusions one


# ---------------------------------------------------------------- A3: a cut-off table keeps its rows
def _invoice_doc() -> DocContent:
    texts = ["INVOICE INV-9", "Description | Qty | Unit | Unit price | Amount"] + [
        f"Item {i} | {i} | EA | 10.00 | {i * 10}.00" for i in range(1, 9)] + ["Total | 360.00"]
    lines = [Line(f"p1:L{i}", 1, t, (0.08, 0.03 * i, 0.92, 0.03 * i + 0.02)) for i, t in enumerate(texts, 1)]
    return DocContent("pdf", [Page(1, 1275, 1650, b"", "text", lines)])


def test_a_cut_off_table_is_continued_after_its_last_complete_row(monkeypatch):
    doc = _invoice_doc()

    def row(i):
        return {"description": f"Item {i}", "qty": str(i), "unit": "EA", "unit_price": "10.00", "total": f"{i * 10}.00",
                "room": "", "lines": [f"p1:L{i + 2}"]}

    def answer(n, prompt, schema):
        if n == 1:  # cut off after three complete rows
            return {"invoice_number": {"value": "INV-9", "lines": ["p1:L1"], "confidence": "high"},
                    "line_items": [row(1), row(2), row(3)]}, {"salvaged": ["line_items"], "done_reason": "length"}
        return {"line_items": [row(i) for i in range(4, 9)]}, {}

    fake = Fake(answer)
    _use(monkeypatch, fake)
    call = route.Call(pages=[1], images=False, fields=["invoice_number"], table=True, num_predict=600)
    raws, metas = ex.run_calls(doc, "invoice", [call], text_model="m", vision_model="m")
    assert len(fake.calls) == 2 and metas[0]["split_into"] == 1
    again = _ids(fake.calls[1]["prompt"])
    assert not again & {f"p1:L{i}" for i in range(1, 6)}  # nothing up to the last complete row is sent again
    assert {f"p1:L{i}" for i in range(6, 11)} <= again and "already read" in fake.calls[1]["prompt"]
    assert "invoice_number" not in fake.calls[1]["schema"]["properties"]  # its complete fields are kept
    res = ex.ground(raws, doc, "invoice", layout_rows=[])
    got = res["tables"]["line_items"]
    assert [r["cells"]["total"]["value"] for r in got] == [f"{i * 10}.00" for i in range(1, 9)]
    assert res["fields"]["invoice_number"]["value"] == "INV-9"


# ---------------------------------------------------------------- A3: restarts, leases and call checkpoints
@pytest.fixture()
def jobdb(tmp_path, monkeypatch):
    """A database of its own: recovery looks at every running job, and must never touch other tests' rows."""
    from sqlalchemy import create_engine, event
    from sqlalchemy.orm import sessionmaker

    import app.db as appdb
    from app import models  # noqa: F401  (register the tables)
    from app.services import jobs

    eng = create_engine(f"sqlite:///{(tmp_path / 'jobs.db').as_posix()}", connect_args={"check_same_thread": False})
    event.listen(eng, "connect", lambda conn, _: conn.execute("PRAGMA journal_mode=WAL"))
    appdb.Base.metadata.create_all(eng)
    maker = sessionmaker(eng, expire_on_commit=False)
    monkeypatch.setattr(appdb, "SessionLocal", maker)  # app/checkpoints.py opens its sessions from here
    monkeypatch.setattr(jobs, "SessionLocal", maker)
    yield maker
    eng.dispose()


class ServerStopped(BaseException):
    """The process going away mid-call: not an error the job runner catches."""


def _ollama_http(monkeypatch, stop_at: int | None = None) -> list[str]:
    """Ollama's HTTP answers, faked under the real chat_json (so its checkpoint lookup and write run): a prompt
    "call N" is answered {"n": N}. `stop_at`: the server stops during that request."""
    import json

    sent: list[str] = []

    class Resp:
        status_code, text = 200, ""

        def __init__(self, body):
            self.body = body

        def json(self):
            return self.body

    def post(url, **kw):
        prompt = kw["json"]["messages"][1]["content"]
        sent.append(prompt)
        if stop_at and len(sent) == stop_at:
            raise ServerStopped
        return Resp({"message": {"content": json.dumps({"n": int(prompt.split()[-1])})}, "done_reason": "stop",
                     "prompt_eval_count": 12, "eval_count": 4})

    monkeypatch.setattr(ollama, "_post", post)
    monkeypatch.setattr(ollama.OllamaProvider, "capabilities", lambda self, m: [])
    monkeypatch.setattr(ollama.OllamaProvider, "placement", lambda self, m: {})
    monkeypatch.setattr(ollama.OllamaProvider, "ensure_only", lambda self, m: None)
    return sent


def _dead_pid() -> int:
    import subprocess
    import sys

    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


def test_a_restarted_job_resumes_at_its_next_call(jobdb, monkeypatch):
    from app import checkpoints
    from app.models import CallCheckpoint, Job, JobLease
    from app.services import jobs

    def probe(db, job):  # a job of three model calls, like an extraction's
        got = [ollama.provider.chat_json(model="m", system="s", prompt=f"call {i}", schema={"type": "object"},
                                         task="extract")[0]["n"] for i in (1, 2, 3)]
        job.message = f"read {got}"

    monkeypatch.setitem(jobs.HANDLERS, "probe", probe)
    with jobdb() as db:
        db.add(Job(kind="probe", lane="gpu", claim_id="CLM-A3", priority=1, status="queued"))
        db.commit()
        first = jobs.Runner()
        sent = _ollama_http(monkeypatch, stop_at=3)
        job = first._next(db, "gpu")
        with pytest.raises(ServerStopped):  # the server goes away during the third call
            first._run(db, job, "gpu")
        db.expire_all()
        assert db.get(Job, job.id).status == "running" and checkpoints.count(db, job.id) == 2
        assert db.get(JobLease, job.id).owner == first.instance
        db.get(JobLease, job.id).pid = _dead_pid()  # ... and its process is gone
        db.commit()

        second = jobs.Runner()  # the restarted server
        assert second.recover(db) == [job.id]
        job = db.get(Job, job.id)
        assert job.status == "queued" and job.attempts == 1 and db.get(JobLease, job.id) is None
        assert job.message == "Re-queued: the server stopped during attempt 1 of 3; it resumes after its 2 finished model call(s)"

        sent = _ollama_http(monkeypatch)
        job = second._next(db, "gpu")
        second._run(db, job, "gpu")
        job = db.get(Job, job.id)
        assert sent == ["call 3"]  # calls 1 and 2 came from their checkpoints
        assert job.status == "done" and job.message == "read [1, 2, 3]" and job.attempts == 2
        assert db.query(CallCheckpoint).count() == 0 and db.query(JobLease).count() == 0  # both go with the job

        # a call outside a job (an eval, a script) is never checkpointed
        sent = _ollama_http(monkeypatch)
        ollama.provider.chat_json(model="m", system="s", prompt="call 9", schema={"type": "object"}, task="extract")
        assert sent == ["call 9"] and db.query(CallCheckpoint).count() == 0


def test_recovery_takes_only_jobs_no_live_server_holds(jobdb, monkeypatch):
    import os
    from datetime import timedelta

    from app.db import now
    from app.models import Job, JobLease
    from app.services import jobs

    me = jobs.Runner()
    other = {"pid": os.getpid(), "pid_started": jobs._started(os.getpid())}  # another server, alive
    failed: list[int] = []
    monkeypatch.setitem(jobs.HANDLERS, "probe:failed", lambda db, job: failed.append(job.id))
    with jobdb() as db:
        def running(attempts=1, **lease) -> int:
            j = Job(kind="probe", lane="gpu", claim_id="CLM-A3", status="running", attempts=attempts)
            db.add(j)
            db.flush()
            if lease:
                db.add(JobLease(job_id=j.id, **{"claimed_at": now(), "heartbeat_at": now(), **lease}))
            db.commit()
            return j.id

        live = running(owner="other-server", **other)
        stale = running(owner="other-server", **other, heartbeat_at=now() - timedelta(seconds=jobs.STALE_S + 5))
        dead = running(owner="old-me", pid=_dead_pid(), pid_started=None)
        unleased = running()
        spent = running(attempts=jobs.MAX_ATTEMPTS, owner="old-me", pid=_dead_pid(), pid_started=None)
        assert sorted(me.recover(db)) == sorted([stale, dead, unleased, spent])
        st = {j.id: (j.status, j.message) for j in db.query(Job)}
        assert st[live] == ("running", None)  # another live server is working on it
        assert st[dead] == ("queued", "Re-queued: the server stopped during attempt 1 of 3")
        assert st[spent] == ("failed", "Failed: the server stopped during each of its 3 attempts") and failed == [spent]
        assert st[stale][0] == st[unleased][0] == "queued"
        assert [x.job_id for x in db.query(JobLease)] == [live]

        # a job that waited for the GPU while the server stopped never ran: it goes back as it was, attempts and all
        db.add(Job(kind="probe", lane="gpu", claim_id="CLM-A3", model="m", priority=0, status="queued"))
        db.commit()
        monkeypatch.setattr(me, "_gpu_room", lambda db, job: False)
        job = me._next(db, "gpu")
        assert job.attempts == 1 and db.get(JobLease, job.id).owner == me.instance
        me._run(db, job, "gpu")
        job = db.get(Job, job.id)
        assert (job.status, job.attempts) == ("queued", 0) and db.get(JobLease, job.id) is None
        assert job.message == "Queued: the server stopped while this job waited for the GPU"
