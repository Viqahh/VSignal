"""D160 external-review hardening regressions — offline only.

Every provider is a mocked `httpx` transport. **No live provider request
is made by this module, or anywhere else in D160.**
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.cross_asset import (
    CANONICAL_INSTRUMENTS,
    CROSS_ASSET_TIMEFRAMES,
    VERIFIED_CAPABILITIES,
    CapabilityEvidence,
    CrossAssetCandle,
    DailyOhlcBar,
    DataKind,
    EvidenceScope,
    build_catalog,
)
from app.cross_asset.alpha_vantage import AlphaVantageCrossAssetProvider
from app.cross_asset.capability import (
    FMP_INDEX_CANDIDATES,
    FORBIDDEN_INDEX_SUBSTITUTES,
    PROBE_PLAN,
    TWELVE_DATA_CANDIDATES,
)
from app.cross_asset.errors import CrossAssetDataInvalid
from app.cross_asset.fmp import FmpIndexProvider
from app.cross_asset.quotes import ProviderQuote, ReferenceSeriesPoint
from app.cross_asset.settings import CrossAssetSettings


class Recorder:
    """Captures every request so exact path/query can be asserted."""

    def __init__(self, response_factory):
        self.response_factory = response_factory
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.response_factory(request)

    @property
    def paths(self) -> list[str]:
        return [urlparse(str(r.url)).path for r in self.requests]

    def query(self, index: int = 0) -> dict[str, list[str]]:
        return parse_qs(urlparse(str(self.requests[index].url)).query)

    @property
    def functions(self) -> list[str]:
        return [q for r in self.requests
                for q in parse_qs(urlparse(str(r.url)).query).get("function", [])]


def _settings(**keys) -> CrossAssetSettings:
    return CrossAssetSettings(
        _env_file=None,
        twelve_data_base_url="https://td.invalid",
        alpha_vantage_base_url="https://av.invalid",
        fmp_base_url="https://fmp.invalid",
        alpha_vantage_api_key=SecretStr(keys.get("av") or "k"),
        fmp_api_key=SecretStr(keys.get("fmp") or "k"),
    )


def _av(response_factory):
    rec = Recorder(response_factory)
    provider = AlphaVantageCrossAssetProvider(
        _settings(),
        client=httpx.Client(
            transport=httpx.MockTransport(rec), base_url="https://av.invalid"
        ),
    )
    return provider, rec


def _fmp(response_factory):
    rec = Recorder(response_factory)
    provider = FmpIndexProvider(
        _settings(),
        client=httpx.Client(
            transport=httpx.MockTransport(rec), base_url="https://fmp.invalid"
        ),
    )
    return provider, rec


SPOT_BODY = {"symbol": "XAU", "data": [
    {"timestamp": "2024-03-01 12:00:00", "price": "2000.55"}]}
HISTORY_BODY = {"symbol": "XAU", "data": [
    {"date": "2024-03-01", "value": "2005.25"},
    {"date": "2024-02-29", "value": "1998.10"}]}


# ===== FINDING 1 — correct Alpha Vantage commodity APIs ====================


def test_d160_01_metal_spot_uses_gold_silver_spot_exactly():
    provider, rec = _av(lambda _r: httpx.Response(200, json=SPOT_BODY))
    with provider:
        quote = provider.fetch_metal_spot(instrument="XAUUSD")

    assert len(rec.requests) == 1
    assert rec.paths == ["/query"]
    query = rec.query()
    assert query["function"] == ["GOLD_SILVER_SPOT"]
    assert query["symbol"] == ["XAU"]
    # the FX surface is never used for a metal
    assert "from_currency" not in query and "to_currency" not in query

    assert isinstance(quote, ProviderQuote)
    assert quote.instrument == "XAUUSD"
    assert quote.price == Decimal("2000.55")


def test_d160_02_metal_history_uses_gold_silver_history_exactly():
    silver = {**HISTORY_BODY, "symbol": "XAG"}
    provider, rec = _av(lambda _r: httpx.Response(200, json=silver))
    with provider:
        points = provider.fetch_metal_daily(instrument="XAGUSD")

    query = rec.query()
    assert query["function"] == ["GOLD_SILVER_HISTORY"]
    assert query["symbol"] == ["XAG"]
    assert query["interval"] == ["daily"]
    assert "from_symbol" not in query and "to_symbol" not in query
    assert all(isinstance(p, ReferenceSeriesPoint) for p in points)


@pytest.mark.parametrize("forbidden", ["CURRENCY_EXCHANGE_RATE", "FX_DAILY"])
def test_d160_03_metals_never_call_an_fx_function(forbidden: str):
    """Gold is a commodity, not a currency pair. Routing it through the FX
    surface reads a different product's contract."""
    for factory, body in (
        (lambda p: p.fetch_metal_spot(instrument="XAUUSD"), SPOT_BODY),
        (lambda p: p.fetch_metal_daily(instrument="XAUUSD"), HISTORY_BODY),
    ):
        provider, rec = _av(lambda _r, b=body: httpx.Response(200, json=b))
        with provider:
            factory(provider)
        assert forbidden not in rec.functions


