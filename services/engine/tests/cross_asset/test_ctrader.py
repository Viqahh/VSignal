"""cTrader adapter contract: conversion, demo safety, and fail-closed rules.

Every test here drives the adapter through a scripted fake connection, so
the decode path, the identity checks and the account-selection rules are
exercised without a network or a credential.
"""

from __future__ import annotations

import json
import pathlib
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from pydantic import SecretStr

from app.api.cross_asset_analysis_service import resolve_runtime_capability
from app.cross_asset.capability import (
    CTRADER_CANDIDATES,
    DataKind,
    verified_capabilities_for,
)
from app.cross_asset.ctrader import (
    TIMEFRAME_TO_CTRADER,
    CtraderCrossAssetProvider,
)
from app.cross_asset.domain import CROSS_ASSET_TIMEFRAMES
from app.cross_asset.errors import (
    CrossAssetDataInvalid,
    CrossAssetDataUnavailable,
    CrossAssetEntitlementUnavailable,
    CrossAssetProviderNotConfigured,
    CrossAssetRateLimited,
    ProviderTimeframeUnsupported,
)
from app.cross_asset.providers import PROVIDER_MAPPINGS, CrossAssetProviderId
from app.cross_asset.runtime import (
    MINIMUM_OBSERVATIONS,
    InsufficientCrossAssetHistory,
    StaleCrossAssetData,
    analyze_cross_asset,
)
from app.cross_asset.settings import CrossAssetSettings
from app.multi_strategy.domain import StrategyFamily
from app.trading_modes.domain import TradingStyle

NOW = datetime(2026, 9, 30, 18, 10, tzinfo=UTC)
_XAGUSD_ID = 42
_US100_ID = 213


def _settings(**updates: object) -> CrossAssetSettings:
    base: dict[str, object] = {
        "_env_file": None,
        "ctrader_client_id": SecretStr("client"),
        "ctrader_client_secret": SecretStr("secret"),
        "ctrader_access_token": SecretStr("token"),
    }
    base.update(updates)
    return CrossAssetSettings(**base)


class FakeConnection:
    """A scripted cTrader JSON socket.

    Handlers are keyed by request payload type and receive the decoded
    payload, so a test can assert on exactly what the adapter asked for.
    """

    def __init__(self, handlers: dict[int, object]) -> None:
        self.handlers = handlers
        self.sent: list[dict] = []
        self._pending: list[str] = []
        self.closed = False

    def send(self, raw: str) -> None:
        message = json.loads(raw)
        self.sent.append(message)
        handler = self.handlers[message["payloadType"]]
        response = handler(message["payload"]) if callable(handler) else handler
        self._pending.append(json.dumps(response))

    def recv(self, timeout: float | None = None) -> str:  # noqa: ARG002
        if not self._pending:
            raise TimeoutError("no scripted response")
        return self._pending.pop(0)

    def close(self) -> None:
        self.closed = True


def _ok(payload_type: int, payload: dict | None = None) -> dict:
    return {"payloadType": payload_type, "payload": payload or {}}


def _accounts(*accounts: dict) -> dict:
    return _ok(2150, {"ctidTraderAccount": list(accounts)})


def _demo(account_id: int = 555) -> dict:
    return {"ctidTraderAccountId": account_id, "isLive": False}


def _symbols() -> dict:
    return _ok(
        2115,
        {
            "symbol": [
                {"symbolId": _XAGUSD_ID, "symbolName": "XAGUSD", "enabled": True},
                {"symbolId": _US100_ID, "symbolName": "US100", "enabled": True},
                # Broker catalogue noise the adapter must ignore entirely.
                {"symbolId": 1, "symbolName": "EURUSD", "enabled": True},
                {"symbolId": 2, "symbolName": "NAS100", "enabled": True},
            ]
        },
    )


