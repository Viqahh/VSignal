"""``run_backtest(datasets, *, config) -> BacktestReport`` — deterministic replay.

Pure: no network, no database, no wall clock, no randomness. Phase 3/4/5 are
reused verbatim (features computed once per base series); Phase 7 only adds
next-bar-open execution, cost accounting, and triple-barrier outcomes.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

from app.features import calculate_features
from app.market_data.models import Candle
from app.risk import evaluate_risk
from app.risk.config import RISK_VERSION
from app.signals import evaluate_signal
from app.signals.models import Direction

from .barriers import LOWER_TIMEFRAME_PREFERENCE, resolve_target
from .config import BACKTEST_V0_1, BACKTEST_VERSION, BacktestConfig
from .dataset import Datasets, dataset_version, validate_datasets
from .errors import BacktestInputError
from .execution import execute
from .metrics import policy_metrics
from .models import (
    BacktestCounters,
    BacktestReport,
    BacktestTrade,
    Outcome,
    TargetOutcome,
)

_TIMEFRAME_ORDER = ("M15", "H1", "H4")


def run_backtest(
    datasets: Datasets, *, config: BacktestConfig = BACKTEST_V0_1
) -> BacktestReport:
    if not isinstance(config, BacktestConfig):
        raise BacktestInputError("config must be a BacktestConfig")
    validate_datasets(datasets)
    ds_version = dataset_version(datasets)

    counters = {
        "decision_opportunities": 0,
        "phase4_no_trade": 0,
        "phase4_directional_candidates": 0,
        "phase5_no_trade": 0,
        "accepted_signals": 0,
        "incomplete_signal_entries": 0,
    }
    trades: list[BacktestTrade] = []

    for key in sorted(datasets.keys()):
        symbol, timeframe = key
        series: list[Candle] = list(datasets[key])
        features = calculate_features(series)

        lower_candidates = [
            (lower_tf, list(datasets[(symbol, lower_tf)]))
            for lower_tf in LOWER_TIMEFRAME_PREFERENCE[timeframe]
            if (symbol, lower_tf) in datasets
        ]

        for i, (row, candle) in enumerate(zip(features, series, strict=True)):
            if not row.is_ready:
                continue
            counters["decision_opportunities"] += 1

            signal = evaluate_signal(row)
            if signal.direction is Direction.NO_TRADE:
                counters["phase4_no_trade"] += 1
                continue
            counters["phase4_directional_candidates"] += 1

            if i + 1 >= len(series):
                counters["incomplete_signal_entries"] += 1
                continue
            entry_candle = series[i + 1]

            risk = evaluate_risk(signal, row, candle, entry_candle.open)
            if risk.direction is Direction.NO_TRADE:
                counters["phase5_no_trade"] += 1
                continue

            counters["accepted_signals"] += 1
            trades.append(
                _build_trade(
                    symbol=symbol,
                    timeframe=timeframe,
                    dataset_ver=ds_version,
                    signal=signal,
                    risk=risk,
                    decision_candle=candle,
                    entry_candle=entry_candle,
                    series=series,
                    entry_index=i + 1,
                    lower_candidates=lower_candidates,
                    config=config,
                )
            )

    trades.sort(
        key=lambda t: (t.analysis_open_time, t.symbol, t.timeframe, t.side)
    )

    tp_pairs: dict[int, list] = {1: [], 2: [], 3: []}
    for trade in trades:
        for outcome in trade.target_outcomes:
            tp_pairs[outcome.target_level].append((trade, outcome))

    symbols = tuple(sorted({k[0] for k in datasets}))
    timeframes = tuple(
        sorted({k[1] for k in datasets}, key=_TIMEFRAME_ORDER.index)
    )
    start_date = min(list(datasets[k])[0].open_time for k in datasets)
    end_date = max(list(datasets[k])[-1].close_time for k in datasets)

    opportunities = counters["decision_opportunities"]
    coverage = (
        Decimal(counters["accepted_signals"]) / Decimal(opportunities)
        if opportunities > 0
        else None
    )

    return BacktestReport(
        backtest_version=BACKTEST_VERSION,
        dataset_version=ds_version,
        config=config,
        strategy_version=_only_version(trades, "strategy_version", "trend-baseline-v0.1"),
        feature_version=_only_version(trades, "feature_version", "features-v0.1"),
        risk_version=RISK_VERSION,
        symbols=symbols,
        timeframes=timeframes,
        start_date=start_date,
        end_date=end_date,
        counters=BacktestCounters(**counters),
        signal_coverage=coverage,
        trades=tuple(trades),
        tp1=policy_metrics(target_level=1, target_rr=2, pairs=tp_pairs[1]),
        tp2=policy_metrics(target_level=2, target_rr=3, pairs=tp_pairs[2]),
        tp3=policy_metrics(target_level=3, target_rr=4, pairs=tp_pairs[3]),
    )


def _only_version(trades: Sequence[BacktestTrade], attr: str, default: str) -> str:
    values = {getattr(t, attr) for t in trades}
    if not values:
        return default
    if len(values) > 1:  # pragma: no cover - all series share the frozen pipeline
        raise BacktestInputError(f"inconsistent {attr} across trades: {sorted(values)}")
    return next(iter(values))


def _build_trade(
    *,
    symbol: str,
    timeframe: str,
    dataset_ver: str,
    signal,
    risk,
    decision_candle: Candle,
    entry_candle: Candle,
    series: Sequence[Candle],
    entry_index: int,
    lower_candidates,
    config: BacktestConfig,
) -> BacktestTrade:
    side = str(risk.direction)  # "BUY" / "SELL"
    stop = risk.stop
    risk_distance = risk.risk_distance
    reference_entry = entry_candle.open

    outcomes: list[TargetOutcome] = []
    for target in sorted(risk.targets, key=lambda t: t.level):
        result = resolve_target(
            side=side,
            stop=stop,
            target=target.price,
            series=series,
            entry_index=entry_index,
            expires_at=risk.expires_at,
            base_timeframe=timeframe,
            lower_candidates=lower_candidates,
        )
        if result.outcome is Outcome.INSUFFICIENT_DATA:
            outcomes.append(
                TargetOutcome(
                    target_level=target.level,
                    target_rr=target.rr,
                    target_price=target.price,
                    outcome=result.outcome,
                    resolution=result.resolution,
                    occurred_at=None,
                    exit_reference=None,
                    entry_fill=None,
                    exit_fill=None,
                    fee_cost=None,
                    gross_pnl=None,
                    net_pnl=None,
                    gross_r=None,
                    net_r=None,
                )
            )
            continue

        costed = execute(
            side=side,
            reference_entry=reference_entry,
            exit_reference=result.exit_reference,
            risk_distance=risk_distance,
            config=config,
        )
        outcomes.append(
            TargetOutcome(
                target_level=target.level,
                target_rr=target.rr,
                target_price=target.price,
                outcome=result.outcome,
                resolution=result.resolution,
                occurred_at=result.occurred_at,
                exit_reference=result.exit_reference,
                entry_fill=costed.entry_fill,
                exit_fill=costed.exit_fill,
                fee_cost=costed.fee_cost,
                gross_pnl=costed.gross_pnl,
                net_pnl=costed.net_pnl,
                gross_r=costed.gross_r,
                net_r=costed.net_r,
            )
        )

    return BacktestTrade(
        backtest_version=BACKTEST_VERSION,
        dataset_version=dataset_ver,
        symbol=symbol,
        timeframe=timeframe,
        style=risk.style,
        side=side,
        analysis_open_time=decision_candle.open_time,
        analysis_close_time=decision_candle.close_time,
        entry_open_time=entry_candle.open_time,
        reference_entry=reference_entry,
        stop=stop,
        risk_distance=risk_distance,
        expires_at=risk.expires_at,
        strategy_version=signal.strategy_version,
        feature_version=signal.feature_version,
        risk_version=risk.risk_version,
        raw_score=signal.raw_score,
        technical_score=signal.technical_score,
        signal_strength=signal.signal_strength,
        target_outcomes=tuple(outcomes),
    )
