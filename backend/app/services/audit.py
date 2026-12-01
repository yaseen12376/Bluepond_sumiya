from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar

from sqlalchemy.orm import Session

from app.models import AuditEvent, User, stage_key as _stage_key

# the processing job (or request) an event happened under: PRD v2.1 §15.4 correlation / job id
CORRELATION: ContextVar[str | None] = ContextVar("audit_correlation", default=None)


@contextmanager
def correlate(cid: str | None):
    tok = CORRELATION.set(cid)
    try:
        yield
    finally:
        CORRELATION.reset(tok)


def record(db: Session, action: str, *, user: User | None = None, claim_id: str | None = None, entity: str | None = None,
           entity_id: str | None = None, before=None, after=None, reason: str | None = None, actor: str | None = None,
           stage_key: str | None = None, model: str | None = None, rule_version: str | None = None,
           config_version: str | None = None, source_ref: dict | None = None, finding_id: str | None = None,
           correlation_id: str | None = None) -> None:
    """Append-only audit row (DB triggers reject UPDATE/DELETE). System actions use actor='system'. The provenance
    fields (stage, model, rule/config version, source, finding, job) are optional; a stage entity carries its key."""
    if stage_key is None and entity == "stage":
        stage_key = entity_id
    db.add(AuditEvent(claim_id=claim_id, actor_id=user.id if user else None, actor_name=user.name if user else (actor or "System"),
                      actor_role=user.role if user else "system", action=action, entity=entity, entity_id=entity_id,
                      before=before, after=after, reason=reason, actor_type="user" if user else "system",
                      stage_key=_stage_key(stage_key), model=model, rule_version=rule_version, config_version=config_version,
                      source_ref=source_ref, finding_id=finding_id, correlation_id=correlation_id or CORRELATION.get()))
