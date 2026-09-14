"""AnalysisContext construction: alignment invariants, UTC enforcement, and
risk-scenario optionality/provenance."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.explanations.context import (
    ContextAlignmentError,
    RiskContextStatus,
    build_analysis_context,
)
from app.signals.models import Direction

from .conftest import (
    OPEN_TIME,
    make_candle,
    make_context,
    make_feature_row,
    make_risk_decision,
    make_signal,
)


def test_happy_path_buy_with_risk():
    context = make_context(direction=Direction.BUY, with_risk=True)
    assert context.risk.status is RiskContextStatus.AVAILABLE
    assert context.risk.reference_entry == Decimal("100.5")
    assert context.risk.entry_source == "BINANCE_SPOT_QUOTE"
    assert context.risk.entry_as_of is not None


def test_closed_candle_required():
    with pytest.raises(ContextAlignmentError, match="closed"):
        build_analysis_context(
            candle=make_candle(is_closed=False),
            features=make_feature_row(),
            signal=make_signal(),
            risk=make_risk_decision(),
            entry_source="X",
            entry_as_of=OPEN_TIME,
            market_data_as_of=OPEN_TIME,
        )


def test_symbol_mismatch_rejected():
    with pytest.raises(ContextAlignmentError, match="symbol"):
        build_analysis_context(
            candle=make_candle(symbol="ETHUSDT"),
            features=make_feature_row(),
            signal=make_signal(),
            risk=None,
            market_data_as_of=OPEN_TIME,
        )


def test_timeframe_mismatch_rejected():
    with pytest.raises(ContextAlignmentError, match="timeframe"):
        build_analysis_context(
            candle=make_candle(timeframe="H4"),
            features=make_feature_row(),
            signal=make_signal(),
            risk=None,
            market_data_as_of=OPEN_TIME,
        )


def test_analysis_time_mismatch_rejected():
    with pytest.raises(ContextAlignmentError, match="open_time"):
        build_analysis_context(
            candle=make_candle(),
            features=make_feature_row(open_time=OPEN_TIME + timedelta(hours=1)),
            signal=make_signal(),
            risk=None,
            market_data_as_of=OPEN_TIME,
        )


def test_feature_version_mismatch_rejected():
    with pytest.raises(ContextAlignmentError, match="feature_version"):
        build_analysis_context(
            candle=make_candle(),
            features=make_feature_row(),
            signal=make_signal(feature_version="features-v9.9"),
            risk=None,
            market_data_as_of=OPEN_TIME,
        )


def test_strategy_version_mismatch_rejected_between_risk_and_signal():
    with pytest.raises(ContextAlignmentError, match="strategy_version"):
        build_analysis_context(
            candle=make_candle(),
            features=make_feature_row(),
            signal=make_signal(),
            risk=make_risk_decision(strategy_version="trend-baseline-v9.9"),
            entry_source="X",
            entry_as_of=OPEN_TIME,
            market_data_as_of=OPEN_TIME,
        )


def test_risk_version_field_carried_when_available():
    context = make_context(direction=Direction.BUY, with_risk=True)
    assert context.risk.risk_version == "risk-v0.1"


def test_utc_enforced_for_candle_open_time():
    naive = OPEN_TIME.replace(tzinfo=None)
    with pytest.raises(ContextAlignmentError, match="UTC"):
        build_analysis_context(
            candle=make_candle(open_time=naive, close_time=naive + timedelta(hours=1)),
            features=make_feature_row(open_time=naive),
            signal=make_signal(analysis_open_time=naive),
            risk=None,
            market_data_as_of=OPEN_TIME,
        )


def test_utc_enforced_for_market_data_as_of():
    with pytest.raises(ContextAlignmentError, match="UTC"):
        build_analysis_context(
            candle=make_candle(),
            features=make_feature_row(),
            signal=make_signal(),
            risk=None,
            market_data_as_of=datetime(2024, 6, 1),
        )


def test_risk_unavailable_permits_explanation_context():
    context = make_context(direction=Direction.BUY, with_risk=False)
    assert context.risk.status is RiskContextStatus.UNAVAILABLE_NO_REFERENCE_ENTRY
    # Market/technical facts are still fully present.
    assert context.signal.direction is Direction.BUY
    assert context.features.rsi14 is not None


def test_no_trade_bias_yields_not_applicable_risk():
    context = make_context(direction=Direction.NO_TRADE)
    assert context.risk.status is RiskContextStatus.NOT_APPLICABLE


def test_no_trade_with_risk_decision_is_rejected():
    with pytest.raises(ContextAlignmentError, match="NO_TRADE"):
        build_analysis_context(
            candle=make_candle(),
            features=make_feature_row(),
            signal=make_signal(Direction.NO_TRADE),
            risk=make_risk_decision(),
            entry_source="X",
            entry_as_of=OPEN_TIME,
            market_data_as_of=OPEN_TIME,
        )


def test_available_risk_requires_entry_source_and_entry_as_of():
    with pytest.raises(ContextAlignmentError, match="entry_source"):
        build_analysis_context(
            candle=make_candle(),
            features=make_feature_row(),
            signal=make_signal(),
            risk=make_risk_decision(),
            entry_source=None,
            entry_as_of=None,
            market_data_as_of=OPEN_TIME,
        )


def test_risk_missing_entry_falls_back_to_unavailable():
    context = build_analysis_context(
        candle=make_candle(),
        features=make_feature_row(),
        signal=make_signal(),
        risk=make_risk_decision(
            entry=None, direction=Direction.NO_TRADE, candidate_direction=Direction.BUY
        ),
        market_data_as_of=OPEN_TIME,
    )
    assert context.risk.status is RiskContextStatus.UNAVAILABLE_NO_REFERENCE_ENTRY


def test_context_is_frozen():
    context = make_context()
    with pytest.raises(Exception):  # noqa: B017 - pydantic frozen model raises its own error type
        context.candle = make_candle(symbol="ETHUSDT")


# --------------------------------------------------------------------------- #
# Finding A — _require_utc must reject non-UTC offsets, not just tz-awareness.
# --------------------------------------------------------------------------- #


def test_non_utc_aware_offset_rejected_for_candle_open_time():
    plus_seven = OPEN_TIME.replace(tzinfo=timezone(timedelta(hours=7)))
    with pytest.raises(ContextAlignmentError, match="UTC"):
        build_analysis_context(
            candle=make_candle(open_time=plus_seven, close_time=plus_seven + timedelta(hours=1)),
            features=make_feature_row(open_time=plus_seven),
            signal=make_signal(analysis_open_time=plus_seven),
            risk=None,
            market_data_as_of=OPEN_TIME,
        )


def test_non_utc_aware_offset_rejected_for_market_data_as_of():
    plus_eight = OPEN_TIME.replace(tzinfo=timezone(timedelta(hours=8)))
    with pytest.raises(ContextAlignmentError, match="UTC"):
        build_analysis_context(
            candle=make_candle(),
            features=make_feature_row(),
            signal=make_signal(),
            risk=None,
            market_data_as_of=plus_eight,
        )


def test_non_utc_aware_offset_rejected_for_entry_as_of():
    plus_seven = OPEN_TIME.replace(tzinfo=timezone(timedelta(hours=7)))
    with pytest.raises(ContextAlignmentError, match="UTC"):
        build_analysis_context(
            candle=make_candle(),
            features=make_feature_row(),
            signal=make_signal(),
            risk=make_risk_decision(),
            entry_source="X",
            entry_as_of=plus_seven,
            market_data_as_of=OPEN_TIME,
        )


def test_utc_enforced_for_candle_close_time_and_fetched_at():
    naive_close = OPEN_TIME.replace(tzinfo=None) + timedelta(hours=1)
    with pytest.raises(ContextAlignmentError, match="UTC"):
        build_analysis_context(
            candle=make_candle(close_time=naive_close),
            features=make_feature_row(),
            signal=make_signal(),
            risk=None,
            market_data_as_of=OPEN_TIME,
        )


# --------------------------------------------------------------------------- #
# Finding B — risk alignment: candidate_direction, risk_version, and identity
# checked even when entry is None.
# --------------------------------------------------------------------------- #


def test_risk_candidate_direction_mismatch_rejected():
    with pytest.raises(ContextAlignmentError, match="candidate_direction"):
        build_analysis_context(
            candle=make_candle(),
            features=make_feature_row(),
            signal=make_signal(Direction.BUY),
            risk=make_risk_decision(candidate_direction=Direction.SELL),
            entry_source="X",
            entry_as_of=OPEN_TIME,
            market_data_as_of=OPEN_TIME,
        )


def test_risk_version_mismatch_rejected():
    with pytest.raises(ContextAlignmentError, match="risk_version"):
        build_analysis_context(
            candle=make_candle(),
            features=make_feature_row(),
            signal=make_signal(),
            risk=make_risk_decision(risk_version="risk-v9.9"),
            entry_source="X",
            entry_as_of=OPEN_TIME,
            market_data_as_of=OPEN_TIME,
        )


def test_entry_none_risk_still_identity_checked():
    """A risk object with entry=None must not silently skip alignment
    validation — a symbol mismatch must still be caught."""
    with pytest.raises(ContextAlignmentError, match="symbol"):
        build_analysis_context(
            candle=make_candle(symbol="BTCUSDT"),
            features=make_feature_row(symbol="BTCUSDT"),
            signal=make_signal(symbol="BTCUSDT"),
            risk=make_risk_decision(symbol="ETHUSDT", entry=None),
            market_data_as_of=OPEN_TIME,
        )


def test_entry_none_risk_candidate_direction_still_checked():
    with pytest.raises(ContextAlignmentError, match="candidate_direction"):
        build_analysis_context(
            candle=make_candle(),
            features=make_feature_row(),
            signal=make_signal(Direction.BUY),
            risk=make_risk_decision(candidate_direction=Direction.SELL, entry=None),
            market_data_as_of=OPEN_TIME,
        )


def test_legitimate_candidate_buy_reduced_to_no_trade_is_unavailable_not_error():
    """risk.direction may legitimately be NO_TRADE (risk-v0.1 rejected a
    directional candidate) while candidate_direction still agrees with the
    Technical Bias — this is a valid UNAVAILABLE_NO_REFERENCE_ENTRY scenario,
    not an alignment error."""
    context = build_analysis_context(
        candle=make_candle(),
        features=make_feature_row(),
        signal=make_signal(Direction.BUY),
        risk=make_risk_decision(
            candidate_direction=Direction.BUY, direction=Direction.NO_TRADE, entry=None
        ),
        market_data_as_of=OPEN_TIME,
    )
    assert context.risk.status is RiskContextStatus.UNAVAILABLE_NO_REFERENCE_ENTRY
