"""A5: a claim's time left from measured seconds per page, and the GPU layer count read from Ollama's log."""
from __future__ import annotations

from datetime import timedelta

import pytest


@pytest.fixture()
def db(tmp_path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    import app.db as appdb
    from app import models  # noqa: F401  (register the tables)

    eng = create_engine(f"sqlite:///{(tmp_path / 'progress.db').as_posix()}")
    appdb.Base.metadata.create_all(eng)
    s = sessionmaker(eng, expire_on_commit=False)()
    yield s
    s.close()
    eng.dispose()


def _doc(db, cid: str, did: str, pages: int, kind: str = "pdf"):
    from app.models import Document

    db.add(Document(id=did, claim_id=cid, filename=f"{did}.pdf", sha256=did, size=1, kind=kind, storage_path=f"x/{did}",
                    page_count=pages))


def test_time_left_is_measured_seconds_per_page_times_the_pages_left(db):
    from app.db import now
    from app.models import Claim, Job
    from app.services import jobs

    db.add_all([Claim(id="CLM-E1"), Claim(id="CLM-E2")])
    _doc(db, "CLM-E1", "D1", 10)
    _doc(db, "CLM-E2", "D2", 5)
    _doc(db, "CLM-E2", "D3", 4)
    t = now()
    db.add_all([
        Job(claim_id="CLM-E1", document_id="D1", kind="extract", status="done", started_at=t - timedelta(seconds=30),
            finished_at=t - timedelta(seconds=10)),  # 20 s for 10 pages: 2 s a page
        Job(claim_id="CLM-E1", document_id="D1", kind="classify", status="done", started_at=t - timedelta(seconds=40),
            finished_at=t - timedelta(seconds=37)),  # 3 s a document
        Job(claim_id="CLM-E2", document_id="D2", kind="classify", status="queued"),
        Job(claim_id="CLM-E2", document_id="D3", kind="extract", status="running", started_at=t - timedelta(seconds=5)),
    ])
    db.commit()
    e = jobs.eta(db, "CLM-E2")
    # D2: its classification (3 s) and the extraction after it (5 pages x 2 s); D3: 4 pages x 2 s, 5 s of it already run
    assert e["steps"] == 2 and e["unknown"] == 0
    assert e["seconds"] == 3 + 10 + 3
    assert e["rates"] == {"classify": 3.0, "extract": 2.0}
    assert jobs.eta(db, "CLM-E1") == {"seconds": 0, "steps": 0, "unknown": 0, "rates": {}}


def test_a_step_with_no_measured_rate_is_counted_as_unknown(db):
    from app.models import Claim, Job
    from app.services import jobs

    db.add(Claim(id="CLM-E3"))
    _doc(db, "CLM-E3", "D4", 3, kind="image")
    db.add(Job(claim_id="CLM-E3", document_id="D4", kind="ingest", status="queued"))
    db.commit()
    e = jobs.eta(db, "CLM-E3")
    assert e["seconds"] == 0 and e["unknown"] == 3  # ingest, classify, then photo (an image is not extracted)


def test_gpu_layers_are_read_from_ollamas_log(tmp_path, monkeypatch):
    from app.vision.providers import ollama

    log = tmp_path / "server.log"
    log.write_bytes(
        b'time=1 level=INFO msg="loading model via llama-server" model=C:\\m\\blobs\\sha256-aaa\n'
        b"load_tensors: offloaded 32/34 layers to GPU\n"
        b'time=2 level=INFO msg="loading model via llama-server" model=C:\\m\\blobs\\sha256-bbb\n'
        b"load_tensors: offloaded 37/37 layers to GPU\n")
    monkeypatch.setenv("OLLAMA_LOG", str(log))
    p = ollama.OllamaProvider("http://127.0.0.1:9")
    p._blobs.update({"qwen3.5:4b": "sha256-aaa", "qwen3-vl:4b-instruct": "sha256-bbb"})
    assert p.layers("qwen3.5:4b") == {"gpu": 32, "total": 34}
    assert p.layers("qwen3-vl:4b-instruct") == {"gpu": 37, "total": 37}
    with open(log, "ab") as fh:  # loaded again later, short of memory; the last line is still being written
        fh.write(b'time=3 msg="loading model via llama-server" model=/m/blobs/sha256-aaa\n'
                 b"load_tensors: offloaded 16/34 layers to GPU\nload_tensors: offl")
    assert p.layers("qwen3.5:4b") == {"gpu": 16, "total": 34}
    assert p.layers("qwen3-vl:4b-instruct") == {"gpu": 37, "total": 37}
    assert p.layers("not-installed") is None  # no weights file known (Ollama unreachable here)
