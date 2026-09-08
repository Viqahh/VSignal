"""Deterministic risk / trade-level evaluator.

``evaluate_risk(signal, features, analysis_candle, entry_price) -> RiskDecision``

Pure: no network, no database, no wall clock, no randomness. All trade-level
arithmetic is ``Decimal``. Formulas are frozen by ``docs/RISK_SPEC.md``
(``risk-v0.1``); the config is not a parameter of this function.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from math import isfinite

from app.features.models import FeatureRow
from app.market_data.errors import MarketDataError
from app.market_data.models import Candle
from app.market_data.symbols import TIMEFRAME_SECONDS, validate_symbol, validate_timeframe
from app.signals.models import Direction, SignalDecision

from .config import (
    EXPECTED_FEATURE_VERSION,
    EXPECTED_STRATEGY_VERSION,
    RISK_V0_1,
    RISK_VERSION,
    TIMEFRAME_HORIZON_BARS,
    TIMEFRAME_STYLE,
    RiskConfig,
)
from .errors import RiskCalculationError, RiskInputError
from .models import (
    ATR_TOO_SMALL,
    SIGNAL_NOT_DIRECTIONAL,
    STOP_TOO_WIDE,
    RiskDecision,
    Target,
)


def evaluate_risk(
    signal: SignalDecision,
    features: FeatureRow,
    analysis_candle: Candle,
    entry_price: Decimal,
) -> RiskDecision:
    config = RISK_V0_1
    _validate_alignment(signal, features, analysis_candle)

    base = dict(
        risk_version=RISK_VERSION,
        strategy_version=signal.strategy_version,
        feature_version=signal.feature_version,
        symbol=signal.symbol,
        timeframe=signal.timeframe,
        analysis_open_time=signal.analysis_open_time,
        style=TIMEFRAME_STYLE[signal.timeframe],  # canonical timeframe -> style
        candidate_direction=signal.direction,
        analysis_price=analysis_candle.close,
        signal_strength=signal.signal_strength,
        confidence=None,
    )

    if signal.direction is Direction.NO_TRADE:
        return _no_trade(base, reason=SIGNAL_NOT_DIRECTIONAL)

    if not features.is_ready:
        raise RiskInputError("directional signal aligned to a non-ready FeatureRow")
    _validate_entry_price(entry_price)

    atr = _atr_decimal(features)
    if atr < 0:
        raise RiskInputError(f"ready FeatureRow has negative atr14: {atr}")
    if atr == 0:
        return _no_trade(base, reason=ATR_TOO_SMALL, entry=entry_price, atr14=atr)

    plan = _trade_geometry(signal.direction, entry_price, atr, features, config)
    max_allowed = config.max_stop_atr * atr

    if plan["risk_distance"] > max_allowed:
        return _no_trade(
            base,
            reason=STOP_TOO_WIDE,
            entry=entry_price,
            atr14=atr,
            structure_reference=plan["structure_reference"],
            structure_stop=plan["structure_stop"],
            minimum_stop=plan["minimum_stop"],
            risk_distance=plan["risk_distance"],
            max_allowed_risk_distance=max_allowed,
            stop=plan["stop"],
        )

    r = abs(entry_price - plan["stop"])
    if r <= 0:
        raise RiskCalculationError(f"risk distance R must be > 0, got {r}")
    if r != plan["risk_distance"]:
        raise RiskCalculationError(
            f"R {r} != computed risk_distance {plan['risk_distance']}"
        )
    if r > max_allowed:
        raise RiskCalculationError(f"accepted R {r} exceeds max allowed {max_allowed}")

    targets = _targets(signal.direction, entry_price, r, config)
    _check_invariants(signal.direction, entry_price, plan["stop"], targets, r)

    horizon_bars, expires_at = _expiry(signal.timeframe, analysis_candle.close_time)

    return RiskDecision(
        **base,
        direction=signal.direction,
        entry=entry_price,
        atr14=atr,
        structure_reference=plan["structure_reference"],
        structure_stop=plan["structure_stop"],
        minimum_stop=plan["minimum_stop"],
        risk_distance=plan["risk_distance"],
        max_allowed_risk_distance=max_allowed,
        stop=plan["stop"],
        targets=targets,
        horizon_bars=horizon_bars,
        expires_at=expires_at,
        risk_reasons=(),
    )


# --------------------------------------------------------------------------- #
# Alignment / input validation
# --------------------------------------------------------------------------- #

def _validate_alignment(
    signal: SignalDecision, features: FeatureRow, candle: Candle
) -> None:
    if signal.strategy_version != EXPECTED_STRATEGY_VERSION:
        raise RiskInputError(
            f"unsupported strategy_version {signal.strategy_version!r}"
        )
    if signal.feature_version != EXPECTED_FEATURE_VERSION:
        raise RiskInputError(f"unsupported feature_version {signal.feature_version!r}")
    if features.feature_version != EXPECTED_FEATURE_VERSION:
        raise RiskInputError(
            f"FeatureRow feature_version {features.feature_version!r} unsupported"
        )

    try:
        canonical_symbol = validate_symbol(signal.symbol)
        canonical_timeframe = validate_timeframe(signal.timeframe)
    except MarketDataError as exc:  # UnsupportedSymbol / UnsupportedTimeframe
        raise RiskInputError(str(exc)) from exc
    if signal.symbol != canonical_symbol or signal.timeframe != canonical_timeframe:
        raise RiskInputError(
            "risk input must use canonical values "
            f"(got symbol={signal.symbol!r}, timeframe={signal.timeframe!r})"
        )

    if not (signal.symbol == features.symbol == candle.symbol):
        raise RiskInputError(
            f"symbol mismatch: signal={signal.symbol}, features={features.symbol}, "
            f"candle={candle.symbol}"
        )
    if not (signal.timeframe == features.timeframe == candle.timeframe):
        raise RiskInputError(
            f"timeframe mismatch: signal={signal.timeframe}, features={features.timeframe}, "
            f"candle={candle.timeframe}"
        )

    # Timestamps that feed the expiry contract must be canonical timezone-aware
    # UTC. Phase 2 parsing already produces these, but a hand-built Candle /
    # SignalDecision / FeatureRow could carry a naive or offset datetime.
    _require_canonical_utc(candle.open_time, "analysis_candle.open_time")
    _require_canonical_utc(candle.close_time, "analysis_candle.close_time")
    _require_canonical_utc(signal.analysis_open_time, "signal.analysis_open_time")
    _require_canonical_utc(features.open_time, "features.open_time")

    if not (signal.analysis_open_time == features.open_time == candle.open_time):
        raise RiskInputError("analysis_open_time / open_time mismatch across inputs")
    if not candle.is_closed:
        raise RiskInputError("analysis candle is not closed")


def _require_canonical_utc(value: datetime, label: str) -> None:
    offset = value.utcoffset()
    if value.tzinfo is None or offset is None or offset != timedelta(0):
        raise RiskInputError(
            f"{label} must be a timezone-aware UTC datetime, got {value!r}"
        )


def _validate_entry_price(entry_price: object) -> None:
    if not isinstance(entry_price, Decimal):
        raise RiskInputError(
            f"entry_price must be a Decimal, got {type(entry_price).__name__}"
        )
    if not entry_price.is_finite():
        raise RiskInputError(f"entry_price is not finite: {entry_price!r}")
    if entry_price <= 0:
        raise RiskInputError(f"entry_price must be strictly > 0, got {entry_price}")


def _atr_decimal(features: FeatureRow) -> Decimal:
    value = features.atr14
    if value is None or not isfinite(value):
        raise RiskInputError(f"ready FeatureRow has invalid atr14: {value!r}")
    return Decimal(str(value))


def _required_feature_decimal(features: FeatureRow, name: str) -> Decimal:
    value = getattr(features, name)
    if value is None or not isfinite(value):
        raise RiskInputError(f"ready FeatureRow has invalid {name}: {value!r}")
    return Decimal(str(value))


# --------------------------------------------------------------------------- #
# Trade geometry (symmetric BUY / SELL)
# --------------------------------------------------------------------------- #

def _trade_geometry(
    direction: Direction,
    entry: Decimal,
    atr: Decimal,
    features: FeatureRow,
    config: RiskConfig,
) -> dict:
    buffer_distance = config.structure_buffer_atr * atr
    minimum_risk_distance = config.min_stop_atr * atr

    if direction is Direction.BUY:
        structure_reference = _required_feature_decimal(features, "structure_low20")
        structure_stop = structure_reference - buffer_distance
        minimum_stop = entry - minimum_risk_distance
        structure_risk_distance = entry - structure_stop
        risk_distance = max(structure_risk_distance, minimum_risk_distance)
        stop = entry - risk_distance
    else:  # SELL — mirror of BUY
        structure_reference = _required_feature_decimal(features, "structure_high20")
        structure_stop = structure_reference + buffer_distance
        minimum_stop = entry + minimum_risk_distance
        structure_risk_distance = structure_stop - entry
        risk_distance = max(structure_risk_distance, minimum_risk_distance)
        stop = entry + risk_distance

    return {
        "structure_reference": structure_reference,
        "structure_stop": structure_stop,
        "minimum_stop": minimum_stop,
        "risk_distance": risk_distance,
        "stop": stop,
    }


def _targets(
    direction: Direction, entry: Decimal, r: Decimal, config: RiskConfig
) -> tuple[Target, ...]:
    out: list[Target] = []
    for level, rr in ((1, config.tp1_r), (2, config.tp2_r), (3, config.tp3_r)):
        offset = r * rr
        price = entry + offset if direction is Direction.BUY else entry - offset
        out.append(Target(level=level, price=price, rr=rr))
    return tuple(out)


def _expiry(timeframe: str, close_time: datetime) -> tuple[int, datetime]:
    """Time-barrier metadata for an accepted plan (part of ``risk-v0.1``):
    ``expires_at = analysis_candle.close_time + horizon_bars * timeframe_duration``.
    No wall clock, no future-candle lookup.
    """
    horizon_bars = TIMEFRAME_HORIZON_BARS[timeframe]
    duration = timedelta(seconds=TIMEFRAME_SECONDS[timeframe] * horizon_bars)
    return horizon_bars, close_time + duration


def _check_invariants(
    direction: Direction,
    entry: Decimal,
    stop: Decimal,
    targets: tuple[Target, ...],
    r: Decimal,
) -> None:
    prices = [t.price for t in targets]
    if direction is Direction.BUY:
        ordered = stop < entry < prices[0] < prices[1] < prices[2]
    else:
        ordered = prices[2] < prices[1] < prices[0] < entry < stop
    if not ordered:
        raise RiskCalculationError(f"{direction} trade-level ordering is broken")
    for target in targets:
        if abs(target.price - entry) != r * target.rr:
            raise RiskCalculationError(
                f"target {target.level} distance != {target.rr}R"
            )


# --------------------------------------------------------------------------- #
# NO_TRADE result helper
# --------------------------------------------------------------------------- #

def _no_trade(base: dict, *, reason: str, **computed) -> RiskDecision:
    fields = dict(
        direction=Direction.NO_TRADE,
        entry=None,
        atr14=None,
        structure_reference=None,
        structure_stop=None,
        minimum_stop=None,
        risk_distance=None,
        max_allowed_risk_distance=None,
        stop=None,
        targets=(),
        horizon_bars=None,  # time-barrier metadata only for an accepted plan
        expires_at=None,
        risk_reasons=(reason,),
    )
    fields.update(computed)
    return RiskDecision(**base, **fields)
