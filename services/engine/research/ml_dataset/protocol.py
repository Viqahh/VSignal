"""Frozen Phase 11 ML dataset protocol — ``ml-dataset-v0.1``.

Every version string, feature column, label rule, split boundary, and
prohibited field here is fixed **before** any model is trained. This module
produces a dataset, not a model; changing a feature column, the label rule, a
split boundary, or the prohibited-field set requires a new
``ML_DATASET_VERSION_PREFIX`` / ``ML_FEATURE_SCHEMA_VERSION`` /
``LABEL_VERSION`` / ``ML_SPLIT_VERSION`` and external review.
"""

from __future__ import annotations

from datetime import UTC, datetime
from types import MappingProxyType

DATASET_PROTOCOL_VERSION = "ml-dataset-v0.1"
ML_DATASET_VERSION_PREFIX = "vsignal-ml-dataset-v1"
ML_FEATURE_SCHEMA_VERSION = "ml-features-v0.1"
LABEL_VERSION = "tp1-barrier-success-v0.1"
ML_SPLIT_VERSION = "ml-chronological-split-v0.1"
ROW_ID_PREFIX = "vsignal-ml-row-v1"

#: the accepted Phase 8 v0.2 dataset this Phase 11 dataset is built from.
SOURCE_PHASE8_DATASET_ID = (
    "phase8-dataset-v2:d219eefa267591d4fb1734fae364147c40c6e97122c07cfcb405cb47c17a73ec"
)

# --------------------------------------------------------------------------- #
# Candidate universe (§6) — the frozen accepted-signal universe only
# --------------------------------------------------------------------------- #
EXPECTED_CANDIDATE_ROWS = 186158
EXPECTED_TP1_LABELED_ROWS = 186075
EXPECTED_TP1_UNAVAILABLE_ROWS = 83
assert EXPECTED_TP1_LABELED_ROWS + EXPECTED_TP1_UNAVAILABLE_ROWS == EXPECTED_CANDIDATE_ROWS

# --------------------------------------------------------------------------- #
# Categorical context (§10) — known at decision time, not one-hot encoded here
# --------------------------------------------------------------------------- #
CATEGORICAL_CONTEXT_FIELDS: tuple[str, ...] = ("symbol", "timeframe", "side")

# --------------------------------------------------------------------------- #
# Frozen numeric/boolean model feature columns (§10) — candle-t only
# --------------------------------------------------------------------------- #
MODEL_FEATURE_COLUMNS_V0_1: tuple[str, ...] = (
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
    "raw_score",
    "technical_score",
    "signal_strength",
)
#: boolean-valued feature columns (everything else in MODEL_FEATURE_COLUMNS_V0_1
#: is float, except raw_score/technical_score/signal_strength which are int).
BOOLEAN_FEATURE_COLUMNS: frozenset[str] = frozenset({"breakout_high20", "breakdown_low20"})
INT_FEATURE_COLUMNS: frozenset[str] = frozenset({"raw_score", "technical_score", "signal_strength"})
FLOAT_FEATURE_COLUMNS: frozenset[str] = frozenset(MODEL_FEATURE_COLUMNS_V0_1) - (
    BOOLEAN_FEATURE_COLUMNS | INT_FEATURE_COLUMNS
)

#: explicitly forbidden as a model feature key — future/entry/risk/outcome
#: fields that must never enter ``X``. Deliberately larger than the minimum
#: required set (§25: "the exact prohibited set may be larger").
PROHIBITED_MODEL_FEATURE_FIELDS: frozenset[str] = frozenset(
    {
        "entry",
        "reference_entry",
        "stop",
        "tp1",
        "tp2",
        "tp3",
        "target_price",
        "risk_distance",
        "risk_distance_bps",
        "max_allowed_risk_distance",
        "structure_reference",
        "structure_stop",
        "minimum_stop",
        "expires_at",
        "horizon_bars",
        "outcome",
        "resolution",
        "occurred_at",
        "exit_reference",
        "entry_fill",
        "exit_fill",
        "fee_cost",
        "gross_pnl",
        "net_pnl",
        "gross_r",
        "net_r",
        "tp1_outcome",
        "tp1_resolution",
        "tp1_gross_r",
        "tp1_net_r_base",
        "tp2_outcome",
        "tp2_gross_r",
        "tp2_net_r_base",
        "tp3_outcome",
        "tp3_gross_r",
        "tp3_net_r_base",
        "label_tp1_success",
        "label_available",
        "label_version",
        "analysis_close_time",
        "entry_open_time",
        # absolute price-level fields excluded from v0.1 (§10)
        "ema20",
        "ema50",
        "ema100",
        "atr14",
        "structure_high20",
        "structure_low20",
        "close",
        "open",
        "high",
        "low",
    }
)
assert not (set(MODEL_FEATURE_COLUMNS_V0_1) & PROHIBITED_MODEL_FEATURE_FIELDS)

# --------------------------------------------------------------------------- #
# Frozen future holdout — reserved, never accessed by Phase 11
# --------------------------------------------------------------------------- #
HOLDOUT_START = datetime(2026, 1, 1, tzinfo=UTC)
HOLDOUT_END = datetime(2026, 9, 1, tzinfo=UTC)


class HoldoutAccessError(RuntimeError):
    """Raised when Phase 11 code is given a timestamp at/after the frozen
    2026 holdout start. The main protection against leaking the external
    holdout into this research artifact."""


def reject_holdout_timestamp(dt: datetime) -> None:
    if dt >= HOLDOUT_START:
        raise HoldoutAccessError(
            f"Phase 11 refuses timestamp {dt.isoformat()} at/after the frozen "
            f"holdout start {HOLDOUT_START.isoformat()}"
        )


# --------------------------------------------------------------------------- #
# Chronological development protocol (§20-23)
# --------------------------------------------------------------------------- #
#: (fold_id, train_start, train_end, validation_start, validation_end)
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
#: internal final test plan — NOT the external untouched holdout. May only be
#: read once Phase 12 model/threshold selection is frozen on the dev folds.
INTERNAL_FINAL: MappingProxyType = MappingProxyType(
    {
        "fold_id": "INTERNAL_FINAL",
        "refit_start": datetime(2022, 1, 1, tzinfo=UTC),
        "refit_end": datetime(2025, 1, 1, tzinfo=UTC),
        "test_start": datetime(2025, 1, 1, tzinfo=UTC),
        "test_end": datetime(2026, 1, 1, tzinfo=UTC),
    }
)
assert INTERNAL_FINAL["test_end"] == HOLDOUT_START
