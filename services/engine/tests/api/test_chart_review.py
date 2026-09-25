"""A3B3 `POST /api/v1/chart-review/{symbol}?timeframe=...` — fully
offline. Every test overrides the market-data/clock dependencies and the
chart-vision provider-factory dependency; no test can reach a real
Binance or Gemini network path. This route never resolves
`get_quote_service` at all — several tests below prove that directly.
"""

from __future__ import annotations

import hashlib

import pytest
from fastapi.testclient import TestClient

from app.ai_failures import AiProviderFailureReason
from app.analysis.service import build_analysis_snapshot
from app.api.ai_dependencies import get_chart_vision_provider_factory
from app.api.analysis import get_clock, get_quote_service
from app.api.chart_review import get_chart_review_analysis_service
from app.chart_review.provider import ChartVisionProviderError
from app.main import app

from .conftest import (
    REFERENCE_TIME,
    FakeChartVisionProvider,
    StubAnalysisAcquirer,
    make_available_chart_vision_response,
    make_candles,
    wavy_closes,
)

PATH = "/api/v1/chart-review/BTCUSDT"
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_VALID_PNG = _PNG_SIGNATURE + b"fake-but-signature-valid-png-payload"


class _ExplodingQuoteService:
    def fetch_reference_quote(self, **kwargs):
        raise AssertionError("chart-review route must never resolve get_quote_service")


class _ExplodingFactory:
    def __init__(self, marker: str):
        self._marker = marker
        self.calls = 0

    def __call__(self):
        self.calls += 1
        raise RuntimeError(f"provider construction exploded: {self._marker}")


def _use(
    *,
    market_data_service=None,
    chart_review_analysis_service=None,
    provider_factory=None,
    clock=None,
) -> TestClient:
    if market_data_service is not None:
        from app.api.market_data import get_service as get_market_data_service

        app.dependency_overrides[get_market_data_service] = lambda: market_data_service
    app.dependency_overrides[get_clock] = lambda: (clock or (lambda: REFERENCE_TIME))
    # Never actually part of this route's dependency graph -- overridden
    # here only so a test can prove it is never invoked.
    app.dependency_overrides[get_quote_service] = lambda: _ExplodingQuoteService()
    if chart_review_analysis_service is not None:
        app.dependency_overrides[get_chart_review_analysis_service] = (
            lambda: chart_review_analysis_service
        )
    app.dependency_overrides[get_chart_vision_provider_factory] = lambda: (
        provider_factory if provider_factory is not None else (lambda: None)
    )
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


def _build_result(symbol: str = "BTCUSDT"):
    candles = make_candles(wavy_closes(140), symbol=symbol, timeframe="H1")
    return build_analysis_snapshot(candles)


def _post(client: TestClient, *, data: bytes = _VALID_PNG, content_type: str = "image/png"):
    return client.post(
        PATH,
        params={"timeframe": "H1"},
        content=data,
        headers={"content-type": content_type},
    )


# --- available / unreadable / mismatch ------------------------------------


def test_available_returns_200_with_authoritative_snapshot_and_reading():
    build = _build_result()
    fake = FakeChartVisionProvider(response=make_available_chart_vision_response())
    client = _use(
        chart_review_analysis_service=StubAnalysisAcquirer(result=build),
        provider_factory=lambda: fake,
    )
    resp = _post(client)
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "AVAILABLE"
    snap = body["authoritative_market_snapshot"]
    assert snap["symbol"] == build.candle.symbol
    assert snap["timeframe"] == build.candle.timeframe
    assert snap["latest_close"] == str(build.candle.close)
    assert body["ai_chart_reading"] is not None
    assert body["classification"] is not None
    assert fake.calls == 1
    assert fake.closed == 1
    expected_digest = hashlib.sha256(_VALID_PNG).hexdigest()
    assert body["provenance"]["image_digest"] == expected_digest


def test_unreadable_chart_classification_preserved_at_http_200():
    build = _build_result()
    fake = FakeChartVisionProvider(
        response=make_available_chart_vision_response(output={"readable": False})
    )
    client = _use(
        chart_review_analysis_service=StubAnalysisAcquirer(result=build),
        provider_factory=lambda: fake,
    )
    resp = _post(client)
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "AVAILABLE"
    assert body["classification"] == "UNREADABLE_CHART"


