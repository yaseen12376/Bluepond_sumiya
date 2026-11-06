from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import AuditEvent, User


def record(db: Session, action: str, *, user: User | None = None, claim_id: str | None = None, entity: str | None = None,
           entity_id: str | None = None, before=None, after=None, reason: str | None = None, actor: str | None = None) -> None:
    """Append-only audit row (DB triggers reject UPDATE/DELETE). System actions use actor='system'."""
    db.add(AuditEvent(claim_id=claim_id, actor_id=user.id if user else None, actor_name=user.name if user else (actor or "System"),
                      actor_role=user.role if user else "system", action=action, entity=entity, entity_id=entity_id,
                      before=before, after=after, reason=reason))
