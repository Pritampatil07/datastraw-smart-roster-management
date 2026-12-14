from sqlalchemy.orm import Session

from app.models import AuditLog


def audit(
    db: Session,
    *,
    entity: str,
    entity_id: str | int,
    action: str,
    old_values: dict | None = None,
    new_values: dict | None = None,
    changed_by: str = "Operations Manager",
) -> None:
    db.add(
        AuditLog(
            entity=entity,
            entity_id=str(entity_id),
            action=action,
            old_values=old_values,
            new_values=new_values,
            changed_by=changed_by,
        )
    )
