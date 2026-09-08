"""End-to-end Phase 2 -> 3 -> 4 -> 5, plus combined prefix invariance. No network."""

from __future__ import annotations

import math
from datetime import UTC, datetime
from decimal import Decimal

from app.features.engine import calculate_features
from app.market_data.service import MarketDataService
from app.risk.engine import evaluate_risk
from app.signals.engine import evaluate_signal
from app.signals.models import Direction

H1_MS = 3_600_000
START_MS = 1_704_067_200_000  # 2024-01-01T00:00:00Z
FIXED_ENTRY = Decimal("100.00")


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


def test_binance_rows_through_phase2_phase3_phase4_phase5():
    candles = _candles(130)
    feature_rows = calculate_features(candles)
    ready_idx = [i for i, r in enumerate(feature_rows) if r.is_ready]
    assert ready_idx

    idx = ready_idx[-1]
    signal = evaluate_signal(feature_rows[idx])
    risk = evaluate_risk(signal, feature_rows[idx], candles[idx], FIXED_ENTRY)

    assert risk.risk_version == "risk-v0.1"
    assert risk.strategy_version == "trend-baseline-v0.1"
    assert risk.feature_version == "features-v0.1"
    assert risk.symbol == "BTCUSDT"
    assert risk.timeframe == "H1"
    assert risk.analysis_open_time == candles[idx].open_time
    assert risk.analysis_price == candles[idx].close
    assert risk.candidate_direction == signal.direction
    assert risk.direction in (Direction.BUY, Direction.SELL, Direction.NO_TRADE)
    assert risk.confidence is None
    # deterministic: identical inputs -> identical result
    assert evaluate_risk(signal, feature_rows[idx], candles[idx], FIXED_ENTRY) == risk


def test_combined_phase3_phase4_phase5_prefix_invariance():
    n, k = 120, 40
    full = _candles(n + k)

    prefix_rows = calculate_features(full[:n])
    extended_rows = calculate_features(full[: n + k])
    target = n - 1
    assert prefix_rows[target].is_ready and extended_rows[target].is_ready

    prefix_signal = evaluate_signal(prefix_rows[target])
    extended_signal = evaluate_signal(extended_rows[target])

    prefix_risk = evaluate_risk(prefix_signal, prefix_rows[target], full[target], FIXED_ENTRY)
    extended_risk = evaluate_risk(
        extended_signal, extended_rows[target], full[target], FIXED_ENTRY
    )
    assert prefix_risk == extended_risk
