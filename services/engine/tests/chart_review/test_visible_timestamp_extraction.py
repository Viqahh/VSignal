"""`visible_timestamp` availability and the `CHART_CONTEXT_INCOMPLETE`
explanation -- the reported Chart Review outcome ("Visible Time: null",
`CHART_CONTEXT_INCOMPLETE`).

What the recorded result proves, and what it does not. `visible_timestamp`
was `null` while the symbol, timeframe and price were populated. That tells
us the provider returned no usable UTC timestamp; it does **not** tell us
whether the screenshot showed one. The original upload is not retained --
only `image_digest` reaches `ChartReviewResult` -- so nothing here asserts
what the image contained.

One thing it *does* settle mechanically: the null cannot have come from a
timestamp that was extracted and then refused by validation. A
`visible_timestamp` that fails `ChartReading` validation takes the whole
reading down -- `ChartReviewService` returns `INVALID_RESPONSE` with no
reading at all, and that path is terminal (`_generate_with_retry`
re-attempts transport failures only, never a schema failure). A reading
with other fields populated beside a null timestamp cannot be produced that
way. Both refusal modes are pinned below so that stays true.

The accepted A2A v0.1 contract is UTC-only: a timestamp that is naive, or
at a non-zero offset, is refused rather than normalized. Whether an
explicitly offset-labelled value should instead be converted is a contract
question, deliberately left to a separate contract/version review and not
decided here.

Every fixture is offline; no Gemini call is made.
"""

from __future__ import annotations

from datetime import timedelta, timezone

import pytest

from app.chart_review.gemini_prompt import GEMINI_CHART_SYSTEM_INSTRUCTION
from app.chart_review.models import ChartReading, ChartReviewStatus, ReconciliationClassification
from app.chart_review.reconciliation import (
    CHART_CONTEXT_INCOMPLETE,
    CHART_PRICE_CONTEXT_NOT_VISIBLE,
    CHART_SYMBOL_NOT_VISIBLE,
    CHART_TIMEFRAME_NOT_VISIBLE,
    CHART_TIMESTAMP_NOT_VISIBLE,
    reconcile,
)
from app.chart_review.service import ChartReviewService

from .conftest import (
    OPEN_TIME,
    FakeChartVisionResource,
    make_context,
    make_image_payload,
    make_provider_response,
    readable_reading_payload,
    run,
)


def _review(payload: dict):
    resource = FakeChartVisionResource(result=make_provider_response(payload))
    return run(ChartReviewService(resource).review(make_context(), make_image_payload()))


# --- What a refused timestamp actually does -------------------------------


@pytest.mark.parametrize(
    ("spelling", "raw"),
    [
        # Naive: the offset is unknown, so there is nothing to compare
        # against the authoritative UTC candle without guessing.
        ("naive", "2024-06-01T00:00:00"),
        # Explicit non-zero offset: refused under the accepted UTC-only
        # contract. Changing that is a contract decision, not this module's.
        ("offset-aware", OPEN_TIME.astimezone(timezone(timedelta(hours=8))).isoformat()),
    ],
)
def test_a_refused_timestamp_takes_the_whole_reading_down(spelling, raw):
    """So a null timestamp beside populated fields cannot have come from
    validation -- which is what rules that cause out for the reported
    outcome."""
    result = _review(readable_reading_payload(visible_timestamp={"value": raw}))

    assert result.status is ChartReviewStatus.INVALID_RESPONSE, spelling
    assert result.failure_detail == "invalid chart vision response"
    # No partial reading survives: there is no null-timestamp reading here.
    assert result.ai_chart_reading is None
    assert result.classification is None
    # Authoritative data survives an unusable AI reading.
    assert result.authoritative_market_snapshot.latest_close is not None


def test_no_offset_is_ever_inferred_for_a_naive_timestamp():
    reading_payload = readable_reading_payload(visible_timestamp={"value": "2024-06-01T00:00:00"})
    with pytest.raises(Exception) as refusal:
        ChartReading.model_validate(reading_payload)
    assert "UTC" in str(refusal.value)


# --- The reported outcome: no timestamp supplied --------------------------


def test_an_absent_timestamp_names_itself_and_keeps_every_other_observation():
    """The reported shape. The classification and the
    `CHART_CONTEXT_INCOMPLETE` warning are unchanged; the result now also
    says which element was missing, and nothing the provider did read is
    discarded."""
    result = _review(readable_reading_payload(visible_timestamp=None))

    assert result.status is ChartReviewStatus.AVAILABLE
    assert result.classification is ReconciliationClassification.MISSING_CONTEXT
    assert result.warnings[0] == CHART_CONTEXT_INCOMPLETE
    assert CHART_TIMESTAMP_NOT_VISIBLE in result.warnings
    # Only the absent element is named.
    assert CHART_SYMBOL_NOT_VISIBLE not in result.warnings
    assert CHART_TIMEFRAME_NOT_VISIBLE not in result.warnings
    assert CHART_PRICE_CONTEXT_NOT_VISIBLE not in result.warnings

    reading = result.ai_chart_reading.reading
    assert reading.visible_timestamp is None
    assert reading.visible_symbol.value == "BTCUSDT"
    assert reading.visible_current_price.value is not None
    # Nothing read off the image is promoted, and the authoritative
    # snapshot is untouched by an unreconcilable reading.
    assert reading.visible_symbol.authoritative is False
    assert result.authoritative_market_snapshot.symbol == "BTCUSDT"


