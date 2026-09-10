"""Outlier / concentration / sample-flag / gate math (§16-18, §31, §32)."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from app.backtest import Outcome
from research.phase8.analysis import (
    _O,
    _T,
    concentration,
    outlier_row,
    overall_disposition,
    policy_gate,
    sample_flags,
)

D = Decimal
T0 = datetime(2022, 6, 1, tzinfo=UTC)


def _pair(net_r, *, symbol="BTCUSDT", timeframe="H1", side="BUY", outcome=None):
    oc = outcome or (Outcome.WIN if net_r > 0 else Outcome.LOSS)
    return (_T(symbol, timeframe, side, T0), _O(oc, net_r, net_r))


def test_sample_flags():
    assert sample_flags(99) == ["LOW_OVERALL_SAMPLE"]
    assert sample_flags(100) == []
    assert sample_flags(500, 29) == ["LOW_SUBGROUP_SAMPLE"]
    assert sample_flags(50, 10) == ["LOW_OVERALL_SAMPLE", "LOW_SUBGROUP_SAMPLE"]


def test_outlier_formulas_known_sequence():
    # net_r: +10, +2, +1, -1, -3  (n=5)
    pairs = [_pair(D(x)) for x in ("10", "2", "1", "-1", "-3")]
    row = outlier_row(pairs)
    assert row["evaluated_signals"] == 5
    assert row["total_net_r"] == "9"
    assert row["best_trade_net_r"] == "10"
    assert row["worst_trade_net_r"] == "-3"
    # positives sum = 13 ; best share = 10/13
    assert row["best_trade_share_of_positive_r"] == str(D("10") / D("13"))
    # k5 = max(1, ceil(0.25)) = 1 -> top 5% is just the best (+10)
    assert row["top_5pct_trade_count"] == 1
    assert row["top_5pct_share_of_positive_r"] == str(D("10") / D("13"))
    # expectancy without best = (9 - 10) / 4 = -0.25
    assert row["expectancy_without_best_trade"] == str(D("-1") / D("4"))
    # k1 = max(1, ceil(0.05)) = 1 -> remove the single highest positive
    assert row["expectancy_without_top_1pct_positive_trades"] == str(D("-1") / D("4"))


def test_outlier_row_empty_is_zero_and_none():
    row = outlier_row([])
    assert row["evaluated_signals"] == 0
    assert row["best_trade_net_r"] is None
    assert row["expectancy_without_best_trade"] is None


def test_concentration_reconciles_and_shares_sum_to_one():
    pairs = (
        [_pair(D("2"), symbol="BTCUSDT") for _ in range(3)]
        + [_pair(D("-1"), symbol="ETHUSDT") for _ in range(2)]
        + [(_T("SOLUSDT", "H1", "BUY", T0), _O(Outcome.INSUFFICIENT_DATA, None, None))]
    )
    rows = concentration(pairs, lambda t: t.symbol)
    assert sum(r["evaluated_count"] for r in rows) == 5  # INSUFFICIENT_DATA excluded
    assert {r["bucket"] for r in rows} == {"BTCUSDT", "ETHUSDT"}
    btc = next(r for r in rows if r["bucket"] == "BTCUSDT")
    eth = next(r for r in rows if r["bucket"] == "ETHUSDT")
    assert btc["evaluated_count"] == 3
    assert btc["count_share"] == str(D("3") / D("5"))
    # BTC holds all +R, ETH holds all -R
    assert btc["share_of_total_positive_net_r"] == "1"
    assert btc["share_of_total_negative_net_r"] == "0"
    assert eth["share_of_total_positive_net_r"] == "0"
    assert eth["share_of_total_negative_net_r"] == "1"


def test_concentration_zero_denominator_is_none():
    # every evaluated trade is a win -> no negative R anywhere -> negative shares None
    rows = concentration([_pair(D("1")), _pair(D("2"))], lambda t: t.symbol)
    assert rows[0]["share_of_total_negative_net_r"] is None
    # every evaluated trade is a loss -> positive shares None
    rows2 = concentration([_pair(D("-1")), _pair(D("-2"))], lambda t: t.symbol)
    assert rows2[0]["share_of_total_positive_net_r"] is None


def _row(**over):
    base = {
        "evaluated_signals": 150,
        "wins": 90,
        "losses": 40,
        "expired": 20,
        "net_expectancy_r": "0.25",
        "net_profit_factor": "1.4",
    }
    base.update(over)
    return base


def test_policy_gate_supported():
    gate = policy_gate(
        base_row=_row(),
        stress_medium_row=_row(net_expectancy_r="0.1"),
        yearly_rows=[{"net_expectancy_r": "0.1"} for _ in range(4)],
        benchmark_base_row={"net_expectancy_r": "-0.1"},
        leakage_has_fail=False,
    )
    assert gate.classification == "SUPPORTED"
    assert all(gate.criteria.values())


def test_policy_gate_not_supported_on_nonpositive_expectancy():
    gate = policy_gate(
        base_row=_row(net_expectancy_r="-0.05"),
        stress_medium_row=_row(net_expectancy_r="-0.1"),
        yearly_rows=[{"net_expectancy_r": "-0.1"} for _ in range(4)],
        benchmark_base_row={"net_expectancy_r": "0.2"},
        leakage_has_fail=False,
    )
    assert gate.classification == "NOT_SUPPORTED"


def test_policy_gate_inconclusive_low_sample():
    gate = policy_gate(
        base_row=_row(evaluated_signals=40),
        stress_medium_row=_row(),
        yearly_rows=[{"net_expectancy_r": "0.1"} for _ in range(4)],
        benchmark_base_row={"net_expectancy_r": "-0.1"},
        leakage_has_fail=False,
    )
    assert gate.classification == "INCONCLUSIVE"


def test_policy_gate_inconclusive_when_fails_a_secondary_criterion():
    gate = policy_gate(
        base_row=_row(),  # positive expectancy, PF>1, >=100
        stress_medium_row=_row(net_expectancy_r="-0.01"),  # fails stress
        yearly_rows=[{"net_expectancy_r": "0.1"} for _ in range(4)],
        benchmark_base_row={"net_expectancy_r": "-0.1"},
        leakage_has_fail=False,
    )
    assert gate.classification == "INCONCLUSIVE"


def _disp(classes, fail=False):
    return overall_disposition(classes, leakage_critical_fail=fail)


def test_overall_disposition():
    assert _disp(["SUPPORTED", "INCONCLUSIVE", "NOT_SUPPORTED"]) == "SUPPORTED_FOR_FURTHER_RESEARCH"
    assert _disp(["NOT_SUPPORTED"] * 3) == "NOT_SUPPORTED"
    assert _disp(["INCONCLUSIVE", "NOT_SUPPORTED", "NOT_SUPPORTED"]) == "INCONCLUSIVE"
    assert _disp(["SUPPORTED"] * 3, fail=True) == "NOT_SUPPORTED"
