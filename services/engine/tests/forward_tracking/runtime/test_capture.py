"""A11D capture proofs: accepted runtime artifact -> frozen dispositions.

Pure. No provider, no database, no clock beyond the injected `sealed_at`.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.cross_asset.domain import AssetClass
from app.cross_asset.runtime import DataShape
from app.forward_tracking import (
    AnchorKind,
    ForwardSurface,
    OpportunityDisposition,
    first_admissible_market_key,
)
from app.forward_tracking.runtime.capture import cross_asset_capture, crypto_capture
from app.multi_strategy.analysis import (
    RiskScenarioStatusV3,
    RiskScenarioV3,
    StrategyAnalysisStatus,
    StrategyAnalysisV3,
)
from app.multi_strategy.domain import StrategyFamily
from app.signals.models import Direction
from app.trading_modes.domain import TradingStyle
from app.trading_modes.risk import STYLE_HORIZON_SECONDS

from . import _artifacts as art

SEAL = datetime(2024, 6, 1, 1, 0, tzinfo=UTC)
_D = OpportunityDisposition


# =====================================================================
# crypto v3
# =====================================================================


def test_an_actionable_plan_becomes_one_tracked_signal() -> None:
    analysis = art.actionable_crypto_analysis()
    capture = crypto_capture(analysis, sealed_at=SEAL)
    assert capture.opportunity.disposition is _D.TRACKED_SIGNAL
    assert capture.signal is not None
    assert capture.opportunity.forward_signal_id == capture.signal.forward_signal_id


def test_the_sealed_signal_mirrors_the_runtime_artifact_exactly() -> None:
    """Nothing is re-derived: every field comes from the published plan."""
    analysis = art.actionable_crypto_analysis()
    decision = analysis.risk_scenario.decision
    assert decision is not None
    candle = analysis.market_overview.latest_closed_candle
    signal = crypto_capture(analysis, sealed_at=SEAL).signal
    assert signal is not None

    assert signal.surface is ForwardSurface.CRYPTO_V3
    assert signal.analysis_contract_version == analysis.contract_version
    assert signal.asset_family == "CRYPTO"
    assert signal.instrument == analysis.market_overview.symbol
    assert signal.timeframe == analysis.market_overview.timeframe
    assert signal.data_shape == "OHLC"
    assert signal.trading_style == analysis.trading_style.value
    assert signal.requested_strategy_family == analysis.requested_strategy_family.value
    assert signal.selected_strategy_family == analysis.selected_strategy_family.value
    assert signal.direction == decision.direction.value
    assert signal.analysis_bar_open_time == candle.open_time
    assert signal.analysis_bar_close_time == candle.close_time
    assert signal.entry == decision.entry
    assert signal.stop == decision.stop
    assert signal.expires_at == decision.expires_at
    assert signal.target_policy_version == decision.risk_version
    # Target levels and prices, exactly as risk published them.
    assert signal.target_geometry == ";".join(
        f"{target.level}={target.price:f}".rstrip("0").rstrip(".")
        for target in decision.targets
    )
    # Accepted version adapter, not invented strings.
    assert signal.feature_version == analysis.versions.feature_version
    assert signal.strategy_version == analysis.versions.strategy_version
    assert signal.risk_version == analysis.versions.risk_version
    # A manual request genuinely has no router; the literal marker is used.
    assert signal.router_version == "NONE"
    assert signal.source_provider == analysis.market_overview.market_data_provider
    assert signal.entry_source == analysis.risk_scenario.entry_source


def test_the_causal_cut_uses_the_server_seal_not_generated_at() -> None:
    analysis = art.actionable_crypto_analysis()
    candle = analysis.market_overview.latest_closed_candle
    # A seal well after the analysis bar closed: the cut must follow the
    # seal, so an ingestion delay cannot admit an already-closed bar.
    late = candle.close_time + timedelta(hours=3)
    signal = crypto_capture(analysis, sealed_at=late).signal
    assert signal is not None
    assert signal.sealed_at == late
    assert signal.first_admissible_market_key == first_admissible_market_key(
        sealed_at=late,
        analysis_bar_close_time=candle.close_time,
        timeframe=signal.timeframe,
    )
    assert signal.first_admissible_market_key > candle.close_time


def test_a_genuine_no_trade_is_an_opportunity_with_no_signal() -> None:
    analysis = art.crypto_analysis()  # the real scorer returns NO_TRADE
    assert analysis.strategy_analysis.status is StrategyAnalysisStatus.AVAILABLE
    capture = crypto_capture(analysis, sealed_at=SEAL)
    assert capture.opportunity.disposition is _D.NO_TRADE
    assert capture.opportunity.direction == "NO_TRADE"
    assert capture.signal is None


def test_an_unavailable_strategy_is_analysis_unavailable() -> None:
    analysis = art.actionable_crypto_analysis()
    broken = analysis.model_copy(
        update={
            "selected_strategy_family": StrategyFamily.NEWS,
            "strategy_analysis": StrategyAnalysisV3(
                status=StrategyAnalysisStatus.UNAVAILABLE,
                decision=None,
                unavailable_reason="NEWS_PROVIDER_UNAVAILABLE",
                routing_audit=None,
                news_evidence=None,
            ),
            "risk_scenario": RiskScenarioV3(
                status=RiskScenarioStatusV3.UNAVAILABLE_STRATEGY,
                analysis_price=Decimal("100"),
            ),
        }
    )
    capture = crypto_capture(broken, sealed_at=SEAL)
    assert capture.opportunity.disposition is _D.ANALYSIS_UNAVAILABLE
    assert capture.signal is None


def test_an_unavailable_risk_scenario_is_analysis_unavailable() -> None:
    """A strategy without a sealable plan is never manufactured into one."""
    analysis = art.actionable_crypto_analysis()
    broken = analysis.model_copy(
        update={
            "risk_scenario": RiskScenarioV3(
                status=RiskScenarioStatusV3.UNAVAILABLE_NO_REFERENCE_ENTRY,
                analysis_price=Decimal("100"),
            )
        }
    )
    capture = crypto_capture(broken, sealed_at=SEAL)
    assert capture.opportunity.disposition is _D.ANALYSIS_UNAVAILABLE
    assert capture.signal is None


def test_an_already_expired_plan_is_plan_already_expired() -> None:
    analysis = art.actionable_crypto_analysis()
    decision = analysis.risk_scenario.decision
    assert decision is not None and decision.expires_at is not None
    capture = crypto_capture(
        analysis, sealed_at=decision.expires_at + timedelta(seconds=1)
    )
    assert capture.opportunity.disposition is _D.PLAN_ALREADY_EXPIRED
    assert capture.signal is None


def test_a_plan_missing_its_expiry_is_analysis_unavailable() -> None:
    analysis = art.actionable_crypto_analysis()
    decision = analysis.risk_scenario.decision
    assert decision is not None
    broken = analysis.model_copy(
        update={
            "risk_scenario": analysis.risk_scenario.model_copy(
                update={"decision": decision.model_copy(update={"expires_at": None})}
            )
        }
    )
    capture = crypto_capture(broken, sealed_at=SEAL)
    assert capture.opportunity.disposition is _D.ANALYSIS_UNAVAILABLE


def test_the_crypto_anchor_is_the_exact_bar_open() -> None:
    analysis = art.actionable_crypto_analysis()
    capture = crypto_capture(analysis, sealed_at=SEAL)
    candle = analysis.market_overview.latest_closed_candle
    assert capture.opportunity.anchor_kind is AnchorKind.BAR_OPEN_UTC
    assert capture.opportunity.anchor_value == candle.open_time.isoformat(
        timespec="seconds"
    )


def test_only_the_five_frozen_dispositions_are_reachable() -> None:
    assert {d.value for d in OpportunityDisposition} == {
        "TRACKED_SIGNAL",
        "NO_TRADE",
        "ANALYSIS_UNAVAILABLE",
        "SURFACE_NOT_TRACKABLE",
        "PLAN_ALREADY_EXPIRED",
    }


# =====================================================================
# cross-asset
# =====================================================================


@pytest.mark.parametrize("timeframe", ["M1", "M5", "M15", "M30", "H1", "H4"])
def test_every_intraday_cell_can_be_tracked(timeframe) -> None:
    bar_open = datetime(2024, 6, 1, 0, 0, tzinfo=UTC)
    analysis = art.cross_asset_analysis(
        timeframe=timeframe, latest_observation=bar_open.isoformat()
    )
    capture = cross_asset_capture(analysis, sealed_at=bar_open)
    assert capture.opportunity.disposition is _D.TRACKED_SIGNAL
    assert capture.signal is not None
    assert capture.signal.timeframe == timeframe
    assert capture.signal.target_geometry == "PRIMARY=110"


def test_the_cross_asset_expiry_is_derived_from_the_analysis_bar() -> None:
    """A11A §5.3: never from `sealed_at`, so server latency cannot extend
    a plan's life."""
    bar_open = datetime(2024, 6, 1, 0, 0, tzinfo=UTC)
    analysis = art.cross_asset_analysis(
        timeframe="M5", latest_observation=bar_open.isoformat()
    )
    early = cross_asset_capture(analysis, sealed_at=bar_open).signal
    late = cross_asset_capture(
        analysis, sealed_at=bar_open + timedelta(minutes=30)
    ).signal
    assert early is not None and late is not None
    bar_close = bar_open + timedelta(minutes=5)
    expected = bar_close + timedelta(
        seconds=STYLE_HORIZON_SECONDS[TradingStyle.DAY_TRADE]
    )
    assert early.expires_at == expected
    assert late.expires_at == expected  # unchanged by the later seal


