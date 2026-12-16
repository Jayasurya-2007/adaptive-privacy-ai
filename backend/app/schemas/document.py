from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel


class SensitiveEntityOut(BaseModel):
    id: int
    entity_type: str
    confidence_score: float
    masked_value: str
    weight: int
    page_number: int

    model_config = {"from_attributes": True}


class DocumentOut(BaseModel):
    id: int
    filename: str
    content_type: str
    file_size: int
    encryption_status: str
    sensitivity_score: int
    privacy_level: str
    processing_status: str
    page_count: int
    chunk_count: int
    uploaded_at: datetime
    entity_count: int = 0

    model_config = {"from_attributes": True}


class DocumentDetailOut(DocumentOut):
    masked_text_preview: Optional[str] = None
    entities: List[SensitiveEntityOut] = []
    entity_breakdown: dict[str, int] = {}
    recommendations: List[str] = []


class DocumentPreviewOut(BaseModel):
    id: int
    filename: str
    privacy_level: str
    sensitivity_score: int
    masked_text: str
    original_text: Optional[str] = None
    can_view_original: bool = False
    entity_count: int
