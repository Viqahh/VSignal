"""D156 cross-asset HTTP boundary + accepted-crypto regression.

Offline only: the catalog needs no provider, and every candle request in
this module resolves to a fail-closed path before any socket is opened.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app

REQUIRED_SUPERVISOR_MARKETS = {
    "FOREX": {"EURUSD", "GBPUSD", "USDJPY", "AUDUSD"},
    "METAL": {"XAUUSD", "XAGUSD"},
    "ENERGY": {"WTIUSD", "BRENTUSD"},
    "INDEX": {"SPX", "NDX", "DJI", "DAX40"},
}


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(app)


# -- 11. the catalog contains every requested supervisor market -------------


def test_d156_11_catalog_contains_all_requested_supervisor_markets(client: TestClient):
    response = client.get("/api/v1/cross-assets")
    assert response.status_code == 200
    body = response.json()

    assert body["count"] == 12
    assert body["supported_timeframes"] == ["M1", "M5", "M15", "M30", "H1", "H4", "D1"]

    by_class: dict[str, set[str]] = {}
    for entry in body["instruments"]:
        by_class.setdefault(entry["asset_class"], set()).add(entry["instrument"])
    assert by_class == REQUIRED_SUPERVISOR_MARKETS

    names = {e["instrument"]: e["display_name"] for e in body["instruments"]}
    assert names["XAUUSD"] == "Gold (XAU/USD)"
    assert names["XAGUSD"] == "Silver (XAG/USD)"
    assert names["SPX"] == "S&P 500"
    assert names["DAX40"] == "DAX 40"


def test_d156_11b_catalog_exposes_no_secret_or_vendor_ticker(client: TestClient):
    raw = client.get("/api/v1/cross-assets").text
    for forbidden in ("apikey", "api_key", "twelve_data_api_key", "twelvedata.com",
                      "Authorization", "https://", "secret"):
        assert forbidden not in raw, forbidden

    # The vendor *ticker* never crosses the boundary. `display_name` may
    # legitimately read "EUR/USD" -- that is a human label VSignal owns,
    # not the vendor's routing key, and it lives in a different field.
    entry = client.get("/api/v1/cross-assets/EURUSD").json()
    assert entry["provider"] == "TWELVE_DATA"       # vendor name only
    assert "provider_ticker" not in entry
    assert set(entry) == {
        "instrument", "display_name", "asset_class", "quote_currency",
        "denominated_in", "supported_timeframes", "volume_semantics",
        "data_status", "provider", "provider_note", "market_available",
        # D159: what a free provider was *verified* to serve, separate
        # from the canonical product timeframes above.
        "verified_capabilities",
    }


def test_d156_11c_catalog_separates_availability_from_data_status(client: TestClient):
    for entry in client.get("/api/v1/cross-assets").json()["instruments"]:
        assert entry["market_available"] is True
        # D157: no "connected" status exists -- configuration is not
        # connectivity, and the catalog makes no provider request.
        assert entry["data_status"] in {"PROVIDER_CONFIGURED", "PROVIDER_NOT_AVAILABLE"}
        assert "CONNECT" not in entry["data_status"]


def test_d156_11d_unknown_instrument_is_a_stable_400(client: TestClient):
    response = client.get("/api/v1/cross-assets/SPY")
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "UNSUPPORTED_INSTRUMENT"


@pytest.mark.parametrize("instrument", ["SPX", "NDX", "DJI", "DAX40", "WTIUSD", "BRENTUSD"])
def test_d156_11e_unresolved_instruments_fail_closed_over_http(
    client: TestClient, instrument: str
):
    response = client.get(f"/api/v1/cross-assets/{instrument}/candles?timeframe=H1")
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "CROSS_ASSET_PROVIDER_NOT_AVAILABLE"
    assert "candles" not in response.json()


def test_d156_11f_bad_timeframe_rejected_before_any_provider_work(client: TestClient):
    response = client.get("/api/v1/cross-assets/EURUSD/candles?timeframe=W1")
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "UNSUPPORTED_TIMEFRAME"


def test_d157_d1_fetch_fails_closed_over_http(client: TestClient):
    """D1 is a canonical product timeframe but not a verified Twelve Data
    capability, so it is a 503 capability error -- not a 400 (the input
    was valid) and never an invented daily bar."""
    response = client.get("/api/v1/cross-assets/EURUSD/candles?timeframe=D1")
    assert response.status_code == 503
    body = response.json()["detail"]
    assert body["code"] == "CROSS_ASSET_PROVIDER_TIMEFRAME_UNSUPPORTED"
    assert "candles" not in response.json()
    # D1 is still advertised as a canonical product timeframe
    catalog_entry = client.get("/api/v1/cross-assets/EURUSD").json()
    assert "D1" in catalog_entry["supported_timeframes"]


def test_d156_11g_no_cross_asset_signal_endpoint_exists():
    """D156 adds catalog + candles only. Any BUY/SELL, direction, TP, SL,
    risk or scanner route on this prefix would be unvalidated calibration."""
    cross_asset_paths = [
        path
        for path in app.openapi()["paths"]
        if path.startswith("/api/v1/cross-assets")
    ]
    assert sorted(cross_asset_paths) == [
        "/api/v1/cross-assets",
        "/api/v1/cross-assets/{instrument}",
        "/api/v1/cross-assets/{instrument}/candles",
    ]
    for path in cross_asset_paths:
        for forbidden in ("signal", "analysis", "scanner", "risk", "performance"):
            assert forbidden not in path


# -- 12. the accepted v1/v2/v3 crypto routes regress unchanged --------------


def test_d156_12_accepted_crypto_routes_still_registered():
    paths = set(app.openapi()["paths"])
    for required in (
        "/api/v1/analysis/{symbol}",
        "/api/v2/analysis/{symbol}",
        "/api/v3/analysis/{symbol}",
        "/api/v1/market-data/{symbol}/candles",
    ):
        assert required in paths, required


def test_d156_12b_crypto_symbols_are_not_accepted_by_the_cross_asset_boundary(
    client: TestClient,
):
    for symbol in ("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"):
        assert client.get(f"/api/v1/cross-assets/{symbol}").status_code == 400


def test_d156_12c_cross_asset_instruments_are_not_accepted_by_crypto_routes(
    client: TestClient,
):
    """The reverse direction: a cross-asset instrument must never reach the
    accepted crypto analysis semantics."""
    for instrument in ("EURUSD", "XAUUSD", "SPX"):
        response = client.get(
            f"/api/v3/analysis/{instrument}"
            "?timeframe=H1&trading_style=DAY_TRADE&strategy_family=AUTO"
        )
        assert response.status_code == 400
        assert response.json()["detail"]["code"] == "UNSUPPORTED_SYMBOL"
