from datetime import datetime
from typing import Dict, List, Optional
from pydantic import BaseModel


class AuditLogOut(BaseModel):
    id: int
    user_id: Optional[int] = None
    action: str
    document_id: Optional[int] = None
    timestamp: datetime
    status: str
    details: Optional[str] = None

    model_config = {"from_attributes": True}


class SecurityOverviewOut(BaseModel):
    encryption_algorithm: str
    encryption_configured: bool
    encrypted_documents_count: int
    total_documents_count: int
    failed_encryption_count: int
    unauthorized_attempts_count: int
    login_events: List[AuditLogOut]
    document_access_events: List[AuditLogOut]
    policy_decisions: List[AuditLogOut]
    unauthorized_events: List[AuditLogOut]
    audit_logs: List[AuditLogOut]


class EvaluationSampleRequest(BaseModel):
    include_rag_benchmark: bool = False


class EvaluationCaseResult(BaseModel):
    case_name: str
    expected_level: str
    predicted_level: str
    classification_correct: bool
    sensitivity_score: int
    precision: float
    recall: float
    f1_score: float
    true_positives: int
    false_positives: int
    false_negatives: int
    encryption_ms: float
    decryption_ms: float
    masking_reduction_ratio: float


class EvaluationReportOut(BaseModel):
    ran_at: datetime
    dataset_size: int
    pii_precision: float
    pii_recall: float
    pii_f1: float
    classification_accuracy: float
    avg_encryption_ms: float
    avg_decryption_ms: float
    avg_retrieval_relevance: float
    avg_ai_latency_ms: Optional[float] = None
    ollama_tested: bool
    ollama_status: str
    privacy_protection_comparison: Dict[str, float]
    cases: List[EvaluationCaseResult]
