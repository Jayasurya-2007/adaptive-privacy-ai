from pathlib import Path
from typing import List
import uuid
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.ai.vector_store import index_document_chunks, remove_document_vectors
from app.config import BASE_DIR, get_settings
from app.database.session import get_db
from app.document.extractor import (
    DocumentExtractionError,
    chunk_pages,
    extract_document_pages,
    validate_upload_file,
)
from app.models.entities import Document, SensitiveEntity, User
from app.privacy.engine import get_privacy_engine
from app.schemas.document import (
    DocumentDetailOut,
    DocumentOut,
    DocumentPreviewOut,
    SensitiveEntityOut,
)
from app.security.audit import record_audit_event
from app.security.auth import get_current_user
from app.security.encryption import AESCipherError, decrypt_bytes, encrypt_bytes
from app.utils.policy_helpers import resolve_effective_policy

router = APIRouter(prefix="/api/documents", tags=["Documents"])

SAMPLE_FILES = {
    "public": "01_public_cloud_computing_overview.txt",
    "resume": "02_synthetic_resume_alex_mercer.txt",
    "bank": "03_synthetic_bank_statement.txt",
}


class SampleImportRequest(BaseModel):
    sample_key: str


def _get_owned_document(db: Session, user: User, doc_id: int) -> Document:
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    if doc.user_id != user.id:
        record_audit_event(
            db,
            user_id=user.id,
            action="UNAUTHORIZED_DOCUMENT_ACCESS",
            document_id=doc_id,
            status="denied",
            details=f"User '{user.username}' attempted unauthorized access to document #{doc_id}.",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this document.",
        )
    return doc


