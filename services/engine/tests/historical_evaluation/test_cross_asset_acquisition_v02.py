from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from app.cross_asset.providers import CrossAssetProviderId
from app.cross_asset.settings import CrossAssetSettings
from app.historical_evaluation.cross_asset_acquisition import (
    MAX_TWELVE_DATA_POINTS,
    CrossAssetHistoricalTransport,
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
