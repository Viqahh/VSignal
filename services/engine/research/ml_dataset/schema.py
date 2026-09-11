"""Canonical Phase 11 row shape: ``identity`` / ``features`` / ``label`` /
``audit``, kept explicitly separate so a loader cannot accidentally flatten
audit/future fields into the model matrix (§12).

Only ``row.features`` (exactly ``MODEL_FEATURE_COLUMNS_V0_1``) may become
``X``. Only ``row.label_tp1_success`` may become the initial ``y``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from math import isfinite

from app.backtest import canonical_decimal

from .protocol import (
    BOOLEAN_FEATURE_COLUMNS,
    FLOAT_FEATURE_COLUMNS,
    INT_FEATURE_COLUMNS,
    LABEL_VERSION,
    ML_FEATURE_SCHEMA_VERSION,
    MODEL_FEATURE_COLUMNS_V0_1,
    PROHIBITED_MODEL_FEATURE_FIELDS,
)


class SchemaError(RuntimeError):
    """A row violates the frozen Phase 11 feature/label schema contract."""


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat()


def _d(value: Decimal | None) -> str | None:
    return None if value is None else canonical_decimal(value)


@dataclass(frozen=True)
class MLDatasetRow:
    row_id: str

    # -- identity (never a model feature) ---------------------------------- #
    analysis_open_time: datetime
    analysis_close_time: datetime
    symbol: str
    timeframe: str
    side: str
    segment: str

    # -- features: exactly MODEL_FEATURE_COLUMNS_V0_1, candle-t only ------- #
    features: dict[str, float | int | bool] = field(repr=False)

    # -- label --------------------------------------------------------------#
    label_available: bool = True
    label_tp1_success: int | None = None
    tp1_outcome: str = ""

    # -- audit-only (future-derived; never a model feature) ----------------- #
    audit: dict = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        validate_feature_schema(self.features)
        if self.label_available and self.label_tp1_success not in (0, 1):
            raise SchemaError(
                f"label_available row must have label_tp1_success in (0, 1), "
                f"got {self.label_tp1_success!r}"
            )
        if not self.label_available and self.label_tp1_success is not None:
            raise SchemaError("an unavailable label must have label_tp1_success=None")

    def to_canonical_dict(self) -> dict:
        return {
            "row_id": self.row_id,
            "identity": {
                "analysis_open_time": _iso(self.analysis_open_time),
                "analysis_close_time": _iso(self.analysis_close_time),
                "symbol": self.symbol,
                "timeframe": self.timeframe,
                "side": self.side,
                "segment": self.segment,
            },
            "features": dict(self.features),
            "label": {
                "label_version": LABEL_VERSION,
                "label_available": self.label_available,
                "label_tp1_success": self.label_tp1_success,
                "tp1_outcome": self.tp1_outcome,
            },
            "audit": dict(self.audit),
        }


def validate_feature_schema(features: dict) -> None:
    """§11 feature-schema invariants: exact key set, every float finite,
    booleans remain booleans, no prohibited field ever present."""
    keys = set(features)
    expected = set(MODEL_FEATURE_COLUMNS_V0_1)
    if keys != expected:
        missing = expected - keys
        extra = keys - expected
        raise SchemaError(f"features key set mismatch: missing={missing} extra={extra}")
    if keys & PROHIBITED_MODEL_FEATURE_FIELDS:  # pragma: no cover - expected empty by construction
        raise SchemaError("a prohibited field is present in features")
    for name in BOOLEAN_FEATURE_COLUMNS:
        if not isinstance(features[name], bool):
            raise SchemaError(f"{name} must be bool, got {type(features[name]).__name__}")
    for name in INT_FEATURE_COLUMNS:
        value = features[name]
        if isinstance(value, bool) or not isinstance(value, int):
            raise SchemaError(f"{name} must be int, got {type(value).__name__}")
    for name in FLOAT_FEATURE_COLUMNS:
        value = features[name]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise SchemaError(f"{name} must be a finite float, got {type(value).__name__}")
        if not isfinite(value):
            raise SchemaError(f"{name} is not finite: {value!r}")


def build_dataset_schema_artifact() -> dict:
    """The frozen, versioned schema contract — Phase 12 must load this and
    fail if the generated row schema differs (§35)."""
    return {
        "feature_schema_version": ML_FEATURE_SCHEMA_VERSION,
        "label_version": LABEL_VERSION,
        "identity_fields": [
            "analysis_open_time",
            "analysis_close_time",
            "symbol",
            "timeframe",
            "side",
            "segment",
        ],
        "categorical_context_fields": ["symbol", "timeframe", "side"],
        "feature_fields": list(MODEL_FEATURE_COLUMNS_V0_1),
        "feature_types": {
            **{name: "bool" for name in sorted(BOOLEAN_FEATURE_COLUMNS)},
            **{name: "int" for name in sorted(INT_FEATURE_COLUMNS)},
            **{name: "float" for name in sorted(FLOAT_FEATURE_COLUMNS)},
        },
        "label_fields": ["label_version", "label_available", "label_tp1_success", "tp1_outcome"],
        "audit_fields": [
            "tp1_resolution",
            "tp1_gross_r",
            "tp1_net_r_base",
            "tp2_outcome",
            "tp2_gross_r",
            "tp2_net_r_base",
            "tp3_outcome",
            "tp3_gross_r",
            "tp3_net_r_base",
            "reference_entry",
            "stop",
            "risk_distance",
            "expires_at",
        ],
        "prohibited_model_feature_fields": sorted(PROHIBITED_MODEL_FEATURE_FIELDS),
        "versions": {
            "feature_version": "features-v0.1",
            "strategy_version": "trend-baseline-v0.1",
            "risk_version": "risk-v0.1",
        },
    }