@pytest.mark.parametrize(
    ("timeframe", "shape", "anchor_kind"),
    [
        ("D1", DataShape.OHLC, AnchorKind.SESSION_DATE),
        (None, DataShape.DAILY_REFERENCE, AnchorKind.OBSERVED_DATE),
    ],
)
def test_a_date_keyed_actionable_cell_is_surface_not_trackable(
    timeframe, shape, anchor_kind
) -> None:
    analysis = art.cross_asset_analysis(
        timeframe=timeframe, data_shape=shape, latest_observation="2024-06-01"
    )
    capture = cross_asset_capture(analysis, sealed_at=SEAL)
    assert capture.opportunity.disposition is _D.SURFACE_NOT_TRACKABLE
    assert capture.signal is None
    assert capture.opportunity.anchor_kind is anchor_kind
    # No midnight UTC is manufactured for a date-keyed surface.
    assert capture.opportunity.anchor_value == "2024-06-01"
    assert capture.opportunity.analysis_bar_open_time is None
    assert capture.opportunity.analysis_bar_close_time is None


def test_a_cross_asset_no_trade_is_no_trade_even_on_a_date_cell() -> None:
    analysis = art.cross_asset_analysis(
        timeframe="D1",
        data_shape=DataShape.OHLC,
        direction=Direction.NO_TRADE,
        latest_observation="2024-06-01",
    )
    capture = cross_asset_capture(analysis, sealed_at=SEAL)
    assert capture.opportunity.disposition is _D.NO_TRADE
    assert capture.signal is None


