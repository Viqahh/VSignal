"""The closed chart-display alias registry.

Covers the owner UAT Case B defect (an XAUUSD chart whose vision reading
returned TradingView's description line, "Gold Spot / U.S. Dollar", was
classified `SYMBOL_MISMATCH` and so hid the genuine `STALE_CHART`
finding) and -- just as importantly -- pins that the registry stays
closed: a broad family name such as "Gold" must still resolve to
nothing, so a genuinely different instrument stays a genuine mismatch.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest

from app.chart_review import reconciliation
from app.chart_review.context import (
    CROSS_ASSET_FEATURE_VERSION,
    STRATEGY_VERSIONS,
    ChartReviewCandle,
    ChartReviewContext,
    ChartReviewFeatureFacts,
    ChartReviewSignalFacts,
)
from app.chart_review.models import (
    CHART_REVIEW_CONTEXT_VERSION,
    ChartReading,
    ImageObservation,
    ReconciliationClassification,
)
from app.chart_review.reconciliation import (
    _CANONICAL_MARKETS,
    CHART_APPEARS_STALE,
    CHART_DISPLAY_ALIASES,
    CHART_SYMBOL_DIFFERS_FROM_SELECTED_MARKET,
    _carries_its_ticker,
    normalize_visible_symbol,
    reconcile,
    resolve_visible_symbol,
)
from app.signals.models import Direction

from .conftest import MARKET_DATA_AS_OF, OPEN_TIME


def _reading(symbol: str, *, timestamp=OPEN_TIME, price="100.5") -> ChartReading:
    return ChartReading(
        readable=True,
        visible_symbol=ImageObservation(value=symbol),
        visible_timeframe=ImageObservation(value="H1"),
        visible_timestamp=ImageObservation(value=timestamp),
        visible_current_price=ImageObservation(value=Decimal(price)),
    )


def _gold_context() -> ChartReviewContext:
    """An XAUUSD/H1 context as the cross-asset builder projects one.

    Built directly rather than through `build_cross_asset_chart_review_context()`
    because reconciliation consumes only the context -- the accepted
    cross-asset projection has its own tests.
    """
    candle = ChartReviewCandle(
        symbol="XAUUSD",
        timeframe="H1",
        open_time=OPEN_TIME,
        close=Decimal("100.5"),
        provider="twelve_data",
    )
    return ChartReviewContext(
        context_version=CHART_REVIEW_CONTEXT_VERSION,
        selected_symbol="XAUUSD",
        selected_timeframe="H1",
        candle=candle,
        features=ChartReviewFeatureFacts(
            feature_version=CROSS_ASSET_FEATURE_VERSION, atr14=1.0
        ),
        signal=ChartReviewSignalFacts(
            strategy_version=STRATEGY_VERSIONS[next(iter(STRATEGY_VERSIONS))],
            direction=Direction.BUY,
            analysis_open_time=OPEN_TIME,
        ),
        market_data_as_of=MARKET_DATA_AS_OF,
        recent_candles=(candle,),
    )


# --- the registry's own invariants --------------------------------------


def test_every_alias_resolves_to_a_canonical_market():
    for key, instrument in CHART_DISPLAY_ALIASES.items():
        assert instrument in _CANONICAL_MARKETS, key


def test_an_alias_never_shadows_a_canonical_market():
    assert not (set(CHART_DISPLAY_ALIASES) & _CANONICAL_MARKETS)


def test_every_alias_key_is_already_normalized():
    # The registry is looked up with `normalize_visible_symbol()` output,
    # so a key that is not itself normalized would be unreachable.
    for key in CHART_DISPLAY_ALIASES:
        assert normalize_visible_symbol(key) == key


# --- resolution: exact evidence only ------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # Observed in production UAT.
        ("Gold Spot / U.S. Dollar", "XAUUSD"),
        ("gold spot / u.s. dollar", "XAUUSD"),
        ("Bitcoin / TetherUS", "BTCUSDT"),
        # The engine's own declared display names, but only the ones that
        # explicitly carry their ticker.
        ("Gold (XAU/USD)", "XAUUSD"),
        ("Silver (XAG/USD)", "XAGUSD"),
        ("Nasdaq 100 (US100)", "US100"),
        # Plain formatting normalization, unchanged.
        ("xau/usd", "XAUUSD"),
        ("btc-usdt", "BTCUSDT"),
        ("EUR/USD", "EURUSD"),
    ],
)
def test_resolves_recognized_identities(raw, expected):
    assert resolve_visible_symbol(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        # Broad family names: these identify a metal, not an instrument.
        "Gold",
        "GOLD",
        "Gold Futures",
        "Gold Spot",
        "Spot Gold",
        "XAU",
        "Silver",
        # A different gold instrument entirely.
        "Gold Futures (GC)",
        "GLD",
        # Exchange-prefixed tickers: no evidence of the exact form, so
        # deliberately unmapped rather than parsed.
        "OANDA:XAUUSD",
        # Another vendor's description for a market we never observed.
        "Ethereum / TetherUS",
        # Our own generic internal display names. These are UI
        # descriptions, not chart identity evidence: each could denote a
        # different venue or product variant (a future, a CFD, a
        # different index calculation), so none is admitted.
        "S&P 500",
        "Dow Jones Industrial Average",
        "WTI Crude Oil",
        "Brent Crude Oil",
    ],
)
def test_refuses_to_guess(raw):
    """An unrecognised string resolves to nothing but its normalized self.

    Reconciliation then treats it as a mismatch, which is the correct,
    conservative outcome -- never a substring or similarity match.
    """
    resolved = resolve_visible_symbol(raw)
    assert resolved == normalize_visible_symbol(raw)
    assert resolved not in _CANONICAL_MARKETS


def test_a_bare_metal_name_is_not_an_alias_for_the_pair():
    assert resolve_visible_symbol("Gold") != "XAUUSD"


# --- registry provenance: which of our own labels are admitted ----------


def test_only_ticker_qualified_internal_labels_are_admitted():
    """A declared `display_name` enters the registry only when it spells
    out its instrument. The generic ones stay out entirely."""
    admitted = set(CHART_DISPLAY_ALIASES.values())
    assert {"XAUUSD", "XAGUSD", "US100"} <= admitted
    for generic in ("SPX", "DJI", "WTIUSD", "BRENTUSD"):
        assert generic not in admitted, generic


@pytest.mark.parametrize(
    ("label", "instrument"),
    [
        ("GOLD(XAUUSD)", "XAUUSD"),
        ("SILVER(XAGUSD)", "XAGUSD"),
        ("NASDAQ100(US100)", "US100"),
    ],
)
def test_the_provenance_gate_accepts_a_ticker_qualified_label(label, instrument):
    assert _carries_its_ticker(label, instrument)


@pytest.mark.parametrize(
    ("label", "instrument"),
    [
        ("S&P500", "SPX"),
        ("DOWJONESINDUSTRIALAVERAGE", "DJI"),
        ("WTICRUDEOIL", "WTIUSD"),
        ("BRENTCRUDEOIL", "BRENTUSD"),
    ],
)
def test_the_provenance_gate_rejects_a_generic_label(label, instrument):
    assert not _carries_its_ticker(label, instrument)


def test_an_alias_claims_instrument_identity_only():
    """The registry maps a chart label to a canonical instrument. It
    never asserts that two *feeds* or two *prices* are equivalent -- the
    authoritative snapshot keeps its own provider, untouched here."""
    assert all(instrument in _CANONICAL_MARKETS for instrument in CHART_DISPLAY_ALIASES.values())


# --- fail-closed registry invariants ------------------------------------


def test_an_ambiguous_alias_fails_the_import_check(monkeypatch):
    monkeypatch.setattr(
        reconciliation,
        "_OBSERVED_CHART_DISPLAY_NAMES",
        {"Gold Spot / U.S. Dollar": "XAUUSD", "gold spot / u.s. dollar": "XAGUSD"},
    )
    with pytest.raises(reconciliation.ChartAliasRegistryError, match="ambiguous"):
        reconciliation._build_display_aliases()


def test_an_alias_to_an_unknown_market_fails_the_import_check(monkeypatch):
    monkeypatch.setattr(
        reconciliation, "_OBSERVED_CHART_DISPLAY_NAMES", {"Some Chart": "NOT_A_MARKET"}
    )
    with pytest.raises(reconciliation.ChartAliasRegistryError, match="not a canonical market"):
        reconciliation._build_display_aliases()


def test_an_alias_shadowing_another_ticker_fails_the_import_check(monkeypatch):
    """A label that normalizes onto a *different* canonical market would
    silently equate two instruments."""
    monkeypatch.setattr(
        reconciliation, "_OBSERVED_CHART_DISPLAY_NAMES", {"ETH/USDT": "BTCUSDT"}
    )
    with pytest.raises(reconciliation.ChartAliasRegistryError, match="normalizes to"):
        reconciliation._build_display_aliases()


def test_the_guards_are_not_assertions():
    """`python -O` strips `assert`, which would disable every guard above
    in exactly the deployment where it matters."""
    assert issubclass(reconciliation.ChartAliasRegistryError, RuntimeError)
    assert not issubclass(reconciliation.ChartAliasRegistryError, AssertionError)


# --- reconciliation: the UAT Case B outcome -----------------------------


def test_case_b_recognized_alias_no_longer_masks_a_stale_chart():
    """XAUUSD selected, chart shows "Gold Spot / U.S. Dollar", and the
    visible time is genuinely old. Before the alias registry this was
    `SYMBOL_MISMATCH`, which hid the real finding."""
    context = _gold_context()
    stale = OPEN_TIME - timedelta(hours=9)
    outcome = reconcile(context, _reading("Gold Spot / U.S. Dollar", timestamp=stale))

    assert outcome.classification is ReconciliationClassification.STALE_CHART
    assert CHART_APPEARS_STALE in outcome.warnings
    assert CHART_SYMBOL_DIFFERS_FROM_SELECTED_MARKET not in outcome.warnings


def test_a_recognized_alias_can_reach_a_full_match():
    context = _gold_context()
    outcome = reconcile(context, _reading("Gold Spot / U.S. Dollar"))

    assert outcome.classification is ReconciliationClassification.MATCH
    assert CHART_SYMBOL_DIFFERS_FROM_SELECTED_MARKET not in outcome.warnings


@pytest.mark.parametrize("visible", ["EUR/USD", "Gold", "Silver (XAG/USD)", "BTCUSDT"])
def test_genuine_symbol_mismatches_are_preserved(visible):
    context = _gold_context()
    outcome = reconcile(context, _reading(visible))

    assert outcome.classification is ReconciliationClassification.SYMBOL_MISMATCH
    assert CHART_SYMBOL_DIFFERS_FROM_SELECTED_MARKET in outcome.warnings
