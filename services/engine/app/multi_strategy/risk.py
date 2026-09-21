"""``risk-v0.3``: the A9C risk evaluator over a concrete `StrategyDecision`
(any technical family, or a directional `NEWS` decision).

Ports the exact deterministic trade-level geometry of the accepted
``risk-v0.2`` (``app.trading_modes.risk.evaluate_risk_v2``) unmodified --
reusing the accepted immutable ``app.risk.config.RISK_V0_1`` configuration
and the accepted ``app.trading_modes.risk.STYLE_HORIZON_SECONDS`` mapping
verbatim, no risk-geometry multiplier or R-multiple retuned. The one
intentional contract change is concrete strategy identity: `RiskDecisionV3`
carries `strategy_family`/`strategy_version` (any A9 `StrategyFamily`,
including `NEWS`) instead of ``risk-v0.2``'s single trend-baseline-only
`strategy_version` field.

Does not call ``evaluate_risk_v2()`` -- that evaluator is frozen to
``trend-baseline-v0.2`` and must remain untouched. Geometry is ported here
independently, not imported as a private helper shortcut.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from math import isfinite

from pydantic import BaseModel

from app.features.models import FeatureRow
from app.market_data.errors import MarketDataError
from app.market_data.models import Candle
from app.market_data.symbols import validate_symbol
from app.risk.config import RISK_V0_1, RiskConfig
from app.risk.models import ATR_TOO_SMALL, SIGNAL_NOT_DIRECTIONAL, STOP_TOO_WIDE, Target
from app.signals.models import Direction
from app.trading_modes.domain import TradingStyle, validate_timeframe_v2
from app.trading_modes.features import FEATURE_VERSION_V2
from app.trading_modes.risk import STYLE_HORIZON_SECONDS

from .domain import STRATEGY_VERSIONS, StrategyFamily
from .errors import MultiStrategyError, MultiStrategyInputError
from .models import StrategyDecision

__all__ = ["RISK_VERSION_V3", "RiskDecisionV3", "RiskCalculationError", "evaluate_risk_v3"]

RISK_VERSION_V3 = "risk-v0.3"


class RiskCalculationError(MultiStrategyError):
    """An internal invariant broke after calculation. Mirrors
    ``app.risk.errors.RiskCalculationError``'s role for A9C."""


class RiskDecisionV3(BaseModel):
    """The A9C risk-decision model: identical shared risk semantics to the
    accepted ``RiskDecisionV2``, with ``strategy_family``/``strategy_version``
    replacing the single-strategy ``strategy_version``-only identity. Never
    carries a legacy ``style``/``horizon_bars`` field."""

    model_config = {"frozen": True}

    risk_version: str
    strategy_family: StrategyFamily
    strategy_version: str
    feature_version: str

    symbol: str
    timeframe: str
    analysis_open_time: datetime

    trading_style: TradingStyle

    candidate_direction: Direction
    direction: Direction

    analysis_price: Decimal
    entry: Decimal | None

    atr14: Decimal | None
    structure_reference: Decimal | None
    structure_stop: Decimal | None
    minimum_stop: Decimal | None
    risk_distance: Decimal | None
    max_allowed_risk_distance: Decimal | None
    stop: Decimal | None

    targets: tuple[Target, ...]

    holding_horizon_seconds: int | None
    expires_at: datetime | None

    signal_strength: int | None
    confidence: None = None

    risk_reasons: tuple[str, ...]


def evaluate_risk_v3(
    strategy_decision: StrategyDecision,
    features: FeatureRow,
    analysis_candle: Candle,
    entry_price: Decimal,
    trading_style: TradingStyle,
) -> RiskDecisionV3:
    config = RISK_V0_1
    _validate_alignment(strategy_decision, features, analysis_candle)

    base = dict(
        risk_version=RISK_VERSION_V3,
        strategy_family=strategy_decision.strategy_family,
        strategy_version=strategy_decision.strategy_version,
        feature_version=strategy_decision.feature_version,
        symbol=strategy_decision.symbol,
        timeframe=strategy_decision.timeframe,
        analysis_open_time=strategy_decision.analysis_open_time,
        trading_style=trading_style,
        candidate_direction=strategy_decision.direction,
        analysis_price=analysis_candle.close,
        signal_strength=strategy_decision.signal_strength,
        confidence=None,
    )

    if strategy_decision.direction is Direction.NO_TRADE:
        return _no_trade(base, reason=SIGNAL_NOT_DIRECTIONAL)

    if not features.is_ready:
        raise MultiStrategyInputError("directional decision aligned to a non-ready FeatureRow")
    _validate_entry_price(entry_price)

    atr = _atr_decimal(features)
    if atr < 0:
        raise MultiStrategyInputError(f"ready FeatureRow has negative atr14: {atr}")
    if atr == 0:
        return _no_trade(base, reason=ATR_TOO_SMALL, entry=entry_price, atr14=atr)

    plan = _trade_geometry(strategy_decision.direction, entry_price, atr, features, config)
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
        raise RiskCalculationError(f"R {r} != computed risk_distance {plan['risk_distance']}")
    if r > max_allowed:
        raise RiskCalculationError(f"accepted R {r} exceeds max allowed {max_allowed}")

    targets = _targets(strategy_decision.direction, entry_price, r, config)
    _check_invariants(strategy_decision.direction, entry_price, plan["stop"], targets, r)

    holding_horizon_seconds, expires_at = _expiry(trading_style, analysis_candle.close_time)

    return RiskDecisionV3(
        **base,
        direction=strategy_decision.direction,
        entry=entry_price,
        atr14=atr,
        structure_reference=plan["structure_reference"],
        structure_stop=plan["structure_stop"],
        minimum_stop=plan["minimum_stop"],
        risk_distance=plan["risk_distance"],
        max_allowed_risk_distance=max_allowed,
        stop=plan["stop"],
        targets=targets,
        holding_horizon_seconds=holding_horizon_seconds,
        expires_at=expires_at,
        risk_reasons=(),
    )


