from dataclasses import dataclass, field
from functools import lru_cache
import re
from typing import Dict, Iterable, List, Optional, Tuple
from presidio_analyzer import AnalyzerEngine, Pattern, PatternRecognizer, RecognizerResult
from presidio_analyzer.nlp_engine import NlpEngineProvider


DEFAULT_ENTITY_WEIGHTS: Dict[str, int] = {
    "NAME": 5,
    "EMAIL": 10,
    "PHONE_NUMBER": 15,
    "ADDRESS": 20,
    "BANK_ACCOUNT": 30,
    "GOVERNMENT_ID": 30,
}

ALL_PII_CATEGORIES = list(DEFAULT_ENTITY_WEIGHTS.keys())


@dataclass
class DetectedPII:
    entity_type: str
    start: int
    end: int
    confidence_score: float
    weight: int
    masked_token: str
    page_number: int = 1


@dataclass
class PrivacyAssessment:
    sensitivity_score: int
    privacy_level: str
    entities: List[DetectedPII]
    category_counts: Dict[str, int]
    masked_text: str
    recommendations: List[str]
    token_map: Dict[str, str] = field(default_factory=dict)


def classify_sensitivity(score: int) -> str:
    if score <= 30:
        return "low"
    if score <= 60:
        return "medium"
    return "high"


def _build_presidio_analyzer() -> AnalyzerEngine:
    # Prefer spaCy model when installed; gracefully fall back to minimal blank/small pipeline
    nlp_engine = None
    for model_name in ("en_core_web_sm", "en_core_web_md", "en_core_web_lg"):
        try:
            provider = NlpEngineProvider(
                nlp_configuration={
                    "nlp_engine_name": "spacy",
                    "models": [{"lang_code": "en", "model_name": model_name}],
                }
            )
            nlp_engine = provider.create_engine()
            break
        except Exception:
            continue

    if nlp_engine is not None:
        analyzer = AnalyzerEngine(nlp_engine=nlp_engine, supported_languages=["en"])
    else:
        analyzer = AnalyzerEngine(supported_languages=["en"])

    # Custom pattern recognizers for high-precision detection of structured PII
    address_recognizer = PatternRecognizer(
        supported_entity="STREET_ADDRESS",
        patterns=[
            Pattern(
                name="us_street_address",
                regex=(
                    r"\b\d{1,5}\s+[A-Z][a-zA-Z0-9.\-']+(?:\s+[A-Z]?[a-zA-Z0-9.\-']+){0,3}\s+"
                    r"(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Lane|Ln|Drive|Dr|Terrace|Way|Court|Ct|Place|Pl)\b"
                    r"(?:,?\s*(?:Apt|Suite|Ste|Unit|#)\s*[A-Za-z0-9\-]+)?"
                    r"(?:,?\s*[A-Z][a-zA-Z\s]+,?\s*[A-Z]{2}\s*\d{5}(?:-\d{4})?)?"
                ),
                score=0.85,
            )
        ],
    )

    bank_account_recognizer = PatternRecognizer(
        supported_entity="BANK_ACCOUNT",
        patterns=[
            Pattern(
                name="labeled_bank_account",
                regex=r"(?i)(?:bank\s*account(?:\s*number)?|account\s*(?:no\.?|number|#)|acct\.?\s*#?|iban)\s*[:#\-]?\s*([A-Z]{2}\d{2}[A-Z0-9]{10,24}|\d{8,18})\b",
                score=0.9,
            ),
            Pattern(
                name="routing_number",
                regex=r"(?i)(?:routing\s*(?:no\.?|number|#))\s*[:#\-]?\s*(\d{9})\b",
                score=0.82,
            ),
        ],
    )

    gov_id_recognizer = PatternRecognizer(
        supported_entity="GOVERNMENT_ID",
        patterns=[
            Pattern(
                name="ssn_dash",
                regex=r"\b(?!000|666|9\d{2})\d{3}-\d{2}-\d{4}\b|\b9\d{2}-\d{2}-\d{4}\b",
                score=0.92,
            ),
            Pattern(
                name="labeled_gov_id",
                regex=r"(?i)(?:ssn|tax\s*id|government\s*(?:tax\s*)?id|national\s*id|passport\s*(?:no\.?|number))\s*[:#\-]?\s*([A-Z0-9\-]{6,20})\b",
                score=0.88,
            ),
        ],
    )

    phone_recognizer = PatternRecognizer(
        supported_entity="CUSTOM_PHONE",
        patterns=[
            Pattern(
                name="intl_us_phone",
                regex=r"(?:\+?\d{1,3}[\s.\-]?)?\(?\d{3}\)?[\s.\-]?\d{3}[\s.\-]?\d{4}\b",
                score=0.85,
            )
        ],
    )

    labeled_name_recognizer = PatternRecognizer(
        supported_entity="LABELED_NAME",
        patterns=[
            Pattern(
                name="labeled_person_name",
                regex=r"(?im)^(?:name|account\s*holder|applicant|patient|employee|customer)\s*:\s*([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})$",
                score=0.9,
            )
        ],
    )

    for rec in (
        address_recognizer,
        bank_account_recognizer,
        gov_id_recognizer,
        phone_recognizer,
        labeled_name_recognizer,
    ):
        analyzer.registry.add_recognizer(rec)

    return analyzer


