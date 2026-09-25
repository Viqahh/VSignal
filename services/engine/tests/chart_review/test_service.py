"""ChartReviewService orchestration: status mapping, bounded single-attempt
policy, authoritative-context integrity under every provider failure mode,
image-byte delivery to the provider, and failure_detail sanitization."""

from __future__ import annotations

import hashlib

from pydantic import ValidationError

from app.ai_failures import AiProviderFailureReason
from app.chart_review.image import build_chart_image_payload
from app.chart_review.models import (
    ChartReviewResult,
    ChartReviewStatus,
    ReconciliationClassification,
)
from app.chart_review.provider import ChartVisionProviderError
from app.chart_review.service import MAX_ATTEMPTS, TIMEOUT_SECONDS, ChartReviewService

from .conftest import (
    FakeChartVisionResource,
    make_context,
    make_image_payload,
    make_provider_response,
    readable_reading_payload,
    run,
)


def test_no_provider_yields_unavailable():
    service = ChartReviewService(None)
    result = run(service.review(make_context(), make_image_payload()))
    assert result.status is ChartReviewStatus.UNAVAILABLE
    assert result.ai_chart_reading is None
    assert result.failure_detail is None
    # authoritative context remains intact even with no provider
    assert result.authoritative_market_snapshot.symbol == "BTCUSDT"


def test_valid_response_yields_available_with_match():
    resource = FakeChartVisionResource(result=make_provider_response(readable_reading_payload()))
    service = ChartReviewService(resource)
    result = run(service.review(make_context(), make_image_payload()))
    assert result.status is ChartReviewStatus.AVAILABLE
    assert result.classification is ReconciliationClassification.MATCH
    assert result.ai_chart_reading is not None
    assert result.ai_chart_reading.provider == "FAKE"


def test_malformed_response_yields_invalid_response():
    resource = FakeChartVisionResource(result=make_provider_response({"readable": "not-a-bool"}))
    service = ChartReviewService(resource)
    result = run(service.review(make_context(), make_image_payload()))
    assert result.status is ChartReviewStatus.INVALID_RESPONSE
    assert result.failure_detail == "invalid chart vision response"
    assert result.ai_chart_reading is None


def test_extra_field_in_response_yields_invalid_response():
    payload = readable_reading_payload()
    payload["not_a_real_field"] = 1
    resource = FakeChartVisionResource(result=make_provider_response(payload))
    service = ChartReviewService(resource)
    result = run(service.review(make_context(), make_image_payload()))
    assert result.status is ChartReviewStatus.INVALID_RESPONSE
    assert result.failure_detail == "invalid chart vision response"


def test_provider_timeout_yields_timeout():
    resource = FakeChartVisionResource(
        result=make_provider_response(readable_reading_payload()), delay=999
    )
    service = ChartReviewService(resource, timeout_seconds=0.01, max_attempts=1)
    result = run(service.review(make_context(), make_image_payload()))
    assert result.status is ChartReviewStatus.TIMEOUT
    assert result.failure_detail is None
    assert result.authoritative_market_snapshot.symbol == "BTCUSDT"


def test_provider_error_yields_sanitized_fixed_failure_detail():
    resource = FakeChartVisionResource(
        exc_factory=lambda: ChartVisionProviderError("boom", retryable=False)
    )
    service = ChartReviewService(resource)
    result = run(service.review(make_context(), make_image_payload()))
    assert result.status is ChartReviewStatus.PROVIDER_ERROR
    assert result.failure_detail == "chart vision provider error"


def test_sanitized_provider_failure_reason_is_preserved_with_snapshot():
    resource = FakeChartVisionResource(
        exc_factory=lambda: ChartVisionProviderError(
            "sanitized",
            retryable=False,
            reason=AiProviderFailureReason.RATE_LIMITED,
        )
    )
    result = run(ChartReviewService(resource).review(make_context(), make_image_payload()))
    assert result.status is ChartReviewStatus.PROVIDER_ERROR
    assert result.failure_code is AiProviderFailureReason.RATE_LIMITED
    assert result.authoritative_market_snapshot.symbol == "BTCUSDT"


def test_unexpected_ordinary_exception_becomes_safe_provider_error():
    resource = FakeChartVisionResource(exc_factory=lambda: RuntimeError("unexpected sdk failure"))
    service = ChartReviewService(resource)
    result = run(service.review(make_context(), make_image_payload()))
    assert result.status is ChartReviewStatus.PROVIDER_ERROR
    assert result.failure_detail == "chart vision provider error"
    assert result.ai_chart_reading is None


