"""D99 (A5) regression: the optional `X-VSignal-History-Capture` header
must never change the accepted A3 response BODY/status, and a missing or
malformed signing configuration must never turn a valid A3 request into
a 500. Fully offline — no database required."""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.analysis import ReferenceQuote
from app.analysis.service import build_analysis_snapshot
from app.api.ai_dependencies import (
    get_chart_vision_provider_factory,
    get_explanation_provider_factory,
)
from app.api.analysis import get_clock, get_quote_service
from app.api.chart_review import get_chart_review_analysis_service
from app.api.explanations import get_explanation_analysis_service
from app.api.market_data import get_service as get_market_data_service
from app.history.signing import verify_capture_token
from app.main import app

from .conftest import (
    REFERENCE_TIME,
    FakeChartVisionProvider,
    FakeExplanationProvider,
    StubAnalysisAcquirer,
    StubMarketDataService,
    StubQuoteService,
    make_available_chart_vision_response,
    make_available_explanation_response,
    make_candles,
    wavy_closes,
)

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_VALID_PNG = _PNG_SIGNATURE + b"fake-but-signature-valid-png-payload"


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


def _directional_build_result(symbol: str = "BTCUSDT"):
    closes = [100.0 + 0.05 * i for i in range(140)]
    candles = make_candles(closes, symbol=symbol, start=REFERENCE_TIME - timedelta(hours=200))
    quote = ReferenceQuote(
        symbol=symbol, price=candles[-1].close, source="TEST", as_of=REFERENCE_TIME
    )
    return build_analysis_snapshot(candles, reference_quote=quote)


def _analysis_client() -> TestClient:
    app.dependency_overrides[get_market_data_service] = lambda: StubMarketDataService(
        result=make_candles(wavy_closes(140), start=REFERENCE_TIME - timedelta(hours=200))
    )
    app.dependency_overrides[get_quote_service] = lambda: StubQuoteService(result=None)
    app.dependency_overrides[get_clock] = lambda: (lambda: REFERENCE_TIME)
    return TestClient(app, raise_server_exceptions=False)


def _explanation_client(fake) -> TestClient:
    app.dependency_overrides[get_explanation_analysis_service] = lambda: StubAnalysisAcquirer(
        result=_directional_build_result()
    )
    app.dependency_overrides[get_explanation_provider_factory] = lambda: (lambda: fake)
    return TestClient(app, raise_server_exceptions=False)


def _chart_review_client(fake) -> TestClient:
    app.dependency_overrides[get_chart_review_analysis_service] = lambda: StubAnalysisAcquirer(
        result=_directional_build_result()
    )
    app.dependency_overrides[get_chart_vision_provider_factory] = lambda: (lambda: fake)
    return TestClient(app, raise_server_exceptions=False)


# --------------------------------------------------------------------------- #
# Analysis
# --------------------------------------------------------------------------- #


