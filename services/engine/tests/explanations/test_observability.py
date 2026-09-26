"""D165.2 explanation observability stays categorical and payload-free."""

from __future__ import annotations

import logging

import pytest

from app.ai_failures import AiProviderFailureReason
from app.explanations.observability import (
    ExplanationOutcome,
    log_explanation_outcome,
    provider_failure_outcome,
)


@pytest.mark.parametrize(
    ("reason", "expected"),
    [
        (AiProviderFailureReason.RATE_LIMITED, ExplanationOutcome.PROVIDER_RATE_LIMITED),
        (AiProviderFailureReason.TRANSIENT, ExplanationOutcome.PROVIDER_TRANSIENT),
        (AiProviderFailureReason.TIMEOUT, ExplanationOutcome.PROVIDER_TIMEOUT),
        (AiProviderFailureReason.AUTH_CONFIG, ExplanationOutcome.PROVIDER_AUTH_CONFIG),
        (AiProviderFailureReason.PROVIDER_ERROR, ExplanationOutcome.PROVIDER_ERROR),
    ],
)
def test_provider_failures_map_to_stable_sanitized_outcomes(
    reason: AiProviderFailureReason,
    expected: ExplanationOutcome,
) -> None:
    assert provider_failure_outcome(reason) is expected


def test_outcome_log_contains_only_surface_and_category(caplog: pytest.LogCaptureFixture) -> None:
    secret_marker = "must-not-appear"
    with caplog.at_level(logging.INFO, logger="vsignal.ai_explanation"):
        log_explanation_outcome("CRYPTO_V3", ExplanationOutcome.NUMERIC_GROUNDING_FAILURE)

    record = caplog.records[-1]
    assert record.getMessage() == "ai_explanation_outcome"
    assert record.surface == "CRYPTO_V3"
    assert record.outcome == "NUMERIC_GROUNDING_FAILURE"
    assert secret_marker not in caplog.text
