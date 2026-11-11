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


@pytest.mark.parametrize(
    "text",
    [
        "No annotation plus guaranteed profit awaits.",
        "No label because guaranteed profit awaits.",
        "Not a forecast and guaranteed profit follows.",
        "No caveat; win probability is high.",
        "Tidak ada penafian tetapi pasti naik.",
    ],
)
def test_a_denial_reaches_only_the_claim_it_denies(text: str) -> None:
    """A negation denies the claim it is linked to, not whatever follows a
    conjunction or an unrecognised joiner. The proximity lookback that
    once lived here accepted all of these."""
    assert find_unsupported_claim(text) is not None


@pytest.mark.parametrize(
    "text",
    [
        "This is not guaranteed profit.",
        "No win probability is implied.",
        "The chart does not establish a win probability.",
        "This is not a guaranteed buy or guaranteed sell.",
        "Ini bukan pasti naik.",
        "Ini bukan ukuran pasti profit.",
    ],
)
def test_recognised_denial_constructions_are_accepted(text: str) -> None:
    assert find_unsupported_claim(text) is None


def test_the_claim_scope_is_unchanged_by_the_policy() -> None:
    """A conjunction inside literal screenshot content is still never
    scanned: scope is decided before the policy runs."""
    reading = ChartReading(
        readable=True,
        annotations=(_obs("No caveat and guaranteed profit awaits, drawn by the user"),),
        trend_structure=_obs("This is not guaranteed profit."),
        limitations=("The chart does not establish a win probability.",),
    )
    assert validate_chart_reading_claims(reading) is None


def test_a_leaked_denial_in_a_limitation_is_rejected() -> None:
    reading = ChartReading(
        readable=True,
        limitations=("No timestamp was visible and guaranteed profit awaits.",),
    )
    assert validate_chart_reading_claims(reading) is not None


@pytest.mark.parametrize(
    "text",
    [
        "No guaranteed buy or guaranteed profit awaits.",
        "No win probability or probability of profit is high.",
        "Bukan pasti naik atau pasti profit menanti.",
    ],
)
def test_an_or_chain_does_not_excuse_an_asserted_claim(text: str) -> None:
    assert find_unsupported_claim(text) is not None


def test_an_or_chain_that_closes_its_clause_is_still_a_denial() -> None:
    assert find_unsupported_claim("Ini bukan pasti naik atau pasti turun.") is None


def test_an_asserted_or_chain_in_a_limitation_is_rejected() -> None:
    reading = ChartReading(
        readable=True,
        limitations=("No guaranteed buy or guaranteed profit awaits.",),
    )
    assert validate_chart_reading_claims(reading) is not None


@pytest.mark.parametrize(
    "text",
    [
        "No win probability or probability of profit: high.",
        "No guaranteed buy or guaranteed profit; assured.",
    ],
)
def test_a_chained_denial_ends_only_at_a_sentence_terminator(text: str) -> None:
    assert find_unsupported_claim(text) is not None
