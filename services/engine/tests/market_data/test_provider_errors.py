import httpx
import pytest

from app.market_data.binance import BinanceSpotProvider
from app.market_data.errors import (
    MarketDataInvalid,
    MarketDataUnavailable,
    ProviderRateLimited,
)

from .conftest import M15_MS, make_client

START = 1704067200000


def _fetch_with(handler):
    provider = BinanceSpotProvider("http://mock.binance", client=make_client(handler))
    return provider.fetch_klines(
        symbol="BTCUSDT",
        interval="15m",
        start_ms=START,
        end_ms=START + 5 * M15_MS,
        interval_ms=M15_MS,
    )


def test_timeout_maps_to_unavailable():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    with pytest.raises(MarketDataUnavailable, match="timed out"):
        _fetch_with(handler)


def test_connection_error_maps_to_unavailable():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(MarketDataUnavailable, match="request failed"):
        _fetch_with(handler)


@pytest.mark.parametrize("status", [429, 418])
def test_rate_limit_status_maps_to_rate_limited(status):
    with pytest.raises(ProviderRateLimited, match=f"HTTP {status}"):
        _fetch_with(lambda request: httpx.Response(status, json=[]))


@pytest.mark.parametrize("status", [500, 502, 503])
def test_server_error_maps_to_unavailable(status):
    with pytest.raises(MarketDataUnavailable, match="server error"):
        _fetch_with(lambda request: httpx.Response(status, json=[]))


def test_unexpected_status_maps_to_unavailable():
    with pytest.raises(MarketDataUnavailable, match="unexpected Binance status"):
        _fetch_with(lambda request: httpx.Response(403, json={"msg": "nope"}))


def test_malformed_json_maps_to_invalid():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"{not json")

    with pytest.raises(MarketDataInvalid, match="not valid JSON"):
        _fetch_with(handler)


def test_non_array_payload_maps_to_invalid():
    with pytest.raises(MarketDataInvalid, match="not an array"):
        _fetch_with(lambda request: httpx.Response(200, json={"code": -1121}))


def test_no_retry_on_rate_limit_single_call():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(429, headers={"Retry-After": "1"}, json=[])

    with pytest.raises(ProviderRateLimited):
        _fetch_with(handler)
    assert len(calls) == 1  # bounded: one attempt, no retry storm
