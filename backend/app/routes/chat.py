import json
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.ai.rag import run_rag_query
from app.database.session import get_db
from app.models.entities import ChatHistory, User
from app.schemas.chat import ChatHistoryOut, ChatRequest, ChatResponse, SourceReference
from app.security.audit import record_audit_event
from app.security.auth import get_current_user

router = APIRouter(prefix="/api/chat", tags=["AI Document Chat"])


@router.post("", response_model=ChatResponse)
def ask_documents(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return run_rag_query(
            db=db,
            user=current_user,
            question=payload.question,
            document_ids=payload.document_ids,
            mode=payload.mode,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))


@router.get("/history", response_model=List[ChatHistoryOut])
def get_chat_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(ChatHistory)
        .filter(ChatHistory.user_id == current_user.id)
        .order_by(ChatHistory.created_at.desc())
        .limit(50)
        .all()
    )
    results: List[ChatHistoryOut] = []
    for r in rows:
        sources: List[SourceReference] = []
        if r.sources_json:
            try:
                raw_sources = json.loads(r.sources_json)
                sources = [SourceReference(**item) for item in raw_sources]
            except Exception:
                sources = []
        results.append(
            ChatHistoryOut(
                id=r.id,
                document_id=r.document_id,
                question=r.question,
                answer=r.answer,
                sources=sources,
                privacy_mode=r.privacy_mode,
                latency_ms=r.latency_ms,
                created_at=r.created_at,
            )
        )
    return results


@router.delete("/history")
def clear_chat_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    deleted = db.query(ChatHistory).filter(ChatHistory.user_id == current_user.id).delete()
    db.commit()
    record_audit_event(
        db,
        user_id=current_user.id,
        action="CHAT_HISTORY_CLEARED",
        status="success",
        details=f"Cleared {deleted} chat history records.",
    )
    return {"deleted": deleted}