def test_d160_04_metal_history_never_yields_a_candle():
    """Even a row carrying OHLC-looking fields stays a reference point:
    this endpoint is a close/reference series, not a verified OHLC feed."""
    rich = {"symbol": "XAU", "data": [{
        "date": "2024-03-01", "value": "2005.0",
        "open": "2000.0", "high": "2010.0", "low": "1990.0", "close": "2005.0",
    }]}
    provider, _ = _av(lambda _r: httpx.Response(200, json=rich))
    with provider:
        points = provider.fetch_metal_daily(instrument="XAUUSD")

    for point in points:
        assert isinstance(point, ReferenceSeriesPoint)
        assert not isinstance(point, (CrossAssetCandle, DailyOhlcBar))
        dumped = point.model_dump()
        for field in ("open", "high", "low", "close", "timeframe", "open_time"):
            assert field not in dumped


def test_d160_05_metal_symbol_mismatch_is_rejected():
    wrong = {"symbol": "XAG", "data": [{"date": "2024-03-01", "value": "1"}]}
    provider, _ = _av(lambda _r: httpx.Response(200, json=wrong))
    with provider:
        with pytest.raises(CrossAssetDataInvalid):
            provider.fetch_metal_daily(instrument="XAUUSD")


# ===== FINDING 2 — date-only data stays date-only ==========================


def test_d160_06_reference_points_keep_a_date_not_an_instant():
    provider, _ = _av(lambda _r: httpx.Response(200, json=HISTORY_BODY))
    with provider:
        points = provider.fetch_metal_daily(instrument="XAUUSD")
    for point in points:
        assert isinstance(point.observed_on, date)
        assert not isinstance(point.observed_on, datetime)
    assert points[0].observed_on == date(2024, 3, 1)


def test_d160_07_crude_points_keep_a_date():
    body = {"data": [{"date": "2024-03-01", "value": "78.42"}]}
    provider, _ = _av(lambda _r: httpx.Response(200, json=body))
    with provider:
        points = provider.fetch_crude_daily(instrument="WTIUSD")
    assert isinstance(points[0].observed_on, date)
    assert not isinstance(points[0].observed_on, datetime)


def test_d160_08_daily_ohlc_bar_is_not_a_candle_and_has_no_open_time():
    bar = DailyOhlcBar(
        provider="FMP", instrument="SPX", session_date=date(2024, 3, 1),
        open=Decimal("5000"), high=Decimal("5050"),
        low=Decimal("4990"), close=Decimal("5040"),
    )
    assert not isinstance(bar, CrossAssetCandle)
    dumped = bar.model_dump()
    assert "open_time" not in dumped and "timeframe" not in dumped
    assert isinstance(bar.session_date, date)
    assert not isinstance(bar.session_date, datetime)


def test_d160_09_daily_ohlc_bar_enforces_its_own_invariants():
    base = dict(provider="FMP", instrument="SPX", session_date=date(2024, 3, 1),
                open=Decimal("5000"), high=Decimal("5050"),
                low=Decimal("4990"), close=Decimal("5040"))
    for bad in (
        {"instrument": "BTCUSDT"}, {"instrument": "SPY"},
        {"high": Decimal("4000")},                       # high < low
        {"open": Decimal("9999")},                       # open above high
        {"close": Decimal("1")},                         # close below low
        {"close": Decimal("NaN")}, {"open": Decimal("Infinity")},
        {"volume": Decimal("1")},                        # index has no volume
    ):
        with pytest.raises(ValidationError):
            DailyOhlcBar(**{**base, **bad})


