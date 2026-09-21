"""A9C: v3 Decision-Support Analysis HTTP boundary.

``GET /api/v3/analysis/{symbol}?timeframe=&trading_style=&strategy_family=``
— fully offline. Every test overrides the v3 market-data dependency, the
v3 NEWS-service dependency, the v3 quote-service dependency, and the
injectable clock dependency; none makes a real network call.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.analysis import ReferenceQuote
from app.api.analysis_v3 import (
    get_clock,
    get_market_data_service,
    get_news_service,
    get_quote_service,
)
from app.main import app
from app.market_data.errors import MarketDataInvalid, MarketDataUnavailable, ProviderRateLimited
from app.market_data.models import Candle
from app.multi_strategy.models import NewsRoutingStatus
from app.multi_strategy.news import (
    NEWS_PROVIDER_NOT_CONFIGURED,
    NEWS_PROVIDER_UNAVAILABLE,
    NewsFetchResult,
)
from app.trading_modes.acquisition import required_closed_history_bars
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2

from .conftest import StubQuoteService

REFERENCE_TIME = datetime(2024, 6, 1, tzinfo=UTC)
PATH = "/api/v3/analysis/BTCUSDT"


class StubMarketDataServiceV3:
    def __init__(self, *, result: list[Candle] | None = None, error: Exception | None = None):
        self.result = result if result is not None else []
        self.error = error
        self.calls: list[dict] = []

    def get_analysis_history(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.result


class StubNewsService:
    def __init__(self, *, result: NewsFetchResult | None = None):
        self.result = (
            result
            if result is not None
            else NewsFetchResult(
                status=NewsRoutingStatus.UNAVAILABLE,
                events=(),
                degradation_reason=NEWS_PROVIDER_NOT_CONFIGURED,
            )
        )
        self.calls: list[dict] = []

    def fetch(self, **kwargs):
        self.calls.append(kwargs)
        return self.result


def _use(
    *, market_data_service=None, news_service=None, quote_service=None, clock=None
) -> TestClient:
    app.dependency_overrides[get_market_data_service] = lambda: (
        market_data_service if market_data_service is not None else StubMarketDataServiceV3()
    )
    app.dependency_overrides[get_news_service] = lambda: (
        news_service if news_service is not None else StubNewsService()
    )
    app.dependency_overrides[get_quote_service] = lambda: (
        quote_service if quote_service is not None else StubQuoteService(result=None)
    )
    app.dependency_overrides[get_clock] = lambda: clock or (lambda: REFERENCE_TIME)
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


def test_success_returns_valid_decision_support_analysis_v3_shape():
    client = _use(market_data_service=StubMarketDataServiceV3(result=_ready_candles()))
    resp = client.get(
        PATH,
        params={
            "timeframe": "H1",
            "trading_style": "DAY_TRADE",
            "strategy_family": "TREND_FOLLOWING",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["contract_version"] == "decision-support-analysis-v0.3"
    assert body["trading_style"] == "DAY_TRADE"
    assert body["requested_strategy_family"] == "TREND_FOLLOWING"
    assert body["selected_strategy_family"] == "TREND_FOLLOWING"
    assert set(body["strategy_analysis"]) >= {
        "status",
        "decision",
        "unavailable_reason",
        "routing_audit",
        "news_evidence",
    }
    assert set(body["risk_scenario"]) >= {
        "status",
        "analysis_price",
        "reference_entry",
        "entry_source",
        "entry_as_of",
        "decision",
    }
    assert set(body["versions"]) >= {
        "contract_version",
        "feature_version",
        "strategy_version",
        "risk_version",
        "router_version",
    }
    assert "technical_analysis" not in body


def test_exact_versions_manual():
    client = _use(market_data_service=StubMarketDataServiceV3(result=_ready_candles()))
    resp = client.get(
        PATH, params={"timeframe": "H1", "trading_style": "SWING", "strategy_family": "BREAKOUT"}
    )
    versions = resp.json()["versions"]
    assert versions["contract_version"] == "decision-support-analysis-v0.3"
    assert versions["feature_version"] == "features-v0.2"
    assert versions["strategy_version"] == "breakout-v0.1"
    assert versions["risk_version"] == "risk-v0.3"
    assert versions["router_version"] is None


@pytest.mark.parametrize("timeframe", list(TIMEFRAME_SECONDS_V2))
def test_all_seven_timeframes_supported(timeframe):
    candles = _ready_candles(timeframe=timeframe)
    client = _use(market_data_service=StubMarketDataServiceV3(result=candles))
    resp = client.get(
        PATH,
        params={
            "timeframe": timeframe,
            "trading_style": "SCALPING",
            "strategy_family": "SYSTEMATIC_QUANT",
        },
    )
    assert resp.status_code == 200


@pytest.mark.parametrize("style,timeframe", [("SCALPING", "D1"), ("POSITION", "M1")])
def test_unconventional_style_timeframe_combination_accepted(style, timeframe):
    candles = _ready_candles(timeframe=timeframe)
    client = _use(market_data_service=StubMarketDataServiceV3(result=candles))
    resp = client.get(
        PATH,
        params={
            "timeframe": timeframe,
            "trading_style": style,
            "strategy_family": "MEAN_REVERSION",
        },
    )
    assert resp.status_code == 200
    assert resp.json()["trading_style"] == style


def test_strategy_family_normalization():
    client = _use(market_data_service=StubMarketDataServiceV3(result=_ready_candles()))
    resp = client.get(
        PATH,
        params={"timeframe": "H1", "trading_style": "day_trade", "strategy_family": "  breakout "},
    )
    assert resp.status_code == 200
    assert resp.json()["selected_strategy_family"] == "BREAKOUT"


def test_style_normalization():
    client = _use(market_data_service=StubMarketDataServiceV3(result=_ready_candles()))
    resp = client.get(
        PATH,
        params={"timeframe": "H1", "trading_style": " day_trade ", "strategy_family": "BREAKOUT"},
    )
    assert resp.status_code == 200
    assert resp.json()["trading_style"] == "DAY_TRADE"


def test_missing_required_query_params_are_422():
    client = _use()
    for missing in ("timeframe", "trading_style", "strategy_family"):
        params = {"timeframe": "H1", "trading_style": "SCALPING", "strategy_family": "BREAKOUT"}
        del params[missing]
        resp = client.get(PATH, params=params)
        assert resp.status_code == 422


def test_invalid_symbol_zero_provider_calls():
    market = StubMarketDataServiceV3(result=[])
    news = StubNewsService()
    quote = StubQuoteService(result=None)
    client = _use(market_data_service=market, news_service=news, quote_service=quote)
    resp = client.get(
        "/api/v3/analysis/DOGEUSDT",
        params={"timeframe": "H1", "trading_style": "SCALPING", "strategy_family": "BREAKOUT"},
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "UNSUPPORTED_SYMBOL"
    assert market.calls == []
    assert news.calls == []
    assert quote.calls == []


def test_invalid_timeframe_zero_provider_calls():
    market = StubMarketDataServiceV3(result=[])
    news = StubNewsService()
    quote = StubQuoteService(result=None)
    client = _use(market_data_service=market, news_service=news, quote_service=quote)
    resp = client.get(
        PATH, params={"timeframe": "5m", "trading_style": "SCALPING", "strategy_family": "BREAKOUT"}
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "UNSUPPORTED_TIMEFRAME"
    assert market.calls == []
    assert news.calls == []
    assert quote.calls == []


def test_invalid_style_zero_provider_calls():
    market = StubMarketDataServiceV3(result=[])
    news = StubNewsService()
    quote = StubQuoteService(result=None)
    client = _use(market_data_service=market, news_service=news, quote_service=quote)
    resp = client.get(
        PATH, params={"timeframe": "H1", "trading_style": "YOLO", "strategy_family": "BREAKOUT"}
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "UNSUPPORTED_TRADING_STYLE"
    assert market.calls == []
    assert news.calls == []
    assert quote.calls == []


def test_invalid_strategy_family_zero_provider_calls():
    market = StubMarketDataServiceV3(result=[])
    news = StubNewsService()
    quote = StubQuoteService(result=None)
    client = _use(market_data_service=market, news_service=news, quote_service=quote)
    resp = client.get(
        PATH,
        params={"timeframe": "H1", "trading_style": "SCALPING", "strategy_family": "NOT_A_FAMILY"},
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "UNSUPPORTED_STRATEGY_FAMILY"
    assert market.calls == []
    assert news.calls == []
    assert quote.calls == []


# --- provider call discipline -------------------------------------------


def test_manual_technical_zero_news_calls():
    news = StubNewsService()
    client = _use(
        market_data_service=StubMarketDataServiceV3(result=_ready_candles()), news_service=news
    )
    resp = client.get(
        PATH,
        params={
            "timeframe": "H1",
            "trading_style": "SCALPING",
            "strategy_family": "TREND_FOLLOWING",
        },
    )
    assert resp.status_code == 200
    assert news.calls == []


def test_manual_news_calls_news_service_once():
    news = StubNewsService(
        result=NewsFetchResult(
            status=NewsRoutingStatus.AVAILABLE, events=(), degradation_reason=None
        )
    )
    client = _use(
        market_data_service=StubMarketDataServiceV3(result=_ready_candles()), news_service=news
    )
    resp = client.get(
        PATH, params={"timeframe": "H1", "trading_style": "SCALPING", "strategy_family": "NEWS"}
    )
    assert resp.status_code == 200
    assert len(news.calls) == 1


def test_auto_calls_news_service_once():
    news = StubNewsService(
        result=NewsFetchResult(
            status=NewsRoutingStatus.AVAILABLE, events=(), degradation_reason=None
        )
    )
    client = _use(
        market_data_service=StubMarketDataServiceV3(result=_ready_candles()), news_service=news
    )
    resp = client.get(
        PATH, params={"timeframe": "H1", "trading_style": "SCALPING", "strategy_family": "AUTO"}
    )
    assert resp.status_code == 200
    assert len(news.calls) == 1


def test_manual_news_unavailable_returns_200_with_unavailable_strategy():
    news = StubNewsService(
        result=NewsFetchResult(
            status=NewsRoutingStatus.UNAVAILABLE,
            events=(),
            degradation_reason=NEWS_PROVIDER_UNAVAILABLE,
        )
    )
    client = _use(
        market_data_service=StubMarketDataServiceV3(result=_ready_candles()), news_service=news
    )
    resp = client.get(
        PATH, params={"timeframe": "H1", "trading_style": "SCALPING", "strategy_family": "NEWS"}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["strategy_analysis"]["status"] == "UNAVAILABLE"
    assert body["risk_scenario"]["status"] == "UNAVAILABLE_STRATEGY"


def test_auto_news_unavailable_returns_200_with_technical_fallback():
    news = StubNewsService(
        result=NewsFetchResult(
            status=NewsRoutingStatus.UNAVAILABLE,
            events=(),
            degradation_reason=NEWS_PROVIDER_UNAVAILABLE,
        )
    )
    client = _use(
        market_data_service=StubMarketDataServiceV3(result=_ready_candles()), news_service=news
    )
    resp = client.get(
        PATH, params={"timeframe": "H1", "trading_style": "SCALPING", "strategy_family": "AUTO"}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["selected_strategy_family"] != "AUTO"
    assert body["strategy_analysis"]["status"] == "AVAILABLE"
    assert body["strategy_analysis"]["routing_audit"]["news_status"] == "UNAVAILABLE"


def test_quote_unavailable_degrades_only_risk():
    client = _use(
        market_data_service=StubMarketDataServiceV3(result=_ready_candles()),
        quote_service=StubQuoteService(result=None),
    )
    resp = client.get(
        PATH,
        params={
            "timeframe": "H1",
            "trading_style": "SCALPING",
            "strategy_family": "TREND_FOLLOWING",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["risk_scenario"]["status"] == "UNAVAILABLE_NO_REFERENCE_ENTRY"
    assert body["strategy_analysis"]["status"] == "AVAILABLE"


def test_available_reference_quote():
    candles = _ready_candles()
    quote = ReferenceQuote(
        symbol="BTCUSDT", price=candles[-1].close, source="TEST", as_of=REFERENCE_TIME
    )
    client = _use(
        market_data_service=StubMarketDataServiceV3(result=candles),
        quote_service=StubQuoteService(result=quote),
    )
    resp = client.get(
        PATH,
        params={
            "timeframe": "H1",
            "trading_style": "SCALPING",
            "strategy_family": "TREND_FOLLOWING",
        },
    )
    body = resp.json()
    assert body["risk_scenario"]["status"] == "AVAILABLE"
    assert body["risk_scenario"]["reference_entry"] == str(quote.price)


# --- trust boundary -------------------------------------------------------


def test_fake_authoritative_query_values_ignored():
    client = _use(market_data_service=StubMarketDataServiceV3(result=_ready_candles()))
    resp = client.get(
        PATH,
        params={
            "timeframe": "H1",
            "trading_style": "SCALPING",
            "strategy_family": "TREND_FOLLOWING",
            "selected_strategy_family": "NEWS",
            "router_version": "fake",
            "strategy_version": "fake",
            "risk_version": "fake",
            "feature_version": "fake",
            "current_price": "999999",
            "reference_entry": "1",
            "entry": "1",
            "stop": "1",
            "tp1": "1",
            "news_ticker": "CRYPTO:XYZ",
            "news_url": "https://evil.example.com",
            "event_id": "fake",
            "published_at": "2024-01-01T00:00:00Z",
            "news_reaction_return": "1",
            "news_sentiment": "1",
            "signal_strength": "100",
            "strategy_score": "8",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["selected_strategy_family"] == "TREND_FOLLOWING"
    assert body["versions"]["strategy_version"] == "trend-following-v0.1"
    assert body["versions"]["risk_version"] == "risk-v0.3"
    assert body["versions"]["feature_version"] == "features-v0.2"


def test_no_history_capture_header():
    client = _use(market_data_service=StubMarketDataServiceV3(result=_ready_candles()))
    resp = client.get(
        PATH,
        params={
            "timeframe": "H1",
            "trading_style": "SCALPING",
            "strategy_family": "TREND_FOLLOWING",
        },
    )
    assert resp.status_code == 200
    assert "X-VSignal-History-Capture" not in resp.headers


# --- sanitized error contract --------------------------------------------


def test_empty_market_data_returns_503():
    client = _use(market_data_service=StubMarketDataServiceV3(result=[]))
    resp = client.get(
        PATH,
        params={
            "timeframe": "H1",
            "trading_style": "SCALPING",
            "strategy_family": "TREND_FOLLOWING",
        },
    )
    assert resp.status_code == 503
    assert resp.json()["detail"]["code"] == "EMPTY_MARKET_DATA"


def test_insufficient_feature_history_returns_503():
    candles = _ready_candles()[:10]
    client = _use(market_data_service=StubMarketDataServiceV3(result=candles))
    resp = client.get(
        PATH,
        params={
            "timeframe": "H1",
            "trading_style": "SCALPING",
            "strategy_family": "TREND_FOLLOWING",
        },
    )
    assert resp.status_code == 503
    assert resp.json()["detail"]["code"] == "INSUFFICIENT_FEATURE_HISTORY"


def test_market_data_unavailable_preserved_http_semantics():
    client = _use(market_data_service=StubMarketDataServiceV3(error=MarketDataUnavailable("boom")))
    resp = client.get(
        PATH,
        params={
            "timeframe": "H1",
            "trading_style": "SCALPING",
            "strategy_family": "TREND_FOLLOWING",
        },
    )
    assert resp.status_code == 503
    assert resp.json()["detail"]["code"] == "MARKET_DATA_UNAVAILABLE"


def test_provider_rate_limited_preserved_http_semantics():
    client = _use(market_data_service=StubMarketDataServiceV3(error=ProviderRateLimited("boom")))
    resp = client.get(
        PATH,
        params={
            "timeframe": "H1",
            "trading_style": "SCALPING",
            "strategy_family": "TREND_FOLLOWING",
        },
    )
    assert resp.status_code == 503
    assert resp.json()["detail"]["code"] == "PROVIDER_RATE_LIMITED"


def test_invalid_market_data_returns_502():
    client = _use(market_data_service=StubMarketDataServiceV3(error=MarketDataInvalid("bad data")))
    resp = client.get(
        PATH,
        params={
            "timeframe": "H1",
            "trading_style": "SCALPING",
            "strategy_family": "TREND_FOLLOWING",
        },
    )
    assert resp.status_code == 502
    assert resp.json()["detail"]["code"] == "MARKET_DATA_INVALID"


def test_unexpected_internal_error_is_sanitized_500():
    client = _use(market_data_service=StubMarketDataServiceV3(error=RuntimeError("boom")))
    resp = client.get(
        PATH,
        params={
            "timeframe": "H1",
            "trading_style": "SCALPING",
            "strategy_family": "TREND_FOLLOWING",
        },
    )
    assert resp.status_code == 500
    assert resp.json()["detail"]["code"] == "INTERNAL_ERROR"
    assert "boom" not in resp.text
    assert "Traceback" not in resp.text