def test_an_already_expired_cross_asset_plan_is_plan_already_expired() -> None:
    bar_open = datetime(2024, 6, 1, 0, 0, tzinfo=UTC)
    analysis = art.cross_asset_analysis(
        timeframe="M5",
        style=TradingStyle.SCALPING,
        latest_observation=bar_open.isoformat(),
    )
    horizon = STYLE_HORIZON_SECONDS[TradingStyle.SCALPING]
    late = bar_open + timedelta(minutes=5, seconds=horizon + 1)
    capture = cross_asset_capture(analysis, sealed_at=late)
    assert capture.opportunity.disposition is _D.PLAN_ALREADY_EXPIRED
    assert capture.signal is None


@pytest.mark.parametrize(
    ("instrument", "asset_class"),
    [
        ("EURUSD", AssetClass.FOREX),
        ("XAUUSD", AssetClass.METAL),
        ("WTIUSD", AssetClass.ENERGY),
        ("SPX", AssetClass.INDEX),
    ],
)
def test_the_instrument_asset_class_relation_is_carried_through(
    instrument, asset_class
) -> None:
    bar_open = datetime(2024, 6, 1, 0, 0, tzinfo=UTC)
    analysis = art.cross_asset_analysis(
        instrument=instrument,
        asset_class=asset_class,
        latest_observation=bar_open.isoformat(),
    )
    capture = cross_asset_capture(analysis, sealed_at=bar_open)
    assert capture.signal is not None
    assert capture.signal.asset_family == asset_class.value
    assert capture.signal.instrument == instrument


def test_the_cross_asset_version_adapter_marks_genuine_absences() -> None:
    bar_open = datetime(2024, 6, 1, 0, 0, tzinfo=UTC)
    analysis = art.cross_asset_analysis(latest_observation=bar_open.isoformat())
    signal = cross_asset_capture(analysis, sealed_at=bar_open).signal
    assert signal is not None
    # Cross-asset genuinely exposes neither, so the literal marker is used
    # rather than an invented version.
    assert signal.strategy_version == "NONE"
    assert signal.router_version == "NONE"
    assert signal.feature_version == analysis.feature_version
    assert signal.risk_version == analysis.risk_version


def test_a_sell_plan_inverts_the_levels_as_published() -> None:
    bar_open = datetime(2024, 6, 1, 0, 0, tzinfo=UTC)
    analysis = art.cross_asset_analysis(
        direction=Direction.SELL, latest_observation=bar_open.isoformat()
    )
    signal = cross_asset_capture(analysis, sealed_at=bar_open).signal
    assert signal is not None
    assert signal.direction == "SELL"
    assert signal.entry == analysis.entry
    assert signal.stop == analysis.stop_loss
    assert signal.target_geometry == f"PRIMARY={analysis.take_profit:f}".rstrip(
        "0"
    ).rstrip(".")
