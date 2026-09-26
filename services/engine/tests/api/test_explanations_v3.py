"""D165 v3 Explanation HTTP contract, fully offline."""

from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient

from app.api.ai_service import ExplanationV3HttpService
from app.api.explanations_v3 import get_explanation_v3_http_service
from app.history.signing import canonicalize_artifact, verify_capture_token
from app.main import app
from app.multi_strategy.errors import UnsupportedStrategyFamilyError
from tests.explanations.test_v3 import _build

PATH = "/api/v3/explanations/BTCUSDT"
PARAMS = {
    "timeframe": "H1",
    "trading_style": "DAY_TRADE",
    "strategy_family": "SYSTEMATIC_QUANT",
}


class StubAnalysisService:
    def build_analysis(self, **_kwargs):
        return _build()


class FailingService:
    async def explain(self, **_kwargs):
        raise UnsupportedStrategyFamilyError("unsupported strategy family")


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


def test_v3_explanation_returns_exact_analysis_and_signed_capture(
    monkeypatch, caplog: pytest.LogCaptureFixture
):
    monkeypatch.setenv("VSIGNAL_HISTORY_SIGNING_KEY", "x" * 32)
    service = ExplanationV3HttpService(StubAnalysisService(), lambda: None)
    app.dependency_overrides[get_explanation_v3_http_service] = lambda: service

    with caplog.at_level(logging.INFO, logger="vsignal.ai_explanation"):
        response = TestClient(app, raise_server_exceptions=False).post(PATH, params=PARAMS)

    assert response.status_code == 200
    body = response.json()
    analysis = _build().analysis
    assert body["analysis"] == analysis.model_dump(mode="json")
    assert body["ai_explanation"]["status"] == "UNAVAILABLE"
    assert body["ai_explanation"]["reason_code"] == "PROVIDER_UNAVAILABLE"
    assert "failure_detail" not in body["ai_explanation"]
    assert caplog.records[-1].getMessage() == (
        "ai_explanation_outcome surface=CRYPTO_V3 outcome=UNAVAILABLE"
    )
    token = response.headers["X-VSignal-History-Capture"]
    assert verify_capture_token(
        token,
        expected_artifact_type="ANALYSIS_V3",
        canonical_payload=canonicalize_artifact(analysis),
    )


def test_v3_explanation_maps_invalid_strategy_to_sanitized_400():
    app.dependency_overrides[get_explanation_v3_http_service] = lambda: FailingService()
    response = TestClient(app, raise_server_exceptions=False).post(PATH, params=PARAMS)

    assert response.status_code == 400
    assert response.json()["detail"] == {
        "code": "UNSUPPORTED_STRATEGY_FAMILY",
        "message": "unsupported strategy family",
    }