@pytest.mark.parametrize(
    ("absent_field", "expected_warning"),
    [
        ("visible_symbol", CHART_SYMBOL_NOT_VISIBLE),
        ("visible_timeframe", CHART_TIMEFRAME_NOT_VISIBLE),
        ("visible_timestamp", CHART_TIMESTAMP_NOT_VISIBLE),
    ],
)
def test_each_missing_required_element_is_named(absent_field, expected_warning):
    reading = ChartReading.model_validate(readable_reading_payload(**{absent_field: None}))
    outcome = reconcile(make_context(), reading)
    assert outcome.classification is ReconciliationClassification.MISSING_CONTEXT
    assert outcome.warnings[0] == CHART_CONTEXT_INCOMPLETE
    assert expected_warning in outcome.warnings


def test_absent_price_context_means_neither_a_current_price_nor_any_level():
    reading = ChartReading.model_validate(
        readable_reading_payload(visible_current_price=None, visible_price_levels=[])
    )
    outcome = reconcile(make_context(), reading)
    assert CHART_PRICE_CONTEXT_NOT_VISIBLE in outcome.warnings

    # A visible level alone is enough price context, so it is not named.
    with_level = ChartReading.model_validate(
        readable_reading_payload(
            visible_current_price=None, visible_price_levels=[{"value": "100.5"}]
        )
    )
    assert CHART_PRICE_CONTEXT_NOT_VISIBLE not in reconcile(make_context(), with_level).warnings


def test_several_absent_elements_are_all_named_in_a_stable_order():
    reading = ChartReading.model_validate(
        readable_reading_payload(
            visible_symbol=None,
            visible_timestamp=None,
            visible_current_price=None,
            visible_price_levels=[],
        )
    )
    outcome = reconcile(make_context(), reading)
    assert outcome.warnings == (
        CHART_CONTEXT_INCOMPLETE,
        CHART_SYMBOL_NOT_VISIBLE,
        CHART_TIMESTAMP_NOT_VISIBLE,
        CHART_PRICE_CONTEXT_NOT_VISIBLE,
    )


def test_the_generic_warning_is_always_first_and_always_present():
    """Backward compatibility: a consumer that only knows
    `CHART_CONTEXT_INCOMPLETE` -- including a persisted A5 History
    artifact replayed through the same UI -- still finds it, in the same
    leading position, whatever is appended after it."""
    for overrides in (
        {"visible_timestamp": None},
        {"visible_symbol": None, "visible_timeframe": None},
        {"visible_current_price": None, "visible_price_levels": []},
    ):
        reading = ChartReading.model_validate(readable_reading_payload(**overrides))
        outcome = reconcile(make_context(), reading)
        assert outcome.classification is ReconciliationClassification.MISSING_CONTEXT
        assert outcome.warnings[0] == CHART_CONTEXT_INCOMPLETE


def test_a_complete_context_names_nothing():
    """The new warnings never appear on a reading that has the context --
    they are not a general-purpose annotation."""
    outcome = reconcile(make_context(), ChartReading.model_validate(readable_reading_payload()))
    assert outcome.classification is ReconciliationClassification.MATCH
    for warning in (
        CHART_CONTEXT_INCOMPLETE,
        CHART_SYMBOL_NOT_VISIBLE,
        CHART_TIMEFRAME_NOT_VISIBLE,
        CHART_TIMESTAMP_NOT_VISIBLE,
        CHART_PRICE_CONTEXT_NOT_VISIBLE,
    ):
        assert warning not in outcome.warnings


# --- the only guard against a manufactured UTC reading ------------------


def test_the_prompt_still_forbids_an_unsafe_utc_interpretation():
    """VSignal cannot verify that a chart's clock was UTC.

    The schema validator rejects a naive or offset datetime, but a model
    that reads a local exchange clock and *asserts* it as `+00:00`
    produces a value the engine has no way to contradict -- it would be
    compared against the authoritative UTC candle as if verified. The
    prompt instruction below is therefore the only safeguard against a
    manufactured UTC timestamp, so it must never be silently dropped.

    Strengthening this into something mechanically checkable (for
    instance, having the reading carry the timezone label it actually
    observed) would change `ChartReading` and so require a
    `CHART_READING_SCHEMA_VERSION` bump -- documented as a follow-up for
    PM approval rather than done here.
    """
    instruction = GEMINI_CHART_SYSTEM_INSTRUCTION
    assert "Return visible_timestamp only when a timestamp AND a safe UTC" in instruction
    assert "interpretation of it are both actually supportable" in instruction
    assert "leave visible_timestamp" in instruction and "null" in instruction
    # And the general rule that a missing field is never invented.
    assert "Do not manufacture a missing field" in instruction


# --- the header-absent chart (Phase 3 Gate C fixture gap) --------------


def test_a_header_absent_chart_is_missing_context_not_a_guess():
    """Phase 3 Gate C intended to test "reports unknown rather than
    guesses" with a dimmed, shrunken chart header. The model read that
    header correctly (BTCUSDT/H1, both accurate), so MATCH was the right
    classification and nothing was invented -- a fixture coverage gap,
    not a model failure. The replacement synthetic fixture omits the
    symbol/timeframe text outright. This pins what the reconciler must do
    with the reading such a chart produces; it is the offline proof, and
    the live run is deferred to the Phase 4 canary.
    """
    reading = ChartReading.model_validate(
        readable_reading_payload(visible_symbol=None, visible_timeframe=None)
    )
    outcome = reconcile(make_context(), reading)
    assert outcome.classification is ReconciliationClassification.MISSING_CONTEXT
    assert outcome.warnings == (
        CHART_CONTEXT_INCOMPLETE,
        CHART_SYMBOL_NOT_VISIBLE,
        CHART_TIMEFRAME_NOT_VISIBLE,
    )
    # Absence is never resolved from the authoritative context: a missing
    # symbol stays missing rather than being filled in from the request.
    assert reading.visible_symbol is None
    assert reading.visible_timeframe is None
