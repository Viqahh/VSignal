"""Deterministic synthetic candles for A3A analysis-pipeline tests.

Mirrors `tests/features/conftest.py`'s generator: a small helper builds
valid closed candles from a list of closes, with exact interval spacing so
the underlying `app.features`/`app.market_data` engine contracts are
satisfied. A3A tests exercise the real `calculate_features`/
`evaluate_signal`/`evaluate_risk` engines end-to-end, never a hand-built
FeatureRow/SignalDecision fixture, to prove real composition.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.market_data.models import Candle
from app.market_data.symbols import TIMEFRAME_SECONDS

START = datetime(2024, 1, 1, tzinfo=UTC)

#: Number of candles that reliably yields `is_ready=True` on the latest
#: FeatureRow (mirrors tests/features/conftest.py's own usage, e.g. 140).
READY_CANDLE_COUNT = 140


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
    fetched_at: datetime | None = None,
) -> list[Candle]:
    secs = TIMEFRAME_SECONDS.get(timeframe, 3600)
    interval = timedelta(seconds=secs)
    candles: list[Candle] = []
    prev_close = closes[0]
    for i, close in enumerate(closes):
        o = opens[i] if opens is not None else prev_close
        hi = highs[i] if highs is not None else max(o, close) * 1.005
        lo = lows[i] if lows is not None else min(o, close) * 0.995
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
                fetched_at=fetched_at if fetched_at is not None else start + timedelta(days=3650),
            )
        )
        prev_close = close
    return candles


def wavy_closes(n: int) -> list[float]:
    """A deterministic, always-positive, non-trivial close series that
    produces a directional (non-NO_TRADE) `trend-baseline-v0.1` decision
    on its latest ready row."""
    return [100.0 + 10.0 * math.sin(i / 5.0) + i * 0.05 for i in range(n)]


def flat_closes(n: int) -> list[float]:
    """A perfectly flat series: every EMA/slope/RSI/ADX/structure feature
    is neutral, so `evaluate_signal` itself returns `Direction.NO_TRADE`
    (raw_score 0) — not because of a risk-v0.1 filter."""
    return [100.0] * n


def tight_uptrend_closes(n: int) -> list[float]:
    """A steady, tight monotonic uptrend: `structure_low20` stays close
    enough to the latest close, relative to ATR, that an entry at
    `candle.close` yields a genuinely *accepted* `risk-v0.1` BUY plan
    (not a `STOP_TOO_WIDE`/`ATR_TOO_SMALL` rejection) — unlike
    `wavy_closes()`, whose wide oscillation pushes `structure_low20` far
    below any realistic entry."""
    return [100.0 + 0.05 * i for i in range(n)]


def ready_candles(
    n: int = READY_CANDLE_COUNT, *, closes: Sequence[float] | None = None, **kwargs
) -> list[Candle]:
    """`n` closed candles whose latest aligned FeatureRow is `is_ready`."""
    return make_candles(closes if closes is not None else wavy_closes(n), **kwargs)
