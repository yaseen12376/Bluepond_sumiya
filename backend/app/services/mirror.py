"""A copy of the claims database in MongoDB (Track C step 2, 5 Dec 2026; the user's pick: "copy first", option C).
SQLite stays the database the app reads and writes; with DB_MIRROR=mongo every saved change is also written to Mongo
(services/mongo.py), so the copy can be checked against SQLite before any reading moves over in a later step.
"off" (the default) installs nothing and never imports PyMongo.

- After a commit, one background thread re-reads the committed rows from SQLite and writes them to Mongo. Saves never
  wait for Mongo, and a failed copy never undoes or blocks a save: it is logged once and retried (with the next commit,
  or after a minute); the full sync at every server start, or `sync`, repairs anything still missed.
- Rows are noted at flush time. Bulk UPDATE and DELETE statements skip that change tracking, so a statement hook lists
  their rows before they run (a statement whose rows cannot be listed marks its whole table for a full compare).
- A rolled-back transaction is never copied.
- audit_events is add-only here too: an existing audit document is never replaced or deleted. SQLite's triggers still
  guard the original.
- Values: money stays Decimal (Decimal128 in Mongo, never a float); times are cut to the millisecond (Mongo's
  precision) so a compare is exact; a date is that day's midnight; JSON columns as SQLite holds them (any Decimal
  inside one is already a string, db._json_default).
- Guard: the Mongo database records which SQLite file it copies. A process on another file (a sandbox, a test run) is
  refused, so it can never write into the live copy.

CLI (from backend/): python -m app.services.mirror init [--rebind] | sync | check | status
  init: the local server becomes a one-machine replica set (once), the copy is bound to this SQLite file, indexes made.
  sync: copies what Mongo lacks or holds differently, removes what SQLite no longer has (never audit rows).
  check: the same compare, nothing written; exit code 1 when anything differs.
"""
from __future__ import annotations

import itertools
import logging
import math
import os
import queue
import threading
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import event, inspect as sa_inspect, select
from sqlalchemy.orm import Session, object_mapper

log = logging.getLogger("db.mirror")
ALL = "*"  # a whole table: compared and fixed in full
APPEND_ONLY = frozenset({"audit_events"})
KEY = "db_mirror_rows"  # session.info: the rows this transaction touched, {table: set of ids, or ALL}
BATCH = 500
RETRY_S = 60
_STOP = object()


class Refused(RuntimeError):
    """The Mongo database copies another SQLite file."""


def tables() -> dict:
    from app import models  # noqa: F401  (registers the tables)
    from app.db import Base

    return {t.name: t for t in Base.metadata.sorted_tables}


def _pk(t):
    (col,) = t.primary_key.columns  # every table has a one-column key
    return col


def _value(v):
    if isinstance(v, datetime):
        return v.replace(microsecond=v.microsecond - v.microsecond % 1000)
    if isinstance(v, date):
        return datetime(v.year, v.month, v.day)
    return v


def to_doc(t, row) -> dict:
    """A SQLite row (a Core row mapping) as its Mongo document."""
    pk = _pk(t)
    doc = {"_id": row[pk]}
    for c in t.columns:
        if c is not pk:
            doc[c.name] = _value(row[c])
    return doc


def same(a, b) -> bool:
    """Equal as stored. A Decimal only equals a Decimal (money that came back as a float is a difference), a bool only
    a bool, and NaN equals NaN."""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, (Decimal, bool)) or isinstance(b, (Decimal, bool)):
        return type(a) is type(b) and a == b
    if isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b):
        return True
    return a == b


def _merge(into: dict, more: dict) -> dict:
    for name, ids in more.items():
        if ids == ALL or into.get(name) == ALL:
            into[name] = ALL
        else:
            into.setdefault(name, set()).update(ids)
    return into


def _ids(engine, t) -> list:
    with engine.connect() as conn:
        return sorted(conn.execute(select(_pk(t))).scalars())


