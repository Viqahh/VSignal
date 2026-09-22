"""D138 §12 -- pass-2 stream integrity regressions.

P1-2: the persisted stream re-read by pass 2 is part of the dataset trust
boundary. Pass 1 having been valid proves nothing about the bytes pass 2
reads back, so every pass-2 candle is re-validated and the pass-2 topology
must reproduce the pass-1 topology exactly.

Every case below is a deliberately corrupted second pass that must be
rejected, plus the hash-neutrality / hash-difference proofs that bound what
the canonical formula actually commits to.
"""

from __future__ import annotations

from datetime import timedelta, timezone
from decimal import Decimal

import pytest

from app.historical_evaluation.dataset import (
    CANONICAL_SERIES_KEYS,
    DATASET_PROVIDER_IDENTITY,
    HistoricalDatasetHasher,
    scan_series,
)
from app.historical_evaluation.errors import (
    CandleNotClosedError,
    CandleOutOfWindowError,
    DatasetCandleMismatchError,
    DatasetHashStreamError,
    DuplicateCandleError,
    IncompleteDatasetError,
    InvalidDatasetUniverseError,
    NonUtcTimestampError,
    OffGridCandleError,
    OutOfOrderCandleError,
)
from app.market_data.errors import MarketDataInvalid

from .dataset_helpers import (
    TEST_WINDOW_END,
    TEST_WINDOW_START,
    candle,
    full_day,
    interval,
    series,
)

BANGKOK = timezone(timedelta(hours=7))


def _entries(overrides=None):
    """`(key, pass-1 scan, pass-2 candles)` for all 28 accepted series."""
    overrides = overrides or {}
    out = []
    for key in CANONICAL_SERIES_KEYS:
        candles = overrides.get(key, full_day(key.timeframe, symbol=key.symbol))
        scan = scan_series(
            candles,
            symbol=key.symbol,
            timeframe=key.timeframe,
            window_start=TEST_WINDOW_START,
            window_end=TEST_WINDOW_END,
        )
        out.append((key, scan, candles))
    return out


def _hasher(entries, *, provider=DATASET_PROVIDER_IDENTITY):
    return HistoricalDatasetHasher(
        provider_identity=provider,
        window_start=TEST_WINDOW_START,
        window_end=TEST_WINDOW_END,
        series_scans=[s for _, s, _ in entries],
    )


def _run(entries, *, order=None, provider=DATASET_PROVIDER_IDENTITY):
    hasher = _hasher(entries, provider=provider)
    for _, scan, candles in order if order is not None else entries:
        hasher.begin_series(scan)
        for c in candles:
            hasher.add_candle(c)
        hasher.end_series()
    return hasher.finalize()


def _patch_first(entries, candles):
    """Replace the pass-2 candles of the first series, keeping its pass-1 scan."""
    key, scan, _ = entries[0]
    entries[0] = (key, scan, candles)
    return entries


# --------------------------------------------------------------------------- #
# Constructor / sequencing
# --------------------------------------------------------------------------- #


def test_01_missing_series_is_rejected():
    with pytest.raises(IncompleteDatasetError):
        _hasher(_entries()[:-1])


def test_02_duplicate_series_is_rejected():
    entries = _entries()
    with pytest.raises(DatasetHashStreamError):
        HistoricalDatasetHasher(
            provider_identity=DATASET_PROVIDER_IDENTITY,
            window_start=TEST_WINDOW_START,
            window_end=TEST_WINDOW_END,
            series_scans=[entries[0][1]] * len(entries),
        )


def test_03_foreign_provider_identity_is_rejected():
    with pytest.raises(InvalidDatasetUniverseError):
        _hasher(_entries(), provider="SOMEWHERE_ELSE")


def test_04_series_out_of_canonical_order_is_rejected():
    entries = _entries()
    with pytest.raises(DatasetHashStreamError):
        _run(entries, order=list(reversed(entries)))


