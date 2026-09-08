"""End-to-end: raw Binance-shape rows -> Phase 2 parsing/validation -> Candles
-> Phase 3 features. No network.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime

from app.features.engine import calculate_features
from app.market_data.service import MarketDataService

H1_MS = 3_600_000
START_MS = 1_704_067_200_000  # 2024-01-01T00:00:00Z


def _binance_row(open_ms: int, close_px: float, i: int) -> list:
    o = close_px / 1.001
    hi = max(o, close_px) * 1.002
    lo = min(o, close_px) * 0.998
    vol = 10.0 + 3.0 * math.sin(i / 3.0) + i * 0.01  # varying -> non-zero z-score std
    return [
        open_ms,
        f"{o:.8f}",
        f"{hi:.8f}",
        f"{lo:.8f}",
        f"{close_px:.8f}",
        f"{vol:.8f}",
        open_ms + H1_MS - 1,
        f"{vol * 105.0:.8f}",
        42,
        "0",
        "0",
        "0",
    ]


class _RowProvider:
    def __init__(self, rows: list[list]) -> None:
        self._rows = rows

    def fetch_klines(self, **_kwargs: object) -> list[list]:
        return self._rows


def test_binance_rows_through_phase2_into_phase3_features():
    n = 130
    rows = [
        _binance_row(START_MS + i * H1_MS, 100.0 + 8.0 * math.sin(i / 6.0) + i * 0.05, i)
        for i in range(n)
    ]
    service = MarketDataService(_RowProvider(rows))
    candles = service.get_candles(
        symbol="BTCUSDT",
        timeframe="H1",
        start=datetime(2024, 1, 1, tzinfo=UTC),
        end=datetime(2024, 1, 7, tzinfo=UTC),
        reference_time=datetime(2030, 1, 1, tzinfo=UTC),
    )
    assert len(candles) == n

    feature_rows = calculate_features(candles)
    assert len(feature_rows) == n
    for candle, row in zip(candles, feature_rows, strict=True):
        assert row.open_time == candle.open_time
        assert row.symbol == "BTCUSDT"
        assert row.timeframe == "H1"

    ready = [r for r in feature_rows if r.is_ready]
    assert ready, "expected some ready rows for 130 candles"
    assert feature_rows.index(ready[0]) == 99
    for row in ready:
        for name, value in row.model_dump().items():
            if isinstance(value, float):
                assert math.isfinite(value), name