def _read(engine, t, ids: list) -> list[dict]:
    """The rows as documents, read in one short connection: nothing is held open while Mongo is written."""
    pk, out = _pk(t), []
    with engine.connect() as conn:
        for i in range(0, len(ids), BATCH):
            out += [to_doc(t, r._mapping) for r in conn.execute(select(t).where(pk.in_(ids[i:i + BATCH])))]
    return out


def sync_table(engine, store, t, *, write: bool = True) -> dict:
    """Compare one table with its collection, BATCH rows at a time; with write, fix the differences."""
    name = t.name
    want_ids = _ids(engine, t)
    out = {"rows": len(want_ids), "missing": 0, "changed": 0, "extra": 0, "written": 0, "removed": 0}
    for i in range(0, len(want_ids), BATCH):
        want = _read(engine, t, want_ids[i:i + BATCH])
        have = store.docs(name, [d["_id"] for d in want])
        missing = [d for d in want if d["_id"] not in have]
        changed = [d for d in want if d["_id"] in have and not same(d, have[d["_id"]])]
        out["missing"] += len(missing)
        out["changed"] += len(changed)
        if not write:
            continue
        if name in APPEND_ONLY:  # an audit document that differs is reported, never replaced
            out["written"] += store.add(name, missing) if missing else 0
        elif missing or changed:
            store.put(name, missing + changed)
            out["written"] += len(missing) + len(changed)
    extra = store.ids(name) - set(want_ids)
    out["extra"] = len(extra)
    if write and extra and name not in APPEND_ONLY:
        out["removed"] = store.drop(name, list(extra))
    return out


def copy(engine, store, rows: dict) -> dict:
    """The given rows ({table: ids, or ALL}) as they are in SQLite now; ids SQLite no longer has leave Mongo too."""
    known = tables()
    out = {"written": 0, "removed": 0}
    for name, ids in sorted(rows.items()):
        t = known.get(name)
        if t is None:
            continue
        if ids == ALL:
            r = sync_table(engine, store, t)
            out["written"] += r["written"]
            out["removed"] += r["removed"]
            continue
        docs = _read(engine, t, sorted(ids))
        gone = set(ids) - {d["_id"] for d in docs}
        if name in APPEND_ONLY:
            out["written"] += store.add(name, docs) if docs else 0
            continue
        if docs:
            store.put(name, docs)
            out["written"] += len(docs)
        if gone:
            out["removed"] += store.drop(name, list(gone))
    return out


def sync(engine=None, store=None, *, write: bool = True) -> dict:
    """Every table compared (and, with write, fixed). {table: counts, ..., "total": counts}."""
    if engine is None:
        from app.db import engine
    if store is None:
        from app.services import mongo

        store = mongo.store()
    have = set(sa_inspect(engine).get_table_names())
    out = {name: sync_table(engine, store, t, write=write) for name, t in tables().items() if name in have}
    out["total"] = {k: sum(v[k] for v in out.values()) for k in ("rows", "missing", "changed", "extra", "written", "removed")}
    return out


def source(engine) -> str:
    db = engine.url.database
    return os.path.normcase(str(Path(db).resolve())) if db and db != ":memory:" else str(engine.url)


def check_source(engine, store, *, rebind: bool = False) -> str:
    """Bind the copy to this SQLite file the first time; refuse another file after that."""
    from app.db import now

    here = source(engine)
    meta = store.get_meta()
    if meta is None or rebind:
        store.set_meta({"sqlite": here, "since": now()})
        return "bound"
    if meta.get("sqlite") != here:
        raise Refused(f"this Mongo database copies {meta.get('sqlite')}, not {here}")
    return "same"


def indexes() -> dict[str, list[str]]:
    """The columns SQLite indexes, indexed in Mongo too, for the step that moves reading over."""
    return {name: [c.name for c in t.columns if (c.index or c.unique) and not c.primary_key]
            for name, t in tables().items()}


