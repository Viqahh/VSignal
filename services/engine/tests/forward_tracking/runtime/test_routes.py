"""A11D at the accepted analysis boundaries: the response must not change.

Every provider dependency is overridden; no live request is made.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.api.analysis_v3 import (
    get_clock,
    get_market_data_service,
    get_news_service,
    get_quote_service,
)
from app.main import app

from ..conftest import requires_db
from . import _artifacts as art

pytestmark = requires_db

PATH = "/api/v3/analysis/BTCUSDT"
QUERY = "?timeframe=H1&trading_style=DAY_TRADE&strategy_family=TREND_FOLLOWING"
REFERENCE_TIME = art.REFERENCE_TIME


class _Market:
    def __init__(self, candles):
        self._candles = candles

    def get_analysis_history(self, **_):
        return self._candles


class _News:
    def fetch(self, **_):
        return None


class _Quote:
    def fetch_reference_quote(self, *, symbol, reference_time):
        from app.analysis import ReferenceQuote

        return ReferenceQuote(
            symbol=symbol,
            price=self.price,
            source="TEST",
            as_of=reference_time,
        )

    price = None


@pytest.fixture()
def client():
    candles = art.crypto_candles()
    quote = _Quote()
    quote.price = candles[-1].close
    app.dependency_overrides[get_market_data_service] = lambda: _Market(candles)
    app.dependency_overrides[get_news_service] = lambda: _News()
    app.dependency_overrides[get_quote_service] = lambda: quote
    app.dependency_overrides[get_clock] = lambda: (lambda: REFERENCE_TIME)
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def tracking_on(monkeypatch):
    monkeypatch.setenv("VSIGNAL_FORWARD_TRACKING_ENABLED", "true")


def _counts():
    from app.persistence.db import get_engine

    with get_engine().begin() as conn:
        return (
            conn.execute(
                text("select count(*) from forward_decision_opportunities")
            ).scalar(),
            conn.execute(text("select count(*) from forward_signals")).scalar(),
        )


def test_the_v3_response_is_unchanged_by_tracking(
    client, tracking_on, monkeypatch
) -> None:
    """Byte-identical to the same request with tracking off."""
    tracked = client.get(PATH + QUERY)
    assert tracked.status_code == 200

    monkeypatch.setenv("VSIGNAL_FORWARD_TRACKING_ENABLED", "false")
    untracked = client.get(PATH + QUERY)
    assert untracked.status_code == 200
    assert tracked.json() == untracked.json()
    # No forward field leaks into the public artifact.
    body = tracked.text
    for token in (
        "forward_signal_id",
        "forward_opportunity_id",
        "tracking_slot_key",
        "disposition",
    ):
        assert token not in body, token


def test_the_v3_route_records_exactly_one_opportunity(client, tracking_on) -> None:
    assert client.get(PATH + QUERY).status_code == 200
    opportunities, _ = _counts()
    assert opportunities == 1


def test_a_v3_retry_does_not_inflate_the_population(client, tracking_on) -> None:
    for _ in range(3):
        assert client.get(PATH + QUERY).status_code == 200
    opportunities, _ = _counts()
    assert opportunities == 1


def test_tracking_off_writes_nothing(client) -> None:
    assert client.get(PATH + QUERY).status_code == 200
    assert _counts() == (0, 0)


def test_a_tracking_failure_fails_closed_with_a_sanitized_error(
    client, tracking_on, monkeypatch
) -> None:
    """A successful decision must not silently escape the population."""
    import app.api.analysis_v3 as route

    def boom(*_args, **_kwargs):
        raise RuntimeError("secret-connection-string-should-not-appear")

    monkeypatch.setattr(route, "track_crypto_analysis_v3", boom)
    response = client.get(PATH + QUERY)
    assert response.status_code == 500
    detail = response.json()["detail"]
    assert detail["code"] == "FORWARD_TRACKING_UNAVAILABLE"
    # No raw exception or database text is surfaced.
    assert "secret-connection-string-should-not-appear" not in response.text
    assert "Traceback" not in response.text


def test_the_v3_route_still_returns_the_accepted_error_codes(
    client, tracking_on
) -> None:
    """Tracking does not displace the accepted failure contract."""
    response = client.get(
        PATH + "?timeframe=H1&trading_style=DAY_TRADE&strategy_family=NOPE"
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "UNSUPPORTED_STRATEGY_FAMILY"


def test_no_legacy_v1_or_v2_request_is_captured(client, tracking_on) -> None:
    """Only the two A11-observed surfaces are tracked."""
    for path in (
        "/api/v1/analysis/BTCUSDT?timeframe=H1",
        "/api/v2/analysis/BTCUSDT?timeframe=H1&trading_style=DAY_TRADE",
    ):
        client.get(path)
    assert _counts() == (0, 0)


# =====================================================================
# the cross-asset boundary -- both accepted endpoints
# =====================================================================

CROSS_PATHS = (
    "/api/v1/cross-assets/analysis/deterministic",
    "/api/v1/cross-assets/analysis",
)
CROSS_BODY = {
    "instrument": "EURUSD",
    "timeframe": "M5",
    "style": "DAY_TRADE",
    "strategy": "TREND_FOLLOWING",
}


@pytest.fixture()
def cross_client(monkeypatch):
    """Both endpoints over a fake analysis, with no provider contacted."""
    import app.api.cross_asset_analysis as route
    from app.api.ai_dependencies import get_explanation_provider_factory
    from app.api.cross_asset_analysis import get_clock, get_gateway

    # The route seals with the **real server clock**, so a stale analysis
    # bar would honestly be PLAN_ALREADY_EXPIRED. A current bar is used so
    # the tracked path is the one under test.
    now = datetime.now(tz=UTC).replace(second=0, microsecond=0)
    bar_open = now - timedelta(minutes=now.minute % 5 + 5)
    analysis = art.cross_asset_analysis(
        timeframe="M5",
        latest_observation=bar_open.isoformat(),
        generated_at=bar_open + timedelta(minutes=5),
    )

    async def _fake_analysis(request, gateway, clock):
        return analysis

    monkeypatch.setattr(route, "_deterministic_analysis", _fake_analysis)
    app.dependency_overrides[get_gateway] = lambda: object()
    app.dependency_overrides[get_clock] = lambda: (lambda: REFERENCE_TIME)
    app.dependency_overrides[get_explanation_provider_factory] = lambda: (lambda: None)
    with TestClient(app) as test_client:
        yield test_client, analysis
    app.dependency_overrides.clear()


@pytest.mark.parametrize("path", CROSS_PATHS)
def test_a_cross_asset_endpoint_writes_nothing_when_tracking_is_off(
    cross_client, path
) -> None:
    client, _ = cross_client
    assert client.post(path, json=CROSS_BODY).status_code == 200
    assert _counts() == (0, 0)


@pytest.mark.parametrize("path", CROSS_PATHS)
def test_a_cross_asset_endpoint_records_one_opportunity(
    cross_client, tracking_on, path
) -> None:
    client, _ = cross_client
    assert client.post(path, json=CROSS_BODY).status_code == 200
    opportunities, signals = _counts()
    assert opportunities == 1
    assert signals == 1  # an actionable intraday plan is tracked


@pytest.mark.parametrize("path", CROSS_PATHS)
def test_a_repeated_cross_asset_call_does_not_inflate_the_population(
    cross_client, tracking_on, path
) -> None:
    client, _ = cross_client
    for _ in range(3):
        assert client.post(path, json=CROSS_BODY).status_code == 200
    assert _counts() == (1, 1)


def test_both_cross_asset_endpoints_collapse_onto_one_opportunity(
    cross_client, tracking_on
) -> None:
    """The explanation one endpoint adds is not part of the frozen identity."""
    client, _ = cross_client
    for path in CROSS_PATHS:
        assert client.post(path, json=CROSS_BODY).status_code == 200
    assert _counts() == (1, 1)


@pytest.mark.parametrize("path", CROSS_PATHS)
def test_the_cross_asset_contract_is_unchanged_by_tracking(
    cross_client, tracking_on, path, monkeypatch
) -> None:
    client, _ = cross_client
    tracked = client.post(path, json=CROSS_BODY)
    assert tracked.status_code == 200

    monkeypatch.setenv("VSIGNAL_FORWARD_TRACKING_ENABLED", "false")
    untracked = client.post(path, json=CROSS_BODY)
    assert untracked.status_code == 200
    assert tracked.json() == untracked.json()
    for token in (
        "forward_signal_id",
        "forward_opportunity_id",
        "tracking_slot_key",
        "disposition",
    ):
        assert token not in tracked.text, token


@pytest.mark.parametrize("path", CROSS_PATHS)
def test_a_cross_asset_tracking_failure_is_sanitized(
    cross_client, tracking_on, path, monkeypatch
) -> None:
    import app.api.cross_asset_analysis as route

    def boom(*_args, **_kwargs):
        raise RuntimeError("secret-connection-string-should-not-appear")

    monkeypatch.setattr(route, "track_cross_asset_analysis", boom)
    client, _ = cross_client
    response = client.post(path, json=CROSS_BODY)
    assert response.status_code == 500
    assert response.json()["detail"]["code"] == "FORWARD_TRACKING_UNAVAILABLE"
    assert "secret-connection-string-should-not-appear" not in response.text
    assert "Traceback" not in response.text


def test_a_non_trackable_cross_asset_cell_records_only_an_opportunity(
    monkeypatch, tracking_on
) -> None:
    """A date-keyed D1 decision is an opportunity with no signal."""
    import app.api.cross_asset_analysis as route
    from app.api.ai_dependencies import get_explanation_provider_factory
    from app.api.cross_asset_analysis import get_clock, get_gateway
    from app.cross_asset.runtime import DataShape

    analysis = art.cross_asset_analysis(
        timeframe="D1", data_shape=DataShape.OHLC, latest_observation="2024-06-01"
    )

    async def _fake_analysis(request, gateway, clock):
        return analysis

    monkeypatch.setattr(route, "_deterministic_analysis", _fake_analysis)
    app.dependency_overrides[get_gateway] = lambda: object()
    app.dependency_overrides[get_clock] = lambda: (lambda: REFERENCE_TIME)
    app.dependency_overrides[get_explanation_provider_factory] = lambda: (lambda: None)
    try:
        with TestClient(app) as client:
            assert client.post(CROSS_PATHS[0], json=CROSS_BODY).status_code == 200
    finally:
        app.dependency_overrides.clear()
    opportunities, signals = _counts()
    assert opportunities == 1
    assert signals == 0
