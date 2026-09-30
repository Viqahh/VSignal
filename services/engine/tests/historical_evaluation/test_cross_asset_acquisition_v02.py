from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from app.cross_asset.domain import AssetClass
from app.cross_asset.errors import CrossAssetDataInvalid
from app.cross_asset.providers import CrossAssetCandle, CrossAssetProviderId
from app.cross_asset.settings import CrossAssetSettings
from app.cross_asset.twelve_data import TwelveDataCrossAssetProvider
from app.historical_evaluation import cross_asset_acquisition as acquisition
from app.historical_evaluation.cross_asset_acquisition import (
    MAX_TWELVE_DATA_POINTS,
    AcquisitionWindow,
    CrossAssetHistoricalTransport,
    _dataset_bars,
    acquire_cross_asset_component,
    acquire_cross_asset_series,
    iter_acquisition_windows,
)
from app.historical_evaluation.cross_asset_dataset import (
    CrossAssetSeriesKey,
    iter_cross_asset_series,
    read_cross_asset_state,
    series_paths,
    verify_cross_asset_series,
)
from app.historical_evaluation.dataset import FROZEN_WINDOW_END, FROZEN_WINDOW_START
from app.historical_evaluation.errors import HistoricalAcquisitionError


def _settings() -> CrossAssetSettings:
    return CrossAssetSettings(
        _env_file=None,
        TWELVE_DATA_API_KEY="configured-test-value",
        FMP_API_KEY="configured-test-value",
    )


def _m1_payload(*rows: dict[str, str]) -> dict[str, object]:
    return {
        "meta": {
            "symbol": "EUR/USD",
            "interval": "1min",
            "exchange_timezone": "Australia/Sydney",
        },
        "values": list(rows),
    }


def _row(timestamp: str, **prices: str) -> dict[str, str]:
    return {
        "datetime": timestamp,
        "open": "1.10",
        "high": "1.20",
        "low": "1.00",
        "close": "1.15",
        **prices,
    }


def _transport_for_payload(payload: object) -> CrossAssetHistoricalTransport:
    client = httpx.Client(
        transport=httpx.MockTransport(lambda _request: httpx.Response(200, json=payload)),
        base_url="https://example.test",
    )
    return CrossAssetHistoricalTransport(_settings(), twelve_client=client)


def test_windows_are_bounded_deterministic_and_continue_on_exact_boundary() -> None:
    key = CrossAssetSeriesKey("EURUSD", "M1")
    windows = iter_acquisition_windows(key)
    first = next(windows)
    second = next(windows)
    assert first.start == FROZEN_WINDOW_START
    assert first.end - first.start == (MAX_TWELVE_DATA_POINTS - 1) * timedelta(minutes=1)
    assert second.start == first.end
    assert second.end > second.start


def test_component_schedules_only_31_eligible_cells_without_h4_aggregation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scheduled: list[CrossAssetSeriesKey] = []
    monkeypatch.setattr(acquisition, "init_cross_asset_snapshot", lambda _root: None)
    monkeypatch.setattr(
        acquisition,
        "acquire_cross_asset_series",
        lambda _transport, _root, key, *, before_request: scheduled.append(key),
    )

    acquire_cross_asset_component(object(), tmp_path)  # type: ignore[arg-type]

    assert len(scheduled) == 31
    assert all(key.timeframe != "H4" for key in scheduled)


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
    ("bad_prices", "reason"),
    [
        ({"close": "1.21"}, "CLOSE_OUTSIDE_RANGE"),
        ({"close": "0.99"}, "CLOSE_OUTSIDE_RANGE"),
        ({"open": "1.21"}, "OPEN_OUTSIDE_RANGE"),
        ({"high": "0.90"}, "HIGH_BELOW_LOW"),
    ],
)
def test_historical_transport_quarantines_only_relation_invalid_row(
    bad_prices: dict[str, str], reason: str, capsys: pytest.CaptureFixture[str]
) -> None:
    payload = _m1_payload(
        _row("2022-01-03 00:00:00"),
        _row("2022-01-03 00:01:00", **bad_prices),
        _row("2022-01-03 00:02:00"),
    )
    key = CrossAssetSeriesKey("EURUSD", "M1")
    window = AcquisitionWindow(
        datetime(2022, 1, 3, tzinfo=UTC),
        datetime(2022, 1, 3, 0, 2, tzinfo=UTC),
    )
    with _transport_for_payload(payload) as transport:
        rows = transport.fetch(key, window)

    assert [row.open_time for row in rows] == [  # type: ignore[union-attr]
        datetime(2022, 1, 3, tzinfo=UTC),
        datetime(2022, 1, 3, 0, 2, tzinfo=UTC),
    ]
    assert all(row.close == Decimal("1.15") for row in rows)
    diagnostic = capsys.readouterr().out
    assert "instrument=EURUSD timeframe=M1" in diagnostic
    assert "key=2022-01-03T00:01:00.000000Z" in diagnostic
    assert f"reason={reason}" in diagnostic
    assert all(value not in diagnostic for value in bad_prices.values())


