"""A10B2A frozen universe, immutable domain types, and manifest invariants."""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime, timedelta

import pytest

from app.historical_evaluation.dataset import (
    CANONICAL_SERIES_KEYS,
    DATASET_PROVIDER_IDENTITY,
    DATASET_SYMBOLS,
    DATASET_TIMEFRAMES,
    FROZEN_WINDOW_END,
    FROZEN_WINDOW_START,
    DatasetGap,
    DatasetSegment,
    DatasetSeriesKey,
    DatasetSeriesSummary,
    HistoricalDatasetManifest,
    SyntheticDatasetManifest,
    build_synthetic_manifest,
    scan_series,
)
from app.historical_evaluation.domain import HISTORICAL_DATASET_VERSION
from app.historical_evaluation.errors import (
    InvalidDatasetUniverseError,
)
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2

from .dataset_helpers import (
    SYNTHETIC_HASH,
    TEST_WINDOW_END,
    TEST_WINDOW_START,
    full_day,
    interval,
    production_manifest,
)

# --------------------------------------------------------------------------- #
# Frozen universe
# --------------------------------------------------------------------------- #


def test_frozen_window_is_the_accepted_three_calendar_years():
    assert FROZEN_WINDOW_START == datetime(2022, 1, 1, tzinfo=UTC)
    assert FROZEN_WINDOW_END == datetime(2025, 1, 1, tzinfo=UTC)
    # Ends strictly before the protected 2025 material.
    assert FROZEN_WINDOW_END.year == 2025 and FROZEN_WINDOW_END.month == 1


def test_frozen_universe_constants():
    assert DATASET_SYMBOLS == ("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT")
    assert DATASET_TIMEFRAMES == ("M1", "M5", "M15", "M30", "H1", "H4", "D1")
    assert DATASET_PROVIDER_IDENTITY == "BINANCE_SPOT_PUBLIC_KLINES"
    assert HISTORICAL_DATASET_VERSION == "historical-dataset-v0.1"


def test_no_cross_asset_symbols_leaked_in():
    for forbidden in ("XAUUSD", "XAGUSD", "WTI", "EURUSD", "GOLD", "SILVER", "OIL"):
        assert forbidden not in DATASET_SYMBOLS


def test_canonical_series_keys_are_the_28_accepted_series_in_canonical_order():
    assert len(CANONICAL_SERIES_KEYS) == 28
    assert len(set(CANONICAL_SERIES_KEYS)) == 28
    expected = sorted(
        ((s, t) for s in DATASET_SYMBOLS for t in DATASET_TIMEFRAMES),
        key=lambda p: (p[0], TIMEFRAME_SECONDS_V2[p[1]]),
    )
    assert [(k.symbol, k.timeframe) for k in CANONICAL_SERIES_KEYS] == expected


def test_frozen_window_spans_an_exact_multiple_of_every_interval():
    span = FROZEN_WINDOW_END - FROZEN_WINDOW_START
    for timeframe in DATASET_TIMEFRAMES:
        assert span % interval(timeframe) == timedelta(0), timeframe


def test_series_key_rejects_symbols_and_timeframes_outside_the_universe():
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSeriesKey("DOGEUSDT", "H1")
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSeriesKey("BTCUSDT", "H8")


# --------------------------------------------------------------------------- #
# Immutable domain types
# --------------------------------------------------------------------------- #


def test_domain_types_are_frozen():
    gap = DatasetGap("BTCUSDT", "H1", TEST_WINDOW_START, 1)
    with pytest.raises(dataclasses.FrozenInstanceError):
        gap.missing_bar_count = 2  # type: ignore[misc]

    segment = DatasetSegment("BTCUSDT", "H1", 0, TEST_WINDOW_START, TEST_WINDOW_START, 1)
    with pytest.raises(dataclasses.FrozenInstanceError):
        segment.candle_count = 5  # type: ignore[misc]


def test_gap_requires_at_least_one_missing_bar():
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetGap("BTCUSDT", "H1", TEST_WINDOW_START, 0)


def test_segment_invariants():
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSegment("BTCUSDT", "H1", 0, TEST_WINDOW_START, TEST_WINDOW_START, 0)
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSegment("BTCUSDT", "H1", 0, TEST_WINDOW_START + interval("H1"), TEST_WINDOW_START, 1)


def test_empty_summary_has_no_first_or_last_open_time():
    summary = DatasetSeriesSummary("BTCUSDT", "H1", 0, None, None, 0)
    assert summary.candle_count == 0
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSeriesSummary("BTCUSDT", "H1", 0, TEST_WINDOW_START, None, 0)
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSeriesSummary("BTCUSDT", "H1", 3, None, None, 1)


def test_synthetic_manifest_rejects_a_malformed_hash():
    kwargs = dict(
        provider_identity=DATASET_PROVIDER_IDENTITY,
        window_start=TEST_WINDOW_START,
        window_end=TEST_WINDOW_END,
        series_summaries=(),
        gaps=(),
        segments=(),
    )
    # An absent hash is allowed on the non-production type.
    assert SyntheticDatasetManifest(**kwargs).dataset_hash is None
    for bad in ("ABC", "Z" * 64, "A" * 64):
        with pytest.raises(InvalidDatasetUniverseError):
            SyntheticDatasetManifest(**kwargs, dataset_hash=bad)