def test_05_beginning_a_series_before_ending_the_previous_is_rejected():
    entries = _entries()
    hasher = _hasher(entries)
    hasher.begin_series(entries[0][1])
    with pytest.raises(DatasetHashStreamError):
        hasher.begin_series(entries[1][1])


def test_06_add_candle_outside_a_series_is_rejected():
    entries = _entries()
    hasher = _hasher(entries)
    with pytest.raises(DatasetHashStreamError):
        hasher.add_candle(entries[0][2][0])


def test_07_end_series_outside_a_series_is_rejected():
    hasher = _hasher(_entries())
    with pytest.raises(DatasetHashStreamError):
        hasher.end_series()


def test_08_finalize_before_all_series_is_rejected():
    entries = _entries()
    hasher = _hasher(entries)
    _, scan, candles = entries[0]
    hasher.begin_series(scan)
    for c in candles:
        hasher.add_candle(c)
    hasher.end_series()
    with pytest.raises(DatasetHashStreamError):
        hasher.finalize()


def test_09_finalize_with_an_open_series_is_rejected():
    entries = _entries()
    hasher = _hasher(entries)
    hasher.begin_series(entries[0][1])
    with pytest.raises(DatasetHashStreamError):
        hasher.finalize()


def test_10_reuse_after_finalize_is_rejected():
    entries = _entries()
    hasher = _hasher(entries)
    for _, scan, candles in entries:
        hasher.begin_series(scan)
        for c in candles:
            hasher.add_candle(c)
        hasher.end_series()
    hasher.finalize()
    with pytest.raises(DatasetHashStreamError):
        hasher.add_candle(entries[0][2][0])
    with pytest.raises(DatasetHashStreamError):
        hasher.begin_series(entries[0][1])
    with pytest.raises(DatasetHashStreamError):
        hasher.finalize()


# --------------------------------------------------------------------------- #
# Per-candle re-validation
# --------------------------------------------------------------------------- #


def test_11_candle_from_the_wrong_symbol_is_rejected():
    entries = _entries()
    key, _, candles = entries[0]
    foreign = candle(timeframe=key.timeframe, index=0, symbol="SOLUSDT")
    with pytest.raises(DatasetCandleMismatchError):
        _run(_patch_first(entries, [foreign] + candles[1:]))


def test_12_candle_from_the_wrong_timeframe_is_rejected():
    entries = _entries()
    key, _, candles = entries[0]
    other_tf = "D1" if key.timeframe != "D1" else "H1"
    foreign = candles[0].model_copy(update={"timeframe": other_tf})
    with pytest.raises(DatasetCandleMismatchError):
        _run(_patch_first(entries, [foreign] + candles[1:]))


def test_13_candle_from_the_wrong_provider_is_rejected():
    entries = _entries()
    _, _, candles = entries[0]
    foreign = candles[0].model_copy(update={"provider": "KRAKEN"})
    with pytest.raises(DatasetCandleMismatchError):
        _run(_patch_first(entries, [foreign] + candles[1:]))


def test_14_candle_from_the_wrong_market_is_rejected():
    entries = _entries()
    _, _, candles = entries[0]
    foreign = candles[0].model_copy(update={"market": "EQUITY"})
    with pytest.raises(DatasetCandleMismatchError):
        _run(_patch_first(entries, [foreign] + candles[1:]))


def test_15_unclosed_candle_is_rejected():
    entries = _entries()
    _, _, candles = entries[0]
    open_bar = candles[-1].model_copy(update={"is_closed": False})
    with pytest.raises(CandleNotClosedError):
        _run(_patch_first(entries, candles[:-1] + [open_bar]))


def test_16_out_of_window_candle_is_rejected():
    entries = _entries()
    key, _, candles = entries[0]
    step = interval(key.timeframe)
    late = candles[-1].model_copy(
        update={
            "open_time": candles[-1].open_time + step,
            "close_time": candles[-1].close_time + step,
        }
    )
    with pytest.raises(CandleOutOfWindowError):
        _run(_patch_first(entries, candles[:-1] + [late]))