def _map_presidio_entity(entity_type: str) -> Optional[str]:
    mapping = {
        "PERSON": "NAME",
        "LABELED_NAME": "NAME",
        "EMAIL_ADDRESS": "EMAIL",
        "PHONE_NUMBER": "PHONE_NUMBER",
        "CUSTOM_PHONE": "PHONE_NUMBER",
        "STREET_ADDRESS": "ADDRESS",
        "BANK_ACCOUNT": "BANK_ACCOUNT",
        "US_BANK_NUMBER": "BANK_ACCOUNT",
        "IBAN_CODE": "BANK_ACCOUNT",
        "CREDIT_CARD": "BANK_ACCOUNT",
        "GOVERNMENT_ID": "GOVERNMENT_ID",
        "US_SSN": "GOVERNMENT_ID",
        "US_PASSPORT": "GOVERNMENT_ID",
        "US_DRIVER_LICENSE": "GOVERNMENT_ID",
    }
    return mapping.get(entity_type)


# Tokens that spaCy/Presidio sometimes misclassify as PERSON in technical resumes/whitepapers
_NON_PERSON_ALLOWLIST = {
    "fastapi",
    "sqlite",
    "sqlalchemy",
    "python",
    "react",
    "typescript",
    "javascript",
    "tailwind",
    "ollama",
    "faiss",
    "presidio",
    "aes-256",
    "northstar systems",
    "cedar analytics",
    "first meridian community bank",
    "metro apartment rentals",
    "valley utility electric",
    "oakwood grocery co-op",
}


