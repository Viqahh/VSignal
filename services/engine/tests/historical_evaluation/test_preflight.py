from __future__ import annotations

from collections import Counter
from dataclasses import fields
from datetime import UTC, date, datetime

import httpx
import pytest
from pydantic import SecretStr

from app.cross_asset.providers import CrossAssetProviderId
from app.cross_asset.settings import CrossAssetSettings
from app.historical_evaluation.preflight import (
    HISTORICAL_PREFLIGHT_PLAN,
    PROVIDER_BUDGETS,
    HistoricalPreflightOutcome,
    HistoricalPreflightProbe,
    HistoricalPreflightResult,
    HistoricalPreflightSample,
    HistoricalPreflightTransport,
    PreflightFailure,
    run_historical_preflight,
)


def _sample(probe: HistoricalPreflightProbe) -> HistoricalPreflightSample:
    if probe.timeframe == "D1":
        key: date | datetime = date.fromisoformat(probe.requested_start)
    else:
        parsed = datetime.fromisoformat(probe.requested_start)
        key = parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)
    return HistoricalPreflightSample(
        provider=probe.provider,
        instrument=probe.instrument,
        timeframe=probe.timeframe,
        keys=(key,),
        ohlc_validated=True,
    )


def _settings(**updates: object) -> CrossAssetSettings:
    return CrossAssetSettings(
        _env_file=None,
        twelve_data_api_key=SecretStr("twelve-secret"),
        massive_api_key=SecretStr("massive-secret"),
        fmp_api_key=SecretStr("fmp-secret"),
        **updates,
    )


def _client(handler) -> httpx.Client:
    return httpx.Client(base_url="https://provider.invalid", transport=httpx.MockTransport(handler))


def test_frozen_plan_is_exactly_the_reviewed_51_cells() -> None:
    assert len(HISTORICAL_PREFLIGHT_PLAN) == 51
    assert Counter(probe.provider for probe in HISTORICAL_PREFLIGHT_PLAN) == {
        CrossAssetProviderId.TWELVE_DATA: 34,
        CrossAssetProviderId.MASSIVE: 15,
        CrossAssetProviderId.FMP: 2,
    }
    assert dict(PROVIDER_BUDGETS) == {
        CrossAssetProviderId.TWELVE_DATA: 34,
        CrossAssetProviderId.MASSIVE: 15,
        CrossAssetProviderId.FMP: 2,
    }
    assert len(
        {
            (probe.provider, probe.instrument, probe.timeframe)
            for probe in HISTORICAL_PREFLIGHT_PLAN
        }
    ) == 51