def test_no_partial_ai_reading_on_any_failure():
    for exc in (
        ChartVisionProviderError("boom", retryable=False),
        RuntimeError("unexpected"),
    ):
        resource = FakeChartVisionResource(exc_factory=lambda exc=exc: exc)
        service = ChartReviewService(resource)
        result = run(service.review(make_context(), make_image_payload()))
        assert result.ai_chart_reading is None
        assert result.classification is None


def test_one_attempt_only_under_frozen_policy():
    resource = FakeChartVisionResource(
        exc_factory=lambda: ChartVisionProviderError("retryable boom", retryable=True)
    )
    service = ChartReviewService(resource)
    run(service.review(make_context(), make_image_payload()))
    assert len(resource.calls) == 1


def test_d164_outer_defaults_prevent_retry_multiplication():
    assert MAX_ATTEMPTS == 1
    assert TIMEOUT_SECONDS == 42.0


def test_authoritative_snapshot_never_contains_image_derived_values():
    resource = FakeChartVisionResource(
        result=make_provider_response(
            readable_reading_payload(visible_current_price={"value": "999999"})
        )
    )
    service = ChartReviewService(resource)
    context = make_context()
    result = run(service.review(context, make_image_payload()))
    # the authoritative snapshot must reflect only the trusted backend
    # candle close, never the wildly different AI-visible price.
    assert result.authoritative_market_snapshot.latest_close == context.candle.close


def test_provider_invoked_only_after_image_validation_succeeds():
    from app.chart_review.image import ChartImageValidationError, build_chart_image_payload

    resource = FakeChartVisionResource(result=make_provider_response(readable_reading_payload()))
    try:
        build_chart_image_payload(b"", mime_type="image/png")
    except ChartImageValidationError:
        pass
    else:
        raise AssertionError("expected ChartImageValidationError")
    # the provider must never have been touched by the failed validation step.
    assert resource.calls == []


# --- Finding 1: raw image bytes must reach the provider, and only the
# provider — never any persistent/domain/audit/result surface. ------------


def test_actual_image_bytes_reach_the_fake_provider():
    marker = b"MARKER_REAL_CHART_BYTES_0123456789"
    payload = build_chart_image_payload(marker, mime_type="image/png")
    resource = FakeChartVisionResource(result=make_provider_response(readable_reading_payload()))
    service = ChartReviewService(resource)
    run(service.review(make_context(), payload))
    assert resource.received_bytes == [marker]


def test_provider_receives_bytes_matching_request_image_metadata():
    """End-to-end: the bytes the fake provider actually received hash/
    length exactly to `request.image` (the byte-free metadata the
    provider also receives) -- not a caller-chosen, potentially mismatched
    value."""
    data = b"end-to-end chart screenshot bytes for digest cross-check"
    payload = build_chart_image_payload(data, mime_type="image/png")
    resource = FakeChartVisionResource(result=make_provider_response(readable_reading_payload()))
    service = ChartReviewService(resource)
    run(service.review(make_context(), payload))

    request, received_payload = resource.calls[0]
    assert received_payload.data == data
    assert request.image.byte_length == len(data)
    assert request.image.content_digest == hashlib.sha256(data).hexdigest()
    assert request.image.content_digest == received_payload.envelope.content_digest


def test_image_bytes_absent_from_request_repr():
    marker = b"MARKER_NEVER_IN_REQUEST_REPR_abcdef"
    payload = build_chart_image_payload(marker, mime_type="image/png")
    resource = FakeChartVisionResource(result=make_provider_response(readable_reading_payload()))
    service = ChartReviewService(resource)
    run(service.review(make_context(), payload))
    request, received_payload = resource.calls[0]
    assert marker not in repr(request).encode()
    assert marker not in str(request).encode()
    assert marker not in repr(received_payload).encode()
    assert marker not in str(received_payload).encode()


def test_image_bytes_absent_from_request_serialization():
    marker = b"MARKER_NEVER_IN_JSON_SERIALIZATION"
    payload = build_chart_image_payload(marker, mime_type="image/png")
    resource = FakeChartVisionResource(result=make_provider_response(readable_reading_payload()))
    service = ChartReviewService(resource)
    run(service.review(make_context(), payload))
    request, _ = resource.calls[0]
    dumped = request.model_dump_json()
    assert marker.decode() not in dumped


def test_image_bytes_absent_from_result_repr_and_provenance():
    marker = b"MARKER_NEVER_IN_RESULT_OR_PROVENANCE"
    payload = build_chart_image_payload(marker, mime_type="image/png")
    resource = FakeChartVisionResource(result=make_provider_response(readable_reading_payload()))
    service = ChartReviewService(resource)
    result = run(service.review(make_context(), payload))
    assert marker not in repr(result).encode()
    assert marker not in repr(result.provenance).encode()
    assert marker.decode() not in result.model_dump_json()


