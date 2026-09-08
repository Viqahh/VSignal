"""Deterministic synthetic candles for feature-engine tests.

No network, no JSON blobs — a small generator builds valid closed candles from a
list of closes (or explicit OHLCV), with exact interval spacing so Phase 2's
``validate_sequence`` is satisfied.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.market_data.models import Candle
from app.market_data.symbols import TIMEFRAME_SECONDS

START = datetime(2024, 1, 1, tzinfo=UTC)


def make_candles(
    closes: Sequence[float],
    *,
    timeframe: str = "H1",
    symbol: str = "BTCUSDT",
    highs: Sequence[float] | None = None,
    lows: Sequence[float] | None = None,
    opens: Sequence[float] | None = None,
    volumes: Sequence[float] | None = None,
    start: datetime = START,
) -> list[Candle]:
    secs = TIMEFRAME_SECONDS[timeframe]
    interval = timedelta(seconds=secs)
    candles: list[Candle] = []
    prev_close = closes[0]
    for i, close in enumerate(closes):
        o = opens[i] if opens is not None else prev_close
        if highs is not None:
            hi = highs[i]
        else:
            hi = max(o, close) * 1.005
        if lows is not None:
            lo = lows[i]
        else:
            lo = min(o, close) * 0.995
        vol = volumes[i] if volumes is not None else 1000.0 + i
        open_time = start + interval * i
        candles.append(
            Candle(
                symbol=symbol,
                timeframe=timeframe,
                open_time=open_time,
                close_time=open_time + interval - timedelta(milliseconds=1),
                open=Decimal(str(o)),
                high=Decimal(str(hi)),
                low=Decimal(str(lo)),
                close=Decimal(str(close)),
                volume=Decimal(str(vol)),
                quote_volume=Decimal(str(vol)),
                trade_count=1,
                is_closed=True,
                fetched_at=start + timedelta(days=3650),
            )
        )
        prev_close = close
    return candles


def wavy_closes(n: int) -> list[float]:
    """A deterministic, always-positive, non-trivial close series."""
    return [100.0 + 10.0 * math.sin(i / 5.0) + i * 0.05 for i in range(n)]
