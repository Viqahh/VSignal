"""Mandatory A8C acceptance gate: for identical underlying M15/H1/H4
market inputs, trend-baseline-v0.2 (features-v0.2 path) must produce
exactly the same signal as trend-baseline-v0.1 (features-v0.1 path),
except feature_version/strategy_version. No approximate comparison.
"""

from __future__ import annotations

import pytest

from app.features.engine import calculate_features
from app.features.models import FEATURE_VERSION
from app.signals.engine import evaluate_signal
from app.signals.strategy import STRATEGY_VERSION
from app.trading_modes.features import FEATURE_VERSION_V2, calculate_features_v2
from app.trading_modes.signal import BASELINE_STRATEGY_VERSION_V2, evaluate_signal_v2

from ..features.conftest import make_candles as make_candles_v1
from ..features.conftest import wavy_closes


@pytest.mark.parametrize("timeframe", ["M15", "H1", "H4"])
def test_signal_v2_matches_v1_exactly_except_version(timeframe):
    candles = make_candles_v1(wavy_closes(150), timeframe=timeframe)

    v1_rows = calculate_features(candles)
    v2_rows = calculate_features_v2(candles)

    ready_v1 = [r for r in v1_rows if r.is_ready]
    assert ready_v1, "expected some ready rows to make parity meaningful"

    directional_seen = False
    for v1_row, v2_row in zip(v1_rows, v2_rows, strict=True):
        v1_decision = evaluate_signal(v1_row)
        v2_decision = evaluate_signal_v2(v2_row)

        assert v1_decision.strategy_version == STRATEGY_VERSION
        assert v2_decision.strategy_version == BASELINE_STRATEGY_VERSION_V2
        assert v1_decision.feature_version == FEATURE_VERSION
        assert v2_decision.feature_version == FEATURE_VERSION_V2

        v1_dump = v1_decision.model_dump()
        v2_dump = v2_decision.model_dump()
        del v1_dump["strategy_version"], v1_dump["feature_version"]
        del v2_dump["strategy_version"], v2_dump["feature_version"]

        assert v1_dump == v2_dump

        if v1_dump["contributions"]:
            directional_seen = True

    assert directional_seen, "expected at least one non-trivial contribution"
