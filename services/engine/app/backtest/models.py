"""Frozen typed models for the pure backtest report.

No random UUID, no wall clock, no mutable state anywhere in here — a report is a
deterministic function of ``(datasets, config)``. Persistence adds an ``id`` and
``created_at`` outside the pure engine.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel

from .config import BacktestConfig


class Outcome(StrEnum):
    WIN = "WIN"
    LOSS = "LOSS"
    EXPIRED = "EXPIRED"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class Resolution(StrEnum):
    """Stable code describing *how* a target policy resolved."""

    TARGET_INTRABAR = "TARGET_INTRABAR"
    STOP_INTRABAR = "STOP_INTRABAR"
    TARGET_GAP_CAPPED = "TARGET_GAP_CAPPED"
    STOP_GAP = "STOP_GAP"
    LOWER_TIMEFRAME_TARGET = "LOWER_TIMEFRAME_TARGET"
    LOWER_TIMEFRAME_STOP = "LOWER_TIMEFRAME_STOP"
    AMBIGUOUS_SL_FIRST = "AMBIGUOUS_SL_FIRST"
    TIME_EXPIRED = "TIME_EXPIRED"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class TargetOutcome(BaseModel):
    model_config = {"frozen": True}

    target_level: int          # 1 | 2 | 3
    target_rr: int             # 2 | 3 | 4
    target_price: Decimal

    outcome: Outcome
    resolution: Resolution
    occurred_at: datetime | None
    exit_reference: Decimal | None

    # execution / cost accounting — all None for INSUFFICIENT_DATA
    entry_fill: Decimal | None
    exit_fill: Decimal | None
    fee_cost: Decimal | None
    gross_pnl: Decimal | None
    net_pnl: Decimal | None
    gross_r: Decimal | None
    net_r: Decimal | None


class BacktestTrade(BaseModel):
    model_config = {"frozen": True}

    backtest_version: str
    dataset_version: str

    symbol: str
    timeframe: str
    style: str
    side: str                  # BUY | SELL

    analysis_open_time: datetime
    analysis_close_time: datetime
    entry_open_time: datetime
    reference_entry: Decimal
    stop: Decimal
    risk_distance: Decimal
    expires_at: datetime

    strategy_version: str
    feature_version: str
    risk_version: str
    raw_score: int | None
    technical_score: int | None
    signal_strength: int | None

    #: exactly three, ordered TP1, TP2, TP3
    target_outcomes: tuple[TargetOutcome, ...]


class GroupMetrics(BaseModel):
    """Core counts + expectancy for one breakdown group or one policy."""

    model_config = {"frozen": True}

    evaluated_signals: int
    wins: int
    losses: int
    expired: int
    insufficient_data: int

    win_rate: Decimal | None
    loss_rate: Decimal | None
    expired_rate: Decimal | None

    average_gross_r: Decimal | None
    median_gross_r: Decimal | None
    average_net_r: Decimal | None
    median_net_r: Decimal | None

    gross_expectancy_r: Decimal | None
    net_expectancy_r: Decimal | None
    gross_profit_factor: Decimal | None
    net_profit_factor: Decimal | None

    maximum_drawdown_r: Decimal
    longest_losing_streak: int


class PolicyMetrics(BaseModel):
    """Metrics for one target policy (TP1 / TP2 / TP3) plus its breakdowns."""

    model_config = {"frozen": True}

    target_level: int
    target_rr: int

    overall: GroupMetrics
    by_symbol: tuple[tuple[str, GroupMetrics], ...]
    by_timeframe: tuple[tuple[str, GroupMetrics], ...]
    by_side: tuple[tuple[str, GroupMetrics], ...]


class BacktestCounters(BaseModel):
    model_config = {"frozen": True}

    decision_opportunities: int
    phase4_no_trade: int
    phase4_directional_candidates: int
    phase5_no_trade: int
    accepted_signals: int
    incomplete_signal_entries: int


class BacktestReport(BaseModel):
    model_config = {"frozen": True}

    backtest_version: str
    dataset_version: str
    config: BacktestConfig

    #: canonical selected base-series keys — part of the run identity.
    base_series: tuple[tuple[str, str], ...]

    strategy_version: str
    feature_version: str
    risk_version: str

    #: scope reported from the selected base series only (auxiliary
    #: lower-timeframe series never widen it).
    symbols: tuple[str, ...]
    timeframes: tuple[str, ...]
    start_date: datetime
    end_date: datetime

    counters: BacktestCounters
    signal_coverage: Decimal | None

    trades: tuple[BacktestTrade, ...]

    tp1: PolicyMetrics
    tp2: PolicyMetrics
    tp3: PolicyMetrics


class BacktestRunRecord(BaseModel):
    """A persisted ``backtest_runs`` row (metrics summary only, no trades)."""

    model_config = {"frozen": True}

    id: UUID
    backtest_version: str
    strategy_version: str
    feature_version: str
    risk_version: str
    dataset_version: str
    symbols: tuple[str, ...]
    timeframes: tuple[str, ...]
    start_date: datetime
    end_date: datetime
    configuration_json: dict
    metrics_json: dict
    created_at: datetime
