"""D139 §§10-12 + D138 §11 -- manifest integrity regressions.

Every case here constructs *deliberately malformed* dataset metadata and
requires it to be rejected. These are not happy-path assertions: the point
of the manifest trust boundary is that a `HistoricalDatasetManifest`
cannot be brought into existence in a state the scanner and the pass-2
hasher would never jointly produce.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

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
    HistoricalDatasetHasher,
    HistoricalDatasetManifest,
    build_synthetic_manifest,
    finalize_manifest,
    scan_series,
)
from app.historical_evaluation.errors import (
    DatasetHashStreamError,
    IncompleteDatasetError,
    InvalidDatasetUniverseError,
    NonUtcTimestampError,
    UnsealedManifestError,
)
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2

from .dataset_helpers import (
    SYNTHETIC_HASH,
    TEST_WINDOW_END,
    TEST_WINDOW_START,
    candle,
    frozen_entries,
    full_day,
    interval,
    production_manifest,
    run_production_hasher,
    series,
)

BANGKOK = timezone(timedelta(hours=7))
SYM = "BTCUSDT"
TF = "H1"
STEP = interval(TF)
T0 = TEST_WINDOW_START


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
# D139 §10 -- direct construction of the production type
# --------------------------------------------------------------------------- #


def _production_parts(**overrides):
    """A genuine production manifest's own parts, ready to be corrupted."""
    real = production_manifest()
    parts = dict(
        dataset_version=real.dataset_version,
        provider_identity=real.provider_identity,
        window_start=real.window_start,
        window_end=real.window_end,
        series_summaries=real.series_summaries,
        gaps=real.gaps,
        segments=real.segments,
        dataset_hash=real.dataset_hash,
        seal=real.seal,
    )
    parts.update(overrides)
    return parts


def test_01_production_manifest_rejects_empty_series_summaries():
    with pytest.raises(IncompleteDatasetError):
        HistoricalDatasetManifest(
            **_production_parts(series_summaries=(), gaps=(), segments=())
        )


def test_02_production_manifest_rejects_fewer_than_28_series():
    parts = _production_parts()
    keep = parts["series_summaries"][:-1]
    dropped = parts["series_summaries"][-1]
    with pytest.raises(IncompleteDatasetError):
        HistoricalDatasetManifest(
            **_production_parts(
                series_summaries=keep,
                gaps=tuple(
                    g
                    for g in parts["gaps"]
                    if (g.symbol, g.timeframe) != (dropped.symbol, dropped.timeframe)
                ),
                segments=tuple(
                    s
                    for s in parts["segments"]
                    if (s.symbol, s.timeframe) != (dropped.symbol, dropped.timeframe)
                ),
            )
        )


def test_03_production_manifest_rejects_an_arbitrary_short_window():
    with pytest.raises(InvalidDatasetUniverseError):
        HistoricalDatasetManifest(
            **_production_parts(
                window_start=TEST_WINDOW_START, window_end=TEST_WINDOW_END
            )
        )


def test_04_production_manifest_rejects_a_non_frozen_utc_window():
    """Valid UTC values, wrong window: still not the production dataset."""
    with pytest.raises(InvalidDatasetUniverseError):
        HistoricalDatasetManifest(
            **_production_parts(window_end=FROZEN_WINDOW_END + timedelta(days=1))
        )
    with pytest.raises(InvalidDatasetUniverseError):
        HistoricalDatasetManifest(
            **_production_parts(window_start=FROZEN_WINDOW_START - timedelta(days=1))
        )


def test_05_production_manifest_rejects_a_non_canonical_series_order():
    parts = _production_parts()
    swapped = list(parts["series_summaries"])
    swapped[0], swapped[1] = swapped[1], swapped[0]
    with pytest.raises(IncompleteDatasetError):
        HistoricalDatasetManifest(**_production_parts(series_summaries=tuple(swapped)))


def test_06_production_manifest_rejects_an_empty_accepted_series():
    key = CANONICAL_SERIES_KEYS[0]
    entries = frozen_entries({key: []})
    hasher = run_production_hasher(entries)
    with pytest.raises(IncompleteDatasetError):
        hasher.finalize_manifest()


def test_07_production_manifest_rejects_a_foreign_dataset_version():
    with pytest.raises(InvalidDatasetUniverseError):
        HistoricalDatasetManifest(
            **_production_parts(dataset_version="historical-dataset-v9.9")
        )


def test_08_production_manifest_rejects_a_foreign_provider_identity():
    with pytest.raises(InvalidDatasetUniverseError):
        HistoricalDatasetManifest(**_production_parts(provider_identity="SOMEWHERE_ELSE"))


def test_09_production_manifest_rejects_a_naive_window():
    with pytest.raises(NonUtcTimestampError):
        HistoricalDatasetManifest(**_production_parts(window_start=datetime(2022, 1, 1)))


def test_10_production_manifest_rejects_a_non_utc_window():
    with pytest.raises(NonUtcTimestampError):
        HistoricalDatasetManifest(
            **_production_parts(window_end=datetime(2025, 1, 1, tzinfo=BANGKOK))
        )


def test_11_production_manifest_rejects_dropped_gaps():
    with pytest.raises((InvalidDatasetUniverseError, IncompleteDatasetError)):
        HistoricalDatasetManifest(**_production_parts(gaps=()))


