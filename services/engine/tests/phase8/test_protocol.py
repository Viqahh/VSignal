"""Frozen Phase 8 protocol identity (§5, §6, §7, §13, §16)."""

from datetime import UTC, datetime
from decimal import Decimal

from app.backtest import BACKTEST_V0_1
from research.phase8 import protocol as P

D = Decimal


def test_frozen_identifiers():
    assert P.BASELINE_EVALUATION_VERSION == "baseline-eval-v0.1"
    assert P.BENCHMARK_VERSION == "mirror-direction-v0.1"
    assert P.PHASE8_DATASET_PREFIX == "phase8-dataset-v1"


def test_official_window_is_four_calendar_years():
    assert P.OFFICIAL_START == datetime(2022, 1, 1, tzinfo=UTC)
    assert P.OFFICIAL_END == datetime(2026, 1, 1, tzinfo=UTC)
    assert P.REFERENCE_TIME == P.OFFICIAL_END
    assert [b[0] for b in P.YEAR_BUCKETS] == ["2022", "2023", "2024", "2025"]
    # buckets are contiguous and cover the whole official window
    assert P.YEAR_BUCKETS[0][1] == P.OFFICIAL_START
    assert P.YEAR_BUCKETS[-1][2] == P.OFFICIAL_END
    for (_, _, hi), (_, lo2, _) in zip(P.YEAR_BUCKETS, P.YEAR_BUCKETS[1:], strict=False):
        assert hi == lo2


def test_exact_expected_candle_counts():
    days = 1461  # 2022-2025 inclusive
    assert P.EXPECTED_COUNTS["M15"] == days * 96 == 140256
    assert P.EXPECTED_COUNTS["H1"] == days * 24 == 35064
    assert P.EXPECTED_COUNTS["H4"] == days * 6 == 8766
    assert P.EXPECTED_PER_SYMBOL == sum(P.EXPECTED_COUNTS.values()) == 184086
    assert P.EXPECTED_TOTAL == P.EXPECTED_PER_SYMBOL * 4 == 736344


def test_scope_is_frozen():
    assert P.SYMBOLS == ("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT")
    assert P.TIMEFRAMES == ("M15", "H1", "H4")
    assert P.PROVIDER == "BINANCE" and P.MARKET == "CRYPTO"
    assert P.MAX_CANDLES_PER_CALL == 45000


def test_cost_scenarios_frozen_and_base_equals_backtest_v0_1():
    assert P.COST_SCENARIO_ORDER == (
        "ZERO_COST_DIAGNOSTIC", "BASE", "STRESS_MEDIUM", "STRESS_HIGH",
    )
    z = P.COST_SCENARIOS["ZERO_COST_DIAGNOSTIC"]
    assert (z.fee_bps, z.slippage_bps, z.spread_bps) == (D("0"), D("0"), D("0"))
    b = P.COST_SCENARIOS["BASE"]
    assert (b.fee_bps, b.slippage_bps, b.spread_bps) == (D("10"), D("2"), D("0"))
    assert b == BACKTEST_V0_1
    m = P.COST_SCENARIOS["STRESS_MEDIUM"]
    assert (m.fee_bps, m.slippage_bps, m.spread_bps) == (D("10"), D("5"), D("2"))
    h = P.COST_SCENARIOS["STRESS_HIGH"]
    assert (h.fee_bps, h.slippage_bps, h.spread_bps) == (D("20"), D("10"), D("5"))


def test_sample_guardrails_frozen():
    assert P.MIN_OVERALL_EVALUATED == 100
    assert P.MIN_SUBGROUP_EVALUATED == 30
