"""ChartReviewContext construction: exact alignment validation, UTC
enforcement, and research-import structural absence."""

from __future__ import annotations

from datetime import timedelta, timezone

import pytest

from app.chart_review.context import ChartReviewContextError, build_chart_review_context

from .conftest import (
    CLOSE_TIME,
    MARKET_DATA_AS_OF,
    OPEN_TIME,
    make_candle,
    make_feature_row,
    make_signal,
)


def _build(**overrides):
    candle = overrides.pop("candle", make_candle())
    features = overrides.pop("features", make_feature_row())
    signal = overrides.pop("signal", make_signal())
    symbol = overrides.pop("symbol", "BTCUSDT")
    timeframe = overrides.pop("timeframe", "H1")
    market_data_as_of = overrides.pop("market_data_as_of", MARKET_DATA_AS_OF)
    return build_chart_review_context(
        symbol=symbol,
        timeframe=timeframe,
        candle=candle,
        features=features,
        signal=signal,
        market_data_as_of=market_data_as_of,
        **overrides,
    )


def test_valid_context_builds():
    context = _build()
    assert context.selected_symbol == "BTCUSDT"
    assert context.selected_timeframe == "H1"
    assert context.context_version == "chart-review-context-v0.1"


def test_selected_symbol_mismatch_rejected():
    with pytest.raises(ChartReviewContextError, match="symbol"):
        _build(symbol="ETHUSDT")


def test_features_symbol_mismatch_rejected():
    with pytest.raises(ChartReviewContextError, match="symbol"):
        _build(features=make_feature_row(symbol="ETHUSDT"))


def test_signal_symbol_mismatch_rejected():
    with pytest.raises(ChartReviewContextError, match="symbol"):
        _build(signal=make_signal(symbol="ETHUSDT"))


def test_selected_timeframe_mismatch_rejected():
    with pytest.raises(ChartReviewContextError, match="timeframe"):
        _build(timeframe="H4")


def test_open_time_mismatch_between_features_and_candle_rejected():
    with pytest.raises(ChartReviewContextError, match="open_time"):
        _build(features=make_feature_row(open_time=OPEN_TIME + timedelta(hours=1)))


def test_open_time_mismatch_between_signal_and_candle_rejected():
    with pytest.raises(ChartReviewContextError, match="open_time"):
        _build(signal=make_signal(analysis_open_time=OPEN_TIME + timedelta(hours=1)))


def test_feature_version_mismatch_rejected():
    with pytest.raises(ChartReviewContextError, match="feature_version"):
        _build(signal=make_signal(feature_version="features-v9.9"))


def test_unsupported_feature_version_rejected_even_if_signal_and_features_agree():
    """Finding 4 (external review): agreement between features/signal is
    not enough -- both must equal the accepted production
    app.features.models.FEATURE_VERSION."""
    with pytest.raises(ChartReviewContextError, match="feature_version"):
        _build(
            features=make_feature_row(feature_version="features-v9.9"),
            signal=make_signal(feature_version="features-v9.9"),
        )


def test_unsupported_strategy_version_rejected():
    """Finding 4: signal.strategy_version must equal the accepted
    production app.signals.STRATEGY_VERSION."""
    with pytest.raises(ChartReviewContextError, match="strategy_version"):
        _build(signal=make_signal(strategy_version="trend-baseline-v9.9"))


def test_accepted_frozen_versions_pass():
    from app.features.models import FEATURE_VERSION
    from app.signals import STRATEGY_VERSION

    context = _build(
        features=make_feature_row(feature_version=FEATURE_VERSION),
        signal=make_signal(feature_version=FEATURE_VERSION, strategy_version=STRATEGY_VERSION),
    )
    assert context.features.feature_version == FEATURE_VERSION
    assert context.signal.strategy_version == STRATEGY_VERSION


def test_naive_candle_open_time_rejected():
    naive_candle = make_candle().model_copy(update={"open_time": OPEN_TIME.replace(tzinfo=None)})
    with pytest.raises(ChartReviewContextError, match="UTC"):
        _build(candle=naive_candle)


def test_non_utc_offset_market_data_as_of_rejected():
    non_utc = MARKET_DATA_AS_OF.replace(tzinfo=timezone(timedelta(hours=7)))
    with pytest.raises(ChartReviewContextError, match="UTC"):
        _build(market_data_as_of=non_utc)


def test_non_closed_candle_rejected():
    open_candle = make_candle().model_copy(update={"is_closed": False})
    with pytest.raises(ChartReviewContextError, match="closed"):
        _build(candle=open_candle)


def test_recent_candles_symbol_mismatch_rejected():
    bad_recent = make_candle(symbol="ETHUSDT", open_time=OPEN_TIME - timedelta(hours=1))
    with pytest.raises(ChartReviewContextError, match="recent_candles"):
        _build(recent_candles=(bad_recent,))


def test_recent_candles_accepted_when_aligned():
    earlier = make_candle(
        open_time=OPEN_TIME - timedelta(hours=1),
        close_time=CLOSE_TIME - timedelta(hours=1),
    )
    context = _build(recent_candles=(earlier,))
    assert context.recent_candles == (earlier,)


def test_no_research_package_imported_by_chart_review():
    import ast
    from pathlib import Path

    import app.chart_review as chart_review_pkg

    forbidden = {"research", "ml_model", "ml_economic_target", "r2_dataset", "r2_model"}
    package_dir = Path(chart_review_pkg.__file__).parent
    for path in package_dir.glob("*.py"):
        tree = ast.parse(path.read_text())
        roots: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                roots.add(node.module.split(".")[0])
        assert not roots & forbidden, f"{path} imports a forbidden root: {roots}"
