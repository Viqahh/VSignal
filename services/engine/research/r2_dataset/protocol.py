"""Frozen R2A protocol — ``r2-full-market-dataset-v0.1``.

Every version string, feature column, label rule, barrier multiple, horizon,
split boundary, and prohibited field here is fixed **before** any row is
built. R2A produces a dataset, not a model — changing any of these requires
a new version and external review. Reuses the accepted Phase 8 v0.2
segmented source snapshots and the accepted, unmodified
``features-v0.1``/``app/backtest/barriers.py`` lower-timeframe hierarchy
constant; never a second feature engine, never a modified barrier resolver.
"""

from __future__ import annotations

from datetime import UTC, datetime
from types import MappingProxyType

R2_DATASET_PROTOCOL_VERSION = "r2-full-market-dataset-v0.1"
R2_FEATURE_SCHEMA_VERSION = "r2-market-features-v0.1"
R2_LABEL_VERSION = "r2-first-touch-direction-v0.1"
R2_SPLIT_VERSION = "r2-chronological-split-v0.1"
R2_DATASET_PREFIX = "vsignal-r2-dataset-v1"
ROW_ID_PREFIX = "vsignal-r2-row-v1"

#: the accepted Phase 8 v0.2 dataset R2A reuses as its only source of candles.
SOURCE_PHASE8_DATASET_ID = (
    "phase8-dataset-v2:d219eefa267591d4fb1734fae364147c40c6e97122c07cfcb405cb47c17a73ec"
)

SYMBOLS: tuple[str, ...] = ("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT")
TIMEFRAMES: tuple[str, ...] = ("M15", "H1", "H4")

# --------------------------------------------------------------------------- #
# Categorical context (§20) — known at decision time
# --------------------------------------------------------------------------- #
CATEGORICAL_CONTEXT_FIELDS: tuple[str, ...] = ("symbol", "timeframe")

# --------------------------------------------------------------------------- #
# Frozen 23 numeric/boolean causal market-state feature columns (§20)
# --------------------------------------------------------------------------- #
R2_FEATURE_COLUMNS_V0_1: tuple[str, ...] = (
    "close_vs_ema20",
    "close_vs_ema50",
    "close_vs_ema100",
    "ema20_slope",
    "ema50_slope",
    "rsi14",
    "atr14_pct",
    "bb_position20",
    "bb_width20",
    "return_volatility20",
    "adx14",
    "plus_di14",
    "minus_di14",
    "distance_to_structure_high20",
    "distance_to_structure_low20",
    "breakout_high20",
    "breakdown_low20",
    "volume_change_1",
    "volume_zscore20",
    "return_1",
    "return_3",
    "return_12",
    "return_24h_equivalent",
)
assert len(R2_FEATURE_COLUMNS_V0_1) == 23
BOOLEAN_FEATURE_COLUMNS: frozenset[str] = frozenset({"breakout_high20", "breakdown_low20"})
FLOAT_FEATURE_COLUMNS: frozenset[str] = frozenset(R2_FEATURE_COLUMNS_V0_1) - BOOLEAN_FEATURE_COLUMNS

# --------------------------------------------------------------------------- #
# Explicitly excluded deterministic-baseline-derived fields (§21) — R2A never
# calls Phase 4 for inclusion or features; these must never enter X.
# --------------------------------------------------------------------------- #
BASELINE_DERIVED_FIELDS: frozenset[str] = frozenset(
    {"side", "raw_score", "technical_score", "signal_strength"}
)

#: explicitly forbidden as a model feature key (§22) — deliberately larger
#: than the minimum required set, mirroring Phase 11's own discipline.
PROHIBITED_MODEL_FEATURE_FIELDS: frozenset[str] = frozenset(
    BASELINE_DERIVED_FIELDS
    | {
        "reference_entry",
        "upper_barrier",
        "lower_barrier",
        "barrier_distance",
        "label_expires_at",
        "direction_class",
        "resolution",
        "occurred_at",
        "atr14",
        "analysis_close_time",
        "entry_open_time",
        "ema20",
        "ema50",
        "ema100",
        "structure_high20",
        "structure_low20",
        "close",
        "open",
        "high",
        "low",
    }
)
assert not (set(R2_FEATURE_COLUMNS_V0_1) & PROHIBITED_MODEL_FEATURE_FIELDS)

# --------------------------------------------------------------------------- #
# Frozen ATR directional barrier (§11)
# --------------------------------------------------------------------------- #
R2_DIRECTION_BARRIER_ATR = 1.0

# --------------------------------------------------------------------------- #
# Frozen horizon (§12) — identical bar counts to risk-v0.1's own
# TIMEFRAME_HORIZON_BARS, reused as a frozen R2 constant (not imported live,
# so a future production risk-config change can never silently move this
# label's horizon).
# --------------------------------------------------------------------------- #
R2_HORIZON_BARS: MappingProxyType = MappingProxyType({"M15": 12, "H1": 12, "H4": 30})

# --------------------------------------------------------------------------- #
# Label contract (§13) and resolution contract (§25)
# --------------------------------------------------------------------------- #
DIRECTION_CLASSES: tuple[str, ...] = ("BUY", "SELL", "NO_TRADE", "UNAVAILABLE")
TRAINING_CLASSES: tuple[str, ...] = ("BUY", "SELL", "NO_TRADE")

