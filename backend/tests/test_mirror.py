"""Track C step 2 (5 Dec 2026): a copy of the claims database in MongoDB while SQLite stays the database the app reads
and writes (services/mirror.py, services/mongo.py; DB_MIRROR=mongo, off by default). A dict-backed store stands in for
Mongo; the last tests talk to a local MongoDB on 127.0.0.1:27017 (scripts/mongo.cmd) and are skipped when it is not
running or PyMongo is not installed."""
from __future__ import annotations

import copy
import json
import socket
from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, delete, select, text, update
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.db import AUDIT_TRIGGERS, Base, _json_default
from app.models import Claim, Embedding, Page, Stage
from app.services import audit, mirror, mongo


class FakeStore:
    """The calls services/mirror.py makes on services/mongo.MongoStore, kept in dicts (copies, as a real store
    would hold)."""

    def __init__(self):
        self.data: dict[str, dict] = {}
        self.meta: dict | None = None
        self.fail = False
        self.calls: list[tuple[str, str]] = []

    def _c(self, coll):
        if self.fail:
            raise ConnectionError("mongo is down")
        return self.data.setdefault(coll, {})

    def ping(self):
        self._c("_ping")

    def ids(self, coll):
        return set(self._c(coll))

    def docs(self, coll, ids=None):
        c, want = self._c(coll), None if ids is None else set(ids)
        return {k: copy.deepcopy(v) for k, v in c.items() if want is None or k in want}

    def put(self, coll, docs):
        c = self._c(coll)
        self.calls.append(("put", coll))
        for d in docs:
            c[d["_id"]] = copy.deepcopy(d)
        return len(docs)

    def add(self, coll, docs):
        c, n = self._c(coll), 0
        self.calls.append(("add", coll))
        for d in docs:
            if d["_id"] not in c:
                c[d["_id"]], n = copy.deepcopy(d), n + 1
        return n

    def drop(self, coll, ids):
        c = self._c(coll)
        self.calls.append(("drop", coll))
        return sum(c.pop(i, None) is not None for i in ids)

    def get_meta(self):
        self._c("_meta")
        return copy.deepcopy(self.meta)

    def set_meta(self, doc):
        self._c("_meta")
        self.meta = dict(doc)

    def index(self, coll, fields):
        pass


def _engine(path):
    e = create_engine(f"sqlite:///{path.as_posix()}", connect_args={"check_same_thread": False, "timeout": 30},
                      json_serializer=lambda o: json.dumps(o, default=_json_default))
    Base.metadata.create_all(e)
    with e.begin() as c:
        for t in AUDIT_TRIGGERS:
            c.execute(text(t))
    return e


@pytest.fixture()
def eng(tmp_path):
    e = _engine(tmp_path / "mirror.db")
    yield e
    e.dispose()


@pytest.fixture()
def live(eng):
    fake = FakeStore()
    m = mirror.Mirror(eng, fake)
    m.install()
    yield SimpleNamespace(m=m, store=fake, S=sessionmaker(eng, expire_on_commit=False), eng=eng)
    m.stop()


