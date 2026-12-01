"""The standards catalogue's first load on an empty database is safe when requests arrive together (api/standards.py
_ensure). Found on a sandbox copy, 30 Nov: two parallel GET /api/standards/tech-ref/... both loaded the catalogue, and
the second failed with a 500 ("UNIQUE constraint failed: standards.id"). Each test runs on a database of its own,
because the shared test database is seeded by other tests."""
import json
import threading
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.api import standards as api
from app.db import Base, SessionLocal, init_db
from app.models import Standard, StandardMapping
from app.services import standards as std
from seed import seed as seedmod

CAT = json.loads(std.CATALOGUE.read_text(encoding="utf-8"))


@pytest.fixture
def fresh(tmp_path):
    """Sessions on an empty database with the app's tables, set up as app/db.py sets the real one (WAL, foreign keys)."""
    eng = create_engine(f"sqlite:///{(tmp_path / 'fresh.db').as_posix()}", connect_args={"check_same_thread": False, "timeout": 30})

    @event.listens_for(eng, "connect")
    def _pragma(conn, _):
        cur = conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(eng)
    yield sessionmaker(eng, expire_on_commit=False)
    eng.dispose()


def _counts(make) -> tuple[int, int]:
    with make() as db:
        return (db.scalar(select(func.count()).select_from(Standard)),
                db.scalar(select(func.count()).select_from(StandardMapping)))


def test_a_load_that_loses_the_race_keeps_the_winners_rows(fresh):
    """The race replayed: another request commits the whole catalogue after this one found the table empty and just
    before it writes. Its insert then hits the UNIQUE id; it rolls back, keeps the winner's rows and does not fail."""
    db = fresh()
    won = []

    @event.listens_for(db, "before_flush")
    def _the_other_request_wins(session, ctx, instances):
        if not won:
            won.append(True)
            with fresh() as other:
                std.load_catalogue(other)
                other.commit()

    api._ensure(db)  # before the fix: IntegrityError, UNIQUE constraint failed: standards.id
    db.close()
    assert won == [True]
    assert _counts(fresh) == (len(CAT["standards"]), len(CAT["mappings"]))


def test_requests_that_arrive_together_all_succeed(fresh, monkeypatch):
    """Eight requests reach the empty database at once (a page asking for several technical references): none fails,
    and the catalogue is there once. The load is slowed so all eight find the table empty unless they take turns:
    before the fix, a request whose lookups ran before the first one's write failed with the UNIQUE error."""
    real = std.load_catalogue

    def slow_load(db):  # the gap between "empty?" and the write, as on a busy machine
        time.sleep(0.2)
        return real(db)

    monkeypatch.setattr(std, "load_catalogue", slow_load)
    start = threading.Barrier(8)
    errors = []

    def one_request():
        db = fresh()
        try:
            start.wait(10)
            api._ensure(db)
        except Exception as e:  # noqa: BLE001 - every failure is the finding here
            errors.append(repr(e))
        finally:
            db.close()

    threads = [threading.Thread(target=one_request) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    assert errors == []
    assert _counts(fresh) == (len(CAT["standards"]), len(CAT["mappings"]))


@pytest.fixture(scope="module")
def client():
    init_db()
    with SessionLocal() as db:
        seedmod.seed_users(db)
        db.commit()
    from app.main import app
    with TestClient(app) as c:
        yield c


def test_the_four_standards_endpoints_still_answer(client):
    """Every endpoint that calls _ensure answers through the app (shared test database, a signed-in adjuster)."""
    r = client.post("/api/auth/login", json={"username": "sam", "password": "test-pass"})
    assert r.status_code == 200, r.text
    cat = client.get("/api/standards")
    assert cat.status_code == 200, cat.text
    assert {s["id"] for s in cat.json()} >= {s["id"] for s in CAT["standards"]}
    assert client.get("/api/standards/jurisdictions").status_code == 200
    w = client.get("/api/standards/wages")
    assert w.status_code == 200 and "rows" in w.json()
    t = client.get(f"/api/standards/tech-ref/{CAT['mappings'][0]['check_id']}")
    assert t.status_code == 200, t.text


def test_a_failed_load_nobody_else_made_is_still_an_error(fresh, monkeypatch):
    """Only a lost race is forgiven: a load that fails while the table stays empty is raised, not hidden."""
    def broken(db):
        raise IntegrityError("INSERT INTO standards", {}, Exception("a real failure"))

    monkeypatch.setattr(std, "load_catalogue", broken)
    db = fresh()
    with pytest.raises(IntegrityError):
        api._ensure(db)
    db.close()
    assert _counts(fresh) == (0, 0)
