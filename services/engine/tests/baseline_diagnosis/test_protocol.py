from __future__ import annotations

from datetime import UTC, datetime

import pytest

from research.baseline_diagnosis import protocol as P


def test_diagnosis_version_frozen():
    assert P.DIAGNOSIS_VERSION == "baseline-diagnosis-v0.1"


def test_holdout_starts_exactly_where_discovery_ends():
    assert P.HOLDOUT_START == P.DISCOVERY_END == datetime(2026, 1, 1, tzinfo=UTC)
    assert P.HOLDOUT_END == datetime(2026, 9, 1, tzinfo=UTC)


def test_score_buckets_cover_4_to_8_exactly():
    assert P.SCORE_BUCKETS == (4, 5, 6, 7, 8)


def test_score_to_strength_matches_phase4_formula():
    limit = 8
    for score, strength in P.SCORE_TO_STRENGTH.items():
        assert strength == abs(score) * 100 // limit


@pytest.mark.parametrize(
    "value,expected",
    [
        (0, "LT_25_BPS"),
        (24.99, "LT_25_BPS"),
        (25, "25_TO_LT_50_BPS"),
        (49.99, "25_TO_LT_50_BPS"),
        (50, "50_TO_LT_100_BPS"),
        (99.99, "50_TO_LT_100_BPS"),
        (100, "100_TO_LT_200_BPS"),
        (199.99, "100_TO_LT_200_BPS"),
        (200, "GE_200_BPS"),
        (10_000, "GE_200_BPS"),
    ],
)
def test_bps_bin_boundaries_exact(value, expected):
    assert P.bps_bin(value) == expected


@pytest.mark.parametrize(
    "value,expected",
    [
        (0, "ADX_LT_20"),
        (19.99, "ADX_LT_20"),
        (20, "ADX_20_TO_LT_25"),
        (24.99, "ADX_20_TO_LT_25"),
        (25, "ADX_25_TO_LT_35"),
        (34.99, "ADX_25_TO_LT_35"),
        (35, "ADX_GE_35"),
        (90, "ADX_GE_35"),
    ],
)
def test_adx_bin_boundaries_exact(value, expected):
    assert P.adx_bin(value) == expected


@pytest.mark.parametrize(
    "value,expected",
    [
        (1.0, "OUT_OF_RANGE_LT_1.25"),
        (1.25, "1.25_TO_LT_1.5"),
        (1.49, "1.25_TO_LT_1.5"),
        (1.5, "1.5_TO_LT_2.0"),
        (1.99, "1.5_TO_LT_2.0"),
        (2.0, "2.0_TO_LT_2.5"),
        (2.49, "2.0_TO_LT_2.5"),
        (2.5, "2.5_TO_3.0"),
        (3.0, "2.5_TO_3.0"),
        (3.01, "OUT_OF_RANGE_GT_3.0"),
    ],
)
def test_r_over_atr_bin_boundaries_exact(value, expected):
    assert P.r_over_atr_bin(value) == expected


def test_holdout_guard_raises_on_or_after_start():
    with pytest.raises(P.HoldoutAccessError):
        P.reject_holdout_timestamp(datetime(2026, 1, 1, tzinfo=UTC))
    P.reject_holdout_timestamp(datetime(2025, 12, 31, tzinfo=UTC))  # no raise
