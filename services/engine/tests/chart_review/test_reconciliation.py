"""Deterministic reconciliation: exact classification precedence, the stale
rule's exact boundary, the price-conflict rule's exact boundary, and warning
preservation."""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.chart_review.models import ChartReading, ImageObservation, ReconciliationClassification
from app.chart_review.reconciliation import (
    CHART_APPEARS_STALE,
    CHART_CONTEXT_INCOMPLETE,
    CHART_PRICE_COMPARISON_UNAVAILABLE,
    CHART_PRICE_CONFLICTS_WITH_AUTHORITATIVE_DATA,
    CHART_READING_UNAVAILABLE,
    CHART_SYMBOL_DIFFERS_FROM_SELECTED_MARKET,
    CHART_TIMEFRAME_DIFFERS_FROM_SELECTED_TIMEFRAME,
    STALE_AFTER_BARS,
    normalize_visible_symbol,
    normalize_visible_timeframe,
    reconcile,
)

from .conftest import OPEN_TIME, make_candle, make_context, make_feature_row


def _obs(value):
    return ImageObservation(value=value)


def _reading(**overrides) -> ChartReading:
    data = dict(
        readable=True,
        visible_symbol=_obs("BTCUSDT"),
        visible_timeframe=_obs("H1"),
        visible_timestamp=_obs(OPEN_TIME),
        visible_current_price=_obs__decimal("100.5"),
    )
    data.update(overrides)
    return ChartReading(**data)


def _obs__decimal(value):
    from decimal import Decimal

    return ImageObservation(value=Decimal(value))


# --- symbol/timeframe normalization -----------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("btc/usdt", "BTCUSDT"),
        ("BTC-USDT", "BTCUSDT"),
        ("BTCUSDT", "BTCUSDT"),
        ("btcusdt", "BTCUSDT"),
    ],
)
def test_normalize_visible_symbol(raw, expected):
    assert normalize_visible_symbol(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("15m", "M15"), ("1h", "H1"), ("4h", "H4"), ("H1", "H1"), ("weird", None)],
)
def test_normalize_visible_timeframe(raw, expected):
    assert normalize_visible_timeframe(raw) == expected


# --- precedence: exact MATCH --------------------------------------------


def test_exact_match():
    context = make_context()
    outcome = reconcile(context, _reading())
    assert outcome.classification is ReconciliationClassification.MATCH
    assert outcome.warnings == ()


# --- precedence: 1. UNREADABLE_CHART -------------------------------------


def test_unreadable_precedence_over_everything_else():
    context = make_context()
    reading = _reading(
        readable=False,
        visible_symbol=_obs("WRONG"),  # would also be a symbol mismatch
    )
    outcome = reconcile(context, reading)
    assert outcome.classification is ReconciliationClassification.UNREADABLE_CHART
    assert CHART_READING_UNAVAILABLE in outcome.warnings


# --- precedence: 2. MISSING_CONTEXT --------------------------------------


def test_missing_context_when_symbol_absent():
    context = make_context()
    reading = _reading(visible_symbol=None)
    outcome = reconcile(context, reading)
    assert outcome.classification is ReconciliationClassification.MISSING_CONTEXT
    assert CHART_CONTEXT_INCOMPLETE in outcome.warnings


def test_missing_context_when_timeframe_absent():
    context = make_context()
    outcome = reconcile(context, _reading(visible_timeframe=None))
    assert outcome.classification is ReconciliationClassification.MISSING_CONTEXT


def test_missing_context_when_no_price_information():
    context = make_context()
    outcome = reconcile(
        context, _reading(visible_current_price=None, visible_price_levels=())
    )
    assert outcome.classification is ReconciliationClassification.MISSING_CONTEXT


def test_missing_context_when_timestamp_absent():
    """Frozen A2A spec: an absent visible timestamp is part of the minimum
    MATCH-capable context — it must never be silently treated as MATCH,
    since staleness/current-price reconciliation cannot be performed
    without it."""
    context = make_context()
    reading = _reading(visible_timestamp=None)
    outcome = reconcile(context, reading)
    assert outcome.classification is ReconciliationClassification.MISSING_CONTEXT
    assert CHART_CONTEXT_INCOMPLETE in outcome.warnings
    assert CHART_APPEARS_STALE not in outcome.warnings


def test_missing_context_precedes_symbol_mismatch():
    context = make_context()
    reading = _reading(visible_timeframe=None, visible_symbol=_obs("WRONG"))
    outcome = reconcile(context, reading)
    assert outcome.classification is ReconciliationClassification.MISSING_CONTEXT


# --- precedence: 3/4. SYMBOL_MISMATCH / TIMEFRAME_MISMATCH --------------


def test_symbol_mismatch():
    context = make_context()
    outcome = reconcile(context, _reading(visible_symbol=_obs("ETH/USDT")))
    assert outcome.classification is ReconciliationClassification.SYMBOL_MISMATCH
    assert CHART_SYMBOL_DIFFERS_FROM_SELECTED_MARKET in outcome.warnings


