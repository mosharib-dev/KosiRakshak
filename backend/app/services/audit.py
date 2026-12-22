import uuid

from sqlalchemy.orm import Session

from app.models.ops import AuditLog


def log_action(db: Session, actor_id: uuid.UUID | None, action: str, entity: str,
               entity_id: str | None = None, detail: dict | None = None) -> None:
    db.add(AuditLog(actor_id=actor_id, action=action, entity=entity, entity_id=entity_id, detail=detail))