def test_12_production_manifest_rejects_dropped_segments():
    with pytest.raises((InvalidDatasetUniverseError, IncompleteDatasetError)):
        HistoricalDatasetManifest(**_production_parts(segments=()))


def test_13_production_manifest_rejects_a_gap_belonging_to_no_series():
    parts = _production_parts()
    orphan = DatasetGap("SOLUSDT", "D1", FROZEN_WINDOW_START, 1)
    with pytest.raises((InvalidDatasetUniverseError, IncompleteDatasetError)):
        HistoricalDatasetManifest(
            **_production_parts(
                series_summaries=parts["series_summaries"][:1],
                gaps=(orphan,),
                segments=parts["segments"][:1],
            )
        )


def test_14_a_valid_production_manifest_comes_only_from_the_accepted_path():
    manifest = production_manifest()
    assert isinstance(manifest, HistoricalDatasetManifest)
    assert manifest.window_start == FROZEN_WINDOW_START
    assert manifest.window_end == FROZEN_WINDOW_END
    assert manifest.provider_identity == DATASET_PROVIDER_IDENTITY
    assert len(manifest.series_summaries) == len(CANONICAL_SERIES_KEYS)
    # Its own parts, reassembled unchanged, are still valid.
    assert HistoricalDatasetManifest(**_production_parts()) == manifest


# --------------------------------------------------------------------------- #
# D139 §11 -- the manifest is bound to a successful pass-2 hasher run
# --------------------------------------------------------------------------- #


def test_15_an_arbitrary_digest_cannot_seal_a_production_manifest():
    with pytest.raises(UnsealedManifestError):
        HistoricalDatasetManifest(**_production_parts(dataset_hash="0" * 64))


def test_16_a_production_manifest_cannot_be_built_without_a_seal():
    with pytest.raises(UnsealedManifestError):
        HistoricalDatasetManifest(**_production_parts(seal=None))
    with pytest.raises(UnsealedManifestError):
        HistoricalDatasetManifest(**_production_parts(seal=object()))


def test_17_a_production_manifest_cannot_be_built_before_finalization():
    hasher = run_production_hasher(finalize=False)
    with pytest.raises(UnsealedManifestError):
        hasher.finalize_manifest()


def test_18_a_hasher_whose_pass2_failed_cannot_produce_a_manifest():
    """Corrupt the second pass, then try to finalize anyway."""
    key = next(k for k in CANONICAL_SERIES_KEYS if k.timeframe == "M30")
    entries = frozen_entries({key: series([0, 2], timeframe="M30", symbol=key.symbol)})
    index = next(i for i, (k, _, _) in enumerate(entries) if k == key)
    scan = entries[index][1]
    # Pass 2 streams a contiguous pair instead of the gapped pair.
    entries[index] = (key, scan, series([0, 1], timeframe="M30", symbol=key.symbol))

    hasher = HistoricalDatasetHasher(
        provider_identity=DATASET_PROVIDER_IDENTITY,
        window_start=FROZEN_WINDOW_START,
        window_end=FROZEN_WINDOW_END,
        series_scans=[s for _, s, _ in entries],
    )
    with pytest.raises(DatasetHashStreamError):
        for _, s, candles in entries:
            hasher.begin_series(s)
            for c in candles:
                hasher.add_candle(c)
            hasher.end_series()
    with pytest.raises(UnsealedManifestError):
        hasher.finalize_manifest()


def test_19_the_manifest_digest_is_exactly_the_hasher_digest():
    hasher = run_production_hasher(finalize=False)
    digest = hasher.finalize()
    manifest = hasher.finalize_manifest()
    assert manifest.dataset_hash == digest
    assert finalize_manifest(hasher).dataset_hash == digest


def test_20_the_manifest_uses_exactly_the_scans_that_hasher_verified():
    entries = frozen_entries()
    manifest = run_production_hasher(entries).finalize_manifest()
    expected = sorted(
        (scan for _, scan, _ in entries),
        key=lambda scan: (scan.summary.symbol, TIMEFRAME_SECONDS_V2[scan.summary.timeframe]),
    )
    assert manifest.series_summaries == tuple(scan.summary for scan in expected)
    assert manifest.gaps == tuple(g for scan in expected for g in scan.gaps)
    assert manifest.segments == tuple(s for scan in expected for s in scan.segments)


def test_21_changing_a_hashed_candle_field_changes_the_manifest_hash():
    baseline = production_manifest().dataset_hash
    key = CANONICAL_SERIES_KEYS[0]
    bumped = [
        candle(timeframe=key.timeframe, index=0, symbol=key.symbol).model_copy(
            update={"close": Decimal("106")}
        )
    ]
    assert production_manifest(frozen_entries({key: bumped})).dataset_hash != baseline


def test_22_changing_a_hash_neutral_field_preserves_the_manifest_hash():
    baseline = production_manifest().dataset_hash
    key = CANONICAL_SERIES_KEYS[0]
    neutral = [
        candle(timeframe=key.timeframe, index=0, symbol=key.symbol).model_copy(
            update={"quote_volume": Decimal("98765"), "trade_count": 4242}
        )
    ]
    assert production_manifest(frozen_entries({key: neutral})).dataset_hash == baseline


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
