"""``run_backtest(datasets, *, base_series, config) -> BacktestReport`` —
deterministic replay.

Pure: no network, no database, no wall clock, no randomness. Phase 3/4/5 are
reused verbatim (features computed once per base series); Phase 7 only adds
next-bar-open execution, cost accounting, and triple-barrier outcomes.

Run identity: ``same dataset_version + same base-series scope + same
BacktestConfig + same frozen pipeline versions ⇒ same BacktestReport``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import Decimal

from app.features import FEATURE_VERSION, calculate_features
from app.features.errors import FeatureError
from app.market_data.errors import MarketDataError
from app.market_data.models import Candle
from app.market_data.symbols import validate_symbol, validate_timeframe
from app.risk import RISK_VERSION, evaluate_risk
from app.risk.errors import RiskError
from app.signals import STRATEGY_VERSION, evaluate_signal
from app.signals.errors import SignalError
from app.signals.models import Direction

from .barriers import LOWER_TIMEFRAME_PREFERENCE, resolve_target
from .config import BACKTEST_V0_1, BACKTEST_VERSION, BacktestConfig
from .dataset import DatasetKey, Datasets, dataset_version, validate_datasets
from .errors import BacktestCalculationError, BacktestInputError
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
    datasets: Datasets,
    *,
    base_series: Sequence[DatasetKey] | None = None,
    config: BacktestConfig = BACKTEST_V0_1,
) -> BacktestReport:
    """Replay ``datasets`` and return a deterministic ``BacktestReport``.

    ``base_series`` selects which ``(symbol, timeframe)`` series generate
    signals, counters, trades, metrics, and the reported scope. ``None`` (the
    default) means *every* supplied series is a base series. Any series not
    selected is still fully validated and hashed, and remains available to
    ambiguity resolution — an auxiliary lower-timeframe series never affects a
    higher-timeframe Phase 3/4/5 decision.
    """
    if not isinstance(config, BacktestConfig):
        raise BacktestInputError("config must be a BacktestConfig")
    validate_datasets(datasets)
    base_keys = _resolve_base_keys(base_series, datasets)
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

    for key in base_keys:
        symbol, timeframe = key
        series: list[Candle] = list(datasets[key])
        features = _features_for(series, symbol, timeframe)

        lower_candidates = [
            (lower_tf, list(datasets[(symbol, lower_tf)]))
            for lower_tf in LOWER_TIMEFRAME_PREFERENCE[timeframe]
            if (symbol, lower_tf) in datasets
        ]

        for i, (row, candle) in enumerate(zip(features, series, strict=True)):
            if not row.is_ready:
                continue
            counters["decision_opportunities"] += 1

            signal = _evaluate_signal(row, symbol, timeframe, i, candle)
            if signal.direction is Direction.NO_TRADE:
                counters["phase4_no_trade"] += 1
                continue
            counters["phase4_directional_candidates"] += 1

            if i + 1 >= len(series):
                counters["incomplete_signal_entries"] += 1
                continue
            entry_candle = series[i + 1]

            risk = _evaluate_risk(signal, row, candle, entry_candle, symbol, timeframe, i)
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

    trades.sort(key=lambda t: (t.analysis_open_time, t.symbol, t.timeframe, t.side))

    tp_pairs: dict[int, list] = {1: [], 2: [], 3: []}
    for trade in trades:
        for outcome in trade.target_outcomes:
            tp_pairs[outcome.target_level].append((trade, outcome))

    symbols = tuple(sorted({k[0] for k in base_keys}))
    timeframes = tuple(sorted({k[1] for k in base_keys}, key=_TIMEFRAME_ORDER.index))
    start_date = min(list(datasets[k])[0].open_time for k in base_keys)
    end_date = max(list(datasets[k])[-1].close_time for k in base_keys)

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
        base_series=tuple(base_keys),
        strategy_version=_pipeline_version(trades, "strategy_version", STRATEGY_VERSION),
        feature_version=_pipeline_version(trades, "feature_version", FEATURE_VERSION),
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


# --------------------------------------------------------------------------- #
# Base-series scope
# --------------------------------------------------------------------------- #

def _resolve_base_keys(
    base_series: Sequence[DatasetKey] | None, datasets: Mapping
) -> list[DatasetKey]:
    if base_series is None:
        return sorted(datasets.keys())

    items = list(base_series)
    if not items:
        raise BacktestInputError("base_series must be non-empty when supplied")
    seen: set[DatasetKey] = set()
    for key in items:
        if not (isinstance(key, tuple) and len(key) == 2 and all(isinstance(p, str) for p in key)):
            raise BacktestInputError(
                f"base_series key {key!r} must be a (symbol, timeframe) tuple of str"
            )
        try:
            symbol = validate_symbol(key[0])
            timeframe = validate_timeframe(key[1])
        except MarketDataError as exc:
            raise BacktestInputError(str(exc)) from exc
        if key[0] != symbol or key[1] != timeframe:
            raise BacktestInputError(f"base_series key {key!r} is not canonical")
        if key in seen:
            raise BacktestInputError(f"duplicate base_series key {key!r}")
        if key not in datasets:
            raise BacktestInputError(f"base_series key {key!r} is not present in datasets")
        seen.add(key)
    return sorted(seen)


# --------------------------------------------------------------------------- #
# Pipeline wrapping (already-validated series -> unexpected domain error)
# --------------------------------------------------------------------------- #

def _features_for(series, symbol: str, timeframe: str):
    try:
        return calculate_features(series)
    except (FeatureError, MarketDataError) as exc:
        raise BacktestCalculationError(
            f"feature calculation failed for {symbol} {timeframe} "
            f"(phase=features): {type(exc).__name__}"
        ) from exc


def _evaluate_signal(row, symbol: str, timeframe: str, index: int, candle: Candle):
    try:
        return evaluate_signal(row)
    except SignalError as exc:
        raise BacktestCalculationError(
            f"signal evaluation failed for {symbol} {timeframe} at index {index} "
            f"open_time={candle.open_time.isoformat()} (phase=signal): {type(exc).__name__}"
        ) from exc


def _evaluate_risk(signal, row, candle, entry_candle, symbol: str, timeframe: str, index: int):
    try:
        return evaluate_risk(signal, row, candle, entry_candle.open)
    except RiskError as exc:
        raise BacktestCalculationError(
            f"risk evaluation failed for {symbol} {timeframe} at index {index} "
            f"open_time={candle.open_time.isoformat()} (phase=risk): {type(exc).__name__}"
        ) from exc


def _pipeline_version(trades: Sequence[BacktestTrade], attr: str, authoritative: str) -> str:
    """The exact version of the pipeline that actually ran. With no accepted
    trades this is the authoritative exported constant; otherwise every trade
    must agree with it (the frozen pipeline guarantees this)."""
    values = {getattr(t, attr) for t in trades}
    if not values:
        return authoritative
    if values != {authoritative}:  # pragma: no cover - frozen pipeline guarantee
        raise BacktestCalculationError(
            f"{attr} disagrees with the authoritative constant "
            f"{authoritative!r}: {sorted(values)}"
        )
    return authoritative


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
