"""Canonical R2A row shape: ``identity`` / ``features`` / ``label`` /
``audit``, kept explicitly separate so a loader cannot accidentally flatten
audit/future fields into the model matrix.

Only ``row.features`` (exactly ``R2_FEATURE_COLUMNS_V0_1``) plus
``row.symbol``/``row.timeframe`` may become ``X``. ``row.direction_class`` is
the label; it is a future training class only when in ``TRAINING_CLASSES``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from math import isfinite

from app.backtest import canonical_decimal

from .protocol import (
    BOOLEAN_FEATURE_COLUMNS,
    DIRECTION_CLASSES,
    FLOAT_FEATURE_COLUMNS,
    PROHIBITED_MODEL_FEATURE_FIELDS,
    R2_FEATURE_COLUMNS_V0_1,
    R2_FEATURE_SCHEMA_VERSION,
    R2_LABEL_VERSION,
    RESOLUTIONS,
    TRAINING_CLASSES,
)


class SchemaError(RuntimeError):
    """A row violates the frozen R2A feature/label schema contract."""


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat()


def _d(value: Decimal | None) -> str | None:
    return None if value is None else canonical_decimal(value)


@dataclass(frozen=True)
class R2DatasetRow:
    row_id: str

    # -- identity (never a model feature) ---------------------------------- #
    analysis_open_time: datetime
    analysis_close_time: datetime
    symbol: str
    timeframe: str
    segment: str

    # -- features: exactly R2_FEATURE_COLUMNS_V0_1, candle-t only ---------- #
    features: dict[str, float | bool] = field(repr=False)

    # -- label ---------------------------------------------------------------#
    label_available: bool
    direction_class: str  # BUY | SELL | NO_TRADE | UNAVAILABLE
    resolution: str
    label_expires_at: datetime | None

    # -- audit-only (future-derived; never a model feature) ----------------- #
    audit: dict = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        validate_feature_schema(self.features)
        if self.direction_class not in DIRECTION_CLASSES:
            raise SchemaError(f"unknown direction_class {self.direction_class!r}")
        if self.resolution not in RESOLUTIONS:
            raise SchemaError(f"unknown resolution {self.resolution!r}")
        expected_available = self.direction_class in TRAINING_CLASSES
        if self.label_available != expected_available:
            raise SchemaError(
                f"label_available={self.label_available} inconsistent with "
                f"direction_class={self.direction_class!r}"
            )
        if not self.label_available and self.direction_class != "UNAVAILABLE":
            raise SchemaError("an unavailable label must have direction_class UNAVAILABLE")

    def to_canonical_dict(self) -> dict:
        return {
            "row_id": self.row_id,
            "identity": {
                "analysis_open_time": _iso(self.analysis_open_time),
                "analysis_close_time": _iso(self.analysis_close_time),
                "symbol": self.symbol,
                "timeframe": self.timeframe,
                "segment": self.segment,
            },
            "features": dict(self.features),
            "label": {
                "label_version": R2_LABEL_VERSION,
                "label_available": self.label_available,
                "direction_class": self.direction_class,
                "resolution": self.resolution,
                "label_expires_at": (
                    None if self.label_expires_at is None else _iso(self.label_expires_at)
                ),
            },
            "audit": dict(self.audit),
        }


def validate_feature_schema(features: dict) -> None:
    """Frozen feature-schema invariants: exact key set, every float finite,
    booleans remain booleans, no prohibited field ever present."""
    keys = set(features)
    expected = set(R2_FEATURE_COLUMNS_V0_1)
    if keys != expected:
        missing = expected - keys
        extra = keys - expected
        raise SchemaError(f"features key set mismatch: missing={missing} extra={extra}")
    if keys & PROHIBITED_MODEL_FEATURE_FIELDS:  # pragma: no cover - expected empty by construction
        raise SchemaError("a prohibited field is present in features")
    for name in BOOLEAN_FEATURE_COLUMNS:
        if not isinstance(features[name], bool):
            raise SchemaError(f"{name} must be bool, got {type(features[name]).__name__}")
    for name in FLOAT_FEATURE_COLUMNS:
        value = features[name]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise SchemaError(f"{name} must be a finite float, got {type(value).__name__}")
        if not isfinite(value):
            raise SchemaError(f"{name} is not finite: {value!r}")


def build_dataset_schema_artifact() -> dict:
    """The frozen, versioned schema contract R2B must load and fail against
    if the generated row schema ever differs."""
    return {
        "feature_schema_version": R2_FEATURE_SCHEMA_VERSION,
        "label_version": R2_LABEL_VERSION,
        "identity_fields": [
            "analysis_open_time",
            "analysis_close_time",
            "symbol",
            "timeframe",
            "segment",
        ],
        "categorical_context_fields": ["symbol", "timeframe"],
        "feature_fields": list(R2_FEATURE_COLUMNS_V0_1),
        "feature_types": {
            **{name: "bool" for name in sorted(BOOLEAN_FEATURE_COLUMNS)},
            **{name: "float" for name in sorted(FLOAT_FEATURE_COLUMNS)},
        },
        "label_fields": [
            "label_version", "label_available", "direction_class", "resolution",
            "label_expires_at",
        ],
        "training_classes": list(TRAINING_CLASSES),
        "audit_fields": [
            "reference_entry", "atr14", "barrier_distance", "upper_barrier",
            "lower_barrier", "occurred_at",
        ],
        "prohibited_model_feature_fields": sorted(PROHIBITED_MODEL_FEATURE_FIELDS),
        "versions": {"feature_version": "features-v0.1"},
    }