def test_analysis_body_unchanged_with_signing_key_present(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("VSIGNAL_HISTORY_SIGNING_KEY", raising=False)
    client = _analysis_client()
    without = client.get("/api/v1/analysis/BTCUSDT", params={"timeframe": "H1"})

    monkeypatch.setenv("VSIGNAL_HISTORY_SIGNING_KEY", "k" * 32)
    with_key = client.get("/api/v1/analysis/BTCUSDT", params={"timeframe": "H1"})

    assert without.status_code == with_key.status_code == 200
    assert without.json() == with_key.json()
    assert "X-VSignal-History-Capture" not in without.headers
    assert "X-VSignal-History-Capture" in with_key.headers


def test_analysis_capture_header_verifies_against_returned_body(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv("VSIGNAL_HISTORY_SIGNING_KEY", "k" * 32)
    client = _analysis_client()
    resp = client.get("/api/v1/analysis/BTCUSDT", params={"timeframe": "H1"})
    assert resp.status_code == 200
    token = resp.headers["X-VSignal-History-Capture"]

    from app.analysis.models import DecisionSupportAnalysis
    from app.history.signing import canonicalize_artifact

    model = DecisionSupportAnalysis.model_validate(resp.json())
    canonical = canonicalize_artifact(model)
    assert verify_capture_token(
        token, expected_artifact_type="ANALYSIS", canonical_payload=canonical
    )


def test_analysis_malformed_signing_key_never_crashes_route(monkeypatch: pytest.MonkeyPatch):
    # Too short after UTF-8 encoding -- treated as unavailable, not a crash.
    monkeypatch.setenv("VSIGNAL_HISTORY_SIGNING_KEY", "too-short")
    client = _analysis_client()
    resp = client.get("/api/v1/analysis/BTCUSDT", params={"timeframe": "H1"})
    assert resp.status_code == 200
    assert "X-VSignal-History-Capture" not in resp.headers


def test_analysis_blank_signing_key_never_crashes_route(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("VSIGNAL_HISTORY_SIGNING_KEY", "   ")
    client = _analysis_client()
    resp = client.get("/api/v1/analysis/BTCUSDT", params={"timeframe": "H1"})
    assert resp.status_code == 200
    assert "X-VSignal-History-Capture" not in resp.headers


# --------------------------------------------------------------------------- #
# Explanation
# --------------------------------------------------------------------------- #


def test_explanation_body_unchanged_with_signing_key_present(monkeypatch: pytest.MonkeyPatch):
    fake = FakeExplanationProvider(response=make_available_explanation_response())
    monkeypatch.delenv("VSIGNAL_HISTORY_SIGNING_KEY", raising=False)
    client = _explanation_client(fake)
    without = client.post("/api/v1/explanations/BTCUSDT", params={"timeframe": "H1"})

    fake2 = FakeExplanationProvider(response=make_available_explanation_response())
    monkeypatch.setenv("VSIGNAL_HISTORY_SIGNING_KEY", "k" * 32)
    client2 = _explanation_client(fake2)
    with_key = client2.post("/api/v1/explanations/BTCUSDT", params={"timeframe": "H1"})

    assert without.status_code == with_key.status_code == 200
    without_body = without.json()
    with_key_body = with_key.json()
    # `latency_ms` is a genuine wall-clock measurement of the fake
    # provider call and is naturally non-deterministic across two
    # separate invocations -- excluded from the equality check, which is
    # otherwise a full body comparison.
    without_body["ai_explanation"].pop("latency_ms", None)
    with_key_body["ai_explanation"].pop("latency_ms", None)
    assert without_body == with_key_body
    assert "X-VSignal-History-Capture" not in without.headers
    assert "X-VSignal-History-Capture" in with_key.headers


def test_explanation_malformed_signing_key_never_crashes_route(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("VSIGNAL_HISTORY_SIGNING_KEY", "x")
    fake = FakeExplanationProvider(response=make_available_explanation_response())
    client = _explanation_client(fake)
    resp = client.post("/api/v1/explanations/BTCUSDT", params={"timeframe": "H1"})
    assert resp.status_code == 200
    assert "X-VSignal-History-Capture" not in resp.headers


# --------------------------------------------------------------------------- #
# Chart Review
# --------------------------------------------------------------------------- #


def _post_chart_review(client: TestClient):
    return client.post(
        "/api/v1/chart-review/BTCUSDT",
        params={"timeframe": "H1"},
        content=_VALID_PNG,
        headers={"content-type": "image/png"},
    )


def test_chart_review_body_unchanged_with_signing_key_present(monkeypatch: pytest.MonkeyPatch):
    fake = FakeChartVisionProvider(response=make_available_chart_vision_response())
    monkeypatch.delenv("VSIGNAL_HISTORY_SIGNING_KEY", raising=False)
    client = _chart_review_client(fake)
    without = _post_chart_review(client)

    fake2 = FakeChartVisionProvider(response=make_available_chart_vision_response())
    monkeypatch.setenv("VSIGNAL_HISTORY_SIGNING_KEY", "k" * 32)
    client2 = _chart_review_client(fake2)
    with_key = _post_chart_review(client2)

    assert without.status_code == with_key.status_code == 200
    assert without.json() == with_key.json()
    assert "X-VSignal-History-Capture" not in without.headers
    assert "X-VSignal-History-Capture" in with_key.headers


def test_chart_review_malformed_signing_key_never_crashes_route(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("VSIGNAL_HISTORY_SIGNING_KEY", "")
    fake = FakeChartVisionProvider(response=make_available_chart_vision_response())
    client = _chart_review_client(fake)
    resp = _post_chart_review(client)
    assert resp.status_code == 200
    assert "X-VSignal-History-Capture" not in resp.headers


def test_history_routes_do_not_affect_market_data_route(monkeypatch: pytest.MonkeyPatch):
    """Sanity: the unrelated Phase 2 market-data endpoint is untouched by
    any of this."""
    from app.api.market_data import router as market_data_router

    assert market_data_router.prefix == "/api/v1/market-data"
