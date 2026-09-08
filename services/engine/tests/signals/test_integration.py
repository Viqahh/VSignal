"""End-to-end and combined Phase 3 + Phase 4 no-lookahead tests. No network."""

from __future__ import annotations

import math
from datetime import UTC, datetime

from app.features.engine import calculate_features
from app.market_data.service import MarketDataService
from app.signals.engine import evaluate_signal
from app.signals.models import Direction
from app.signals.strategy import STRATEGY_VERSION

H1_MS = 3_600_000
START_MS = 1_704_067_200_000  # 2024-01-01T00:00:00Z


def _binance_row(open_ms: int, close_px: float, i: int) -> list:
    o = close_px / 1.001
    hi = max(o, close_px) * 1.002
    lo = min(o, close_px) * 0.998
    vol = 10.0 + 3.0 * math.sin(i / 3.0) + i * 0.01
    return [
        open_ms, f"{o:.8f}", f"{hi:.8f}", f"{lo:.8f}", f"{close_px:.8f}",
        f"{vol:.8f}", open_ms + H1_MS - 1, f"{vol * 105.0:.8f}", 42, "0", "0", "0",
    ]


class _RowProvider:
    def __init__(self, rows: list[list]) -> None:
        self._rows = rows

    def fetch_klines(self, **_kwargs: object) -> list[list]:
        return self._rows


def _candles(n: int):
    rows = [
        _binance_row(START_MS + i * H1_MS, 100.0 + 8.0 * math.sin(i / 6.0) + i * 0.05, i)
        for i in range(n)
    ]
    return MarketDataService(_RowProvider(rows)).get_candles(
        symbol="BTCUSDT",
        timeframe="H1",
        start=datetime(2024, 1, 1, tzinfo=UTC),
        end=datetime(2024, 1, 31, tzinfo=UTC),
        reference_time=datetime(2030, 1, 1, tzinfo=UTC),
    )


def test_binance_rows_through_phase2_phase3_phase4():
    candles = _candles(130)
    rows = calculate_features(candles)
    ready = [r for r in rows if r.is_ready]
    assert ready

    decision = evaluate_signal(ready[-1])
    assert decision.strategy_version == STRATEGY_VERSION
    assert decision.feature_version == "features-v0.1"
    assert decision.symbol == "BTCUSDT"
    assert decision.timeframe == "H1"
    assert decision.analysis_open_time == ready[-1].open_time
    assert decision.direction in (Direction.BUY, Direction.SELL, Direction.NO_TRADE)
    assert -8 <= decision.technical_score <= 8
    assert 0 <= decision.signal_strength <= 100
    assert decision.confidence is None
    # deterministic: same inputs -> identical decision
    assert evaluate_signal(ready[-1]) == decision


def test_combined_phase3_phase4_prefix_invariance():
    n, k = 120, 40
    full = _candles(n + k)

    prefix_rows = calculate_features(full[:n])
    extended_rows = calculate_features(full[: n + k])

    target = n - 1
    assert prefix_rows[target].is_ready
    assert extended_rows[target].is_ready

    d_prefix = evaluate_signal(prefix_rows[target])
    d_extended = evaluate_signal(extended_rows[target])
    assert d_prefix == d_extended
