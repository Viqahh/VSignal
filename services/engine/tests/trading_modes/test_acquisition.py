from datetime import UTC, datetime

import pytest

from app.market_data.errors import (
    InvalidDateRange,
    MarketDataInvalid,
    UnsupportedSymbol,
    UnsupportedTimeframe,
)
from app.trading_modes.acquisition import (
    HISTORY_MARGIN_BARS_V2,
    TradingModeMarketDataService,
    required_closed_history_bars,
)
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2, binance_interval_v2

from .conftest import FakeProvider, kline_series

REF = datetime(2024, 6, 1, tzinfo=UTC)


def _svc(rows):
    provider = FakeProvider(rows)
    return TradingModeMarketDataService(provider), provider


@pytest.mark.parametrize("timeframe", list(TIMEFRAME_SECONDS_V2))
def test_provider_called_with_correct_interval_and_ms_for_every_timeframe(timeframe):
    step_ms = TIMEFRAME_SECONDS_V2[timeframe] * 1000
    total_bars = required_closed_history_bars(timeframe) + HISTORY_MARGIN_BARS_V2
    start_ms = int(REF.timestamp() * 1000) - step_ms * total_bars
    rows = kline_series(start_ms, total_bars, interval_ms=step_ms)
    svc, provider = _svc(rows)

    svc.get_analysis_history(symbol="BTCUSDT", timeframe=timeframe, reference_time=REF)

    assert len(provider.calls) == 1
    call = provider.calls[0]
    assert call["symbol"] == "BTCUSDT"
    assert call["interval"] == binance_interval_v2(timeframe)
    assert call["interval_ms"] == step_ms
    assert call["end_ms"] == int(REF.timestamp() * 1000)
    assert call["start_ms"] == start_ms


def test_invalid_timeframe_causes_zero_provider_calls():
    svc, provider = _svc([])
    with pytest.raises(UnsupportedTimeframe):
        svc.get_analysis_history(symbol="BTCUSDT", timeframe="M2", reference_time=REF)
    assert provider.calls == []


def test_unsupported_symbol_causes_zero_provider_calls():
    svc, provider = _svc([])
    with pytest.raises(UnsupportedSymbol):
        svc.get_analysis_history(symbol="XRPUSDT", timeframe="H1", reference_time=REF)
    assert provider.calls == []


def test_naive_reference_time_rejected():
    svc, _ = _svc([])
    with pytest.raises(InvalidDateRange, match="timezone-aware"):
        svc.get_analysis_history(
            symbol="BTCUSDT", timeframe="H1", reference_time=datetime(2024, 6, 1)  # noqa: DTZ001
        )


def test_forming_candle_is_filtered():
    step_ms = TIMEFRAME_SECONDS_V2["M15"] * 1000
    total_bars = required_closed_history_bars("M15") + HISTORY_MARGIN_BARS_V2
    start_ms = int(REF.timestamp() * 1000) - step_ms * total_bars
    rows = kline_series(start_ms, total_bars + 1, interval_ms=step_ms)  # one extra: still forming
    svc, _ = _svc(rows)

    out = svc.get_analysis_history(symbol="BTCUSDT", timeframe="M15", reference_time=REF)

    assert all(c.close_time <= REF for c in out)
    assert len(out) == total_bars


def test_provider_gap_remains_an_error():
    step_ms = TIMEFRAME_SECONDS_V2["H1"] * 1000
    start_ms = int(REF.timestamp() * 1000) - step_ms * 10
    rows = kline_series(start_ms, 10, interval_ms=step_ms)
    del rows[5]
    svc, _ = _svc(rows)

    with pytest.raises(MarketDataInvalid, match="gap"):
        svc.get_analysis_history(symbol="BTCUSDT", timeframe="H1", reference_time=REF)


def test_m1_window_may_span_more_than_one_provider_page():
    # M1's ~1446-bar window intentionally exceeds one 1000-row Binance page;
    # BinanceSpotProvider itself already owns pagination, so this service only
    # needs to request the correct overall range and pass rows through.
    step_ms = TIMEFRAME_SECONDS_V2["M1"] * 1000
    total_bars = required_closed_history_bars("M1") + HISTORY_MARGIN_BARS_V2
    assert total_bars > 1000
    start_ms = int(REF.timestamp() * 1000) - step_ms * total_bars
    rows = kline_series(start_ms, total_bars, interval_ms=step_ms)
    svc, provider = _svc(rows)

    out = svc.get_analysis_history(symbol="BTCUSDT", timeframe="M1", reference_time=REF)

    assert len(out) == total_bars
    assert len(provider.calls) == 1
