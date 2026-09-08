"""Deterministic synthetic candles for Phase 7 backtest tests.

No network, no fixtures on disk. ``candle`` builds one valid closed candle with
the canonical Binance ``close_time = open_time + interval - 1ms`` convention so
lower-timeframe full-coverage checks line up exactly. ``uptrend`` builds a long
series that flows through Phase 3 -> 4 -> 5 to accepted BUY signals.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.market_data.models import Candle
from app.market_data.symbols import TIMEFRAME_SECONDS

START = datetime(2024, 1, 1, tzinfo=UTC)

D = Decimal


def _d(value) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))


def candle(
    *,
    open_time: datetime,
    timeframe: str,
    o,
    h,
    low,
    c,
    volume=1000,
    symbol: str = "BTCUSDT",
) -> Candle:
    interval = timedelta(seconds=TIMEFRAME_SECONDS[timeframe])
    return Candle(
        symbol=symbol,
        timeframe=timeframe,
        open_time=open_time,
        close_time=open_time + interval - timedelta(milliseconds=1),
        open=_d(o),
        high=_d(h),
        low=_d(low),
        close=_d(c),
        volume=_d(volume),
        quote_volume=_d(volume),
        trade_count=10,
        is_closed=True,
        fetched_at=START + timedelta(days=3650),
    )


def series(
    ohlc: Sequence[tuple],
    *,
    timeframe: str = "H1",
    symbol: str = "BTCUSDT",
    start: datetime = START,
) -> list[Candle]:
    interval = timedelta(seconds=TIMEFRAME_SECONDS[timeframe])
    out: list[Candle] = []
    for i, row in enumerate(ohlc):
        o, h, low, c = row[:4]
        vol = row[4] if len(row) > 4 else 1000 + i
        out.append(
            candle(
                open_time=start + interval * i,
                timeframe=timeframe,
                o=o,
                h=h,
                low=low,
                c=c,
                volume=vol,
                symbol=symbol,
            )
        )
    return out


def uptrend(
    n: int = 200,
    *,
    slope: float = 0.08,
    intrabar_range: float = 1.6,
    timeframe: str = "H1",
    symbol: str = "BTCUSDT",
    start: datetime = START,
    start_price: float = 100.0,
) -> list[Candle]:
    """A gentle deterministic uptrend that yields accepted BUY signals."""
    rows: list[tuple] = []
    price = start_price
    for i in range(n):
        o = price
        price = price + slope
        c = price
        h = max(o, c) + intrabar_range / 2
        low = min(o, c) - intrabar_range / 2
        v = 1000.0 + 50.0 * math.sin(i / 3.0) + (i % 7) * 20.0
        rows.append((o, h, low, c, v))
    return series(rows, timeframe=timeframe, symbol=symbol, start=start)
