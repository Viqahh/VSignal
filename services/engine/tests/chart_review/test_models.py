"""Domain model provenance/immutability guarantees: every image-derived
observation is mechanically non-authoritative, models are frozen, extra
fields are forbidden, and provenance versions are exact."""

from __future__ import annotations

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
    ChartReading,
    ImageObservation,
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
    assert CHART_REVIEW_CONTEXT_VERSION == "chart-review-context-v0.1"
    assert CHART_READING_SCHEMA_VERSION == "chart-reading-schema-v0.1"
    assert CHART_REVIEW_CONTRACT_VERSION == "chart-review-v0.1"
    assert CHART_RECONCILIATION_VERSION == "chart-reconciliation-v0.1"
    assert CHART_REVIEW_PROMPT_VERSION == "chart-review-prompt-v0.1"
