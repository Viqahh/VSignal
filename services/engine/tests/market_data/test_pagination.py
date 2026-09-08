import httpx
import pytest

from app.market_data.binance import BinanceSpotProvider
from app.market_data.errors import MarketDataInvalid, MarketDataUnavailable

from .conftest import M15_MS, kline_series, make_client, static_handler

START = 1704067200000


def paginating_handler(all_rows, page_size, capture=None):
    def _handler(request: httpx.Request) -> httpx.Response:
        start = int(request.url.params["startTime"])
        end = int(request.url.params["endTime"])
        if capture is not None:
            capture.append((start, end))
        window = [row for row in all_rows if start <= row[0] <= end]
        return httpx.Response(200, json=window[:page_size])

    return _handler


def _provider(handler):
    return BinanceSpotProvider("http://mock.binance", client=make_client(handler))


def _fetch(provider, *, start, end):
    return provider.fetch_klines(
        symbol="BTCUSDT",
        interval="15m",
        start_ms=start,
        end_ms=end,
        interval_ms=M15_MS,
    )


def test_single_page():
    rows = kline_series(START, 5)
    calls = []
    provider = _provider(paginating_handler(rows, 1000, calls))
    out = _fetch(provider, start=START, end=START + 5 * M15_MS)
    assert len(out) == 5
    assert len(calls) == 1
    assert [r[0] for r in out] == sorted(r[0] for r in out)


def test_multiple_pages_no_duplicate_boundary_candle():
    rows = kline_series(START, 2500)
    calls = []
    provider = _provider(paginating_handler(rows, 1000, calls))
    out = _fetch(provider, start=START, end=START + 2500 * M15_MS)
    open_times = [r[0] for r in out]
    assert len(out) == 2500
    assert len(set(open_times)) == 2500  # no repeats across page boundaries
    assert open_times == sorted(open_times)
    assert len(calls) == 3  # 1000 + 1000 + 500


def test_range_completion_excludes_candles_at_or_after_end():
    rows = kline_series(START, 10)
    provider = _provider(paginating_handler(rows, 1000))
    out = _fetch(provider, start=START, end=START + 6 * M15_MS)
    assert [r[0] for r in out] == [START + i * M15_MS for i in range(6)]


def test_empty_page_terminates():
    provider = _provider(lambda request: httpx.Response(200, json=[]))
    out = _fetch(provider, start=START, end=START + 100 * M15_MS)
    assert out == []


def test_no_forward_progress_terminates_and_dedupes():
    single = kline_series(START, 1)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=single)

    calls = []

    def counting(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return handler(request)

    provider = _provider(counting)
    out = _fetch(provider, start=START, end=START + 100 * M15_MS)
    assert [r[0] for r in out] == [START]
    assert len(calls) <= 3  # stops quickly, no infinite loop


def test_repeated_full_page_stops_on_no_cursor_progress():
    # A misbehaving provider that ignores startTime and returns the same full
    # page forever. The no-progress guard must stop it after the second call.
    page = kline_series(START, BinanceSpotProvider.MAX_PAGE_SIZE)
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(200, json=page)

    provider = _provider(handler)
    out = _fetch(provider, start=START, end=START + 10_000 * M15_MS)
    assert len(out) == BinanceSpotProvider.MAX_PAGE_SIZE
    assert len(calls) == 2


def test_pagination_hard_page_cap(monkeypatch):
    monkeypatch.setattr(BinanceSpotProvider, "MAX_PAGES", 2)
    # every page is full (== MAX_PAGE_SIZE) and advances -> the cap must stop it
    size = BinanceSpotProvider.MAX_PAGE_SIZE
    rows = kline_series(START, size * 3)
    provider = _provider(paginating_handler(rows, size))
    with pytest.raises(MarketDataUnavailable, match="safety limit"):
        _fetch(provider, start=START, end=START + size * 3 * M15_MS)


def test_non_integer_open_time_in_page_rejected():
    bad = kline_series(START, 1)
    bad[0][0] = "oops"
    provider = _provider(static_handler(bad))
    with pytest.raises(MarketDataInvalid, match="open time is not an integer"):
        _fetch(provider, start=START, end=START + 5 * M15_MS)
