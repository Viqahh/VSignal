"""D165 exact v3 History artifact validation and signing."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.history.errors import InvalidHistoryArtifact
from app.history.models import HistoryArtifactType, validate_artifact
from app.history.signing import canonicalize_artifact, sign_artifact, verify_capture_token
from app.multi_strategy.analysis import DecisionSupportAnalysisV3, build_analysis_snapshot_v3
from app.multi_strategy.domain import StrategyFamily
from app.trading_modes.domain import TradingStyle
from tests.trading_modes.conftest import make_candles_v2, wavy_closes


def _analysis() -> DecisionSupportAnalysisV3:
    return build_analysis_snapshot_v3(
        make_candles_v2(wavy_closes(150), timeframe="H1", symbol="BTCUSDT"),
        trading_style=TradingStyle.DAY_TRADE,
        requested_strategy_family=StrategyFamily.SYSTEMATIC_QUANT,
        reference_time=datetime(2024, 6, 1, tzinfo=UTC),
    ).analysis


def test_exact_v3_model_is_accepted_and_legacy_confusion_is_rejected():
    raw = _analysis().model_dump(mode="json")
    parsed = validate_artifact(HistoryArtifactType.ANALYSIS_V3, raw)
    assert isinstance(parsed, DecisionSupportAnalysisV3)
    assert canonicalize_artifact(parsed) == canonicalize_artifact(_analysis())

    with pytest.raises(InvalidHistoryArtifact):
        validate_artifact(HistoryArtifactType.ANALYSIS, raw)
    with pytest.raises(InvalidHistoryArtifact):
        validate_artifact(HistoryArtifactType.ANALYSIS_V3, {**raw, "strategy_analysis": {}})


def test_v3_capture_token_binds_exact_artifact(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("VSIGNAL_HISTORY_SIGNING_KEY", "x" * 32)
    analysis = _analysis()
    token = sign_artifact("ANALYSIS_V3", analysis)
    assert token is not None
    assert verify_capture_token(
        token,
        expected_artifact_type="ANALYSIS_V3",
        canonical_payload=canonicalize_artifact(analysis),
    )
    changed = analysis.model_copy(update={"trading_style": TradingStyle.SWING})
    assert not verify_capture_token(
        token,
        expected_artifact_type="ANALYSIS_V3",
        canonical_payload=canonicalize_artifact(changed),
    )
