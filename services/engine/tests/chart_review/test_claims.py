"""Chart Review claims policy: affirmative guaranteed-profit/prediction
claims rejected in the provider's own interpretive prose
(`trend_structure`/`limitations`), negative safety wording allowed, and
literal screenshot content (`annotations`/`visible_indicators`) preserved
verbatim as non-authoritative image-derived observations — never scanned,
never rejected, never promoted into VSignal's own interpretation."""

from __future__ import annotations

import pytest

from app.chart_review.claims import find_unsupported_claim, validate_chart_reading_claims
from app.chart_review.models import ChartReading, ImageObservation


def _obs(value: str) -> ImageObservation:
    return ImageObservation(value=value)


@pytest.mark.parametrize(
    "text",
    [
        "This chart shows guaranteed profit ahead.",
        "A guaranteed buy signal.",
        "Win probability is high.",
        "The probability of profit is 90%.",
        "This is a validated confidence pattern.",
        "The price is certain to rise from here.",
        "pasti profit besok",
        "pasti naik ke atas",
        "pasti turun tajam",
    ],
)
def test_affirmative_claims_rejected(text):
    assert find_unsupported_claim(text) is not None


@pytest.mark.parametrize(
    "text",
    [
        "This is not guaranteed profit.",
        "This is not a guarantee of profit.",
        "tidak pasti naik",
        "bukan pasti profit",
        "The chart shows a bullish structure with no confidence claim.",
    ],
)
def test_negative_safety_wording_allowed(text):
    assert find_unsupported_claim(text) is None


def test_trend_structure_claim_rejected():
    reading = ChartReading(readable=True, trend_structure=_obs("guaranteed buy setup"))
    assert validate_chart_reading_claims(reading) is not None


def test_limitations_claim_rejected():
    reading = ChartReading(readable=True, limitations=("validated confidence pattern seen",))
    assert validate_chart_reading_claims(reading) is not None


def test_no_claim_hit_on_clean_reading():
    reading = ChartReading(readable=True)
    assert validate_chart_reading_claims(reading) is None


# --- Finding 5 (external review): a literal screenshot annotation is
# image/user content, not a VSignal claim, and must never be rejected or
# cause the whole ChartReading to be treated as INVALID_RESPONSE. ---------


def test_literal_annotation_with_prohibited_phrase_is_preserved_not_rejected():
    """Regression per external review: an annotation drawn/visible on the
    screenshot itself containing "win probability 95%" is the user's/
    chart's own content, not VSignal's claim -- it must remain a labeled,
    non-authoritative IMAGE_EXTRACTION observation and must NOT make the
    whole ChartReading INVALID_RESPONSE."""
    reading = ChartReading(readable=True, annotations=(_obs("win probability 95%"),))
    assert validate_chart_reading_claims(reading) is None
    assert reading.annotations[0].value == "win probability 95%"
    assert reading.annotations[0].source == "IMAGE_EXTRACTION"
    assert reading.annotations[0].authoritative is False


def test_literal_visible_indicator_with_prohibited_phrase_is_preserved_not_rejected():
    reading = ChartReading(
        readable=True, visible_indicators=(_obs("guaranteed buy arrow drawn by user"),)
    )
    assert validate_chart_reading_claims(reading) is None
    assert reading.visible_indicators[0].source == "IMAGE_EXTRACTION"
    assert reading.visible_indicators[0].authoritative is False


def test_provider_authored_trend_interpretation_with_prohibited_phrase_still_rejected():
    """Contrast case: trend_structure is the provider's OWN interpretive
    judgment (not literal screenshot text), so it remains scanned and
    rejected."""
    reading = ChartReading(readable=True, trend_structure=_obs("guaranteed buy"))
    assert validate_chart_reading_claims(reading) is not None


def test_safe_annotation_preserved_as_image_observation_not_rejected():
    reading = ChartReading(readable=True, annotations=(_obs("user drew a horizontal line"),))
    assert validate_chart_reading_claims(reading) is None
    assert reading.annotations[0].source == "IMAGE_EXTRACTION"
    assert reading.annotations[0].authoritative is False