def test_17_off_grid_candle_is_rejected():
    entries = _entries()
    key, _, candles = entries[0]
    skew = interval(key.timeframe) / 2
    crooked = candles[0].model_copy(
        update={
            "open_time": candles[0].open_time + skew,
            "close_time": candles[0].close_time + skew,
        }
    )
    with pytest.raises(OffGridCandleError):
        _run(_patch_first(entries, [crooked] + candles[1:]))


def test_18_naive_open_time_is_rejected():
    entries = _entries()
    _, _, candles = entries[0]
    naive = candles[0].model_copy(update={"open_time": candles[0].open_time.replace(tzinfo=None)})
    with pytest.raises(NonUtcTimestampError):
        _run(_patch_first(entries, [naive] + candles[1:]))


def test_19_non_utc_fetched_at_is_rejected():
    entries = _entries()
    _, _, candles = entries[0]
    skewed = candles[0].model_copy(
        update={"fetched_at": candles[0].fetched_at.astimezone(BANGKOK)}
    )
    with pytest.raises(NonUtcTimestampError):
        _run(_patch_first(entries, [skewed] + candles[1:]))


def test_20_duplicate_candle_is_rejected():
    entries = _entries()
    _, _, candles = entries[0]
    with pytest.raises(DuplicateCandleError):
        _run(_patch_first(entries, [candles[0], candles[0]] + candles[1:]))


def test_21_reordered_candles_are_rejected():
    entries = _entries()
    _, _, candles = entries[0]
    with pytest.raises(OutOfOrderCandleError):
        _run(_patch_first(entries, [candles[1], candles[0]] + candles[2:]))


# --------------------------------------------------------------------------- #
# Topology reconciliation against pass 1
# --------------------------------------------------------------------------- #


def test_22_too_few_candles_is_rejected():
    entries = _entries()
    _, _, candles = entries[0]
    with pytest.raises(DatasetHashStreamError):
        _run(_patch_first(entries, candles[:-1]))


def test_23_too_many_candles_is_rejected():
    entries = _entries()
    key, _, candles = entries[0]
    extra = candle(timeframe=key.timeframe, index=len(candles), symbol=key.symbol)
    with pytest.raises(DatasetHashStreamError):
        _run(_patch_first(entries, candles + [extra]))


def test_24_a_different_slice_of_the_series_is_rejected():
    """Same series, shifted by one bar: the scan no longer describes it."""
    entries = _entries()
    key, _, candles = entries[0]
    lying = scan_series(
        candles[1:],
        symbol=key.symbol,
        timeframe=key.timeframe,
        window_start=TEST_WINDOW_START,
        window_end=TEST_WINDOW_END,
    )
    entries[0] = (key, lying, candles)
    with pytest.raises(DatasetHashStreamError):
        _run(entries)


def test_25_same_count_first_and_last_but_different_topology_is_rejected():
    """The D138 §12 counterexample.

    Pass 1 sees `00:00, 01:00, 02:00, 03:00` (four one-bar segments, three
    interior gaps). Pass 2 sees `00:00, 00:30, 02:30, 03:00` -- identical
    candle count, identical first open, identical last open, and a wholly
    different series. Count/first/last alone would accept it; comparing the
    derived segment and gap topology rejects it.
    """
    key = next(k for k in CANONICAL_SERIES_KEYS if k.timeframe == "M30")
    pass1 = series([0, 2, 4, 6], timeframe="M30", symbol=key.symbol)
    pass2 = series([0, 1, 5, 6], timeframe="M30", symbol=key.symbol)

    scan1 = scan_series(
        pass1,
        symbol=key.symbol,
        timeframe="M30",
        window_start=TEST_WINDOW_START,
        window_end=TEST_WINDOW_END,
    )
    scan2 = scan_series(
        pass2,
        symbol=key.symbol,
        timeframe="M30",
        window_start=TEST_WINDOW_START,
        window_end=TEST_WINDOW_END,
    )
    # The premise: count, first and last really are identical.
    assert scan1.summary.candle_count == scan2.summary.candle_count
    assert scan1.summary.first_open_time == scan2.summary.first_open_time
    assert scan1.summary.last_open_time == scan2.summary.last_open_time
    assert scan1.segments != scan2.segments

    entries = _entries({key: pass1})
    index = next(i for i, (k, _, _) in enumerate(entries) if k == key)
    entries[index] = (key, scan1, pass2)
    with pytest.raises(DatasetHashStreamError):
        _run(entries)