def test_production_twelve_parser_still_rejects_relation_invalid_row() -> None:
    payload = _m1_payload(_row("2022-01-03 00:00:00", close="1.21"))
    parser = TwelveDataCrossAssetProvider(
        _settings(),
        client=httpx.Client(
            transport=httpx.MockTransport(lambda _request: httpx.Response(500)),
            base_url="https://example.test",
        ),
        clock=lambda: FROZEN_WINDOW_END + timedelta(days=1),
    )
    with pytest.raises(CrossAssetDataInvalid, match="row failed validation"):
        parser._parse(payload, "EURUSD", "M1", "EUR/USD")


@pytest.mark.parametrize(
    "rows",
    [
        [
            _row("2022-01-03 00:00:00", close="1.21"),
            _row("2022-01-03 00:00:00"),
        ],
        [_row("2022-01-03 00:03:00", close="1.21")],
        [_row("not-a-timestamp", close="1.21")],
        [_row("2022-01-03 00:01:00", close="NaN")],
    ],
)
def test_ambiguous_twelve_page_is_not_quarantined(rows: list[dict[str, str]]) -> None:
    key = CrossAssetSeriesKey("EURUSD", "M1")
    window = AcquisitionWindow(
        datetime(2022, 1, 3, tzinfo=UTC),
        datetime(2022, 1, 3, 0, 2, tzinfo=UTC),
    )
    with _transport_for_payload(_m1_payload(*rows)) as transport:
        with pytest.raises(HistoricalAcquisitionError, match="canonical OHLC"):
            transport.fetch(key, window)


def test_quarantined_row_is_absent_and_verifies_as_gap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = CrossAssetSeriesKey("EURUSD", "M1")
    window = AcquisitionWindow(
        datetime(2022, 1, 3, tzinfo=UTC),
        datetime(2022, 1, 3, 0, 2, tzinfo=UTC),
    )
    payload = _m1_payload(
        _row("2022-01-03 00:00:00"),
        _row("2022-01-03 00:01:00", close="1.21"),
        _row("2022-01-03 00:02:00"),
    )
    monkeypatch.setattr(acquisition, "iter_acquisition_windows", lambda *_a, **_k: iter((window,)))
    with _transport_for_payload(payload) as transport:
        acquire_cross_asset_series(transport, tmp_path, key)

    bars = list(iter_cross_asset_series(tmp_path, key))
    state = read_cross_asset_state(series_paths(tmp_path, key), key)
    summary = verify_cross_asset_series(tmp_path, key)
    assert [bar.key for bar in bars] == [window.start, window.end]
    assert state is not None and state.committed_candle_count == 2
    assert state.request_count == 1
    assert summary.candle_count == 2
    assert any(
        gap.first_key <= "2022-01-03T00:01:00.000000Z" <= gap.last_key
        for gap in summary.gaps
    )
    assert summary.series_hash


