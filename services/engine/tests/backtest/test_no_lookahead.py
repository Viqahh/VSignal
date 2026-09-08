"""Mandatory no-lookahead audit (§20).

Mutating candles strictly after the decision *and* the entry bar changes the
eventual Phase 7 outcome, but must never change the Phase 3 FeatureRow, the
Phase 4 SignalDecision, or the Phase 5 RiskDecision for that historical signal.
"""

from decimal import Decimal

from app.backtest import run_backtest
from app.backtest.models import Outcome
from app.features import calculate_features
from app.risk import evaluate_risk
from app.signals import evaluate_signal

from .conftest import uptrend

D = Decimal
KEY = ("BTCUSDT", "H1")


def _phase345(candles, idx):
    rows = calculate_features(candles)
    row = rows[idx]
    signal = evaluate_signal(row)
    risk = evaluate_risk(signal, row, candles[idx], candles[idx + 1].open)
    return row, signal, risk


def test_future_candles_change_outcome_not_the_historical_decision():
    base = uptrend(200)
    report = run_backtest({KEY: base})

    # a mid-history accepted trade whose TP1 was not already a WIN
    target = next(
        t
        for t in report.trades
        if t.target_outcomes[0].outcome in (Outcome.EXPIRED, Outcome.LOSS)
    )
    idx = next(i for i, c in enumerate(base) if c.open_time == target.analysis_open_time)
    assert 0 < idx < len(base) - 40  # well inside the series

    row0, signal0, risk0 = _phase345(base, idx)

    # mutate strictly after the entry bar (idx + 1): spike highs far above TP3
    mutated = list(base)
    for j in range(idx + 2, len(mutated)):
        c = mutated[j]
        mutated[j] = c.model_copy(update={"high": c.high + D("1000")})

    report2 = run_backtest({KEY: mutated})
    row1, signal1, risk1 = _phase345(mutated, idx)

    # historical decision is byte-for-byte identical
    assert row1 == row0
    assert signal1 == signal0
    assert risk1 == risk0

    # only Phase 7 output moved
    assert report2.counters == report.counters
    assert report2.dataset_version != report.dataset_version
    assert report2.trades != report.trades

    target2 = next(t for t in report2.trades if t.analysis_open_time == target.analysis_open_time)
    assert target2.target_outcomes[0].outcome is Outcome.WIN
    assert target.target_outcomes[0].outcome is not Outcome.WIN
