"""D139 §§6-9 + §12 -- exact segment and gap topology.

The manifest's structural claims are not independent facts that merely
have to add up. A segment's candle count is *implied* by its boundaries;
an interior gap's position and count are *implied* by the segments it
separates; the boundary gaps are *implied* by the window. Each of these
is pinned exactly here, so that a malicious combination of wrong spans
and wrong gap positions is rejected on structure rather than surviving
because the arithmetic happens to balance (§9).
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.historical_evaluation.dataset import (
    CANONICAL_SERIES_KEYS,
    DatasetGap,
    DatasetSegment,
    DatasetSeriesScan,
    DatasetSeriesSummary,
    build_synthetic_manifest,
    scan_series,
)
from app.historical_evaluation.errors import (
    InvalidDatasetUniverseError,
    OffGridCandleError,
)

from .dataset_helpers import TEST_WINDOW_END, TEST_WINDOW_START, interval, series

SYM = "BTCUSDT"
TF = "H1"
STEP = interval(TF)
T0 = TEST_WINDOW_START
DAY_BARS = int((TEST_WINDOW_END - TEST_WINDOW_START) / STEP)  # 24 H1 bars


def _seg(index, first_idx, last_idx, count):
    return DatasetSegment(
        symbol=SYM,
        timeframe=TF,
        segment_index=index,
        first_open_time=T0 + first_idx * STEP,
        last_open_time=T0 + last_idx * STEP,
        candle_count=count,
    )


def _gap(idx, missing, *, offset=timedelta(0)):
    return DatasetGap(
        symbol=SYM,
        timeframe=TF,
        expected_open_time=T0 + idx * STEP + offset,
        missing_bar_count=missing,
    )


def _summary(count, first_idx, last_idx, segment_count):
    return DatasetSeriesSummary(
        symbol=SYM,
        timeframe=TF,
        candle_count=count,
        first_open_time=T0 + first_idx * STEP,
        last_open_time=T0 + last_idx * STEP,
        segment_count=segment_count,
    )


def _windowed(scan):
    """Push one hand-built scan through the window-aware boundary checks."""
    return build_synthetic_manifest(
        [scan], window_start=TEST_WINDOW_START, window_end=TEST_WINDOW_END
    )


# --------------------------------------------------------------------------- #
# §6 / §12-A / §12-D -- exact segment span
# --------------------------------------------------------------------------- #


def test_a_segment_span_and_count_must_agree():
    """H1 00:00..02:00 is three bars, not two."""
    with pytest.raises(InvalidDatasetUniverseError):
        _seg(0, 0, 2, 2)


def test_a_segment_span_and_count_must_agree_in_the_other_direction():
    with pytest.raises(InvalidDatasetUniverseError):
        _seg(0, 0, 2, 4)


def test_a_single_bar_segment_is_exactly_one_candle():
    assert _seg(0, 5, 5, 1).candle_count == 1
    with pytest.raises(InvalidDatasetUniverseError):
        _seg(0, 5, 5, 2)


def test_d_segment_span_must_be_an_exact_interval_multiple():
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSegment(
            symbol=SYM,
            timeframe=TF,
            segment_index=0,
            first_open_time=T0,
            last_open_time=T0 + STEP + timedelta(minutes=30),
            candle_count=2,
        )


def test_d_segment_boundaries_must_be_on_the_window_grid():
    """A span that is a whole number of intervals can still sit off-grid."""
    skew = timedelta(minutes=30)
    scan = DatasetSeriesScan(
        summary=DatasetSeriesSummary(
            symbol=SYM,
            timeframe=TF,
            candle_count=DAY_BARS,
            first_open_time=T0 + skew,
            last_open_time=T0 + (DAY_BARS - 1) * STEP + skew,
            segment_count=1,
        ),
        gaps=(_gap(0, 1),),
        segments=(
            DatasetSegment(
                symbol=SYM,
                timeframe=TF,
                segment_index=0,
                first_open_time=T0 + skew,
                last_open_time=T0 + (DAY_BARS - 1) * STEP + skew,
                candle_count=DAY_BARS,
            ),
        ),
    )
    with pytest.raises(OffGridCandleError):
        _windowed(scan)


def test_totals_reconciling_does_not_rescue_a_bad_span():
    """§9: the aggregate is a cross-check, never a substitute."""
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSeriesScan(
            summary=_summary(2, 0, 2, 1),
            gaps=(),
            segments=(_seg(0, 0, 2, 2),),
        )


# --------------------------------------------------------------------------- #
# §7 / §12-B / §12-C -- exact interior gap structure
# --------------------------------------------------------------------------- #


def test_b_right_gap_count_but_wrong_expected_open_time_is_rejected():
    """Segments 00:00..01:00 and 04:00..05:00 imply a gap AT 02:00 of two
    bars. A gap of two bars at 03:00 is a different, wrong claim -- and the
    totals still add up."""
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSeriesScan(
            summary=_summary(4, 0, 5, 2),
            gaps=(_gap(3, 2),),
            segments=(_seg(0, 0, 1, 2), _seg(1, 4, 5, 2)),
        )


def test_b_the_correct_interior_gap_is_accepted():
    scan = DatasetSeriesScan(
        summary=_summary(4, 0, 5, 2),
        gaps=(_gap(2, 2),),
        segments=(_seg(0, 0, 1, 2), _seg(1, 4, 5, 2)),
    )
    assert scan.gaps[0].expected_open_time == T0 + 2 * STEP
    assert scan.gaps[0].missing_bar_count == 2


def test_c_right_expected_open_time_but_wrong_missing_count_is_rejected():
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSeriesScan(
            summary=_summary(4, 0, 5, 2),
            gaps=(_gap(2, 1),),
            segments=(_seg(0, 0, 1, 2), _seg(1, 4, 5, 2)),
        )
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSeriesScan(
            summary=_summary(4, 0, 5, 2),
            gaps=(_gap(2, 3),),
            segments=(_seg(0, 0, 1, 2), _seg(1, 4, 5, 2)),
        )


def test_an_off_grid_segment_separation_is_rejected():
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSeriesScan(
            summary=DatasetSeriesSummary(
                symbol=SYM,
                timeframe=TF,
                candle_count=2,
                first_open_time=T0,
                last_open_time=T0 + 3 * STEP + timedelta(minutes=30),
                segment_count=2,
            ),
            gaps=(_gap(1, 2),),
            segments=(
                _seg(0, 0, 0, 1),
                DatasetSegment(
                    symbol=SYM,
                    timeframe=TF,
                    segment_index=1,
                    first_open_time=T0 + 3 * STEP + timedelta(minutes=30),
                    last_open_time=T0 + 3 * STEP + timedelta(minutes=30),
                    candle_count=1,
                ),
            ),
        )


def test_interior_gaps_must_be_in_chronological_order():
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSeriesScan(
            summary=_summary(3, 0, 8, 3),
            gaps=(_gap(5, 2), _gap(1, 2)),
            segments=(_seg(0, 0, 0, 1), _seg(1, 3, 3, 1), _seg(2, 7, 8, 2)),
        )


# --------------------------------------------------------------------------- #
# §8 / §12-E..H -- exact leading and trailing gap structure
# --------------------------------------------------------------------------- #


def _full_day_scan():
    return scan_series(
        series(range(DAY_BARS), timeframe=TF, symbol=SYM),
        symbol=SYM,
        timeframe=TF,
        window_start=TEST_WINDOW_START,
        window_end=TEST_WINDOW_END,
    )


def test_a_complete_series_has_no_boundary_gaps():
    scan = _full_day_scan()
    assert scan.gaps == ()
    assert _windowed(scan).gaps == ()


def test_a_fabricated_boundary_gap_on_a_complete_series_is_rejected():
    complete = _full_day_scan()
    with pytest.raises(InvalidDatasetUniverseError):
        _windowed(
            DatasetSeriesScan(
                summary=complete.summary,
                gaps=(_gap(0, 1),),
                segments=complete.segments,
            )
        )


def test_e_a_missing_required_leading_gap_is_rejected():
    """Observation starts at 02:00, so a leading gap is mandatory."""
    with pytest.raises(InvalidDatasetUniverseError):
        _windowed(
            DatasetSeriesScan(
                summary=_summary(DAY_BARS - 2, 2, DAY_BARS - 1, 1),
                gaps=(),
                segments=(_seg(0, 2, DAY_BARS - 1, DAY_BARS - 2),),
            )
        )


def test_f_a_wrong_leading_missing_count_is_rejected():
    with pytest.raises(InvalidDatasetUniverseError):
        _windowed(
            DatasetSeriesScan(
                summary=_summary(DAY_BARS - 2, 2, DAY_BARS - 1, 1),
                gaps=(_gap(0, 1),),
                segments=(_seg(0, 2, DAY_BARS - 1, DAY_BARS - 2),),
            )
        )


def test_f_a_wrong_leading_expected_open_time_is_rejected():
    """A leading gap always starts at the window start."""
    with pytest.raises(InvalidDatasetUniverseError):
        _windowed(
            DatasetSeriesScan(
                summary=_summary(DAY_BARS - 2, 2, DAY_BARS - 1, 1),
                gaps=(_gap(1, 2),),
                segments=(_seg(0, 2, DAY_BARS - 1, DAY_BARS - 2),),
            )
        )


def test_the_correct_leading_gap_is_accepted():
    manifest = _windowed(
        DatasetSeriesScan(
            summary=_summary(DAY_BARS - 2, 2, DAY_BARS - 1, 1),
            gaps=(_gap(0, 2),),
            segments=(_seg(0, 2, DAY_BARS - 1, DAY_BARS - 2),),
        )
    )
    assert manifest.gaps[0].expected_open_time == TEST_WINDOW_START
    assert manifest.gaps[0].missing_bar_count == 2


def test_g_a_missing_required_trailing_gap_is_rejected():
    with pytest.raises(InvalidDatasetUniverseError):
        _windowed(
            DatasetSeriesScan(
                summary=_summary(DAY_BARS - 3, 0, DAY_BARS - 4, 1),
                gaps=(),
                segments=(_seg(0, 0, DAY_BARS - 4, DAY_BARS - 3),),
            )
        )


def test_h_a_wrong_trailing_missing_count_is_rejected():
    with pytest.raises(InvalidDatasetUniverseError):
        _windowed(
            DatasetSeriesScan(
                summary=_summary(DAY_BARS - 3, 0, DAY_BARS - 4, 1),
                gaps=(_gap(DAY_BARS - 3, 1),),
                segments=(_seg(0, 0, DAY_BARS - 4, DAY_BARS - 3),),
            )
        )


def test_h_a_wrong_trailing_expected_open_time_is_rejected():
    with pytest.raises(InvalidDatasetUniverseError):
        _windowed(
            DatasetSeriesScan(
                summary=_summary(DAY_BARS - 3, 0, DAY_BARS - 4, 1),
                gaps=(_gap(DAY_BARS - 2, 3),),
                segments=(_seg(0, 0, DAY_BARS - 4, DAY_BARS - 3),),
            )
        )


def test_the_correct_trailing_gap_is_accepted():
    manifest = _windowed(
        DatasetSeriesScan(
            summary=_summary(DAY_BARS - 3, 0, DAY_BARS - 4, 1),
            gaps=(_gap(DAY_BARS - 3, 3),),
            segments=(_seg(0, 0, DAY_BARS - 4, DAY_BARS - 3),),
        )
    )
    assert manifest.gaps[0].expected_open_time == T0 + (DAY_BARS - 3) * STEP
    assert manifest.gaps[0].missing_bar_count == 3


def test_an_empty_synthetic_series_is_one_whole_window_gap():
    empty = scan_series(
        [], symbol=SYM, timeframe=TF,
        window_start=TEST_WINDOW_START, window_end=TEST_WINDOW_END,
    )
    manifest = _windowed(empty)
    assert manifest.gaps == (_gap(0, DAY_BARS),)

    with pytest.raises(InvalidDatasetUniverseError):
        _windowed(
            DatasetSeriesScan(
                summary=DatasetSeriesSummary(SYM, TF, 0, None, None, 0),
                gaps=(_gap(0, DAY_BARS - 1),),
                segments=(),
            )
        )


# --------------------------------------------------------------------------- #
# §12-I -- correct totals do not rescue wrong topology
# --------------------------------------------------------------------------- #


def test_i_balanced_totals_with_wrong_topology_are_still_rejected():
    """Observed 4 + missing 20 == 24 window bars, yet the interior gap sits
    two bars away from where the segments say it must be."""
    bad = DatasetSeriesScan(
        summary=_summary(4, 0, 5, 2),
        gaps=(_gap(2, 2), _gap(6, 18)),
        segments=(_seg(0, 0, 1, 2), _seg(1, 4, 5, 2)),
    )
    assert bad.summary.candle_count + sum(g.missing_bar_count for g in bad.gaps) == DAY_BARS
    _windowed(bad)  # the correct topology is accepted

    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSeriesScan(
            summary=_summary(4, 0, 5, 2),
            gaps=(_gap(3, 2), _gap(6, 18)),
            segments=(_seg(0, 0, 1, 2), _seg(1, 4, 5, 2)),
        )


def test_i_balanced_totals_with_a_wrong_boundary_gap_are_still_rejected():
    """Totals balance at 24, but the leading gap claims to start one bar
    after the window does."""
    with pytest.raises(InvalidDatasetUniverseError):
        _windowed(
            DatasetSeriesScan(
                summary=_summary(DAY_BARS - 2, 2, DAY_BARS - 1, 1),
                gaps=(_gap(1, 2),),
                segments=(_seg(0, 2, DAY_BARS - 1, DAY_BARS - 2),),
            )
        )


def test_scans_from_a_different_window_are_caught_structurally():
    """§9 in practice: the exact boundary rules fire first, so the aggregate
    total never has to be the thing that catches a mismatched window."""
    scan = scan_series(
        series(range(DAY_BARS), timeframe=TF, symbol=SYM),
        symbol=SYM, timeframe=TF,
        window_start=TEST_WINDOW_START, window_end=TEST_WINDOW_END,
    )
    with pytest.raises(InvalidDatasetUniverseError):
        build_synthetic_manifest(
            [scan],
            window_start=TEST_WINDOW_START,
            window_end=TEST_WINDOW_END + timedelta(days=1),
        )


def test_the_aggregate_cross_check_is_retained_and_always_satisfied():
    """It is defence in depth, not the primary defence: on every structurally
    valid series it holds by construction."""
    for indices in ([0], [0, 5, 6, 20], list(range(DAY_BARS)), []):
        scan = scan_series(
            series(indices, timeframe=TF, symbol=SYM),
            symbol=SYM, timeframe=TF,
            window_start=TEST_WINDOW_START, window_end=TEST_WINDOW_END,
        )
        accounted = scan.summary.candle_count + sum(g.missing_bar_count for g in scan.gaps)
        assert accounted == DAY_BARS
        _windowed(scan)


# --------------------------------------------------------------------------- #
# The scanner's own output satisfies every rule above
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("indices", [
    [0], list(range(DAY_BARS)), [0, 5, 6, 20], [3, 4, 5], [0, 23], [7],
])
def test_the_scanner_always_produces_exactly_conforming_topology(indices):
    scan = scan_series(
        series(indices, timeframe=TF, symbol=SYM),
        symbol=SYM, timeframe=TF,
        window_start=TEST_WINDOW_START, window_end=TEST_WINDOW_END,
    )
    manifest = _windowed(scan)
    assert manifest.series_summaries[0] == scan.summary


@pytest.mark.parametrize("key", CANONICAL_SERIES_KEYS[:7])
def test_every_timeframe_scans_to_conforming_topology(key):
    step = interval(key.timeframe)
    bars = int((TEST_WINDOW_END - TEST_WINDOW_START) / step)
    picks = sorted({0, bars // 3, bars // 2, bars - 1})
    scan = scan_series(
        series(picks, timeframe=key.timeframe, symbol=key.symbol),
        symbol=key.symbol, timeframe=key.timeframe,
        window_start=TEST_WINDOW_START, window_end=TEST_WINDOW_END,
    )
    build_synthetic_manifest(
        [scan], window_start=TEST_WINDOW_START, window_end=TEST_WINDOW_END
    )
