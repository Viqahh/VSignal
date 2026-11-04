"""Chart Review reconciliation across the whole supported surface.

The two owner UAT cases are regression examples, not the audit scope.
The supported (instrument, timeframe) combinations here are derived from
the engine's own capability registry via
`eligible_chart_review_timeframes()` -- never a hand-maintained list --
so an instrument or timeframe gaining or losing a verified OHLC
capability changes this matrix automatically.

This is synthetic regression coverage of reconciliation over the
declared capability surface. It is **not** evidence that 79 live
chart/provider combinations have been exercised against real charts.

Covered per combination: a canonical-ticker reading verifies; a
recognised display alias verifies identically; every supported display
form of the timeframe verifies; and a genuinely different instrument
stays a mismatch.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest

from app.api.chart_review_service import eligible_chart_review_timeframes
from app.chart_review.models import ChartReading, ImageObservation, ReconciliationClassification
from app.chart_review.reconciliation import (
    CHART_APPEARS_STALE,
    CHART_DISPLAY_ALIASES,
    CHART_SYMBOL_DIFFERS_FROM_SELECTED_MARKET,
    CHART_TIMEFRAME_DIFFERS_FROM_SELECTED_TIMEFRAME,
    normalize_visible_timeframe,
    reconcile,
    resolve_visible_symbol,
)
from app.cross_asset.domain import CANONICAL_INSTRUMENTS
from app.market_data.symbols import SUPPORTED_SYMBOLS
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2

from .conftest import OPEN_TIME, make_market_context

#: Every canonical market Chart Review can be asked about.
ALL_MARKETS = sorted({*SUPPORTED_SYMBOLS, *CANONICAL_INSTRUMENTS})

#: The supported surface, derived from the capability registry.
SUPPORTED_COMBINATIONS = [
    (symbol, timeframe)
    for symbol in ALL_MARKETS
    for timeframe in eligible_chart_review_timeframes(symbol)
]

#: Canonical timeframe -> every display form that must resolve to it.
TIMEFRAME_DISPLAY_FORMS = {
    "M1": ("M1", "1m", "1M"),
    "M5": ("M5", "5m"),
    "M15": ("M15", "15m"),
    "M30": ("M30", "30m"),
    "H1": ("H1", "1h"),
    "H4": ("H4", "4h"),
    "D1": ("D1", "1D", "1d"),
}


def _reading(symbol: str, timeframe: str, *, timestamp=OPEN_TIME) -> ChartReading:
    return ChartReading(
        readable=True,
        visible_symbol=ImageObservation(value=symbol),
        visible_timeframe=ImageObservation(value=timeframe),
        visible_timestamp=ImageObservation(value=timestamp),
        visible_current_price=ImageObservation(value=Decimal("100.5")),
    )


def _ids(combinations):
    return [f"{symbol}-{timeframe}" for symbol, timeframe in combinations]


# --- the derived surface itself -----------------------------------------


def test_the_supported_surface_is_not_empty_and_is_registry_derived():
    assert SUPPORTED_COMBINATIONS
    # Crypto carries the full expanded timeframe domain.
    for symbol in SUPPORTED_SYMBOLS:
        assert set(eligible_chart_review_timeframes(symbol)) == set(TIMEFRAME_SECONDS_V2)
    # An instrument with no verified OHLC capability offers nothing, and
    # is therefore absent from the matrix rather than silently included.
    unsupported = [s for s in ALL_MARKETS if not eligible_chart_review_timeframes(s)]
    assert set(unsupported).isdisjoint({symbol for symbol, _ in SUPPORTED_COMBINATIONS})


def test_an_unknown_market_offers_no_timeframes():
    assert eligible_chart_review_timeframes("NOT_A_MARKET") == ()


# --- every supported combination ----------------------------------------


@pytest.mark.parametrize(
    ("symbol", "timeframe"), SUPPORTED_COMBINATIONS, ids=_ids(SUPPORTED_COMBINATIONS)
)
def test_a_canonical_reading_verifies(symbol, timeframe):
    outcome = reconcile(make_market_context(symbol, timeframe), _reading(symbol, timeframe))
    assert outcome.classification is ReconciliationClassification.MATCH
    assert outcome.warnings == ()


@pytest.mark.parametrize(
    ("symbol", "timeframe"), SUPPORTED_COMBINATIONS, ids=_ids(SUPPORTED_COMBINATIONS)
)
def test_every_display_form_of_the_timeframe_verifies(symbol, timeframe):
    """A chart labelled "1h" must reconcile exactly like one labelled "H1"."""
    context = make_market_context(symbol, timeframe)
    for form in TIMEFRAME_DISPLAY_FORMS[timeframe]:
        assert normalize_visible_timeframe(form) == timeframe, form
        outcome = reconcile(context, _reading(symbol, form))
        assert outcome.classification is ReconciliationClassification.MATCH, form


@pytest.mark.parametrize(
    ("symbol", "timeframe"), SUPPORTED_COMBINATIONS, ids=_ids(SUPPORTED_COMBINATIONS)
)
def test_a_different_instrument_stays_a_mismatch(symbol, timeframe):
    other = next(market for market in ALL_MARKETS if market != symbol)
    outcome = reconcile(make_market_context(symbol, timeframe), _reading(other, timeframe))
    assert outcome.classification is ReconciliationClassification.SYMBOL_MISMATCH
    assert CHART_SYMBOL_DIFFERS_FROM_SELECTED_MARKET in outcome.warnings


@pytest.mark.parametrize(
    ("symbol", "timeframe"), SUPPORTED_COMBINATIONS, ids=_ids(SUPPORTED_COMBINATIONS)
)
def test_a_different_timeframe_stays_a_mismatch(symbol, timeframe):
    other = next(form for form in TIMEFRAME_SECONDS_V2 if form != timeframe)
    outcome = reconcile(make_market_context(symbol, timeframe), _reading(symbol, other))
    assert outcome.classification is ReconciliationClassification.TIMEFRAME_MISMATCH
    assert CHART_TIMEFRAME_DIFFERS_FROM_SELECTED_TIMEFRAME in outcome.warnings


@pytest.mark.parametrize(
    ("symbol", "timeframe"), SUPPORTED_COMBINATIONS, ids=_ids(SUPPORTED_COMBINATIONS)
)
def test_an_unrecognised_timeframe_label_is_never_guessed(symbol, timeframe):
    outcome = reconcile(make_market_context(symbol, timeframe), _reading(symbol, "weekly"))
    assert outcome.classification is ReconciliationClassification.TIMEFRAME_MISMATCH


# --- display aliases across the supported surface -----------------------

ALIASED_COMBINATIONS = [
    (alias, symbol, timeframe)
    for alias, symbol in sorted(CHART_DISPLAY_ALIASES.items())
    for timeframe in eligible_chart_review_timeframes(symbol)
]


@pytest.mark.parametrize(
    ("alias", "symbol", "timeframe"),
    ALIASED_COMBINATIONS,
    ids=[f"{alias}-{timeframe}" for alias, _, timeframe in ALIASED_COMBINATIONS],
)
def test_a_recognised_display_alias_verifies_like_its_ticker(alias, symbol, timeframe):
    assert resolve_visible_symbol(alias) == symbol
    outcome = reconcile(make_market_context(symbol, timeframe), _reading(alias, timeframe))
    assert outcome.classification is ReconciliationClassification.MATCH


@pytest.mark.parametrize(
    ("alias", "symbol", "timeframe"),
    ALIASED_COMBINATIONS,
    ids=[f"{alias}-{timeframe}" for alias, _, timeframe in ALIASED_COMBINATIONS],
)
def test_an_alias_does_not_mask_a_stale_chart(alias, symbol, timeframe):
    """The UAT Case B failure mode, across every aliased combination."""
    context = make_market_context(symbol, timeframe)
    stale = OPEN_TIME - timedelta(days=30)
    outcome = reconcile(context, _reading(alias, timeframe, timestamp=stale))
    assert outcome.classification is ReconciliationClassification.STALE_CHART
    assert CHART_APPEARS_STALE in outcome.warnings