def test_ambiguous_page_advances_no_checkpoint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = CrossAssetSeriesKey("EURUSD", "M1")
    window = AcquisitionWindow(
        datetime(2022, 1, 3, tzinfo=UTC),
        datetime(2022, 1, 3, 0, 2, tzinfo=UTC),
    )
    payload = _m1_payload(
        _row("2022-01-03 00:01:00", close="1.21"),
        _row("2022-01-03 00:01:00"),
    )
    monkeypatch.setattr(acquisition, "iter_acquisition_windows", lambda *_a, **_k: iter((window,)))
    with _transport_for_payload(payload) as transport:
        with pytest.raises(HistoricalAcquisitionError):
            acquire_cross_asset_series(transport, tmp_path, key)
    state = read_cross_asset_state(series_paths(tmp_path, key), key)
    assert state is not None
    assert state.committed_candle_count == 0
    assert state.request_count == 0
    assert state.committed_byte_offset == 0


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
                    "interval": "1h",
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
        key = CrossAssetSeriesKey(instrument, "H1")
        window = next(iter_acquisition_windows(key))
        assert len(transport.fetch(key, window)) == 1


def test_transport_rejects_wrong_exchange_timezone() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "meta": {
                    "symbol": "XAU/USD",
                    "interval": "1h",
                    "exchange_timezone": "UTC",
                },
                "values": [],
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="https://example.test")
    with CrossAssetHistoricalTransport(_settings(), twelve_client=client) as transport:
        key = CrossAssetSeriesKey("XAUUSD", "H1")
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
                    "interval": "1h",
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
                        "2022-01-03 19:30:00",
                        "2022-01-03 20:00:00",
                    )
                ],
            },
        )

    settings = CrossAssetSettings(
        _env_file=None,
        TWELVE_DATA_API_KEY="API-KEY-MARKER",
        FMP_API_KEY="configured-test-value",
    )
    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="https://example.test")
    key = CrossAssetSeriesKey("AUDUSD", "H1")
    with CrossAssetHistoricalTransport(settings, twelve_client=client) as transport:
        with pytest.raises(HistoricalAcquisitionError) as raised:
            acquire_cross_asset_series(transport, tmp_path, key)

    message = str(raised.value)
    assert "instrument=AUDUSD" in message
    assert "timeframe=H1" in message
    assert "offending_utc=2022-01-03T19:30:00.000000Z" in message
    assert "exchange_timezone=Australia/Sydney" in message
    assert "offending_local=2022-01-04T06:30:00+11:00" in message
    assert "request_start=2022-01-01T00:00:00.000000Z" in message
    assert "request_end=2022-07-28T07:00:00.000000Z" in message
    assert "previous_utc=2022-01-03T19:00:00.000000Z" in message
    assert "next_utc=2022-01-03T20:00:00.000000Z" in message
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


def test_valid_intraday_row_conversion_is_unchanged() -> None:
    key = CrossAssetSeriesKey("AUDUSD", "H1")
    open_time = datetime(2022, 1, 3, 19, tzinfo=UTC)
    row = CrossAssetCandle(
        provider=CrossAssetProviderId.TWELVE_DATA,
        instrument="AUDUSD",
        asset_class=AssetClass.FOREX,
        timeframe="H1",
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


def test_auth_access_boundary_stops_at_one_request() -> None:
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(403, json={"status": "error"})

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="https://example.test")
    with CrossAssetHistoricalTransport(_settings(), twelve_client=client) as transport:
        key = CrossAssetSeriesKey("EURUSD", "H1")
        window = next(iter_acquisition_windows(key))
        with pytest.raises(HistoricalAcquisitionError, match="access boundary"):
            transport.fetch(key, window)
    assert calls == 1


