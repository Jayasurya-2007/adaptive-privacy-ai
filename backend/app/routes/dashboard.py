from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.ai.ollama_client import check_ollama_status
from app.database.session import get_db
from app.models.entities import AuditLog, Document, SensitiveEntity, User
from app.privacy.engine import ALL_PII_CATEGORIES
from app.security.auth import get_current_user
from app.security.encryption import verify_aes_configuration

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("")
def get_dashboard_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    docs = (
        db.query(Document)
        .filter(Document.user_id == current_user.id)
        .order_by(Document.uploaded_at.desc())
        .all()
    )
    doc_ids = [d.id for d in docs]

    low_count = sum(1 for d in docs if d.privacy_level == "low")
    medium_count = sum(1 for d in docs if d.privacy_level == "medium")
    high_count = sum(1 for d in docs if d.privacy_level == "high")

    entity_breakdown = {cat: 0 for cat in ALL_PII_CATEGORIES}
    total_entities = 0
    if doc_ids:
        entities = db.query(SensitiveEntity).filter(SensitiveEntity.document_id.in_(doc_ids)).all()
        total_entities = len(entities)
        for ent in entities:
            entity_breakdown[ent.entity_type] = entity_breakdown.get(ent.entity_type, 0) + 1

    recent_docs = [
        {
            "id": d.id,
            "filename": d.filename,
            "sensitivity_score": d.sensitivity_score,
            "privacy_level": d.privacy_level,
            "encryption_status": d.encryption_status,
            "processing_status": d.processing_status,
            "uploaded_at": d.uploaded_at,
        }
        for d in docs[:6]
    ]

    recent_events = (
        db.query(AuditLog)
        .filter(AuditLog.user_id == current_user.id)
        .order_by(AuditLog.timestamp.desc())
        .limit(8)
        .all()
    )

    ollama_status = check_ollama_status()
    aes_status = verify_aes_configuration()

    return {
        "total_documents": len(docs),
        "sensitivity_counts": {
            "low": low_count,
            "medium": medium_count,
            "high": high_count,
        },
        "total_sensitive_entities": total_entities,
        "entity_breakdown": entity_breakdown,
        "recent_documents": recent_docs,
        "recent_security_events": [
            {
                "id": ev.id,
                "action": ev.action,
                "document_id": ev.document_id,
                "status": ev.status,
                "timestamp": ev.timestamp,
                "details": ev.details,
            }
            for ev in recent_events
        ],
        "ai_status": ollama_status,
        "encryption_status": aes_status,
    }
