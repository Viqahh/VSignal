"""A10B2A streaming scanner: validation, gaps, contiguous segments."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.historical_evaluation.dataset import scan_series
from app.historical_evaluation.errors import (
    CandleNotClosedError,
    CandleOutOfWindowError,
    DatasetCandleMismatchError,
    DuplicateCandleError,
    InvalidDatasetUniverseError,
    NonUtcTimestampError,
    OffGridCandleError,
    OutOfOrderCandleError,
)
from app.market_data.errors import MarketDataInvalid

from .dataset_helpers import (
    TEST_WINDOW_END,
    TEST_WINDOW_START,
    SinglePassStream,
    candle,
    full_day,
    interval,
    series,
)


def _scan(candles, *, timeframe="H1", symbol="BTCUSDT"):
    return scan_series(
        candles,
        symbol=symbol,
        timeframe=timeframe,
        window_start=TEST_WINDOW_START,
        window_end=TEST_WINDOW_END,
    )


# --------------------------------------------------------------------------- #
# Segments and gaps
# --------------------------------------------------------------------------- #


def test_complete_series_has_one_segment_and_no_gaps():
    scan = _scan(full_day("H1"))
    assert scan.summary.candle_count == 24
    assert scan.gaps == ()
    assert scan.summary.segment_count == 1
    assert scan.segments[0].candle_count == 24
    assert scan.segments[0].segment_index == 0


def test_one_missing_candle_yields_one_gap_and_two_segments():
    candles = [c for c in full_day("H1") if c.open_time != TEST_WINDOW_START + interval("H1") * 5]
    scan = _scan(candles)
    assert len(scan.gaps) == 1
    gap = scan.gaps[0]
    assert gap.missing_bar_count == 1
    assert gap.expected_open_time == TEST_WINDOW_START + interval("H1") * 5
    assert scan.summary.segment_count == 2
    assert [s.candle_count for s in scan.segments] == [5, 18]
    assert scan.summary.candle_count == 23


def test_consecutive_missing_candles_yield_one_gap_with_exact_count():
    missing = {TEST_WINDOW_START + interval("H1") * i for i in (5, 6, 7)}
    scan = _scan([c for c in full_day("H1") if c.open_time not in missing])
    assert len(scan.gaps) == 1
    assert scan.gaps[0].missing_bar_count == 3
    assert scan.summary.segment_count == 2


def test_multiple_gaps_yield_n_plus_one_segments():
    missing = {TEST_WINDOW_START + interval("H1") * i for i in (5, 12, 18)}
    scan = _scan([c for c in full_day("H1") if c.open_time not in missing])
    assert len(scan.gaps) == 3
    assert scan.summary.segment_count == 4


def test_leading_gap_is_recorded():
    scan = _scan(series(range(3, 24), timeframe="H1"))
    leading = scan.gaps[0]
    assert leading.expected_open_time == TEST_WINDOW_START
    assert leading.missing_bar_count == 3
    # A boundary gap does not fabricate an empty segment.
    assert scan.summary.segment_count == 1


def test_trailing_gap_is_recorded():
    scan = _scan(series(range(0, 20), timeframe="H1"))
    trailing = scan.gaps[-1]
    assert trailing.expected_open_time == TEST_WINDOW_START + interval("H1") * 20
    assert trailing.missing_bar_count == 4
    assert scan.summary.segment_count == 1


def test_leading_internal_and_trailing_gaps_together():
    kept = [i for i in range(2, 21) if i != 10]
    scan = _scan(series(kept, timeframe="H1"))
    assert [g.missing_bar_count for g in scan.gaps] == [2, 1, 3]
    assert scan.summary.segment_count == 2


def test_empty_series_records_the_whole_window_as_one_gap():
    scan = _scan([])
    assert scan.summary.candle_count == 0
    assert scan.summary.first_open_time is None
    assert scan.summary.segment_count == 0
    assert scan.gaps[0].missing_bar_count == 24


def test_gap_is_never_repaired():
    candles = [c for c in full_day("H1") if c.open_time != TEST_WINDOW_START + interval("H1") * 5]
    scan = _scan(candles)
    # The observed count is unchanged: nothing was filled, interpolated or
    # forward-filled to close the hole.
    assert scan.summary.candle_count == 23
    assert sum(s.candle_count for s in scan.segments) == 23


@pytest.mark.parametrize("timeframe", ["M1", "M5", "M15", "M30", "H1", "H4", "D1"])
def test_every_accepted_timeframe_interval_scans(timeframe):
    scan = _scan(full_day(timeframe), timeframe=timeframe)
    expected = int((TEST_WINDOW_END - TEST_WINDOW_START) / interval(timeframe))
    assert scan.summary.candle_count == expected
    assert scan.gaps == ()
    assert scan.summary.segment_count == 1


# --------------------------------------------------------------------------- #
# Order is verified, never repaired
# --------------------------------------------------------------------------- #


def test_duplicate_open_time_is_rejected():
    candles = series([0, 1, 1, 2], timeframe="H1")
    with pytest.raises(DuplicateCandleError):
        _scan(candles)


def test_backwards_open_time_is_rejected():
    candles = series([0, 1, 2], timeframe="H1")
    with pytest.raises(OutOfOrderCandleError):
        _scan([candles[0], candles[2], candles[1]])


def test_off_grid_open_time_is_rejected():
    good = candle(timeframe="H1", index=0)
    off = good.model_copy(
        update={
            "open_time": good.open_time + timedelta(minutes=90),
            "close_time": good.close_time + timedelta(minutes=90),
        }
    )
    with pytest.raises(OffGridCandleError):
        _scan([good, off])


# --------------------------------------------------------------------------- #
# Streaming / bounded memory
# --------------------------------------------------------------------------- #


def test_scanner_consumes_a_single_pass_iterable_without_len_or_index():
    stream = SinglePassStream(full_day("H1"))
    scan = scan_series(
        stream,
        symbol="BTCUSDT",
        timeframe="H1",
        window_start=TEST_WINDOW_START,
        window_end=TEST_WINDOW_END,
    )
    assert scan.summary.candle_count == 24


def test_scanner_source_never_materializes_the_stream():
    """Structural guard: the scanner must never apply `len`/indexing/
    `sorted`/`list` to the *candle stream*.

    Small lists of returned gap/segment METADATA are explicitly allowed, so
    the guard targets the stream parameter by name rather than banning
    those builtins outright.
    """
    import ast
    from pathlib import Path

    source = (
        Path(__file__).resolve().parents[2] / "app" / "historical_evaluation" / "dataset.py"
    ).read_text()
    scanner = next(
        node
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.FunctionDef) and node.name == "scan_series"
    )
    stream = scanner.args.args[0].arg if scanner.args.args else "candles"
    assert stream == "candles"

    materializers = {"len", "sorted", "list", "tuple", "reversed", "set"}
    for node in ast.walk(scanner):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in materializers:
                for arg in node.args:
                    assert not (isinstance(arg, ast.Name) and arg.id == stream), (
                        f"{node.func.id}({stream}) materializes the candle stream"
                    )
        if isinstance(node, ast.Subscript):
            assert not (isinstance(node.value, ast.Name) and node.value.id == stream), (
                f"{stream}[...] indexes the candle stream"
            )


# --------------------------------------------------------------------------- #
# Metadata / UTC / window boundary
# --------------------------------------------------------------------------- #


def test_wrong_symbol_is_rejected():
    with pytest.raises(DatasetCandleMismatchError):
        _scan([candle(timeframe="H1", index=0, symbol="ETHUSDT")], symbol="BTCUSDT")


def test_wrong_timeframe_is_rejected():
    with pytest.raises(DatasetCandleMismatchError):
        _scan([candle(timeframe="M5", index=0)], timeframe="H1")


def test_wrong_provider_or_market_is_rejected():
    base = candle(timeframe="H1", index=0)
    with pytest.raises(DatasetCandleMismatchError):
        _scan([base.model_copy(update={"provider": "KRAKEN"})])


def test_non_closed_candle_is_rejected():
    with pytest.raises(CandleNotClosedError):
        _scan([candle(timeframe="H1", index=0, is_closed=False)])


def test_candle_before_window_start_is_rejected():
    early = candle(timeframe="H1", index=0, window_start=TEST_WINDOW_START - interval("H1"))
    with pytest.raises(CandleOutOfWindowError):
        _scan([early])


def test_candle_at_or_after_window_end_is_rejected():
    with pytest.raises(CandleOutOfWindowError):
        _scan([candle(timeframe="H1", index=24)])


def test_candle_close_time_crossing_window_end_is_rejected():
    last = candle(timeframe="H1", index=23)
    overrun = last.model_copy(update={"close_time": TEST_WINDOW_END + timedelta(milliseconds=1)})
    with pytest.raises(CandleOutOfWindowError):
        _scan([overrun])


@pytest.mark.parametrize("field", ["open_time", "close_time", "fetched_at"])
def test_naive_timestamps_are_rejected(field):
    base = candle(timeframe="H1", index=0)
    naive = base.model_copy(update={field: getattr(base, field).replace(tzinfo=None)})
    with pytest.raises(NonUtcTimestampError):
        _scan([naive])


@pytest.mark.parametrize("field", ["open_time", "close_time", "fetched_at"])
def test_non_utc_timestamps_are_rejected(field):
    base = candle(timeframe="H1", index=0)
    shifted = base.model_copy(
        update={field: getattr(base, field).astimezone(timezone(timedelta(hours=7)))}
    )
    with pytest.raises(NonUtcTimestampError):
        _scan([shifted])


def test_unsupported_symbol_or_timeframe_is_rejected():
    with pytest.raises(InvalidDatasetUniverseError):
        _scan(full_day("H1"), symbol="DOGEUSDT")
    with pytest.raises(InvalidDatasetUniverseError):
        _scan(full_day("H1"), timeframe="H8")


def test_window_not_aligned_to_the_interval_is_rejected():
    with pytest.raises(InvalidDatasetUniverseError):
        scan_series(
            [],
            symbol="BTCUSDT",
            timeframe="H1",
            window_start=TEST_WINDOW_START,
            window_end=TEST_WINDOW_START + timedelta(minutes=90),
        )


# --------------------------------------------------------------------------- #
# Accepted market-data validation is reused, not re-implemented
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "update",
    [
        {"high": Decimal("95")},  # high below open/close
        {"low": Decimal("120")},  # low above open/close
        {"volume": Decimal("-1")},  # negative volume
        {"quote_volume": Decimal("-1")},  # negative quote volume
        {"trade_count": -1},  # negative trade count
    ],
)
def test_malformed_candles_are_rejected_by_accepted_validation(update):
    base = candle(timeframe="H1", index=0)
    with pytest.raises(MarketDataInvalid):
        _scan([base.model_copy(update=update)])


def test_open_time_not_before_close_time_is_rejected():
    base = candle(timeframe="H1", index=1)
    bad = base.model_copy(update={"close_time": base.open_time})
    with pytest.raises(MarketDataInvalid):
        _scan([bad])


def test_dataset_core_reuses_accepted_validators_by_import():
    """The OHLC integrity rules must not be forked into A10."""
    import ast
    from pathlib import Path

    source = (
        Path(__file__).resolve().parents[2] / "app" / "historical_evaluation" / "dataset.py"
    ).read_text()
    imported = {
        alias.name
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.ImportFrom) and node.module == "app.market_data.validation"
        for alias in node.names
    }
    assert {"validate_candle", "validate_sequence"} <= imported


def test_sequence_validation_is_never_applied_across_a_gap():
    """A gap closes the segment; the accepted sequence validator (which
    rejects gaps) is only ever applied within a contiguous run."""
    candles = [c for c in full_day("H1") if c.open_time != TEST_WINDOW_START + interval("H1") * 5]
    scan = _scan(candles)  # would raise MarketDataInvalid if bridged
    assert len(scan.gaps) == 1
    assert scan.summary.segment_count == 2


def test_utc_variants_are_equivalent_and_not_normalized():
    """A +00:00 tzinfo that is not the UTC singleton is still valid UTC."""
    base = candle(timeframe="H1", index=0)
    equivalent = base.model_copy(
        update={
            "open_time": base.open_time.replace(tzinfo=timezone(timedelta(0))),
        }
    )
    scan = _scan([equivalent])
    assert scan.summary.candle_count == 1
    assert scan.summary.first_open_time == datetime(2022, 1, 1, tzinfo=UTC)
