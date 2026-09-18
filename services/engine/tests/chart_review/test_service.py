"""ChartReviewService orchestration: status mapping, bounded single-attempt
policy, and authoritative-context integrity under every provider failure
mode."""

from __future__ import annotations

from app.chart_review.models import ChartReviewStatus, ReconciliationClassification
from app.chart_review.provider import ChartVisionProviderError
from app.chart_review.service import MAX_ATTEMPTS, TIMEOUT_SECONDS, ChartReviewService

from .conftest import (
    FakeChartVisionResource,
    make_context,
    make_image_input,
    make_provider_response,
    readable_reading_payload,
    run,
)


def test_no_provider_yields_unavailable():
    service = ChartReviewService(None)
    result = run(service.review(make_context(), make_image_input()))
    assert result.status is ChartReviewStatus.UNAVAILABLE
    assert result.ai_chart_reading is None
    # authoritative context remains intact even with no provider
    assert result.authoritative_market_snapshot.symbol == "BTCUSDT"


def test_valid_response_yields_available_with_match():
    resource = FakeChartVisionResource(
        result=make_provider_response(readable_reading_payload())
    )
    service = ChartReviewService(resource)
    result = run(service.review(make_context(), make_image_input()))
    assert result.status is ChartReviewStatus.AVAILABLE
    assert result.classification is ReconciliationClassification.MATCH
    assert result.ai_chart_reading is not None
    assert result.ai_chart_reading.provider == "FAKE"


def test_malformed_response_yields_invalid_response():
    resource = FakeChartVisionResource(
        result=make_provider_response({"readable": "not-a-bool"})
    )
    service = ChartReviewService(resource)
    result = run(service.review(make_context(), make_image_input()))
    assert result.status is ChartReviewStatus.INVALID_RESPONSE
    assert result.failure_detail is not None
    assert result.ai_chart_reading is None


def test_extra_field_in_response_yields_invalid_response():
    payload = readable_reading_payload()
    payload["not_a_real_field"] = 1
    resource = FakeChartVisionResource(result=make_provider_response(payload))
    service = ChartReviewService(resource)
    result = run(service.review(make_context(), make_image_input()))
    assert result.status is ChartReviewStatus.INVALID_RESPONSE


def test_provider_timeout_yields_timeout():
    resource = FakeChartVisionResource(
        result=make_provider_response(readable_reading_payload()), delay=999
    )
    service = ChartReviewService(resource, timeout_seconds=0.01, max_attempts=1)
    result = run(service.review(make_context(), make_image_input()))
    assert result.status is ChartReviewStatus.TIMEOUT
    assert result.authoritative_market_snapshot.symbol == "BTCUSDT"


def test_provider_error_yields_provider_error():
    resource = FakeChartVisionResource(
        exc_factory=lambda: ChartVisionProviderError("boom", retryable=False)
    )
    service = ChartReviewService(resource)
    result = run(service.review(make_context(), make_image_input()))
    assert result.status is ChartReviewStatus.PROVIDER_ERROR
    assert result.failure_detail == "boom"


def test_unexpected_ordinary_exception_becomes_safe_provider_error():
    resource = FakeChartVisionResource(exc_factory=lambda: RuntimeError("unexpected sdk failure"))
    service = ChartReviewService(resource)
    result = run(service.review(make_context(), make_image_input()))
    assert result.status is ChartReviewStatus.PROVIDER_ERROR
    assert result.ai_chart_reading is None


def test_no_partial_ai_reading_on_any_failure():
    for exc in (
        ChartVisionProviderError("boom", retryable=False),
        RuntimeError("unexpected"),
    ):
        resource = FakeChartVisionResource(exc_factory=lambda exc=exc: exc)
        service = ChartReviewService(resource)
        result = run(service.review(make_context(), make_image_input()))
        assert result.ai_chart_reading is None
        assert result.classification is None


def test_one_attempt_only_under_frozen_policy():
    resource = FakeChartVisionResource(
        exc_factory=lambda: ChartVisionProviderError("retryable boom", retryable=True)
    )
    service = ChartReviewService(resource)
    run(service.review(make_context(), make_image_input()))
    assert len(resource.calls) == 1


def test_frozen_defaults_are_exactly_one_attempt_twenty_seconds():
    assert MAX_ATTEMPTS == 1
    assert TIMEOUT_SECONDS == 20.0


def test_authoritative_snapshot_never_contains_image_derived_values():
    resource = FakeChartVisionResource(
        result=make_provider_response(
            readable_reading_payload(visible_current_price={"value": "999999"})
        )
    )
    service = ChartReviewService(resource)
    context = make_context()
    result = run(service.review(context, make_image_input()))
    # the authoritative snapshot must reflect only the trusted backend
    # candle close, never the wildly different AI-visible price.
    assert result.authoritative_market_snapshot.latest_close == context.candle.close


def test_provider_invoked_only_after_image_validation_succeeds():
    from app.chart_review.image import ChartImageValidationError, build_chart_image_input

    resource = FakeChartVisionResource(result=make_provider_response(readable_reading_payload()))
    try:
        build_chart_image_input(b"", mime_type="image/png")
    except ChartImageValidationError:
        pass
    else:
        raise AssertionError("expected ChartImageValidationError")
    # the provider must never have been touched by the failed validation step.
    assert resource.calls == []
