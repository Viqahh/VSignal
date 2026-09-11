"""Label contract (§7): WIN->1, LOSS/EXPIRED->0, INSUFFICIENT_DATA->unlabeled."""

from __future__ import annotations

from app.backtest.models import Outcome
from research.ml_dataset.collector import _label_for_tp1


def test_win_maps_to_label_1():
    assert _label_for_tp1(Outcome.WIN) == (True, 1)


def test_loss_maps_to_label_0():
    assert _label_for_tp1(Outcome.LOSS) == (True, 0)


def test_expired_maps_to_label_0():
    assert _label_for_tp1(Outcome.EXPIRED) == (True, 0)


def test_insufficient_data_is_unavailable_not_zero():
    available, value = _label_for_tp1(Outcome.INSUFFICIENT_DATA)
    assert available is False
    assert value is None


def test_real_replayed_rows_satisfy_the_label_contract(ml_rows_btc):
    rows, *_ = ml_rows_btc
    saw_win = saw_loss_or_expired = saw_unavailable = False
    for r in rows:
        outcome = Outcome(r.tp1_outcome)
        if outcome is Outcome.WIN:
            assert r.label_available and r.label_tp1_success == 1
            saw_win = True
        elif outcome in (Outcome.LOSS, Outcome.EXPIRED):
            assert r.label_available and r.label_tp1_success == 0
            saw_loss_or_expired = True
        elif outcome is Outcome.INSUFFICIENT_DATA:
            assert not r.label_available and r.label_tp1_success is None
            saw_unavailable = True
    assert saw_win or saw_loss_or_expired  # at least one labeled class present
    # a small synthetic fixture may or may not include an INSUFFICIENT_DATA
    # row; absence here is not itself a failure.
    del saw_unavailable
