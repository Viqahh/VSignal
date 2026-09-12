"""§17-19 directional action score and the strict ``directional_hit``
semantics — a research abstention policy only, never trading P&L."""

from __future__ import annotations

import random
from datetime import UTC, datetime

import numpy as np

from research.r2_model import action_policy as ap

from .conftest import make_row


def test_directional_margin_formula_for_buy():
    # p_buy=0.6, p_sell=0.1, p_no_trade=0.3 -> predicted BUY, margin = 0.6 - max(0.1,0.3) = 0.3
    proba = np.array([[0.6, 0.1, 0.3]])
    predicted, margin, eligible = ap.directional_margins(proba)
    assert predicted[0] == 0  # BUY
    assert eligible[0]
    assert abs(margin[0] - 0.3) < 1e-9


def test_predicted_no_trade_is_not_action_eligible():
    proba = np.array([[0.2, 0.2, 0.6]])
    predicted, margin, eligible = ap.directional_margins(proba)
    assert predicted[0] == 2  # NO_TRADE
    assert not eligible[0]
    assert np.isnan(margin[0])


def test_train_only_quantile_cutoff_uses_higher_method():
    train_margins = np.array([0.1, 0.2, 0.3, 0.4, 0.5])
    cutoff = ap.train_cutoff(train_margins, retention_fraction=0.2)
    expected = float(np.quantile(train_margins, 0.8, method="higher"))
    assert cutoff == expected


def test_retention_tie_handling_may_exceed_nominal():
    # many rows tied at the same margin value near the cutoff
    train_margins = np.array([0.5] * 10)
    cutoff = ap.train_cutoff(train_margins, retention_fraction=0.1)
    val_predicted = np.array([0] * 10)
    val_margin = np.array([0.5] * 10)
    val_eligible = np.array([True] * 10)
    selected = ap.select_validation(val_predicted, val_margin, val_eligible, cutoff)
    # nominal retention is 10%, but all 10 rows tie at the cutoff -> all selected
    assert selected.sum() == 10


def test_wilson_interval_zero_n_returns_none():
    assert ap.wilson_interval(0, 0) == (None, None)


def test_wilson_interval_bounds_between_0_and_1():
    lo, hi = ap.wilson_interval(50, 100)
    assert 0.0 <= lo <= 0.5 <= hi <= 1.0


def test_directional_hit_true_no_trade_selected_is_a_miss():
    rng = random.Random(0)
    rows = [
        make_row(open_time=datetime(2023, 1, 1, tzinfo=UTC), direction_class="NO_TRADE", rng=rng),
        make_row(open_time=datetime(2023, 1, 2, tzinfo=UTC), direction_class="BUY", rng=rng),
    ]
    predicted = np.array([0, 0])  # both predicted BUY
    y_true = np.array([2, 0])  # first is truly NO_TRADE, second truly BUY
    selected = np.array([True, True])
    metrics = ap.selected_metrics(
        val_rows=rows, predicted=predicted, y_true=y_true, selected=selected,
    )
    assert metrics["directional_hit_count"] == 1
    assert metrics["true_NO_TRADE_count"] == 1
    assert metrics["NO_TRADE_contamination_rate"] == 0.5
    assert metrics["directional_hit_rate"] == 0.5


def test_directional_hit_wrong_direction_is_a_miss():
    rng = random.Random(0)
    rows = [
        make_row(open_time=datetime(2023, 1, 1, tzinfo=UTC), direction_class="SELL", rng=rng),
    ]
    predicted = np.array([0])  # predicted BUY
    y_true = np.array([1])  # true SELL
    selected = np.array([True])
    metrics = ap.selected_metrics(
        val_rows=rows, predicted=predicted, y_true=y_true, selected=selected,
    )
    assert metrics["directional_hit_count"] == 0
    assert metrics["directional_hit_rate"] == 0.0