# --------------------------------------------------------------------------- #
# Alignment / input validation
# --------------------------------------------------------------------------- #


def _validate_alignment(
    strategy_decision: StrategyDecision, features: FeatureRow, candle: Candle
) -> None:
    expected_version = STRATEGY_VERSIONS[strategy_decision.strategy_family]
    if strategy_decision.strategy_version != expected_version:
        raise MultiStrategyInputError(
            f"unsupported strategy_version {strategy_decision.strategy_version!r} "
            f"for {strategy_decision.strategy_family}"
        )
    if strategy_decision.feature_version != FEATURE_VERSION_V2:
        raise MultiStrategyInputError(
            f"unsupported feature_version {strategy_decision.feature_version!r}"
        )
    if features.feature_version != FEATURE_VERSION_V2:
        raise MultiStrategyInputError(
            f"FeatureRow feature_version {features.feature_version!r} unsupported"
        )

    try:
        canonical_symbol = validate_symbol(strategy_decision.symbol)
        canonical_timeframe = validate_timeframe_v2(strategy_decision.timeframe)
    except MarketDataError as exc:
        raise MultiStrategyInputError(str(exc)) from exc
    if (
        strategy_decision.symbol != canonical_symbol
        or strategy_decision.timeframe != canonical_timeframe
    ):
        raise MultiStrategyInputError(
            "risk input must use canonical values "
            f"(got symbol={strategy_decision.symbol!r}, timeframe={strategy_decision.timeframe!r})"
        )

    if not (strategy_decision.symbol == features.symbol == candle.symbol):
        raise MultiStrategyInputError(
            f"symbol mismatch: decision={strategy_decision.symbol}, "
            f"features={features.symbol}, candle={candle.symbol}"
        )
    if not (strategy_decision.timeframe == features.timeframe == candle.timeframe):
        raise MultiStrategyInputError(
            f"timeframe mismatch: decision={strategy_decision.timeframe}, "
            f"features={features.timeframe}, candle={candle.timeframe}"
        )

    _require_canonical_utc(candle.open_time, "analysis_candle.open_time")
    _require_canonical_utc(candle.close_time, "analysis_candle.close_time")
    _require_canonical_utc(
        strategy_decision.analysis_open_time, "strategy_decision.analysis_open_time"
    )
    _require_canonical_utc(features.open_time, "features.open_time")

    if not (strategy_decision.analysis_open_time == features.open_time == candle.open_time):
        raise MultiStrategyInputError("analysis_open_time / open_time mismatch across inputs")
    if not candle.is_closed:
        raise MultiStrategyInputError("analysis candle is not closed")


def _require_canonical_utc(value: datetime, label: str) -> None:
    offset = value.utcoffset()
    if value.tzinfo is None or offset is None or offset != timedelta(0):
        raise MultiStrategyInputError(
            f"{label} must be a timezone-aware UTC datetime, got {value!r}"
        )


def _validate_entry_price(entry_price: object) -> None:
    if not isinstance(entry_price, Decimal):
        raise MultiStrategyInputError(
            f"entry_price must be a Decimal, got {type(entry_price).__name__}"
        )
    if not entry_price.is_finite():
        raise MultiStrategyInputError(f"entry_price is not finite: {entry_price!r}")
    if entry_price <= 0:
        raise MultiStrategyInputError(f"entry_price must be strictly > 0, got {entry_price}")


def _atr_decimal(features: FeatureRow) -> Decimal:
    value = features.atr14
    if value is None or not isfinite(value):
        raise MultiStrategyInputError(f"ready FeatureRow has invalid atr14: {value!r}")
    return Decimal(str(value))


def _required_feature_decimal(features: FeatureRow, name: str) -> Decimal:
    value = getattr(features, name)
    if value is None or not isfinite(value):
        raise MultiStrategyInputError(f"ready FeatureRow has invalid {name}: {value!r}")
    return Decimal(str(value))


# --------------------------------------------------------------------------- #
# Trade geometry (symmetric BUY / SELL) -- identical to risk-v0.2/risk-v0.1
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
    else:  # SELL -- mirror of BUY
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


def _expiry(trading_style: TradingStyle, close_time: datetime) -> tuple[int, datetime]:
    holding_horizon_seconds = STYLE_HORIZON_SECONDS[trading_style]
    return holding_horizon_seconds, close_time + timedelta(seconds=holding_horizon_seconds)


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
            raise RiskCalculationError(f"target {target.level} distance != {target.rr}R")


# --------------------------------------------------------------------------- #
# NO_TRADE result helper
# --------------------------------------------------------------------------- #


def _no_trade(base: dict, *, reason: str, **computed) -> RiskDecisionV3:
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
        holding_horizon_seconds=None,
        expires_at=None,
        risk_reasons=(reason,),
    )
    fields.update(computed)
    return RiskDecisionV3(**base, **fields)
