"""Regression tests for the R2A boundary-hardening fix.

External review found that ``collector.py::_build_row()`` called
``_reference_entry_and_atr()`` — which reads ``series[index + 1]``, the
next-bar entry candle — *before* checking whether the row's theoretical
``label_expires_at`` crosses the frozen 2025 development boundary. For a
late-2024 analysis row, ``series[index + 1]`` can already be a 2025 candle,
so the pre-fix code could read (and record into the audit) a forbidden
2025 price before ever reaching the ``UNAVAILABLE_BOUNDARY`` branch.

These tests would fail against the pre-fix commit
(``98e2c81e0cd5e3221d620b9d52dc4e4b5c4d6dee``).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import research.r2_dataset.collector as r2_collector
from app.features import calculate_features
from research.r2_dataset.collector import _build_row
from tests.phase8.conftest import make_candles

# An H1 analysis candle open at 2024-12-31T12:00Z has close_time 12:59:59.999Z;
# + the frozen 12-bar H1 horizon = label_expires_at just after 2025-01-01T00:00Z
# — deterministically crossing the frozen development boundary.
_BOUNDARY_OPEN = datetime(2024, 12, 31, 12, 0, tzinfo=UTC)
_ANALYSIS_INDEX = 119


class _PoisonCandle:
    """Stands in for a real (forbidden) 2025 next-bar candle. Raises if any
    attribute is ever read — proving the fixed code never touches it."""

    def __getattr__(self, name):  # pragma: no cover - only hit by a regression
        raise AssertionError(
            f"forbidden access to 2025 next-bar candle attribute {name!r} — the 2025 "
            "boundary guard must run before series[index + 1] is ever read"
        )


def _boundary_series_and_features(*, poison_entry: bool):
    """An H1 series whose analysis candle at ``_ANALYSIS_INDEX`` is
    feature-ready and whose theoretical label horizon crosses the 2025
    boundary. When ``poison_entry`` is True, the very next candle
    (``series[index + 1]``) is replaced with a sentinel that raises on any
    attribute access — the "no 2025 read" proof for test C."""
    start = _BOUNDARY_OPEN - timedelta(hours=_ANALYSIS_INDEX)
    series = make_candles(_ANALYSIS_INDEX + 1, start=start, timeframe="H1")
    assert series[_ANALYSIS_INDEX].open_time == _BOUNDARY_OPEN
    features = calculate_features(series)
    assert features[_ANALYSIS_INDEX].is_ready
    label_expires_at = series[_ANALYSIS_INDEX].close_time + timedelta(hours=12)
    assert label_expires_at >= datetime(2025, 1, 1, tzinfo=UTC)

    series = list(series)
    if poison_entry:
        series.append(_PoisonCandle())  # type: ignore[arg-type]
    return series, features


class _FakeSegmentData:
    def __init__(self, series, features):
        # an empty M15 lower-timeframe series is fine — only consulted if the
        # H1 resolver ever hits a same-bar ambiguity, which these tests don't
        # exercise (boundary rows never reach the resolver at all).
        self.series = {"H1": series, "M15": []}
        self.features = {"H1": features, "M15": []}


# --------------------------------------------------------------------------- #
# A. Boundary guard runs before the entry helper
# --------------------------------------------------------------------------- #

def test_boundary_guard_runs_before_entry_helper(monkeypatch):
    series, features = _boundary_series_and_features(poison_entry=False)
    seg_data = _FakeSegmentData(series, features)

    def _boom(**_kwargs):
        raise AssertionError("_reference_entry_and_atr must not be called for a boundary row")

    monkeypatch.setattr(r2_collector, "_reference_entry_and_atr", _boom)

    row = _build_row(
        symbol="BTCUSDT", timeframe="H1", seg_name="SEGMENT_B", index=_ANALYSIS_INDEX,
        seg_data=seg_data,
    )
    assert row.direction_class == "UNAVAILABLE"
    assert row.resolution == "UNAVAILABLE_BOUNDARY"
    assert row.label_available is False


# --------------------------------------------------------------------------- #
# B. Boundary audit contains no future entry/barriers
# --------------------------------------------------------------------------- #

def test_boundary_row_audit_has_no_future_derived_values():
    series, features = _boundary_series_and_features(poison_entry=False)
    seg_data = _FakeSegmentData(series, features)

    row = _build_row(
        symbol="BTCUSDT", timeframe="H1", seg_name="SEGMENT_B", index=_ANALYSIS_INDEX,
        seg_data=seg_data,
    )
    assert row.resolution == "UNAVAILABLE_BOUNDARY"
    assert row.audit["reference_entry"] is None
    assert row.audit["upper_barrier"] is None
    assert row.audit["lower_barrier"] is None
    assert row.audit["barrier_distance"] is None
    assert row.audit["occurred_at"] is None
    # atr14(t) is causal (from the analysis FeatureRow itself) and may be kept
    assert row.audit["atr14"] is not None


# --------------------------------------------------------------------------- #
# C. Sentinel 2025 candle — proves the next candle's `open` is never read
# --------------------------------------------------------------------------- #

def test_boundary_row_never_touches_the_2025_sentinel_candle():
    series, features = _boundary_series_and_features(poison_entry=True)
    seg_data = _FakeSegmentData(series, features)

    # if the fix regresses, this raises AssertionError from _PoisonCandle
    row = _build_row(
        symbol="BTCUSDT", timeframe="H1", seg_name="SEGMENT_B", index=_ANALYSIS_INDEX,
        seg_data=seg_data,
    )
    assert row.resolution == "UNAVAILABLE_BOUNDARY"
    assert row.direction_class == "UNAVAILABLE"


# --------------------------------------------------------------------------- #
# D. Existing strict-boundary semantics remain (equality -> unavailable)
# --------------------------------------------------------------------------- #

def test_label_expires_at_exactly_at_development_end_is_still_unavailable():
    # analysis candle chosen so label_expires_at lands exactly on
    # DEVELOPMENT_END (2025-01-01T00:00:00Z) — strict `>=`, never relaxed.
    from research.r2_dataset.protocol import DEVELOPMENT_END

    close_time_target = DEVELOPMENT_END - timedelta(hours=12)
    open_time_target = close_time_target - timedelta(hours=1) + timedelta(milliseconds=1)
    start = open_time_target - timedelta(hours=_ANALYSIS_INDEX)
    series = make_candles(_ANALYSIS_INDEX + 1, start=start, timeframe="H1")
    features = calculate_features(series)
    assert features[_ANALYSIS_INDEX].is_ready
    expires = series[_ANALYSIS_INDEX].close_time + timedelta(hours=12)
    assert expires == DEVELOPMENT_END

    seg_data = _FakeSegmentData(series, features)
    row = _build_row(
        symbol="BTCUSDT", timeframe="H1", seg_name="SEGMENT_B", index=_ANALYSIS_INDEX,
        seg_data=seg_data,
    )
    assert row.resolution == "UNAVAILABLE_BOUNDARY"


def test_label_expires_at_one_microsecond_before_development_end_is_eligible():
    from research.r2_dataset.protocol import DEVELOPMENT_END

    close_time_target = DEVELOPMENT_END - timedelta(hours=12) - timedelta(microseconds=1)
    open_time_target = close_time_target - timedelta(hours=1) + timedelta(milliseconds=1)
    start = open_time_target - timedelta(hours=_ANALYSIS_INDEX)
    series = make_candles(_ANALYSIS_INDEX + 2, start=start, timeframe="H1")
    features = calculate_features(series)
    assert features[_ANALYSIS_INDEX].is_ready

    seg_data = _FakeSegmentData(series, features)
    row = _build_row(
        symbol="BTCUSDT", timeframe="H1", seg_name="SEGMENT_B", index=_ANALYSIS_INDEX,
        seg_data=seg_data,
    )
    assert row.resolution != "UNAVAILABLE_BOUNDARY"
