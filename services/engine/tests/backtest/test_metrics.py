"""Aggregate metrics golden cases (§17, §22 Metrics)."""

from datetime import UTC, datetime
from decimal import Decimal

from app.backtest.metrics import group_metrics, policy_metrics
from app.backtest.models import BacktestTrade, Outcome, Resolution, TargetOutcome

D = Decimal
T0 = datetime(2024, 1, 1, tzinfo=UTC)


def _outcome(net_r: Decimal, *, level=1, rr=2) -> TargetOutcome:
    outcome = Outcome.WIN if net_r > 0 else Outcome.LOSS
    return TargetOutcome(
        target_level=level,
        target_rr=rr,
        target_price=D("110"),
        outcome=outcome,
        resolution=Resolution.TARGET_INTRABAR if net_r > 0 else Resolution.STOP_INTRABAR,
        occurred_at=T0,
        exit_reference=D("110"),
        entry_fill=D("100"),
        exit_fill=D("110"),
        fee_cost=D("0"),
        gross_pnl=net_r,
        net_pnl=net_r,
        gross_r=net_r,
        net_r=net_r,
    )


def _insufficient(level=1, rr=2) -> TargetOutcome:
    return TargetOutcome(
        target_level=level, target_rr=rr, target_price=D("110"),
        outcome=Outcome.INSUFFICIENT_DATA, resolution=Resolution.INSUFFICIENT_DATA,
        occurred_at=None, exit_reference=None, entry_fill=None, exit_fill=None,
        fee_cost=None, gross_pnl=None, net_pnl=None, gross_r=None, net_r=None,
    )


def _trade(symbol="BTCUSDT", timeframe="H1", side="BUY", minute=0) -> BacktestTrade:
    return BacktestTrade(
        backtest_version="backtest-v0.1",
        dataset_version="vsignal-dataset-v1:" + "0" * 64,
        symbol=symbol,
        timeframe=timeframe,
        style="DAY_TRADE",
        side=side,
        analysis_open_time=T0.replace(minute=minute),
        analysis_close_time=T0.replace(minute=minute),
        entry_open_time=T0.replace(minute=minute),
        reference_entry=D("100"),
        stop=D("98"),
        risk_distance=D("2"),
        expires_at=T0,
        strategy_version="trend-baseline-v0.1",
        feature_version="features-v0.1",
        risk_version="risk-v0.1",
        raw_score=8,
        technical_score=8,
        signal_strength=100,
        target_outcomes=(),
    )


def test_known_sequence_exact_stats():
    seq = [D("2"), D("-1"), D("-1"), D("0.5"), D("-0.25")]
    pairs = [(_trade(minute=i), _outcome(r)) for i, r in enumerate(seq)]
    m = group_metrics(pairs)

    assert (m.evaluated_signals, m.wins, m.losses, m.expired) == (5, 2, 3, 0)
    assert m.win_rate == D("2") / D("5")
    assert m.average_net_r == D("0.05")
    assert m.median_net_r == D("-0.25")
    assert m.net_expectancy_r == D("0.05")
    assert m.net_profit_factor == D("2.5") / D("2.25")
    assert m.maximum_drawdown_r == D("2")
    assert m.longest_losing_streak == 2
    assert m.wins + m.losses + m.expired == m.evaluated_signals


def test_insufficient_data_excluded_from_denominators():
    pairs = [
        (_trade(minute=0), _outcome(D("1"))),
        (_trade(minute=1), _outcome(D("-1"))),
        (_trade(minute=2), _insufficient()),
    ]
    m = group_metrics(pairs)
    assert m.evaluated_signals == 2
    assert m.insufficient_data == 1
    assert m.win_rate == D("0.5")


def test_profit_factor_none_without_losses():
    pairs = [(_trade(minute=0), _outcome(D("1"))), (_trade(minute=1), _outcome(D("2")))]
    m = group_metrics(pairs)
    assert m.net_profit_factor is None
    assert m.gross_profit_factor is None
    assert m.longest_losing_streak == 0


def test_empty_group_is_all_none_or_zero():
    m = group_metrics([])
    assert m.evaluated_signals == 0
    assert m.win_rate is None
    assert m.net_profit_factor is None
    assert m.maximum_drawdown_r == D("0")
    assert m.longest_losing_streak == 0


def test_breakdowns_reconcile_and_are_ordered():
    pairs = []
    minute = 0
    for symbol in ("ETHUSDT", "BTCUSDT"):
        for side in ("SELL", "BUY"):
            pairs.append((_trade(symbol=symbol, side=side, minute=minute), _outcome(D("1"))))
            minute += 1
    pm = policy_metrics(target_level=1, target_rr=2, pairs=pairs)

    assert [s for s, _ in pm.by_symbol] == ["BTCUSDT", "ETHUSDT"]  # sorted
    assert [s for s, _ in pm.by_side] == ["BUY", "SELL"]           # canonical order
    assert sum(g.evaluated_signals for _, g in pm.by_symbol) == pm.overall.evaluated_signals
    assert sum(g.evaluated_signals for _, g in pm.by_side) == pm.overall.evaluated_signals
