"""D138 §11 -- manifest integrity regressions.

Every case here constructs *deliberately malformed* dataset metadata and
requires it to be rejected. These are not happy-path assertions: the point
of P1-1 is that a `HistoricalDatasetManifest` cannot be brought into
existence in a state the scanner would never produce.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.historical_evaluation.dataset import (
    CANONICAL_SERIES_KEYS,
    DATASET_PROVIDER_IDENTITY,
    FROZEN_WINDOW_END,
    FROZEN_WINDOW_START,
    DatasetGap,
    DatasetSegment,
    DatasetSeriesScan,
    DatasetSeriesSummary,
    HistoricalDatasetManifest,
    build_synthetic_manifest,
    finalize_manifest,
    scan_series,
)
from app.historical_evaluation.domain import HISTORICAL_DATASET_VERSION
from app.historical_evaluation.errors import (
    IncompleteDatasetError,
    InvalidDatasetUniverseError,
    NonUtcTimestampError,
)

from .dataset_helpers import (
    SYNTHETIC_HASH,
    TEST_WINDOW_END,
    TEST_WINDOW_START,
    candle,
    full_day,
    interval,
)

BANGKOK = timezone(timedelta(hours=7))
SYM = "BTCUSDT"
TF = "H1"
STEP = interval(TF)
T0 = TEST_WINDOW_START


def _manifest_kwargs(**overrides):
    kwargs = dict(
        dataset_version=HISTORICAL_DATASET_VERSION,
        provider_identity=DATASET_PROVIDER_IDENTITY,
        window_start=TEST_WINDOW_START,
        window_end=TEST_WINDOW_END,
        series_summaries=(),
        gaps=(),
        segments=(),
        dataset_hash=SYNTHETIC_HASH,
    )
    kwargs.update(overrides)
    return kwargs


def _all_scans(overrides=None, *, window=(TEST_WINDOW_START, TEST_WINDOW_END)):
    overrides = overrides or {}
    start, end = window
    return [
        scan_series(
            overrides.get(key, full_day(key.timeframe, symbol=key.symbol)),
            symbol=key.symbol,
            timeframe=key.timeframe,
            window_start=start,
            window_end=end,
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


def _segment(index, first_idx, last_idx, count, symbol=SYM, timeframe=TF):
    return DatasetSegment(
        symbol=symbol,
        timeframe=timeframe,
        segment_index=index,
        first_open_time=T0 + first_idx * STEP,
        last_open_time=T0 + last_idx * STEP,
        candle_count=count,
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


# --------------------------------------------------------------------------- #
# 1-8: the manifest type itself
# --------------------------------------------------------------------------- #


def test_01_manifest_rejects_a_missing_hash():
    with pytest.raises(InvalidDatasetUniverseError):
        HistoricalDatasetManifest(**_manifest_kwargs(dataset_hash=None))


def test_02_manifest_rejects_a_short_hash():
    with pytest.raises(InvalidDatasetUniverseError):
        HistoricalDatasetManifest(**_manifest_kwargs(dataset_hash="abc"))


def test_03_manifest_rejects_an_uppercase_hash():
    with pytest.raises(InvalidDatasetUniverseError):
        HistoricalDatasetManifest(**_manifest_kwargs(dataset_hash="A" * 64))


def test_04_manifest_rejects_a_non_hex_hash():
    with pytest.raises(InvalidDatasetUniverseError):
        HistoricalDatasetManifest(**_manifest_kwargs(dataset_hash="z" * 64))


def test_05_manifest_rejects_a_foreign_dataset_version():
    with pytest.raises(InvalidDatasetUniverseError):
        HistoricalDatasetManifest(**_manifest_kwargs(dataset_version="historical-dataset-v9.9"))


def test_06_manifest_rejects_a_foreign_provider_identity():
    with pytest.raises(InvalidDatasetUniverseError):
        HistoricalDatasetManifest(**_manifest_kwargs(provider_identity="SOMEWHERE_ELSE"))


def test_07_manifest_rejects_a_naive_window_start():
    with pytest.raises(NonUtcTimestampError):
        HistoricalDatasetManifest(**_manifest_kwargs(window_start=datetime(2022, 1, 1)))


def test_08_manifest_rejects_a_non_utc_window_end():
    with pytest.raises(NonUtcTimestampError):
        HistoricalDatasetManifest(
            **_manifest_kwargs(window_end=datetime(2022, 1, 2, tzinfo=BANGKOK))
        )


# --------------------------------------------------------------------------- #
# 9-13: the finalizers
# --------------------------------------------------------------------------- #


def test_09_finalize_rejects_a_missing_series():
    with pytest.raises(IncompleteDatasetError):
        _synthetic(_all_scans()[:-1])


def test_10_finalize_rejects_a_duplicate_series():
    scans = _all_scans()
    with pytest.raises(IncompleteDatasetError):
        _synthetic(scans + [scans[0]])


def test_11_finalize_rejects_a_wholly_empty_series():
    key = CANONICAL_SERIES_KEYS[0]
    with pytest.raises(IncompleteDatasetError):
        _synthetic(_all_scans({key: []}), allow_empty_series=False)


def test_12_production_finalizer_rejects_scans_from_another_window():
    """`finalize_manifest` is unparameterized: scans taken over a convenient
    short test window do not cover the frozen window and cannot be finalized
    as the production dataset."""
    with pytest.raises(IncompleteDatasetError):
        finalize_manifest(_all_scans(), dataset_hash=SYNTHETIC_HASH)


def test_13_production_finalizer_uses_the_frozen_window_and_provider():
    """One candle per series at the frozen window start: sparse, but every
    remaining bar is accounted for as a recorded gap."""
    manifest = finalize_manifest(
        _all_scans(
            {key: [candle(timeframe=key.timeframe, index=0, symbol=key.symbol)]
             for key in CANONICAL_SERIES_KEYS},
            window=(FROZEN_WINDOW_START, FROZEN_WINDOW_END),
        ),
        dataset_hash=SYNTHETIC_HASH,
    )
    assert manifest.window_start == FROZEN_WINDOW_START
    assert manifest.window_end == FROZEN_WINDOW_END
    assert manifest.provider_identity == DATASET_PROVIDER_IDENTITY
    assert len(manifest.series_summaries) == len(CANONICAL_SERIES_KEYS)


def test_14_synthetic_builder_rejects_an_inverted_window():
    with pytest.raises(InvalidDatasetUniverseError):
        _synthetic(
            _all_scans(), window_start=TEST_WINDOW_END, window_end=TEST_WINDOW_START
        )


def test_15_synthetic_builder_rejects_a_foreign_provider_identity():
    with pytest.raises(InvalidDatasetUniverseError):
        _synthetic(_all_scans(), provider_identity="SOMETHING_ELSE")


# --------------------------------------------------------------------------- #
# 16-25: hand-built scan metadata that the scanner would never produce
# --------------------------------------------------------------------------- #


def test_16_gap_rejects_a_zero_missing_bar_count():
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetGap(SYM, TF, T0 + STEP, 0)


def test_17_gap_rejects_a_naive_expected_open_time():
    with pytest.raises(NonUtcTimestampError):
        DatasetGap(SYM, TF, datetime(2022, 1, 1, 1), 1)


def test_18_gap_rejects_a_symbol_outside_the_universe():
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetGap("DOGEUSDT", TF, T0 + STEP, 1)


def test_19_segment_rejects_a_zero_candle_count():
    with pytest.raises(InvalidDatasetUniverseError):
        _segment(0, 0, 0, 0)


def test_20_segment_rejects_a_negative_index():
    with pytest.raises(InvalidDatasetUniverseError):
        _segment(-1, 0, 1, 2)


def test_21_scan_rejects_a_foreign_segment():
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSeriesScan(
            summary=_summary(2, 0, 1, 1),
            gaps=(),
            segments=(_segment(0, 0, 1, 2, symbol="ETHUSDT"),),
        )


def test_22_scan_rejects_non_sequential_segment_indices():
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSeriesScan(
            summary=_summary(2, 0, 2, 2),
            gaps=(DatasetGap(SYM, TF, T0 + STEP, 1),),
            segments=(_segment(1, 0, 0, 1), _segment(0, 2, 2, 1)),
        )


def test_23_scan_rejects_overlapping_segments():
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSeriesScan(
            summary=_summary(4, 0, 3, 2),
            gaps=(DatasetGap(SYM, TF, T0 + STEP, 1),),
            segments=(_segment(0, 0, 2, 2), _segment(1, 1, 3, 2)),
        )


def test_24_scan_rejects_a_segment_total_that_contradicts_the_summary():
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSeriesScan(
            summary=_summary(99, 0, 1, 1),
            gaps=(),
            segments=(_segment(0, 0, 1, 2),),
        )


def test_25_scan_rejects_summary_boundaries_that_contradict_the_segments():
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSeriesScan(
            summary=_summary(2, 0, 5, 1),
            gaps=(),
            segments=(_segment(0, 0, 1, 2),),
        )


def test_26_scan_rejects_a_missing_interior_gap():
    """Two segments must be separated by exactly one recorded gap."""
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSeriesScan(
            summary=_summary(2, 0, 2, 2),
            gaps=(),
            segments=(_segment(0, 0, 0, 1), _segment(1, 2, 2, 1)),
        )


def test_27_scan_rejects_a_gap_inside_an_observed_segment():
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSeriesScan(
            summary=_summary(4, 0, 3, 1),
            gaps=(DatasetGap(SYM, TF, T0 + STEP, 1),),
            segments=(_segment(0, 0, 3, 4),),
        )


def test_28_scan_rejects_two_leading_gaps():
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSeriesScan(
            summary=_summary(1, 3, 3, 1),
            gaps=(
                DatasetGap(SYM, TF, T0, 1),
                DatasetGap(SYM, TF, T0 + STEP, 1),
            ),
            segments=(_segment(0, 3, 3, 1),),
        )


def test_29_summary_rejects_an_empty_series_with_boundaries():
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSeriesSummary(SYM, TF, 0, T0, T0, 0)


def test_30_summary_rejects_reversed_boundaries():
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSeriesSummary(SYM, TF, 2, T0 + STEP, T0, 1)


def test_31_summary_rejects_a_non_empty_series_with_zero_segments():
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSeriesSummary(SYM, TF, 2, T0, T0 + STEP, 0)


def test_32_scan_rejects_a_foreign_gap():
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSeriesScan(
            summary=_summary(2, 0, 3, 2),
            gaps=(DatasetGap("ETHUSDT", TF, T0 + STEP, 2),),
            segments=(_segment(0, 0, 0, 1), _segment(1, 3, 3, 1)),
        )


def test_33_scan_rejects_a_segment_count_that_contradicts_the_summary():
    with pytest.raises(InvalidDatasetUniverseError):
        DatasetSeriesScan(
            summary=_summary(2, 0, 3, 5),
            gaps=(DatasetGap(SYM, TF, T0 + STEP, 2),),
            segments=(_segment(0, 0, 0, 1), _segment(1, 3, 3, 1)),
        )