def test_symbol_mismatch_reconciliation_preserved_snapshot_stays_backend_symbol():
    build = _build_result(symbol="BTCUSDT")
    output = {
        "readable": True,
        "visible_symbol": {"value": "ETHUSDT"},
        "visible_timeframe": {"value": "H1"},
        "visible_timestamp": {"value": build.candle.open_time.isoformat()},
        "visible_current_price": {"value": str(build.candle.close)},
    }
    fake = FakeChartVisionProvider(response=make_available_chart_vision_response(output=output))
    client = _use(
        chart_review_analysis_service=StubAnalysisAcquirer(result=build),
        provider_factory=lambda: fake,
    )
    resp = _post(client)
    assert resp.status_code == 200
    body = resp.json()
    assert body["classification"] == "SYMBOL_MISMATCH"
    assert body["authoritative_market_snapshot"]["symbol"] == "BTCUSDT"
    # Structural separation: the AI reading is never flattened into the
    # authoritative snapshot.
    assert "visible_symbol" not in body["authoritative_market_snapshot"]
    assert body["ai_chart_reading"]["reading"]["visible_symbol"]["value"] == "ETHUSDT"


# --- no provider / factory throws / timeout / provider error / invalid ----


def test_no_provider_degrades_to_unavailable_with_snapshot_present():
    build = _build_result()
    client = _use(
        chart_review_analysis_service=StubAnalysisAcquirer(result=build),
        provider_factory=lambda: None,
    )
    resp = _post(client)
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "UNAVAILABLE"
    assert body["authoritative_market_snapshot"]["symbol"] == build.candle.symbol


def test_provider_factory_exception_degrades_and_leaks_nothing():
    secret_marker = "sk-chart-provider-factory-secret-004"
    build = _build_result()
    factory = _ExplodingFactory(secret_marker)
    client = _use(
        chart_review_analysis_service=StubAnalysisAcquirer(result=build), provider_factory=factory
    )
    resp = _post(client)
    assert resp.status_code == 200
    assert secret_marker not in resp.text
    assert resp.json()["status"] == "UNAVAILABLE"
    assert factory.calls == 1


def test_timeout_returns_200_with_snapshot_present():
    build = _build_result()
    fake = FakeChartVisionProvider(raise_timeout=True)
    client = _use(
        chart_review_analysis_service=StubAnalysisAcquirer(result=build),
        provider_factory=lambda: fake,
    )
    resp = _post(client)
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "TIMEOUT"
    assert body["authoritative_market_snapshot"]["symbol"] == build.candle.symbol
    assert fake.closed == 1


def test_provider_error_returns_200_and_leaks_nothing():
    secret_marker = "sk-chart-provider-error-secret-005"
    build = _build_result()
    fake = FakeChartVisionProvider(
        provider_error=ChartVisionProviderError(secret_marker, retryable=False)
    )
    client = _use(
        chart_review_analysis_service=StubAnalysisAcquirer(result=build),
        provider_factory=lambda: fake,
    )
    resp = _post(client)
    assert resp.status_code == 200
    assert secret_marker not in resp.text
    body = resp.json()
    assert body["status"] == "PROVIDER_ERROR"
    assert body["failure_detail"] == "chart vision provider error"


def test_rate_limit_returns_sanitized_code_and_keeps_authoritative_snapshot():
    build = _build_result()
    fake = FakeChartVisionProvider(
        provider_error=ChartVisionProviderError(
            "raw quota body must not escape",
            retryable=False,
            reason=AiProviderFailureReason.RATE_LIMITED,
        )
    )
    client = _use(
        chart_review_analysis_service=StubAnalysisAcquirer(result=build),
        provider_factory=lambda: fake,
    )
    response = _post(client)
    body = response.json()
    assert response.status_code == 200
    assert body["failure_code"] == "RATE_LIMITED"
    assert body["authoritative_market_snapshot"]["symbol"] == build.candle.symbol
    assert "quota" not in response.text


def test_invalid_response_returns_200_with_only_fixed_failure_detail():
    build = _build_result()
    fake = FakeChartVisionProvider(
        response=make_available_chart_vision_response(
            output={"readable": True, "unexpected_extra_field": "sk-marker-006"}
        )
    )
    client = _use(
        chart_review_analysis_service=StubAnalysisAcquirer(result=build),
        provider_factory=lambda: fake,
    )
    resp = _post(client)
    assert resp.status_code == 200
    assert "sk-marker-006" not in resp.text
    body = resp.json()
    assert body["status"] == "INVALID_RESPONSE"
    assert body["failure_detail"] == "invalid chart vision response"


