from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.api.market_data import get_service
from app.main import app
from app.market_data.errors import (
    MarketDataInvalid,
    MarketDataUnavailable,
    ProviderRateLimited,
    UnsupportedSymbol,
    UnsupportedTimeframe,
)
from app.market_data.parsing import parse_kline_row

from .conftest import kline_row, kline_series

PATH = "/api/v1/market-data/BTCUSDT/candles"
QS = {"timeframe": "M15", "start": "2024-01-01T00:00:00Z", "end": "2024-01-01T01:00:00Z"}
REF = datetime(2024, 1, 2, tzinfo=UTC)


class StubService:
    def __init__(self, *, result=None, error=None):
        self.result = result or []
        self.error = error
        self.calls = []

    def get_candles(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.result


def _use(service):
    app.dependency_overrides[get_service] = lambda: service
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


def _candles(count):
    return [
        parse_kline_row(row, symbol="BTCUSDT", timeframe="M15", fetched_at=REF)
        for row in kline_series(1704067200000, count)
    ]


def test_success_returns_normalized_candles_not_raw_arrays():
    client = _use(StubService(result=_candles(3)))
    resp = client.get(PATH, params=QS)
    assert resp.status_code == 200
    body = resp.json()
    assert body["symbol"] == "BTCUSDT"
    assert body["timeframe"] == "M15"
    assert body["count"] == 3
    assert len(body["candles"]) == 3
    first = body["candles"][0]
    assert set(first) >= {
        "provider", "market", "symbol", "timeframe", "open_time", "close_time",
        "open", "high", "low", "close", "volume", "quote_volume", "trade_count",
        "is_closed", "fetched_at",
    }
    assert isinstance(first["open"], str)  # decimal precision preserved as string
    assert first["provider"] == "BINANCE"
    assert first["open_time"].endswith("+00:00") or first["open_time"].endswith("Z")


def test_symbol_and_timeframe_forwarded_to_service():
    stub = StubService(result=[])
    client = _use(stub)
    client.get("/api/v1/market-data/ethusdt/candles", params={**QS, "timeframe": "h1"})
    assert stub.calls[0]["symbol"] == "ethusdt"
    assert stub.calls[0]["timeframe"] == "h1"


@pytest.mark.parametrize(
    "error, status, code",
    [
        (UnsupportedSymbol("bad"), 400, "UNSUPPORTED_SYMBOL"),
        (UnsupportedTimeframe("bad"), 400, "UNSUPPORTED_TIMEFRAME"),
        (MarketDataInvalid("bad upstream"), 502, "MARKET_DATA_INVALID"),
        (MarketDataUnavailable("down"), 503, "MARKET_DATA_UNAVAILABLE"),
        (ProviderRateLimited("429"), 503, "PROVIDER_RATE_LIMITED"),
    ],
)
def test_errors_map_to_stable_responses(error, status, code):
    client = _use(StubService(error=error))
    resp = client.get(PATH, params=QS)
    assert resp.status_code == status
    assert resp.json()["detail"] == {"code": code, "message": str(error)}
    assert "Traceback" not in resp.text


def test_invalid_date_range_via_naive_query_param():
    # real service + fake provider so genuine request validation runs
    from app.market_data.service import MarketDataService

    class FakeProvider:
        def fetch_klines(self, **kwargs):
            return []

    app.dependency_overrides[get_service] = lambda: MarketDataService(FakeProvider())
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get(PATH, params={**QS, "start": "2024-01-01T00:00:00"})  # no tz
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "MARKET_DATA_INVALID"


def test_missing_timeframe_is_422():
    client = _use(StubService(result=[]))
    resp = client.get(PATH, params={"start": QS["start"], "end": QS["end"]})
    assert resp.status_code == 422


def test_malformed_upstream_number_does_not_escape_as_500():
    # real service + fake provider returning a row with a non-finite price
    from app.market_data.service import MarketDataService

    bad_row = kline_row(1704067200000)
    bad_row[2] = "Infinity"  # high

    class BadProvider:
        def fetch_klines(self, **kwargs):
            return [bad_row]

    app.dependency_overrides[get_service] = lambda: MarketDataService(BadProvider())
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get(PATH, params=QS)
    assert resp.status_code == 502
    assert resp.json()["detail"]["code"] == "MARKET_DATA_INVALID"
    assert "Traceback" not in resp.text