def test_26_a_moved_gap_is_rejected():
    """Same count, same first/last, same segment count -- different gap."""
    key = next(k for k in CANONICAL_SERIES_KEYS if k.timeframe == "M30")
    pass1 = series([0, 1, 4, 5], timeframe="M30", symbol=key.symbol)
    pass2 = series([0, 2, 3, 5], timeframe="M30", symbol=key.symbol)
    scan1 = scan_series(
        pass1,
        symbol=key.symbol,
        timeframe="M30",
        window_start=TEST_WINDOW_START,
        window_end=TEST_WINDOW_END,
    )
    entries = _entries({key: pass1})
    index = next(i for i, (k, _, _) in enumerate(entries) if k == key)
    entries[index] = (key, scan1, pass2)
    with pytest.raises(DatasetHashStreamError):
        _run(entries)


# --------------------------------------------------------------------------- #
# What the canonical hash does and does not commit to
# --------------------------------------------------------------------------- #


def _variant(field, value):
    entries = _entries()
    _, _, candles = entries[0]
    patched = [candles[0].model_copy(update={field: value})] + candles[1:]
    return _run(_patch_first(entries, patched))


def test_27_quote_volume_is_hash_neutral():
    assert _variant("quote_volume", Decimal("987654")) == _run(_entries())


def test_28_trade_count_is_hash_neutral():
    assert _variant("trade_count", 424242) == _run(_entries())


def test_29_fetched_at_is_hash_neutral():
    entries = _entries()
    _, _, candles = entries[0]
    later = candles[0].close_time + timedelta(days=30)
    assert _variant("fetched_at", later) == _run(_entries())


def test_30_open_time_is_hashed():
    """Same candle count, same OHLCV, shifted one bar forward: different hash."""
    key = next(k for k in CANONICAL_SERIES_KEYS if k.timeframe == "H1")
    baseline_candles = series(range(0, 23), timeframe="H1", symbol=key.symbol)
    shifted_candles = series(range(1, 24), timeframe="H1", symbol=key.symbol)
    assert len(baseline_candles) == len(shifted_candles)
    assert _run(_entries({key: shifted_candles})) != _run(_entries({key: baseline_candles}))


@pytest.mark.parametrize("field", ["open", "high", "low", "close", "volume"])
def test_31_ohlcv_is_hashed(field):
    entries = _entries()
    _, _, candles = entries[0]
    current = getattr(candles[0], field)
    patched = [candles[0].model_copy(update={field: current + Decimal("1")})] + candles[1:]
    assert _run(_patch_first(entries, patched)) != _run(_entries())


def test_32_the_hasher_never_accumulates_candles():
    """Bounded memory: no hasher or tracker state holds the candle stream."""
    entries = _entries()
    hasher = _hasher(entries)
    for _, scan, candles in entries:
        hasher.begin_series(scan)
        for c in candles:
            hasher.add_candle(c)
        hasher.end_series()
    candle_type = type(entries[0][2][0])
    for name, value in vars(hasher).items():
        if isinstance(value, (list, tuple, set, dict)):
            assert not any(isinstance(item, candle_type) for item in value), (
                f"{name} retains Candle objects"
            )


# --------------------------------------------------------------------------- #
# Accepted market-data validation is applied to pass 2 as well
# --------------------------------------------------------------------------- #


