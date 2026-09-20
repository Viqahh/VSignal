"""`BinanceReferenceQuoteProvider`: request shape, strict payload parsing,
and sanitized error mapping. Fully offline via `httpx.MockTransport` — no
real Binance request.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import httpx
import pytest

from app.reference_quotes.binance import BinanceReferenceQuoteProvider
from app.reference_quotes.errors import (
    ReferenceQuoteInvalid,
    ReferenceQuoteRateLimited,
    ReferenceQuoteUnavailable,
)
from app.reference_quotes.models import BINANCE_SPOT_LAST_TRADE

from .conftest import make_client, trade_item


def _provider(handler) -> BinanceReferenceQuoteProvider:
    client = make_client(handler)
    return BinanceReferenceQuoteProvider("http://mock.binance", client=client)


# --- request shape -------------------------------------------------------


def test_get_path_is_exactly_api_v3_trades():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["path"] = request.url.path
        return httpx.Response(200, json=[trade_item()])

    _provider(handler).fetch_latest("BTCUSDT")
    assert captured["path"] == "/api/v3/trades"


def test_query_includes_canonical_symbol_and_limit_1():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["params"] = dict(request.url.params)
        return httpx.Response(200, json=[trade_item()])

    _provider(handler).fetch_latest("BTCUSDT")
    assert captured["params"]["symbol"] == "BTCUSDT"
    assert captured["params"]["limit"] == "1"


def test_no_api_key_header_sent():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["headers"] = request.headers
        return httpx.Response(200, json=[trade_item()])

    _provider(handler).fetch_latest("BTCUSDT")
    assert "X-MBX-APIKEY" not in captured["headers"]
    assert "x-mbx-apikey" not in {k.lower() for k in captured["headers"]}


# --- successful parsing ----------------------------------------------------


def test_successful_one_item_response_parsed_exactly():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[trade_item(price="65432.10000000", time_ms=1704110400123)])

    obs = _provider(handler).fetch_latest("BTCUSDT")
    assert obs.symbol == "BTCUSDT"
    assert obs.price == Decimal("65432.10000000")
    assert obs.source == BINANCE_SPOT_LAST_TRADE
    assert obs.as_of == datetime(2024, 1, 1, 12, 0, 0, 123000, tzinfo=UTC)


def test_decimal_precision_preserved():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[trade_item(price="0.00000123")])

    obs = _provider(handler).fetch_latest("BTCUSDT")
    assert obs.price == Decimal("0.00000123")
    assert str(obs.price) == "0.00000123"


def test_millisecond_timestamp_converted_to_utc_exactly():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[trade_item(time_ms=1704110400500)])

    obs = _provider(handler).fetch_latest("BTCUSDT")
    assert obs.as_of == datetime(2024, 1, 1, 12, 0, 0, 500000, tzinfo=UTC)
    assert obs.as_of.utcoffset().total_seconds() == 0


def test_only_the_first_item_is_used_when_multiple_returned():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=[trade_item(price="1.0", time_ms=1704110400000), trade_item(price="2.0")],
        )

    obs = _provider(handler).fetch_latest("BTCUSDT")
    assert obs.price == Decimal("1.0")


# --- status-code error mapping ---------------------------------------------


@pytest.mark.parametrize("status", [429, 418])
def test_rate_limit_statuses_map_to_rate_limited(status):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"msg": "too many requests"})

    with pytest.raises(ReferenceQuoteRateLimited) as excinfo:
        _provider(handler).fetch_latest("BTCUSDT")
    assert excinfo.value.code == "REFERENCE_QUOTE_RATE_LIMITED"


@pytest.mark.parametrize("status", [500, 502, 503, 504])
def test_5xx_statuses_map_to_unavailable(status):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"msg": "server error"})

    with pytest.raises(ReferenceQuoteUnavailable) as excinfo:
        _provider(handler).fetch_latest("BTCUSDT")
    assert excinfo.value.code == "REFERENCE_QUOTE_UNAVAILABLE"


def test_other_non_200_status_maps_to_unavailable():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"msg": "not found"})

    with pytest.raises(ReferenceQuoteUnavailable):
        _provider(handler).fetch_latest("BTCUSDT")


def test_timeout_maps_to_unavailable():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("timed out", request=request)

    with pytest.raises(ReferenceQuoteUnavailable) as excinfo:
        _provider(handler).fetch_latest("BTCUSDT")
    assert excinfo.value.code == "REFERENCE_QUOTE_UNAVAILABLE"


def test_connection_error_maps_to_unavailable():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    with pytest.raises(ReferenceQuoteUnavailable):
        _provider(handler).fetch_latest("BTCUSDT")


# --- payload validity -------------------------------------------------


def test_malformed_json_raises_invalid():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not json{{{")

    with pytest.raises(ReferenceQuoteInvalid) as excinfo:
        _provider(handler).fetch_latest("BTCUSDT")
    assert excinfo.value.code == "REFERENCE_QUOTE_INVALID"


def test_top_level_non_array_raises_invalid():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"not": "an array"})

    with pytest.raises(ReferenceQuoteInvalid):
        _provider(handler).fetch_latest("BTCUSDT")


def test_empty_array_raises_invalid():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[])

    with pytest.raises(ReferenceQuoteInvalid):
        _provider(handler).fetch_latest("BTCUSDT")


def test_item_non_object_raises_invalid():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=["not-an-object"])

    with pytest.raises(ReferenceQuoteInvalid):
        _provider(handler).fetch_latest("BTCUSDT")


def test_missing_price_raises_invalid():
    def handler(request: httpx.Request) -> httpx.Response:
        item = trade_item()
        del item["price"]
        return httpx.Response(200, json=[item])

    with pytest.raises(ReferenceQuoteInvalid):
        _provider(handler).fetch_latest("BTCUSDT")


@pytest.mark.parametrize("bad_price", ["not-a-number", "0", "-1", "NaN", "Infinity", None, 65432.1])
def test_invalid_price_raises_invalid(bad_price):
    def handler(request: httpx.Request) -> httpx.Response:
        item = trade_item()
        item["price"] = bad_price
        return httpx.Response(200, json=[item])

    with pytest.raises(ReferenceQuoteInvalid):
        _provider(handler).fetch_latest("BTCUSDT")


def test_missing_time_raises_invalid():
    def handler(request: httpx.Request) -> httpx.Response:
        item = trade_item()
        del item["time"]
        return httpx.Response(200, json=[item])

    with pytest.raises(ReferenceQuoteInvalid):
        _provider(handler).fetch_latest("BTCUSDT")


def test_bool_time_raises_invalid():
    def handler(request: httpx.Request) -> httpx.Response:
        item = trade_item()
        item["time"] = True
        return httpx.Response(200, json=[item])

    with pytest.raises(ReferenceQuoteInvalid):
        _provider(handler).fetch_latest("BTCUSDT")


@pytest.mark.parametrize("bad_time", [-1, -999999999999999, 99999999999999999999])
def test_negative_or_out_of_range_time_raises_invalid(bad_time):
    def handler(request: httpx.Request) -> httpx.Response:
        item = trade_item()
        item["time"] = bad_time
        return httpx.Response(200, json=[item])

    with pytest.raises(ReferenceQuoteInvalid):
        _provider(handler).fetch_latest("BTCUSDT")


# --- privacy / sanitization -------------------------------------------


def test_raw_provider_body_never_leaked_in_exception_message():
    secret_marker = "sk-super-secret-marker-0099"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text=f"internal error: {secret_marker}")

    with pytest.raises(ReferenceQuoteUnavailable) as excinfo:
        _provider(handler).fetch_latest("BTCUSDT")
    assert secret_marker not in str(excinfo.value)


def test_raw_malformed_body_never_leaked_on_invalid_json():
    secret_marker = "sk-another-secret-000111"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=f"not json {secret_marker}".encode())

    with pytest.raises(ReferenceQuoteInvalid) as excinfo:
        _provider(handler).fetch_latest("BTCUSDT")
    assert secret_marker not in str(excinfo.value)


def test_invalid_price_secret_marker_never_leaked():
    secret_marker = "sk-provider-secret-marker-123"

    def handler(request: httpx.Request) -> httpx.Response:
        item = trade_item()
        item["price"] = secret_marker
        return httpx.Response(200, json=[item])

    with pytest.raises(ReferenceQuoteInvalid) as excinfo:
        _provider(handler).fetch_latest("BTCUSDT")
    assert secret_marker not in str(excinfo.value)


def test_invalid_time_secret_marker_never_leaked():
    secret_marker = "sk-provider-secret-marker-456"

    def handler(request: httpx.Request) -> httpx.Response:
        item = trade_item()
        item["time"] = secret_marker
        return httpx.Response(200, json=[item])

    with pytest.raises(ReferenceQuoteInvalid) as excinfo:
        _provider(handler).fetch_latest("BTCUSDT")
    assert secret_marker not in str(excinfo.value)


def test_very_large_malformed_time_value_never_leaked():
    secret_marker = 99999999999999999999999999999999999999

    def handler(request: httpx.Request) -> httpx.Response:
        item = trade_item()
        item["time"] = secret_marker
        return httpx.Response(200, json=[item])

    with pytest.raises(ReferenceQuoteInvalid) as excinfo:
        _provider(handler).fetch_latest("BTCUSDT")
    assert str(secret_marker) not in str(excinfo.value)


def test_out_of_range_time_error_never_leaks_raw_value():
    def handler(request: httpx.Request) -> httpx.Response:
        item = trade_item()
        item["time"] = -999999999999999
        return httpx.Response(200, json=[item])

    with pytest.raises(ReferenceQuoteInvalid) as excinfo:
        _provider(handler).fetch_latest("BTCUSDT")
    assert "-999999999999999" not in str(excinfo.value)
