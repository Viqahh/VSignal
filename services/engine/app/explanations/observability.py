"""Sanitized, non-persisted outcomes for AI explanation operations."""

from __future__ import annotations

import logging
from enum import StrEnum

from app.ai_failures import AiProviderFailureReason

logger = logging.getLogger("vsignal.ai_explanation")


class ExplanationOutcome(StrEnum):
    AVAILABLE = "AVAILABLE"
    PROVIDER_RATE_LIMITED = "PROVIDER_RATE_LIMITED"
    PROVIDER_TRANSIENT = "PROVIDER_TRANSIENT"
    PROVIDER_TIMEOUT = "PROVIDER_TIMEOUT"
    PROVIDER_AUTH_CONFIG = "PROVIDER_AUTH_CONFIG"
    PROVIDER_ERROR = "PROVIDER_ERROR"
    STRUCTURED_OUTPUT_INVALID = "STRUCTURED_OUTPUT_INVALID"
    FACT_REFERENCE_FAILURE = "FACT_REFERENCE_FAILURE"
    UNKNOWN_FACT_REFERENCE = "UNKNOWN_FACT_REFERENCE"
    NUMERIC_GROUNDING_FAILURE = "NUMERIC_GROUNDING_FAILURE"
    CLAIM_VALIDATION_FAILURE = "CLAIM_VALIDATION_FAILURE"
    UNAVAILABLE = "UNAVAILABLE"


def provider_failure_outcome(reason: AiProviderFailureReason | None) -> ExplanationOutcome:
    return {
        AiProviderFailureReason.RATE_LIMITED: ExplanationOutcome.PROVIDER_RATE_LIMITED,
        AiProviderFailureReason.TRANSIENT: ExplanationOutcome.PROVIDER_TRANSIENT,
        AiProviderFailureReason.TIMEOUT: ExplanationOutcome.PROVIDER_TIMEOUT,
        AiProviderFailureReason.AUTH_CONFIG: ExplanationOutcome.PROVIDER_AUTH_CONFIG,
        AiProviderFailureReason.PROVIDER_ERROR: ExplanationOutcome.PROVIDER_ERROR,
        None: ExplanationOutcome.PROVIDER_ERROR,
    }[reason]


def log_explanation_outcome(surface: str, outcome: ExplanationOutcome) -> None:
    """Log stable categories only; never payloads, tokens, URLs, or secrets."""
    logger.info("ai_explanation_outcome surface=%s outcome=%s", surface, outcome.value)