def test_off_is_the_default_and_never_calls_mongo(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    assert settings.db_mirror == "off"
    monkeypatch.setattr(mongo, "store", lambda: (_ for _ in ()).throw(AssertionError("mongo called")))
    with TestClient(app) as c:
        assert c.get("/api/health").status_code == 200
    assert mirror.status() == {"on": False}


def test_a_saved_row_is_copied_with_exact_money_and_millisecond_times(live):
    with live.S() as db:
        db.add(Claim(id="CLM-M1", reported_amount=Decimal("1234.5"), loss_date=date(2026, 11, 3),
                     contact={"name": "A", "limit": Decimal("10.25")}, created_at=datetime(2026, 12, 5, 9, 30, 1, 123456)))
        db.commit()
    live.m.drain()
    d = live.store.data["claims"]["CLM-M1"]
    assert type(d["reported_amount"]) is Decimal and str(d["reported_amount"]) == "1234.50"  # never a float
    assert d["loss_date"] == datetime(2026, 11, 3)  # a date is that day's midnight
    assert d["created_at"] == datetime(2026, 12, 5, 9, 30, 1, 123000)  # Mongo keeps milliseconds
    assert d["contact"] == {"name": "A", "limit": "10.25"}  # JSON as SQLite holds it
    assert "id" not in d and d["_id"] == "CLM-M1"


def test_a_rolled_back_change_is_never_copied(live):
    with live.S() as db:
        db.add(Claim(id="CLM-R1"))
        db.flush()
        db.rollback()
        db.add(Claim(id="CLM-R2"))
        db.commit()
    live.m.drain()
    assert set(live.store.data["claims"]) == {"CLM-R2"}


def test_changes_and_deletes_follow_and_the_audit_row_goes_with_its_change(live):
    with live.S() as db:
        db.add(Claim(id="CLM-U1", status="new"))
        audit.record(db, "claim.create", claim_id="CLM-U1", entity="claim", entity_id="CLM-U1", after={"status": "new"})
        db.commit()
        db.get(Claim, "CLM-U1").status = "review"
        db.add(Stage(claim_id="CLM-U1", key="intake", seq=1))
        db.commit()
        live.m.drain()
        sid = db.scalars(select(Stage.id).where(Stage.claim_id == "CLM-U1")).one()
        assert live.store.data["stages"][sid]["key"] == "intake"
        db.delete(db.get(Stage, sid))
        db.commit()
    live.m.drain()
    assert live.store.data["claims"]["CLM-U1"]["status"] == "review"
    assert sid not in live.store.data["stages"]
    [a] = live.store.data["audit_events"].values()
    assert a["action"] == "claim.create" and a["after"] == {"status": "new"}


def test_bulk_statements_are_caught(live):
    with live.S() as db:
        db.add_all([Claim(id=f"CLM-B{i}", status="new") for i in range(3)])
        db.add_all([Stage(claim_id="CLM-B0", key=k, seq=n) for n, k in enumerate(("intake", "review"))])
        db.add_all([Page(document_id="DOC-B", number=n, width=1, height=1, image_path="x", source="text") for n in (1, 2)])
        db.commit()
    live.m.drain()
    assert len(live.store.data["stages"]) == 2 and len(live.store.data["pages"]) == 2
    with live.S() as db:
        db.execute(update(Claim).where(Claim.id.in_(["CLM-B0", "CLM-B1"])).values(status="closed"))
        db.execute(delete(Stage).where(Stage.claim_id == "CLM-B0"))
        db.query(Page).filter(Page.document_id == "DOC-B").delete()  # the pipeline's own form
        db.execute(update(Claim), [{"id": "CLM-B2", "priority": "high"}])  # by primary key, row by row
        db.commit()
    live.m.drain()
    cl = live.store.data["claims"]
    assert [cl[f"CLM-B{i}"]["status"] for i in range(3)] == ["closed", "closed", "new"]
    assert cl["CLM-B2"]["priority"] == "high"
    assert live.store.data["stages"] == {} and live.store.data["pages"] == {}


def test_audit_rows_are_add_only_in_the_copy_too(live):
    with live.S() as db:
        audit.record(db, "claim.note", claim_id="CLM-A1")
        db.commit()
    live.m.drain()
    [aid] = live.store.data["audit_events"]
    live.store.data["audit_events"][aid]["action"] = "tampered"  # the copy differs from SQLite
    live.store.data["audit_events"][999999] = {"_id": 999999, "action": "only in Mongo"}
    r = mirror.sync(live.eng, live.store)["audit_events"]
    assert (r["changed"], r["extra"], r["written"], r["removed"]) == (1, 1, 0, 0)  # reported, never replaced or removed
    assert live.store.data["audit_events"][aid]["action"] == "tampered" and 999999 in live.store.data["audit_events"]
    assert ("put", "audit_events") not in live.store.calls and ("drop", "audit_events") not in live.store.calls
    with pytest.raises(Exception, match="append-only"), live.eng.begin() as c:  # SQLite still guards the original
        c.execute(text("UPDATE audit_events SET action = 'x'"))


def test_sync_copies_fixes_and_removes_then_has_nothing_to_do(eng):
    with sessionmaker(eng)() as db:  # rows written before the copy existed
        db.add_all([Claim(id="CLM-S1", reported_amount=Decimal("5")), Claim(id="CLM-S2")])
        audit.record(db, "claim.create", claim_id="CLM-S1")
        db.commit()
    fake = FakeStore()
    fake.data["claims"] = {"CLM-GONE": {"_id": "CLM-GONE"}}
    look = mirror.sync(eng, fake, write=False)
    assert (look["claims"]["missing"], look["claims"]["extra"]) == (2, 1) and set(fake.data["claims"]) == {"CLM-GONE"}
    first = mirror.sync(eng, fake)
    assert (first["claims"]["written"], first["claims"]["removed"], first["audit_events"]["written"]) == (2, 1, 1)
    fake.data["claims"]["CLM-S1"]["reported_amount"] = 5.0  # money that came back as a float is a difference
    assert mirror.sync(eng, fake)["total"]["changed"] == 1
    assert type(fake.data["claims"]["CLM-S1"]["reported_amount"]) is Decimal
    t = mirror.sync(eng, fake, write=False)["total"]
    assert (t["rows"], t["missing"], t["changed"], t["extra"]) == (3, 0, 0, 0)


def test_a_mongo_failure_never_stops_a_save_and_is_retried(live):
    live.store.fail = True
    with live.S() as db:
        db.add(Claim(id="CLM-F1"))
        db.commit()  # the save itself goes through
    live.m.drain()
    s = live.m.status()
    assert s["failed"] == 1 and s["missed"] == {"claims": 1} and "down" in s["last_error"]
    with live.S() as db:
        assert db.get(Claim, "CLM-F1") is not None
    live.store.fail = False
    live.m.retry()
    live.m.drain()
    assert "CLM-F1" in live.store.data["claims"] and live.m.status()["missed"] == {}


def test_a_copy_bound_to_another_sqlite_file_is_refused(live):
    live.store.meta = {"sqlite": "c:\\elsewhere\\app.db"}  # this Mongo database copies the live file, say
    with live.S() as db:
        db.add(Claim(id="CLM-X1"))
        db.commit()
    live.m.drain()
    assert "CLM-X1" not in live.store.data.get("claims", {}) and "elsewhere" in live.m.status()["refused"]


def test_other_databases_are_not_copied(live, tmp_path):
    other = _engine(tmp_path / "other.db")
    with sessionmaker(other)() as db:
        db.add(Claim(id="CLM-O1"))
        db.commit()
    live.m.drain()
    assert "CLM-O1" not in live.store.data.get("claims", {})
    other.dispose()


def test_the_server_starts_the_copy_and_catches_up(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    fake = FakeStore()
    monkeypatch.setattr(settings, "db_mirror", "mongo")
    monkeypatch.setattr(mongo, "store", lambda: fake)
    with TestClient(app):
        assert mirror.status()["on"]
        mirror._live.drain()  # the full sync queued at start, then the start-up commits
        t = mirror.sync(store=fake, write=False)["total"]
        assert t["rows"] > 0 and (t["missing"], t["changed"], t["extra"]) == (0, 0, 0)
    assert mirror.status() == {"on": False}


def _mongo_up() -> bool:
    try:
        import pymongo  # noqa: F401
    except ImportError:
        return False
    try:
        with socket.create_connection(("127.0.0.1", 27017), timeout=0.3):
            return True
    except OSError:
        return False


@pytest.mark.skipif(not _mongo_up(), reason="no local MongoDB on 127.0.0.1:27017 (scripts/mongo.cmd) or no PyMongo")
def test_against_local_mongo(eng, monkeypatch):
    from bson.decimal128 import Decimal128

    monkeypatch.setattr(settings, "mongo_db", "test_claims_mirror")
    mongo.reset()
    st = mongo.store()
    st.db.client.drop_database("test_claims_mirror")
    m = mirror.Mirror(eng, st)
    try:
        with sessionmaker(eng)() as db:
            db.add(Claim(id="CLM-RT", reported_amount=Decimal("1234567.89"), loss_date=date(2026, 11, 3),
                         contact={"a": [1, 2.5, None]}))
            db.add(Embedding(key="k1", model="bge-m3", dim=2, vector=b"\x00\x01\x02"))
            audit.record(db, "claim.create", claim_id="CLM-RT")
            db.commit()
        assert mirror.check_source(eng, st) == "bound"
        mirror.sync(eng, st)
        t = mirror.sync(eng, st, write=False)["total"]
        assert (t["rows"], t["missing"], t["changed"], t["extra"]) == (3, 0, 0, 0)
        raw = st.db.client["test_claims_mirror"]["claims"].find_one({"_id": "CLM-RT"})  # as stored, no codec
        assert isinstance(raw["reported_amount"], Decimal128) and str(raw["reported_amount"]) == "1234567.89"
        assert st.docs("embeddings")["k1"]["vector"] == b"\x00\x01\x02"
        m.install()  # and the live path
        with sessionmaker(eng)() as db:
            db.get(Claim, "CLM-RT").reported_amount = Decimal("0.10")
            db.commit()
        m.drain()
        assert st.docs("claims")["CLM-RT"]["reported_amount"] == Decimal("0.10") and m.status()["failed"] == 0
    finally:
        m.stop()
        st.db.client.drop_database("test_claims_mirror")
        mongo.reset()
