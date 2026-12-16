import json
from typing import Any, Dict, Optional
from sqlalchemy.orm import Session
from app.models.entities import PrivacyPolicy
from app.privacy.engine import ALL_PII_CATEGORIES, DEFAULT_ENTITY_WEIGHTS


def serialize_policy(policy: PrivacyPolicy) -> Dict[str, Any]:
    weights = dict(DEFAULT_ENTITY_WEIGHTS)
    if policy.weights_json:
        try:
            loaded = json.loads(policy.weights_json)
            for k, v in loaded.items():
                if k in DEFAULT_ENTITY_WEIGHTS and isinstance(v, (int, float)):
                    weights[k] = max(0, min(100, int(v)))
        except Exception:
            pass

    categories = list(ALL_PII_CATEGORIES)
    if policy.masked_categories_json:
        try:
            loaded_cats = json.loads(policy.masked_categories_json)
            if isinstance(loaded_cats, list):
                categories = [c for c in loaded_cats if c in ALL_PII_CATEGORIES]
        except Exception:
            pass

    return {
        "id": policy.id,
        "user_id": policy.user_id,
        "document_id": policy.document_id,
        "privacy_level": policy.privacy_level,
        "masking_enabled": policy.masking_enabled,
        "reversible_tokenization": policy.reversible_tokenization,
        "local_ai_only": policy.local_ai_only,
        "weights": weights,
        "masked_categories": categories,
        "created_at": policy.created_at,
    }


def get_or_create_global_policy(db: Session, user_id: int) -> PrivacyPolicy:
    policy = (
        db.query(PrivacyPolicy)
        .filter(PrivacyPolicy.user_id == user_id, PrivacyPolicy.document_id.is_(None))
        .order_by(PrivacyPolicy.id.desc())
        .first()
    )
    if policy is None:
        policy = PrivacyPolicy(
            user_id=user_id,
            document_id=None,
            privacy_level="medium",
            masking_enabled=True,
            reversible_tokenization=False,
            local_ai_only=True,
            weights_json=json.dumps(DEFAULT_ENTITY_WEIGHTS),
            masked_categories_json=json.dumps(
                ["EMAIL", "PHONE_NUMBER", "ADDRESS", "BANK_ACCOUNT", "GOVERNMENT_ID"]
            ),
        )
        db.add(policy)
        db.commit()
        db.refresh(policy)
    return policy


def resolve_effective_policy(
    db: Session, user_id: int, document_id: Optional[int] = None
) -> Dict[str, Any]:
    if document_id is not None:
        doc_policy = (
            db.query(PrivacyPolicy)
            .filter(PrivacyPolicy.user_id == user_id, PrivacyPolicy.document_id == document_id)
            .order_by(PrivacyPolicy.id.desc())
            .first()
        )
        if doc_policy is not None:
            return serialize_policy(doc_policy)
    global_policy = get_or_create_global_policy(db, user_id)
    return serialize_policy(global_policy)
