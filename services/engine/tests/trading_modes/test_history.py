import pytest

from app.trading_modes.acquisition import (
    ANALYSIS_HISTORY_FLOOR_BARS_V2,
    HISTORY_MARGIN_BARS_V2,
    bars_per_24h_v2,
    required_closed_history_bars,
)

EXPECTED_BARS_PER_24H = {
    "M1": 1440,
    "M5": 288,
    "M15": 96,
    "M30": 48,
    "H1": 24,
    "H4": 6,
    "D1": 1,
}

EXPECTED_REQUIRED_HISTORY = {
    "M1": 1441,
    "M5": 289,
    "M15": 140,
    "M30": 140,
    "H1": 140,
    "H4": 140,
    "D1": 140,
}


def test_floor_and_margin_constants():
    assert ANALYSIS_HISTORY_FLOOR_BARS_V2 == 140
    assert HISTORY_MARGIN_BARS_V2 == 5


@pytest.mark.parametrize("timeframe,expected", list(EXPECTED_BARS_PER_24H.items()))
def test_bars_per_24h(timeframe, expected):
    assert bars_per_24h_v2(timeframe) == expected


@pytest.mark.parametrize("timeframe,expected", list(EXPECTED_REQUIRED_HISTORY.items()))
def test_required_closed_history_bars_exact_targets(timeframe, expected):
    assert required_closed_history_bars(timeframe) == expected
