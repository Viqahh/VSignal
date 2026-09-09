"""VSignal Phase 7 — reproducible historical backtesting engine.

Deterministic signal-level research replay of the frozen Phase 3 -> 4 -> 5
pipeline over validated historical candle datasets. Decision on closed candle
``t``; execution at ``Candle[t+1].open``; Decimal fee/slippage/spread
accounting; TP1/TP2/TP3 triple-barrier outcomes with a frozen ambiguity policy.

It reports mechanics and metrics only — it draws **no** profitability or
readiness conclusion (that is Phase 8) — and never writes simulated trades into
the Phase 6 ``signals`` / ``signal_events`` / ``generation_runs`` tables.
"""

from .canonical import canonical_decimal
from .config import (
    AMBIGUITY_POLICY,
    BACKTEST_V0_1,
    BACKTEST_VERSION,
    ENTRY_POLICY,
    BacktestConfig,
)
from .dataset import DATASET_VERSION_PREFIX, dataset_version, validate_datasets
from .engine import run_backtest
from .errors import (
    BacktestCalculationError,
    BacktestError,
    BacktestInputError,
    BacktestPersistenceError,
)
from .models import (
    BacktestCounters,
    BacktestReport,
    BacktestRunRecord,
    BacktestTrade,
    GroupMetrics,
    Outcome,
    PolicyMetrics,
    Resolution,
    TargetOutcome,
)
from .persistence import persist_backtest_run

__all__ = [
    "AMBIGUITY_POLICY",
    "BACKTEST_V0_1",
    "BACKTEST_VERSION",
    "DATASET_VERSION_PREFIX",
    "ENTRY_POLICY",
    "BacktestCalculationError",
    "BacktestConfig",
    "BacktestCounters",
    "BacktestError",
    "BacktestInputError",
    "BacktestPersistenceError",
    "BacktestReport",
    "BacktestRunRecord",
    "BacktestTrade",
    "GroupMetrics",
    "Outcome",
    "PolicyMetrics",
    "Resolution",
    "TargetOutcome",
    "canonical_decimal",
    "dataset_version",
    "persist_backtest_run",
    "run_backtest",
    "validate_datasets",
]
