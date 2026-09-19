"""A3A version provenance: every version field is the canonical constant
imported from its owning package, and A3A's own contract version is exact."""

from __future__ import annotations

from app.analysis import DECISION_SUPPORT_ANALYSIS_VERSION, build_analysis_snapshot
from app.features import FEATURE_VERSION
from app.risk import RISK_VERSION
from app.signals import STRATEGY_VERSION

from .conftest import make_candles, wavy_closes


def test_analysis_contract_version_is_exact():
    assert DECISION_SUPPORT_ANALYSIS_VERSION == "decision-support-analysis-v0.1"


def test_versions_block_uses_canonical_constants():
    candles = make_candles(wavy_closes(140))
    result = build_analysis_snapshot(candles)
    versions = result.analysis.versions
    assert versions.contract_version == DECISION_SUPPORT_ANALYSIS_VERSION
    assert versions.feature_version == FEATURE_VERSION == "features-v0.1"
    assert versions.strategy_version == STRATEGY_VERSION == "trend-baseline-v0.1"
    assert versions.risk_version == RISK_VERSION == "risk-v0.1"


def test_analysis_top_level_contract_version_matches():
    candles = make_candles(wavy_closes(140))
    result = build_analysis_snapshot(candles)
    assert result.analysis.contract_version == DECISION_SUPPORT_ANALYSIS_VERSION


def test_feature_and_signal_objects_carry_canonical_versions_too():
    candles = make_candles(wavy_closes(140))
    result = build_analysis_snapshot(candles)
    assert result.features.feature_version == FEATURE_VERSION
    assert result.signal.feature_version == FEATURE_VERSION
    assert result.signal.strategy_version == STRATEGY_VERSION
