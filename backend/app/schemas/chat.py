from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    document_ids: Optional[List[int]] = None
    mode: str = Field(default="qa", pattern=r"^(qa|summarize|extract)$")


class SourceReference(BaseModel):
    document_id: int
    filename: str
    page_number: int
    chunk_index: int
    relevance_score: float
    masked_excerpt: str


class ChatResponse(BaseModel):
    answer: str
    model_used: str
    local_only: bool
    privacy_mode: str
    protected_context_applied: bool
    latency_ms: float
    ollama_available: bool
    sources: List[SourceReference]


class ChatHistoryOut(BaseModel):
    id: int
    document_id: Optional[int] = None
    question: str
    answer: str
    sources: List[SourceReference] = []
    privacy_mode: str
    latency_ms: float
    created_at: datetime