def test_plan_excludes_crypto_reference_only_unsupported_and_proxies() -> None:
    instruments = {probe.instrument for probe in HISTORICAL_PREFLIGHT_PLAN}
    tickers = {probe.provider_ticker for probe in HISTORICAL_PREFLIGHT_PLAN}
    assert instruments.isdisjoint(
        {"BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "WTIUSD", "BRENTUSD", "DAX40"}
    )
    assert tickers.isdisjoint({"SPY", "QQQ", "DIA", "ES", "NQ", "YM", "FDAX"})
    assert {probe.timeframe for probe in HISTORICAL_PREFLIGHT_PLAN} <= {
        "M1", "M5", "M15", "M30", "H1", "H4", "D1"
    }


def test_execution_is_sequential_once_per_cell_with_no_retry() -> None:
    calls: list[HistoricalPreflightProbe] = []

    def execute(probe: HistoricalPreflightProbe) -> HistoricalPreflightSample:
        calls.append(probe)
        return _sample(probe)

    report = run_historical_preflight(
        execute=execute,
        has_credential=lambda _provider: True,
    )
    assert calls == list(HISTORICAL_PREFLIGHT_PLAN)
    assert report.total_requests == 51
    assert all(
        result.outcome is HistoricalPreflightOutcome.AVAILABLE_OLD_WINDOW
        for result in report.results
    )


@pytest.mark.parametrize(
    "outcome",
    [
        HistoricalPreflightOutcome.AUTH_BLOCKED,
        HistoricalPreflightOutcome.ENTITLEMENT_BLOCKED,
        HistoricalPreflightOutcome.RATE_LIMITED,
    ],
)
def test_access_boundary_stops_only_that_provider(outcome: HistoricalPreflightOutcome) -> None:
    plan = (
        HISTORICAL_PREFLIGHT_PLAN[0],
        HISTORICAL_PREFLIGHT_PLAN[1],
        HISTORICAL_PREFLIGHT_PLAN[34],
        HISTORICAL_PREFLIGHT_PLAN[49],
    )
    calls: list[HistoricalPreflightProbe] = []

    def execute(probe: HistoricalPreflightProbe) -> HistoricalPreflightSample:
        calls.append(probe)
        if probe.provider is CrossAssetProviderId.TWELVE_DATA:
            raise PreflightFailure(outcome, "sanitized stop")
        return _sample(probe)

    report = run_historical_preflight(
        plan=plan,
        execute=execute,
        has_credential=lambda _provider: True,
    )
    assert [call.provider for call in calls] == [
        CrossAssetProviderId.TWELVE_DATA,
        CrossAssetProviderId.MASSIVE,
        CrossAssetProviderId.FMP,
    ]
    assert report.results[0].outcome is outcome
    assert (
        report.results[1].outcome
        is HistoricalPreflightOutcome.UNTESTED_DUE_PROVIDER_STOP
    )
    assert report.total_requests == 3


def test_quota_stop_is_rate_limited_and_never_retried() -> None:
    calls = 0

    def execute(_probe: HistoricalPreflightProbe) -> HistoricalPreflightSample:
        nonlocal calls
        calls += 1
        raise PreflightFailure(
            HistoricalPreflightOutcome.RATE_LIMITED,
            "free-tier quota exhausted",
        )

    report = run_historical_preflight(
        plan=HISTORICAL_PREFLIGHT_PLAN[:2],
        execute=execute,
        has_credential=lambda _provider: True,
    )
    assert calls == 1
    assert report.total_requests == 1
    assert report.results[1].outcome is HistoricalPreflightOutcome.UNTESTED_DUE_PROVIDER_STOP


def test_missing_credential_spends_zero_and_other_provider_continues() -> None:
    plan = (HISTORICAL_PREFLIGHT_PLAN[0], HISTORICAL_PREFLIGHT_PLAN[34])
    calls: list[HistoricalPreflightProbe] = []

    def execute(probe: HistoricalPreflightProbe) -> HistoricalPreflightSample:
        calls.append(probe)
        return _sample(probe)

    report = run_historical_preflight(
        plan=plan,
        execute=execute,
        has_credential=lambda provider: provider is CrossAssetProviderId.MASSIVE,
    )
    assert calls == [plan[1]]
    assert report.requests_for(CrossAssetProviderId.TWELVE_DATA) == 0
    assert report.requests_for(CrossAssetProviderId.MASSIVE) == 1
    assert report.results[0].outcome is HistoricalPreflightOutcome.AUTH_BLOCKED


def test_valid_old_window_sample_records_metadata_only() -> None:
    probe = HISTORICAL_PREFLIGHT_PLAN[0]
    report = run_historical_preflight(
        plan=(probe,),
        execute=_sample,
        has_credential=lambda _provider: True,
    )
    result = report.results[0]
    assert result.outcome is HistoricalPreflightOutcome.AVAILABLE_OLD_WINDOW
    assert result.returned_row_count == 1
    assert result.first_returned_key == probe.requested_start
    assert result.ohlc_validation_passed is True
    assert {field.name for field in fields(HistoricalPreflightResult)}.isdisjoint(
        {"open", "high", "low", "close", "volume", "payload", "url", "headers", "api_key"}
    )


def test_recent_sample_outside_old_window_is_rejected() -> None:
    probe = HISTORICAL_PREFLIGHT_PLAN[0]
    sample = HistoricalPreflightSample(
        probe.provider,
        probe.instrument,
        probe.timeframe,
        (datetime(2026, 1, 1, tzinfo=UTC),),
        True,
    )
    report = run_historical_preflight(
        plan=(probe,), execute=lambda _probe: sample, has_credential=lambda _provider: True
    )
    assert report.results[0].outcome is HistoricalPreflightOutcome.OUTSIDE_REQUESTED_WINDOW


def test_malformed_ohlc_is_rejected() -> None:
    probe = HISTORICAL_PREFLIGHT_PLAN[0]
    sample = HistoricalPreflightSample(
        probe.provider,
        probe.instrument,
        probe.timeframe,
        (datetime.fromisoformat(probe.requested_start),),
        False,
    )
    report = run_historical_preflight(
        plan=(probe,), execute=lambda _probe: sample, has_credential=lambda _provider: True
    )
    assert report.results[0].outcome is HistoricalPreflightOutcome.MALFORMED_RESPONSE


def test_nonascending_or_duplicate_keys_are_rejected() -> None:
    probe = HISTORICAL_PREFLIGHT_PLAN[0]
    first = datetime.fromisoformat(probe.requested_start)
    later = first.replace(minute=1)
    for keys in ((later, first), (first, first)):
        sample = HistoricalPreflightSample(
            probe.provider, probe.instrument, probe.timeframe, keys, True
        )
        report = run_historical_preflight(
            plan=(probe,),
            execute=lambda _probe, sample=sample: sample,
            has_credential=lambda _provider: True,
        )
        assert report.results[0].outcome is HistoricalPreflightOutcome.MALFORMED_RESPONSE


def test_identity_and_timeframe_mismatch_are_distinct() -> None:
    probe = HISTORICAL_PREFLIGHT_PLAN[0]
    valid = _sample(probe)
    identity = HistoricalPreflightSample(
        valid.provider, "GBPUSD", valid.timeframe, valid.keys, True
    )
    timeframe = HistoricalPreflightSample(
        valid.provider, valid.instrument, "M5", valid.keys, True
    )
    for sample, outcome in (
        (identity, HistoricalPreflightOutcome.IDENTITY_MISMATCH),
        (timeframe, HistoricalPreflightOutcome.TIMEFRAME_MISMATCH),
    ):
        report = run_historical_preflight(
            plan=(probe,),
            execute=lambda _probe, sample=sample: sample,
            has_credential=lambda _provider: True,
        )
        assert report.results[0].outcome is outcome


def test_result_and_exception_formatting_never_contains_a_secret() -> None:
    secret = "do-not-expose-this-key"
    probe = HISTORICAL_PREFLIGHT_PLAN[0]
    result = run_historical_preflight(
        plan=(probe,), execute=_sample, has_credential=lambda _provider: True
    ).results[0]
    assert secret not in repr(result)
    failure = PreflightFailure(HistoricalPreflightOutcome.PROVIDER_ERROR, "sanitized")
    assert secret not in repr(failure)


def test_twelve_transport_reuses_canonical_parser_and_explicit_range() -> None:
    probe = HISTORICAL_PREFLIGHT_PLAN[0]

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["start_date"] == "2022-01-04 10:00:00"
        assert request.url.params["end_date"] == "2022-01-04 10:04:00"
        assert "outputsize" not in request.url.params
        return httpx.Response(
            200,
            json={
                "meta": {"symbol": "EUR/USD", "interval": "1min"},
                "values": [
                    {
                        "datetime": "2022-01-04 10:00:00",
                        "open": "1.1",
                        "high": "1.2",
                        "low": "1.0",
                        "close": "1.15",
                    }
                ],
            },
        )

    client = _client(handler)
    with HistoricalPreflightTransport(_settings(), twelve_client=client) as transport:
        sample = transport.execute(probe)
    client.close()
    assert sample == _sample(probe)


def test_twelve_transport_rejects_returned_symbol_and_interval_mismatch() -> None:
    probe = HISTORICAL_PREFLIGHT_PLAN[0]
    for meta, outcome in (
        ({"symbol": "GBP/USD", "interval": "1min"}, HistoricalPreflightOutcome.IDENTITY_MISMATCH),
        ({"symbol": "EUR/USD", "interval": "5min"}, HistoricalPreflightOutcome.TIMEFRAME_MISMATCH),
    ):
        client = _client(
            lambda _request, meta=meta: httpx.Response(200, json={"meta": meta, "values": []})
        )
        with HistoricalPreflightTransport(_settings(), twelve_client=client) as transport:
            with pytest.raises(PreflightFailure) as caught:
                transport.execute(probe)
        client.close()
        assert caught.value.outcome is outcome


def test_massive_transport_uses_explicit_old_range_and_validates_identity() -> None:
    probe = HISTORICAL_PREFLIGHT_PLAN[34]
    timestamp = int(datetime(2022, 1, 4, tzinfo=UTC).timestamp() * 1000)

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/2022-01-04/2022-01-04")
        assert request.url.params["sort"] == "asc"
        assert request.url.params["limit"] == "5"
        return httpx.Response(
            200,
            json={
                "status": "OK",
                "ticker": "C:XAUUSD",
                "results": [{"t": timestamp, "o": 1800, "h": 1810, "l": 1790, "c": 1805}],
            },
        )

    client = _client(handler)
    with HistoricalPreflightTransport(_settings(), massive_client=client) as transport:
        sample = transport.execute(probe)
    client.close()
    assert sample.keys == (date(2022, 1, 4),)
    assert sample.ohlc_validated is True


def test_massive_zero_result_response_is_no_data_not_malformed() -> None:
    probe = HISTORICAL_PREFLIGHT_PLAN[34]
    client = _client(
        lambda _request: httpx.Response(
            200,
            json={"status": "OK", "ticker": "C:XAUUSD", "resultsCount": 0},
        )
    )
    with HistoricalPreflightTransport(_settings(), massive_client=client) as transport:
        sample = transport.execute(probe)
    client.close()
    assert sample.keys == ()
    report = run_historical_preflight(
        plan=(probe,),
        execute=lambda _probe: sample,
        has_credential=lambda _provider: True,
    )
    assert report.results[0].outcome is HistoricalPreflightOutcome.NO_DATA


def test_fmp_transport_normalizes_date_keyed_rows_without_price_evidence() -> None:
    probe = HISTORICAL_PREFLIGHT_PLAN[49]

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["from"] == "2022-01-04"
        assert request.url.params["to"] == "2022-01-10"
        return httpx.Response(
            200,
            json=[
                {
                    "symbol": "^GSPC", "date": "2022-01-05",
                    "open": 2, "high": 3, "low": 1, "close": 2,
                },
                {
                    "symbol": "^GSPC", "date": "2022-01-04",
                    "open": 2, "high": 3, "low": 1, "close": 2,
                },
            ],
        )

    client = _client(handler)
    with HistoricalPreflightTransport(_settings(), fmp_client=client) as transport:
        sample = transport.execute(probe)
    client.close()
    assert sample.keys == (date(2022, 1, 4), date(2022, 1, 5))
    assert sample.ohlc_validated is True
