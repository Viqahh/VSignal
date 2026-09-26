"""ExplanationService orchestration: fallback statuses, bounded retry/timeout,
and immutability/provenance guarantees. Fully offline — every provider here
is a deterministic fake; no network call is ever made."""

from __future__ import annotations

import asyncio
import logging

import pytest

from app.ai_failures import AiProviderFailureReason
from app.explanations.models import ExplanationStatus
from app.explanations.provider import ProviderError
from app.explanations.service import ExplanationService

from .conftest import (
    FakeProvider,
    FlakyThenSucceedsProvider,
    HangingProvider,
    RaisingProvider,
    make_context,
    valid_output_payload,
)


def run(coro):
    return asyncio.run(coro)


def test_provider_none_yields_unavailable():
    service = ExplanationService(None)
    result = run(service.explain(make_context()))
    assert result.status is ExplanationStatus.UNAVAILABLE
    assert result.sections is None


def test_timeout_exhausted_yields_timeout():
    provider = HangingProvider()
    service = ExplanationService(provider, timeout_seconds=0.01, max_attempts=2)
    result = run(service.explain(make_context()))
    assert result.status is ExplanationStatus.TIMEOUT
    assert provider.calls == 2
    assert result.sections is None


def test_non_retryable_provider_error_not_retried():
    provider = RaisingProvider(lambda: ProviderError("boom", retryable=False))
    service = ExplanationService(provider, max_attempts=2)
    result = run(service.explain(make_context()))
    assert result.status is ExplanationStatus.PROVIDER_ERROR
    assert provider.calls == 1
    assert result.sections is None


def test_retryable_provider_error_retried_to_max_then_provider_error():
    provider = RaisingProvider(lambda: ProviderError("transient", retryable=True))
    service = ExplanationService(provider, max_attempts=2)
    result = run(service.explain(make_context()))
    assert result.status is ExplanationStatus.PROVIDER_ERROR
    assert provider.calls == 2


def test_sanitized_provider_failure_reason_is_preserved():
    provider = RaisingProvider(
        lambda: ProviderError(
            "sanitized",
            retryable=False,
            reason=AiProviderFailureReason.RATE_LIMITED,
        )
    )
    result = run(ExplanationService(provider).explain(make_context()))
    assert result.status is ExplanationStatus.PROVIDER_ERROR
    assert result.failure_code is AiProviderFailureReason.RATE_LIMITED


def test_retryable_failure_then_success_is_available():
    context = make_context()
    from app.explanations.facts import build_fact_catalog

    payload = valid_output_payload(tuple(f.fact_id for f in build_fact_catalog(context)))
    provider = FlakyThenSucceedsProvider(payload)
    service = ExplanationService(provider, max_attempts=2)
    result = run(service.explain(context))
    assert result.status is ExplanationStatus.AVAILABLE
    assert provider.calls == 2
    assert result.sections is not None


def test_invalid_schema_not_retried():
    provider = FakeProvider({"market_context": "missing everything else"})
    service = ExplanationService(provider, max_attempts=2)
    result = run(service.explain(make_context()))
    assert result.status is ExplanationStatus.INVALID_RESPONSE
    assert provider.calls == 1
    assert result.sections is None


def test_grounding_failure_not_retried():
    context = make_context()
    payload = valid_output_payload(("technical.bias",))
    payload["why_technical_bias_exists"] = "The technical score is 999 today."
    provider = FakeProvider(payload)
    service = ExplanationService(provider, max_attempts=2)
    result = run(service.explain(context))
    assert result.status is ExplanationStatus.GROUNDING_FAILURE
    assert provider.calls == 1
    assert result.sections is None


def test_numeric_grounding_failure_logs_only_sanitized_crypto_v3_category(
    caplog: pytest.LogCaptureFixture,
):
    context = make_context()
    payload = valid_output_payload(("technical.bias",))
    generated_prose = "private-generated-prose with unsupported value 999"
    payload["why_technical_bias_exists"] = generated_prose
    provider = FakeProvider(payload, provider="private-provider-payload")

    with caplog.at_level(logging.INFO, logger="vsignal.ai_explanation"):
        result = run(ExplanationService(provider, surface="CRYPTO_V3").explain(context))

    assert result.status is ExplanationStatus.GROUNDING_FAILURE
    assert caplog.records[-1].getMessage() == (
        "ai_explanation_outcome surface=CRYPTO_V3 outcome=NUMERIC_GROUNDING_FAILURE"
    )
    assert generated_prose not in caplog.text
    assert "private-provider-payload" not in caplog.text


def test_unknown_fact_reference_logs_stable_category(caplog: pytest.LogCaptureFixture):
    context = make_context()
    payload = valid_output_payload(("technical.bias",))
    payload["supporting_evidence"][0]["fact_refs"] = ["unknown.private.fact"]

    with caplog.at_level(logging.INFO, logger="vsignal.ai_explanation"):
        result = run(
            ExplanationService(FakeProvider(payload), surface="CRYPTO_V3").explain(context)
        )

    assert result.status is ExplanationStatus.GROUNDING_FAILURE
    assert caplog.records[-1].getMessage() == (
        "ai_explanation_outcome surface=CRYPTO_V3 outcome=UNKNOWN_FACT_REFERENCE"
    )
    assert "unknown.private.fact" not in caplog.text


def test_legacy_explanation_surface_remains_standard(caplog: pytest.LogCaptureFixture):
    with caplog.at_level(logging.INFO, logger="vsignal.ai_explanation"):
        result = run(ExplanationService(None).explain(make_context()))

    assert result.status is ExplanationStatus.UNAVAILABLE
    assert caplog.records[-1].getMessage() == (
        "ai_explanation_outcome surface=STANDARD outcome=UNAVAILABLE"
    )