class AdaptivePrivacyEngine:
    def __init__(self) -> None:
        self.analyzer = _build_presidio_analyzer()

    def detect_entities(
        self,
        text: str,
        weights: Optional[Dict[str, int]] = None,
        page_number: int = 1,
    ) -> List[DetectedPII]:
        if not text or not text.strip():
            return []

        active_weights = {**DEFAULT_ENTITY_WEIGHTS, **(weights or {})}
        target_entities = [
            "PERSON",
            "LABELED_NAME",
            "EMAIL_ADDRESS",
            "PHONE_NUMBER",
            "CUSTOM_PHONE",
            "STREET_ADDRESS",
            "BANK_ACCOUNT",
            "US_BANK_NUMBER",
            "IBAN_CODE",
            "CREDIT_CARD",
            "GOVERNMENT_ID",
            "US_SSN",
            "US_PASSPORT",
        ]

        raw_results: List[RecognizerResult] = self.analyzer.analyze(
            text=text,
            entities=target_entities,
            language="en",
            score_threshold=0.45,
        )

        # Also extract explicit value spans for labeled patterns like "Name: Jordan Vance"
        candidates: List[Tuple[str, int, int, float]] = []
        for res in raw_results:
            canonical = _map_presidio_entity(res.entity_type)
            if not canonical:
                continue
            start, end = res.start, res.end
            snippet = text[start:end]

            if res.entity_type in {"LABELED_NAME", "BANK_ACCOUNT", "GOVERNMENT_ID"} and ":" in snippet:
                colon_idx = snippet.find(":")
                after = snippet[colon_idx + 1 :]
                leading_ws = len(after) - len(after.lstrip())
                start = start + colon_idx + 1 + leading_ws
                snippet = text[start:end]

            cleaned_lower = snippet.strip().lower()
            if not cleaned_lower:
                continue
            if canonical == "NAME":
                if cleaned_lower in _NON_PERSON_ALLOWLIST:
                    continue
                if any(ch.isdigit() for ch in snippet) or "\n" in snippet:
                    continue
                if len(snippet.split()) < 2 and res.score < 0.75:
                    continue

            candidates.append((canonical, start, end, round(float(res.score), 3)))

        # Deduplicate overlapping spans: prefer higher weight, then higher confidence, then longer span
        candidates.sort(
            key=lambda item: (
                -(active_weights.get(item[0], 0)),
                -item[3],
                -(item[2] - item[1]),
                item[1],
            )
        )

        accepted: List[Tuple[str, int, int, float]] = []
        for cand in candidates:
            _, c_start, c_end, _ = cand
            overlaps = any(
                not (c_end <= a_start or c_start >= a_end)
                for _, a_start, a_end, _ in accepted
            )
            if not overlaps:
                accepted.append(cand)

        accepted.sort(key=lambda item: item[1])

        detected: List[DetectedPII] = []
        for canonical, start, end, score in accepted:
            weight = int(active_weights.get(canonical, 0))
            detected.append(
                DetectedPII(
                    entity_type=canonical,
                    start=start,
                    end=end,
                    confidence_score=score,
                    weight=weight,
                    masked_token=f"[{canonical}]",
                    page_number=page_number,
                )
            )
        return detected

    def mask_text(
        self,
        text: str,
        entities: List[DetectedPII],
        categories_to_mask: Optional[Iterable[str]] = None,
        reversible_tokenization: bool = False,
    ) -> Tuple[str, Dict[str, str]]:
        if not text or not entities:
            return text, {}

        allowed = set(categories_to_mask) if categories_to_mask is not None else set(ALL_PII_CATEGORIES)
        sorted_entities = sorted(entities, key=lambda e: e.start)

        out_parts: List[str] = []
        cursor = 0
        token_counters: Dict[str, int] = {}
        value_to_token: Dict[str, str] = {}
        token_map: Dict[str, str] = {}

        for ent in sorted_entities:
            if ent.entity_type not in allowed:
                continue
            if ent.start < cursor:
                continue
            out_parts.append(text[cursor : ent.start])
            raw_val = text[ent.start : ent.end]

            if reversible_tokenization:
                cache_key = f"{ent.entity_type}::{raw_val}"
                if cache_key in value_to_token:
                    replacement = value_to_token[cache_key]
                else:
                    idx = token_counters.get(ent.entity_type, 0) + 1
                    token_counters[ent.entity_type] = idx
                    replacement = f"[{ent.entity_type}_{idx}]"
                    value_to_token[cache_key] = replacement
                    token_map[replacement] = raw_val
            else:
                replacement = f"[{ent.entity_type}]"

            ent.masked_token = replacement
            out_parts.append(replacement)
            cursor = ent.end

        out_parts.append(text[cursor:])
        return "".join(out_parts), token_map

    def assess_document(
        self,
        pages_text: List[Tuple[int, str]],
        weights: Optional[Dict[str, int]] = None,
        policy_level: str = "medium",
        masking_enabled: bool = True,
        reversible_tokenization: bool = False,
        custom_masked_categories: Optional[List[str]] = None,
    ) -> PrivacyAssessment:
        active_weights = {**DEFAULT_ENTITY_WEIGHTS, **(weights or {})}
        all_entities: List[DetectedPII] = []
        category_counts: Dict[str, int] = {}

        # Detect entities across pages
        masked_pages: List[str] = []
        full_token_map: Dict[str, str] = {}

        categories_to_mask = self.resolve_masked_categories(
            policy_level=policy_level,
            masking_enabled=masking_enabled,
            custom_categories=custom_masked_categories,
        )

        # Deduplicate repeated identical entity values when summing score or count per occurrence?
        # Per specification: Sensitivity Score = MIN(100, Sum of detected entity weights).
        for page_num, page_text in pages_text:
            page_entities = self.detect_entities(
                page_text, weights=active_weights, page_number=page_num
            )
            masked_page, page_token_map = self.mask_text(
                page_text,
                page_entities,
                categories_to_mask=categories_to_mask,
                reversible_tokenization=reversible_tokenization,
            )
            masked_pages.append(masked_page)
            full_token_map.update(page_token_map)
            for ent in page_entities:
                all_entities.append(ent)
                category_counts[ent.entity_type] = category_counts.get(ent.entity_type, 0) + 1

        raw_weight_sum = sum(ent.weight for ent in all_entities)
        sensitivity_score = min(100, raw_weight_sum)
        privacy_level = classify_sensitivity(sensitivity_score)
        recommendations = self._build_recommendations(sensitivity_score, privacy_level, category_counts)

        return PrivacyAssessment(
            sensitivity_score=sensitivity_score,
            privacy_level=privacy_level,
            entities=all_entities,
            category_counts=category_counts,
            masked_text="\n\n".join(masked_pages),
            recommendations=recommendations,
            token_map=full_token_map if reversible_tokenization else {},
        )

    @staticmethod
    def resolve_masked_categories(
        policy_level: str,
        masking_enabled: bool,
        custom_categories: Optional[List[str]] = None,
    ) -> List[str]:
        if not masking_enabled:
            return []
        if policy_level == "low":
            # Low privacy mode masks only high-impact financial/government identifiers
            return ["BANK_ACCOUNT", "GOVERNMENT_ID"]
        if policy_level == "medium":
            # Medium privacy mode masks financial, government, address, phone, email
            return ["EMAIL", "PHONE_NUMBER", "ADDRESS", "BANK_ACCOUNT", "GOVERNMENT_ID"]
        if policy_level == "high":
            return list(ALL_PII_CATEGORIES)
        if policy_level == "custom":
            return [c for c in (custom_categories or []) if c in ALL_PII_CATEGORIES]
        return list(ALL_PII_CATEGORIES)

    def apply_policy_to_text(
        self,
        text: str,
        policy_level: str = "medium",
        masking_enabled: bool = True,
        reversible_tokenization: bool = False,
        custom_categories: Optional[List[str]] = None,
        weights: Optional[Dict[str, int]] = None,
    ) -> Tuple[str, Dict[str, str], List[DetectedPII]]:
        categories = self.resolve_masked_categories(
            policy_level=policy_level,
            masking_enabled=masking_enabled,
            custom_categories=custom_categories,
        )
        entities = self.detect_entities(text, weights=weights)
        if not categories:
            return text, {}, entities
        masked, token_map = self.mask_text(
            text,
            entities,
            categories_to_mask=categories,
            reversible_tokenization=reversible_tokenization,
        )
        return masked, token_map, entities

    @staticmethod
    def _build_recommendations(
        score: int,
        level: str,
        category_counts: Dict[str, int],
    ) -> List[str]:
        recs: List[str] = []
        if level == "high":
            recs.append(
                f"High sensitivity score ({score}/100): enforce High Privacy Mode so all PII categories are masked prior to local LLM inference."
            )
        elif level == "medium":
            recs.append(
                f"Medium sensitivity score ({score}/100): keep Medium or High Privacy Mode active and disable reversible tokenization unless explicitly required."
            )
        else:
            recs.append(
                f"Low sensitivity score ({score}/100): standard AES-256 storage encryption and local-only inference remain active."
            )

        if category_counts.get("BANK_ACCOUNT", 0) > 0 or category_counts.get("GOVERNMENT_ID", 0) > 0:
            recs.append(
                "Financial or government identifiers detected: never transmit raw document chunks outside the local Ollama boundary."
            )
        if category_counts.get("ADDRESS", 0) > 0 or category_counts.get("PHONE_NUMBER", 0) > 0:
            recs.append(
                "Personal contact or physical address entities detected: verify masked preview before sharing exported summaries."
            )
        return recs


@lru_cache
def get_privacy_engine() -> AdaptivePrivacyEngine:
    return AdaptivePrivacyEngine()