def _bar(open_time: datetime, *, low: int = 4700000, volume: int = 999) -> dict:
    """One trendbar in the vendor's low-plus-deltas, 1/100000-unit form."""
    return {
        "volume": volume,
        "low": low,
        "deltaOpen": 100,
        "deltaClose": 150,
        "deltaHigh": 300,
        "utcTimestampInMinutes": int(open_time.timestamp() // 60),
    }


def _series(
    *,
    count: int = 120,
    timeframe: str = "H1",
    latest_open: datetime | None = None,
    step_minutes: int | None = None,
) -> list[dict]:
    minutes = step_minutes or {
        "M1": 1, "M5": 5, "M15": 15, "M30": 30, "H1": 60, "H4": 240, "D1": 1440
    }[timeframe]
    end = latest_open or (NOW - timedelta(minutes=minutes))
    return [
        _bar(end - timedelta(minutes=minutes * (count - 1 - index)))
        for index in range(count)
    ]


def _trendbars(symbol_id: int, rows: list[dict]):
    def handler(payload: dict) -> dict:
        return _ok(
            2138,
            {
                "symbolId": symbol_id,
                "period": payload["period"],
                "trendbar": rows,
            },
        )

    return handler


def _provider(
    *,
    rows: list[dict] | None = None,
    symbol_id: int = _XAGUSD_ID,
    accounts: dict | None = None,
    settings: CrossAssetSettings | None = None,
    trendbar_handler: object | None = None,
    clock: Callable[[], datetime] | None = None,
) -> tuple[CtraderCrossAssetProvider, FakeConnection]:
    connection = FakeConnection(
        {
            2100: _ok(2101),
            2149: accounts or _accounts(_demo()),
            2102: _ok(2103),
            2114: _symbols(),
            2137: trendbar_handler or _trendbars(symbol_id, rows or _series()),
        }
    )
    return (
        CtraderCrossAssetProvider(
            settings or _settings(),
            connection=connection,
            # Every closure decision in this module is made against NOW, not
            # against the wall clock: the 18:00 H1 bar below is forming only
            # relative to an 18:10 "now", so a suite that ran after 19:00 UTC
            # used to fail on a correct production rule.
            clock=clock or (lambda: NOW),
        ),
        connection,
    )


# -- 1/2/4. conversion, timeframe mapping, timestamp normalization ----------


def test_trendbars_convert_to_canonical_ohlc() -> None:
    provider, _ = _provider()
    candles = provider.fetch_candles(instrument="XAGUSD", timeframe="H1", limit=120)

    assert len(candles) == 120
    last = candles[-1]
    # low + delta, descaled by 1/100000 -- reconstructed, never read directly.
    assert last.low == Decimal("47")
    assert last.open == Decimal("47.001")
    assert last.close == Decimal("47.0015")
    assert last.high == Decimal("47.003")
    assert last.provider is CrossAssetProviderId.CTRADER
    assert last.instrument == "XAGUSD"
    assert last.timeframe == "H1"
    assert last.is_closed is True
    # Aware and actually UTC, from the vendor's minute counter.
    assert last.open_time.tzinfo is not None
    assert last.open_time.utcoffset() == timedelta(0)


@pytest.mark.parametrize("timeframe", CROSS_ASSET_TIMEFRAMES)
def test_every_canonical_timeframe_maps_to_its_exact_vendor_period(
    timeframe: str,
) -> None:
    """One canonical timeframe, one vendor period, no near-miss."""
    expected = {"M1": 1, "M5": 5, "M15": 7, "M30": 8, "H1": 9, "H4": 10, "D1": 12}
    assert TIMEFRAME_TO_CTRADER[timeframe] == expected[timeframe]

    provider, connection = _provider(rows=_series(timeframe=timeframe))
    if timeframe == "D1":
        provider.fetch_daily(instrument="XAGUSD", limit=120)
    else:
        provider.fetch_candles(instrument="XAGUSD", timeframe=timeframe, limit=120)
    request = next(m for m in connection.sent if m["payloadType"] == 2137)
    assert request["payload"]["period"] == expected[timeframe]
    assert request["payload"]["symbolId"] == _XAGUSD_ID


def test_vendor_only_periods_are_not_reachable() -> None:
    """M2/M3/M4/M10/H12/W1/MN1 exist at the vendor and not in VSignal."""
    assert set(TIMEFRAME_TO_CTRADER) == set(CROSS_ASSET_TIMEFRAMES)


# -- 3. the still-forming bar is excluded ----------------------------------


def test_current_period_bar_is_excluded() -> None:
    """The newest bar of the running period has no close yet.

    At a fixed 18:10 UTC the 18:00 H1 bar closes at 19:00, so it is still
    forming and is dropped.
    """
    rows = _series(timeframe="H1", count=121, latest_open=NOW.replace(minute=0))
    provider, _ = _provider(rows=rows)
    candles = provider.fetch_candles(instrument="XAGUSD", timeframe="H1", limit=200)

    assert all(candle.open_time < NOW.replace(minute=0) for candle in candles)
    assert candles[-1].open_time == NOW.replace(minute=0) - timedelta(hours=1)
    assert len(candles) == 120


@pytest.mark.parametrize(
    ("now", "accepted"),
    (
        (NOW.replace(minute=0) + timedelta(hours=1), True),  # exactly at close
        (NOW.replace(minute=0) + timedelta(hours=2), True),  # well past close
        (NOW, False),  # mid-period
    ),
)
def test_bar_closure_turns_on_the_close_boundary(
    now: datetime, accepted: bool
) -> None:
    """The same 18:00 bar is forming before 19:00 and closed from 19:00 on.

    This is the rule the old wall-clock tests were accidentally asserting
    against; pinning both sides of the boundary states it on purpose.
    """
    open_time = NOW.replace(minute=0)
    rows = _series(timeframe="H1", count=121, latest_open=open_time)
    provider, _ = _provider(rows=rows, clock=lambda: now)
    candles = provider.fetch_candles(instrument="XAGUSD", timeframe="H1", limit=200)

    assert (candles[-1].open_time == open_time) is accepted


# -- 5/6. malformed series fail closed -------------------------------------


def test_duplicate_open_times_fail_closed() -> None:
    rows = _series(count=60)
    rows.append(dict(rows[-1]))
    provider, _ = _provider(rows=rows)
    with pytest.raises(CrossAssetDataInvalid, match="non-ascending or duplicate"):
        provider.fetch_candles(instrument="XAGUSD", timeframe="H1", limit=120)


def test_out_of_order_bars_fail_closed() -> None:
    rows = _series(count=60)
    rows[10], rows[40] = rows[40], rows[10]
    provider, _ = _provider(rows=rows)
    with pytest.raises(CrossAssetDataInvalid, match="non-ascending or duplicate"):
        provider.fetch_candles(instrument="XAGUSD", timeframe="H1", limit=120)


def test_negative_delta_fails_closed() -> None:
    """A negative delta would put open or close outside [low, high]."""
    rows = _series(count=60)
    rows[-1]["deltaOpen"] = -5
    provider, _ = _provider(rows=rows)
    with pytest.raises(CrossAssetDataInvalid, match="delta is negative"):
        provider.fetch_candles(instrument="XAGUSD", timeframe="H1", limit=120)


def test_non_positive_low_fails_closed() -> None:
    rows = _series(count=60)
    rows[-1]["low"] = 0
    provider, _ = _provider(rows=rows)
    with pytest.raises(CrossAssetDataInvalid, match="low is not positive"):
        provider.fetch_candles(instrument="XAGUSD", timeframe="H1", limit=120)


def test_open_above_high_fails_closed() -> None:
    """deltaOpen beyond deltaHigh is rejected by the DTO's own invariant."""
    rows = _series(count=60)
    rows[-1]["deltaOpen"] = 9999
    provider, _ = _provider(rows=rows)
    with pytest.raises(CrossAssetDataInvalid):
        provider.fetch_candles(instrument="XAGUSD", timeframe="H1", limit=120)


def test_missing_required_field_fails_closed() -> None:
    rows = _series(count=60)
    del rows[-1]["low"]
    provider, _ = _provider(rows=rows)
    with pytest.raises(CrossAssetDataInvalid, match="failed validation"):
        provider.fetch_candles(instrument="XAGUSD", timeframe="H1", limit=120)


def test_symbol_and_period_substitution_fail_closed() -> None:
    """A vendor-side swap must never pass as the instrument requested."""
    provider, _ = _provider(rows=_series(), symbol_id=_US100_ID)
    with pytest.raises(CrossAssetDataInvalid, match="different symbol"):
        provider.fetch_candles(instrument="XAGUSD", timeframe="H1", limit=120)

    def wrong_period(payload: dict) -> dict:  # noqa: ARG001
        return _ok(
            2138,
            {"symbolId": _XAGUSD_ID, "period": 99, "trendbar": _series()},
        )

    provider, _ = _provider(trendbar_handler=wrong_period)
    with pytest.raises(CrossAssetDataInvalid, match="different period"):
        provider.fetch_candles(instrument="XAGUSD", timeframe="H1", limit=120)


def test_empty_closed_series_fails_closed() -> None:
    """A page holding only the forming bar yields nothing, not a partial bar."""
    provider, _ = _provider(
        rows=[_bar(NOW.replace(minute=0))]  # only the still-forming bar
    )
    with pytest.raises(CrossAssetDataUnavailable, match="no closed"):
        provider.fetch_candles(instrument="XAGUSD", timeframe="H1", limit=120)


def test_production_default_clock_is_the_real_one() -> None:
    """The seam is for tests; production keeps reading the wall clock."""
    import app.cross_asset.ctrader as module

    provider = CtraderCrossAssetProvider(_settings())
    assert provider._clock is module._utc_now
    assert (datetime.now(UTC) - module._utc_now()).total_seconds() < 5


# -- 7/8. runtime rules still apply ----------------------------------------


def test_insufficient_observations_fail_closed() -> None:
    provider, _ = _provider(rows=_series(count=MINIMUM_OBSERVATIONS - 1))
    candles = provider.fetch_candles(instrument="XAGUSD", timeframe="H1", limit=120)
    with pytest.raises(InsufficientCrossAssetHistory):
        analyze_cross_asset(
            instrument="XAGUSD",
            capability=resolve_runtime_capability(
                instrument="XAGUSD", timeframe="H1"
            ),
            style=TradingStyle.DAY_TRADE,
            requested_strategy=StrategyFamily.AUTO,
            observations=candles,
            generated_at=NOW,
        )


def test_stale_ctrader_bars_still_fail_closed() -> None:
    """A fresh provider is not a licence to skip the freshness rule."""
    stale = _series(count=120, latest_open=NOW - timedelta(hours=20))
    provider, _ = _provider(rows=stale)
    candles = provider.fetch_candles(instrument="XAGUSD", timeframe="H1", limit=120)
    with pytest.raises(
        StaleCrossAssetData, match="latest H1 market data is too old for analysis"
    ):
        analyze_cross_asset(
            instrument="XAGUSD",
            capability=resolve_runtime_capability(
                instrument="XAGUSD", timeframe="H1"
            ),
            style=TradingStyle.DAY_TRADE,
            requested_strategy=StrategyFamily.AUTO,
            observations=candles,
            generated_at=NOW,
        )


# -- 9. tick volume is never exchange volume -------------------------------


def test_tick_volume_is_dropped_not_relabelled() -> None:
    """The vendor sends a tick count; there is no consolidated volume here.

    Both instruments are ``NO_EXCHANGE_VOLUME``, so ``CrossAssetCandle``
    would reject a populated volume outright -- the adapter must drop the
    field rather than pass the tick count through under its name.
    """
    provider, _ = _provider(rows=_series(count=60))
    candles = provider.fetch_candles(instrument="XAGUSD", timeframe="H1", limit=120)
    assert all(candle.volume is None for candle in candles)

    provider, _ = _provider(rows=_series(count=60, timeframe="D1"))
    bars = provider.fetch_daily(instrument="XAGUSD", limit=120)
    assert all(bar.volume is None for bar in bars)


# -- D1 session semantics --------------------------------------------------


def test_daily_bars_are_keyed_by_session_not_by_open_date() -> None:
    """FP Markets opens the daily bar at 21:00 UTC the day before.

    The bar opening 28 Sep 21:00 UTC runs to 29 Sep 21:00 UTC, so it is
    the 29 September session. Keying it by its open date would label
    every daily bar a day early.
    """
    opens = [
        datetime(2026, 9, day, 21, tzinfo=UTC)
        for day in (21, 22, 23, 24, 25, 28)
    ]
    rows = [_bar(moment) for moment in opens]
    provider, _ = _provider(rows=rows)
    bars = provider.fetch_daily(instrument="XAGUSD", limit=120)

    assert bars[-1].session_date == date(2026, 9, 29)
    assert bars[0].session_date == date(2026, 9, 22)
    assert [bar.session_date for bar in bars] == sorted(
        bar.session_date for bar in bars
    )


# -- 10/11. credentials and demo-only safety -------------------------------


def test_missing_credentials_make_no_request() -> None:
    provider = CtraderCrossAssetProvider(_settings(ctrader_client_secret=None))
    with pytest.raises(CrossAssetProviderNotConfigured, match="not fully configured"):
        provider.fetch_candles(instrument="XAGUSD", timeframe="H1", limit=120)
    assert _settings(ctrader_client_secret=None).has_ctrader_credentials() is False


def test_live_account_is_never_selected() -> None:
    provider, _ = _provider(
        accounts=_accounts({"ctidTraderAccountId": 1, "isLive": True})
    )
    with pytest.raises(CrossAssetEntitlementUnavailable, match="no demo"):
        provider.fetch_candles(instrument="XAGUSD", timeframe="H1", limit=120)


def test_account_without_an_explicit_environment_is_treated_as_live() -> None:
    """An absent ``isLive`` is unknown, and unknown is not assumed safe."""
    provider, _ = _provider(accounts=_accounts({"ctidTraderAccountId": 1}))
    with pytest.raises(CrossAssetEntitlementUnavailable, match="no demo"):
        provider.fetch_candles(instrument="XAGUSD", timeframe="H1", limit=120)


def test_ambiguous_demo_accounts_are_refused_not_guessed() -> None:
    provider, _ = _provider(accounts=_accounts(_demo(1), _demo(2)))
    with pytest.raises(CrossAssetProviderNotConfigured, match="ambiguous"):
        provider.fetch_candles(instrument="XAGUSD", timeframe="H1", limit=120)


def test_only_the_demo_account_is_authenticated() -> None:
    provider, connection = _provider(
        accounts=_accounts({"ctidTraderAccountId": 9, "isLive": True}, _demo(555))
    )
    provider.fetch_candles(instrument="XAGUSD", timeframe="H1", limit=120)
    auth = next(m for m in connection.sent if m["payloadType"] == 2102)
    assert auth["payload"]["ctidTraderAccountId"] == 555


def test_environment_is_pinned_to_the_demo_host() -> None:
    assert _settings().ctrader_host == "wss://demo.ctraderapi.com:5036"
    with pytest.raises(ValueError):
        CrossAssetSettings(_env_file=None, ctrader_environment="live")


def test_no_trading_payload_type_exists_in_the_adapter() -> None:
    """The module's whole vocabulary is five read-only payload types.

    Asserted against the source rather than behaviour, because the claim
    being made is about what the adapter *can* send, not what one test
    path happens to send.
    """
    source = pathlib.Path(
        "app/cross_asset/ctrader.py"
    ).read_text()
    for forbidden in (
        "2106",  # ProtoOANewOrderReq
        "2107",  # ProtoOACancelOrderReq
        "2108",  # ProtoOAAmendOrderReq
        "2109",  # ProtoOAAmendPositionSLTPReq
        "2110",  # ProtoOAClosePositionReq
        "NewOrder",
        "ClosePosition",
        "AmendOrder",
    ):
        assert forbidden not in source


def test_credentials_are_secret_typed_and_never_rendered() -> None:
    settings = _settings()
    dumped = settings.model_dump_json()
    for value in ("client", "secret", "token"):
        assert value not in dumped.replace("ctrader_client_id", "").replace(
            "ctrader_client_secret", ""
        ).replace("ctrader_access_token", "").replace("ctrader_refresh_token", "")


# -- vendor refusals map to the right typed error --------------------------


@pytest.mark.parametrize(
    ("code", "expected"),
    (
        ("BLOCKED_PAYLOAD_TYPE", CrossAssetRateLimited),
        ("CH_CLIENT_AUTH_FAILURE", CrossAssetEntitlementUnavailable),
        ("SOMETHING_ELSE", CrossAssetDataUnavailable),
    ),
)
def test_vendor_errors_map_to_typed_failures(code: str, expected: type) -> None:
    connection = FakeConnection(
        {2100: {"payloadType": 2142, "payload": {"errorCode": code}}}
    )
    provider = CtraderCrossAssetProvider(_settings(), connection=connection)
    with pytest.raises(expected):
        provider.fetch_candles(instrument="XAGUSD", timeframe="H1", limit=120)


def test_unregistered_instrument_is_refused_before_any_request() -> None:
    provider, connection = _provider()
    with pytest.raises(ProviderTimeframeUnsupported, match="not a verified capability"):
        provider.fetch_candles(instrument="EURUSD", timeframe="H1", limit=120)
    assert connection.sent == []


def test_symbol_absent_from_the_broker_catalogue_fails_closed() -> None:
    connection = FakeConnection(
        {
            2100: _ok(2101),
            2149: _accounts(_demo()),
            2102: _ok(2103),
            2114: _ok(2115, {"symbol": [{"symbolId": 7, "symbolName": "EURUSD"}]}),
        }
    )
    provider = CtraderCrossAssetProvider(_settings(), connection=connection)
    with pytest.raises(CrossAssetEntitlementUnavailable, match="does not offer"):
        provider.fetch_candles(instrument="XAGUSD", timeframe="H1", limit=120)


def test_d1_must_go_through_fetch_daily() -> None:
    provider, _ = _provider()
    with pytest.raises(ProviderTimeframeUnsupported, match="session-keyed"):
        provider.fetch_candles(instrument="XAGUSD", timeframe="D1", limit=120)


# -- 12/13/14/15. capability and identity ----------------------------------


def test_ctrader_capability_is_exactly_the_verified_cells() -> None:
    for instrument in ("XAGUSD", "US100"):
        cells = {
            (evidence.data_kind, evidence.timeframe)
            for evidence in verified_capabilities_for(instrument)
            if evidence.provider == "CTRADER"
        }
        assert cells == {
            *(
                (DataKind.INTRADAY_CANDLES, timeframe)
                for timeframe in ("M1", "M5", "M15", "M30", "H1", "H4")
            ),
            (DataKind.D1_CANDLES, "D1"),
        }
        for timeframe in CROSS_ASSET_TIMEFRAMES:
            assert (
                resolve_runtime_capability(
                    instrument=instrument, timeframe=timeframe
                ).provider
                == "CTRADER"
            )
    # Silver keeps its independent daily reference series alongside OHLC.
    assert any(
        evidence.data_kind is DataKind.DAILY_REFERENCE
        for evidence in verified_capabilities_for("XAGUSD")
    )


def test_us100_is_never_reachable_under_the_ndx_identity() -> None:
    """The candidate registry maps each identity to its own spelling only."""
    assert dict(CTRADER_CANDIDATES) == {"XAGUSD": "XAGUSD", "US100": "US100"}
    assert "NDX" not in CTRADER_CANDIDATES
    assert PROVIDER_MAPPINGS["NDX"].provider is None
    assert PROVIDER_MAPPINGS["NDX"].provider_ticker is None
    assert verified_capabilities_for("NDX") == ()

    provider, connection = _provider()
    with pytest.raises(ProviderTimeframeUnsupported):
        provider.fetch_candles(instrument="NDX", timeframe="H1", limit=120)
    assert connection.sent == []


def test_other_instruments_keep_their_existing_providers() -> None:
    for instrument in ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD"):
        assert (
            PROVIDER_MAPPINGS[instrument].provider
            is CrossAssetProviderId.TWELVE_DATA
        )
    assert PROVIDER_MAPPINGS["XAUUSD"].provider is CrossAssetProviderId.TWELVE_DATA
    assert PROVIDER_MAPPINGS["SPX"].provider is CrossAssetProviderId.FMP
    assert PROVIDER_MAPPINGS["DJI"].provider is CrossAssetProviderId.FMP
    for instrument in ("SPX", "DJI"):
        assert (
            resolve_runtime_capability(instrument=instrument, timeframe="D1").provider
            == "FMP"
        )
    assert (
        resolve_runtime_capability(instrument="XAUUSD", timeframe="D1").provider
        == "MASSIVE"
    )
    assert (
        resolve_runtime_capability(instrument="XAUUSD", timeframe="H4").provider
        == "TWELVE_DATA"
    )


def test_session_is_established_once_and_reused() -> None:
    """Four messages of setup, then one request per additional fetch."""
    provider, connection = _provider()
    provider.fetch_candles(instrument="XAGUSD", timeframe="H1", limit=120)
    provider.fetch_candles(instrument="XAGUSD", timeframe="M5", limit=120)
    kinds = [message["payloadType"] for message in connection.sent]
    assert kinds == [2100, 2149, 2102, 2114, 2137, 2137]
