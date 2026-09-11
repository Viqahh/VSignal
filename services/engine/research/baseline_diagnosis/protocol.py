"""Frozen R1 diagnosis protocol — ``baseline-diagnosis-v0.1``.

Every dimension, bin boundary, and sample-size guardrail here is fixed
**before** any diagnostic number is seen. This is exploratory diagnosis on the
already-observed (discovery) 2022-2025 ``baseline-eval-v0.2`` dataset — it may
generate hypotheses, never evidence of a newly profitable strategy. No result
computed under this protocol may be called out-of-sample.

The frozen future holdout ``[2026-01-01T00:00:00Z, 2026-09-01T00:00:00Z)`` is
reserved now, before any v0.2 candidate exists, and R1 code must refuse any
diagnostic input timestamped on/after ``HOLDOUT_START``.
"""

from __future__ import annotations

from datetime import UTC, datetime
from types import MappingProxyType

from research.phase8 import protocol as _V1
from research.phase8 import protocol_v0_2 as _V2

DIAGNOSIS_VERSION = "baseline-diagnosis-v0.1"

# -- discovery window (identical to the accepted baseline-eval-v0.2 outer window) #
DISCOVERY_START = _V2.OFFICIAL_START  # 2022-01-01T00:00:00Z
DISCOVERY_END = _V2.OFFICIAL_END  # 2026-01-01T00:00:00Z

# -- frozen future holdout — reserved now, not accessed by R1 ----------------- #
HOLDOUT_START = datetime(2026, 1, 1, tzinfo=UTC)
HOLDOUT_END = datetime(2026, 9, 1, tzinfo=UTC)
assert HOLDOUT_START == DISCOVERY_END, "holdout must begin exactly where discovery ends"

YEAR_BUCKETS = _V1.YEAR_BUCKETS  # inherited unchanged (2022/2023/2024/2025)
SEGMENTS = _V2.SEGMENTS
INCIDENT_ID = _V2.INCIDENT_ID

# -- sample-size guardrails (evidence caution, not statistical significance) -- #
MIN_DIAGNOSTIC_COUNT = 100
MIN_CANDIDATE_COUNT = 1000
LOW_SAMPLE = "LOW_SAMPLE"
INSUFFICIENT_FOR_PRIMARY_CANDIDATE = "INSUFFICIENT_FOR_PRIMARY_CANDIDATE"

MAX_CANDIDATES = 3

# --------------------------------------------------------------------------- #
# Predeclared diagnostic dimensions (§10) — do not add cuts after seeing results
# --------------------------------------------------------------------------- #

SCORE_BUCKETS: tuple[int, ...] = (4, 5, 6, 7, 8)
STRENGTH_BUCKETS: tuple[int, ...] = (50, 62, 75, 87, 100)
#: technical_score (abs) -> signal_strength, per the frozen Phase 4 formula
#: ``abs(technical_score) * 100 // 8``.
SCORE_TO_STRENGTH: MappingProxyType = MappingProxyType(
    dict(zip(SCORE_BUCKETS, STRENGTH_BUCKETS, strict=True))
)

ADX_BINS: tuple[str, ...] = (
    "ADX_LT_20",
    "ADX_20_TO_LT_25",
    "ADX_25_TO_LT_35",
    "ADX_GE_35",
)

BPS_BINS: tuple[str, ...] = (
    "LT_25_BPS",
    "25_TO_LT_50_BPS",
    "50_TO_LT_100_BPS",
    "100_TO_LT_200_BPS",
    "GE_200_BPS",
)

#: risk_distance / ATR14 — bounded by risk-v0.1's own [min_stop_atr, max_stop_atr]
#: = [1.25, 3.0] geometry; "OUT_OF_RANGE" would indicate a contract violation.
R_OVER_ATR_BINS: tuple[str, ...] = (
    "1.25_TO_LT_1.5",
    "1.5_TO_LT_2.0",
    "2.0_TO_LT_2.5",
    "2.5_TO_3.0",
)

RESOLUTIONS: tuple[str, ...] = (
    "TARGET_INTRABAR",
    "STOP_INTRABAR",
    "TARGET_GAP_CAPPED",
    "STOP_GAP",
    "LOWER_TIMEFRAME_TARGET",
    "LOWER_TIMEFRAME_STOP",
    "AMBIGUOUS_SL_FIRST",
    "TIME_EXPIRED",
    "INSUFFICIENT_DATA",
)

CONTRIBUTION_IDS: tuple[str, ...] = (
    "TREND_FULL_BULL",
    "TREND_FULL_BEAR",
    "TREND_EMA20_ABOVE_EMA50",
    "TREND_EMA20_BELOW_EMA50",
    "PRICE_ABOVE_EMA100",
    "PRICE_BELOW_EMA100",
    "EMA_SLOPE_BULL",
    "EMA_SLOPE_BEAR",
    "RSI_BULL_ZONE",
    "RSI_BEAR_ZONE",
    "ADX_BULL_CONFIRM",
    "ADX_BEAR_CONFIRM",
    "BREAKOUT_HIGH20",
    "BREAKDOWN_LOW20",
    "VOLUME_BREAKOUT_CONFIRM",
    "VOLUME_BREAKDOWN_CONFIRM",
)

#: the only two-dimensional interactions allowed in v0.1 (§18).
INTERACTIONS: tuple[str, ...] = (
    "timeframe_x_abs_score",
    "timeframe_x_risk_distance_bps",
    "timeframe_x_full_trend_stack",
    "timeframe_x_breakout_family",
    "side_x_abs_score",
)


class HoldoutAccessError(RuntimeError):
    """Raised when R1 research code is given a timestamp inside/after the
    frozen 2026 holdout. This is the main protection against turning diagnosis
    into post-hoc overfitting."""


def reject_holdout_timestamp(dt: datetime) -> None:
    """Refuse any diagnostic input timestamped on/after ``HOLDOUT_START``."""
    if dt >= HOLDOUT_START:
        raise HoldoutAccessError(
            f"R1 diagnosis refuses timestamp {dt.isoformat()} at/after the frozen "
            f"holdout start {HOLDOUT_START.isoformat()}"
        )


def bps_bin(value_bps) -> str:
    if value_bps < 25:
        return "LT_25_BPS"
    if value_bps < 50:
        return "25_TO_LT_50_BPS"
    if value_bps < 100:
        return "50_TO_LT_100_BPS"
    if value_bps < 200:
        return "100_TO_LT_200_BPS"
    return "GE_200_BPS"


def adx_bin(adx14: float) -> str:
    if adx14 < 20:
        return "ADX_LT_20"
    if adx14 < 25:
        return "ADX_20_TO_LT_25"
    if adx14 < 35:
        return "ADX_25_TO_LT_35"
    return "ADX_GE_35"


def r_over_atr_bin(ratio) -> str:
    if ratio < 1.25:
        return "OUT_OF_RANGE_LT_1.25"
    if ratio < 1.5:
        return "1.25_TO_LT_1.5"
    if ratio < 2.0:
        return "1.5_TO_LT_2.0"
    if ratio < 2.5:
        return "2.0_TO_LT_2.5"
    if ratio <= 3.0:
        return "2.5_TO_3.0"
    return "OUT_OF_RANGE_GT_3.0"
