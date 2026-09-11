"""§19 economics: Phase 12R reuses Phase 12A's accepted economics machinery
unmodified — reuse itself is the thing under test here (never a second cost
formula)."""

from __future__ import annotations

import random
from datetime import UTC, datetime
from decimal import Decimal

from research.ml_economic_target import economics as econ
from research.ml_model import economics as ml_model_econ

from .conftest import make_model_row


def test_reexports_are_identical_objects_not_copies():
    assert econ.reprice_row is ml_model_econ.reprice_row
    assert econ.economics_for_subset is ml_model_econ.economics_for_subset
    assert econ.concentration_for_subset is ml_model_econ.concentration_for_subset
    assert econ.retention_rate is ml_model_econ.retention_rate
    assert econ.BASE_CONFIG is ml_model_econ.BASE_CONFIG
    assert econ.STRESS_MEDIUM_CONFIG is ml_model_econ.STRESS_MEDIUM_CONFIG


def test_reprice_row_base_uses_committed_net_r_directly():
    rng = random.Random(0)
    row = make_model_row(open_time=datetime(2022, 6, 1, tzinfo=UTC), label=1, rng=rng)
    gross_r, net_r = econ.reprice_row(row.row.audit, row.row.side, econ.BASE_CONFIG)
    assert str(gross_r) == row.row.audit["tp1_gross_r"]
    assert str(net_r) == row.row.audit["tp1_net_r_base"]


def test_economics_for_subset_matches_hand_computed_mean():
    rng = random.Random(2)
    rows = [
        make_model_row(open_time=datetime(2022, 6, 1, tzinfo=UTC), label=1, rng=rng),
        make_model_row(open_time=datetime(2022, 6, 2, tzinfo=UTC), label=0, rng=rng),
    ]
    result = econ.economics_for_subset(rows, econ.BASE_CONFIG)
    net_rs = [Decimal(r.row.audit["tp1_net_r_base"]) for r in rows]
    expected_mean = sum(net_rs, Decimal(0)) / Decimal(2)
    assert Decimal(result["net_expectancy_r"]) == expected_mean


def test_retention_rate_exact_decimal():
    assert econ.retention_rate(100, 1000) == "0.1"
    assert econ.retention_rate(0, 100) == "0"
    assert econ.retention_rate(5, 0) is None
