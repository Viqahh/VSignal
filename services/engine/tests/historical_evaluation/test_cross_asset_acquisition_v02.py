from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from app.cross_asset.domain import AssetClass
from app.cross_asset.providers import CrossAssetCandle, CrossAssetProviderId
from app.cross_asset.settings import CrossAssetSettings
from app.historical_evaluation import cross_asset_dataset as dataset
from app.historical_evaluation.cross_asset_acquisition import (
    MAX_TWELVE_DATA_POINTS,
    AcquisitionWindow,
    CrossAssetHistoricalTransport,
    _dataset_bars,
    acquire_cross_asset_series,
    iter_acquisition_windows,
)
from app.historical_evaluation.cross_asset_dataset import (
    CrossAssetSeriesKey,
    read_cross_asset_state,
    series_paths,
)
from app.historical_evaluation.dataset import FROZEN_WINDOW_END, FROZEN_WINDOW_START
from app.historical_evaluation.errors import HistoricalAcquisitionError


def _settings() -> CrossAssetSettings:
    return CrossAssetSettings(
        TWELVE_DATA_API_KEY="configured-test-value",
        FMP_API_KEY="configured-test-value",
    )


def test_windows_are_bounded_deterministic_and_continue_on_exact_boundary() -> None:
    key = CrossAssetSeriesKey("EURUSD", "M1")
    windows = iter_acquisition_windows(key)
    first = next(windows)
    second = next(windows)
    assert first.start == FROZEN_WINDOW_START
    assert first.end - first.start == (MAX_TWELVE_DATA_POINTS - 1) * timedelta(minutes=1)
    assert second.start == first.end
    assert second.end > second.start


def test_h4_request_bounds_are_distinct_from_provider_grid_and_cover_final_candle() -> None:
    key = CrossAssetSeriesKey("AUDUSD", "H4")
    windows = list(iter_acquisition_windows(key))
    assert windows[0].start == FROZEN_WINDOW_START
    assert windows[-1].end == FROZEN_WINDOW_END - timedelta(seconds=1)
    pairs = zip(windows, windows[1:], strict=False)
    assert all(left.end == right.start for left, right in pairs)
    pairs = zip(windows, windows[1:], strict=False)
    assert all(left.start < right.start for left, right in pairs)
    assert datetime(2024, 12, 31, 23, tzinfo=UTC) <= windows[-1].end

    resumed = next(iter_acquisition_windows(key, start=windows[0].end))
    assert resumed.start == windows[0].end
    assert resumed.end > resumed.start

    for instrument in ("AUDUSD", "XAUUSD"):
        series = CrossAssetSeriesKey(instrument, "H4")
        grid = []
        current = FROZEN_WINDOW_START
        while current < FROZEN_WINDOW_END:
            if dataset._is_intraday_grid_key(series, current):
                grid.append(current)
            current += timedelta(hours=1)
        assert all(
            any(window.start <= value <= window.end for window in windows)
            for value in grid
        )
        assert max(
            sum(window.start <= value <= window.end for value in grid)
            for window in windows
        ) <= MAX_TWELVE_DATA_POINTS


def test_fmp_uses_non_overlapping_calendar_year_windows() -> None:
    windows = list(iter_acquisition_windows(CrossAssetSeriesKey("SPX", "D1")))
    assert windows == [
        type(windows[0])(date(2022, 1, 1), date(2022, 12, 31)),
        type(windows[0])(date(2023, 1, 1), date(2023, 12, 31)),
        type(windows[0])(date(2024, 1, 1), date(2024, 12, 31)),
    ]


def test_transport_uses_exact_twelve_identity_timeframe_and_null_volume() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "meta": {"symbol": "EUR/USD", "interval": "1h"},
                "values": [{
                    "datetime": "2022-01-03 00:00:00", "open": "1.1",
                    "high": "1.2", "low": "1.0", "close": "1.15",
                }],
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="https://example.test")
    with CrossAssetHistoricalTransport(_settings(), twelve_client=client) as transport:
        key = CrossAssetSeriesKey("EURUSD", "H1")
        window = next(iter_acquisition_windows(key, start=datetime(2022, 1, 3, tzinfo=UTC)))
        rows = transport.fetch(key, window)
    assert len(seen) == 1 and len(rows) == 1
    assert rows[0].instrument == "EURUSD" and rows[0].timeframe == "H1"  # type: ignore[union-attr]
    assert rows[0].volume is None


