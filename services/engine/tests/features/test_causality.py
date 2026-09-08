"""No-lookahead guarantees: the most important Phase 3 tests."""

from __future__ import annotations

from app.features.engine import calculate_features
from app.features.indicators import structure_series

from .conftest import make_candles, wavy_closes


def test_prefix_invariance_features_do_not_change_when_more_candles_are_appended():
    full = make_candles(wavy_closes(160))
    n, k = 120, 40
    prefix_rows = calculate_features(full[:n])
    extended_rows = calculate_features(full[: n + k])

    assert len(prefix_rows) == n
    assert [r.model_dump() for r in prefix_rows] == [
        r.model_dump() for r in extended_rows[:n]
    ]
    # sanity: N was large enough that some rows are actually ready
    assert any(r.is_ready for r in prefix_rows)


def test_current_candle_cannot_move_its_own_prior_structure_boundary():
    closes = [100.0] * 20 + [100.5]
    highs = [101.0] * 20 + [1_000_000.0]  # candle 20 has an enormous high
    lows = [99.0] * 20 + [0.01]           # ...and a tiny low
    candles = make_candles(closes, highs=highs, lows=lows)
    rows = calculate_features(candles)

    row = rows[20]
    assert row.structure_high20 == max(highs[:20]) == 101.0
    assert row.structure_low20 == min(lows[:20]) == 99.0
    assert row.structure_high20 != highs[20]
    assert row.structure_low20 != lows[20]
    # close 100.5 < prior high 101.0 -> not a breakout despite the huge wick
    assert row.breakout_high20 is False


def test_structure_series_uses_only_prior_window_directly():
    highs = [float(i) for i in range(25)]
    lows = [float(i) for i in range(25)]
    closes = [float(i) for i in range(25)]
    s_high, s_low, *_ = structure_series(highs, lows, closes, lookback=20)
    # at index 20 the prior window is indices 0..19
    assert s_high[20] == 19.0
    assert s_low[20] == 0.0
    assert s_high[19] is None  # not enough prior candles yet
