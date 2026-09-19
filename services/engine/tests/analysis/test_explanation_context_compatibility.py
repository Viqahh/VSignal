"""Finding 3 (external-review hardening): a narrow A1-integration
compatibility guard, entirely inside A3A, without modifying accepted A1.

A1's `build_analysis_context()` (v0.1) interprets a supplied `RiskDecision`
whose `entry is None` as "no reference entry was ever supplied"
(`RiskContextStatus.UNAVAILABLE_NO_REFERENCE_ENTRY`) — which is
semantically false whenever A3A's own `risk_scenario.status` is
`AVAILABLE` for a directional Technical Bias (a trusted `ReferenceQuote`
existed and `evaluate_risk()` actually ran). `AnalysisBuildResult.
build_analysis_context()` now detects that specific unrepresentable
combination and raises `ExplanationContextUnrepresentableRiskStateError`
instead of silently building a misleading A1 context.

**Empirical note on reachability**: under the current, accepted
`risk-v0.1` implementation, `evaluate_risk()` sets `RiskDecision.entry`
to the supplied `entry_price` for *every* originally-directional
candidate — whether the resulting plan is accepted, `ATR_TOO_SMALL`, or
`STOP_TOO_WIDE` (all three branches pass `entry=entry_price` explicitly).
`entry` is `None` only when `signal.direction` was already `NO_TRADE`
*before* risk evaluation (`SIGNAL_NOT_DIRECTIONAL`), and that case is
already routed to A1's own `NOT_APPLICABLE` path by the pre-existing
`Direction.NO_TRADE` check in `build_analysis_context()` — never through
this new guard. So the exact "directional + quote + evaluate_risk() ran +
entry=None" combination this guard defends against is **not reachable
through the normal `build_analysis_snapshot()` pipeline today**. The
guard is still implemented exactly as specified, as defense-in-depth for
the A1 integration boundary against any future `risk-v0.1` revision (or a
hand-constructed `AnalysisBuildResult`) that could produce it — case 2
below tests it directly against a synthetically modified
`AnalysisBuildResult`, since the real pipeline cannot produce this input.
"""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.analysis import ExplanationContextUnrepresentableRiskStateError, ReferenceQuote
from app.analysis.service import build_analysis_snapshot
from app.explanations.context import RiskContextStatus

from .conftest import flat_closes, make_candles, tight_uptrend_closes, wavy_closes

AS_OF = datetime(2024, 1, 1, tzinfo=UTC) + timedelta(days=3650)


def test_directional_quote_accepted_plan_context_builds_normally():
    """Case 1: directional Technical Bias + valid quote + an accepted
    risk-v0.1 plan (`entry` set, no rejection). `build_analysis_context()`
    succeeds normally."""
    candles = make_candles(tight_uptrend_closes(140))
    quote = ReferenceQuote(symbol="BTCUSDT", price=candles[-1].close, source="TEST", as_of=AS_OF)
    result = build_analysis_snapshot(candles, reference_quote=quote)

    assert result.analysis.technical_analysis.technical_bias.value == "BUY"
    assert result.risk_decision.entry is not None
    assert not result.risk_decision.risk_reasons  # a genuinely accepted plan

    ctx = result.build_analysis_context()
    assert ctx.risk.status == RiskContextStatus.AVAILABLE
    assert ctx.risk.reference_entry == result.risk_decision.entry


def test_directional_quote_stop_too_wide_still_builds_normally_since_entry_is_set():
    """A risk-v0.1 STOP_TOO_WIDE rejection still sets `entry=entry_price`
    (see module docstring) — so this does NOT hit the new guard either;
    `build_analysis_context()` builds an AVAILABLE A1 context reflecting
    the real (rejected) entry."""
    candles = make_candles(wavy_closes(140))
    far_price = candles[-1].close + Decimal("100000")
    quote = ReferenceQuote(symbol="BTCUSDT", price=far_price, source="TEST", as_of=AS_OF)
    result = build_analysis_snapshot(candles, reference_quote=quote)

    assert result.risk_decision.risk_reasons == ("STOP_TOO_WIDE",)
    assert result.risk_decision.entry is not None  # NOT None under current risk-v0.1

    ctx = result.build_analysis_context()
    assert ctx.risk.status == RiskContextStatus.AVAILABLE


def test_unrepresentable_risk_state_refuses_to_build_misleading_a1_context():
    """Case 2: directional Technical Bias + AVAILABLE risk_scenario +
    `risk_decision.entry is None`. Not reachable through the real
    pipeline (see module docstring) — constructed here by taking a real,
    successful directional+quote result and synthetically replacing its
    `risk_decision` with one whose `entry` is `None`, to directly exercise
    the compatibility guard in `build_analysis_context()`."""
    candles = make_candles(tight_uptrend_closes(140))
    quote = ReferenceQuote(symbol="BTCUSDT", price=candles[-1].close, source="TEST", as_of=AS_OF)
    result = build_analysis_snapshot(candles, reference_quote=quote)
    assert result.analysis.technical_analysis.technical_bias.value != "NO_TRADE"
    assert result.analysis.risk_scenario.status.value == "AVAILABLE"

    unrepresentable_risk_decision = result.risk_decision.model_copy(update={"entry": None})
    broken_result = dataclasses.replace(result, risk_decision=unrepresentable_risk_decision)

    # The deterministic snapshot itself is untouched and remains fully valid.
    assert broken_result.analysis == result.analysis
    assert broken_result.analysis.risk_scenario.status.value == "AVAILABLE"
    assert broken_result.analysis.market_overview == result.analysis.market_overview
    assert broken_result.analysis.technical_analysis == result.analysis.technical_analysis

    with pytest.raises(ExplanationContextUnrepresentableRiskStateError) as excinfo:
        broken_result.build_analysis_context()
    assert excinfo.value.code == "EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE"


def test_no_quote_a1_unavailable_no_reference_entry_behavior_unchanged():
    """Case 3: no `ReferenceQuote` at all — A1's existing
    `UNAVAILABLE_NO_REFERENCE_ENTRY` behavior remains valid and untouched;
    this is a genuinely absent quote, not an unrepresentable evaluated
    state, so the new guard must not fire."""
    candles = make_candles(wavy_closes(140))
    result = build_analysis_snapshot(candles)
    assert result.risk_decision is None

    ctx = result.build_analysis_context()
    assert ctx.risk.status == RiskContextStatus.UNAVAILABLE_NO_REFERENCE_ENTRY


def test_no_trade_technical_bias_a1_not_applicable_behavior_unchanged():
    """Case 4: Technical Bias `NO_TRADE` (evaluate_signal's own decision)
    — current accepted A1 `NOT_APPLICABLE` behavior remains valid; A1
    itself is not changed by this hardening."""
    candles = make_candles(flat_closes(140))
    quote = ReferenceQuote(symbol="BTCUSDT", price=Decimal("100"), source="TEST", as_of=AS_OF)
    result = build_analysis_snapshot(candles, reference_quote=quote)
    assert result.analysis.technical_analysis.technical_bias.value == "NO_TRADE"
    # A3A's own risk scenario is still AVAILABLE (evaluate_risk() ran)...
    assert result.analysis.risk_scenario.status.value == "AVAILABLE"
    # ...but A1's context correctly reports NOT_APPLICABLE for a NO_TRADE
    # Technical Bias, exactly as before this hardening (A3A already
    # forwards risk=None to A1 whenever direction is NO_TRADE).
    ctx = result.build_analysis_context()
    assert ctx.risk.status == RiskContextStatus.NOT_APPLICABLE
