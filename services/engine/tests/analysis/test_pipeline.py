"""A3A pipeline composition: `calculate_features`/`evaluate_signal` are
actually reused (never reimplemented), the latest aligned FeatureRow is
selected, and an unready latest FeatureRow produces a stable A3A error."""

from __future__ import annotations

import pytest

from app.analysis import InsufficientFeatureHistoryError, build_analysis_snapshot
from app.features import calculate_features
from app.signals import evaluate_signal

from .conftest import flat_closes, make_candles, wavy_closes


def test_calculate_features_is_actually_reused():
    candles = make_candles(wavy_closes(140))
    result = build_analysis_snapshot(candles)
    expected_rows = calculate_features(candles)
    assert result.features == expected_rows[-1]
    assert result.analysis.market_overview.features == expected_rows[-1]


def test_latest_aligned_feature_row_selected():
    candles = make_candles(wavy_closes(140))
    result = build_analysis_snapshot(candles)
    assert result.features.open_time == result.candle.open_time
    assert result.features.symbol == result.candle.symbol
    assert result.features.timeframe == result.candle.timeframe


def test_unready_latest_feature_raises_stable_error():
    # Too few candles for is_ready=True on the latest row (ema100/adx14/
    # bb_width20/etc. all need much more warm-up than 10 candles).
    candles = make_candles(wavy_closes(10))
    with pytest.raises(InsufficientFeatureHistoryError) as excinfo:
        build_analysis_snapshot(candles)
    assert excinfo.value.code == "INSUFFICIENT_FEATURE_HISTORY"


def test_evaluate_signal_is_actually_reused():
    candles = make_candles(wavy_closes(140))
    result = build_analysis_snapshot(candles)
    expected_rows = calculate_features(candles)
    expected_signal = evaluate_signal(expected_rows[-1])
    assert result.signal == expected_signal


def test_technical_bias_exactly_mirrors_signal_direction():
    candles = make_candles(wavy_closes(140))
    result = build_analysis_snapshot(candles)
    assert result.analysis.technical_analysis.technical_bias == result.signal.direction


def test_technical_score_and_signal_strength_exact():
    candles = make_candles(wavy_closes(140))
    result = build_analysis_snapshot(candles)
    ta = result.analysis.technical_analysis
    assert ta.technical_score == result.signal.technical_score
    assert ta.signal_strength == result.signal.signal_strength


def test_quality_reasons_map_only_to_quality_notes():
    candles = make_candles(flat_closes(140))
    result = build_analysis_snapshot(candles)
    ta = result.analysis.technical_analysis
    assert ta.quality_notes == result.signal.quality_reasons
    assert set(type(ta).model_fields) & {"quality_reasons"} == set()


def test_signal_strength_never_under_a_confidence_or_probability_field_name():
    from app.analysis.models import TechnicalAnalysis

    field_names = set(TechnicalAnalysis.model_fields)
    forbidden = {"confidence", "win_probability", "profit_probability", "probability"}
    assert not (field_names & forbidden)
    assert "signal_strength" in field_names
