"""A9B `StrategyFamily` domain: enum membership, normalization, and the
immutable concrete strategy-version registry."""

from __future__ import annotations

import pytest

from app.multi_strategy.domain import (
    AUTO_ROUTER_VERSION,
    BREAKOUT_VERSION,
    MEAN_REVERSION_VERSION,
    NEWS_VERSION,
    STRATEGY_VERSIONS,
    SYSTEMATIC_QUANT_VERSION,
    TREND_FOLLOWING_VERSION,
    StrategyFamily,
    validate_strategy_family,
)
from app.multi_strategy.errors import UnsupportedStrategyFamilyError


def test_strategy_family_exact_members():
    assert {f.value for f in StrategyFamily} == {
        "AUTO",
        "TREND_FOLLOWING",
        "MEAN_REVERSION",
        "BREAKOUT",
        "NEWS",
        "SYSTEMATIC_QUANT",
    }


@pytest.mark.parametrize("family", list(StrategyFamily))
def test_validate_strategy_family_accepts_enum_directly(family):
    assert validate_strategy_family(family) is family


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("auto", StrategyFamily.AUTO),
        ("  BREAKOUT  ", StrategyFamily.BREAKOUT),
        ("Mean_Reversion", StrategyFamily.MEAN_REVERSION),
        ("news", StrategyFamily.NEWS),
    ],
)
def test_validate_strategy_family_normalizes_case_and_whitespace(raw, expected):
    assert validate_strategy_family(raw) is expected


def test_validate_strategy_family_rejects_unsupported_string():
    with pytest.raises(UnsupportedStrategyFamilyError):
        validate_strategy_family("NOT_A_FAMILY")


def test_validate_strategy_family_rejects_non_string_non_enum():
    with pytest.raises(UnsupportedStrategyFamilyError):
        validate_strategy_family(123)  # type: ignore[arg-type]


def test_strategy_versions_exact_values():
    assert STRATEGY_VERSIONS == {
        StrategyFamily.TREND_FOLLOWING: TREND_FOLLOWING_VERSION,
        StrategyFamily.MEAN_REVERSION: MEAN_REVERSION_VERSION,
        StrategyFamily.BREAKOUT: BREAKOUT_VERSION,
        StrategyFamily.NEWS: NEWS_VERSION,
        StrategyFamily.SYSTEMATIC_QUANT: SYSTEMATIC_QUANT_VERSION,
    }


def test_strategy_versions_excludes_auto():
    assert StrategyFamily.AUTO not in STRATEGY_VERSIONS


def test_version_identities_frozen_exact_strings():
    assert TREND_FOLLOWING_VERSION == "trend-following-v0.1"
    assert MEAN_REVERSION_VERSION == "mean-reversion-v0.1"
    assert BREAKOUT_VERSION == "breakout-v0.1"
    assert NEWS_VERSION == "news-event-response-v0.1"
    assert SYSTEMATIC_QUANT_VERSION == "systematic-quant-rules-v0.1"
    assert AUTO_ROUTER_VERSION == "auto-router-v0.1"


def test_strategy_versions_mapping_is_immutable():
    with pytest.raises(TypeError):
        STRATEGY_VERSIONS[StrategyFamily.BREAKOUT] = "tampered"  # type: ignore[index]
