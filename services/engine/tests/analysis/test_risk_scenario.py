"""A3A risk-scenario behavior: `evaluate_risk` is only ever invoked with a
trusted `ReferenceQuote`'s price, `candle.close` is never silently
substituted for a missing reference entry, quote provenance is preserved,
and a risk-v0.1 NO_TRADE filter still yields product-level `AVAILABLE`."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.analysis import (
    InvalidReferenceQuoteError,
    MisalignedAnalysisInputError,
    ReferenceQuote,
    RiskScenarioStatus,
    build_analysis_snapshot,
)
from app.features import calculate_features
from app.risk import evaluate_risk
from app.signals import evaluate_signal

from .conftest import flat_closes, make_candles, wavy_closes

AS_OF = datetime(2024, 1, 1, tzinfo=UTC) + timedelta(days=3650)


def test_no_quote_yields_unavailable_no_reference_entry():
    candles = make_candles(wavy_closes(140))
    result = build_analysis_snapshot(candles)
    scenario = result.analysis.risk_scenario
    assert scenario.status == RiskScenarioStatus.UNAVAILABLE_NO_REFERENCE_ENTRY
    assert scenario.decision is None
    assert scenario.reference_entry is None
    assert scenario.entry_source is None
    assert scenario.entry_as_of is None


def test_candle_close_is_not_silently_substituted_as_reference_entry():
    candles = make_candles(wavy_closes(140))
    result = build_analysis_snapshot(candles)
    scenario = result.analysis.risk_scenario
    # analysis_price is always candle.close, but reference_entry must stay
    # None rather than quietly taking on that same value.
    assert scenario.analysis_price == candles[-1].close
    assert scenario.reference_entry is None
    assert scenario.reference_entry != scenario.analysis_price


def test_valid_quote_drives_evaluate_risk_with_quote_price():
    candles = make_candles(wavy_closes(140))
    quote_price = Decimal("123.45")
    quote = ReferenceQuote(symbol="BTCUSDT", price=quote_price, source="TEST_FEED", as_of=AS_OF)
    result = build_analysis_snapshot(candles, reference_quote=quote)

    rows = calculate_features(candles)
    signal = evaluate_signal(rows[-1])
    expected = evaluate_risk(signal, rows[-1], candles[-1], quote_price)

    assert result.risk_decision == expected
    assert result.analysis.risk_scenario.decision == expected


def test_analysis_price_recorded_separately_from_reference_entry():
    candles = make_candles(wavy_closes(140))
    # Deliberately different from candle.close so the two fields cannot be
    # confused with one another.
    quote_price = candles[-1].close + Decimal("999")
    quote = ReferenceQuote(symbol="BTCUSDT", price=quote_price, source="TEST_FEED", as_of=AS_OF)
    result = build_analysis_snapshot(candles, reference_quote=quote)
    scenario = result.analysis.risk_scenario
    assert scenario.analysis_price == candles[-1].close
    assert scenario.reference_entry == quote_price
    assert scenario.analysis_price != scenario.reference_entry


def test_entry_source_and_entry_as_of_preserved():
    candles = make_candles(wavy_closes(140))
    quote = ReferenceQuote(
        symbol="BTCUSDT", price=Decimal("150"), source="MANUAL_TEST_SOURCE", as_of=AS_OF
    )
    result = build_analysis_snapshot(candles, reference_quote=quote)
    scenario = result.analysis.risk_scenario
    assert scenario.entry_source == "MANUAL_TEST_SOURCE"
    assert scenario.entry_as_of == AS_OF


def test_mismatched_quote_symbol_rejected():
    candles = make_candles(wavy_closes(140), symbol="BTCUSDT")
    quote = ReferenceQuote(symbol="ETHUSDT", price=Decimal("100"), source="TEST", as_of=AS_OF)
    with pytest.raises(MisalignedAnalysisInputError) as excinfo:
        build_analysis_snapshot(candles, reference_quote=quote)
    assert excinfo.value.code == "MISALIGNED_ANALYSIS_INPUT"


@pytest.mark.parametrize(
    "price",
    [Decimal("0"), Decimal("-5"), Decimal("NaN"), Decimal("Infinity")],
)
def test_non_positive_or_non_finite_quote_price_rejected(price):
    with pytest.raises(InvalidReferenceQuoteError) as excinfo:
        ReferenceQuote(symbol="BTCUSDT", price=price, source="TEST", as_of=AS_OF)
    assert excinfo.value.code == "INVALID_REFERENCE_QUOTE"


def test_noncanonical_quote_symbol_rejected():
    with pytest.raises(InvalidReferenceQuoteError):
        ReferenceQuote(symbol="btcusdt", price=Decimal("100"), source="TEST", as_of=AS_OF)
    with pytest.raises(InvalidReferenceQuoteError):
        ReferenceQuote(symbol="DOGEUSDT", price=Decimal("100"), source="TEST", as_of=AS_OF)


def test_non_utc_quote_timestamp_rejected():
    from datetime import timezone

    naive = datetime(2024, 1, 1)
    with pytest.raises(InvalidReferenceQuoteError):
        ReferenceQuote(symbol="BTCUSDT", price=Decimal("100"), source="TEST", as_of=naive)

    offset = datetime(2024, 1, 1, tzinfo=timezone(timedelta(hours=7)))
    with pytest.raises(InvalidReferenceQuoteError):
        ReferenceQuote(symbol="BTCUSDT", price=Decimal("100"), source="TEST", as_of=offset)


def test_risk_no_trade_from_signal_still_yields_available_status_with_quote():
    """A NO_TRADE Technical Bias (evaluate_signal's own decision, not a
    risk-v0.1 filter) still means evaluate_risk ran when a quote existed —
    product-level status stays AVAILABLE, decision carries the reason."""
    candles = make_candles(flat_closes(140))
    quote = ReferenceQuote(symbol="BTCUSDT", price=Decimal("100"), source="TEST", as_of=AS_OF)
    result = build_analysis_snapshot(candles, reference_quote=quote)
    assert result.analysis.technical_analysis.technical_bias.value == "NO_TRADE"
    scenario = result.analysis.risk_scenario
    assert scenario.status == RiskScenarioStatus.AVAILABLE
    assert scenario.decision is not None
    assert scenario.decision.direction.value == "NO_TRADE"
    assert "SIGNAL_NOT_DIRECTIONAL" in scenario.decision.risk_reasons


def test_risk_v0_1_stop_too_wide_filter_still_yields_available_status():
    """A directional Technical Bias whose risk-v0.1 geometry itself
    rejects the trade (stop too wide relative to ATR) still means the
    risk evaluation was performed — AVAILABLE, not UNAVAILABLE."""
    candles = make_candles(wavy_closes(140))
    result_no_quote = build_analysis_snapshot(candles)
    assert result_no_quote.analysis.technical_analysis.technical_bias.value != "NO_TRADE"

    # An entry price absurdly far from the analysis close forces a risk
    # distance far beyond risk-v0.1's max_stop_atr multiplier.
    far_price = candles[-1].close + Decimal("100000")
    quote = ReferenceQuote(symbol="BTCUSDT", price=far_price, source="TEST", as_of=AS_OF)
    result = build_analysis_snapshot(candles, reference_quote=quote)
    scenario = result.analysis.risk_scenario
    assert scenario.status == RiskScenarioStatus.AVAILABLE
    assert scenario.decision is not None
    assert scenario.decision.direction.value == "NO_TRADE"
    assert scenario.decision.risk_reasons
