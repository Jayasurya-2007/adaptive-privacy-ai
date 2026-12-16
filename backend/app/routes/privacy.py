import json
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.document.extractor import extract_document_pages
from app.models.entities import Document, PrivacyPolicy, SensitiveEntity, User
from app.privacy.engine import (
    ALL_PII_CATEGORIES,
    DEFAULT_ENTITY_WEIGHTS,
    get_privacy_engine,
)
from app.schemas.privacy import (
    PrivacyAnalysisOut,
    PrivacyPolicyOut,
    PrivacyPolicyUpdate,
)
from app.security.audit import record_audit_event
from app.security.auth import get_current_user
from app.security.encryption import decrypt_bytes
from app.utils.policy_helpers import (
    get_or_create_global_policy,
    resolve_effective_policy,
    serialize_policy,
)

router = APIRouter(prefix="/api/privacy", tags=["Privacy Engine"])


@router.get("/policy", response_model=PrivacyPolicyOut)
def get_policy(
    document_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if document_id is not None:
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc or doc.user_id != current_user.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    data = resolve_effective_policy(db, current_user.id, document_id)
    return PrivacyPolicyOut(**data)


@router.put("/policy", response_model=PrivacyPolicyOut)
def update_policy(
    payload: PrivacyPolicyUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.document_id is not None:
        doc = db.query(Document).filter(Document.id == payload.document_id).first()
        if not doc or doc.user_id != current_user.id:
            record_audit_event(
                db,
                user_id=current_user.id,
                action="UNAUTHORIZED_POLICY_CHANGE",
                document_id=payload.document_id,
                status="denied",
                details="Attempted to update privacy policy for an unowned document.",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to document privacy policy.",
            )
        policy = (
            db.query(PrivacyPolicy)
            .filter(
                PrivacyPolicy.user_id == current_user.id,
                PrivacyPolicy.document_id == payload.document_id,
            )
            .first()
        )
        if policy is None:
            policy = PrivacyPolicy(user_id=current_user.id, document_id=payload.document_id)
            db.add(policy)
    else:
        policy = get_or_create_global_policy(db, current_user.id)

    clean_weights = dict(DEFAULT_ENTITY_WEIGHTS)
    if payload.weights:
        for k, v in payload.weights.items():
            if k in DEFAULT_ENTITY_WEIGHTS:
                clean_weights[k] = max(0, min(100, int(v)))

    engine = get_privacy_engine()
    if payload.privacy_level == "custom":
        categories = [c for c in (payload.masked_categories or []) if c in ALL_PII_CATEGORIES]
    else:
        categories = engine.resolve_masked_categories(
            payload.privacy_level, payload.masking_enabled, payload.masked_categories
        )

    policy.privacy_level = payload.privacy_level
    policy.masking_enabled = payload.masking_enabled
    policy.reversible_tokenization = payload.reversible_tokenization
    policy.local_ai_only = True  # Enforce local-only processing by default
    policy.weights_json = json.dumps(clean_weights)
    policy.masked_categories_json = json.dumps(categories)

    db.commit()
    db.refresh(policy)

    # Recalculate document sensitivity scores when global weights/policy change
    target_docs = (
        db.query(Document)
        .filter(
            Document.user_id == current_user.id,
            *( [Document.id == payload.document_id] if payload.document_id is not None else [] ),
        )
        .all()
    )
    for d in target_docs:
        if not d.encrypted_file_path or not Path(d.encrypted_file_path).exists():
            continue
        try:
            raw_bytes, _ = decrypt_bytes(
                Path(d.encrypted_file_path).read_bytes(),
                associated_data=f"user:{current_user.id}:file:{d.filename}".encode("utf-8"),
            )
            pages, _ = extract_document_pages(d.filename, raw_bytes)
            assessment = engine.assess_document(
                pages_text=[(p.page_number, p.text) for p in pages],
                weights=clean_weights,
                policy_level=policy.privacy_level,
                masking_enabled=policy.masking_enabled,
                reversible_tokenization=policy.reversible_tokenization,
                custom_masked_categories=categories,
            )
            d.sensitivity_score = assessment.sensitivity_score
            d.privacy_level = assessment.privacy_level
            d.masked_text_preview = assessment.masked_text[:15000]
            db.query(SensitiveEntity).filter(SensitiveEntity.document_id == d.id).delete()
            for ent in assessment.entities:
                db.add(
                    SensitiveEntity(
                        document_id=d.id,
                        entity_type=ent.entity_type,
                        confidence_score=ent.confidence_score,
                        masked_value=ent.masked_token,
                        weight=ent.weight,
                        page_number=ent.page_number,
                    )
                )
        except Exception:
            continue
    db.commit()

    record_audit_event(
        db,
        user_id=current_user.id,
        action="PRIVACY_POLICY_UPDATED",
        document_id=payload.document_id,
        status="success",
        details=(
            f"Updated policy: mode={policy.privacy_level}, masking={policy.masking_enabled}, "
            f"reversible={policy.reversible_tokenization}, local_only={policy.local_ai_only}."
        ),
    )

    return PrivacyPolicyOut(**serialize_policy(policy))


@router.get("/analysis/{doc_id}", response_model=PrivacyAnalysisOut)
def analyze_document_privacy(
    doc_id: int,
    include_original: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    if doc.user_id != current_user.id:
        record_audit_event(
            db,
            user_id=current_user.id,
            action="UNAUTHORIZED_PRIVACY_ANALYSIS",
            document_id=doc_id,
            status="denied",
            details=f"User '{current_user.username}' attempted unauthorized privacy analysis on doc #{doc_id}.",
        )
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    if not doc.encrypted_file_path or not Path(doc.encrypted_file_path).exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Encrypted document file missing.")

    raw_bytes, _ = decrypt_bytes(
        Path(doc.encrypted_file_path).read_bytes(),
        associated_data=f"user:{current_user.id}:file:{doc.filename}".encode("utf-8"),
    )
    pages, _ = extract_document_pages(doc.filename, raw_bytes)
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
    original_text = "\n\n".join(p.text for p in pages) if include_original else None

    record_audit_event(
        db,
        user_id=current_user.id,
        action="PRIVACY_ANALYSIS_VIEWED",
        document_id=doc.id,
        status="success",
        details=f"Analyzed doc #{doc.id} (score={assessment.sensitivity_score}, include_original={include_original}).",
    )

    return PrivacyAnalysisOut(
        document_id=doc.id,
        filename=doc.filename,
        sensitivity_score=assessment.sensitivity_score,
        privacy_level=assessment.privacy_level,
        total_entities=len(assessment.entities),
        categories=assessment.category_counts,
        masked_text=assessment.masked_text,
        original_text=original_text,
        recommendations=assessment.recommendations,
        applied_policy=PrivacyPolicyOut(**policy_cfg),
    )
