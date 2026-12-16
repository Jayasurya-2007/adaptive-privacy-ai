from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models.entities import AuditLog, Document, User
from app.schemas.security import AuditLogOut, SecurityOverviewOut
from app.security.auth import get_current_user
from app.security.encryption import verify_aes_configuration

router = APIRouter(prefix="/api/security", tags=["Security Center"])


@router.get("/overview", response_model=SecurityOverviewOut)
def get_security_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    aes_info = verify_aes_configuration()
    docs = db.query(Document).filter(Document.user_id == current_user.id).all()
    encrypted_count = sum(1 for d in docs if d.encryption_status == "encrypted")
    failed_enc_count = sum(1 for d in docs if d.encryption_status != "encrypted")

    log_query = db.query(AuditLog)
    if current_user.role != "admin":
        log_query = log_query.filter(AuditLog.user_id == current_user.id)

    all_logs = log_query.order_by(AuditLog.timestamp.desc()).limit(100).all()

    login_events = [
        l for l in all_logs if l.action in {"USER_LOGIN", "USER_LOGIN_FAILED", "USER_LOGOUT", "USER_REGISTERED"}
    ]
    doc_access_events = [
        l
        for l in all_logs
        if l.action
        in {
            "DOCUMENT_UPLOADED_AND_ENCRYPTED",
            "DOCUMENT_METADATA_ACCESSED",
            "DOCUMENT_PREVIEW_MASKED",
            "DOCUMENT_PREVIEW_ORIGINAL",
            "DOCUMENT_DELETED_AND_REVOKED",
            "RAG_CHAT_QUERY",
        }
    ]
    policy_decisions = [
        l
        for l in all_logs
        if l.action in {"PRIVACY_POLICY_UPDATED", "PRIVACY_POLICY_APPLIED_FOR_RAG", "PRIVACY_ANALYSIS_VIEWED"}
    ]
    unauthorized_events = [
        l for l in all_logs if l.status == "denied" or "UNAUTHORIZED" in l.action
    ]

    return SecurityOverviewOut(
        encryption_algorithm=aes_info["algorithm"],
        encryption_configured=aes_info["configured"],
        encrypted_documents_count=encrypted_count,
        total_documents_count=len(docs),
        failed_encryption_count=failed_enc_count,
        unauthorized_attempts_count=len(unauthorized_events),
        login_events=[AuditLogOut.model_validate(x) for x in login_events[:25]],
        document_access_events=[AuditLogOut.model_validate(x) for x in doc_access_events[:25]],
        policy_decisions=[AuditLogOut.model_validate(x) for x in policy_decisions[:25]],
        unauthorized_events=[AuditLogOut.model_validate(x) for x in unauthorized_events[:25]],
        audit_logs=[AuditLogOut.model_validate(x) for x in all_logs],
    )
