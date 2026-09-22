"""Synthetic, offline candle helpers for the A10B1 outcome tests.

No provider, no network, no wall clock. Every price is a `Decimal` and
every timestamp is timezone-aware UTC.

Candles mirror the accepted Binance convention: a candle opening at `t`
closes at `t + interval - 1ms`.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.market_data.models import Candle
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2

EPSILON = timedelta(milliseconds=1)
ORIGIN = datetime(2024, 1, 1, tzinfo=UTC)


def candle(
    *,
    timeframe: str,
    open_time: datetime,
    open: str,
    high: str,
    low: str,
    close: str,
    symbol: str = "BTCUSDT",
) -> Candle:
    interval = timedelta(seconds=TIMEFRAME_SECONDS_V2[timeframe])
    close_time = open_time + interval - EPSILON
    return Candle(
        provider="BINANCE",
        market="CRYPTO",
        symbol=symbol,
        timeframe=timeframe,
        open_time=open_time,
        close_time=close_time,
        open=Decimal(open),
        high=Decimal(high),
        low=Decimal(low),
        close=Decimal(close),
        volume=Decimal("1"),
        quote_volume=Decimal("1"),
        trade_count=1,
        is_closed=True,
        fetched_at=close_time,
    )


def series(
    timeframe: str,
    ohlc: list[tuple[str, str, str, str]],
    *,
    start: datetime = ORIGIN,
    symbol: str = "BTCUSDT",
) -> list[Candle]:
    """Build a contiguous series from `(open, high, low, close)` tuples."""
    interval = timedelta(seconds=TIMEFRAME_SECONDS_V2[timeframe])
    return [
        candle(
            timeframe=timeframe,
            open_time=start + i * interval,
            open=o,
            high=h,
            low=low,
            close=c,
            symbol=symbol,
        )
        for i, (o, h, low, c) in enumerate(ohlc)
    ]


def flat(timeframe: str, count: int, price: str, *, start: datetime = ORIGIN) -> list[Candle]:
    """`count` candles that touch no barrier around `price`."""
    return series(timeframe, [(price, price, price, price)] * count, start=start)


def expiry_after(analysis_close: datetime, seconds: int) -> datetime:
    """Accepted `risk-v0.3` expiry: analysis candle close + style horizon."""
    return analysis_close + timedelta(seconds=seconds)
