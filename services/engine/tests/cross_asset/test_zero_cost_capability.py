"""D159 zero-cost cross-asset capability layer — offline only.

Every provider here is a mocked `httpx` transport. No live request is made
by this module, and no paid plan is referenced anywhere.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.cross_asset import CANONICAL_INSTRUMENTS, AssetClass, CrossAssetCandle
from app.cross_asset.alpha_vantage import AlphaVantageCrossAssetProvider
from app.cross_asset.capability import (
    ALPHA_VANTAGE_CANDIDATES,
    FMP_INDEX_CANDIDATES,
    FORBIDDEN_INDEX_SUBSTITUTES,
    PROBE_PLAN,
    TWELVE_DATA_CANDIDATES,
    CapabilityStatus,
    DataKind,
)
from app.cross_asset.errors import (
    CrossAssetDataInvalid,
    CrossAssetEntitlementUnavailable,
    CrossAssetProviderNotConfigured,
    CrossAssetRateLimited,
    UnsupportedInstrument,
)
from app.cross_asset.fmp import FmpIndexProvider
from app.cross_asset.preflight import run_free_preflight
from app.cross_asset.providers import PROVIDER_MAPPINGS
from app.cross_asset.quotes import ProviderQuote, QuoteKind, ReferenceSeriesPoint
from app.cross_asset.settings import CrossAssetSettings
from app.cross_asset.twelve_data import TwelveDataCrossAssetProvider

FIXED_NOW = datetime(2024, 3, 2, tzinfo=UTC)


def _settings(**keys) -> CrossAssetSettings:
    return CrossAssetSettings(
        twelve_data_base_url="https://td.invalid",
        alpha_vantage_base_url="https://av.invalid",
        fmp_base_url="https://fmp.invalid",
        twelve_data_api_key=_secret(keys.get("td")),
        alpha_vantage_api_key=_secret(keys.get("av")),
        fmp_api_key=_secret(keys.get("fmp")),
    )


def _secret(value):
    return SecretStr(value) if value is not None else None


class Counter:
    """Counts requests so budget assertions are mechanical."""

    def __init__(self, handler):
        self.handler = handler
        self.count = 0
        self.urls: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.count += 1
        self.urls.append(str(request.url))
        return self.handler(request)


def _client(counter, base: str) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(counter), base_url=base)


def _boom(_request: httpx.Request) -> httpx.Response:  # pragma: no cover - guard
    raise AssertionError("no request may be made")


# ===== registries ==========================================================


def test_d159_01_candidate_registries_are_exact():
    assert dict(TWELVE_DATA_CANDIDATES) == {
        "EURUSD": "EUR/USD", "GBPUSD": "GBP/USD",
        "USDJPY": "USD/JPY", "AUDUSD": "AUD/USD",
        "XAUUSD": "XAU/USD", "XAGUSD": "XAG/USD",
        "WTIUSD": "WTI/USD", "BRENTUSD": "XBR/USD",
    }
    assert dict(ALPHA_VANTAGE_CANDIDATES) == {
        "XAUUSD": "XAU", "XAGUSD": "XAG", "WTIUSD": "WTI", "BRENTUSD": "BRENT",
    }
    assert dict(FMP_INDEX_CANDIDATES) == {
        "SPX": "^GSPC", "NDX": "^NDX", "DJI": "^DJI", "DAX40": "^GDAXI",
    }
    for registry in (TWELVE_DATA_CANDIDATES, ALPHA_VANTAGE_CANDIDATES,
                     FMP_INDEX_CANDIDATES):
        assert set(registry).issubset(set(CANONICAL_INSTRUMENTS))
        with pytest.raises(TypeError):
            registry["FAKE"] = "X"  # type: ignore[index]


def test_d159_02_candidate_is_not_an_accepted_mapping():
    """A probe candidate must never leak into the accepted production
    mapping, which is what a live fetch trusts."""
    for instrument in ("XAUUSD", "XAGUSD", "WTIUSD", "BRENTUSD",
                       "SPX", "NDX", "DJI", "DAX40"):
        assert instrument in (
            set(TWELVE_DATA_CANDIDATES) | set(FMP_INDEX_CANDIDATES)
            | set(ALPHA_VANTAGE_CANDIDATES)
        )
    # energy + index accepted mappings stay unresolved after D159
    for instrument in ("WTIUSD", "BRENTUSD", "SPX", "NDX", "DJI", "DAX40"):
        assert PROVIDER_MAPPINGS[instrument].provider is None
        assert PROVIDER_MAPPINGS[instrument].provider_ticker is None


def test_d159_03_no_etf_or_future_substitute_anywhere():
    candidates = (
        set(TWELVE_DATA_CANDIDATES.values())
        | set(ALPHA_VANTAGE_CANDIDATES.values())
        | set(FMP_INDEX_CANDIDATES.values())
    )
    assert candidates.isdisjoint(FORBIDDEN_INDEX_SUBSTITUTES)
    for index in ("SPX", "NDX", "DJI", "DAX40"):
        assert FMP_INDEX_CANDIDATES[index].startswith("^")


def test_d159_04_probe_plan_is_budgeted_and_closed():
    assert len(PROBE_PLAN) == 18
    by_provider = {}
    for probe in PROBE_PLAN:
        by_provider.setdefault(probe.provider, []).append(probe)
    assert len(by_provider["TWELVE_DATA"]) == 8     # one per candidate
    assert len(by_provider["FMP"]) == 4             # one per index
    assert len(by_provider["ALPHA_VANTAGE"]) == 6
    # one probe per (provider, instrument, data kind) -- no duplicates
    keys = [(p.provider, p.instrument, p.data_kind) for p in PROBE_PLAN]
    assert len(keys) == len(set(keys))
    # FMP claims D1 only; no intraday claim for a cash index
    assert all(p.data_kind is DataKind.D1_CANDLES for p in by_provider["FMP"])


def test_d159_05_no_arbitrary_ticker_passthrough():
    provider = TwelveDataCrossAssetProvider(
        _settings(td="k"), client=_client(Counter(_boom), "https://td.invalid")
    )
    with provider:
        for bad in ("EUR/USD", "SPY", "DOGEUSDT", "", "ANY/THING"):
            with pytest.raises(UnsupportedInstrument):
                provider.probe_candidate(instrument=bad, timeframe="M15")


# ===== honest data types ===================================================


def test_d159_06_quote_is_not_a_candle():
    quote = ProviderQuote(
        provider="ALPHA_VANTAGE", instrument="XAUUSD", kind=QuoteKind.SPOT,
        price=Decimal("2000.12"), as_of=datetime(2024, 3, 1, 12, tzinfo=UTC),
    )
    assert not isinstance(quote, CrossAssetCandle)
    for field in ("open", "high", "low", "close", "timeframe", "volume"):
        assert field not in quote.model_dump()


def test_d159_07_reference_point_is_not_a_candle():
    point = ReferenceSeriesPoint(
        provider="ALPHA_VANTAGE", instrument="WTIUSD",
        observed_on=date(2024, 3, 1), value=Decimal("78.42"),
    )
    assert not isinstance(point, CrossAssetCandle)
    dumped = point.model_dump()
    for field in ("open", "high", "low", "close", "timeframe", "volume"):
        assert field not in dumped
    # a date, deliberately -- a daily benchmark has no verified instant
    assert isinstance(point.observed_on, date)
    assert not isinstance(point.observed_on, datetime)


def test_d159_08_quote_and_point_reject_non_canonical_and_bad_values():
    for bad in ("BTCUSDT", "SPY", "NOPE"):
        with pytest.raises(ValidationError):
            ReferenceSeriesPoint(provider="X", instrument=bad,
                                 observed_on=date(2024, 3, 1), value=Decimal("1"))
    for bad in (Decimal("0"), Decimal("-1"), Decimal("NaN")):
        with pytest.raises(ValidationError):
            ReferenceSeriesPoint(provider="X", instrument="WTIUSD",
                                 observed_on=date(2024, 3, 1), value=bad)
    with pytest.raises(ValidationError):  # naive as_of
        ProviderQuote(provider="X", instrument="XAUUSD", kind=QuoteKind.SPOT,
                      price=Decimal("1"), as_of=datetime(2024, 3, 1, 12))


# ===== Alpha Vantage =======================================================


def _av(handler, key="k"):
    counter = Counter(handler)
    provider = AlphaVantageCrossAssetProvider(
        _settings(av=key), client=_client(counter, "https://av.invalid")
    )
    return provider, counter


def test_d159_09_crude_value_never_becomes_a_candle():
    body = {"name": "Crude Oil WTI", "data": [
        {"date": "2024-03-01", "value": "78.42"},
        {"date": "2024-02-29", "value": "78.10"},
    ]}
    provider, counter = _av(lambda _r: httpx.Response(200, json=body))
    with provider:
        points = provider.fetch_crude_daily(instrument="WTIUSD")
    assert counter.count == 1
    assert all(isinstance(p, ReferenceSeriesPoint) for p in points)
    assert not any(isinstance(p, CrossAssetCandle) for p in points)
    assert points[0].value == Decimal("78.42")   # exact decimal fidelity
    assert str(points[0].value) == "78.42"


def test_d159_10_crude_non_publication_marker_is_skipped_not_carried():
    body = {"data": [
        {"date": "2024-03-01", "value": "."},
        {"date": "2024-02-29", "value": "78.10"},
    ]}
    provider, _ = _av(lambda _r: httpx.Response(200, json=body))
    with provider:
        points = provider.fetch_crude_daily(instrument="WTIUSD")
    assert [str(p.observed_on) for p in points] == ["2024-02-29"]


def test_d159_11_metal_daily_gives_candles_only_with_full_ohlc():
    full = {"Time Series FX (Daily)": {"2024-03-01": {
        "1. open": "2000.0", "2. high": "2010.0",
        "3. low": "1990.0", "4. close": "2005.0"}}}
    provider, _ = _av(lambda _r: httpx.Response(200, json=full))
    with provider:
        candles, points = provider.fetch_metal_daily(instrument="XAUUSD")
    assert len(candles) == 1 and points == ()
    assert candles[0].volume is None          # never fabricated
    assert candles[0].timeframe == "D1"
    assert candles[0].open_time == datetime(2024, 3, 1, tzinfo=UTC)

    close_only = {"Time Series FX (Daily)": {"2024-03-01": {"4. close": "2005.0"}}}
    provider, _ = _av(lambda _r: httpx.Response(200, json=close_only))
    with provider:
        candles, points = provider.fetch_metal_daily(instrument="XAUUSD")
    # the close is NOT widened into open==high==low==close
    assert candles == ()
    assert len(points) == 1 and isinstance(points[0], ReferenceSeriesPoint)


def test_d159_12_metal_spot_identity_is_checked():
    wrong = {"Realtime Currency Exchange Rate": {
        "1. From_Currency Code": "XAG", "5. Exchange Rate": "24.10",
        "6. Last Refreshed": "2024-03-01 12:00:00"}}
    provider, _ = _av(lambda _r: httpx.Response(200, json=wrong))
    with provider:
        with pytest.raises(CrossAssetDataInvalid):
            provider.fetch_metal_spot(instrument="XAUUSD")   # asked for gold


def test_d159_13_alpha_vantage_inband_refusals_are_typed():
    cases = [
        ({"Note": "Thank you for using Alpha Vantage! Our standard API call "
                  "frequency is 25 requests per day."}, CrossAssetRateLimited),
        ({"Information": "This is a premium endpoint. Please subscribe."},
         CrossAssetEntitlementUnavailable),
    ]
    for body, expected in cases:
        provider, counter = _av(lambda _r, b=body: httpx.Response(200, json=b))
        with provider:
            with pytest.raises(expected):
                provider.fetch_crude_daily(instrument="WTIUSD")
        assert counter.count == 1    # no retry


def test_d159_14_alpha_vantage_never_leaks_the_key_or_body():
    secret = "av-secret-key-0001"
    body = {"Error Message": f"bad key {secret}"}
    provider, _ = _av(lambda _r: httpx.Response(200, json=body), key=secret)
    with provider:
        with pytest.raises(Exception) as excinfo:
            provider.fetch_crude_daily(instrument="WTIUSD")
    message = str(excinfo.value)
    assert secret not in message
    assert "bad key" not in message


def test_d159_15_missing_alpha_vantage_credential_makes_zero_requests():
    counter = Counter(_boom)
    provider = AlphaVantageCrossAssetProvider(
        _settings(av=None), client=_client(counter, "https://av.invalid")
    )
    with provider:
        with pytest.raises(CrossAssetProviderNotConfigured):
            provider.fetch_crude_daily(instrument="WTIUSD")
    assert counter.count == 0


def test_d159_16_alpha_vantage_rejects_non_metal_for_metal_capabilities():
    provider, counter = _av(_boom)
    with provider:
        for instrument in ("EURUSD", "SPX", "WTIUSD"):
            with pytest.raises(CrossAssetProviderNotConfigured):
                provider.fetch_metal_spot(instrument=instrument)
    assert counter.count == 0


# ===== FMP =================================================================


def _fmp(handler, key="k"):
    counter = Counter(handler)
    provider = FmpIndexProvider(
        _settings(fmp=key), client=_client(counter, "https://fmp.invalid")
    )
    return provider, counter


def _fmp_body(symbol="^GSPC", **over):
    row = {"date": "2024-03-01", "open": 5000.1, "high": 5050.2,
           "low": 4990.3, "close": 5040.4, "volume": 123456789}
    row.update(over)
    return {"symbol": symbol, "historical": [row]}


def test_d159_17_index_volume_is_discarded_not_attached():
    provider, counter = _fmp(lambda _r: httpx.Response(200, json=_fmp_body()))
    with provider:
        candles = provider.fetch_index_daily(instrument="SPX")
    assert counter.count == 1
    assert len(candles) == 1
    # the vendor sent a volume; a cash index has none, so it is dropped
    assert candles[0].volume is None
    assert candles[0].timeframe == "D1"
    assert candles[0].asset_class is AssetClass.INDEX


def test_d159_18_index_close_only_row_is_rejected_not_widened():
    body = {"symbol": "^GSPC", "historical": [{"date": "2024-03-01", "close": 5040.4}]}
    provider, _ = _fmp(lambda _r: httpx.Response(200, json=body))
    with provider:
        with pytest.raises(CrossAssetDataInvalid):
            provider.fetch_index_daily(instrument="SPX")


def test_d159_19_index_symbol_mismatch_is_rejected():
    """A vendor redirect from ^GSPC to SPY must never pass as the index."""
    provider, _ = _fmp(lambda _r: httpx.Response(200, json=_fmp_body(symbol="SPY")))
    with provider:
        with pytest.raises(CrossAssetDataInvalid):
            provider.fetch_index_daily(instrument="SPX")


def test_d159_20_fmp_status_codes_are_typed():
    for status, expected in ((401, CrossAssetEntitlementUnavailable),
                             (403, CrossAssetEntitlementUnavailable),
                             (429, CrossAssetRateLimited)):
        provider, counter = _fmp(lambda _r, s=status: httpx.Response(s, json={}))
        with provider:
            with pytest.raises(expected):
                provider.fetch_index_daily(instrument="SPX")
        assert counter.count == 1   # no retry


def test_d159_21_fmp_rejects_non_index_and_missing_credential():
    provider, counter = _fmp(_boom)
    with provider:
        for instrument in ("EURUSD", "XAUUSD", "WTIUSD"):
            with pytest.raises(CrossAssetProviderNotConfigured):
                provider.fetch_index_daily(instrument=instrument)
    assert counter.count == 0

    counter = Counter(_boom)
    unconfigured = FmpIndexProvider(
        _settings(fmp=None), client=_client(counter, "https://fmp.invalid")
    )
    with unconfigured:
        with pytest.raises(CrossAssetProviderNotConfigured):
            unconfigured.fetch_index_daily(instrument="SPX")
    assert counter.count == 0


def test_d159_22_fmp_decimal_fidelity_from_json_numbers():
    provider, _ = _fmp(lambda _r: httpx.Response(200, json=_fmp_body(close=5040.45)))
    with provider:
        candle = provider.fetch_index_daily(instrument="SPX")[0]
    assert candle.close == Decimal("5040.45")
    assert isinstance(candle.close, Decimal)


# ===== Twelve Data candidate probe =========================================


def _td(handler, key="k"):
    counter = Counter(handler)
    provider = TwelveDataCrossAssetProvider(
        _settings(td=key), client=_client(counter, "https://td.invalid"),
        clock=lambda: FIXED_NOW,
    )
    return provider, counter


def test_d159_23_probe_uses_the_candidate_ticker_and_one_request():
    body = {"status": "ok", "values": [
        {"datetime": "2024-03-01 12:00:00", "open": "1", "high": "1",
         "low": "1", "close": "1"}]}
    provider, counter = _td(lambda _r: httpx.Response(200, json=body))
    with provider:
        candles = provider.probe_candidate(instrument="XAUUSD", timeframe="M15")
    assert counter.count == 1
    assert "XAU%2FUSD" in counter.urls[0] or "XAU/USD" in counter.urls[0]
    assert candles[0].instrument == "XAUUSD"     # canonical identity kept
    assert candles[0].volume is None


def test_d159_24_probe_entitlement_refusal_is_typed_not_an_upgrade():
    body = {"status": "error", "code": 403, "message": "plan"}
    provider, counter = _td(lambda _r: httpx.Response(200, json=body))
    with provider:
        with pytest.raises(CrossAssetEntitlementUnavailable):
            provider.probe_candidate(instrument="WTIUSD", timeframe="M15")
    assert counter.count == 1


def test_d159_25_probe_rate_limit_is_typed():
    body = {"status": "error", "code": 429, "message": "limit"}
    provider, _ = _td(lambda _r: httpx.Response(200, json=body))
    with provider:
        with pytest.raises(CrossAssetRateLimited):
            provider.probe_candidate(instrument="EURUSD", timeframe="M15")


def test_d159_26_probe_without_credential_makes_zero_requests():
    counter = Counter(_boom)
    provider = TwelveDataCrossAssetProvider(
        _settings(td=None), client=_client(counter, "https://td.invalid"),
        clock=lambda: FIXED_NOW,
    )
    with provider:
        with pytest.raises(CrossAssetProviderNotConfigured):
            provider.probe_candidate(instrument="EURUSD", timeframe="M15")
    assert counter.count == 0


def test_d159_27_probe_reuses_the_accepted_parser_invariants():
    """A probe must not accept data the production path would reject."""
    bad = {"status": "ok", "values": [
        {"datetime": "2024-03-01 12:00:00", "open": "1", "high": "0.5",
         "low": "1.5", "close": "1"}]}   # high < low
    provider, _ = _td(lambda _r: httpx.Response(200, json=bad))
    with provider:
        with pytest.raises(CrossAssetDataInvalid):
            provider.probe_candidate(instrument="EURUSD", timeframe="M15")


# ===== preflight orchestration =============================================


class FakeTd:
    def __init__(self, outcome):
        self.outcome = outcome
        self.calls = 0

    def probe_candidate(self, *, instrument, timeframe, limit=5):
        self.calls += 1
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return (_candle(instrument),)

    def close(self):
        pass


def _candle(instrument):
    spec = CANONICAL_INSTRUMENTS[instrument]
    return CrossAssetCandle(
        provider="TWELVE_DATA", instrument=instrument,
        asset_class=spec.asset_class, timeframe="M15",
        open_time=datetime(2024, 3, 1, 12, tzinfo=UTC),
        open=Decimal("1"), high=Decimal("1"), low=Decimal("1"), close=Decimal("1"),
        is_closed=True,
    )


def test_d159_28_missing_credential_means_zero_calls_for_that_provider():
    td = FakeTd(None)
    report = run_free_preflight(
        settings=_settings(av=None, fmp=None),   # no credentials at all
        twelve_data_factory=lambda: td,
    )
    assert td.calls == 0
    assert report.total_requests == 0
    assert {r.status for r in report} == {CapabilityStatus.CREDENTIAL_MISSING}
    assert all(r.sample_count == 0 for r in report)


def test_d159_29_one_missing_provider_does_not_block_another():
    td = FakeTd(None)
    report = run_free_preflight(
        settings=_settings(td="k"),              # only Twelve Data configured
        twelve_data_factory=lambda: td,
    )
    assert td.calls == 8                          # exactly one per candidate
    assert report.requests_by_provider["TWELVE_DATA"] == 8
    assert report.requests_by_provider["ALPHA_VANTAGE"] == 0
    assert report.requests_by_provider["FMP"] == 0

    td_results = [r for r in report if r.provider == "TWELVE_DATA"]
    assert all(r.status is CapabilityStatus.PASS for r in td_results)
    others = [r for r in report if r.provider != "TWELVE_DATA"]
    assert all(r.status is CapabilityStatus.CREDENTIAL_MISSING for r in others)


def test_d159_30_entitlement_refusal_is_recorded_not_bypassed():
    td = FakeTd(CrossAssetEntitlementUnavailable("nope"))
    report = run_free_preflight(
        settings=_settings(td="k"), twelve_data_factory=lambda: td
    )
    td_results = [r for r in report if r.provider == "TWELVE_DATA"]
    assert all(
        r.status is CapabilityStatus.ENTITLEMENT_UNAVAILABLE for r in td_results
    )
    assert all("free tier" in (r.note or "") for r in td_results)
    # still exactly one request each -- a refusal never triggers a retry
    assert td.calls == 8


def test_d159_31_results_carry_no_price_or_payload():
    td = FakeTd(None)
    report = run_free_preflight(
        settings=_settings(td="k"), twelve_data_factory=lambda: td
    )
    for result in report:
        dumped = result.model_dump()
        assert set(dumped) == {
            "provider", "instrument", "data_kind", "status",
            "sample_count", "latest_observation", "note",
        }
        for field in ("price", "open", "close", "value", "payload", "url",
                      "apikey", "api_key"):
            assert field not in dumped


def test_d159_32_capability_is_recorded_per_timeframe_not_generalized():
    td = FakeTd(None)
    report = run_free_preflight(
        settings=_settings(td="k"), twelve_data_factory=lambda: td
    )
    passing = [r for r in report if r.status is CapabilityStatus.PASS]
    assert passing
    for result in passing:
        assert result.data_kind is DataKind.INTRADAY_CANDLES
        # one M15 response must not be read as "all seven timeframes"
        assert "M15 only" in (result.note or "")
        assert "other timeframes are not implied" in (result.note or "")


def test_d159_33_canonical_timeframes_are_not_narrowed_by_capability():
    """Product support and provider capability stay separate concepts."""
    from app.cross_asset import CROSS_ASSET_TIMEFRAMES
    assert CROSS_ASSET_TIMEFRAMES == ("M1", "M5", "M15", "M30", "H1", "H4", "D1")
    for spec in CANONICAL_INSTRUMENTS.values():
        assert spec.instrument in CANONICAL_INSTRUMENTS


# ===== accepted stack untouched ============================================


def test_d159_34_accepted_crypto_universe_untouched():
    from app.market_data.symbols import SUPPORTED_SYMBOLS
    assert SUPPORTED_SYMBOLS == frozenset(
        {"BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"}
    )
    assert SUPPORTED_SYMBOLS.isdisjoint(set(CANONICAL_INSTRUMENTS))


def test_d159_35_accepted_d157_candle_invariants_unchanged():
    spec = CANONICAL_INSTRUMENTS["SPX"]
    with pytest.raises(ValidationError):      # index volume still forbidden
        CrossAssetCandle(
            provider="FMP", instrument="SPX", asset_class=spec.asset_class,
            timeframe="D1", open_time=datetime(2024, 3, 1, tzinfo=UTC),
            open=Decimal("1"), high=Decimal("1"), low=Decimal("1"),
            close=Decimal("1"), volume=Decimal("1"), is_closed=True,
        )
    with pytest.raises(ValidationError):      # non-UTC still rejected
        CrossAssetCandle(
            provider="FMP", instrument="SPX", asset_class=spec.asset_class,
            timeframe="D1",
            open_time=datetime(2024, 3, 1, tzinfo=__import__("datetime").timezone(
                timedelta(hours=2))),
            open=Decimal("1"), high=Decimal("1"), low=Decimal("1"),
            close=Decimal("1"), is_closed=True,
        )


class FakeAv:
    """Serves the three Alpha Vantage shapes, counting calls."""

    def __init__(self):
        self.calls = 0

    def fetch_metal_spot(self, *, instrument):
        self.calls += 1
        return ProviderQuote(
            provider="ALPHA_VANTAGE", instrument=instrument, kind=QuoteKind.SPOT,
            price=Decimal("2000"), as_of=datetime(2024, 3, 1, 12, tzinfo=UTC),
        )

    def fetch_metal_daily(self, *, instrument, limit=5):
        self.calls += 1
        # close-only: no OHLC supplied, so no candle may be claimed
        return (), (ReferenceSeriesPoint(
            provider="ALPHA_VANTAGE", instrument=instrument,
            observed_on=date(2024, 3, 1), value=Decimal("2005"),
        ),)

    def fetch_crude_daily(self, *, instrument, limit=5):
        self.calls += 1
        return (ReferenceSeriesPoint(
            provider="ALPHA_VANTAGE", instrument=instrument,
            observed_on=date(2024, 3, 1), value=Decimal("78.42"),
        ),)

    def close(self):
        pass


def test_d159_36_preflight_reports_the_honest_data_kind_per_shape():
    av = FakeAv()
    report = run_free_preflight(
        settings=_settings(av="k"), alpha_vantage_factory=lambda: av
    )
    assert av.calls == 6                     # one request per AV probe
    assert report.requests_by_provider["ALPHA_VANTAGE"] == 6

    by_key = {(r.instrument, r.data_kind): r for r in report
              if r.provider == "ALPHA_VANTAGE"}

    # crude: a published value, recorded as DAILY_REFERENCE -- never a candle
    for instrument in ("WTIUSD", "BRENTUSD"):
        result = by_key[(instrument, DataKind.DAILY_REFERENCE)]
        assert result.status is CapabilityStatus.PASS
        assert "never widened into OHLC" in (result.note or "")
        assert (instrument, DataKind.D1_CANDLES) not in by_key
        assert (instrument, DataKind.INTRADAY_CANDLES) not in by_key

    # metals daily probed as D1_CANDLES but served close-only -> the
    # recorded capability degrades to DAILY_REFERENCE, not a fake candle
    for instrument in ("XAUUSD", "XAGUSD"):
        assert (instrument, DataKind.D1_CANDLES) not in by_key
        degraded = by_key[(instrument, DataKind.DAILY_REFERENCE)]
        assert degraded.status is CapabilityStatus.PASS
        assert "no OHLC supplied" in (degraded.note or "")
        spot = by_key[(instrument, DataKind.SPOT_QUOTE)]
        assert spot.status is CapabilityStatus.PASS
        assert "not a candle" in (spot.note or "")


def test_d159_37_metal_daily_with_real_ohlc_is_recorded_as_d1_candles():
    class FullOhlcAv(FakeAv):
        def fetch_metal_daily(self, *, instrument, limit=5):
            self.calls += 1
            spec = CANONICAL_INSTRUMENTS[instrument]
            return (CrossAssetCandle(
                provider="ALPHA_VANTAGE", instrument=instrument,
                asset_class=spec.asset_class, timeframe="D1",
                open_time=datetime(2024, 3, 1, tzinfo=UTC),
                open=Decimal("2000"), high=Decimal("2010"),
                low=Decimal("1990"), close=Decimal("2005"), is_closed=True,
            ),), ()

    report = run_free_preflight(
        settings=_settings(av="k"), alpha_vantage_factory=FullOhlcAv
    )
    by_key = {(r.instrument, r.data_kind): r for r in report}
    for instrument in ("XAUUSD", "XAGUSD"):
        result = by_key[(instrument, DataKind.D1_CANDLES)]
        assert result.status is CapabilityStatus.PASS
        assert "D1 only" in (result.note or "")


def test_d159_38_verified_capabilities_record_only_live_evidence():
    """Verification comes from a real request, never from configuration,
    documentation or the candidate registry."""
    from app.cross_asset import VERIFIED_CAPABILITIES, verified_capabilities_for

    assert set(VERIFIED_CAPABILITIES) == set(CANONICAL_INSTRUMENTS)
    # D159 proved exactly two capabilities, both reference-only.
    verified = {k: v for k, v in VERIFIED_CAPABILITIES.items() if v}
    assert verified == {
        "WTIUSD": (DataKind.DAILY_REFERENCE,),
        "BRENTUSD": (DataKind.DAILY_REFERENCE,),
    }
    # A candidate registry entry is NOT evidence.
    for instrument in TWELVE_DATA_CANDIDATES:
        if instrument not in verified:
            assert verified_capabilities_for(instrument) == ()
    for instrument in FMP_INDEX_CANDIDATES:
        assert verified_capabilities_for(instrument) == ()
    # No candle capability was proven anywhere in D159.
    for kinds in VERIFIED_CAPABILITIES.values():
        assert DataKind.INTRADAY_CANDLES not in kinds
        assert DataKind.D1_CANDLES not in kinds
