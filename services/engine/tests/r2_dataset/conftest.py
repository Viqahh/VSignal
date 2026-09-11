"""Hand-built ``Candle`` helpers for R2A resolver-level unit tests — no
feature engine, no real segment snapshot needed for these. Integration-level
tests reuse ``tests.baseline_diagnosis.conftest.write_v0_2_dataset`` (itself
built on ``tests.phase8.conftest.make_candles``) for small synthetic
segmented snapshots on disk.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.market_data.models import Candle
from app.market_data.symbols import TIMEFRAME_SECONDS

REF = datetime(2023, 6, 1, tzinfo=UTC)


def make_candle(
    *, open_time: datetime, o, h, low, c, symbol: str = "BTCUSDT", timeframe: str = "H1",
) -> Candle:
    step = timedelta(seconds=TIMEFRAME_SECONDS[timeframe])
    return Candle(
        symbol=symbol, timeframe=timeframe, open_time=open_time,
        close_time=open_time + step - timedelta(milliseconds=1),
        open=Decimal(str(o)), high=Decimal(str(h)), low=Decimal(str(low)), close=Decimal(str(c)),
        volume=Decimal("1000"), quote_volume=Decimal("100000"), trade_count=10,
        is_closed=True, fetched_at=REF,
    )


def flat_series(
    n: int, *, start: datetime = REF, price: float = 100.0, symbol: str = "BTCUSDT",
    timeframe: str = "H1",
) -> list[Candle]:
    """A quiet, flat series (no barrier ever touched) — useful as the
    non-ambiguous "future" candles surrounding a hand-placed touch candle."""
    step = timedelta(seconds=TIMEFRAME_SECONDS[timeframe])
    out = []
    for i in range(n):
        out.append(
            make_candle(
                open_time=start + step * i, o=price, h=price + 0.05, low=price - 0.05,
                c=price, symbol=symbol, timeframe=timeframe,
            )
        )
    return out
