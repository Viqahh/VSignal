"""A8C: v2 Decision-Support Analysis HTTP boundary.

``GET /api/v2/analysis/{symbol}?timeframe=&trading_style=`` — fully
offline. Every test overrides the v2 market-data dependency, the v2
quote-service dependency, and the injectable clock dependency; none makes
a real network call.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.analysis import ReferenceQuote
from app.api.analysis_v2 import get_clock, get_market_data_service, get_quote_service
from app.main import app
from app.market_data.errors import MarketDataInvalid, MarketDataUnavailable, ProviderRateLimited
from app.market_data.models import Candle
from app.trading_modes.acquisition import required_closed_history_bars
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2

from .conftest import StubQuoteService

REFERENCE_TIME = datetime(2024, 6, 1, tzinfo=UTC)
PATH = "/api/v2/analysis/BTCUSDT"


class StubMarketDataServiceV2:
    def __init__(self, *, result: list[Candle] | None = None, error: Exception | None = None):
        self.result = result if result is not None else []
        self.error = error
        self.calls: list[dict] = []

    def get_analysis_history(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.result


def _use(*, market_data_service=None, quote_service=None, clock=None) -> TestClient:
    app.dependency_overrides[get_market_data_service] = lambda: (
        market_data_service if market_data_service is not None else StubMarketDataServiceV2()
    )
    app.dependency_overrides[get_quote_service] = lambda: (
        quote_service if quote_service is not None else StubQuoteService(result=None)
    )
    app.dependency_overrides[get_clock] = lambda: (clock or (lambda: REFERENCE_TIME))
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


def _ready_candles(
    symbol: str = "BTCUSDT",
    timeframe: str = "H1",
    reference_time: datetime = REFERENCE_TIME,
) -> list[Candle]:
    n = required_closed_history_bars(timeframe)
    secs = TIMEFRAME_SECONDS_V2[timeframe]
    interval = timedelta(seconds=secs)
    start = reference_time - interval * n
    candles: list[Candle] = []
    prev_close = 100.0
    for i in range(n):
        close = 100.0 + 10.0 * math.sin(i / 5.0) + i * 0.02
        o = prev_close
        hi = max(o, close) * 1.005
        lo = min(o, close) * 0.995
        vol = 1000.0 + 3.0 * math.sin(i / 3.0) + i * 0.01
        open_time = start + interval * i
        candles.append(
            Candle(
                symbol=symbol,
                timeframe=timeframe,
                open_time=open_time,
                close_time=open_time + interval - timedelta(milliseconds=1),
                open=Decimal(str(o)),
                high=Decimal(str(hi)),
                low=Decimal(str(lo)),
                close=Decimal(str(close)),
                volume=Decimal(str(vol)),
                quote_volume=Decimal(str(vol)),
                trade_count=1,
                is_closed=True,
                fetched_at=reference_time,
            )
        )
        prev_close = close
    return candles


# --- route contract ----------------------------------------------------


def test_success_returns_valid_decision_support_analysis_v2_shape():
    client = _use(market_data_service=StubMarketDataServiceV2(result=_ready_candles()))
    resp = client.get(PATH, params={"timeframe": "H1", "trading_style": "DAY_TRADE"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["contract_version"] == "decision-support-analysis-v0.2"
    assert body["trading_style"] == "DAY_TRADE"
    assert set(body["market_overview"]) >= {
        "symbol", "timeframe", "latest_closed_candle", "features",
        "market_data_as_of", "market_data_provider",
    }
    assert set(body["technical_analysis"]) >= {
        "technical_bias", "technical_score", "signal_strength",
        "contributions", "quality_notes",
    }
    assert set(body["risk_scenario"]) >= {
        "status", "analysis_price", "reference_entry", "entry_source",
        "entry_as_of", "decision",
    }
    assert set(body["versions"]) >= {
        "contract_version", "feature_version", "strategy_version", "risk_version",
    }


def test_exact_four_provenance_versions():
    client = _use(market_data_service=StubMarketDataServiceV2(result=_ready_candles()))
    resp = client.get(PATH, params={"timeframe": "H1", "trading_style": "SWING"})
    versions = resp.json()["versions"]
    assert versions == {
        "contract_version": "decision-support-analysis-v0.2",
        "feature_version": "features-v0.2",
        "strategy_version": "trend-baseline-v0.2",
        "risk_version": "risk-v0.2",
    }
    assert "baseline_strategy_version" not in resp.json()["versions"]


def test_authoritative_top_level_trading_style():
    client = _use(market_data_service=StubMarketDataServiceV2(result=_ready_candles()))
    resp = client.get(PATH, params={"timeframe": "H1", "trading_style": "POSITION"})
    assert resp.json()["trading_style"] == "POSITION"


@pytest.mark.parametrize("timeframe", list(TIMEFRAME_SECONDS_V2))
def test_all_seven_timeframes_supported(timeframe):
    candles = _ready_candles(timeframe=timeframe)
    client = _use(market_data_service=StubMarketDataServiceV2(result=candles))
    resp = client.get(PATH, params={"timeframe": timeframe, "trading_style": "SCALPING"})
    assert resp.status_code == 200
    assert resp.json()["market_overview"]["timeframe"] == timeframe


def test_style_input_normalizes_whitespace_and_case():
    client = _use(market_data_service=StubMarketDataServiceV2(result=_ready_candles()))
    resp = client.get(PATH, params={"timeframe": "H1", "trading_style": " day_trade "})
    assert resp.status_code == 200
    assert resp.json()["trading_style"] == "DAY_TRADE"


@pytest.mark.parametrize("style,timeframe", [("SCALPING", "D1"), ("POSITION", "M1")])
def test_unconventional_style_timeframe_combination_accepted(style, timeframe):
    candles = _ready_candles(timeframe=timeframe)
    quote = ReferenceQuote(
        symbol="BTCUSDT", price=candles[-1].close, source="TEST", as_of=REFERENCE_TIME
    )
    client = _use(
        market_data_service=StubMarketDataServiceV2(result=candles),
        quote_service=StubQuoteService(result=quote),
    )
    resp = client.get(PATH, params={"timeframe": timeframe, "trading_style": style})
    assert resp.status_code == 200
    assert resp.json()["trading_style"] == style
    expected_seconds = {"SCALPING": 10800, "POSITION": 2592000}[style]
    decision = resp.json()["risk_scenario"]["decision"]
    assert decision is not None
    assert decision["trading_style"] == style
    # holding_horizon_seconds is only populated for an accepted (non
    # NO_TRADE) plan -- a NO_TRADE decision is still a valid, non-None
    # RiskDecisionV2 for this style/timeframe combination.
    if decision["direction"] != "NO_TRADE":
        assert decision["holding_horizon_seconds"] == expected_seconds


def test_missing_timeframe_is_422():
    client = _use(market_data_service=StubMarketDataServiceV2(result=[]))
    resp = client.get(PATH, params={"trading_style": "SCALPING"})
    assert resp.status_code == 422


def test_missing_trading_style_is_422():
    client = _use(market_data_service=StubMarketDataServiceV2(result=[]))
    resp = client.get(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 422


def test_invalid_timeframe_zero_provider_calls():
    market = StubMarketDataServiceV2(result=[])
    quote = StubQuoteService(result=None)
    client = _use(market_data_service=market, quote_service=quote)
    resp = client.get(PATH, params={"timeframe": "5m", "trading_style": "SCALPING"})
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "UNSUPPORTED_TIMEFRAME"
    assert market.calls == []
    assert quote.calls == []


def test_invalid_style_zero_provider_calls():
    market = StubMarketDataServiceV2(result=[])
    quote = StubQuoteService(result=None)
    client = _use(market_data_service=market, quote_service=quote)
    resp = client.get(PATH, params={"timeframe": "H1", "trading_style": "YOLO"})
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "UNSUPPORTED_TRADING_STYLE"
    assert market.calls == []
    assert quote.calls == []


def test_invalid_symbol_zero_provider_calls():
    market = StubMarketDataServiceV2(result=[])
    quote = StubQuoteService(result=None)
    client = _use(market_data_service=market, quote_service=quote)
    resp = client.get(
        "/api/v2/analysis/DOGEUSDT", params={"timeframe": "H1", "trading_style": "SCALPING"}
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "UNSUPPORTED_SYMBOL"
    assert market.calls == []
    assert quote.calls == []


def test_available_reference_quote():
    candles = _ready_candles()
    quote = ReferenceQuote(
        symbol="BTCUSDT", price=candles[-1].close, source="TEST", as_of=REFERENCE_TIME
    )
    client = _use(
        market_data_service=StubMarketDataServiceV2(result=candles),
        quote_service=StubQuoteService(result=quote),
    )
    resp = client.get(PATH, params={"timeframe": "H1", "trading_style": "DAY_TRADE"})
    body = resp.json()
    assert body["risk_scenario"]["status"] == "AVAILABLE"
    assert body["risk_scenario"]["reference_entry"] == str(quote.price)


def test_unavailable_quote_degrades_only_risk_scenario():
    client = _use(
        market_data_service=StubMarketDataServiceV2(result=_ready_candles()),
        quote_service=StubQuoteService(result=None),
    )
    resp = client.get(PATH, params={"timeframe": "H1", "trading_style": "DAY_TRADE"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["risk_scenario"]["status"] == "UNAVAILABLE_NO_REFERENCE_ENTRY"
    assert body["risk_scenario"]["decision"] is None
    assert body["technical_analysis"]["technical_bias"] is not None


def test_candle_close_never_becomes_reference_entry():
    candles = _ready_candles()
    client = _use(
        market_data_service=StubMarketDataServiceV2(result=candles),
        quote_service=StubQuoteService(result=None),
    )
    resp = client.get(PATH, params={"timeframe": "H1", "trading_style": "SCALPING"})
    body = resp.json()
    assert body["risk_scenario"]["reference_entry"] is None
    assert body["risk_scenario"]["analysis_price"] == str(candles[-1].close)


def test_style_does_not_alter_technical_result():
    candles = _ready_candles()
    quote = ReferenceQuote(
        symbol="BTCUSDT", price=candles[-1].close, source="TEST", as_of=REFERENCE_TIME
    )

    def _get(style):
        client = _use(
            market_data_service=StubMarketDataServiceV2(result=candles),
            quote_service=StubQuoteService(result=quote),
        )
        return client.get(PATH, params={"timeframe": "H1", "trading_style": style}).json()

    scalping = _get("SCALPING")
    position = _get("POSITION")

    assert scalping["market_overview"]["features"] == position["market_overview"]["features"]
    assert scalping["technical_analysis"] == position["technical_analysis"]
    assert (
        scalping["risk_scenario"]["reference_entry"]
        == position["risk_scenario"]["reference_entry"]
    )
    assert scalping["trading_style"] != position["trading_style"]


def test_extra_fake_authoritative_query_values_ignored():
    client = _use(market_data_service=StubMarketDataServiceV2(result=_ready_candles()))
    resp = client.get(
        PATH,
        params={
            "timeframe": "H1",
            "trading_style": "SCALPING",
            "current_price": "999999",
            "reference_entry": "1",
            "entry": "1",
            "stop": "1",
            "tp1": "1",
            "risk_version": "risk-v9.9",
            "feature_version": "features-v9.9",
            "strategy_version": "fake-strategy",
            "technical_score": "999",
            "signal_strength": "100",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["versions"]["risk_version"] == "risk-v0.2"
    assert body["versions"]["feature_version"] == "features-v0.2"
    assert body["versions"]["strategy_version"] == "trend-baseline-v0.2"


def test_strategy_query_param_is_not_authoritative():
    """A8 has no client strategy selector -- an extra `strategy=AUTO` query
    value must not appear anywhere in the response or change it."""
    client = _use(market_data_service=StubMarketDataServiceV2(result=_ready_candles()))
    resp = client.get(
        PATH, params={"timeframe": "H1", "trading_style": "SCALPING", "strategy": "AUTO"}
    )
    assert resp.status_code == 200
    assert "strategy" not in resp.json()
    assert resp.json()["versions"]["strategy_version"] == "trend-baseline-v0.2"


def test_no_history_capture_header(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("VSIGNAL_HISTORY_SIGNING_KEY", "0" * 64)
    client = _use(market_data_service=StubMarketDataServiceV2(result=_ready_candles()))
    resp = client.get(PATH, params={"timeframe": "H1", "trading_style": "SCALPING"})
    assert resp.status_code == 200
    assert "X-VSignal-History-Capture" not in resp.headers


# --- sanitized error contract --------------------------------------------


def test_empty_market_data_returns_503():
    client = _use(market_data_service=StubMarketDataServiceV2(result=[]))
    resp = client.get(PATH, params={"timeframe": "H1", "trading_style": "SCALPING"})
    assert resp.status_code == 503
    assert resp.json()["detail"]["code"] == "EMPTY_MARKET_DATA"
    assert "Traceback" not in resp.text


def test_insufficient_feature_history_returns_503():
    candles = _ready_candles()[:10]
    client = _use(market_data_service=StubMarketDataServiceV2(result=candles))
    resp = client.get(PATH, params={"timeframe": "H1", "trading_style": "SCALPING"})
    assert resp.status_code == 503
    assert resp.json()["detail"]["code"] == "INSUFFICIENT_FEATURE_HISTORY"


def test_market_data_unavailable_preserved_http_semantics():
    client = _use(
        market_data_service=StubMarketDataServiceV2(
            error=MarketDataUnavailable("boom")
        )
    )
    resp = client.get(PATH, params={"timeframe": "H1", "trading_style": "SCALPING"})
    assert resp.status_code == 503
    assert resp.json()["detail"]["code"] == "MARKET_DATA_UNAVAILABLE"


def test_provider_rate_limited_preserved_http_semantics():
    client = _use(
        market_data_service=StubMarketDataServiceV2(error=ProviderRateLimited("boom"))
    )
    resp = client.get(PATH, params={"timeframe": "H1", "trading_style": "SCALPING"})
    assert resp.status_code == 503
    assert resp.json()["detail"]["code"] == "PROVIDER_RATE_LIMITED"


def test_invalid_market_data_from_provider_returns_502():
    # Raised by the market-data provider layer (`app.market_data.errors
    # .MarketDataInvalid`) -- distinct from the A8C analysis-layer
    # `InvalidMarketDataError` (also 502, different code) exercised below.
    client = _use(
        market_data_service=StubMarketDataServiceV2(error=MarketDataInvalid("bad data"))
    )
    resp = client.get(PATH, params={"timeframe": "H1", "trading_style": "SCALPING"})
    assert resp.status_code == 502
    assert resp.json()["detail"]["code"] == "MARKET_DATA_INVALID"


def test_invalid_market_data_from_analysis_layer_returns_502():
    from app.analysis import InvalidMarketDataError

    client = _use(
        market_data_service=StubMarketDataServiceV2(
            error=InvalidMarketDataError("malformed candle sequence")
        )
    )
    resp = client.get(PATH, params={"timeframe": "H1", "trading_style": "SCALPING"})
    assert resp.status_code == 502
    assert resp.json()["detail"]["code"] == "INVALID_MARKET_DATA"


def test_unexpected_internal_error_is_sanitized_500():
    client = _use(market_data_service=StubMarketDataServiceV2(error=RuntimeError("boom")))
    resp = client.get(PATH, params={"timeframe": "H1", "trading_style": "SCALPING"})
    assert resp.status_code == 500
    assert resp.json()["detail"]["code"] == "INTERNAL_ERROR"
    assert "boom" not in resp.text
    assert "Traceback" not in resp.text


# --- coexistence with v1 --------------------------------------------------


def test_v2_router_coexists_with_v1_router():
    from app.api.analysis import get_clock as get_clock_v1
    from app.api.analysis import get_quote_service as get_quote_service_v1
    from app.api.market_data import get_service as get_service_v1

    from .conftest import StubMarketDataService, make_candles, wavy_closes
    from .conftest import StubQuoteService as StubQuoteServiceV1

    app.dependency_overrides[get_service_v1] = lambda: StubMarketDataService(
        result=make_candles(wavy_closes(140), timeframe="H1")
    )
    app.dependency_overrides[get_quote_service_v1] = lambda: StubQuoteServiceV1(result=None)
    app.dependency_overrides[get_clock_v1] = lambda: (lambda: REFERENCE_TIME)
    app.dependency_overrides[get_market_data_service] = lambda: StubMarketDataServiceV2(
        result=_ready_candles()
    )
    app.dependency_overrides[get_quote_service] = lambda: StubQuoteService(result=None)
    app.dependency_overrides[get_clock] = lambda: (lambda: REFERENCE_TIME)
    client = TestClient(app, raise_server_exceptions=False)

    v1_resp = client.get("/api/v1/analysis/BTCUSDT", params={"timeframe": "H1"})
    v2_resp = client.get(PATH, params={"timeframe": "H1", "trading_style": "SCALPING"})

    assert v1_resp.status_code == 200
    assert v2_resp.status_code == 200
    assert v1_resp.json()["versions"]["feature_version"] == "features-v0.1"
    assert v2_resp.json()["versions"]["feature_version"] == "features-v0.2"
