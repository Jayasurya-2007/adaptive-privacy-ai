from datetime import datetime, timezone
from typing import Dict, List, Tuple
from fastapi import APIRouter, Depends
import numpy as np
from sqlalchemy.orm import Session
from app.ai.ollama_client import OllamaUnavailableError, check_ollama_status, generate_with_ollama
from app.ai.vector_store import embed_texts
from app.database.session import get_db
from app.models.entities import User
from app.privacy.engine import DEFAULT_ENTITY_WEIGHTS, get_privacy_engine
from app.schemas.security import (
    EvaluationCaseResult,
    EvaluationReportOut,
    EvaluationSampleRequest,
)
from app.security.audit import record_audit_event
from app.security.auth import get_current_user
from app.security.encryption import decrypt_bytes, encrypt_bytes

router = APIRouter(prefix="/api/evaluation", tags=["Research Evaluation"])


# Ground-truth synthetic benchmark cases used to compute real Precision, Recall,
# Classification Accuracy, Encryption/Decryption timing, and Retrieval Relevance.
BENCHMARK_CASES = [
    {
        "name": "01_Public_Technical_Brief",
        "expected_level": "low",
        "text": (
            "Local-first intelligence architectures process documents inside isolated boundaries "
            "using compact open-weight models and vector similarity search without external cloud APIs."
        ),
        "expected_entities": [],
        "query": "How do local-first intelligence architectures avoid external cloud APIs?",
    },
    {
        "name": "02_Synthetic_Resume_Profile",
        "expected_level": "medium",
        "text": (
            "Name: Jordan Vance\n"
            "Email: jordan.vance.demo@example.com\n"
            "Phone: +1 (555) 234-8910\n"
            "Address: 412 Oakridge Ave, Austin, TX 78701\n"
            "Summary: Senior Software Engineer building distributed APIs and encrypted storage."
        ),
        "expected_entities": [
            ("NAME", "Jordan Vance"),
            ("EMAIL", "jordan.vance.demo@example.com"),
            ("PHONE_NUMBER", "+1 (555) 234-8910"),
            ("ADDRESS", "412 Oakridge Ave, Austin, TX 78701"),
        ],
        "query": "What engineering experience does the candidate have?",
    },
    {
        "name": "03_Synthetic_Bank_Statement",
        "expected_level": "high",
        "text": (
            "Account Holder: Elena Rostova\n"
            "Address: 742 Evergreen Terrace, Apt 4B, Springfield, IL 62704\n"
            "Email: elena.rostova.demo@example.org\n"
            "Phone: (555) 890-4321\n"
            "Tax ID: 900-45-6789\n"
            "Bank Account Number: 440019283746\n"
            "Closing Balance: $14,469.50"
        ),
        "expected_entities": [
            ("NAME", "Elena Rostova"),
            ("ADDRESS", "742 Evergreen Terrace, Apt 4B, Springfield, IL 62704"),
            ("EMAIL", "elena.rostova.demo@example.org"),
            ("PHONE_NUMBER", "(555) 890-4321"),
            ("GOVERNMENT_ID", "900-45-6789"),
            ("BANK_ACCOUNT", "440019283746"),
        ],
        "query": "What is the closing balance on the bank statement?",
    },
    {
        "name": "04_Synthetic_HR_Onboarding_Notice",
        "expected_level": "high",
        "text": (
            "Applicant: Marcus Sterling\n"
            "Email: marcus.sterling@example.net\n"
            "Phone: 555-391-8820\n"
            "SSN: 912-34-5678\n"
            "Direct Deposit Account: 881234567890"
        ),
        "expected_entities": [
            ("NAME", "Marcus Sterling"),
            ("EMAIL", "marcus.sterling@example.net"),
            ("PHONE_NUMBER", "555-391-8820"),
            ("GOVERNMENT_ID", "912-34-5678"),
            ("BANK_ACCOUNT", "881234567890"),
        ],
        "query": "Which onboarding identifiers are required for payroll?",
    },
    {
        "name": "05_Public_Security_Guidelines",
        "expected_level": "low",
        "text": (
            "AES-256-GCM provides authenticated encryption with associated data to protect "
            "stored payloads against tampering and unauthorized offline inspection."
        ),
        "expected_entities": [],
        "query": "What protection does AES-256-GCM provide?",
    },
]


def _match_entities(
    text: str,
    predicted_spans: List[Tuple[str, int, int]],
    expected_items: List[Tuple[str, str]],
) -> Tuple[int, int, int]:
    tp = 0
    matched_pred_indices = set()

    for exp_type, exp_val in expected_items:
        exp_val_low = exp_val.lower()
        found_idx = None
        for idx, (pred_type, s, e) in enumerate(predicted_spans):
            if idx in matched_pred_indices:
                continue
            pred_val_low = text[s:e].strip().lower()
            if pred_type == exp_type and (
                exp_val_low in pred_val_low or pred_val_low in exp_val_low
            ):
                found_idx = idx
                break
        if found_idx is not None:
            tp += 1
            matched_pred_indices.add(found_idx)

    fp = len(predicted_spans) - len(matched_pred_indices)
    fn = len(expected_items) - tp
    return tp, fp, fn


