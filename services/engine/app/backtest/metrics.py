"""Aggregate metrics for one target policy, plus symbol/timeframe/side
breakdowns (§§17-18). Decimal throughout; never serialises Infinity.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

from .models import BacktestTrade, GroupMetrics, Outcome, PolicyMetrics, TargetOutcome

_ZERO = Decimal(0)

_TIMEFRAME_ORDER = ("M15", "H1", "H4")
_SIDE_ORDER = ("BUY", "SELL")

Pair = tuple[BacktestTrade, TargetOutcome]


def _median(values: Sequence[Decimal]) -> Decimal:
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2 == 1:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2


def _mean(values: Sequence[Decimal]) -> Decimal:
    return sum(values, _ZERO) / Decimal(len(values))


def _profit_factor(values: Sequence[Decimal]) -> Decimal | None:
    positive = sum((v for v in values if v > 0), _ZERO)
    negative = sum((v for v in values if v < 0), _ZERO)
    if negative == 0:
        return None
    return positive / abs(negative)


def _max_drawdown_r(net_rs: Sequence[Decimal]) -> Decimal:
    """Signal-level drawdown: running peak minus cumulative net R."""
    equity = _ZERO
    peak = _ZERO
    worst = _ZERO
    for r in net_rs:
        equity += r
        if equity > peak:
            peak = equity
        drawdown = peak - equity
        if drawdown > worst:
            worst = drawdown
    return worst


def _longest_losing_streak(net_rs: Sequence[Decimal]) -> int:
    longest = 0
    current = 0
    for r in net_rs:
        if r < 0:
            current += 1
            longest = max(longest, current)
        else:
            current = 0
    return longest


def group_metrics(pairs: Sequence[Pair]) -> GroupMetrics:
    """Metrics for a chronologically-ordered sequence of (trade, outcome).

    ``INSUFFICIENT_DATA`` outcomes are counted but excluded from every
    evaluated denominator, rate, average and streak.
    """
    evaluated = [(t, o) for t, o in pairs if o.outcome is not Outcome.INSUFFICIENT_DATA]
    insufficient = len(pairs) - len(evaluated)

    wins = sum(1 for _, o in evaluated if o.outcome is Outcome.WIN)
    losses = sum(1 for _, o in evaluated if o.outcome is Outcome.LOSS)
    expired = sum(1 for _, o in evaluated if o.outcome is Outcome.EXPIRED)
    n = len(evaluated)

    if n == 0:
        return GroupMetrics(
            evaluated_signals=0,
            wins=0,
            losses=0,
            expired=0,
            insufficient_data=insufficient,
            win_rate=None,
            loss_rate=None,
            expired_rate=None,
            average_gross_r=None,
            median_gross_r=None,
            average_net_r=None,
            median_net_r=None,
            gross_expectancy_r=None,
            net_expectancy_r=None,
            gross_profit_factor=None,
            net_profit_factor=None,
            maximum_drawdown_r=_ZERO,
            longest_losing_streak=0,
        )

    gross_rs = [o.gross_r for _, o in evaluated]
    net_rs = [o.net_r for _, o in evaluated]
    denom = Decimal(n)

    average_gross_r = _mean(gross_rs)
    average_net_r = _mean(net_rs)

    return GroupMetrics(
        evaluated_signals=n,
        wins=wins,
        losses=losses,
        expired=expired,
        insufficient_data=insufficient,
        win_rate=Decimal(wins) / denom,
        loss_rate=Decimal(losses) / denom,
        expired_rate=Decimal(expired) / denom,
        average_gross_r=average_gross_r,
        median_gross_r=_median(gross_rs),
        average_net_r=average_net_r,
        median_net_r=_median(net_rs),
        gross_expectancy_r=average_gross_r,
        net_expectancy_r=average_net_r,
        gross_profit_factor=_profit_factor(gross_rs),
        net_profit_factor=_profit_factor(net_rs),
        maximum_drawdown_r=_max_drawdown_r(net_rs),
        longest_losing_streak=_longest_losing_streak(net_rs),
    )


def _breakdown(
    pairs: Sequence[Pair], key, ordered_keys: Sequence[str]
) -> tuple[tuple[str, GroupMetrics], ...]:
    present = {key(t) for t, _ in pairs}
    out: list[tuple[str, GroupMetrics]] = []
    for k in ordered_keys:
        if k in present:
            out.append((k, group_metrics([p for p in pairs if key(p[0]) == k])))
    return tuple(out)


def policy_metrics(
    *, target_level: int, target_rr: int, pairs: Sequence[Pair]
) -> PolicyMetrics:
    symbols = sorted({t.symbol for t, _ in pairs})
    return PolicyMetrics(
        target_level=target_level,
        target_rr=target_rr,
        overall=group_metrics(pairs),
        by_symbol=_breakdown(pairs, lambda t: t.symbol, symbols),
        by_timeframe=_breakdown(pairs, lambda t: t.timeframe, _TIMEFRAME_ORDER),
        by_side=_breakdown(pairs, lambda t: t.side, _SIDE_ORDER),
    )