def test_the_synthetic_manifest_is_not_the_production_type():
    """D139 §4: a short-window synthetic artifact must not be able to pass
    as the accepted production dataset."""
    synthetic = SyntheticDatasetManifest(
        provider_identity=DATASET_PROVIDER_IDENTITY,
        window_start=TEST_WINDOW_START,
        window_end=TEST_WINDOW_END,
        series_summaries=(),
        gaps=(),
        segments=(),
    )
    assert not isinstance(synthetic, HistoricalDatasetManifest)
    assert not issubclass(SyntheticDatasetManifest, HistoricalDatasetManifest)
    assert not issubclass(HistoricalDatasetManifest, SyntheticDatasetManifest)
    # It carries no version field at all, so it cannot claim to be one.
    assert not hasattr(synthetic, "dataset_version")


# --------------------------------------------------------------------------- #
# Manifest finalization
# --------------------------------------------------------------------------- #


def _all_scans(overrides=None):
    overrides = overrides or {}
    return [
        scan_series(
            overrides.get(key, full_day(key.timeframe, symbol=key.symbol)),
            symbol=key.symbol,
            timeframe=key.timeframe,
            window_start=TEST_WINDOW_START,
            window_end=TEST_WINDOW_END,
        )
        for key in CANONICAL_SERIES_KEYS
    ]


def _synthetic(scans, **overrides):
    kwargs = dict(
        dataset_hash=SYNTHETIC_HASH,
        window_start=TEST_WINDOW_START,
        window_end=TEST_WINDOW_END,
    )
    kwargs.update(overrides)
    return build_synthetic_manifest(scans, **kwargs)


def test_production_manifest_invariants():
    """The real thing, from a real successful pass-2 run."""
    manifest = production_manifest()
    assert isinstance(manifest, HistoricalDatasetManifest)
    assert manifest.dataset_version == HISTORICAL_DATASET_VERSION
    assert manifest.provider_identity == DATASET_PROVIDER_IDENTITY
    assert manifest.window_start == FROZEN_WINDOW_START
    assert manifest.window_end == FROZEN_WINDOW_END
    assert len(manifest.series_summaries) == 28
    assert isinstance(manifest.series_summaries, tuple)
    assert isinstance(manifest.gaps, tuple)
    assert isinstance(manifest.segments, tuple)

    # Canonical series ordering.
    assert [(s.symbol, s.timeframe) for s in manifest.series_summaries] == [
        (k.symbol, k.timeframe) for k in CANONICAL_SERIES_KEYS
    ]

    for summary in manifest.series_summaries:
        assert summary.candle_count >= 1
        segs = [
            s
            for s in manifest.segments
            if s.symbol == summary.symbol and s.timeframe == summary.timeframe
        ]
        assert sum(s.candle_count for s in segs) == summary.candle_count
        assert len(segs) == summary.segment_count
        ordered = sorted(segs, key=lambda s: s.first_open_time)
        for previous, current in zip(ordered, ordered[1:], strict=False):
            assert previous.last_open_time < current.first_open_time

    for gap in manifest.gaps:
        assert gap.missing_bar_count >= 1


def test_synthetic_manifest_holds_the_same_structure():
    manifest = _synthetic(_all_scans())
    assert isinstance(manifest, SyntheticDatasetManifest)
    assert len(manifest.series_summaries) == 28
    assert [(s.symbol, s.timeframe) for s in manifest.series_summaries] == [
        (k.symbol, k.timeframe) for k in CANONICAL_SERIES_KEYS
    ]


def test_synthetic_manifest_accepts_a_partial_universe():
    """Unlike the production type: that is the whole point of it existing."""
    manifest = _synthetic(_all_scans()[:3])
    assert len(manifest.series_summaries) == 3


def test_synthetic_manifest_accepts_an_empty_series():
    key = CANONICAL_SERIES_KEYS[0]
    manifest = _synthetic(_all_scans({key: []}))
    empty = next(s for s in manifest.series_summaries if s.key == key)
    assert empty.candle_count == 0


def test_synthetic_manifest_rejects_a_duplicate_series():
    scans = _all_scans()
    with pytest.raises(InvalidDatasetUniverseError):
        _synthetic(scans + [scans[0]])


def test_finalize_is_order_independent():
    scans = _all_scans()
    a = _synthetic(scans)
    b = _synthetic(list(reversed(scans)))
    assert a.series_summaries == b.series_summaries
    assert a.gaps == b.gaps
    assert a.segments == b.segments


def test_synthetic_manifest_rejects_a_foreign_provider_identity():
    with pytest.raises(InvalidDatasetUniverseError):
        _synthetic(_all_scans(), provider_identity="SOMETHING_ELSE")


def test_dataset_core_performs_no_io():
    """A10B2A is pure: no sockets, no filesystem, no wall clock."""
    import ast
    from pathlib import Path

    source = (
        Path(__file__).resolve().parents[2] / "app" / "historical_evaluation" / "dataset.py"
    ).read_text()
    tree = ast.parse(source)

    forbidden_modules = {"httpx", "requests", "urllib", "socket", "pathlib", "os", "io", "time"}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            assert node.module.split(".")[0] not in forbidden_modules, node.module
        elif isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name.split(".")[0] not in forbidden_modules, alias.name

    forbidden_calls = {"open", "print", "input"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in forbidden_calls, node.func.id
        if isinstance(node, ast.Attribute):
            assert node.attr not in {"now", "utcnow", "today"}, node.attr
