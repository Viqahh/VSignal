"""D156 cross-asset foundation: canonical identity, provider neutrality,
normalization and fail-closed behaviour.

Every test here is offline. No live provider request is made; the one
adapter is exercised through a mocked ``httpx`` transport.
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
    PROVIDER_MAPPINGS,
    AssetClass,
    CrossAssetCandle,
    CrossAssetDataInvalid,
    CrossAssetDataStatus,
    CrossAssetDataUnavailable,
    CrossAssetProviderId,
    CrossAssetProviderNotConfigured,
    UnsupportedCrossAssetTimeframe,
    UnsupportedInstrument,
    build_catalog,
    instruments_by_asset_class,
    validate_cross_asset_timeframe,
    validate_instrument,
)
from app.cross_asset.settings import CrossAssetSettings
from app.cross_asset.twelve_data import (
    PROVIDER_UNSUPPORTED_TIMEFRAMES,
    TIMEFRAME_TO_TWELVE_DATA,
    TwelveDataCrossAssetProvider,
)
from app.market_data.symbols import SUPPORTED_SYMBOLS
from app.trading_modes.domain import TIMEFRAME_TO_BINANCE_V2

EXPECTED_UNIVERSE = {
    "FOREX": ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD"),
    "METAL": ("XAUUSD", "XAGUSD"),
    "ENERGY": ("WTIUSD", "BRENTUSD"),
    # US100 sits beside NDX, never in place of it: the FP Markets cTrader
    # CFD and the official cash index are separate identities.
    "INDEX": ("SPX", "NDX", "US100", "DJI", "DAX40"),
}


def _settings(key: str | None) -> CrossAssetSettings:
    return CrossAssetSettings(
        _env_file=None,
        twelve_data_base_url="https://provider.invalid",
        twelve_data_api_key=SecretStr(key) if key is not None else None,
        fmp_api_key=None,
        massive_api_key=None,
    )


#: Fixed reference "now" for every adapter test. Far enough after the
#: fixture bars that they are unambiguously closed, so no test depends on
#: the machine's wall clock to decide completeness.
FIXED_NOW = datetime(2024, 3, 2, 0, 0, tzinfo=UTC)


def _provider(
    handler,
    *,
    key: str | None = "test-key",
    now: datetime = FIXED_NOW,
) -> TwelveDataCrossAssetProvider:
    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport, base_url="https://provider.invalid")
    return TwelveDataCrossAssetProvider(
        _settings(key), client=client, clock=lambda: now
    )


# -- 1. every canonical instrument resolves exactly once --------------------


def test_d156_01_every_canonical_instrument_resolves_exactly_once():
    expected = tuple(i for group in EXPECTED_UNIVERSE.values() for i in group)
    assert tuple(CANONICAL_INSTRUMENTS) == expected
    assert len(set(CANONICAL_INSTRUMENTS)) == len(expected) == 13
    for instrument in expected:
        assert validate_instrument(instrument) == instrument
        assert validate_instrument(instrument.lower()) == instrument
        assert validate_instrument(f"  {instrument}  ") == instrument
    # exactly one registry entry and exactly one provider mapping each
    assert set(PROVIDER_MAPPINGS) == set(CANONICAL_INSTRUMENTS)


# -- 2. invalid / arbitrary instruments reject ------------------------------


@pytest.mark.parametrize(
    "candidate",
    [
        "",
        "   ",
        "DOGEUSDT",
        "BTCUSDT",      # a crypto symbol is not a cross-asset instrument
        "EUR/USD",      # a provider spelling is not a canonical identity
        "SPY",          # the ETF proxy must never resolve to SPX
        "QQQ",
        "GOLD",
        "XAU",
        "DAX",
        "../../etc/passwd",
    ],
)
def test_d156_02_arbitrary_instrument_rejects(candidate: str):
    with pytest.raises(UnsupportedInstrument):
        validate_instrument(candidate)


def test_d156_02b_registry_is_immutable():
    with pytest.raises(TypeError):
        CANONICAL_INSTRUMENTS["FAKE"] = CANONICAL_INSTRUMENTS["EURUSD"]  # type: ignore[index]
    with pytest.raises(TypeError):
        PROVIDER_MAPPINGS["FAKE"] = PROVIDER_MAPPINGS["EURUSD"]  # type: ignore[index]
    spec = CANONICAL_INSTRUMENTS["EURUSD"]
    with pytest.raises(ValidationError):
        spec.instrument = "HACKED"  # type: ignore[misc]


# -- 3. provider ticker != canonical identity -------------------------------


def test_d156_03_provider_ticker_is_not_canonical_identity():
    mapped = {
        name: PROVIDER_MAPPINGS[name].provider_ticker
        for name in EXPECTED_UNIVERSE["FOREX"] + EXPECTED_UNIVERSE["METAL"]
    }
    assert mapped == {
        "EURUSD": "EUR/USD",
        "GBPUSD": "GBP/USD",
        "USDJPY": "USD/JPY",
        "AUDUSD": "AUD/USD",
        "XAUUSD": "XAU/USD",
        "XAGUSD": "XAGUSD",
    }
    # A vendor spelling that *differs* from the identity is never accepted as
    # an input identity. FP Markets happens to spell Silver exactly as VSignal
    # does, which is a coincidence rather than a shared namespace: VSignal
    # still owns the identity and the adapter still resolves the spelling
    # through its own closed candidate registry.
    for canonical, ticker in mapped.items():
        if ticker == canonical:
            continue
        with pytest.raises(UnsupportedInstrument):
            validate_instrument(ticker)


def test_d156_03b_unverified_mappings_are_explicit_not_guessed():
    for instrument in EXPECTED_UNIVERSE["ENERGY"] + ("DAX40",):
        mapping = PROVIDER_MAPPINGS[instrument]
        assert mapping.provider is None
        assert mapping.provider_ticker is None
        assert mapping.is_resolved is False
        assert mapping.note  # the reason is recorded, not implied


def test_d156_03c_no_etf_is_used_as_an_index_proxy():
    """SPY/QQQ/DIA must appear nowhere as a substitute for SPX/NDX/DJI."""
    tickers = {
        m.provider_ticker for m in PROVIDER_MAPPINGS.values() if m.provider_ticker
    }
    assert tickers.isdisjoint({"SPY", "QQQ", "DIA", "EXS1", "IVV", "VOO"})
    for index in EXPECTED_UNIVERSE["INDEX"]:
        note = PROVIDER_MAPPINGS[index].note or ""
        if index == "DAX40":
            assert "ETF is explicitly NOT an acceptable substitute" in note
    # NDX has no live provider, so it offers no ticker to substitute -- and
    # US100 is deliberately not offered as one.
    assert PROVIDER_MAPPINGS["NDX"].provider_ticker is None
    assert PROVIDER_MAPPINGS["US100"].provider_ticker == "US100"


# -- 4. all asset classes represented ---------------------------------------


def test_d156_04_all_asset_classes_represented():
    assert {a.value for a in AssetClass} == set(EXPECTED_UNIVERSE)
    for asset_class in AssetClass:
        specs = instruments_by_asset_class(asset_class)
        assert tuple(s.instrument for s in specs) == EXPECTED_UNIVERSE[asset_class.value]
        assert specs, f"{asset_class} has no instruments"


# -- 5. existing four crypto symbols remain untouched -----------------------


def test_d156_05_accepted_crypto_universe_untouched():
    assert SUPPORTED_SYMBOLS == frozenset(
        {"BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"}
    )
    # the crypto universe is not absorbed into, or polluted by, the
    # cross-asset registry
    assert SUPPORTED_SYMBOLS.isdisjoint(set(CANONICAL_INSTRUMENTS))
    assert "CRYPTO" not in {a.value for a in AssetClass}


# -- 6. the seven accepted timeframes are reused, not redefined -------------


def test_d156_06_seven_accepted_timeframes_reused():
    assert CROSS_ASSET_TIMEFRAMES == ("M1", "M5", "M15", "M30", "H1", "H4", "D1")
    # identity with the accepted v2/v3 contract, not a copy that can drift
    assert CROSS_ASSET_TIMEFRAMES == tuple(TIMEFRAME_TO_BINANCE_V2)
    # D157: the product timeframe universe is all seven; the Twelve Data
    # *fetch capability* is the six intraday ones (see D1 tests below).
    assert set(TIMEFRAME_TO_TWELVE_DATA) | set(PROVIDER_UNSUPPORTED_TIMEFRAMES) == set(
        CROSS_ASSET_TIMEFRAMES
    )
    assert set(TIMEFRAME_TO_TWELVE_DATA).isdisjoint(PROVIDER_UNSUPPORTED_TIMEFRAMES)
    for timeframe in CROSS_ASSET_TIMEFRAMES:
        assert validate_cross_asset_timeframe(timeframe.lower()) == timeframe
    for bad in ("", "M2", "1h", "H2", "W1"):
        with pytest.raises(UnsupportedCrossAssetTimeframe):
            validate_cross_asset_timeframe(bad)


def test_d156_06b_accepted_v2_timeframe_contract_not_mutated():
    assert TIMEFRAME_TO_BINANCE_V2 == {
        "M1": "1m", "M5": "5m", "M15": "15m", "M30": "30m",
        "H1": "1h", "H4": "4h", "D1": "1d",
    }


# -- 7/8. Decimal precision and UTC normalization ---------------------------


def _values_payload(rows):
    return {"status": "ok", "values": rows}


def test_d156_07_decimal_precision_preserved_no_float_path():
    """A vendor price with more digits than a float can hold must survive
    byte-for-byte."""
    exact = "1.0000000000000000000000001"
    rows = [
        {
            "datetime": "2024-03-01 12:00:00",
            "open": exact,
            "high": "1.23456789012345678901",
            "low": "0.99999999999999999999",
            "close": "1.10000000000000000001",
        }
    ]

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_values_payload(rows))

    with _provider(handler) as provider:
        candles = provider.fetch_candles(instrument="EURUSD", timeframe="H1")

    candle = candles[0]
    assert candle.open == Decimal(exact)
    assert str(candle.open) == exact
    assert candle.open != Decimal(1)  # a float round-trip would collapse this
    assert candle.model_dump(mode="json")["open"] == exact
    assert isinstance(candle.high, Decimal)


def test_d156_08_timestamps_normalized_to_aware_utc():
    # 13:00+02:00 is 11:00Z, so it precedes the 12:00Z bar: the page is
    # ascending only once the offset is genuinely converted.
    rows = [
        {"datetime": "2024-03-01T13:00:00+02:00", "open": "1", "high": "1",
         "low": "1", "close": "1"},
        {"datetime": "2024-03-01 12:00:00", "open": "1", "high": "1", "low": "1", "close": "1"},
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["timezone"] == "UTC"
        return httpx.Response(200, json=_values_payload(rows))

    with _provider(handler) as provider:
        candles = provider.fetch_candles(instrument="EURUSD", timeframe="H1")

    # an offset timestamp is converted, never truncated
    assert candles[0].open_time == datetime(2024, 3, 1, 11, 0, tzinfo=UTC)
    assert candles[1].open_time == datetime(2024, 3, 1, 12, 0, tzinfo=UTC)
    for candle in candles:
        assert candle.open_time.tzinfo is not None
        assert candle.open_time.utcoffset() == timedelta(0)


def test_d156_08b_naive_datetime_is_rejected_by_the_dto():
    with pytest.raises(ValidationError):
        CrossAssetCandle(
            provider=CrossAssetProviderId.TWELVE_DATA,
            instrument="EURUSD",
            asset_class=AssetClass.FOREX,
            timeframe="H1",
            open_time=datetime(2024, 3, 1, 12, 0),  # naive
            open=Decimal("1"), high=Decimal("1"),
            low=Decimal("1"), close=Decimal("1"),
            is_closed=True,
        )


def test_d156_08c_aware_non_utc_timestamp_is_rejected_by_the_dto():
    """D157: correct instant, wrong stored representation.

    A +02:00 timestamp compares equal to its UTC instant, so a test that
    only checked equality would pass while downstream formatting printed a
    local wall time labelled UTC. The DTO now requires normalization.
    """
    with pytest.raises(ValidationError):
        CrossAssetCandle(
            provider=CrossAssetProviderId.TWELVE_DATA,
            instrument="EURUSD",
            asset_class=AssetClass.FOREX,
            timeframe="H1",
            open_time=datetime(2024, 3, 1, 14, 0, tzinfo=timezone(timedelta(hours=2))),
            open=Decimal("1"), high=Decimal("1"), low=Decimal("1"), close=Decimal("1"),
            is_closed=True,
        )


# -- 9. optional volume, never fabricated -----------------------------------


def test_d156_09_spot_fx_and_metal_volume_is_none_not_zero():
    rows = [
        {
            "datetime": "2024-03-01 12:00:00",
            "open": "1", "high": "1", "low": "1", "close": "1",
            # the vendor sends *something*; it is not exchange volume
            "volume": "123456",
        }
    ]

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_values_payload(rows))

    for instrument in ("EURUSD", "XAUUSD"):
        with _provider(handler) as provider:
            candle = provider.fetch_candles(instrument=instrument, timeframe="H1")[0]
        assert candle.volume is None
        assert candle.volume != Decimal(0)
        assert candle.model_dump(mode="json")["volume"] is None


def test_d156_09b_volume_is_supported_when_genuinely_present():
    """The DTO carries volume when an asset class genuinely has it -- the
    field is optional, not absent."""
    # Only an instrument whose semantics are not NO_EXCHANGE_VOLUME may
    # carry one. Energy is the remaining UNKNOWN case.
    candle = CrossAssetCandle(
        provider=CrossAssetProviderId.TWELVE_DATA,
        instrument="WTIUSD",
        asset_class=AssetClass.ENERGY,
        timeframe="H1",
        open_time=datetime(2024, 3, 1, 12, 0, tzinfo=UTC),
        open=Decimal("1"), high=Decimal("1"), low=Decimal("1"), close=Decimal("1"),
        volume=Decimal("42.5"),
        is_closed=True,
    )
    assert candle.volume == Decimal("42.5")


def test_d156_09c_volume_semantics_are_declared_per_asset_class():
    # D157: cash indices joined FX and metals. An index is a computed level,
    # not a traded instrument, so it has no volume of its own.
    no_volume = (
        EXPECTED_UNIVERSE["FOREX"]
        + EXPECTED_UNIVERSE["METAL"]
        + EXPECTED_UNIVERSE["INDEX"]
    )
    for instrument in no_volume:
        assert CANONICAL_INSTRUMENTS[instrument].volume_semantics.value == (
            "NO_EXCHANGE_VOLUME"
        )
    # Energy stays UNKNOWN until its benchmark/provider contract is frozen.
    for instrument in EXPECTED_UNIVERSE["ENERGY"]:
        assert CANONICAL_INSTRUMENTS[instrument].volume_semantics.value == "UNKNOWN"


# -- 10. provider error / credential absence fails closed -------------------


def _boom(_request: httpx.Request) -> httpx.Response:  # pragma: no cover - guard
    raise AssertionError("no HTTP request may be made when failing closed")


def test_d156_10_missing_credential_fails_closed_before_any_request():
    with _provider(_boom, key=None) as provider:
        with pytest.raises(CrossAssetProviderNotConfigured):
            provider.fetch_candles(instrument="EURUSD", timeframe="H1")


def test_d156_10b_empty_credential_fails_closed():
    with _provider(_boom, key="") as provider:
        with pytest.raises(CrossAssetProviderNotConfigured):
            provider.fetch_candles(instrument="EURUSD", timeframe="H1")


@pytest.mark.parametrize("instrument", ["WTIUSD", "BRENTUSD", "SPX", "NDX", "DJI", "DAX40"])
def test_d156_10c_unresolved_mapping_fails_closed_no_substitution(instrument: str):
    with _provider(_boom) as provider:
        with pytest.raises(CrossAssetProviderNotConfigured):
            provider.fetch_candles(instrument=instrument, timeframe="H1")


def test_d156_10d_transport_and_status_failures_are_typed():
    def timeout(_request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("slow")

    with _provider(timeout) as provider:
        with pytest.raises(CrossAssetDataUnavailable):
            provider.fetch_candles(instrument="EURUSD", timeframe="H1")

    with _provider(lambda _r: httpx.Response(500, text="boom")) as provider:
        with pytest.raises(CrossAssetDataUnavailable):
            provider.fetch_candles(instrument="EURUSD", timeframe="H1")

    # the vendor signals errors in-band with HTTP 200
    with _provider(
        lambda _r: httpx.Response(200, json={"status": "error", "message": "bad key"})
    ) as provider:
        with pytest.raises(CrossAssetDataUnavailable):
            provider.fetch_candles(instrument="EURUSD", timeframe="H1")


def test_d156_10e_malformed_payloads_never_become_candles():
    bad_bodies = [
        {"status": "ok"},                                  # no values
        {"status": "ok", "values": "nope"},
        {"status": "ok", "values": [{"datetime": "2024-03-01 12:00:00"}]},  # no prices
        {"status": "ok", "values": [{"datetime": "not-a-date", "open": "1",
                                     "high": "1", "low": "1", "close": "1"}]},
        {"status": "ok", "values": [{"datetime": "2024-03-01 12:00:00", "open": "x",
                                     "high": "1", "low": "1", "close": "1"}]},
    ]
    for body in bad_bodies:
        with _provider(lambda _r, b=body: httpx.Response(200, json=b)) as provider:
            with pytest.raises((CrossAssetDataInvalid, CrossAssetDataUnavailable)):
                provider.fetch_candles(instrument="EURUSD", timeframe="H1")


def test_d156_10f_out_of_order_page_is_rejected_not_sorted():
    rows = [
        {"datetime": "2024-03-01 13:00:00", "open": "1", "high": "1", "low": "1", "close": "1"},
        {"datetime": "2024-03-01 12:00:00", "open": "1", "high": "1", "low": "1", "close": "1"},
    ]
    with _provider(lambda _r: httpx.Response(200, json=_values_payload(rows))) as provider:
        with pytest.raises(CrossAssetDataInvalid):
            provider.fetch_candles(instrument="EURUSD", timeframe="H1")


def test_d156_10g_credential_never_appears_in_an_error_message():
    secret = "super-secret-key-9999"

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text=secret)

    with _provider(handler, key=secret) as provider:
        with pytest.raises(CrossAssetDataUnavailable) as excinfo:
            provider.fetch_candles(instrument="EURUSD", timeframe="H1")
    assert secret not in str(excinfo.value)


def test_d156_10h_catalog_status_tracks_credential_presence():
    without = build_catalog(settings=_settings(None))
    assert {e.data_status for e in without.instruments} == {
        CrossAssetDataStatus.PROVIDER_NOT_AVAILABLE
    }

    with_key = build_catalog(settings=_settings("k"))
    configured = {
        e.instrument
        for e in with_key.instruments
        if e.data_status is CrossAssetDataStatus.PROVIDER_CONFIGURED
    }
    assert configured == set(EXPECTED_UNIVERSE["FOREX"] + ("XAUUSD",))
    # a credential can never connect an instrument with no frozen ticker
    for entry in with_key.instruments:
        if entry.instrument in EXPECTED_UNIVERSE["ENERGY"] + EXPECTED_UNIVERSE["INDEX"]:
            assert entry.data_status is CrossAssetDataStatus.PROVIDER_NOT_AVAILABLE
        # market availability is independent of data status
        assert entry.market_available is True
