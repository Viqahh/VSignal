"""D163G.3 capability-aware Chart Review acquisition, fully offline."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from app.api.chart_review_service import (
    ChartReviewAnalysisService,
    eligible_chart_review_timeframes,
    validate_chart_review_selection,
)
from app.cross_asset.providers import CrossAssetCandle, CrossAssetProviderId
from app.cross_asset.quotes import DailyOhlcBar
from app.cross_asset.runtime import CapabilityUnavailable, StaleCrossAssetData
from app.market_data.models import Candle

NOW = datetime(2026, 9, 24, 12, tzinfo=UTC)
ALL_TIMEFRAMES = ("M1", "M5", "M15", "M30", "H1", "H4", "D1")


def _intraday(
    instrument: str = "XAGUSD",
    *,
    provider: CrossAssetProviderId = CrossAssetProviderId.MASSIVE,
    latest_open: datetime = NOW - timedelta(hours=1),
) -> tuple[CrossAssetCandle, ...]:
    start = latest_open - timedelta(hours=59)
    return tuple(
        CrossAssetCandle(
            provider=provider,
            instrument=instrument,
            asset_class="METAL" if instrument.startswith("XA") else "FOREX",
            timeframe="H1",
            open_time=start + timedelta(hours=index),
            open=Decimal("20") + index,
            high=Decimal("22") + index,
            low=Decimal("19") + index,
            close=Decimal("21") + index,
            volume=None,
            is_closed=True,
        )
        for index in range(60)
    )


def _daily(instrument: str = "SPX") -> tuple[DailyOhlcBar, ...]:
    start = NOW.date() - timedelta(days=59)
    return tuple(
        DailyOhlcBar(
            provider="FMP",
            instrument=instrument,
            session_date=start + timedelta(days=index),
            open=Decimal("5000") + index,
            high=Decimal("5002") + index,
            low=Decimal("4999") + index,
            close=Decimal("5001") + index,
            volume=None,
        )
        for index in range(60)
    )


class Gateway:
    def __init__(self, observations) -> None:
        self.observations = observations
        self.calls = []

    def fetch(
        self, capability, *, instrument: str, limit: int, reference_time: datetime | None = None
    ):
        self.calls.append((capability, instrument, limit))
        return self.observations


class UnusedCrypto:
    def get_analysis_history(self, **_kwargs):
        raise AssertionError("cross-asset Chart Review must not use crypto acquisition")


class CryptoHistory:
    def __init__(self) -> None:
        self.calls = []

    def get_analysis_history(self, *, symbol: str, timeframe: str, reference_time: datetime):
        self.calls.append((symbol, timeframe, reference_time))
        start = NOW - timedelta(minutes=1450)
        candles = []
        for index in range(1450):
            close = (
                Decimal("100")
                + Decimal(index) / 100
                + (Decimal("0.2") if index % 2 == 0 else Decimal("-0.2"))
            )
            candles.append(Candle(
                symbol=symbol,
                timeframe=timeframe,
                open_time=start + timedelta(minutes=index),
                close_time=start + timedelta(minutes=index + 1) - timedelta(milliseconds=1),
                open=close - Decimal("0.05"),
                high=close + Decimal("1"),
                low=close - Decimal("1"),
                close=close,
                    volume=Decimal("10") + index % 5,
                    quote_volume=Decimal("1000") + index % 5,
                trade_count=10,
                is_closed=True,
                fetched_at=NOW,
            ))
        return candles


def test_eligible_universe_and_timeframes_come_from_verified_ohlc_evidence() -> None:
    for symbol in ("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"):
        assert eligible_chart_review_timeframes(symbol) == ALL_TIMEFRAMES
    for instrument in ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "XAUUSD"):
        assert eligible_chart_review_timeframes(instrument) == ALL_TIMEFRAMES
    # Silver and US100 carry fresh cTrader OHLC across all seven cells.
    assert eligible_chart_review_timeframes("XAGUSD") == ALL_TIMEFRAMES
    assert eligible_chart_review_timeframes("US100") == ALL_TIMEFRAMES
    # The official NDX cash index has no live provider, so there is no
    # chart to review -- and US100's is not offered under its name.
    assert eligible_chart_review_timeframes("NDX") == ()
    assert eligible_chart_review_timeframes("SPX") == ("D1",)
    assert eligible_chart_review_timeframes("DJI") == ("D1",)
    for excluded in ("WTIUSD", "BRENTUSD", "DAX40"):
        assert eligible_chart_review_timeframes(excluded) == ()


@pytest.mark.parametrize("timeframe", ["M1", "M5", "M30", "D1"])
def test_crypto_modern_timeframes_are_not_blocked_by_legacy_constants(timeframe: str) -> None:
    assert validate_chart_review_selection(
        symbol="BTCUSDT", timeframe=timeframe
    ) == ("BTCUSDT", timeframe)


def test_crypto_m1_uses_modern_analysis_path_and_exact_timeframe() -> None:
    crypto = CryptoHistory()
    context = ChartReviewAnalysisService(
        crypto, Gateway(()), clock=lambda: NOW
    ).build_chart_review_context(symbol="BTCUSDT", timeframe="M1")

    assert crypto.calls == [("BTCUSDT", "M1", NOW)]
    assert context.selected_symbol == "BTCUSDT"
    assert context.selected_timeframe == "M1"
    assert context.candle.timeframe == "M1"
    assert context.candle.is_closed is True


def test_unsupported_cross_asset_cell_fails_before_acquisition() -> None:
    with pytest.raises(CapabilityUnavailable):
        validate_chart_review_selection(symbol="SPX", timeframe="H1")
    with pytest.raises(CapabilityUnavailable):
        validate_chart_review_selection(symbol="WTIUSD", timeframe="D1")


def test_cross_asset_intraday_builds_server_owned_context_from_exact_ohlc() -> None:
    observations = _intraday("XAUUSD", provider=CrossAssetProviderId.TWELVE_DATA)
    gateway = Gateway(observations)
    context = ChartReviewAnalysisService(
        UnusedCrypto(), gateway, clock=lambda: NOW
    ).build_chart_review_context(symbol="XAUUSD", timeframe="H1")

    assert gateway.calls[0][1:] == ("XAUUSD", 120)
    assert context.selected_symbol == "XAUUSD"
    assert context.selected_timeframe == "H1"
    assert context.candle.open_time == observations[-1].open_time
    assert context.candle.close == observations[-1].close
    assert context.candle.provider == "TWELVE_DATA"
    assert context.features.atr14 is not None
    assert context.signal.analysis_open_time == observations[-1].open_time


def test_cross_asset_daily_context_keeps_provider_session_date() -> None:
    observations = _daily()
    context = ChartReviewAnalysisService(
        UnusedCrypto(), Gateway(observations), clock=lambda: NOW
    ).build_chart_review_context(symbol="SPX", timeframe="D1")

    assert context.candle.open_time == observations[-1].session_date
    assert type(context.candle.open_time) is date
    assert context.signal.analysis_open_time == observations[-1].session_date


def test_stale_cross_asset_data_fails_closed() -> None:
    stale = _intraday(
        "XAUUSD",
        provider=CrossAssetProviderId.TWELVE_DATA,
        latest_open=NOW - timedelta(hours=24),
    )
    with pytest.raises(StaleCrossAssetData):
        ChartReviewAnalysisService(
            UnusedCrypto(), Gateway(stale), clock=lambda: NOW
        ).build_chart_review_context(symbol="XAUUSD", timeframe="H1")