def test_d160_10_cross_asset_candle_was_not_weakened():
    spec = CANONICAL_INSTRUMENTS["SPX"]
    with pytest.raises(ValidationError):     # naive open_time still rejected
        CrossAssetCandle(
            provider="FMP", instrument="SPX", asset_class=spec.asset_class,
            timeframe="D1", open_time=datetime(2024, 3, 1),
            open=Decimal("1"), high=Decimal("1"), low=Decimal("1"),
            close=Decimal("1"), is_closed=True,
        )
    with pytest.raises(ValidationError):     # index volume still forbidden
        CrossAssetCandle(
            provider="FMP", instrument="SPX", asset_class=spec.asset_class,
            timeframe="D1", open_time=datetime(2024, 3, 1, tzinfo=UTC),
            open=Decimal("1"), high=Decimal("1"), low=Decimal("1"),
            close=Decimal("1"), volume=Decimal("1"), is_closed=True,
        )


# ===== FINDING 3 — FMP stable index endpoint ===============================


def _eod_rows(symbol="^GSPC"):
    return [{"symbol": symbol, "date": "2024-03-01", "open": 5000.1,
             "high": 5050.2, "low": 4990.3, "close": 5040.4, "volume": 123456}]


def test_d160_11_fmp_uses_the_stable_eod_full_endpoint_exactly():
    provider, rec = _fmp(lambda _r: httpx.Response(200, json=_eod_rows()))
    with provider:
        bars = provider.fetch_index_daily(instrument="SPX")

    assert len(rec.requests) == 1
    assert rec.paths == ["/stable/historical-price-eod/full"]
    query = rec.query()
    assert query["symbol"] == ["^GSPC"]
    # the legacy v3 path is gone
    assert "/api/v3/" not in str(rec.requests[0].url)
    assert "serietype" not in query
    assert len(bars) == 1


def test_d160_12_fmp_preserves_real_ohlc_and_drops_volume():
    provider, _ = _fmp(lambda _r: httpx.Response(200, json=_eod_rows()))
    with provider:
        bar = provider.fetch_index_daily(instrument="SPX")[0]
    assert (bar.open, bar.high, bar.low, bar.close) == (
        Decimal("5000.1"), Decimal("5050.2"), Decimal("4990.3"), Decimal("5040.4")
    )
    assert bar.volume is None
    assert bar.session_date == date(2024, 3, 1)


def test_d160_13_fmp_rejects_a_symbol_mismatch_in_row_or_envelope():
    provider, _ = _fmp(lambda _r: httpx.Response(200, json=_eod_rows(symbol="SPY")))
    with provider:
        with pytest.raises(CrossAssetDataInvalid):
            provider.fetch_index_daily(instrument="SPX")

    wrapped = {"symbol": "QQQ", "historical": _eod_rows(symbol="QQQ")}
    provider, _ = _fmp(lambda _r: httpx.Response(200, json=wrapped))
    with provider:
        with pytest.raises(CrossAssetDataInvalid):
            provider.fetch_index_daily(instrument="NDX")


def test_d160_14_fmp_requires_full_ohlc():
    close_only = [{"symbol": "^GSPC", "date": "2024-03-01", "close": 5040.4}]
    provider, _ = _fmp(lambda _r: httpx.Response(200, json=close_only))
    with provider:
        with pytest.raises(CrossAssetDataInvalid):
            provider.fetch_index_daily(instrument="SPX")


def test_d160_15_no_etf_or_future_substitution_survives():
    candidates = (
        set(TWELVE_DATA_CANDIDATES.values()) | set(FMP_INDEX_CANDIDATES.values())
    )
    assert candidates.isdisjoint(FORBIDDEN_INDEX_SUBSTITUTES)
    assert dict(FMP_INDEX_CANDIDATES) == {
        "SPX": "^GSPC", "NDX": "^NDX", "DJI": "^DJI", "DAX40": "^GDAXI",
    }


# ===== FINDING 4 — evidence keeps provider + timeframe =====================


def test_d160_16_evidence_records_keep_provider_and_timeframe():
    for records in VERIFIED_CAPABILITIES.values():
        for record in records:
            assert isinstance(record, CapabilityEvidence)
            assert record.provider
            # One scope per way a capability came to be believed, and the
            # owner's own authorized broker capture is not a vendor preflight.
            assert record.scope is (
                EvidenceScope.AUTHORIZED_BROKER_CAPTURE
                if record.provider == "MT5_BROKER"
                else EvidenceScope.CONTROLLED_PREFLIGHT
            )
            assert record.verified_in


def test_d160_17_wti_brent_evidence_is_daily_reference_only():
    for instrument in ("WTIUSD", "BRENTUSD"):
        records = VERIFIED_CAPABILITIES[instrument]
        assert {record.verified_in for record in records} == {
            "D159", "D162", "D163A"
        }
        assert all(record.provider == "ALPHA_VANTAGE" for record in records)
        assert all(
            record.data_kind is DataKind.DAILY_REFERENCE for record in records
        )
        # a daily benchmark has no timeframe -- and no candle claim
        assert all(record.timeframe is None for record in records)