def test_timeframe_mismatch():
    context = make_context()
    outcome = reconcile(context, _reading(visible_timeframe=_obs("15m")))
    assert outcome.classification is ReconciliationClassification.TIMEFRAME_MISMATCH
    assert CHART_TIMEFRAME_DIFFERS_FROM_SELECTED_TIMEFRAME in outcome.warnings


def test_symbol_mismatch_precedes_timeframe_mismatch():
    context = make_context()
    reading = _reading(visible_symbol=_obs("ETHUSDT"), visible_timeframe=_obs("15m"))
    outcome = reconcile(context, reading)
    assert outcome.classification is ReconciliationClassification.SYMBOL_MISMATCH
    # both warnings preserved even though classification uses precedence
    assert CHART_SYMBOL_DIFFERS_FROM_SELECTED_MARKET in outcome.warnings
    assert CHART_TIMEFRAME_DIFFERS_FROM_SELECTED_TIMEFRAME in outcome.warnings


# --- precedence: 5. STALE_CHART, exact boundary --------------------------


def test_stale_chart_when_older_than_boundary():
    context = make_context()
    timeframe_seconds = 3600  # H1
    stale_timestamp = OPEN_TIME - timedelta(seconds=timeframe_seconds * STALE_AFTER_BARS + 1)
    outcome = reconcile(context, _reading(visible_timestamp=_obs(stale_timestamp)))
    assert outcome.classification is ReconciliationClassification.STALE_CHART
    assert CHART_APPEARS_STALE in outcome.warnings


def test_exact_boundary_is_not_stale():
    context = make_context()
    timeframe_seconds = 3600
    boundary_timestamp = OPEN_TIME - timedelta(seconds=timeframe_seconds * STALE_AFTER_BARS)
    outcome = reconcile(context, _reading(visible_timestamp=_obs(boundary_timestamp)))
    assert outcome.classification is ReconciliationClassification.MATCH


def test_absent_timestamp_is_missing_context_not_guessed_stale():
    """Superseded interpretation, kept as an explicit regression: an absent
    timestamp must classify as MISSING_CONTEXT (see
    `test_missing_context_when_timestamp_absent`), never as a guessed
    STALE_CHART and never as a silent MATCH."""
    context = make_context()
    outcome = reconcile(context, _reading(visible_timestamp=None))
    assert outcome.classification is ReconciliationClassification.MISSING_CONTEXT
    assert CHART_APPEARS_STALE not in outcome.warnings


def test_stale_precedes_data_conflict():
    context = make_context()
    timeframe_seconds = 3600
    stale_timestamp = OPEN_TIME - timedelta(seconds=timeframe_seconds * STALE_AFTER_BARS + 1)
    # A price wildly different from authoritative close AND a stale timestamp:
    # since the timestamp doesn't match the authoritative candle, the price
    # conflict check is itself unavailable, but staleness must still win by
    # precedence if a conflict happened to be computable.
    outcome = reconcile(
        context,
        _reading(
            visible_timestamp=_obs(stale_timestamp),
            visible_current_price=_obs__decimal("999"),
        ),
    )
    assert outcome.classification is ReconciliationClassification.STALE_CHART


# --- precedence: 6. DATA_CONFLICT ----------------------------------------


def test_current_price_conflict_over_one_atr():
    context = make_context()  # atr14 == 1.0, close == 100.5
    outcome = reconcile(context, _reading(visible_current_price=_obs__decimal("102.0")))
    assert outcome.classification is ReconciliationClassification.DATA_CONFLICT
    assert CHART_PRICE_CONFLICTS_WITH_AUTHORITATIVE_DATA in outcome.warnings
    assert CHART_PRICE_COMPARISON_UNAVAILABLE not in outcome.warnings


def test_exactly_one_atr_is_not_a_conflict_strict_greater_than():
    """Exact current candle + valid ATR + within threshold: MATCH, no
    unavailable warning — the comparison ran and found no conflict."""
    context = make_context()  # atr14 == 1.0, close == 100.5
    outcome = reconcile(context, _reading(visible_current_price=_obs__decimal("101.5")))
    assert outcome.classification is ReconciliationClassification.MATCH
    assert CHART_PRICE_CONFLICTS_WITH_AUTHORITATIVE_DATA not in outcome.warnings
    assert CHART_PRICE_COMPARISON_UNAVAILABLE not in outcome.warnings


def test_support_resistance_alone_never_causes_conflict():
    """visible_current_price absent, only other price levels present: no
    comparison-unavailable warning is manufactured merely because current-
    price comparison is inapplicable."""
    context = make_context()
    reading = _reading(
        visible_current_price=None,
        visible_price_levels=(_obs__decimal("50.0"),),
        support_candidates=(_obs__decimal("50.0"),),
        resistance_candidates=(_obs__decimal("500.0"),),
    )
    outcome = reconcile(context, reading)
    assert outcome.classification is ReconciliationClassification.MATCH
    assert CHART_PRICE_COMPARISON_UNAVAILABLE not in outcome.warnings
    assert CHART_PRICE_CONFLICTS_WITH_AUTHORITATIVE_DATA not in outcome.warnings


