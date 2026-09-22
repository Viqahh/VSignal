"""A10B2A canonical dataset hash: determinism, field coverage, stream
integrity."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal, localcontext

import pytest

from app.historical_evaluation.dataset import (
    CANONICAL_SERIES_KEYS,
    DATASET_PROVIDER_IDENTITY,
    HistoricalDatasetHasher,
    canonical_timestamp,
    scan_series,
)
from app.historical_evaluation.errors import (
    CandleOutOfWindowError,
    DatasetCandleMismatchError,
    DatasetHashStreamError,
    IncompleteDatasetError,
    InvalidDatasetUniverseError,
    NonUtcTimestampError,
    OutOfOrderCandleError,
)

from .dataset_helpers import TEST_WINDOW_END, TEST_WINDOW_START, candle, full_day


def _series_candles(key):
    return full_day(key.timeframe, symbol=key.symbol)


def _entries(overrides=None):
    """`(key, pass-1 scan, pass-2 candles)` for all 28 accepted series."""
    overrides = overrides or {}
    out = []
    for key in CANONICAL_SERIES_KEYS:
        candles = overrides.get(key, _series_candles(key))
        scan = scan_series(
            candles,
            symbol=key.symbol,
            timeframe=key.timeframe,
            window_start=TEST_WINDOW_START,
            window_end=TEST_WINDOW_END,
        )
        out.append((key, scan, candles))
    return out


def _hash(entries=None, *, provider=DATASET_PROVIDER_IDENTITY, window=None, order=None):
    entries = entries if entries is not None else _entries()
    window_start, window_end = window or (TEST_WINDOW_START, TEST_WINDOW_END)
    hasher = HistoricalDatasetHasher(
        provider_identity=provider,
        window_start=window_start,
        window_end=window_end,
        series_scans=[s for _, s, _ in entries],
    )
    sequence = order if order is not None else entries
    for _, scan, candles in sequence:
        hasher.begin_series(scan)
        for c in candles:
            hasher.add_candle(c)
        hasher.end_series()
    return hasher.finalize()


# --------------------------------------------------------------------------- #
# Canonical timestamp
# --------------------------------------------------------------------------- #


def test_canonical_timestamp_format():
    assert canonical_timestamp(datetime(2022, 1, 1, tzinfo=UTC)) == "2022-01-01T00:00:00.000000Z"
    assert (
        canonical_timestamp(datetime(2024, 12, 31, 23, 59, 59, 999000, tzinfo=UTC))
        == "2024-12-31T23:59:59.999000Z"
    )


def test_canonical_timestamp_is_identical_for_equivalent_utc():
    a = datetime(2022, 1, 1, tzinfo=UTC)
    b = datetime(2022, 1, 1, tzinfo=timezone(timedelta(0)))
    assert canonical_timestamp(a) == canonical_timestamp(b)


def test_canonical_timestamp_rejects_naive_and_non_utc():
    with pytest.raises(NonUtcTimestampError):
        canonical_timestamp(datetime(2022, 1, 1))
    with pytest.raises(NonUtcTimestampError):
        canonical_timestamp(datetime(2022, 1, 1, tzinfo=timezone(timedelta(hours=7))))


# --------------------------------------------------------------------------- #
# Determinism
# --------------------------------------------------------------------------- #


def test_same_content_same_hash():
    assert _hash() == _hash()


def test_hash_is_lowercase_64_hex():
    digest = _hash()
    assert len(digest) == 64
    assert digest == digest.lower()
    assert all(c in "0123456789abcdef" for c in digest)


def test_summary_insertion_order_does_not_change_the_hash():
    entries = _entries()
    shuffled = list(reversed(entries))
    hasher = HistoricalDatasetHasher(
        provider_identity=DATASET_PROVIDER_IDENTITY,
        window_start=TEST_WINDOW_START,
        window_end=TEST_WINDOW_END,
        series_scans=[s for _, s, _ in shuffled],
    )
    # Supply in canonical order; the constructor must canonicalize.
    for _, scan, candles in entries:
        hasher.begin_series(scan)
        for c in candles:
            hasher.add_candle(c)
        hasher.end_series()
    assert hasher.finalize() == _hash(entries)


def test_decimal_context_precision_does_not_change_the_hash():
    baseline = _hash()
    with localcontext() as ctx:
        ctx.prec = 5
        assert _hash() == baseline
    with localcontext() as ctx:
        ctx.prec = 60
        assert _hash() == baseline


def test_trailing_zero_decimal_variants_hash_identically():
    def variant(value):
        entries = _entries()
        key, scan, candles = entries[0]
        patched = [candles[0].model_copy(update={"volume": value})] + candles[1:]
        entries[0] = (key, scan, patched)
        return _hash(entries)

    assert variant(Decimal("1.0")) == variant(Decimal("1.00"))
    assert variant(Decimal("1")) == variant(Decimal("1.000"))


def test_signed_zero_decimal_variants_hash_identically():
    def variant(value):
        entries = _entries()
        key, scan, candles = entries[0]
        patched = [candles[0].model_copy(update={"volume": value})] + candles[1:]
        entries[0] = (key, scan, patched)
        return _hash(entries)

    assert variant(Decimal("0")) == variant(Decimal("-0"))
    assert variant(Decimal("0.00")) == variant(Decimal("0"))


@pytest.mark.parametrize(
    "field,value", [("fetched_at", None), ("quote_volume", Decimal("999")), ("trade_count", 4242)]
)
def test_fields_outside_the_accepted_hash_formula_do_not_change_the_hash(field, value):
    """Accepted §6.4 hashes only open_time/open/high/low/close/volume."""
    baseline = _hash()
    entries = _entries()
    key, scan, candles = entries[0]
    replacement = candles[0].close_time if field == "fetched_at" else value
    patched = [candles[0].model_copy(update={field: replacement})] + candles[1:]
    entries[0] = (key, scan, patched)
    assert _hash(entries) == baseline


@pytest.mark.parametrize("field", ["open", "high", "low", "close", "volume"])
def test_hashed_price_fields_change_the_hash(field):
    baseline = _hash()
    entries = _entries()
    key, scan, candles = entries[0]
    current = getattr(candles[0], field)
    patched = [candles[0].model_copy(update={field: current + Decimal("1")})] + candles[1:]
    entries[0] = (key, scan, patched)
    assert _hash(entries) != baseline


def test_changing_a_candle_open_time_is_rejected_or_changes_the_hash():
    entries = _entries()
    key, scan, candles = entries[0]
    shifted = candles[0].model_copy(
        update={"open_time": candles[0].open_time + timedelta(days=400)}
    )
    entries[0] = (key, scan, [shifted] + candles[1:])
    with pytest.raises(CandleOutOfWindowError):
        _hash(entries)


def test_changing_the_provider_identity_is_rejected():
    with pytest.raises(InvalidDatasetUniverseError):
        _hash(provider="SOME_OTHER_PROVIDER")


def test_changing_the_window_changes_the_hash():
    """The window is part of the hashed header, so the same candles under a
    different declared window hash differently."""
    baseline = _hash()
    wider_start = TEST_WINDOW_START - timedelta(days=1)
    entries = [
        (
            key,
            scan_series(
                candles,
                symbol=key.symbol,
                timeframe=key.timeframe,
                window_start=wider_start,
                window_end=TEST_WINDOW_END,
            ),
            candles,
        )
        for key, _scan, candles in _entries()
    ]
    other = HistoricalDatasetHasher(
        provider_identity=DATASET_PROVIDER_IDENTITY,
        window_start=wider_start,
        window_end=TEST_WINDOW_END,
        series_scans=[s for _, s, _ in entries],
    )
    for _, scan, candles in entries:
        other.begin_series(scan)
        for c in candles:
            other.add_candle(c)
        other.end_series()
    assert other.finalize() != baseline


# --------------------------------------------------------------------------- #
# Stream integrity
# --------------------------------------------------------------------------- #


def test_missing_series_in_constructor_is_rejected():
    entries = _entries()[:-1]
    with pytest.raises(IncompleteDatasetError):
        HistoricalDatasetHasher(
            provider_identity=DATASET_PROVIDER_IDENTITY,
            window_start=TEST_WINDOW_START,
            window_end=TEST_WINDOW_END,
            series_scans=[s for _, s, _ in entries],
        )


def test_duplicate_series_in_constructor_is_rejected():
    entries = _entries()
    with pytest.raises(DatasetHashStreamError):
        HistoricalDatasetHasher(
            provider_identity=DATASET_PROVIDER_IDENTITY,
            window_start=TEST_WINDOW_START,
            window_end=TEST_WINDOW_END,
            series_scans=[entries[0][1]] * len(entries),
        )


def test_series_supplied_out_of_canonical_order_is_rejected():
    entries = _entries()
    with pytest.raises(DatasetHashStreamError):
        _hash(entries, order=list(reversed(entries)))


def test_too_few_candles_in_a_series_is_rejected():
    entries = _entries()
    key, scan, candles = entries[0]
    entries[0] = (key, scan, candles[:-1])
    with pytest.raises(DatasetHashStreamError):
        _hash(entries)


def test_too_many_candles_in_a_series_is_rejected():
    entries = _entries()
    key, scan, candles = entries[0]
    entries[0] = (key, scan, candles + [candles[-1]])
    with pytest.raises(DatasetHashStreamError):
        _hash(entries)


def test_reordered_candles_in_a_series_are_rejected():
    entries = _entries()
    key, scan, candles = entries[0]
    entries[0] = (key, scan, [candles[1], candles[0]] + candles[2:])
    with pytest.raises(OutOfOrderCandleError):
        _hash(entries)


def test_candle_from_the_wrong_series_is_rejected():
    entries = _entries()
    key, scan, candles = entries[0]
    foreign = candle(timeframe=key.timeframe, index=0, symbol="SOLUSDT")
    entries[0] = (key, scan, [foreign] + candles[1:])
    with pytest.raises(DatasetCandleMismatchError):
        _hash(entries)


def test_finalize_before_all_series_are_supplied_is_rejected():
    entries = _entries()
    hasher = HistoricalDatasetHasher(
        provider_identity=DATASET_PROVIDER_IDENTITY,
        window_start=TEST_WINDOW_START,
        window_end=TEST_WINDOW_END,
        series_scans=[s for _, s, _ in entries],
    )
    _, scan, candles = entries[0]
    hasher.begin_series(scan)
    for c in candles:
        hasher.add_candle(c)
    hasher.end_series()
    with pytest.raises(DatasetHashStreamError):
        hasher.finalize()


def test_finalize_with_an_open_series_is_rejected():
    entries = _entries()
    hasher = HistoricalDatasetHasher(
        provider_identity=DATASET_PROVIDER_IDENTITY,
        window_start=TEST_WINDOW_START,
        window_end=TEST_WINDOW_END,
        series_scans=[s for _, s, _ in entries],
    )
    hasher.begin_series(entries[0][1])
    with pytest.raises(DatasetHashStreamError):
        hasher.finalize()


def test_adding_after_finalize_is_rejected():
    entries = _entries()
    hasher = HistoricalDatasetHasher(
        provider_identity=DATASET_PROVIDER_IDENTITY,
        window_start=TEST_WINDOW_START,
        window_end=TEST_WINDOW_END,
        series_scans=[s for _, s, _ in entries],
    )
    for _, scan, candles in entries:
        hasher.begin_series(scan)
        for c in candles:
            hasher.add_candle(c)
        hasher.end_series()
    hasher.finalize()
    with pytest.raises(DatasetHashStreamError):
        hasher.add_candle(entries[0][2][0])


def test_hasher_holds_no_candle_collection():
    """Bounded memory: the hasher's state must not accumulate candles."""
    entries = _entries()
    hasher = HistoricalDatasetHasher(
        provider_identity=DATASET_PROVIDER_IDENTITY,
        window_start=TEST_WINDOW_START,
        window_end=TEST_WINDOW_END,
        series_scans=[s for _, s, _ in entries],
    )
    for _, scan, candles in entries:
        hasher.begin_series(scan)
        for c in candles:
            hasher.add_candle(c)
        hasher.end_series()
    for name, value in vars(hasher).items():
        if isinstance(value, (list, tuple, set, dict)):
            assert not any(isinstance(item, type(entries[0][2][0])) for item in value), (
                f"{name} retains Candle objects"
            )


def test_pass1_scan_boundaries_must_match_the_pass2_stream():
    """A scan describing a different slice of the series is rejected."""
    entries = _entries()
    key, _scan, candles = entries[0]
    lying = scan_series(
        candles[1:],
        symbol=key.symbol,
        timeframe=key.timeframe,
        window_start=TEST_WINDOW_START,
        window_end=TEST_WINDOW_END,
    )
    entries[0] = (key, lying, candles)
    with pytest.raises(DatasetHashStreamError):
        _hash(entries)
