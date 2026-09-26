"""D165.2 snapshot-bound explanation security and orchestration tests."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api.ai_dependencies import get_explanation_provider_factory
from app.history.signing import canonicalize_artifact, sign_artifact, verify_capture_token
from app.main import app
from app.multi_strategy.domain import StrategyFamily
from app.signals.models import Direction
from app.snapshot_signing import (
    TOKEN_TTL_SECONDS,
    sign_explanation_snapshot,
    verify_explanation_snapshot,
)
from tests.cross_asset.test_d163c_explanation import _analysis as cross_analysis
from tests.history.test_signing import _analysis as legacy_analysis


@pytest.fixture(autouse=True)
def _setup(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("VSIGNAL_HISTORY_SIGNING_KEY", "s" * 32)
    app.dependency_overrides[get_explanation_provider_factory] = lambda: (lambda: None)
    yield
    app.dependency_overrides.clear()


def test_exact_artifact_token_round_trip_and_expiry() -> None:
    artifact = legacy_analysis()
    token = sign_explanation_snapshot("ANALYSIS", artifact, now=1_000)
    assert token is not None
    assert verify_explanation_snapshot(
        token,
        expected_snapshot_type="ANALYSIS",
        artifact=artifact,
        now=1_000 + TOKEN_TTL_SECONDS,
    )
    assert not verify_explanation_snapshot(
        token,
        expected_snapshot_type="ANALYSIS",
        artifact=artifact,
        now=1_001 + TOKEN_TTL_SECONDS,
    )


@pytest.mark.parametrize(
    "mutated",
    [
        legacy_analysis().model_copy(
            update={
                "technical_analysis": legacy_analysis().technical_analysis.model_copy(
                    update={"technical_bias": Direction.SELL}
                )
            }
        ),
        legacy_analysis().model_copy(
            update={
                "technical_analysis": legacy_analysis().technical_analysis.model_copy(
                    update={"signal_strength": 1}
                )
            }
        ),
    ],
)
def test_modified_direction_or_signal_strength_is_rejected(mutated) -> None:
    original = legacy_analysis()
    token = sign_explanation_snapshot("ANALYSIS", original, now=1_000)
    assert token is not None
    assert not verify_explanation_snapshot(
        token,
        expected_snapshot_type="ANALYSIS",
        artifact=mutated,
        now=1_000,
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("entry", "999"),
        ("stop_loss", "998"),
        ("take_profit", "1001"),
        ("strategy_used", StrategyFamily.MEAN_REVERSION),
    ],
)
def test_modified_cross_asset_trade_or_strategy_field_is_rejected(
    field: str,
    value: object,
) -> None:
    original = cross_analysis()
    token = sign_explanation_snapshot("CROSS_ASSET_ANALYSIS", original, now=1_000)
    assert token is not None
    mutated = original.model_copy(update={field: value})
    assert not verify_explanation_snapshot(
        token,
        expected_snapshot_type="CROSS_ASSET_ANALYSIS",
        artifact=mutated,
        now=1_000,
    )


def test_token_for_artifact_a_cannot_explain_artifact_b() -> None:
    artifact_a = legacy_analysis()
    artifact_b = artifact_a.model_copy(
        update={
            "technical_analysis": artifact_a.technical_analysis.model_copy(
                update={"technical_score": 4}
            )
        }
    )
    token = sign_explanation_snapshot("ANALYSIS", artifact_a, now=1_000)
    assert token is not None
    assert not verify_explanation_snapshot(
        token,
        expected_snapshot_type="ANALYSIS",
        artifact=artifact_b,
        now=1_000,
    )


def test_history_and_explanation_tokens_are_mechanically_separate() -> None:
    artifact = legacy_analysis()
    history_token = sign_artifact("ANALYSIS", artifact)
    explanation_token = sign_explanation_snapshot("ANALYSIS", artifact)
    assert history_token is not None and explanation_token is not None
    assert not verify_explanation_snapshot(
        history_token,
        expected_snapshot_type="ANALYSIS",
        artifact=artifact,
    )
    assert not verify_capture_token(
        explanation_token,
        expected_artifact_type="ANALYSIS",
        canonical_payload=canonicalize_artifact(artifact),
    )


def test_snapshot_endpoint_uses_exact_body_without_market_data_refetch() -> None:
    artifact = legacy_analysis()
    token = sign_explanation_snapshot("ANALYSIS", artifact)
    assert token is not None

    response = TestClient(app, raise_server_exceptions=False).post(
        "/api/v1/snapshot-explanations/analysis",
        headers={"X-VSignal-Explanation-Snapshot": token},
        json=artifact.model_dump(mode="json"),
    )

    assert response.status_code == 200
    assert response.json()["analysis"] == artifact.model_dump(mode="json")
    assert response.json()["ai_explanation"]["status"] == "UNAVAILABLE"
    assert response.headers.get("X-VSignal-History-Capture") is not None


def test_snapshot_endpoint_rejects_modified_body_before_provider_construction() -> None:
    artifact = legacy_analysis()
    token = sign_explanation_snapshot("ANALYSIS", artifact)
    assert token is not None
    calls = 0

    def factory():
        nonlocal calls
        calls += 1
        return None

    app.dependency_overrides[get_explanation_provider_factory] = lambda: factory
    mutated = artifact.model_copy(
        update={
            "technical_analysis": artifact.technical_analysis.model_copy(
                update={"signal_strength": 2}
            )
        }
    )
    response = TestClient(app, raise_server_exceptions=False).post(
        "/api/v1/snapshot-explanations/analysis",
        headers={"X-VSignal-Explanation-Snapshot": token},
        json=mutated.model_dump(mode="json"),
    )

    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "INVALID_EXPLANATION_SNAPSHOT"
    assert calls == 0