def test_unsupported_claim_yields_invalid_response_not_retried():
    context = make_context()
    payload = valid_output_payload(("technical.bias",))
    payload["risk_invalidation"] = "This is a guaranteed profit scenario."
    provider = FakeProvider(payload)
    service = ExplanationService(provider, max_attempts=2)
    result = run(service.explain(context))
    assert result.status is ExplanationStatus.INVALID_RESPONSE
    assert provider.calls == 1
    assert result.sections is None


def test_available_result_carries_provider_metadata():
    context = make_context()
    from app.explanations.facts import build_fact_catalog

    payload = valid_output_payload(tuple(f.fact_id for f in build_fact_catalog(context)))
    provider = FakeProvider(payload, provider="acme", model="acme-explain-1")
    service = ExplanationService(provider)
    result = run(service.explain(context))
    assert result.status is ExplanationStatus.AVAILABLE
    assert result.provider == "acme"
    assert result.model == "acme-explain-1"
    assert result.latency_ms is not None
    assert result.latency_ms >= 0.0


def test_provenance_preserved_and_deterministic_across_all_statuses():
    context = make_context()
    expected_symbol = context.candle.symbol
    expected_bias = context.signal.direction.value

    for provider in (None, RaisingProvider(lambda: ProviderError("boom", retryable=False))):
        service = ExplanationService(provider, max_attempts=1)
        result = run(service.explain(context))
        assert result.provenance.symbol == expected_symbol
        assert result.provenance.technical_bias == expected_bias
        assert result.provenance.analysis_open_time == context.candle.open_time


def test_no_partial_ai_prose_on_any_failure_status():
    context = make_context()
    bad_payload = valid_output_payload(("technical.bias",))
    bad_payload["why_technical_bias_exists"] = "The technical score is 999 today."

    failing_providers = [
        None,
        RaisingProvider(lambda: ProviderError("boom", retryable=False)),
        FakeProvider({"market_context": "incomplete"}),
        FakeProvider(bad_payload),
    ]
    for provider in failing_providers:
        service = ExplanationService(provider, max_attempts=1)
        result = run(service.explain(context))
        assert result.status is not ExplanationStatus.AVAILABLE
        assert result.sections is None


def test_context_domain_objects_remain_immutable_after_explain():
    context = make_context()
    candle_before = context.candle
    features_before = context.features
    signal_before = context.signal

    provider = FakeProvider(valid_output_payload(("technical.bias",)))
    service = ExplanationService(provider)
    run(service.explain(context))

    assert context.candle is candle_before
    assert context.features is features_before
    assert context.signal is signal_before


# --------------------------------------------------------------------------- #
# Finding E — market_data_provider survives every result status.
# --------------------------------------------------------------------------- #


def test_market_data_provider_preserved_on_every_status():
    context = make_context()
    expected = context.candle.provider
    from app.explanations.facts import build_fact_catalog

    available_payload = valid_output_payload(tuple(f.fact_id for f in build_fact_catalog(context)))
    grounding_failure_payload = valid_output_payload(("technical.bias",))
    grounding_failure_payload["why_technical_bias_exists"] = "The technical score is 999 today."

    providers_and_max_attempts = [
        (None, 1),
        (FakeProvider(available_payload), 1),
        (HangingProvider(), 1),
        (FakeProvider(grounding_failure_payload), 1),
        (FakeProvider({"market_context": "incomplete"}), 1),
        (RaisingProvider(lambda: ProviderError("boom", retryable=False)), 1),
    ]
    for provider, max_attempts in providers_and_max_attempts:
        kwargs = {"timeout_seconds": 0.01} if isinstance(provider, HangingProvider) else {}
        service = ExplanationService(provider, max_attempts=max_attempts, **kwargs)
        result = run(service.explain(context))
        assert result.provenance.market_data_provider == expected


# --------------------------------------------------------------------------- #
# Finding F — an unexpected ordinary provider exception is a safe
# PROVIDER_ERROR, never an escaped application exception.
# --------------------------------------------------------------------------- #


def test_unexpected_runtime_error_becomes_safe_provider_error():
    context = make_context()
    provider = RaisingProvider(lambda: RuntimeError("boom, unexpected SDK failure"))
    service = ExplanationService(provider, max_attempts=2)

    result = run(service.explain(context))  # must not raise

    assert result.status is ExplanationStatus.PROVIDER_ERROR
    assert result.sections is None
    assert provider.calls == 1  # not retried: an unexpected exception is non-retryable
    assert result.provenance.symbol == context.candle.symbol


# --------------------------------------------------------------------------- #
# Finding G — fail-fast validation of retry configuration.
# --------------------------------------------------------------------------- #


def test_zero_timeout_seconds_rejected():
    with pytest.raises(ValueError, match="timeout_seconds"):
        ExplanationService(None, timeout_seconds=0)


def test_negative_timeout_seconds_rejected():
    with pytest.raises(ValueError, match="timeout_seconds"):
        ExplanationService(None, timeout_seconds=-1.0)


def test_zero_max_attempts_rejected():
    with pytest.raises(ValueError, match="max_attempts"):
        ExplanationService(None, max_attempts=0)


def test_negative_max_attempts_rejected():
    with pytest.raises(ValueError, match="max_attempts"):
        ExplanationService(None, max_attempts=-1)


def test_d164_outer_defaults_prevent_retry_multiplication():
    from app.explanations.service import MAX_ATTEMPTS, TIMEOUT_SECONDS

    assert TIMEOUT_SECONDS == 32.0
    assert MAX_ATTEMPTS == 1