class Mirror:
    """The live copy: session hooks that note the rows a transaction touched, and one thread that copies them after
    the commit."""

    def __init__(self, engine, store):
        self.engine, self.store = engine, store
        self.tables = tables()
        self.q: queue.Queue = queue.Queue()
        self.missed: dict = {}
        self.refused: str | None = None
        self.checked = False
        self.failing = False
        self.stats = {"written": 0, "removed": 0, "failed": 0, "last_error": None, "last_copy": None}
        self._thread: threading.Thread | None = None
        self._hooks = [("after_flush", self._after_flush), ("do_orm_execute", self._on_execute),
                       ("after_commit", self._after_commit), ("after_rollback", self._after_rollback)]

    # ---- hooks (run inside the app's own sessions: they only note row ids, never call Mongo)
    def install(self, *, full_sync: bool = False) -> None:
        for name, fn in self._hooks:
            event.listen(Session, name, fn)
        self._thread = threading.Thread(target=self._run, name="db-mirror", daemon=True)
        self._thread.start()
        if full_sync:  # catch up on whatever changed while the copy was not running
            self.q.put(dict.fromkeys(self.tables, ALL))

    def _mine(self, session) -> bool:
        b = session.bind
        return b is not None and getattr(b, "engine", b) is self.engine

    def _after_flush(self, session, _ctx) -> None:
        if not self._mine(session):
            return
        rows = session.info.setdefault(KEY, {})
        for obj in itertools.chain(session.new, session.dirty, session.deleted):
            m = object_mapper(obj)
            name = m.local_table.name
            if name not in self.tables:
                continue
            ident = sa_inspect(obj).identity or tuple(m.primary_key_from_instance(obj))
            if ident and ident[0] is not None:
                _merge(rows, {name: {ident[0]}})

    def _on_execute(self, state) -> None:
        if not (state.is_update or state.is_delete) or not self._mine(state.session):
            return
        stmt = state.statement
        name = getattr(getattr(stmt, "table", None), "name", None)
        if name not in self.tables:
            return
        rows = state.session.info.setdefault(KEY, {})
        pk = _pk(self.tables[name])
        params = state.parameters
        if isinstance(params, (list, tuple)) and params and all(isinstance(p, dict) and pk.key in p for p in params):
            _merge(rows, {name: {p[pk.key] for p in params}})  # an UPDATE by primary key, row by row
            return
        try:  # the rows the statement will touch, listed before it runs (a DELETE's rows are gone after)
            sel = select(pk) if stmt.whereclause is None else select(pk).where(stmt.whereclause)
            _merge(rows, {name: set(state.session.connection().execute(sel).scalars())})
        except Exception:  # noqa: BLE001 - cannot list them: compare the whole table after the commit
            _merge(rows, {name: ALL})

    def _after_commit(self, session) -> None:
        rows = session.info.pop(KEY, None)
        if rows:
            self.q.put(rows)

    def _after_rollback(self, session) -> None:
        session.info.pop(KEY, None)

    # ---- the copying thread
    def _run(self) -> None:
        while True:
            try:
                items = [self.q.get(timeout=RETRY_S)]
            except queue.Empty:
                if self.missed:
                    self._copy({})
                continue
            while True:  # a burst of commits becomes one pass
                try:
                    items.append(self.q.get_nowait())
                except queue.Empty:
                    break
            batch: dict = {}
            for it in items:
                if it is not _STOP:
                    _merge(batch, it)
            try:
                if batch or self.missed:
                    self._copy(batch)
            finally:
                for _ in items:
                    self.q.task_done()
            if any(it is _STOP for it in items):
                return

    def _copy(self, batch: dict) -> None:
        if self.refused:
            return
        todo = _merge(_merge({}, self.missed), batch)
        try:
            if not self.checked:
                check_source(self.engine, self.store)
                self.checked = True
            r = copy(self.engine, self.store, todo)
        except Refused as e:
            self.refused, self.missed = str(e), {}
            log.error("DB copy to Mongo is off: %s", e)
            return
        except Exception as e:  # noqa: BLE001 - Mongo down or slow: keep the rows, try again later
            self.missed = todo
            self.stats["failed"] += 1
            self.stats["last_error"] = f"{type(e).__name__}: {e}"[:300]
            if not self.failing:
                log.warning("DB copy to Mongo failed, kept to retry: %s", self.stats["last_error"])
            self.failing = True
            return
        if self.failing:
            log.info("DB copy to Mongo is back")
        self.failing, self.missed = False, {}
        self.stats["written"] += r["written"]
        self.stats["removed"] += r["removed"]
        self.stats["last_copy"] = datetime.now().isoformat(timespec="seconds")

    # ---- control
    def drain(self) -> None:
        """Wait until every queued commit has been copied (or has failed and been kept)."""
        self.q.join()

    def retry(self) -> None:
        self.q.put({})

    def stop(self, timeout: float = 10) -> None:
        for name, fn in self._hooks:
            if event.contains(Session, name, fn):
                event.remove(Session, name, fn)
        if self._thread is not None:
            self.q.put(_STOP)
            self._thread.join(timeout)
            self._thread = None

    def status(self) -> dict:
        return {"on": True, "pending": self.q.qsize(), "refused": self.refused,
                "missed": {k: (v if v == ALL else len(v)) for k, v in self.missed.items()}, **self.stats}


