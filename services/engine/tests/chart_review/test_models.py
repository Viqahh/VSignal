"""Domain model provenance/immutability guarantees: every image-derived
observation is mechanically non-authoritative, models are frozen, extra
fields are forbidden, and provenance versions are exact."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.chart_review.image import ChartImageInput
from app.chart_review.models import (
    CHART_READING_SCHEMA_VERSION,
    CHART_RECONCILIATION_VERSION,
    CHART_REVIEW_CONTEXT_VERSION,
    CHART_REVIEW_CONTRACT_VERSION,
    CHART_REVIEW_PROMPT_VERSION,
    AiChartReading,
    AuthoritativeMarketSnapshot,
    ChartReading,
    ChartReviewProvenance,
    ChartReviewResult,
    ChartReviewStatus,
    ImageObservation,
    ReconciliationClassification,
)


def test_image_observation_source_is_always_image_extraction():
    obs = ImageObservation(value="anything")
    assert obs.source == "IMAGE_EXTRACTION"


def test_image_observation_authoritative_is_always_false():
    obs = ImageObservation(value="anything")
    assert obs.authoritative is False


def test_image_observation_authoritative_cannot_be_set_true():
    with pytest.raises(ValidationError):
        ImageObservation(value="anything", authoritative=True)


def test_image_observation_is_frozen():
    obs = ImageObservation(value="x")
    with pytest.raises(ValidationError):
        obs.value = "y"  # type: ignore[misc]


@pytest.mark.parametrize("extra_field", [{"confidence": 0.9}, {"verified": True}])
def test_image_observation_rejects_smuggled_extra_fields(extra_field):
    """Additional hardening: extra="forbid" rejects an unknown field
    rather than silently ignoring it -- a provider cannot smuggle in
    confidence/verified/etc. alongside a legitimate observation."""
    with pytest.raises(ValidationError):
        ImageObservation(value="x", **extra_field)


def test_image_observation_authoritative_true_remains_mechanically_impossible():
    with pytest.raises(ValidationError):
        ImageObservation(value="x", authoritative=True)


def test_nested_image_observation_extra_field_rejected_inside_chart_reading():
    with pytest.raises(ValidationError):
        ChartReading.model_validate(
            {"readable": True, "visible_symbol": {"value": "BTCUSDT", "confidence": 0.99}}
        )


def test_chart_reading_rejects_extra_fields():
    with pytest.raises(ValidationError):
        ChartReading(readable=True, made_up_field="nope")


def test_chart_reading_is_frozen():
    reading = ChartReading(readable=True)
    with pytest.raises(ValidationError):
        reading.readable = False  # type: ignore[misc]


def test_chart_reading_allows_all_fields_absent_except_readable():
    reading = ChartReading(readable=False)
    assert reading.visible_symbol is None
    assert reading.visible_price_levels == ()
    assert reading.limitations == ()


def test_ai_chart_reading_carries_digest_not_raw_bytes():
    image = ChartImageInput(mime_type="image/png", byte_length=10, content_digest="ab" * 32)
    ai_reading = AiChartReading(
        reading=ChartReading(readable=True),
        provider="FAKE",
        model="fake-vision-model-v1",
        image_digest=image.content_digest,
        schema_version=CHART_READING_SCHEMA_VERSION,
        prompt_version=CHART_REVIEW_PROMPT_VERSION,
    )
    assert ai_reading.image_digest == "ab" * 32
    assert not any(isinstance(value, bytes) for value in ai_reading.model_dump().values())


def test_price_observation_holds_decimal_not_float():
    obs = ImageObservation(value=Decimal("100.50"))
    assert obs.value == Decimal("100.50")
    assert isinstance(obs.value, Decimal)


def test_frozen_version_constants_exact():
    # A2C bumped the reading/contract/prompt triple to v0.2. The context
    # version and -- importantly -- the reconciliation version are
    # unchanged: A2C adds interpretation and changes no comparison rule.
    assert CHART_REVIEW_CONTEXT_VERSION == "chart-review-context-v0.1"
    assert CHART_READING_SCHEMA_VERSION == "chart-reading-schema-v0.2"
    assert CHART_REVIEW_CONTRACT_VERSION == "chart-review-v0.2"
    assert CHART_RECONCILIATION_VERSION == "chart-reconciliation-v0.2"
    assert CHART_REVIEW_PROMPT_VERSION == "chart-review-prompt-v0.3"


# --- Finding 2: visible_timestamp must be exactly UTC ---------------------


def test_naive_visible_timestamp_rejected():
    with pytest.raises(ValidationError):
        ChartReading(readable=True, visible_timestamp=ImageObservation(value=datetime(2024, 1, 1)))


def test_non_zero_utc_offset_visible_timestamp_rejected():
    offset_dt = datetime(2024, 1, 1, tzinfo=timezone(timedelta(hours=7)))
    with pytest.raises(ValidationError):
        ChartReading(readable=True, visible_timestamp=ImageObservation(value=offset_dt))


def test_exact_utc_visible_timestamp_accepted():
    utc_dt = datetime(2024, 1, 1, tzinfo=UTC)
    reading = ChartReading(readable=True, visible_timestamp=ImageObservation(value=utc_dt))
    assert reading.visible_timestamp.value == utc_dt


def test_naive_timestamp_cannot_reach_reconciliation_it_fails_schema_first():
    """A naive datetime must never reach `reconcile()` and risk a
    TypeError comparing naive vs. aware datetimes -- it is rejected at
    schema-validation time instead."""
    with pytest.raises(ValidationError):
        ChartReading.model_validate(
            {
                "readable": True,
                "visible_symbol": {"value": "BTCUSDT"},
                "visible_timeframe": {"value": "H1"},
                "visible_timestamp": {"value": "2024-01-01T00:00:00"},  # naive
                "visible_current_price": {"value": "100.5"},
            }
        )


# --- ChartReviewResult status invariants -----------------------------------


def _provenance() -> ChartReviewProvenance:
    return ChartReviewProvenance(
        context_version="chart-review-context-v0.1",
        contract_version="chart-review-v0.1",
        prompt_version="chart-review-prompt-v0.1",
        schema_version="chart-reading-schema-v0.1",
        reconciliation_version="chart-reconciliation-v0.2",
        symbol="BTCUSDT",
        timeframe="H1",
        analysis_open_time=datetime(2024, 6, 1, tzinfo=UTC),
        market_data_as_of=datetime(2024, 6, 1, tzinfo=UTC),
        image_digest="0" * 64,
    )


def _snapshot() -> AuthoritativeMarketSnapshot:
    return AuthoritativeMarketSnapshot(
        symbol="BTCUSDT",
        timeframe="H1",
        latest_closed_candle_open_time=datetime(2024, 6, 1, tzinfo=UTC),
        latest_close=Decimal("100.5"),
        market_data_provider="BINANCE",
        market_data_as_of=datetime(2024, 6, 1, tzinfo=UTC),
        feature_version="features-v0.1",
        strategy_version="trend-baseline-v0.1",
        technical_bias="BUY",
    )


def test_non_available_result_rejects_a_set_classification():
    ai_reading = AiChartReading(
        reading=ChartReading(readable=True),
        provider="FAKE",
        model="fake-vision-model-v1",
        image_digest="0" * 64,
        schema_version=CHART_READING_SCHEMA_VERSION,
        prompt_version=CHART_REVIEW_PROMPT_VERSION,
    )
    with pytest.raises(ValidationError):
        ChartReviewResult(
            status=ChartReviewStatus.PROVIDER_ERROR,
            provenance=_provenance(),
            authoritative_market_snapshot=_snapshot(),
            classification=ReconciliationClassification.MATCH,
            failure_detail="chart vision provider error",
        )
    # sanity: the same ai_reading value would be valid on AVAILABLE
    result = ChartReviewResult(
        status=ChartReviewStatus.AVAILABLE,
        provenance=_provenance(),
        authoritative_market_snapshot=_snapshot(),
        classification=ReconciliationClassification.MATCH,
        ai_chart_reading=ai_reading,
    )
    assert result.status is ChartReviewStatus.AVAILABLE


def test_non_available_result_rejects_a_set_ai_chart_reading():
    ai_reading = AiChartReading(
        reading=ChartReading(readable=True),
        provider="FAKE",
        model="fake-vision-model-v1",
        image_digest="0" * 64,
        schema_version=CHART_READING_SCHEMA_VERSION,
        prompt_version=CHART_REVIEW_PROMPT_VERSION,
    )
    with pytest.raises(ValidationError):
        ChartReviewResult(
            status=ChartReviewStatus.TIMEOUT,
            provenance=_provenance(),
            authoritative_market_snapshot=_snapshot(),
            ai_chart_reading=ai_reading,
        )


def test_failure_detail_type_rejects_arbitrary_strings():
    """Mechanical guarantee behind Finding 3: `failure_detail` is a fixed
    `Literal` set, not an arbitrary string -- a stray `str(exc)` anywhere
    in future code would fail construction immediately."""
    with pytest.raises(ValidationError):
        ChartReviewResult(
            status=ChartReviewStatus.PROVIDER_ERROR,
            provenance=_provenance(),
            authoritative_market_snapshot=_snapshot(),
            failure_detail="some arbitrary exception text: sk-secret-123",
        )
