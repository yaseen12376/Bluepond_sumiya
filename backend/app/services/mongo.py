"""MongoDB for the claims database (Track C step 2, 5 Dec 2026; meeting of 2 Dec: MongoDB / Azure DocumentDB, built on a
local stand-in first). services/mirror.py keeps a copy of every SQLite table here while SQLite stays the database the
app reads and writes (DB_MIRROR=mongo; "off", the default, never imports PyMongo).

- One collection per table, under the table's name; a row's primary key is the document's _id.
- Money is Mongo's exact decimal (Decimal128) through the codec below: never a float. Decimal128 refuses a value it
  cannot hold exactly instead of rounding it.
- Locally it is MongoDB Community 8.0 run as a one-machine replica set (scripts/mongo.cmd, then
  `python -m app.services.mirror init`), so a later step can use transactions; on Azure, MONGO_URL names Azure
  DocumentDB. Short timeouts: an unreachable store fails fast and the copy catches up later.

MongoStore is the handful of calls the copy makes. Tests put a dict-backed fake with the same methods in its place.
"""
from __future__ import annotations

import logging
import time
from decimal import Decimal

from app.config import settings

log = logging.getLogger("db.mongo")
META = "_mirror"  # the copy's own notes: which SQLite file it copies
CHUNK = 500
_client = None
_store = None


def codec_options():
    """Python Decimal <-> BSON Decimal128, both ways, for every collection the copy uses."""
    from bson.codec_options import CodecOptions, TypeCodec, TypeRegistry
    from bson.decimal128 import Decimal128

    class DecimalCodec(TypeCodec):
        python_type = Decimal
        bson_type = Decimal128

        def transform_python(self, value):
            return Decimal128(value)

        def transform_bson(self, value):
            return value.to_decimal()

    return CodecOptions(type_registry=TypeRegistry([DecimalCodec()]))  # tz_aware off: naive UTC, as SQLite holds them


def client():
    global _client
    if _client is None:
        from pymongo import MongoClient

        _client = MongoClient(settings.mongo_url, serverSelectionTimeoutMS=5000, connectTimeoutMS=5000,
                              socketTimeoutMS=60000, appname="claims-mirror")
    return _client


def store():
    """The copy's store (created on first use)."""
    global _store
    if _store is None:
        _store = MongoStore(client().get_database(settings.mongo_db, codec_options=codec_options()))
    return _store


def reset() -> None:
    """Forget the client (tests, or after the settings change)."""
    global _client, _store
    if _client is not None:
        _client.close()
    _client = _store = None


def _chunks(items: list, n: int = CHUNK):
    for i in range(0, len(items), n):
        yield items[i:i + n]


class MongoStore:
    def __init__(self, db):
        self.db = db

    def ping(self) -> None:
        self.db.client.admin.command("ping")

    def ids(self, coll: str) -> set:
        return {d["_id"] for d in self.db[coll].find({}, {"_id": 1})}

    def docs(self, coll: str, ids=None) -> dict:
        if ids is None:
            return {d["_id"]: d for d in self.db[coll].find({})}
        out = {}
        for part in _chunks(list(ids), 1000):
            out.update({d["_id"]: d for d in self.db[coll].find({"_id": {"$in": part}})})
        return out

    def put(self, coll: str, docs: list[dict]) -> int:
        """Whole documents, replaced or inserted by _id."""
        from pymongo import ReplaceOne

        n = 0
        for part in _chunks(docs):
            r = self.db[coll].bulk_write([ReplaceOne({"_id": d["_id"]}, d, upsert=True) for d in part], ordered=False)
            n += r.upserted_count + r.modified_count
        return n

    def add(self, coll: str, docs: list[dict]) -> int:
        """Insert only: a document that is already there is left exactly as it is (audit_events)."""
        from pymongo import UpdateOne

        n = 0
        for part in _chunks(docs):
            ops = [UpdateOne({"_id": d["_id"]}, {"$setOnInsert": {k: v for k, v in d.items() if k != "_id"}}, upsert=True)
                   for d in part]
            n += self.db[coll].bulk_write(ops, ordered=False).upserted_count
        return n

    def drop(self, coll: str, ids) -> int:
        n = 0
        for part in _chunks(list(ids), 1000):
            n += self.db[coll].delete_many({"_id": {"$in": part}}).deleted_count
        return n

    def get_meta(self) -> dict | None:
        return self.db[META].find_one({"_id": "source"})

    def set_meta(self, doc: dict) -> None:
        self.db[META].replace_one({"_id": "source"}, {**doc, "_id": "source"}, upsert=True)

    def index(self, coll: str, fields: list[str]) -> None:
        for f in fields:
            self.db[coll].create_index(f)

    def counts(self) -> dict[str, int]:
        return {n: self.db[n].estimated_document_count() for n in sorted(self.db.list_collection_names()) if n != META}


def init_replica_set(wait_s: float = 30) -> str:
    """Make the local server a one-machine replica set (once). Returns "initiated", "ready" or "standalone" (a server
    started without --replSet: the copy works, transactions do not)."""
    from pymongo.errors import OperationFailure

    admin = client().admin
    try:
        admin.command("replSetGetStatus")
        state = "ready"
    except OperationFailure as e:
        if e.code == 76:  # NoReplicationEnabled
            return "standalone"
        if e.code != 94:  # NotYetInitialized
            raise
        host, port = client().address
        admin.command("replSetInitiate", {"_id": "rs0", "members": [{"_id": 0, "host": f"{host}:{port}"}]})
        state = "initiated"
    end = time.monotonic() + wait_s
    while not admin.command("hello").get("isWritablePrimary"):
        if time.monotonic() > end:
            raise TimeoutError("the replica set did not elect a primary in time")
        time.sleep(0.5)
    return state