def _process_and_store_document(
    db: Session,
    user: User,
    filename: str,
    content_type: str,
    payload: bytes,
) -> Document:
    settings = get_settings()
    try:
        safe_name, _ = validate_upload_file(filename, content_type, payload)
        pages, ocr_warning = extract_document_pages(safe_name, payload)
    except DocumentExtractionError as exc:
        record_audit_event(
            db,
            user_id=user.id,
            action="DOCUMENT_UPLOAD_FAILED",
            status="failed",
            details=f"Validation/extraction error for '{filename}': {exc}",
        )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    # Encrypt original document bytes before persisting to disk
    upload_dir = Path(settings.upload_dir) / f"user_{user.id}"
    upload_dir.mkdir(parents=True, exist_ok=True)
    enc_filename = f"{uuid.uuid4().hex}_{safe_name}.enc"
    enc_path = upload_dir / enc_filename

    try:
        encrypted_blob, enc_ms = encrypt_bytes(
            payload,
            associated_data=f"user:{user.id}:file:{safe_name}".encode("utf-8"),
        )
        enc_path.write_bytes(encrypted_blob)
    except (AESCipherError, OSError) as exc:
        record_audit_event(
            db,
            user_id=user.id,
            action="DOCUMENT_ENCRYPTION_FAILED",
            status="failed",
            details=f"AES-256 encryption failed for '{safe_name}': {exc}",
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Document encryption failed; file was not stored. ({exc})",
        )

    # Apply Adaptive Privacy Engine using user's configured weights and default policy
    policy_cfg = resolve_effective_policy(db, user.id, None)
    privacy_engine = get_privacy_engine()
    assessment = privacy_engine.assess_document(
        pages_text=[(p.page_number, p.text) for p in pages],
        weights=policy_cfg["weights"],
        policy_level=policy_cfg["privacy_level"],
        masking_enabled=policy_cfg["masking_enabled"],
        reversible_tokenization=policy_cfg["reversible_tokenization"],
        custom_masked_categories=policy_cfg["masked_categories"],
    )

    doc = Document(
        user_id=user.id,
        filename=safe_name,
        content_type=content_type or "application/octet-stream",
        file_size=len(payload),
        encrypted_file_path=str(enc_path),
        encryption_status="encrypted",
        sensitivity_score=assessment.sensitivity_score,
        privacy_level=assessment.privacy_level,
        processing_status="completed",
        page_count=len(pages),
        chunk_count=0,
        masked_text_preview=assessment.masked_text[:15000],
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    # Store only masked tokens and metadata in SensitiveEntities (never raw PII)
    for ent in assessment.entities:
        db.add(
            SensitiveEntity(
                document_id=doc.id,
                entity_type=ent.entity_type,
                confidence_score=ent.confidence_score,
                masked_value=ent.masked_token,
                weight=ent.weight,
                page_number=ent.page_number,
            )
        )

    # Chunk and index embeddings locally in FAISS
    chunks = chunk_pages(pages)
    indexed_count = index_document_chunks(user.id, doc.id, doc.filename, chunks)
    doc.chunk_count = indexed_count
    db.commit()
    db.refresh(doc)

    record_audit_event(
        db,
        user_id=user.id,
        action="DOCUMENT_UPLOADED_AND_ENCRYPTED",
        document_id=doc.id,
        status="success",
        details=(
            f"Uploaded '{doc.filename}' ({doc.file_size} bytes), AES-256-GCM encrypted in {enc_ms} ms, "
            f"chunks={indexed_count}, score={doc.sensitivity_score} ({doc.privacy_level}), "
            f"entities={len(assessment.entities)}, ocr_warning={ocr_warning}."
        ),
    )
    return doc


def _to_doc_out(doc: Document) -> DocumentOut:
    return DocumentOut(
        id=doc.id,
        filename=doc.filename,
        content_type=doc.content_type,
        file_size=doc.file_size,
        encryption_status=doc.encryption_status,
        sensitivity_score=doc.sensitivity_score,
        privacy_level=doc.privacy_level,
        processing_status=doc.processing_status,
        page_count=doc.page_count,
        chunk_count=doc.chunk_count,
        uploaded_at=doc.uploaded_at,
        entity_count=len(doc.sensitive_entities),
    )


@router.get("", response_model=List[DocumentOut])
def list_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    docs = (
        db.query(Document)
        .filter(Document.user_id == current_user.id)
        .order_by(Document.uploaded_at.desc())
        .all()
    )
    return [_to_doc_out(d) for d in docs]


@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    payload = await file.read()
    doc = _process_and_store_document(
        db=db,
        user=current_user,
        filename=file.filename or "document.txt",
        content_type=file.content_type or "application/octet-stream",
        payload=payload,
    )
    return _to_doc_out(doc)


@router.post("/import-sample", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def import_sample_document(
    req: SampleImportRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sample_filename = SAMPLE_FILES.get(req.sample_key)
    if not sample_filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown sample key '{req.sample_key}'. Valid keys: {list(SAMPLE_FILES.keys())}.",
        )
    sample_path = BASE_DIR.parent / "sample_data" / sample_filename
    if not sample_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Sample file '{sample_filename}' was not found on disk.",
        )
    payload = sample_path.read_bytes()
    doc = _process_and_store_document(
        db=db,
        user=current_user,
        filename=sample_filename,
        content_type="text/plain",
        payload=payload,
    )
    return _to_doc_out(doc)


@router.get("/{doc_id}", response_model=DocumentDetailOut)
def get_document_detail(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = _get_owned_document(db, current_user, doc_id)
    breakdown: dict[str, int] = {}
    for ent in doc.sensitive_entities:
        breakdown[ent.entity_type] = breakdown.get(ent.entity_type, 0) + 1

    engine = get_privacy_engine()
    recs = engine._build_recommendations(doc.sensitivity_score, doc.privacy_level, breakdown)

    record_audit_event(
        db,
        user_id=current_user.id,
        action="DOCUMENT_METADATA_ACCESSED",
        document_id=doc.id,
        status="success",
        details=f"Viewed metadata & sensitivity breakdown for '{doc.filename}'.",
    )

    return DocumentDetailOut(
        **_to_doc_out(doc).model_dump(),
        masked_text_preview=doc.masked_text_preview,
        entities=[SensitiveEntityOut.model_validate(e) for e in doc.sensitive_entities],
        entity_breakdown=breakdown,
        recommendations=recs,
    )


@router.get("/{doc_id}/preview", response_model=DocumentPreviewOut)
def preview_document(
    doc_id: int,
    reveal_original: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = _get_owned_document(db, current_user, doc_id)
    if not doc.encrypted_file_path or not Path(doc.encrypted_file_path).exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Encrypted document payload is missing from storage.",
        )

    try:
        encrypted_blob = Path(doc.encrypted_file_path).read_bytes()
        raw_bytes, dec_ms = decrypt_bytes(
            encrypted_blob,
            associated_data=f"user:{current_user.id}:file:{doc.filename}".encode("utf-8"),
        )
        pages, _ = extract_document_pages(doc.filename, raw_bytes)
    except (AESCipherError, DocumentExtractionError) as exc:
        record_audit_event(
            db,
            user_id=current_user.id,
            action="DOCUMENT_DECRYPTION_FAILED",
            document_id=doc.id,
            status="failed",
            details=f"Decryption failed during preview: {exc}",
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to decrypt document for preview: {exc}",
        )

    policy_cfg = resolve_effective_policy(db, current_user.id, doc.id)
    engine = get_privacy_engine()
    assessment = engine.assess_document(
        pages_text=[(p.page_number, p.text) for p in pages],
        weights=policy_cfg["weights"],
        policy_level=policy_cfg["privacy_level"],
        masking_enabled=policy_cfg["masking_enabled"],
        reversible_tokenization=policy_cfg["reversible_tokenization"],
        custom_masked_categories=policy_cfg["masked_categories"],
    )
    original_full = "\n\n".join(p.text for p in pages)

    record_audit_event(
        db,
        user_id=current_user.id,
        action="DOCUMENT_PREVIEW_ORIGINAL" if reveal_original else "DOCUMENT_PREVIEW_MASKED",
        document_id=doc.id,
        status="success",
        details=f"Decrypted in {dec_ms} ms; policy={policy_cfg['privacy_level']}; reveal_original={reveal_original}.",
    )

    return DocumentPreviewOut(
        id=doc.id,
        filename=doc.filename,
        privacy_level=doc.privacy_level,
        sensitivity_score=doc.sensitivity_score,
        masked_text=assessment.masked_text,
        original_text=original_full if reveal_original else None,
        can_view_original=True,
        entity_count=len(assessment.entities),
    )


@router.delete("/{doc_id}")
def delete_document(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = _get_owned_document(db, current_user, doc_id)
    filename = doc.filename

    # 1. Remove encrypted file on disk
    if doc.encrypted_file_path:
        enc_path = Path(doc.encrypted_file_path)
        if enc_path.exists():
            enc_path.unlink()

    # 2. Revoke and purge associated FAISS vector embeddings & encrypted chunk store
    removed_vectors = remove_document_vectors(current_user.id, doc.id)

    # 3. Delete document record (cascades SensitiveEntities & doc PrivacyPolicies)
    db.delete(doc)
    db.commit()

    record_audit_event(
        db,
        user_id=current_user.id,
        action="DOCUMENT_DELETED_AND_REVOKED",
        document_id=doc_id,
        status="success",
        details=f"Deleted encrypted file '{filename}' and purged {removed_vectors} FAISS vector chunks.",
    )
    return {
        "status": "deleted",
        "document_id": doc_id,
        "purged_vector_chunks": removed_vectors,
    }