def test_no_exact_reference_candle_surfaces_comparison_unavailable():
    """No exact reference candle exists for visible_timestamp + a visible
    current price was supplied: MATCH with CHART_PRICE_COMPARISON_UNAVAILABLE,
    never silently MATCH with no warning."""
    context = make_context()
    unrelated_timestamp = OPEN_TIME - timedelta(minutes=30)  # not stale, no exact candle
    outcome = reconcile(
        context,
        _reading(
            visible_timestamp=_obs(unrelated_timestamp),
            visible_current_price=_obs__decimal("999"),
        ),
    )
    assert outcome.classification is ReconciliationClassification.MATCH
    assert CHART_PRICE_COMPARISON_UNAVAILABLE in outcome.warnings
    assert CHART_PRICE_CONFLICTS_WITH_AUTHORITATIVE_DATA not in outcome.warnings


def test_chart_timestamp_not_matching_any_authoritative_candle_preserves_warning_when_stale():
    """Higher-precedence STALE_CHART still wins the top-level
    classification, but the comparison-unavailable warning is preserved
    alongside it when applicable."""
    context = make_context()
    unrelated_timestamp = OPEN_TIME - timedelta(days=30)
    outcome = reconcile(
        context,
        _reading(
            visible_timestamp=_obs(unrelated_timestamp),
            visible_current_price=_obs__decimal("999"),
        ),
    )
    assert outcome.classification is ReconciliationClassification.STALE_CHART
    assert CHART_APPEARS_STALE in outcome.warnings
    assert CHART_PRICE_COMPARISON_UNAVAILABLE in outcome.warnings


def test_recent_candle_match_without_atr_surfaces_comparison_unavailable():
    """A recent (non-current) candle matches the visible timestamp
    exactly, but ATR is only known for context.candle — the comparison is
    unavailable, not guessed as "no conflict"."""
    earlier_time = OPEN_TIME - timedelta(hours=1)
    recent = make_candle(open_time=earlier_time, close_time=earlier_time + timedelta(minutes=59))
    context = make_context(recent_candles=(recent,))
    # earlier_time is within the non-stale window
    # (STALE_AFTER_BARS=2 -> boundary is OPEN_TIME - 2h).
    outcome = reconcile(
        context,
        _reading(visible_timestamp=_obs(earlier_time), visible_current_price=_obs__decimal("999")),
    )
    assert outcome.classification is ReconciliationClassification.MATCH
    assert CHART_PRICE_COMPARISON_UNAVAILABLE in outcome.warnings
    assert CHART_PRICE_CONFLICTS_WITH_AUTHORITATIVE_DATA not in outcome.warnings


def test_atr_none_surfaces_comparison_unavailable():
    context = make_context(features=make_feature_row(atr14=None))
    outcome = reconcile(context, _reading(visible_current_price=_obs__decimal("999")))
    assert outcome.classification is ReconciliationClassification.MATCH
    assert CHART_PRICE_COMPARISON_UNAVAILABLE in outcome.warnings
    assert CHART_PRICE_CONFLICTS_WITH_AUTHORITATIVE_DATA not in outcome.warnings


def test_atr_non_finite_surfaces_comparison_unavailable():
    context = make_context(features=make_feature_row(atr14=float("nan")))
    outcome = reconcile(context, _reading(visible_current_price=_obs__decimal("999")))
    assert outcome.classification is ReconciliationClassification.MATCH
    assert CHART_PRICE_COMPARISON_UNAVAILABLE in outcome.warnings


def test_atr_non_positive_surfaces_comparison_unavailable():
    context = make_context(features=make_feature_row(atr14=0.0))
    outcome = reconcile(context, _reading(visible_current_price=_obs__decimal("999")))
    assert outcome.classification is ReconciliationClassification.MATCH
    assert CHART_PRICE_COMPARISON_UNAVAILABLE in outcome.warnings


# --- multiple issues preserve all warnings -------------------------------


def test_multiple_issues_preserve_all_warnings_precedence_still_applies():
    context = make_context()
    timeframe_seconds = 3600
    stale_timestamp = OPEN_TIME - timedelta(seconds=timeframe_seconds * STALE_AFTER_BARS + 1)
    reading = _reading(
        visible_symbol=_obs("ETHUSDT"),
        visible_timeframe=_obs("15m"),
        visible_timestamp=_obs(stale_timestamp),
    )
    outcome = reconcile(context, reading)
    assert outcome.classification is ReconciliationClassification.SYMBOL_MISMATCH
    assert CHART_SYMBOL_DIFFERS_FROM_SELECTED_MARKET in outcome.warnings
    assert CHART_TIMEFRAME_DIFFERS_FROM_SELECTED_TIMEFRAME in outcome.warnings
    assert CHART_APPEARS_STALE in outcome.warnings
    # the stale timestamp also has no exact reference candle, so the
    # comparison-unavailable warning is preserved too, even though
    # SYMBOL_MISMATCH wins the top-level classification.
    assert CHART_PRICE_COMPARISON_UNAVAILABLE in outcome.warnings