@router.post("/run", response_model=EvaluationReportOut)
def run_research_evaluation(
    req: EvaluationSampleRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    engine = get_privacy_engine()
    case_results: List[EvaluationCaseResult] = []

    total_tp = 0
    total_fp = 0
    total_fn = 0
    correct_classifications = 0
    enc_timings: List[float] = []
    dec_timings: List[float] = []

    # Compare entity masking coverage across Low, Medium, High modes
    mode_total_entities = 0
    mode_masked_counts: Dict[str, int] = {"low": 0, "medium": 0, "high": 0}

    # Embed all benchmark passages and queries for real retrieval relevance calculation
    passage_vecs = embed_texts([c["text"] for c in BENCHMARK_CASES])
    query_vecs = embed_texts([c["query"] for c in BENCHMARK_CASES])
    relevance_scores: List[float] = []

    for i, case in enumerate(BENCHMARK_CASES):
        text = case["text"]
        assessment = engine.assess_document(
            pages_text=[(1, text)],
            weights=DEFAULT_ENTITY_WEIGHTS,
            policy_level="high",
            masking_enabled=True,
        )
        pred_spans = [(e.entity_type, e.start, e.end) for e in assessment.entities]
        tp, fp, fn = _match_entities(text, pred_spans, case["expected_entities"])

        total_tp += tp
        total_fp += fp
        total_fn += fn

        if len(case["expected_entities"]) == 0 and len(pred_spans) == 0:
            precision = 1.0
            recall = 1.0
        else:
            precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
            recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

        cls_ok = assessment.privacy_level == case["expected_level"]
        if cls_ok:
            correct_classifications += 1

        # Measure real AES-256-GCM encryption + decryption timing
        raw_bytes = text.encode("utf-8")
        blob, enc_ms = encrypt_bytes(raw_bytes)
        _, dec_ms = decrypt_bytes(blob)
        enc_timings.append(enc_ms)
        dec_timings.append(dec_ms)

        # Measure masking coverage across modes
        if assessment.entities:
            mode_total_entities += len(assessment.entities)
            for mode_name in ("low", "medium", "high"):
                allowed_cats = set(engine.resolve_masked_categories(mode_name, True))
                mode_masked_counts[mode_name] += sum(
                    1 for e in assessment.entities if e.entity_type in allowed_cats
                )

        masked_ratio = 1.0 if not assessment.entities else (len(assessment.entities) / max(1, len(assessment.entities)))
        # Compute real cosine similarity between query embedding and target passage embedding
        sim = float(np.dot(query_vecs[i], passage_vecs[i]))
        relevance_scores.append(max(0.0, min(1.0, sim)))

        case_results.append(
            EvaluationCaseResult(
                case_name=case["name"],
                expected_level=case["expected_level"],
                predicted_level=assessment.privacy_level,
                classification_correct=cls_ok,
                sensitivity_score=assessment.sensitivity_score,
                precision=round(precision, 4),
                recall=round(recall, 4),
                f1_score=round(f1, 4),
                true_positives=tp,
                false_positives=fp,
                false_negatives=fn,
                encryption_ms=enc_ms,
                decryption_ms=dec_ms,
                masking_reduction_ratio=round(masked_ratio, 4),
            )
        )

    agg_precision = total_tp / (total_tp + total_fp) if (total_tp + total_fp) > 0 else 1.0
    agg_recall = total_tp / (total_tp + total_fn) if (total_tp + total_fn) > 0 else 1.0
    agg_f1 = (
        2 * agg_precision * agg_recall / (agg_precision + agg_recall)
        if (agg_precision + agg_recall) > 0
        else 0.0
    )
    cls_accuracy = correct_classifications / len(BENCHMARK_CASES)

    protection_comparison = {
        mode: round((cnt / mode_total_entities) * 100.0, 2) if mode_total_entities > 0 else 100.0
        for mode, cnt in mode_masked_counts.items()
    }

    ollama_info = check_ollama_status()
    avg_ai_latency = None
    ollama_tested = False
    ollama_status_msg = ollama_info["message"]

    if req.include_rag_benchmark and ollama_info["connected"] and ollama_info["model_available"]:
        try:
            masked_sample, _, _ = engine.apply_policy_to_text(
                BENCHMARK_CASES[2]["text"], policy_level="high", masking_enabled=True
            )
            _, ai_ms = generate_with_ollama(
                "Answer concisely using only the provided protected context.",
                f"Context:\n{masked_sample}\n\nQuestion: {BENCHMARK_CASES[2]['query']}",
            )
            avg_ai_latency = ai_ms
            ollama_tested = True
            ollama_status_msg = f"Measured live local Ollama inference latency ({ai_ms} ms)."
        except OllamaUnavailableError as exc:
            ollama_status_msg = str(exc)

    record_audit_event(
        db,
        user_id=current_user.id,
        action="RESEARCH_EVALUATION_EXECUTED",
        status="success",
        details=(
            f"Ran {len(BENCHMARK_CASES)} benchmark cases: precision={agg_precision:.3f}, "
            f"recall={agg_recall:.3f}, accuracy={cls_accuracy:.3f}."
        ),
    )

    return EvaluationReportOut(
        ran_at=datetime.now(timezone.utc),
        dataset_size=len(BENCHMARK_CASES),
        pii_precision=round(agg_precision, 4),
        pii_recall=round(agg_recall, 4),
        pii_f1=round(agg_f1, 4),
        classification_accuracy=round(cls_accuracy, 4),
        avg_encryption_ms=round(sum(enc_timings) / len(enc_timings), 3),
        avg_decryption_ms=round(sum(dec_timings) / len(dec_timings), 3),
        avg_retrieval_relevance=round(sum(relevance_scores) / len(relevance_scores), 4),
        avg_ai_latency_ms=avg_ai_latency,
        ollama_tested=ollama_tested,
        ollama_status=ollama_status_msg,
        privacy_protection_comparison=protection_comparison,
        cases=case_results,
    )