@pytest.mark.parametrize(
    "instrument,ticker",
    [("EURUSD", "EUR/USD"), ("XAUUSD", "XAU/USD")],
)
def test_transport_accepts_independently_evidenced_exchange_timezone(
    instrument: str, ticker: str
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["timezone"] == "UTC"
        return httpx.Response(
            200,
            json={
                "meta": {
                    "symbol": ticker,
                    "interval": "4h",
                    "exchange_timezone": "Australia/Sydney",
                },
                "values": [{
                    "datetime": "2022-01-04 11:00:00", "open": "1.1",
                    "high": "1.2", "low": "1.0", "close": "1.15",
                }],
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="https://example.test")
    with CrossAssetHistoricalTransport(_settings(), twelve_client=client) as transport:
        key = CrossAssetSeriesKey(instrument, "H4")
        window = next(iter_acquisition_windows(key))
        assert len(transport.fetch(key, window)) == 1


def test_transport_rejects_wrong_exchange_timezone() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "meta": {
                    "symbol": "XAU/USD",
                    "interval": "4h",
                    "exchange_timezone": "UTC",
                },
                "values": [],
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="https://example.test")
    with CrossAssetHistoricalTransport(_settings(), twelve_client=client) as transport:
        key = CrossAssetSeriesKey("XAUUSD", "H4")
        with pytest.raises(HistoricalAcquisitionError, match="different exchange timezone"):
            transport.fetch(key, next(iter_acquisition_windows(key)))


def test_grid_failure_reports_only_sanitized_structural_context(tmp_path: Path) -> None:
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            200,
            json={
                "meta": {
                    "symbol": "AUD/USD",
                    "interval": "4h",
                    "exchange_timezone": "Australia/Sydney",
                },
                "raw_marker": "RAW-PAYLOAD-MARKER",
                "values": [
                    {
                        "datetime": timestamp,
                        "open": "98765.4321",
                        "high": "98766.4321",
                        "low": "98764.4321",
                        "close": "98765.9321",
                    }
                    for timestamp in (
                        "2022-01-03 19:00:00",
                        "2022-01-03 20:00:00",
                        "2022-01-03 23:00:00",
                    )
                ],
            },
        )

    settings = CrossAssetSettings(
        TWELVE_DATA_API_KEY="API-KEY-MARKER",
        FMP_API_KEY="configured-test-value",
    )
    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="https://example.test")
    key = CrossAssetSeriesKey("AUDUSD", "H4")
    with CrossAssetHistoricalTransport(settings, twelve_client=client) as transport:
        with pytest.raises(HistoricalAcquisitionError) as raised:
            acquire_cross_asset_series(transport, tmp_path, key)

    message = str(raised.value)
    assert "instrument=AUDUSD" in message
    assert "timeframe=H4" in message
    assert "offending_utc=2022-01-03T20:00:00.000000Z" in message
    assert "exchange_timezone=Australia/Sydney" in message
    assert "offending_local=2022-01-04T07:00:00+11:00" in message
    assert "request_start=2022-01-01T00:00:00.000000Z" in message
    assert "request_end=2024-04-13T04:00:00.000000Z" in message
    assert "previous_utc=2022-01-03T19:00:00.000000Z" in message
    assert "next_utc=2022-01-03T23:00:00.000000Z" in message
    for forbidden in (
        "98765.4321",
        "98766.4321",
        "98764.4321",
        "98765.9321",
        "API-KEY-MARKER",
        "RAW-PAYLOAD-MARKER",
        "values",
    ):
        assert forbidden not in message
    state = read_cross_asset_state(series_paths(tmp_path, key), key)
    assert calls == 1
    assert state is not None
    assert state.committed_candle_count == 0
    assert state.request_count == 0
    assert state.committed_byte_offset == 0


def test_valid_h4_row_conversion_is_unchanged() -> None:
    key = CrossAssetSeriesKey("AUDUSD", "H4")
    open_time = datetime(2022, 1, 3, 19, tzinfo=UTC)
    row = CrossAssetCandle(
        provider=CrossAssetProviderId.TWELVE_DATA,
        instrument="AUDUSD",
        asset_class=AssetClass.FOREX,
        timeframe="H4",
        open_time=open_time,
        open=Decimal("1.0"),
        high=Decimal("1.2"),
        low=Decimal("0.9"),
        close=Decimal("1.1"),
        volume=None,
        is_closed=True,
    )
    window = AcquisitionWindow(open_time, open_time)
    converted = _dataset_bars(key, (row,), window)
    assert len(converted) == 1
    assert converted[0].key == open_time
    assert (converted[0].open, converted[0].high) == (row.open, row.high)
    assert (converted[0].low, converted[0].close) == (row.low, row.close)


def test_no_retry_and_access_boundary_stops_at_one_request() -> None:
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(429, json={"status": "error"})

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="https://example.test")
    with CrossAssetHistoricalTransport(_settings(), twelve_client=client) as transport:
        key = CrossAssetSeriesKey("EURUSD", "H1")
        window = next(iter_acquisition_windows(key))
        with pytest.raises(HistoricalAcquisitionError, match="access boundary"):
            transport.fetch(key, window)
    assert calls == 1


def test_checkpoint_resume_starts_at_saved_window_without_crypto_or_massive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = CrossAssetSeriesKey("EURUSD", "H4")
    calls = []

    class FakeTransport:
        def fetch(self, requested_key, window):
            calls.append((requested_key.provider, window.start, window.end))
            if len(calls) == 2:
                raise KeyboardInterrupt
            return ()

    with pytest.raises(KeyboardInterrupt):
        acquire_cross_asset_series(FakeTransport(), tmp_path, key)  # type: ignore[arg-type]
    state = read_cross_asset_state(series_paths(tmp_path, key), key)
    assert state is not None and state.request_count == 1
    saved = state.next_window_start
    calls.clear()

    class FinishTransport:
        def fetch(self, requested_key, window):
            calls.append((requested_key.provider, window.start, window.end))
            return ()

    acquire_cross_asset_series(FinishTransport(), tmp_path, key)  # type: ignore[arg-type]
    assert calls and calls[0][0] is CrossAssetProviderId.TWELVE_DATA
    assert calls[0][1].strftime("%Y-%m-%dT%H:%M:%S.%fZ") == saved
    assert all(provider is not CrossAssetProviderId.MASSIVE for provider, _, _ in calls)
    assert FROZEN_WINDOW_END > FROZEN_WINDOW_START
