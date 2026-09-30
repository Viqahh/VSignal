"""D157 external-review hardening regressions.

One module per finding group, all offline and all clock-injected.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.cross_asset import (
    CANONICAL_INSTRUMENTS,
    CROSS_ASSET_TIMEFRAMES,
    AssetClass,
    CrossAssetCandle,
    CrossAssetDataStatus,
    CrossAssetProviderId,
    ProviderTimeframeUnsupported,
    VolumeSemantics,
    build_catalog,
    interval_seconds,
    validate_cross_asset_timeframe,
)
from app.cross_asset.errors import UnsupportedCrossAssetTimeframe
from app.cross_asset.settings import CrossAssetSettings
from app.cross_asset.twelve_data import (
    PROVIDER_UNSUPPORTED_TIMEFRAMES,
    TIMEFRAME_TO_TWELVE_DATA,
    TwelveDataCrossAssetProvider,
)

FIXED_NOW = datetime(2024, 3, 2, 0, 0, tzinfo=UTC)
BASE = dict(
    provider=CrossAssetProviderId.TWELVE_DATA,
    instrument="EURUSD",
    asset_class=AssetClass.FOREX,
    timeframe="H1",
    open_time=datetime(2024, 3, 1, 12, 0, tzinfo=UTC),
    open=Decimal("1.0"),
    high=Decimal("1.2"),
    low=Decimal("0.8"),
    close=Decimal("1.1"),
    is_closed=True,
)


def candle(**overrides) -> CrossAssetCandle:
    return CrossAssetCandle(**{**BASE, **overrides})


def _settings(key: str | None) -> CrossAssetSettings:
    return CrossAssetSettings(
        _env_file=None,
        twelve_data_base_url="https://provider.invalid",
        twelve_data_api_key=SecretStr(key) if key is not None else None,
        fmp_api_key=None,
        massive_api_key=None,
    )


def _provider(handler, *, key: str | None = "k", now: datetime = FIXED_NOW):
    client = httpx.Client(
        transport=httpx.MockTransport(handler), base_url="https://provider.invalid"
    )
    return TwelveDataCrossAssetProvider(_settings(key), client=client, clock=lambda: now)


def _rows(*rows):
    return {"status": "ok", "values": list(rows)}


def _row(dt: str, **over):
    return {"datetime": dt, "open": "1", "high": "1", "low": "1", "close": "1", **over}


# ===== FINDING 2 — canonical candle invariants =============================


def test_d157_02_valid_candle_still_constructs():
    assert candle().instrument == "EURUSD"


def test_d157_02a_instrument_must_be_canonical():
    for bad in ("BTCUSDT", "SPY", "EUR/USD", "NOPE"):
        with pytest.raises(ValidationError):
            candle(instrument=bad)


def test_d157_02b_asset_class_must_match_the_canonical_one():
    with pytest.raises(ValidationError):
        candle(instrument="XAUUSD", asset_class=AssetClass.FOREX)
    with pytest.raises(ValidationError):
        candle(instrument="EURUSD", asset_class=AssetClass.INDEX)
    # the matching pair is accepted
    assert candle(instrument="XAUUSD", asset_class=AssetClass.METAL).instrument == "XAUUSD"


def test_d157_02c_timeframe_must_be_canonical():
    for good in CROSS_ASSET_TIMEFRAMES:
        assert candle(timeframe=good).timeframe == good
    for bad in ("W1", "1h", "M2", "", "h1"):
        with pytest.raises(ValidationError):
            candle(timeframe=bad)


def test_d157_02d_open_time_must_be_aware_and_utc_normalized():
    with pytest.raises(ValidationError):
        candle(open_time=datetime(2024, 3, 1, 12, 0))  # naive
    with pytest.raises(ValidationError):
        candle(open_time=datetime(2024, 3, 1, 14, 0, tzinfo=timezone(timedelta(hours=2))))


def test_d157_02e_offset_input_is_stored_as_utc_tzinfo_not_merely_equal():
    """The regression the review asked for.

    A +02:00 timestamp is *equal by instant* to its UTC form, so an
    equality assertion alone cannot tell a converted value from an
    unconverted one. This asserts the stored representation: the offset
    must be exactly zero and the wall-clock fields must be the UTC ones.
    """
    def handler(_r: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_rows(_row("2024-03-01T14:00:00+02:00")))

    with _provider(handler) as provider:
        stored = provider.fetch_candles(instrument="EURUSD", timeframe="H1")[0].open_time

    naive_local = datetime(2024, 3, 1, 14, 0)
    assert stored.utcoffset() == timedelta(0)
    assert stored.tzinfo is not None
    assert (stored.hour, stored.minute) == (12, 0)
    assert stored.replace(tzinfo=None) != naive_local
    assert stored.isoformat() == "2024-03-01T12:00:00+00:00"


@pytest.mark.parametrize("bad", ["NaN", "sNaN", "Infinity", "-Infinity"])
@pytest.mark.parametrize("field", ["open", "high", "low", "close"])
def test_d157_02f_non_finite_decimals_are_rejected(field: str, bad: str):
    """`Decimal("NaN")` parses happily and then fails every ordering
    comparison silently -- so it must never reach the model."""
    with pytest.raises(ValidationError):
        candle(**{field: Decimal(bad)})


def test_d157_02g_ohlc_relations_enforced():
    with pytest.raises(ValidationError):  # high < low
        candle(high=Decimal("0.5"), low=Decimal("1.5"))
    with pytest.raises(ValidationError):  # open above high
        candle(open=Decimal("9"))
    with pytest.raises(ValidationError):  # open below low
        candle(open=Decimal("0.1"))
    with pytest.raises(ValidationError):  # close above high
        candle(close=Decimal("9"))
    with pytest.raises(ValidationError):  # close below low
        candle(close=Decimal("0.1"))
    # degenerate but legal: a flat bar
    assert candle(
        open=Decimal("1"), high=Decimal("1"), low=Decimal("1"), close=Decimal("1")
    ).high == Decimal("1")


def test_d157_02h_field_order_cannot_bypass_the_ohlc_check():
    """D156 checked `high >= low` in a field validator, which sees only
    fields declared before it. Model-level validation has the whole
    object, so the rule holds whatever order the keys arrive in."""
    payload = {
        "high": Decimal("0.5"),
        "low": Decimal("1.5"),
        **{k: v for k, v in BASE.items() if k not in ("high", "low")},
    }
    with pytest.raises(ValidationError):
        CrossAssetCandle(**payload)


def test_d157_02i_volume_forbidden_where_no_exchange_volume_exists():
    for instrument in ("EURUSD", "XAUUSD", "SPX", "NDX", "DJI", "DAX40"):
        spec = CANONICAL_INSTRUMENTS[instrument]
        assert spec.volume_semantics is VolumeSemantics.NO_EXCHANGE_VOLUME
        with pytest.raises(ValidationError):
            candle(
                instrument=instrument,
                asset_class=spec.asset_class,
                volume=Decimal("1"),
            )
        # zero is not a loophole -- it is still a fabricated figure
        with pytest.raises(ValidationError):
            candle(
                instrument=instrument,
                asset_class=spec.asset_class,
                volume=Decimal("0"),
            )
        assert candle(instrument=instrument, asset_class=spec.asset_class).volume is None


def test_d157_02j_volume_when_allowed_must_be_finite_and_non_negative():
    energy = dict(instrument="WTIUSD", asset_class=AssetClass.ENERGY)
    assert candle(**energy, volume=Decimal("0")).volume == Decimal("0")
    assert candle(**energy, volume=Decimal("12.5")).volume == Decimal("12.5")
    for bad in (Decimal("-1"), Decimal("NaN"), Decimal("Infinity")):
        with pytest.raises(ValidationError):
            candle(**energy, volume=bad)


# ===== FINDING 3 — Twelve Data D1 time semantics ===========================


def test_d163f_d1_is_date_keyed_without_an_invented_timestamp():
    assert "D1" in CROSS_ASSET_TIMEFRAMES
    assert validate_cross_asset_timeframe("D1") == "D1"
    assert TIMEFRAME_TO_TWELVE_DATA["D1"] == "1day"
    assert PROVIDER_UNSUPPORTED_TIMEFRAMES == {}

    payload = {
        "status": "ok",
        "meta": {"symbol": "EUR/USD", "interval": "1day"},
        "values": [_row("2024-03-01")],
    }
    with _provider(lambda _r: httpx.Response(200, json=payload)) as provider:
        bars = provider.fetch_daily(instrument="EURUSD")
    assert len(bars) == 1
    assert bars[0].session_date.isoformat() == "2024-03-01"
    assert not hasattr(bars[0], "open_time")
    assert bars[0].volume is None


def test_d157_03b_d1_fetch_fails_closed_before_any_request():
    def boom(_r: httpx.Request) -> httpx.Response:  # pragma: no cover - guard
        raise AssertionError("no D1 request may be made")

    with _provider(boom) as provider:
        with pytest.raises(ProviderTimeframeUnsupported):
            provider.fetch_candles(instrument="EURUSD", timeframe="D1")


def test_d163f_d1_drops_the_current_unfinished_date():
    payload = {
        "status": "ok",
        "values": [_row("2024-03-01"), _row("2024-03-02")],
    }
    with _provider(lambda _r: httpx.Response(200, json=payload)) as provider:
        bars = provider.fetch_daily(instrument="XAUUSD")
    assert [bar.session_date.isoformat() for bar in bars] == ["2024-03-01"]


def test_d157_03d_the_six_intraday_timeframes_remain_capable():
    intraday = {"M1", "M5", "M15", "M30", "H1", "H4"}
    assert set(TIMEFRAME_TO_TWELVE_DATA) == {*intraday, "D1"}
    for timeframe in intraday:
        interval = interval_seconds(timeframe)
        open_time = FIXED_NOW - timedelta(seconds=interval * 3)
        stamp = open_time.strftime("%Y-%m-%d %H:%M:%S")
        with _provider(lambda _r, s=stamp: httpx.Response(200, json=_rows(_row(s)))) as p:
            assert len(p.fetch_candles(instrument="EURUSD", timeframe=timeframe)) == 1


@pytest.mark.parametrize(
    "meta",
    [
        {"symbol": "GBP/USD", "interval": "15min"},
        {"symbol": "EUR/USD", "interval": "5min"},
    ],
)
def test_d163f_provider_metadata_must_match_the_request(meta):
    payload = {
        "status": "ok",
        "meta": meta,
        "values": [_row("2024-03-01 12:00:00")],
    }
    with _provider(lambda _r: httpx.Response(200, json=payload)) as provider:
        with pytest.raises(Exception, match="different"):
            provider.fetch_candles(instrument="EURUSD", timeframe="M15")


# ===== FINDING 4 — closed-bar truth ========================================


def test_d157_04a_closed_historical_bar_is_returned():
    with _provider(
        lambda _r: httpx.Response(200, json=_rows(_row("2024-03-01 12:00:00")))
    ) as provider:
        candles = provider.fetch_candles(instrument="EURUSD", timeframe="H1")
    assert len(candles) == 1
    assert candles[0].is_closed is True


def test_d157_04b_current_incomplete_bar_is_dropped():
    """H1 bar opening at 23:00 is not complete at 23:30."""
    now = datetime(2024, 3, 1, 23, 30, tzinfo=UTC)
    payload = _rows(_row("2024-03-01 22:00:00"), _row("2024-03-01 23:00:00"))
    with _provider(lambda _r: httpx.Response(200, json=payload), now=now) as provider:
        candles = provider.fetch_candles(instrument="EURUSD", timeframe="H1")
    assert [c.open_time.hour for c in candles] == [22]
    assert all(c.is_closed for c in candles)


def test_d157_04c_exact_boundary_counts_as_closed():
    """At open_time + interval the bar is over, so it is returned."""
    payload = _rows(_row("2024-03-01 23:00:00"))
    exactly = datetime(2024, 3, 2, 0, 0, tzinfo=UTC)
    with _provider(lambda _r: httpx.Response(200, json=payload), now=exactly) as provider:
        assert len(provider.fetch_candles(instrument="EURUSD", timeframe="H1")) == 1

    one_second_early = exactly - timedelta(seconds=1)
    with _provider(
        lambda _r: httpx.Response(200, json=payload), now=one_second_early
    ) as provider:
        assert provider.fetch_candles(instrument="EURUSD", timeframe="H1") == ()


def test_d157_04d_closedness_uses_the_injected_clock_not_the_wall_clock():
    payload = _rows(_row("2024-03-01 12:00:00"))
    far_past = datetime(2020, 1, 1, tzinfo=UTC)
    with _provider(lambda _r: httpx.Response(200, json=payload), now=far_past) as provider:
        # relative to 2020 this 2024 bar has not happened, so nothing is
        # returned -- which is only observable with an injected clock
        assert provider.fetch_candles(instrument="EURUSD", timeframe="H1") == ()


# ===== FINDING 5 — catalog status truthfulness =============================


def test_d157_05a_no_connected_status_exists():
    values = {status.value for status in CrossAssetDataStatus}
    assert values == {"PROVIDER_CONFIGURED", "PROVIDER_NOT_AVAILABLE"}
    assert not any("CONNECT" in value for value in values)


def test_d157_05b_configuration_is_not_connectivity():
    catalog = build_catalog(settings=_settings("k"))
    configured = {
        e.instrument
        for e in catalog.instruments
        if e.data_status is CrossAssetDataStatus.PROVIDER_CONFIGURED
    }
    assert configured == {"EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "XAUUSD"}
    # a credential can never configure an instrument with no frozen ticker
    for entry in catalog.instruments:
        if entry.instrument not in configured:
            assert entry.data_status is CrossAssetDataStatus.PROVIDER_NOT_AVAILABLE
        assert entry.market_available is True


def test_d157_05c_no_request_is_made_to_build_the_catalog():
    """The status is derived from configuration alone -- which is exactly
    why it may not claim connectivity."""
    catalog = build_catalog(settings=_settings("k"))
    assert catalog.count == 13  # no provider, no network, no failure path


# ===== FINDING 7 — settings + error narrowing ==============================


@pytest.mark.parametrize("blank", ["", " ", "   ", "\t", "\n", " \t\n "])
def test_d157_07a_whitespace_only_credential_is_missing(blank: str):
    assert _settings(blank).has_twelve_data_credential() is False
    assert {
        e.data_status for e in build_catalog(settings=_settings(blank)).instruments
    } == {CrossAssetDataStatus.PROVIDER_NOT_AVAILABLE}


def test_d157_07b_a_real_credential_is_still_detected():
    assert _settings("k").has_twelve_data_credential() is True
    assert _settings(" k ").has_twelve_data_credential() is True


def test_d157_07c_timeframe_validation_narrows_to_the_accepted_error():
    """A broad `except Exception` would have swallowed a genuine bug --
    an AttributeError or TypeError inside the accepted validator would
    have been re-reported as 'unsupported timeframe'."""
    with pytest.raises(UnsupportedCrossAssetTimeframe):
        validate_cross_asset_timeframe("W1")
    # a non-string input raises its own error, not a disguised one
    with pytest.raises((AttributeError, TypeError)):
        validate_cross_asset_timeframe(None)  # type: ignore[arg-type]