RESOLUTIONS: tuple[str, ...] = (
    "UPPER_GAP",
    "LOWER_GAP",
    "UPPER_INTRABAR",
    "LOWER_INTRABAR",
    "LOWER_TIMEFRAME_UPPER",
    "LOWER_TIMEFRAME_LOWER",
    "TIME_EXPIRED",
    "UNAVAILABLE_AMBIGUOUS",
    "UNAVAILABLE_TRUNCATED",
    "UNAVAILABLE_NO_ENTRY",
    "UNAVAILABLE_BOUNDARY",
    "UNAVAILABLE_INVALID_BARRIER",
)

# --------------------------------------------------------------------------- #
# Frozen lower-timeframe ambiguity hierarchy (§15) — the exact accepted
# Phase 7 ``LOWER_TIMEFRAME_PREFERENCE`` mapping, reused unmodified.
# --------------------------------------------------------------------------- #
LOWER_TIMEFRAME_PREFERENCE: MappingProxyType = MappingProxyType(
    {"H4": ("M15", "H1"), "H1": ("M15",), "M15": ()}
)

# --------------------------------------------------------------------------- #
# Development period (§7) — R2A builds only 2022-01-01 <= t < 2025-01-01.
# The 2025 boundary applies both to candidate inclusion (analysis_open_time)
# and to label availability (label_expires_at).
# --------------------------------------------------------------------------- #
DEVELOPMENT_START = datetime(2022, 1, 1, tzinfo=UTC)
DEVELOPMENT_END = datetime(2025, 1, 1, tzinfo=UTC)


class R2BoundaryError(RuntimeError):
    """R2A refuses a timestamp outside the frozen 2022-01-01..2025-01-01
    development window."""


def reject_non_development_timestamp(dt: datetime) -> None:
    if not (DEVELOPMENT_START <= dt < DEVELOPMENT_END):
        raise R2BoundaryError(
            f"R2A refuses analysis_open_time {dt.isoformat()} outside the frozen "
            f"development window [{DEVELOPMENT_START.isoformat()}, "
            f"{DEVELOPMENT_END.isoformat()})"
        )


# --------------------------------------------------------------------------- #
# 2026 external holdout — reserved, never accessed by R2A (inherited guard).
# --------------------------------------------------------------------------- #
HOLDOUT_START = datetime(2026, 1, 1, tzinfo=UTC)
HOLDOUT_END = datetime(2026, 9, 1, tzinfo=UTC)


class HoldoutAccessError(RuntimeError):
    """Raised if R2A code is ever given a timestamp at/after the frozen 2026
    holdout start."""


def reject_holdout_timestamp(dt: datetime) -> None:
    if dt >= HOLDOUT_START:
        raise HoldoutAccessError(
            f"R2A refuses timestamp {dt.isoformat()} at/after the frozen holdout "
            f"start {HOLDOUT_START.isoformat()}"
        )


# --------------------------------------------------------------------------- #
# Chronological, purged walk-forward splits (§26) — no 2025 fold: the 2025
# internal-test period is explicitly reserved for a future, separately
# reviewed R2 protocol.
# --------------------------------------------------------------------------- #
WALK_FORWARD_FOLDS: tuple[tuple[str, datetime, datetime, datetime, datetime], ...] = (
    (
        "WF1",
        datetime(2022, 1, 1, tzinfo=UTC),
        datetime(2023, 1, 1, tzinfo=UTC),
        datetime(2023, 1, 1, tzinfo=UTC),
        datetime(2024, 1, 1, tzinfo=UTC),
    ),
    (
        "WF2",
        datetime(2022, 1, 1, tzinfo=UTC),
        datetime(2024, 1, 1, tzinfo=UTC),
        datetime(2024, 1, 1, tzinfo=UTC),
        datetime(2025, 1, 1, tzinfo=UTC),
    ),
)

__all__ = [
    "BASELINE_DERIVED_FIELDS",
    "BOOLEAN_FEATURE_COLUMNS",
    "CATEGORICAL_CONTEXT_FIELDS",
    "DEVELOPMENT_END",
    "DEVELOPMENT_START",
    "DIRECTION_CLASSES",
    "FLOAT_FEATURE_COLUMNS",
    "HOLDOUT_END",
    "HOLDOUT_START",
    "HoldoutAccessError",
    "LOWER_TIMEFRAME_PREFERENCE",
    "PROHIBITED_MODEL_FEATURE_FIELDS",
    "R2BoundaryError",
    "R2_DATASET_PREFIX",
    "R2_DATASET_PROTOCOL_VERSION",
    "R2_DIRECTION_BARRIER_ATR",
    "R2_FEATURE_COLUMNS_V0_1",
    "R2_FEATURE_SCHEMA_VERSION",
    "R2_HORIZON_BARS",
    "R2_LABEL_VERSION",
    "R2_SPLIT_VERSION",
    "RESOLUTIONS",
    "ROW_ID_PREFIX",
    "SOURCE_PHASE8_DATASET_ID",
    "SYMBOLS",
    "TIMEFRAMES",
    "TRAINING_CLASSES",
    "WALK_FORWARD_FOLDS",
    "reject_holdout_timestamp",
    "reject_non_development_timestamp",
]
