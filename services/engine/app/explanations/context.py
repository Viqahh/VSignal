"""Server-owned ``AnalysisContext`` — the only trusted input the explanation
core ever consumes.

``build_analysis_context`` takes already-produced, already-trusted domain
objects (a closed ``Candle``, its aligned ``FeatureRow``/``SignalDecision``,
and an optional ``RiskDecision``) and validates that they describe the same
analysis before wrapping them. There is no JSON/request parser here that
turns arbitrary client-supplied data into this object — per
``docs/PRODUCT_ARCHITECTURE.md`` §3, a client-supplied copy of these fields
must never become authoritative merely because its shape matches.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from pydantic import BaseModel

from app.features.models import FeatureRow
from app.market_data.models import Candle
from app.risk.config import RISK_VERSION
from app.risk.models import RiskDecision, Target
from app.signals.models import Direction, SignalDecision

from .models import ANALYSIS_CONTEXT_VERSION, RiskContextStatus


class ContextAlignmentError(ValueError):
    """Raised when candle/features/signal/risk inputs do not describe the
    same analysis, or an AVAILABLE risk scenario lacks required provenance."""


class RiskContext(BaseModel):
    model_config = {"frozen": True}

    status: RiskContextStatus

    risk_version: str | None = None
    analysis_price: Decimal | None = None
    reference_entry: Decimal | None = None
    entry_source: str | None = None
    entry_as_of: datetime | None = None
    stop: Decimal | None = None
    targets: tuple[Target, ...] = ()
    risk_distance: Decimal | None = None
    horizon_bars: int | None = None
    expires_at: datetime | None = None


class AnalysisContext(BaseModel):
    model_config = {"frozen": True}

    context_version: str
    candle: Candle
    features: FeatureRow
    signal: SignalDecision
    risk: RiskContext
    market_data_as_of: datetime


def _require_utc(value: datetime, name: str) -> None:
    """Reject anything that is not exactly UTC — a naive datetime (whose
    ``utcoffset()`` is ``None``) or a timezone-aware datetime at a non-zero
    offset (e.g. ``+07:00``) are both rejected. Only an offset of exactly
    ``timedelta(0)`` passes."""
    if value.utcoffset() != timedelta(0):
        raise ContextAlignmentError(f"{name} must be a timezone-aware UTC (+00:00) datetime")


def build_analysis_context(
    *,
    candle: Candle,
    features: FeatureRow,
    signal: SignalDecision,
    risk: RiskDecision | None = None,
    entry_source: str | None = None,
    entry_as_of: datetime | None = None,
    market_data_as_of: datetime,
) -> AnalysisContext:
    _require_utc(candle.open_time, "candle.open_time")
    _require_utc(candle.close_time, "candle.close_time")
    _require_utc(candle.fetched_at, "candle.fetched_at")
    _require_utc(features.open_time, "features.open_time")
    _require_utc(signal.analysis_open_time, "signal.analysis_open_time")
    _require_utc(market_data_as_of, "market_data_as_of")

    if not candle.is_closed:
        raise ContextAlignmentError("candle must be closed")

    if features.symbol != candle.symbol or signal.symbol != candle.symbol:
        raise ContextAlignmentError("symbol mismatch across candle/features/signal")
    if features.timeframe != candle.timeframe or signal.timeframe != candle.timeframe:
        raise ContextAlignmentError("timeframe mismatch across candle/features/signal")
    if features.open_time != candle.open_time or signal.analysis_open_time != candle.open_time:
        raise ContextAlignmentError("analysis open_time mismatch across candle/features/signal")
    if signal.feature_version != features.feature_version:
        raise ContextAlignmentError("feature_version mismatch between features and signal")

    risk_context = _build_risk_context(
        candle=candle,
        features=features,
        signal=signal,
        risk=risk,
        entry_source=entry_source,
        entry_as_of=entry_as_of,
    )

    return AnalysisContext(
        context_version=ANALYSIS_CONTEXT_VERSION,
        candle=candle,
        features=features,
        signal=signal,
        risk=risk_context,
        market_data_as_of=market_data_as_of,
    )


def _build_risk_context(
    *,
    candle: Candle,
    features: FeatureRow,
    signal: SignalDecision,
    risk: RiskDecision | None,
    entry_source: str | None,
    entry_as_of: datetime | None,
) -> RiskContext:
    if signal.direction is Direction.NO_TRADE:
        if risk is not None:
            raise ContextAlignmentError(
                "risk scenario is not applicable for a NO_TRADE Technical Bias"
            )
        return RiskContext(status=RiskContextStatus.NOT_APPLICABLE)

    if risk is None:
        return RiskContext(status=RiskContextStatus.UNAVAILABLE_NO_REFERENCE_ENTRY)

    # Identity/version/candidate-direction alignment is validated for every
    # supplied RiskDecision — including one whose entry is None (a
    # legitimate risk-filter rejection down to NO_TRADE) — never skipped
    # merely because there is no reference entry to promote to AVAILABLE.
    _validate_risk_alignment(candle=candle, features=features, signal=signal, risk=risk)

    if risk.entry is None:
        return RiskContext(status=RiskContextStatus.UNAVAILABLE_NO_REFERENCE_ENTRY)

    if entry_source is None or entry_as_of is None:
        raise ContextAlignmentError(
            "an AVAILABLE risk scenario requires explicit entry_source and entry_as_of provenance"
        )
    _require_utc(entry_as_of, "entry_as_of")
    if risk.expires_at is not None:
        _require_utc(risk.expires_at, "risk.expires_at")

    return RiskContext(
        status=RiskContextStatus.AVAILABLE,
        risk_version=risk.risk_version,
        analysis_price=risk.analysis_price,
        reference_entry=risk.entry,
        entry_source=entry_source,
        entry_as_of=entry_as_of,
        stop=risk.stop,
        targets=risk.targets,
        risk_distance=risk.risk_distance,
        horizon_bars=risk.horizon_bars,
        expires_at=risk.expires_at,
    )


def _validate_risk_alignment(
    *, candle: Candle, features: FeatureRow, signal: SignalDecision, risk: RiskDecision
) -> None:
    if risk.symbol != candle.symbol or risk.timeframe != candle.timeframe:
        raise ContextAlignmentError("symbol/timeframe mismatch between risk and candle")
    _require_utc(risk.analysis_open_time, "risk.analysis_open_time")
    if risk.analysis_open_time != candle.open_time:
        raise ContextAlignmentError("analysis open_time mismatch between risk and candle")
    if risk.strategy_version != signal.strategy_version:
        raise ContextAlignmentError("strategy_version mismatch between risk and signal")
    if risk.feature_version != features.feature_version:
        raise ContextAlignmentError("feature_version mismatch between risk and features")
    # `candidate_direction` is the frozen Phase 4 direction copied verbatim
    # into risk-v0.1 — this is the field that must agree with the Technical
    # Bias. `risk.direction` (the *final* direction after risk filters) may
    # legitimately differ — e.g. a candidate BUY reduced to NO_TRADE by
    # risk-v0.1's own stop-too-wide/ATR-too-small rules — and is not checked
    # here.
    if risk.candidate_direction != signal.direction:
        raise ContextAlignmentError("candidate_direction mismatch between risk and signal")
    if risk.risk_version != RISK_VERSION:
        raise ContextAlignmentError(f"risk_version mismatch: expected {RISK_VERSION}")
