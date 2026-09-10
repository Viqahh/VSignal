"""Pure Decimal analysis helpers: metric serialization, calendar buckets,
concentration, outliers, sample flags, gate rules, and reconciliation.

All arithmetic is Decimal. Metric values serialize with the accepted Phase 7
``canonical_decimal`` — never a float, ``NaN``, or ``Infinity``.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from app.backtest import Outcome, canonical_decimal
from app.backtest.metrics import group_metrics, policy_metrics
from app.backtest.models import GroupMetrics

from .protocol import (
    MIN_OVERALL_EVALUATED,
    MIN_SUBGROUP_EVALUATED,
    YEAR_BUCKETS,
)

_ZERO = Decimal(0)


@dataclass(frozen=True)
class _T:
    symbol: str
    timeframe: str
    side: str
    analysis_open_time: datetime


@dataclass(frozen=True)
class _O:
    outcome: Outcome
    gross_r: Decimal | None
    net_r: Decimal | None


Pair = tuple[_T, _O]


def _d(value: Decimal | None) -> str | None:
    return None if value is None else canonical_decimal(value)


def metric_row(g: GroupMetrics) -> dict:
    return {
        "evaluated_signals": g.evaluated_signals,
        "wins": g.wins,
        "losses": g.losses,
        "expired": g.expired,
        "insufficient_data": g.insufficient_data,
        "win_rate": _d(g.win_rate),
        "loss_rate": _d(g.loss_rate),
        "expired_rate": _d(g.expired_rate),
        "average_gross_r": _d(g.average_gross_r),
        "median_gross_r": _d(g.median_gross_r),
        "average_net_r": _d(g.average_net_r),
        "median_net_r": _d(g.median_net_r),
        "gross_expectancy_r": _d(g.gross_expectancy_r),
        "net_expectancy_r": _d(g.net_expectancy_r),
        "gross_profit_factor": _d(g.gross_profit_factor),
        "net_profit_factor": _d(g.net_profit_factor),
        "maximum_drawdown_r": _d(g.maximum_drawdown_r),
        "longest_losing_streak": g.longest_losing_streak,
    }


def assign_year(dt: datetime) -> str | None:
    for label, lo, hi in YEAR_BUCKETS:
        if lo <= dt < hi:
            return label
    return None


def group(pairs: Sequence[Pair]) -> GroupMetrics:
    return group_metrics(list(pairs))


def policy(pairs: Sequence[Pair], *, level: int, rr: int):
    return policy_metrics(target_level=level, target_rr=rr, pairs=list(pairs))


def sample_flags(overall_evaluated: int, subgroup_evaluated: int | None = None) -> list[str]:
    flags: list[str] = []
    if overall_evaluated < MIN_OVERALL_EVALUATED:
        flags.append("LOW_OVERALL_SAMPLE")
    if subgroup_evaluated is not None and subgroup_evaluated < MIN_SUBGROUP_EVALUATED:
        flags.append("LOW_SUBGROUP_SAMPLE")
    return flags


# --------------------------------------------------------------------------- #
# Concentration (§17) — signal-level, NOT portfolio diversification/exposure.
# --------------------------------------------------------------------------- #

def concentration(pairs: Sequence[Pair], key) -> list[dict]:
    evaluated = [(t, o) for t, o in pairs if o.outcome is not Outcome.INSUFFICIENT_DATA]
    total = len(evaluated)
    total_pos = sum((o.net_r for _, o in evaluated if o.net_r > 0), _ZERO)
    total_neg = sum((o.net_r for _, o in evaluated if o.net_r < 0), _ZERO)

    buckets: dict[str, list[Decimal]] = {}
    for t, o in evaluated:
        buckets.setdefault(key(t), []).append(o.net_r)

    rows: list[dict] = []
    for name in sorted(buckets):
        rs = buckets[name]
        pos = sum((r for r in rs if r > 0), _ZERO)
        neg = sum((r for r in rs if r < 0), _ZERO)
        rows.append(
            {
                "bucket": name,
                "evaluated_count": len(rs),
                "count_share": _d(Decimal(len(rs)) / Decimal(total)) if total else None,
                "net_expectancy_r": _d(sum(rs, _ZERO) / Decimal(len(rs))) if rs else None,
                "total_net_r": _d(sum(rs, _ZERO)),
                "share_of_total_positive_net_r": _d(pos / total_pos) if total_pos > 0 else None,
                "share_of_total_negative_net_r": _d(neg / total_neg) if total_neg < 0 else None,
                "flags": sample_flags(total, len(rs)),
            }
        )
    return rows


def concentration_extremes(rows: Sequence[dict]) -> dict:
    with_total = [r for r in rows if r["total_net_r"] is not None]
    if not with_total:
        return {"largest_positive": None, "largest_negative": None}
    by_total = sorted(with_total, key=lambda r: Decimal(r["total_net_r"]))
    return {
        "largest_negative": by_total[0]["bucket"],
        "largest_positive": by_total[-1]["bucket"],
    }


# --------------------------------------------------------------------------- #
# Outliers (§18) — only the highest positive observations are ever removed.
# --------------------------------------------------------------------------- #

def outlier_row(pairs: Sequence[Pair]) -> dict:
    evaluated = [o for _, o in pairs if o.outcome is not Outcome.INSUFFICIENT_DATA]
    n = len(evaluated)
    if n == 0:
        return {
            "evaluated_signals": 0,
            "total_net_r": _d(_ZERO),
            "best_trade_net_r": None,
            "worst_trade_net_r": None,
            "best_trade_share_of_positive_r": None,
            "top_5pct_trade_count": 0,
            "top_5pct_share_of_positive_r": None,
            "expectancy_without_best_trade": None,
            "expectancy_without_top_1pct_positive_trades": None,
        }
    net_rs = sorted((o.net_r for o in evaluated), reverse=True)  # highest first
    total = sum(net_rs, _ZERO)
    positives = [r for r in net_rs if r > 0]  # already highest-first
    n_pos = len(positives)
    total_pos = sum(positives, _ZERO)
    best = net_rs[0]
    worst = net_rs[-1]

    k5 = max(1, math.ceil(n * 0.05))
    k1 = max(1, math.ceil(n * 0.01))
    top5_pos = sum((r for r in net_rs[:k5] if r > 0), _ZERO)

    # §13: remove only *positive* observations, never a loss, never more than
    # exist. With zero positives the trimmed expectancy equals the base.
    without_best = _trimmed_positive_expectancy(net_rs, total, n, positives, 1)
    without_top1 = _trimmed_positive_expectancy(net_rs, total, n, positives, k1)

    return {
        "evaluated_signals": n,
        "total_net_r": _d(total),
        "best_trade_net_r": _d(best),
        "worst_trade_net_r": _d(worst),
        "best_trade_share_of_positive_r": _d(positives[0] / total_pos) if total_pos > 0 else None,
        "top_5pct_trade_count": k5,
        "top_5pct_share_of_positive_r": _d(top5_pos / total_pos) if total_pos > 0 else None,
        "positive_trade_count": n_pos,
        "expectancy_without_best_trade": _d(without_best),
        "expectancy_without_top_1pct_positive_trades": _d(without_top1),
    }


def _trimmed_positive_expectancy(
    net_rs: Sequence[Decimal],
    total: Decimal,
    n: int,
    positives: Sequence[Decimal],
    k: int,
) -> Decimal:
    """Mean net R after removing up to ``k`` of the *highest positive*
    observations. Removes nothing (returns the base expectancy) when there are
    no positive trades or ``k <= 0``."""
    remove_count = min(max(k, 0), len(positives))
    if remove_count == 0:
        return total / Decimal(n)
    removed_sum = sum(positives[:remove_count], _ZERO)  # positives is highest-first
    kept_n = n - remove_count
    if kept_n == 0:
        return _ZERO
    return (total - removed_sum) / Decimal(kept_n)


# --------------------------------------------------------------------------- #
# Gate rules (§31 / §32) — frozen; never changed after seeing results.
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class PolicyGate:
    classification: str  # SUPPORTED | NOT_SUPPORTED | INCONCLUSIVE
    criteria: dict       # criterion name -> bool
    notes: list[str]


def _pos(value: str | None) -> bool:
    return value is not None and Decimal(value) > 0


def _gt_one(value: str | None) -> bool:
    return value is not None and Decimal(value) > 1


def policy_gate(
    *,
    base_row: dict,
    stress_medium_row: dict,
    yearly_rows: Sequence[dict],
    benchmark_base_row: dict,
    leakage_has_fail: bool,
) -> PolicyGate:
    evaluated = base_row["evaluated_signals"]
    years_positive = sum(1 for r in yearly_rows if _pos(r["net_expectancy_r"]))
    bench_exp = benchmark_base_row.get("net_expectancy_r")
    vsignal_exp = base_row["net_expectancy_r"]
    beats_benchmark = (
        vsignal_exp is not None
        and bench_exp is not None
        and Decimal(vsignal_exp) > Decimal(bench_exp)
    )

    criteria = {
        "evaluated_ge_100": evaluated >= 100,
        "base_net_expectancy_positive": _pos(base_row["net_expectancy_r"]),
        "base_net_profit_factor_gt_1": _gt_one(base_row["net_profit_factor"]),
        "net_expectancy_positive_in_ge_3_of_4_years": years_positive >= 3,
        "stress_medium_net_expectancy_positive": _pos(stress_medium_row["net_expectancy_r"]),
        "beats_mirror_direction_benchmark": beats_benchmark,
        "leakage_review_no_fail": not leakage_has_fail,
    }
    notes: list[str] = []
    if base_row["net_profit_factor"] is None:
        notes.append(
            "net_profit_factor is None (no losing evaluated trades); "
            "criterion 3 treated as not satisfied"
        )

    if all(criteria.values()):
        classification = "SUPPORTED"
    elif evaluated >= 100 and (
        not _pos(base_row["net_expectancy_r"]) or not _gt_one(base_row["net_profit_factor"])
    ):
        classification = "NOT_SUPPORTED"
    else:
        classification = "INCONCLUSIVE"
    return PolicyGate(classification=classification, criteria=criteria, notes=notes)


def overall_disposition(policy_classes: Sequence[str], *, leakage_critical_fail: bool) -> str:
    if leakage_critical_fail:
        return "NOT_SUPPORTED"
    if any(c == "SUPPORTED" for c in policy_classes):
        return "SUPPORTED_FOR_FURTHER_RESEARCH"
    if all(c == "NOT_SUPPORTED" for c in policy_classes):
        return "NOT_SUPPORTED"
    return "INCONCLUSIVE"
