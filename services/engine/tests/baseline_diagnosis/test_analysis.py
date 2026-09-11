"""Bucket/interaction/candidate logic — hand-built diagnostic records, no
pipeline replay needed here (that's covered by test_collector.py)."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from app.backtest.models import Outcome
from research.baseline_diagnosis import analysis as A
from research.baseline_diagnosis.analysis import rank_candidate
from research.baseline_diagnosis.collector import TargetDiagnostic, TradeDiagnostic
from research.baseline_diagnosis.protocol import INTERACTIONS, MAX_CANDIDATES, MIN_CANDIDATE_COUNT
from research.baseline_diagnosis.report import build_candidates

D = Decimal


def _target(outcome: Outcome, gross: str | None, net: str | None) -> TargetDiagnostic:
    g = D(gross) if gross is not None else None
    n = D(net) if net is not None else None
    return TargetDiagnostic(
        outcome=outcome,
        resolution="TARGET_INTRABAR" if outcome is Outcome.WIN else "TIME_EXPIRED",
        gross_r=g,
        net_r=n,
        cost_drag_r=(g - n) if (g is not None and n is not None) else None,
    )


def _rec(
    *,
    symbol="BTCUSDT",
    timeframe="M15",
    side="BUY",
    open_time=datetime(2022, 6, 1, tzinfo=UTC),
    technical_score=6,
    contribution_ids=("TREND_FULL_BULL",),
    adx14=30.0,
    risk_distance_bps=None,
    atr_bps=None,
    r_over_atr=None,
    outcomes=(("WIN", "2.0", "1.8"), ("WIN", "3.0", "2.7"), ("WIN", "4.0", "3.6")),
) -> TradeDiagnostic:
    risk_distance_bps = D("80") if risk_distance_bps is None else risk_distance_bps
    atr_bps = D("40") if atr_bps is None else atr_bps
    r_over_atr = D("2.0") if r_over_atr is None else r_over_atr
    targets = tuple(
        _target(Outcome[o], g, n) for o, g, n in outcomes
    )
    return TradeDiagnostic(
        symbol=symbol,
        timeframe=timeframe,
        side=side,
        analysis_open_time=open_time,
        segment="SEGMENT_A",
        raw_score=technical_score,
        technical_score=technical_score,
        signal_strength=abs(technical_score) * 100 // 8,
        contribution_ids=contribution_ids,
        quality_reasons=(),
        ema20=1.0, ema50=1.0, ema100=1.0, ema20_slope=0.01, ema50_slope=0.01,
        close_vs_ema100=0.5, rsi14=60.0, adx14=adx14, volume_zscore20=1.5,
        breakout_high20=False, breakdown_low20=False, atr14=1.0,
        structure_high20=105.0, structure_low20=95.0,
        reference_entry=D("100"),
        risk_distance=D("2"),
        risk_distance_bps=risk_distance_bps,
        atr_bps=atr_bps,
        risk_distance_over_atr=r_over_atr,
        structure_reference=D("95"), structure_stop=D("94"), minimum_stop=D("97.5"),
        max_allowed_risk_distance=D("6"),
        targets=targets,
    )


def test_dimension_tables_sum_to_overall():
    records = [
        _rec(timeframe="M15", technical_score=4),
        _rec(timeframe="M15", technical_score=6),
        _rec(timeframe="H1", technical_score=8),
    ] * 40  # 120 records, above MIN_DIAGNOSTIC_COUNT
    dims = A.dimension_tables(records, level_index=0)
    for name in ("timeframe", "symbol", "side", "abs_technical_score"):
        subtotal = sum(row["evaluated_signals"] for row in dims[name].values())
        assert subtotal == len(records)


def test_sample_flags_low_sample():
    small = [_rec() for _ in range(10)]
    row = A.bucket_row(small, level_index=0, total_all=10)
    assert "LOW_SAMPLE" in row["flags"]
    big = [_rec() for _ in range(150)]
    row = A.bucket_row(big, level_index=0, total_all=150)
    assert row["flags"] == []


def test_only_predeclared_interactions_are_computed():
    records = [_rec() for _ in range(5)]
    tables = A.interaction_tables(records, level_index=0)
    assert tuple(tables) == INTERACTIONS


def test_expiry_diagnosis_counts_expired_only():
    expired_outcome = ("EXPIRED", "0.1", "-0.1")
    expired = _rec(outcomes=(expired_outcome, expired_outcome, expired_outcome))
    won = _rec(outcomes=(("WIN", "2.0", "1.8"), ("WIN", "3.0", "2.7"), ("WIN", "4.0", "3.6")))
    records = [expired] * 5 + [won] * 5
    result = A.expiry_diagnosis(records, level_index=0)
    assert result["M15"]["expired_count"] == 5
    assert result["M15"]["expired_positive_gross_r_count"] == 5


def test_resolution_diagnosis_covers_gap_ambiguity_resolutions():
    records = [_rec() for _ in range(3)]
    result = A.gap_ambiguity_diagnosis(records, level_index=0)
    assert set(result) == {
        "STOP_GAP", "TARGET_GAP_CAPPED", "AMBIGUOUS_SL_FIRST",
        "LOWER_TIMEFRAME_TARGET", "LOWER_TIMEFRAME_STOP",
    }


def test_maximum_three_candidates():
    committed_policies = [
        {"overall_base": {"net_expectancy_r": "-0.27"}},
        {"overall_base": {"net_expectancy_r": "-0.27"}},
        {"overall_base": {"net_expectancy_r": "-0.27"}},
    ]
    records = [_rec(symbol=s, open_time=datetime(2022 + (i % 4), 6, 1, tzinfo=UTC))
               for i, s in enumerate(["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"] * 300)]
    candidates = build_candidates(records, committed_policies)
    assert len(candidates) <= MAX_CANDIDATES


def test_candidate_below_1000_discovery_trades_is_never_primary():
    assert (
        rank_candidate(
            discovery_count=MIN_CANDIDATE_COUNT - 1,
            improves_expectancy=True,
            symbols_improved=4,
            years_positive=4,
            side_isolated=False,
        )
        == "REJECT"
    )


def test_candidate_meeting_all_criteria_is_primary():
    assert (
        rank_candidate(
            discovery_count=MIN_CANDIDATE_COUNT + 1,
            improves_expectancy=True,
            symbols_improved=3,
            years_positive=2,
            side_isolated=False,
        )
        == "PRIMARY"
    )


def test_candidate_side_isolated_is_never_primary():
    assert (
        rank_candidate(
            discovery_count=MIN_CANDIDATE_COUNT + 1,
            improves_expectancy=True,
            symbols_improved=4,
            years_positive=4,
            side_isolated=True,
        )
        == "SECONDARY"
    )
