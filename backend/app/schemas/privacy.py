from datetime import datetime
from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class PrivacyPolicyUpdate(BaseModel):
    document_id: Optional[int] = None
    privacy_level: str = Field(default="medium", pattern=r"^(low|medium|high|custom)$")
    masking_enabled: bool = True
    reversible_tokenization: bool = False
    local_ai_only: bool = True
    weights: Optional[Dict[str, int]] = None
    masked_categories: Optional[List[str]] = None


class PrivacyPolicyOut(BaseModel):
    id: int
    user_id: int
    document_id: Optional[int] = None
    privacy_level: str
    masking_enabled: bool
    reversible_tokenization: bool
    local_ai_only: bool
    weights: Dict[str, int]
    masked_categories: List[str]
    created_at: datetime


class PrivacyAnalysisOut(BaseModel):
    document_id: int
    filename: str
    sensitivity_score: int
    privacy_level: str
    total_entities: int
    categories: Dict[str, int]
    masked_text: str
    original_text: Optional[str] = None
    recommendations: List[str]
    applied_policy: PrivacyPolicyOut