def test_d160_18_m15_evidence_never_implies_other_timeframes():
    """The whole reason evidence carries a timeframe."""
    evidence = CapabilityEvidence(
        provider="TWELVE_DATA", instrument="EURUSD",
        data_kind=DataKind.INTRADAY_CANDLES, timeframe="M15",
        verified_in="TEST",
    )
    assert evidence.timeframe == "M15"
    for other in CROSS_ASSET_TIMEFRAMES:
        if other != "M15":
            assert evidence.timeframe != other
    # and the record cannot be read as covering the whole product universe
    assert len(CROSS_ASSET_TIMEFRAMES) == 7


def test_d160_19_catalog_serializes_evidence_truthfully():
    catalog = build_catalog()
    by_instrument = {e.instrument: e for e in catalog.instruments}

    wti = by_instrument["WTIUSD"].model_dump(mode="json")["verified_capabilities"]
    assert wti == [{
        "provider": "ALPHA_VANTAGE", "instrument": "WTIUSD",
        "data_kind": "DAILY_REFERENCE", "timeframe": None,
        "scope": "CONTROLLED_PREFLIGHT", "verified_in": "D159",
    }, {
        "provider": "ALPHA_VANTAGE", "instrument": "WTIUSD",
        "data_kind": "DAILY_REFERENCE", "timeframe": None,
        "scope": "CONTROLLED_PREFLIGHT", "verified_in": "D162",
    }, {
        "provider": "ALPHA_VANTAGE", "instrument": "WTIUSD",
        "data_kind": "DAILY_REFERENCE", "timeframe": None,
        "scope": "CONTROLLED_PREFLIGHT", "verified_in": "D163A",
    }]
    xau = by_instrument["XAUUSD"].model_dump(mode="json")["verified_capabilities"]
    assert xau[:3] == [{
        "provider": "ALPHA_VANTAGE", "instrument": "XAUUSD",
        "data_kind": "SPOT_QUOTE", "timeframe": None,
        "scope": "CONTROLLED_PREFLIGHT", "verified_in": "D162",
    }, {
        "provider": "ALPHA_VANTAGE", "instrument": "XAUUSD",
        "data_kind": "SPOT_QUOTE", "timeframe": None,
        "scope": "CONTROLLED_PREFLIGHT", "verified_in": "D163A",
    }, {
        "provider": "TWELVE_DATA", "instrument": "XAUUSD",
        "data_kind": "INTRADAY_CANDLES", "timeframe": "M15",
        "scope": "CONTROLLED_PREFLIGHT", "verified_in": "D163A1",
    }]
    assert {
        row["timeframe"] for row in xau if row["verified_in"] == "D163F"
    } == {"M1", "M5", "M30", "H1", "H4"}
    assert all(
        row["provider"] == "TWELVE_DATA"
        and row["data_kind"] == "INTRADAY_CANDLES"
        for row in xau
        if row["verified_in"] == "D163F"
    )
    assert [row for row in xau if row["verified_in"] == "D163F.1"] == [{
        "provider": "MASSIVE", "instrument": "XAUUSD",
        "data_kind": "D1_CANDLES", "timeframe": "D1",
        "scope": "CONTROLLED_PREFLIGHT", "verified_in": "D163F.1",
    }]
    # nothing was verified for anything else
    for name, entry in by_instrument.items():
        if name not in (
            "EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "XAUUSD", "XAGUSD",
            "WTIUSD", "BRENTUSD", "SPX", "US100", "DJI",
        ):
            assert entry.verified_capabilities == ()


def test_d160_20_evidence_is_never_derived_from_the_probe_plan():
    """A planned probe is an intention, not an observation."""
    planned = {p.instrument for p in PROBE_PLAN}
    verified = {k for k, v in VERIFIED_CAPABILITIES.items() if v}
    # Being planned never confers evidence: planned instruments remain
    # unverified. The two sets are otherwise independent -- US100's evidence
    # comes from the separate cTrader run, so it is verified without this
    # zero-cost plan ever naming it. A subset relation would wrongly imply
    # the plan is the only route to evidence.
    assert planned - verified
    assert "US100" not in planned
    assert verified == {
        "EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "XAUUSD", "XAGUSD",
        "WTIUSD", "BRENTUSD", "SPX", "US100", "DJI",
    }
