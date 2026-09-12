"""§34 predicted-side concentration diagnostic — the omission external
review found: ``build_concentration_report()`` computed ``by_symbol``/
``by_timeframe`` but never ``by_predicted_side``, even though
``CONCENTRATION_WARN_SIDE`` was already defined. These tests would fail
against ``8980ac3516fc64ea58b7a6e9085e91a5b542e223``.
"""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta

from research.r2_model.develop import build_concentration_report
from research.r2_model.protocol import CONCENTRATION_WARN_SIDE
from research.r2_model.selection import PolicyFoldResult

from .conftest import make_row


def _fake_policy_result(*, fold_id, buy_count, sell_count, selected_count):
    return PolicyFoldResult(
        policy_id="TOP_10", fold_id=fold_id, nominal_retention=0.1, train_cutoff=0.1,
        selected={
            "selected_count": selected_count, "predicted_BUY_count": buy_count,
            "predicted_SELL_count": sell_count, "directional_hit_rate": 0.5,
            "wilson_lower": 0.49,
        },
    )


_SYMBOLS = ("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT")
_TIMEFRAMES = ("M15", "H1", "H4")


def _rows(n):
    """Rows spread evenly across symbol/timeframe so these side-concentration
    tests never trip the unrelated symbol/timeframe warnings."""
    rng = random.Random(0)
    start = datetime(2023, 1, 1, tzinfo=UTC)
    return [
        make_row(
            open_time=start + timedelta(hours=i), direction_class="BUY", rng=rng,
            symbol=_SYMBOLS[i % len(_SYMBOLS)], timeframe=_TIMEFRAMES[i % len(_TIMEFRAMES)],
        )
        for i in range(n)
    ]


# --------------------------------------------------------------------------- #
# A. Predicted-side shares emitted
# --------------------------------------------------------------------------- #

def test_predicted_side_shares_emitted():
    rows = _rows(100)
    preferred_by_fold = {
        "WF1": _fake_policy_result(fold_id="WF1", buy_count=30, sell_count=70, selected_count=100),
    }
    report = build_concentration_report({"WF1": rows}, preferred_by_fold)
    assert report["WF1"]["by_predicted_side"] == {"BUY": 0.30, "SELL": 0.70}


# --------------------------------------------------------------------------- #
# B. Strict warning boundary — exactly 0.70 must NOT warn (protocol says >70%)
# --------------------------------------------------------------------------- #

def test_exactly_at_threshold_does_not_warn():
    rows = _rows(100)
    preferred_by_fold = {
        "WF1": _fake_policy_result(fold_id="WF1", buy_count=30, sell_count=70, selected_count=100),
    }
    report = build_concentration_report({"WF1": rows}, preferred_by_fold)
    assert CONCENTRATION_WARN_SIDE == 0.70
    assert report["WF1"]["warnings"] == []


# --------------------------------------------------------------------------- #
# C. Above-threshold warning
# --------------------------------------------------------------------------- #

def test_above_threshold_warns():
    rows = _rows(100)
    preferred_by_fold = {
        "WF1": _fake_policy_result(fold_id="WF1", buy_count=29, sell_count=71, selected_count=100),
    }
    report = build_concentration_report({"WF1": rows}, preferred_by_fold)
    assert report["WF1"]["by_predicted_side"] == {"BUY": 0.29, "SELL": 0.71}
    assert any("predicted side SELL" in w for w in report["WF1"]["warnings"])


# --------------------------------------------------------------------------- #
# D. Reconciliation — predicted BUY + SELL counts always equal selected_count
# (NO_TRADE is never action-eligible, so it never contributes to the selected
# subset — see action_policy.directional_margins()).
# --------------------------------------------------------------------------- #

def test_predicted_side_counts_reconcile_with_selected_total():
    rows = _rows(18388)
    preferred_by_fold = {
        "WF1": _fake_policy_result(
            fold_id="WF1", buy_count=6938, sell_count=11450, selected_count=18388,
        ),
    }
    report = build_concentration_report({"WF1": rows}, preferred_by_fold)
    buy_share = report["WF1"]["by_predicted_side"]["BUY"]
    sell_share = report["WF1"]["by_predicted_side"]["SELL"]
    assert round(buy_share * 18388) == 6938
    assert round(sell_share * 18388) == 11450
    assert 6938 + 11450 == 18388


def test_mismatched_selected_count_raises_assertion():
    rows = _rows(50)  # deliberately inconsistent with the policy result below
    preferred_by_fold = {
        "WF1": _fake_policy_result(fold_id="WF1", buy_count=30, sell_count=70, selected_count=100),
    }
    try:
        build_concentration_report({"WF1": rows}, preferred_by_fold)
    except AssertionError:
        pass
    else:
        raise AssertionError("expected an AssertionError for a selected_count mismatch")
