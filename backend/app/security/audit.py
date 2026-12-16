from sqlalchemy.orm import Session
from app.models.entities import AuditLog


def record_audit_event(
    db: Session,
    *,
    user_id: int | None,
    action: str,
    status: str,
    document_id: int | None = None,
    details: str | None = None,
) -> AuditLog:
    """
    Records a security or privacy-policy audit event.
    Callers must never pass raw PII in `details`.
    """
    safe_details = (details or "")[:1000] if details else None
    entry = AuditLog(
        user_id=user_id,
        action=action,
        document_id=document_id,
        status=status,
        details=safe_details,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