def test_33_naive_close_time_is_rejected():
    entries = _entries()
    _, _, candles = entries[0]
    naive = candles[0].model_copy(
        update={"close_time": candles[0].close_time.replace(tzinfo=None)}
    )
    with pytest.raises(NonUtcTimestampError):
        _run(_patch_first(entries, [naive] + candles[1:]))


def test_34_non_utc_close_time_is_rejected():
    entries = _entries()
    _, _, candles = entries[0]
    skewed = candles[0].model_copy(
        update={"close_time": candles[0].close_time.astimezone(BANGKOK)}
    )
    with pytest.raises(NonUtcTimestampError):
        _run(_patch_first(entries, [skewed] + candles[1:]))


def test_35_naive_fetched_at_is_rejected():
    entries = _entries()
    _, _, candles = entries[0]
    naive = candles[0].model_copy(
        update={"fetched_at": candles[0].fetched_at.replace(tzinfo=None)}
    )
    with pytest.raises(NonUtcTimestampError):
        _run(_patch_first(entries, [naive] + candles[1:]))


def test_36_off_grid_interior_candle_is_rejected():
    """Not the first candle: an interior bar knocked off the grid."""
    entries = _entries()
    key, _, candles = entries[0]
    skew = interval(key.timeframe) / 2
    crooked = candles[5].model_copy(
        update={
            "open_time": candles[5].open_time + skew,
            "close_time": candles[5].close_time + skew,
        }
    )
    with pytest.raises(OffGridCandleError):
        _run(_patch_first(entries, candles[:5] + [crooked] + candles[6:]))


@pytest.mark.parametrize(
    "update",
    [
        pytest.param({"high": Decimal("1")}, id="high-below-open"),
        pytest.param({"low": Decimal("1000")}, id="low-above-close"),
        pytest.param({"volume": Decimal("-1")}, id="negative-volume"),
        pytest.param({"quote_volume": Decimal("-1")}, id="negative-quote-volume"),
        pytest.param({"trade_count": -1}, id="negative-trade-count"),
    ],
)
def test_37_malformed_candles_are_rejected_by_accepted_validation(update):
    """Pass 2 reuses `validate_candle` unmodified, including for fields the
    canonical hash deliberately ignores (`quote_volume`, `trade_count`) --
    hash-neutral is not the same as unvalidated."""
    entries = _entries()
    _, _, candles = entries[0]
    broken = candles[0].model_copy(update=update)
    with pytest.raises(MarketDataInvalid):
        _run(_patch_first(entries, [broken] + candles[1:]))


def test_38_changed_segment_boundaries_with_the_same_count_first_and_last():
    """Same count / first / last, same *number* of segments, different
    segment boundaries."""
    key = next(k for k in CANONICAL_SERIES_KEYS if k.timeframe == "M30")
    pass1 = series([0, 1, 2, 6], timeframe="M30", symbol=key.symbol)
    pass2 = series([0, 4, 5, 6], timeframe="M30", symbol=key.symbol)
    scan1 = scan_series(
        pass1,
        symbol=key.symbol,
        timeframe="M30",
        window_start=TEST_WINDOW_START,
        window_end=TEST_WINDOW_END,
    )
    scan2 = scan_series(
        pass2,
        symbol=key.symbol,
        timeframe="M30",
        window_start=TEST_WINDOW_START,
        window_end=TEST_WINDOW_END,
    )
    assert scan1.summary.candle_count == scan2.summary.candle_count
    assert scan1.summary.first_open_time == scan2.summary.first_open_time
    assert scan1.summary.last_open_time == scan2.summary.last_open_time
    assert scan1.summary.segment_count == scan2.summary.segment_count
    assert scan1.segments != scan2.segments

    entries = _entries({key: pass1})
    index = next(i for i, (k, _, _) in enumerate(entries) if k == key)
    entries[index] = (key, scan1, pass2)
    with pytest.raises(DatasetHashStreamError):
        _run(entries)


def test_39_the_same_exact_stream_hashes_identically():
    assert _run(_entries()) == _run(_entries())
