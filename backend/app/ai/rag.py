import json
import time
from typing import List, Optional
from sqlalchemy.orm import Session
from app.ai.ollama_client import OllamaUnavailableError, generate_with_ollama
from app.ai.vector_store import search_user_chunks
from app.config import get_settings
from app.models.entities import ChatHistory, Document, User
from app.privacy.engine import get_privacy_engine
from app.schemas.chat import ChatResponse, SourceReference
from app.security.audit import record_audit_event
from app.utils.policy_helpers import resolve_effective_policy


SYSTEM_INSTRUCTIONS = (
    "You are a local privacy-aware document intelligence assistant. "
    "Answer strictly using the protected document excerpts provided below. "
    "Do not invent, extrapolate, or assume facts that are not explicitly present in the excerpts. "
    "If the excerpts do not contain enough information to answer, reply clearly: "
    "'The uploaded documents do not contain enough information to answer this question.' "
    "Redacted placeholders such as [EMAIL], [PHONE_NUMBER], [ADDRESS], [BANK_ACCOUNT], "
    "[GOVERNMENT_ID], and [NAME] represent protected sensitive data—keep them masked and never guess original values."
)


def run_rag_query(
    db: Session,
    user: User,
    question: str,
    document_ids: Optional[List[int]] = None,
    mode: str = "qa",
) -> ChatResponse:
    settings = get_settings()
    start_total = time.perf_counter()

    # Verify user-level document isolation
    user_docs = db.query(Document).filter(Document.user_id == user.id).all()
    owned_map = {d.id: d for d in user_docs}

    if document_ids:
        unauthorized = [doc_id for doc_id in document_ids if doc_id not in owned_map]
        if unauthorized:
            record_audit_event(
                db,
                user_id=user.id,
                action="UNAUTHORIZED_CHAT_DOCUMENT_ACCESS",
                document_id=unauthorized[0],
                status="denied",
                details=f"User attempted RAG query on unowned document IDs: {unauthorized}",
            )
            raise PermissionError("Access denied to one or more requested documents.")
        target_doc_ids = document_ids
    else:
        target_doc_ids = [d.id for d in user_docs if d.processing_status == "completed"]

    if not target_doc_ids:
        return ChatResponse(
            answer="No processed documents are available in your workspace yet. Upload a document first to query it.",
            model_used=settings.ollama_model,
            local_only=True,
            privacy_mode="medium",
            protected_context_applied=True,
            latency_ms=round((time.perf_counter() - start_total) * 1000.0, 2),
            ollama_available=True,
            sources=[],
        )

    # Resolve effective policy (specific document policy if single doc, else user global policy)
    policy_doc_id = target_doc_ids[0] if len(target_doc_ids) == 1 else None
    policy_cfg = resolve_effective_policy(db, user.id, policy_doc_id)

    retrieval_query = question
    if mode == "summarize" and len(question.strip()) < 12:
        retrieval_query = f"document summary overview key points {question}"
    elif mode == "extract" and len(question.strip()) < 12:
        retrieval_query = f"key facts dates amounts responsibilities {question}"

    retrieved = search_user_chunks(
        user_id=user.id,
        query=retrieval_query,
        allowed_document_ids=target_doc_ids,
        top_k=5,
    )

    if not retrieved:
        return ChatResponse(
            answer="No relevant document chunks were found for your query in the selected documents.",
            model_used=settings.ollama_model,
            local_only=True,
            privacy_mode=policy_cfg["privacy_level"],
            protected_context_applied=True,
            latency_ms=round((time.perf_counter() - start_total) * 1000.0, 2),
            ollama_available=True,
            sources=[],
        )

    engine = get_privacy_engine()
    sources: List[SourceReference] = []
    context_blocks: List[str] = []

    for meta, score in retrieved:
        doc_obj = owned_map.get(meta["document_id"])
        doc_policy = resolve_effective_policy(db, user.id, meta["document_id"])
        masked_chunk, _, _ = engine.apply_policy_to_text(
            meta["text"],
            policy_level=doc_policy["privacy_level"],
            masking_enabled=doc_policy["masking_enabled"],
            reversible_tokenization=doc_policy["reversible_tokenization"],
            custom_categories=doc_policy["masked_categories"],
            weights=doc_policy["weights"],
        )
        sources.append(
            SourceReference(
                document_id=meta["document_id"],
                filename=meta["filename"],
                page_number=meta["page_number"],
                chunk_index=meta["chunk_index"],
                relevance_score=score,
                masked_excerpt=masked_chunk[:360],
            )
        )
        doc_label = doc_obj.filename if doc_obj else meta["filename"]
        context_blocks.append(
            f"[Source: {doc_label} | Page {meta['page_number']} | Chunk {meta['chunk_index']}]\n{masked_chunk}"
        )

    # Also mask the user's question before sending to the LLM so user-entered PII isn't echoed raw
    masked_question, _, _ = engine.apply_policy_to_text(
        question,
        policy_level=policy_cfg["privacy_level"],
        masking_enabled=policy_cfg["masking_enabled"],
        reversible_tokenization=False,
        custom_categories=policy_cfg["masked_categories"],
        weights=policy_cfg["weights"],
    )

    task_prefix = {
        "qa": "Answer the user's question accurately using only the protected context below.",
        "summarize": "Provide a clear, structured summary based strictly on the protected context below.",
        "extract": "Extract the key structured facts, dates, metrics, and obligations from the protected context below.",
    }.get(mode, "Answer the user's question accurately using only the protected context below.")

    user_prompt = (
        f"{task_prefix}\n\n"
        f"PROTECTED DOCUMENT CONTEXT:\n"
        + "\n\n---\n\n".join(context_blocks)
        + f"\n\nUSER REQUEST:\n{masked_question}"
    )

    record_audit_event(
        db,
        user_id=user.id,
        action="PRIVACY_POLICY_APPLIED_FOR_RAG",
        document_id=policy_doc_id,
        status="success",
        details=(
            f"Applied policy='{policy_cfg['privacy_level']}', masking={policy_cfg['masking_enabled']}, "
            f"chunks={len(sources)}, mode={mode}."
        ),
    )

    ollama_available = True
    try:
        answer_text, _ = generate_with_ollama(SYSTEM_INSTRUCTIONS, user_prompt)
        status_flag = "success"
    except OllamaUnavailableError as exc:
        ollama_available = False
        answer_text = (
            f"Local AI Inference Unavailable: {exc} "
            f"Retrieval and privacy masking completed successfully across {len(sources)} protected chunk(s); "
            f"start Ollama with `{settings.ollama_model}` to generate the natural-language answer."
        )
        status_flag = "warning"

    total_ms = round((time.perf_counter() - start_total) * 1000.0, 2)

    history = ChatHistory(
        user_id=user.id,
        document_id=policy_doc_id,
        question=question,
        answer=answer_text,
        sources_json=json.dumps([s.model_dump() for s in sources]),
        privacy_mode=policy_cfg["privacy_level"],
        latency_ms=total_ms,
    )
    db.add(history)
    db.commit()

    record_audit_event(
        db,
        user_id=user.id,
        action="RAG_CHAT_QUERY",
        document_id=policy_doc_id,
        status=status_flag,
        details=f"RAG mode={mode}, sources={len(sources)}, latency_ms={total_ms}, ollama_available={ollama_available}.",
    )

    return ChatResponse(
        answer=answer_text,
        model_used=settings.ollama_model,
        local_only=True,
        privacy_mode=policy_cfg["privacy_level"],
        protected_context_applied=True,
        latency_ms=total_ms,
        ollama_available=ollama_available,
        sources=sources,
    )