# --- no reference quote ----------------------------------------------------


def test_chart_review_never_resolves_reference_quote_service():
    build = _build_result()
    fake = FakeChartVisionProvider(response=make_available_chart_vision_response())
    client = _use(
        chart_review_analysis_service=StubAnalysisAcquirer(result=build),
        provider_factory=lambda: fake,
    )
    resp = _post(client)
    assert resp.status_code == 200  # would have raised AssertionError otherwise


# --- trust boundary --------------------------------------------------------


def test_spoofed_query_params_never_mutate_authoritative_snapshot():
    build = _build_result()
    fake = FakeChartVisionProvider(response=make_available_chart_vision_response())
    stub = StubAnalysisAcquirer(result=build)
    client = _use(chart_review_analysis_service=stub, provider_factory=lambda: fake)
    resp = client.post(
        PATH,
        params={
            "timeframe": "H1",
            "current_price": "1",
            "authoritative_price": "1",
            "visible_symbol": "ETHUSDT",
            "provider": "fake-spoofed",
            "technical_bias": "SELL",
        },
        content=_VALID_PNG,
        headers={"content-type": "image/png"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["authoritative_market_snapshot"]["symbol"] == build.candle.symbol
    assert body["authoritative_market_snapshot"]["technical_bias"] == build.signal.direction.value
    assert stub.calls == [{"symbol": "BTCUSDT", "timeframe": "H1"}]


# --- resource cleanup -------------------------------------------------------


def test_cleanup_exception_does_not_replace_a_valid_response():
    build = _build_result()
    fake = FakeChartVisionProvider(response=make_available_chart_vision_response())
    fake.close_should_raise = RuntimeError("sk-chart-cleanup-secret-007")
    client = _use(
        chart_review_analysis_service=StubAnalysisAcquirer(result=build),
        provider_factory=lambda: fake,
    )
    resp = _post(client)
    assert resp.status_code == 200
    assert "sk-chart-cleanup-secret-007" not in resp.text
    assert fake.closed == 1


# --- upload validation integration (route level) ---------------------------


def test_unsupported_mime_returns_415_zero_market_and_provider_calls():
    stub = StubAnalysisAcquirer(result=_build_result())
    counting_calls = {"n": 0}

    def factory():
        counting_calls["n"] += 1
        return None

    client = _use(chart_review_analysis_service=stub, provider_factory=factory)
    resp = _post(client, data=b"not-an-image", content_type="application/pdf")
    assert resp.status_code == 415
    assert resp.json()["detail"]["code"] == "UNSUPPORTED_IMAGE_MEDIA_TYPE"
    assert stub.calls == []
    assert counting_calls["n"] == 0


def test_empty_body_returns_422_zero_calls():
    stub = StubAnalysisAcquirer(result=_build_result())
    client = _use(chart_review_analysis_service=stub, provider_factory=lambda: None)
    resp = _post(client, data=b"", content_type="image/png")
    assert resp.status_code == 422
    assert resp.json()["detail"]["code"] == "EMPTY_IMAGE"
    assert stub.calls == []


def test_mime_signature_mismatch_returns_422_zero_calls():
    stub = StubAnalysisAcquirer(result=_build_result())
    client = _use(chart_review_analysis_service=stub, provider_factory=lambda: None)
    resp = _post(client, data=b"\xff\xd8\xffnotpng", content_type="image/png")
    assert resp.status_code == 422
    assert resp.json()["detail"]["code"] == "INVALID_IMAGE_CONTENT"
    assert stub.calls == []


def test_symbol_validated_before_image_processing():
    """An unsupported symbol is rejected before the (deliberately
    invalid) image body is ever inspected."""
    stub = StubAnalysisAcquirer(result=_build_result())
    client = _use(chart_review_analysis_service=stub, provider_factory=lambda: None)
    resp = client.post(
        "/api/v1/chart-review/DOGEUSDT",
        params={"timeframe": "H1"},
        content=b"not-even-close-to-an-image",
        headers={"content-type": "application/pdf"},
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "UNSUPPORTED_SYMBOL"
    assert stub.calls == []