_live: Mirror | None = None


def start(*, full_sync: bool = True) -> Mirror:
    """The server's copy (main.py, when DB_MIRROR=mongo). Never waits for Mongo: the client connects in the background
    and the first pass is the full sync."""
    global _live
    if _live is None:
        from app.db import engine
        from app.services import mongo

        _live = Mirror(engine, mongo.store())
        _live.install(full_sync=full_sync)
        log.info("DB copy to Mongo on (%s)", source(engine))
    return _live


def stop() -> None:
    global _live
    if _live is not None:
        _live.stop()
        _live = None


def status() -> dict:
    return _live.status() if _live is not None else {"on": False}


def main(argv: list[str]) -> int:
    import json

    from app.config import settings
    from app.db import engine
    from app.services import mongo

    cmd, flags = (argv[0] if argv else ""), set(argv[1:])
    if cmd not in ("init", "sync", "check", "status"):
        print("usage: python -m app.services.mirror init [--rebind] | sync | check | status")
        return 2
    st = mongo.store()
    st.ping()
    if cmd == "init":
        rs = mongo.init_replica_set()
        bound = check_source(engine, st, rebind="--rebind" in flags)
        idx = indexes()
        for name, cols in idx.items():
            st.index(name, cols)
        print(json.dumps({"replica_set": rs, "sqlite": source(engine), "bound": bound,
                          "indexes": sum(len(c) for c in idx.values())}))
        return 0
    if cmd == "status":
        meta = st.get_meta() or {}
        print(json.dumps({"sqlite": source(engine), "copies": meta.get("sqlite"), "since": str(meta.get("since")),
                          "documents": st.counts()}))
        return 0
    if cmd == "check" and st.get_meta() is None:
        print(json.dumps({"error": "this Mongo database is not bound to a SQLite file yet: run init"}))
        return 1
    check_source(engine, st)  # a refused copy stops here, before anything is compared or written
    r = sync(engine, st, write=(cmd == "sync"))
    print(json.dumps({"database": settings.mongo_db, **r}, indent=1))
    t = r["total"]
    return 1 if cmd == "check" and (t["missing"] or t["changed"] or t["extra"]) else 0


if __name__ == "__main__":
    import sys

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("pymongo").setLevel(logging.WARNING)
    sys.exit(main(sys.argv[1:]))