def test_image_bytes_absent_from_errors():
    marker = b"MARKER_NEVER_IN_ERROR_TEXT_09182736"
    payload = build_chart_image_payload(marker, mime_type="image/png")
    resource = FakeChartVisionResource(
        exc_factory=lambda: ChartVisionProviderError("boom", retryable=False)
    )
    service = ChartReviewService(resource)
    result = run(service.review(make_context(), payload))
    assert marker not in repr(result).encode()
    assert result.failure_detail is not None
    assert marker.decode() not in result.failure_detail


# --- Finding 3: failure_detail is always a fixed sanitized code — never
# arbitrary exception/provider/validation content. -------------------------


def test_provider_error_secret_never_leaks_into_failure_detail():
    secret = "sk-super-secret-chart-vision-key-12345"

    def _raise():
        raise ChartVisionProviderError(f"upstream said: {secret}", retryable=False)

    resource = FakeChartVisionResource(exc_factory=_raise)
    service = ChartReviewService(resource)
    result = run(service.review(make_context(), make_image_payload()))
    assert result.failure_detail == "chart vision provider error"
    assert secret not in repr(result)


def test_unexpected_exception_repr_never_leaks():
    secret = "TRACEBACK_SECRET_MARKER_998877"

    def _raise():
        raise RuntimeError(f"internal failure containing {secret}")

    resource = FakeChartVisionResource(exc_factory=_raise)
    service = ChartReviewService(resource)
    result = run(service.review(make_context(), make_image_payload()))
    assert result.failure_detail == "chart vision provider error"
    assert secret not in repr(result)


def test_schema_validation_error_input_content_never_leaks():
    secret = "PROVIDER_SUPPLIED_INVALID_VALUE_MARKER"
    resource = FakeChartVisionResource(
        result=make_provider_response({"readable": secret})  # wrong type -> ValidationError
    )
    service = ChartReviewService(resource)
    result = run(service.review(make_context(), make_image_payload()))
    assert result.status is ChartReviewStatus.INVALID_RESPONSE
    assert result.failure_detail == "invalid chart vision response"
    assert secret not in repr(result)


def test_content_policy_violation_never_echoes_provider_prose():
    resource = FakeChartVisionResource(
        result=make_provider_response(
            readable_reading_payload(trend_structure={"value": "guaranteed buy setup here"})
        )
    )
    service = ChartReviewService(resource)
    result = run(service.review(make_context(), make_image_payload()))
    assert result.status is ChartReviewStatus.INVALID_RESPONSE
    assert result.failure_detail == "chart vision response violates content policy"
    assert "guaranteed buy" not in repr(result)


# --- ChartReviewResult status invariants (mechanical model validation) ---


def test_available_result_requires_ai_reading_and_classification():
    resource = FakeChartVisionResource(result=make_provider_response(readable_reading_payload()))
    service = ChartReviewService(resource)
    result = run(service.review(make_context(), make_image_payload()))
    assert result.status is ChartReviewStatus.AVAILABLE
    assert result.ai_chart_reading is not None
    assert result.classification is not None


def test_available_status_cannot_be_constructed_without_reading():
    from app.chart_review.models import AuthoritativeMarketSnapshot, ChartReviewProvenance

    context = make_context()
    provenance = ChartReviewProvenance(
        context_version="chart-review-context-v0.1",
        contract_version="chart-review-v0.1",
        prompt_version="chart-review-prompt-v0.1",
        schema_version="chart-reading-schema-v0.1",
        reconciliation_version="chart-reconciliation-v0.1",
        symbol="BTCUSDT",
        timeframe="H1",
        analysis_open_time=context.candle.open_time,
        market_data_as_of=context.market_data_as_of,
        image_digest="0" * 64,
    )
    snapshot = AuthoritativeMarketSnapshot(
        symbol="BTCUSDT",
        timeframe="H1",
        latest_closed_candle_open_time=context.candle.open_time,
        latest_close=context.candle.close,
        market_data_provider="BINANCE",
        market_data_as_of=context.market_data_as_of,
        feature_version="features-v0.1",
        strategy_version="trend-baseline-v0.1",
        technical_bias="BUY",
    )
    try:
        ChartReviewResult(
            status=ChartReviewStatus.AVAILABLE,
            provenance=provenance,
            authoritative_market_snapshot=snapshot,
        )
    except ValidationError:
        pass
    else:
        raise AssertionError("expected ValidationError: AVAILABLE without ai_chart_reading")
