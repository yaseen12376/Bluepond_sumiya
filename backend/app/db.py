from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import String, TypeDecorator, create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

def _json_default(o):
    """Last line of defence for JSON columns: numpy values from OpenCV checks, Decimals kept exact as strings."""
    if hasattr(o, "tolist"):
        return o.tolist()
    if isinstance(o, Decimal):
        return str(o)
    if isinstance(o, (datetime, date)):
        return o.isoformat()
    raise TypeError(f"Object of type {type(o).__name__} is not JSON serializable")


engine = create_engine(settings.db_url, connect_args={"check_same_thread": False, "timeout": 30},
                       json_serializer=lambda o: json.dumps(o, default=_json_default))


@event.listens_for(engine, "connect")
def _pragma(conn, _):
    cur = conn.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA foreign_keys=ON")
    cur.close()


SessionLocal = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Money(TypeDecorator):
    """Decimal stored as exact text (SQLite has no decimal type). Never float."""
    impl = String(32)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        from app.money import q

        return None if value is None else str(q(Decimal(str(value))))

    def process_result_value(self, value, dialect):
        return None if value is None else Decimal(value)


def now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10].upper()}"


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


AUDIT_TRIGGERS = [
    "CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_events BEGIN SELECT RAISE(ABORT, 'audit_events is append-only'); END",
    "CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_events BEGIN SELECT RAISE(ABORT, 'audit_events is append-only'); END",
]


def init_db() -> None:
    from app import models  # noqa: F401  (register tables)

    Base.metadata.create_all(engine)
    with engine.begin() as c:
        _add_missing_columns(c)
        for t in AUDIT_TRIGGERS:
            c.execute(text(t))
    from app.migrate_v21 import migrate  # PRD v2.1 roles / stages / finding lifecycle, once per database

    with SessionLocal() as db:
        migrate(db)


def _add_missing_columns(conn) -> None:
    """create_all only makes new tables: add new nullable columns to existing SQLite tables (demo-grade migration)."""
    insp = inspect(conn)
    for table in Base.metadata.sorted_tables:
        if not insp.has_table(table.name):
            continue
        have = {c["name"] for c in insp.get_columns(table.name)}
        for col in table.columns:
            if col.name not in have and col.nullable and not col.primary_key:
                conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {col.type.compile(dialect=conn.dialect)}'))


def session() -> Session:
    return SessionLocal()