def test_rate_limit_retries_same_page_after_retry_after_without_checkpoint_advance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[str, str]] = []
    sleeps: list[float] = []
    window = AcquisitionWindow(
        datetime(2022, 1, 3, tzinfo=UTC),
        datetime(2022, 1, 3, 1, tzinfo=UTC),
    )

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(
            (request.url.params["start_date"], request.url.params["end_date"])
        )
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "2"})
        return httpx.Response(
            200,
            json={
                "meta": {
                    "symbol": "EUR/USD",
                    "interval": "1h",
                    "exchange_timezone": "Australia/Sydney",
                },
                "values": [_row("2022-01-03 00:00:00")],
            },
        )

    monkeypatch.setattr(acquisition, "iter_acquisition_windows", lambda *_a, **_k: iter((window,)))
    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="https://example.test")
    key = CrossAssetSeriesKey("EURUSD", "H1")
    with CrossAssetHistoricalTransport(_settings(), twelve_client=client) as transport:
        acquire_cross_asset_series(transport, tmp_path, key, sleeper=sleeps.append)

    state = read_cross_asset_state(series_paths(tmp_path, key), key)
    assert calls[0] == calls[1]
    assert sleeps == [2.0]
    assert state is not None
    assert state.request_count == 1
    assert state.committed_candle_count == 1


def test_transport_timeout_uses_bounded_backoff_and_preserves_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = 0
    sleeps: list[float] = []
    window = AcquisitionWindow(
        datetime(2022, 1, 3, tzinfo=UTC),
        datetime(2022, 1, 3, 1, tzinfo=UTC),
    )

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise httpx.ReadTimeout("transient")
        return httpx.Response(
            200,
            json={
                "meta": {
                    "symbol": "EUR/USD",
                    "interval": "1h",
                    "exchange_timezone": "Australia/Sydney",
                },
                "values": [_row("2022-01-03 00:00:00")],
            },
        )

    monkeypatch.setattr(acquisition, "iter_acquisition_windows", lambda *_a, **_k: iter((window,)))
    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="https://example.test")
    key = CrossAssetSeriesKey("EURUSD", "H1")
    with CrossAssetHistoricalTransport(_settings(), twelve_client=client) as transport:
        acquire_cross_asset_series(transport, tmp_path, key, sleeper=sleeps.append)

    state = read_cross_asset_state(series_paths(tmp_path, key), key)
    assert calls == 2
    assert sleeps == [5.0]
    assert state is not None and state.request_count == 1


def test_long_retry_after_stops_without_sleep_or_checkpoint_advance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sleeps: list[float] = []
    window = AcquisitionWindow(
        datetime(2022, 1, 3, tzinfo=UTC),
        datetime(2022, 1, 3, 1, tzinfo=UTC),
    )
    monkeypatch.setattr(acquisition, "iter_acquisition_windows", lambda *_a, **_k: iter((window,)))
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda _request: httpx.Response(429, headers={"Retry-After": "3600"})
        ),
        base_url="https://example.test",
    )
    key = CrossAssetSeriesKey("EURUSD", "H1")
    with CrossAssetHistoricalTransport(_settings(), twelve_client=client) as transport:
        with pytest.raises(HistoricalAcquisitionError, match="cooldown exceeds"):
            acquire_cross_asset_series(transport, tmp_path, key, sleeper=sleeps.append)

    state = read_cross_asset_state(series_paths(tmp_path, key), key)
    assert sleeps == []
    assert state is not None
    assert state.request_count == 0
    assert state.committed_candle_count == 0


def test_rate_limit_retry_exhaustion_is_bounded_and_keeps_checkpoint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = 0
    sleeps: list[float] = []
    window = AcquisitionWindow(
        datetime(2022, 1, 3, tzinfo=UTC),
        datetime(2022, 1, 3, 1, tzinfo=UTC),
    )

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(429)

    monkeypatch.setattr(acquisition, "iter_acquisition_windows", lambda *_a, **_k: iter((window,)))
    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="https://example.test")
    key = CrossAssetSeriesKey("EURUSD", "H1")
    with CrossAssetHistoricalTransport(_settings(), twelve_client=client) as transport:
        with pytest.raises(HistoricalAcquisitionError, match="persisted after 4 attempts"):
            acquire_cross_asset_series(transport, tmp_path, key, sleeper=sleeps.append)

    state = read_cross_asset_state(series_paths(tmp_path, key), key)
    assert calls == 4
    assert sleeps == [60.0, 120.0, 240.0]
    assert state is not None
    assert state.request_count == 0
    assert state.committed_candle_count == 0


def test_checkpoint_resume_starts_at_saved_window_without_crypto_or_massive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = CrossAssetSeriesKey("EURUSD", "H1")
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
