"""Deterministic chunked acquisition (§8, §35). No live HTTP."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.market_data.service import MarketDataService
from app.market_data.symbols import TIMEFRAME_SECONDS
from research.phase8 import acquire as acq
from research.phase8.protocol import (
    MAX_CANDLES_PER_CALL,
    OFFICIAL_END,
    OFFICIAL_START,
    REFERENCE_TIME,
)

from .conftest import FakeProvider, synth_kline_rows

WIN_START = datetime(2024, 1, 1, tzinfo=UTC)
WIN_END = datetime(2024, 3, 1, tzinfo=UTC)  # 60 days


def _service(rows_by_key):
    return MarketDataService(FakeProvider(rows_by_key)), None


# --------------------------------------------------------------------------- #
# chunk_ranges — pure
# --------------------------------------------------------------------------- #

def test_chunk_ranges_cover_window_exactly_without_overlap_or_gap():
    ranges = acq.chunk_ranges(
        OFFICIAL_START, OFFICIAL_END, interval_seconds=900, max_candles=MAX_CANDLES_PER_CALL
    )
    assert ranges[0][0] == OFFICIAL_START
    assert ranges[-1][1] == OFFICIAL_END
    for (a_start, a_end), (b_start, _b_end) in zip(ranges, ranges[1:], strict=False):
        assert a_end == b_start  # contiguous, no overlap, no gap
        assert a_start < a_end
    span = timedelta(seconds=900 * MAX_CANDLES_PER_CALL)
    for a_start, a_end in ranges:
        assert a_end - a_start <= span


def test_chunk_ranges_is_deterministic():
    args = (OFFICIAL_START, OFFICIAL_END)
    kw = {"interval_seconds": 3600, "max_candles": MAX_CANDLES_PER_CALL}
    assert acq.chunk_ranges(*args, **kw) == acq.chunk_ranges(*args, **kw)


def test_chunk_ranges_rejects_bad_window():
    with pytest.raises(acq.AcquisitionError):
        acq.chunk_ranges(OFFICIAL_END, OFFICIAL_START, interval_seconds=3600, max_candles=10)


# --------------------------------------------------------------------------- #
# acquire_series against the fake provider
# --------------------------------------------------------------------------- #

def _rows(symbol, timeframe, start=WIN_START, end=WIN_END, **kw):
    return {(symbol, timeframe): synth_kline_rows(
        symbol=symbol, timeframe=timeframe, start=start, end=end, **kw
    )}


def _expected(timeframe, start=WIN_START, end=WIN_END):
    return int((end - start).total_seconds()) // TIMEFRAME_SECONDS[timeframe]


def test_acquire_series_validates_and_uses_fixed_reference_time():
    service, _ = _service(_rows("BTCUSDT", "M15"))
    n = _expected("M15")
    candles = acq.acquire_series(
        service, symbol="BTCUSDT", timeframe="M15",
        start=WIN_START, end=WIN_END, reference_time=REFERENCE_TIME, expected_count=n,
    )
    assert len(candles) == n
    assert candles[0].open_time == WIN_START
    assert candles[-1].open_time < WIN_END
    assert all(c.fetched_at == REFERENCE_TIME for c in candles)  # deterministic, no wall clock
    assert all(c.is_closed for c in candles)


def test_acquire_series_spans_multiple_chunks_without_overlap_or_gap():
    # M15 over 60 days = 5760 candles across >1 deterministic chunk when max is tiny
    service, _ = _service(_rows("BTCUSDT", "M15"))
    n = _expected("M15")
    monkey_max = 2000
    original = acq.MAX_CANDLES_PER_CALL
    try:
        acq.MAX_CANDLES_PER_CALL = monkey_max
        candles = acq.acquire_series(
            service, symbol="BTCUSDT", timeframe="M15",
            start=WIN_START, end=WIN_END, expected_count=n,
        )
    finally:
        acq.MAX_CANDLES_PER_CALL = original
    assert len(candles) == n
    opens = [c.open_time for c in candles]
    assert opens == sorted(opens)
    assert len(set(opens)) == len(opens)  # no duplicates across chunk seams


def test_exact_count_mismatch_fails():
    service, _ = _service(_rows("BTCUSDT", "H4"))
    n = _expected("H4")
    with pytest.raises(acq.AcquisitionError, match="expected exactly"):
        acq.acquire_series(
            service, symbol="BTCUSDT", timeframe="H4",
            start=WIN_START, end=WIN_END, expected_count=n + 1,
        )


def test_gap_in_source_data_fails():
    rows = _rows("BTCUSDT", "H1")
    rows[("BTCUSDT", "H1")].pop(50)  # drop one candle -> a gap
    service, _ = _service(rows)
    n = _expected("H1")
    with pytest.raises(acq.AcquisitionError):
        acq.acquire_series(
            service, symbol="BTCUSDT", timeframe="H1",
            start=WIN_START, end=WIN_END, expected_count=n,
        )


def test_malformed_row_fails():
    rows = _rows("BTCUSDT", "H4")
    rows[("BTCUSDT", "H4")][3][1] = "not-a-number"
    service, _ = _service(rows)
    n = _expected("H4")
    with pytest.raises(acq.AcquisitionError):
        acq.acquire_series(
            service, symbol="BTCUSDT", timeframe="H4",
            start=WIN_START, end=WIN_END, expected_count=n,
        )


def test_provider_error_is_wrapped(monkeypatch):
    from app.market_data.errors import ProviderRateLimited

    class Boom:
        def fetch_klines(self, **_kw):
            raise ProviderRateLimited("Binance rate limited (HTTP 429)")

    service = MarketDataService(Boom())
    with pytest.raises(acq.AcquisitionError):
        acq.acquire_series(
            service, symbol="BTCUSDT", timeframe="H4",
            start=WIN_START, end=WIN_END, expected_count=10,
        )
