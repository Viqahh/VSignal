"""``risk-v0.2``: the style-independent-from-timeframe v2 risk evaluator.

``evaluate_risk_v2(signal, features, analysis_candle, entry_price,
trading_style) -> RiskDecisionV2`` ports the exact deterministic trade-level
geometry of the accepted ``risk-v0.1`` (``app.risk.engine.evaluate_risk``)
onto the v2 domain, reusing the accepted immutable
``app.risk.config.RISK_V0_1`` configuration unmodified — no risk-geometry
multiplier or R-multiple is retuned. The one intentional contract change is
identity: ``TradingStyle`` is an explicit, authoritative caller input here,
never derived from ``timeframe`` (unlike v0.1's frozen
``TIMEFRAME_STYLE``/``TIMEFRAME_HORIZON_BARS`` mappings, which remain
untouched and used only by the still-accepted v0.1 pathway).

Does not call ``app.risk.evaluate_risk()`` — that evaluator is frozen to
``trend-baseline-v0.1``/``features-v0.1`` and must remain untouched.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta
from decimal import Decimal
from math import isfinite
from types import MappingProxyType

from pydantic import BaseModel

from app.features.models import FeatureRow
from app.market_data.errors import MarketDataError
from app.market_data.models import Candle
from app.market_data.symbols import validate_symbol
from app.risk.config import RISK_V0_1, RiskConfig
from app.risk.errors import RiskCalculationError, RiskInputError
from app.risk.models import ATR_TOO_SMALL, SIGNAL_NOT_DIRECTIONAL, STOP_TOO_WIDE, Target
from app.signals.models import Direction, SignalDecision

from .domain import TradingStyle, validate_timeframe_v2
from .features import FEATURE_VERSION_V2
from .signal import BASELINE_STRATEGY_VERSION_V2

RISK_VERSION_V2 = "risk-v0.2"

#: Frozen VSignal v0.2 operational holding horizons (product policy, not a
#: universal trading-industry definition). The first three preserve the
#: exact effective durations of risk-v0.1's accepted canonical mappings
#: (M15+SCALPING=3h, H1+DAY_TRADE=12h, H4+SWING=5d); POSITION has no v0.1
#: predecessor. Exposed as a read-only MappingProxyType with no reachable
#: backing dict, mirroring the accepted risk-v0.1
#: `TIMEFRAME_STYLE`/`TIMEFRAME_HORIZON_BARS` precedent
#: (`app.risk.config`) — a caller cannot mutate this production policy at
#: runtime.
STYLE_HORIZON_SECONDS: Mapping[TradingStyle, int] = MappingProxyType({
    TradingStyle.SCALPING: 10_800,
    TradingStyle.DAY_TRADE: 43_200,
    TradingStyle.SWING: 432_000,
    TradingStyle.POSITION: 2_592_000,
})


class RiskDecisionV2(BaseModel):
    """The v2 risk-decision model: identical shared risk semantics to the
    accepted v0.1 ``RiskDecision``, with ``trading_style`` replacing the
    legacy ``style`` identity and ``holding_horizon_seconds``/``expires_at``
    replacing ``horizon_bars``/``expires_at``. Never carries a legacy
    ``style`` or ``horizon_bars`` field."""

    model_config = {"frozen": True}

    risk_version: str
    strategy_version: str
    feature_version: str

    symbol: str
    timeframe: str
    analysis_open_time: datetime

    #: The explicit, authoritative selected style — never derived from
    #: `timeframe`. Always present, even for a NO_TRADE/rejected plan.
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

    #: `None` for every NO_TRADE / non-actionable plan.
    holding_horizon_seconds: int | None
    expires_at: datetime | None

    signal_strength: int | None
    confidence: None = None

    risk_reasons: tuple[str, ...]


def evaluate_risk_v2(
    signal: SignalDecision,
    features: FeatureRow,
    analysis_candle: Candle,
    entry_price: Decimal,
    trading_style: TradingStyle,
) -> RiskDecisionV2:
    config = RISK_V0_1
    _validate_alignment(signal, features, analysis_candle)

    base = dict(
        risk_version=RISK_VERSION_V2,
        strategy_version=signal.strategy_version,
        feature_version=signal.feature_version,
        symbol=signal.symbol,
        timeframe=signal.timeframe,
        analysis_open_time=signal.analysis_open_time,
        trading_style=trading_style,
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

    holding_horizon_seconds, expires_at = _expiry(trading_style, analysis_candle.close_time)

    return RiskDecisionV2(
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
        holding_horizon_seconds=holding_horizon_seconds,
        expires_at=expires_at,
        risk_reasons=(),
    )


# --------------------------------------------------------------------------- #
# Alignment / input validation
# --------------------------------------------------------------------------- #

def _validate_alignment(
    signal: SignalDecision, features: FeatureRow, candle: Candle
) -> None:
    if signal.strategy_version != BASELINE_STRATEGY_VERSION_V2:
        raise RiskInputError(
            f"unsupported strategy_version {signal.strategy_version!r}"
        )
    if signal.feature_version != FEATURE_VERSION_V2:
        raise RiskInputError(f"unsupported feature_version {signal.feature_version!r}")
    if features.feature_version != FEATURE_VERSION_V2:
        raise RiskInputError(
            f"FeatureRow feature_version {features.feature_version!r} unsupported"
        )

    try:
        canonical_symbol = validate_symbol(signal.symbol)
        canonical_timeframe = validate_timeframe_v2(signal.timeframe)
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
# Trade geometry (symmetric BUY / SELL) — identical to risk-v0.1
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


def _expiry(trading_style: TradingStyle, close_time: datetime) -> tuple[int, datetime]:
    """v2 time-barrier metadata for an accepted plan: ``expires_at =
    analysis_candle.close_time + holding_horizon_seconds``, where
    ``holding_horizon_seconds`` is the selected TradingStyle's frozen
    absolute duration — never derived from `timeframe` or a compatibility
    matrix."""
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
            raise RiskCalculationError(
                f"target {target.level} distance != {target.rr}R"
            )


# --------------------------------------------------------------------------- #
# NO_TRADE result helper
# --------------------------------------------------------------------------- #

def _no_trade(base: dict, *, reason: str, **computed) -> RiskDecisionV2:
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
    return RiskDecisionV2(**base, **fields)
