"""§36 causality tests: future candles may change the label but never the
causal FeatureRow(t); next-bar open/barriers/label/resolution never enter X;
row inclusion is independent of Phase 4."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from app.features import calculate_features
from research.r2_dataset.protocol import PROHIBITED_MODEL_FEATURE_FIELDS, R2_FEATURE_COLUMNS_V0_1
from research.r2_dataset.resolver import resolve_direction

from .conftest import REF, flat_series, make_candle

UPPER = Decimal("102")
LOWER = Decimal("98")


def test_future_candle_change_can_alter_the_label():
    entry = make_candle(open_time=REF, o=100, h=100.5, low=99.5, c=100)
    quiet_future = flat_series(12, start=REF + timedelta(hours=1))
    series_no_touch = [entry, *quiet_future]

    touching = make_candle(open_time=REF + timedelta(hours=1), o=100, h=103, low=99.5, c=102.5)
    series_touch = [entry, touching, *flat_series(11, start=REF + timedelta(hours=2))]

    expires_at = quiet_future[-1].close_time
    result_no_touch = resolve_direction(
        upper_barrier=UPPER, lower_barrier=LOWER, series=series_no_touch, entry_index=1,
        label_expires_at=expires_at, base_timeframe="H1",
    )
    result_touch = resolve_direction(
        upper_barrier=UPPER, lower_barrier=LOWER, series=series_touch, entry_index=1,
        label_expires_at=expires_at, base_timeframe="H1",
    )
    assert result_no_touch.direction_class == "NO_TRADE"
    assert result_touch.direction_class == "BUY"


def test_future_candle_change_cannot_alter_featurerow_at_t():
    # two series identical through index t (inclusive), diverging only after
    past = flat_series(120, start=REF, price=100.0)
    common_prefix = past  # index 119 is "t"

    future_a = flat_series(5, start=past[-1].open_time + timedelta(hours=1), price=105.0)
    future_b = make_candle(
        open_time=past[-1].open_time + timedelta(hours=1), o=50, h=200, low=1, c=150,
    )

    series_a = [*common_prefix, *future_a]
    series_b = [*common_prefix, future_b]

    features_a = calculate_features(series_a)
    features_b = calculate_features(series_b)

    row_a = features_a[119]
    row_b = features_b[119]
    assert row_a.model_dump() == row_b.model_dump()


def test_prohibited_fields_never_in_feature_columns():
    assert not (set(R2_FEATURE_COLUMNS_V0_1) & PROHIBITED_MODEL_FEATURE_FIELDS)
    for forbidden in (
        "side", "raw_score", "technical_score", "signal_strength", "reference_entry",
        "upper_barrier", "lower_barrier", "barrier_distance", "label_expires_at",
        "direction_class", "resolution", "occurred_at",
    ):
        assert forbidden not in R2_FEATURE_COLUMNS_V0_1
        assert forbidden in PROHIBITED_MODEL_FEATURE_FIELDS
