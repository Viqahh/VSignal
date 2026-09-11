"""§20 economics: reuse the accepted Phase 7 execute() directly (never a
second cost formula); exact repricing identity; no relabeling."""

from __future__ import annotations

import random
from datetime import UTC, datetime
from decimal import Decimal

from app.backtest.execution import execute
from research.ml_model import economics as econ
from research.phase8.protocol import COST_SCENARIOS

from .conftest import make_model_row


def test_reprice_row_base_uses_committed_net_r_directly():
    rng = random.Random(0)
    row = make_model_row(open_time=datetime(2022, 6, 1, tzinfo=UTC), label=1, rng=rng)
    gross_r, net_r = econ.reprice_row(row.row.audit, row.row.side, econ.BASE_CONFIG)
    assert str(gross_r) == row.row.audit["tp1_gross_r"]
    assert str(net_r) == row.row.audit["tp1_net_r_base"]


def test_reprice_row_stress_medium_matches_direct_execute_call():
    rng = random.Random(1)
    row = make_model_row(open_time=datetime(2022, 6, 1, tzinfo=UTC), label=1, rng=rng,
                          reference_entry=Decimal("100"), risk_distance=Decimal("2"))
    audit = row.row.audit
    side = row.row.side
    gross_r = Decimal(audit["tp1_gross_r"])
    reference_entry = Decimal(audit["reference_entry"])
    risk_distance = Decimal(audit["risk_distance"])

    # the exact algebraic inverse used internally
    gross_pnl = gross_r * risk_distance
    exit_reference = (
        reference_entry + gross_pnl if side == "BUY" else reference_entry - gross_pnl
    )
    expected = execute(
        side=side, reference_entry=reference_entry, exit_reference=exit_reference,
        risk_distance=risk_distance, config=COST_SCENARIOS["STRESS_MEDIUM"],
    )

    actual_gross_r, actual_net_r = econ.reprice_row(audit, side, econ.STRESS_MEDIUM_CONFIG)
    assert actual_gross_r == expected.gross_r
    assert actual_net_r == expected.net_r


def test_economics_for_subset_reuses_phase8_group_metrics_exactly():
    rng = random.Random(2)
    rows = [
        make_model_row(open_time=datetime(2022, 6, 1, tzinfo=UTC), label=1, rng=rng),
        make_model_row(open_time=datetime(2022, 6, 2, tzinfo=UTC), label=0, rng=rng),
    ]
    result = econ.economics_for_subset(rows, econ.BASE_CONFIG)
    assert result["evaluated_signals"] == 2
    assert result["wins"] + result["losses"] + result["expired"] == 2

    # hand-compute net expectancy == mean of the two committed net_r values
    net_rs = [Decimal(r.row.audit["tp1_net_r_base"]) for r in rows]
    expected_mean = sum(net_rs, Decimal(0)) / Decimal(2)
    assert Decimal(result["net_expectancy_r"]) == expected_mean


def test_no_relabeling_outcome_taken_verbatim_from_audit():
    rng = random.Random(3)
    row = make_model_row(open_time=datetime(2022, 6, 1, tzinfo=UTC), label=0, rng=rng)
    pair = econ._pair(row, econ.BASE_CONFIG)
    _t, o = pair
    assert str(o.outcome) == row.row.tp1_outcome


def test_retention_rate_exact_decimal():
    assert econ.retention_rate(100, 1000) == "0.1"
    assert econ.retention_rate(0, 100) == "0"
    assert econ.retention_rate(5, 0) is None
