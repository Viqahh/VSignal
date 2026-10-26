"""Fake provider transports. **No real provider is ever contacted.**"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.cross_asset.domain import AssetClass
from app.cross_asset.providers import CrossAssetCandle
from app.market_data.models import Candle
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2


def binance_candle(
    open_time: datetime,
    *,
    timeframe: str = "H1",
    symbol: str = "BTCUSDT",
    high: str = "101",
    low: str = "99",
    open: str = "100",
    close: str = "100",
    is_closed: bool = True,
    fetched_at: datetime | None = None,
) -> Candle:
    """A candle in the **real** Binance shape, inclusive end included.

    `close_time = open + interval - 1ms` is the provider's own convention;
    A11D must normalize it rather than copy it into A11 evidence.
    """
    interval = timedelta(seconds=TIMEFRAME_SECONDS_V2[timeframe])
    return Candle(
        symbol=symbol,
        timeframe=timeframe,
        open_time=open_time,
        close_time=open_time + interval - timedelta(milliseconds=1),
        open=Decimal(open),
        high=Decimal(high),
        low=Decimal(low),
        close=Decimal(close),
        volume=Decimal("10"),
        quote_volume=Decimal("1000"),
        trade_count=5,
        is_closed=is_closed,
        fetched_at=fetched_at or (open_time + interval),
    )


def cross_candle(
    open_time: datetime,
    *,
    timeframe: str = "M5",
    instrument: str = "EURUSD",
    asset_class: AssetClass = AssetClass.FOREX,
    high: str = "101",
    low: str = "99",
    open: str = "100",
    close: str = "100",
    is_closed: bool = True,
) -> CrossAssetCandle:
    return CrossAssetCandle(
        provider="TWELVE_DATA",
        instrument=instrument,
        asset_class=asset_class,
        timeframe=timeframe,
        open_time=open_time,
        open=Decimal(open),
        high=Decimal(high),
        low=Decimal(low),
        close=Decimal(close),
        volume=None,
        is_closed=is_closed,
    )


class FakeBinanceHistory:
    """Stands in for the accepted `get_analysis_history` bound method."""

    def __init__(self, candles=(), *, error: Exception | None = None) -> None:
        self.candles = list(candles)
        self.error = error
        self.calls: list[dict] = []

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.candles


class FakeCrossAssetGateway:
    """Stands in for the accepted `LiveCrossAssetMarketDataGateway`."""

    def __init__(self, rows=(), *, error: Exception | None = None) -> None:
        self.rows = list(rows)
        self.error = error
        self.calls: list[dict] = []

    def fetch(self, capability, *, instrument: str, limit: int):
        self.calls.append(
            dict(
                provider=capability.provider,
                timeframe=capability.timeframe,
                instrument=instrument,
                limit=limit,
            )
        )
        if self.error is not None:
            raise self.error
        return self.rows


EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
