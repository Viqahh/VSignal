"""A9B concrete strategy evaluators: `TREND_FOLLOWING` (a compatibility
wrapper around the accepted `trend-baseline-v0.2`), `MEAN_REVERSION`,
`BREAKOUT`, and `SYSTEMATIC_QUANT` — all deterministic, rules-based, and
frozen per A9A (`docs/A9_MULTI_STRATEGY_AUTO_ROUTER_DESIGN.md`).

`NEWS` is not evaluated here -- that is A9C scope. `AUTO` is never a
concrete evaluator -- it is a router request handled by `router.py`.

No ML, no model loading, no `services/engine/research/` import anywhere
in this module.
"""

from __future__ import annotations

from math import isfinite

from pydantic import BaseModel

from app.features.models import FeatureRow
from app.market_data.errors import MarketDataError
from app.market_data.symbols import validate_symbol
from app.signals.models import (
    FEATURES_NOT_READY,
    SCORE_BELOW_BUY_SELL_THRESHOLD,
    Contribution,
    Direction,
)
from app.trading_modes.domain import validate_timeframe_v2
from app.trading_modes.features import FEATURE_VERSION_V2
from app.trading_modes.signal import evaluate_signal_v2

from .domain import (
    BREAKOUT_VERSION,
    MEAN_REVERSION_VERSION,
    SYSTEMATIC_QUANT_VERSION,
    TREND_FOLLOWING_VERSION,
    StrategyFamily,
)
from .errors import MultiStrategyInputError, UnsupportedStrategyFamilyError
from .models import MAX_ABS_STRATEGY_SCORE, StrategyDecision

__all__ = [
    "MEAN_REVERSION_V0_1",
    "BREAKOUT_V0_1",
    "SYSTEMATIC_QUANT_V0_1",
    "TREND_TOO_STRONG_FOR_MEAN_REVERSION",
    "NO_BREAKOUT_EVENT",
    "evaluate_trend_following",
    "evaluate_mean_reversion",
    "evaluate_breakout",
    "evaluate_systematic_quant",
    "evaluate_technical_strategy",
]

#: Stable machine-readable quality-reason codes specific to A9B (mirroring
#: the accepted `app.signals.models` reason-code precedent).
TREND_TOO_STRONG_FOR_MEAN_REVERSION = "TREND_TOO_STRONG_FOR_MEAN_REVERSION"
NO_BREAKOUT_EVENT = "NO_BREAKOUT_EVENT"


# --------------------------------------------------------------------------- #
# Frozen policy configuration (A9A §12) -- no threshold is environment-
# configurable; every config is an immutable Pydantic model.
# --------------------------------------------------------------------------- #

class MeanReversionConfig(BaseModel):
    model_config = {"frozen": True}

    adx_regime_threshold: float = 20.0
    bb_low_extreme: float = 0.10
    bb_high_extreme: float = 0.90
    rsi_oversold: float = 35.0
    rsi_overbought: float = 65.0
    buy_score_threshold: int = 4
    sell_score_threshold: int = -4
    max_abs_score: int = 5


class BreakoutConfig(BaseModel):
    model_config = {"frozen": True}

    volume_confirm_threshold: float = 1.0
    adx_confirm_threshold: float = 20.0
    buy_score_threshold: int = 4
    sell_score_threshold: int = -4
    max_abs_score: int = 6


class SystematicQuantConfig(BaseModel):
    model_config = {"frozen": True}

    bb_midline: float = 0.5
    buy_score_threshold: int = 4
    sell_score_threshold: int = -4
    max_abs_score: int = 6


#: The single production configuration per family. No config registry.
MEAN_REVERSION_V0_1 = MeanReversionConfig()
BREAKOUT_V0_1 = BreakoutConfig()
SYSTEMATIC_QUANT_V0_1 = SystematicQuantConfig()

_MEAN_REVERSION_FIELDS = ("adx14", "bb_position20", "rsi14", "close_vs_ema20")
_BREAKOUT_FIELDS = ("volume_zscore20", "adx14", "plus_di14", "minus_di14")
_SYSTEMATIC_QUANT_FIELDS = (
    "return_3",
    "return_12",
    "return_24h_equivalent",
    "close_vs_ema50",
    "plus_di14",
    "minus_di14",
    "bb_position20",
)


# --------------------------------------------------------------------------- #
# Common feature-input discipline (A9A / D120 shared across every technical
# evaluator)
# --------------------------------------------------------------------------- #

def _validate_common_contract(row: FeatureRow) -> tuple[str, str]:
    if row.feature_version != FEATURE_VERSION_V2:
        raise MultiStrategyInputError(
            f"unsupported feature_version {row.feature_version!r}; "
            f"expected {FEATURE_VERSION_V2!r}"
        )
    try:
        canonical_symbol = validate_symbol(row.symbol)
        canonical_timeframe = validate_timeframe_v2(row.timeframe)
    except MarketDataError as exc:
        raise MultiStrategyInputError(str(exc)) from exc
    if row.symbol != canonical_symbol or row.timeframe != canonical_timeframe:
        raise MultiStrategyInputError(
            "strategy input must use canonical v2 values "
            f"(got symbol={row.symbol!r}, timeframe={row.timeframe!r})"
        )
    return canonical_symbol, canonical_timeframe


def _require_finite(row: FeatureRow, fields: tuple[str, ...]) -> None:
    for field in fields:
        value = getattr(row, field)
        if value is None or not isfinite(value):
            raise MultiStrategyInputError(
                f"ready FeatureRow has invalid {field}: {value!r}"
            )


def _not_ready_decision(
    row: FeatureRow,
    symbol: str,
    timeframe: str,
    strategy_family: StrategyFamily,
    strategy_version: str,
) -> StrategyDecision:
    return StrategyDecision(
        strategy_family=strategy_family,
        strategy_version=strategy_version,
        feature_version=row.feature_version,
        symbol=symbol,
        timeframe=timeframe,
        analysis_open_time=row.open_time,
        direction=Direction.NO_TRADE,
        strategy_score=None,
        max_abs_strategy_score=MAX_ABS_STRATEGY_SCORE[strategy_family],
        signal_strength=None,
        confidence=None,
        contributions=(),
        quality_reasons=(FEATURES_NOT_READY,),
    )


def _decide(
    score: int, max_abs: int, buy_threshold: int, sell_threshold: int
) -> tuple[Direction, tuple[str, ...]]:
    if score >= buy_threshold:
        return Direction.BUY, ()
    if score <= sell_threshold:
        return Direction.SELL, ()
    return Direction.NO_TRADE, (SCORE_BELOW_BUY_SELL_THRESHOLD,)


# --------------------------------------------------------------------------- #
# TREND_FOLLOWING -- compatibility wrapper around the accepted
# trend-baseline-v0.2 (app.trading_modes.signal.evaluate_signal_v2)
# --------------------------------------------------------------------------- #

def evaluate_trend_following(row: FeatureRow) -> StrategyDecision:
    """Ports the accepted `evaluate_signal_v2()` result into the A9
    `StrategyDecision` contract without re-scoring. Never duplicates or
    retunes `trend-baseline-v0.2`'s scoring."""
    decision = evaluate_signal_v2(row)
    return StrategyDecision(
        strategy_family=StrategyFamily.TREND_FOLLOWING,
        strategy_version=TREND_FOLLOWING_VERSION,
        feature_version=decision.feature_version,
        symbol=decision.symbol,
        timeframe=decision.timeframe,
        analysis_open_time=decision.analysis_open_time,
        direction=decision.direction,
        strategy_score=decision.technical_score,
        max_abs_strategy_score=MAX_ABS_STRATEGY_SCORE[StrategyFamily.TREND_FOLLOWING],
        signal_strength=decision.signal_strength,
        confidence=None,
        contributions=decision.contributions,
        quality_reasons=decision.quality_reasons,
    )


# --------------------------------------------------------------------------- #
# MEAN_REVERSION v0.1
# --------------------------------------------------------------------------- #

def evaluate_mean_reversion(row: FeatureRow) -> StrategyDecision:
    symbol, timeframe = _validate_common_contract(row)
    if not row.is_ready:
        return _not_ready_decision(
            row, symbol, timeframe, StrategyFamily.MEAN_REVERSION, MEAN_REVERSION_VERSION
        )

    _require_finite(row, _MEAN_REVERSION_FIELDS)
    config = MEAN_REVERSION_V0_1

    if row.adx14 >= config.adx_regime_threshold:
        return StrategyDecision(
            strategy_family=StrategyFamily.MEAN_REVERSION,
            strategy_version=MEAN_REVERSION_VERSION,
            feature_version=row.feature_version,
            symbol=symbol,
            timeframe=timeframe,
            analysis_open_time=row.open_time,
            direction=Direction.NO_TRADE,
            strategy_score=0,
            max_abs_strategy_score=config.max_abs_score,
            signal_strength=0,
            confidence=None,
            contributions=(),
            quality_reasons=(TREND_TOO_STRONG_FOR_MEAN_REVERSION,),
        )

    contributions: list[Contribution] = []
    if row.bb_position20 <= config.bb_low_extreme:
        contributions.append(Contribution(rule_id="BB_LOW_EXTREME", score=2))
    elif row.bb_position20 >= config.bb_high_extreme:
        contributions.append(Contribution(rule_id="BB_HIGH_EXTREME", score=-2))

    if row.rsi14 <= config.rsi_oversold:
        contributions.append(Contribution(rule_id="RSI_OVERSOLD", score=2))
    elif row.rsi14 >= config.rsi_overbought:
        contributions.append(Contribution(rule_id="RSI_OVERBOUGHT", score=-2))

    if row.close_vs_ema20 < 0:
        contributions.append(Contribution(rule_id="PRICE_BELOW_EMA20", score=1))
    elif row.close_vs_ema20 > 0:
        contributions.append(Contribution(rule_id="PRICE_ABOVE_EMA20", score=-1))

    score = sum(c.score for c in contributions)
    strength = abs(score) * 100 // config.max_abs_score
    direction, reasons = _decide(
        score, config.max_abs_score, config.buy_score_threshold, config.sell_score_threshold
    )

    return StrategyDecision(
        strategy_family=StrategyFamily.MEAN_REVERSION,
        strategy_version=MEAN_REVERSION_VERSION,
        feature_version=row.feature_version,
        symbol=symbol,
        timeframe=timeframe,
        analysis_open_time=row.open_time,
        direction=direction,
        strategy_score=score,
        max_abs_strategy_score=config.max_abs_score,
        signal_strength=strength,
        confidence=None,
        contributions=tuple(contributions),
        quality_reasons=reasons,
    )


# --------------------------------------------------------------------------- #
# BREAKOUT v0.1 -- symmetric confirmation (D118-hardened)
# --------------------------------------------------------------------------- #

def evaluate_breakout(row: FeatureRow) -> StrategyDecision:
    symbol, timeframe = _validate_common_contract(row)
    if not row.is_ready:
        return _not_ready_decision(
            row, symbol, timeframe, StrategyFamily.BREAKOUT, BREAKOUT_VERSION
        )

    _require_finite(row, _BREAKOUT_FIELDS)
    if not isinstance(row.breakout_high20, bool) or not isinstance(row.breakdown_low20, bool):
        raise MultiStrategyInputError("breakout/breakdown flags must be booleans")
    if row.breakout_high20 and row.breakdown_low20:
        raise MultiStrategyInputError(
            "FeatureRow has both breakout_high20 and breakdown_low20 true"
        )

    config = BREAKOUT_V0_1

    if not row.breakout_high20 and not row.breakdown_low20:
        return StrategyDecision(
            strategy_family=StrategyFamily.BREAKOUT,
            strategy_version=BREAKOUT_VERSION,
            feature_version=row.feature_version,
            symbol=symbol,
            timeframe=timeframe,
            analysis_open_time=row.open_time,
            direction=Direction.NO_TRADE,
            strategy_score=0,
            max_abs_strategy_score=config.max_abs_score,
            signal_strength=0,
            confidence=None,
            contributions=(),
            quality_reasons=(NO_BREAKOUT_EVENT,),
        )

    contributions: list[Contribution] = []
    if row.breakout_high20:
        contributions.append(Contribution(rule_id="BREAKOUT_HIGH20", score=3))
        if row.volume_zscore20 >= config.volume_confirm_threshold:
            contributions.append(Contribution(rule_id="VOLUME_BREAKOUT_CONFIRM", score=1))
        if row.adx14 >= config.adx_confirm_threshold:
            contributions.append(Contribution(rule_id="ADX_BREAKOUT_CONFIRM", score=1))
        if row.plus_di14 > row.minus_di14:
            contributions.append(Contribution(rule_id="DI_BREAKOUT_CONFIRM", score=1))
    else:
        contributions.append(Contribution(rule_id="BREAKDOWN_LOW20", score=-3))
        if row.volume_zscore20 >= config.volume_confirm_threshold:
            contributions.append(Contribution(rule_id="VOLUME_BREAKDOWN_CONFIRM", score=-1))
        if row.adx14 >= config.adx_confirm_threshold:
            contributions.append(Contribution(rule_id="ADX_BREAKDOWN_CONFIRM", score=-1))
        if row.minus_di14 > row.plus_di14:
            contributions.append(Contribution(rule_id="DI_BREAKDOWN_CONFIRM", score=-1))

    score = sum(c.score for c in contributions)
    strength = abs(score) * 100 // config.max_abs_score
    direction, reasons = _decide(
        score, config.max_abs_score, config.buy_score_threshold, config.sell_score_threshold
    )

    return StrategyDecision(
        strategy_family=StrategyFamily.BREAKOUT,
        strategy_version=BREAKOUT_VERSION,
        feature_version=row.feature_version,
        symbol=symbol,
        timeframe=timeframe,
        analysis_open_time=row.open_time,
        direction=direction,
        strategy_score=score,
        max_abs_strategy_score=config.max_abs_score,
        signal_strength=strength,
        confidence=None,
        contributions=tuple(contributions),
        quality_reasons=reasons,
    )


# --------------------------------------------------------------------------- #
# SYSTEMATIC_QUANT v0.1 -- transparent multi-factor rule set only. No ML,
# no model loading, no scikit-learn/XGBoost inference, no research import.
# --------------------------------------------------------------------------- #

def evaluate_systematic_quant(row: FeatureRow) -> StrategyDecision:
    symbol, timeframe = _validate_common_contract(row)
    if not row.is_ready:
        return _not_ready_decision(
            row, symbol, timeframe, StrategyFamily.SYSTEMATIC_QUANT, SYSTEMATIC_QUANT_VERSION
        )

    _require_finite(row, _SYSTEMATIC_QUANT_FIELDS)
    config = SYSTEMATIC_QUANT_V0_1

    contributions: list[Contribution] = []

    if row.return_3 > 0:
        contributions.append(Contribution(rule_id="RETURN_3_POSITIVE", score=1))
    elif row.return_3 < 0:
        contributions.append(Contribution(rule_id="RETURN_3_NEGATIVE", score=-1))

    if row.return_12 > 0:
        contributions.append(Contribution(rule_id="RETURN_12_POSITIVE", score=1))
    elif row.return_12 < 0:
        contributions.append(Contribution(rule_id="RETURN_12_NEGATIVE", score=-1))

    if row.return_24h_equivalent > 0:
        contributions.append(Contribution(rule_id="RETURN_24H_POSITIVE", score=1))
    elif row.return_24h_equivalent < 0:
        contributions.append(Contribution(rule_id="RETURN_24H_NEGATIVE", score=-1))

    if row.close_vs_ema50 > 0:
        contributions.append(Contribution(rule_id="PRICE_ABOVE_EMA50", score=1))
    elif row.close_vs_ema50 < 0:
        contributions.append(Contribution(rule_id="PRICE_BELOW_EMA50", score=-1))

    if row.plus_di14 > row.minus_di14:
        contributions.append(Contribution(rule_id="DI_BULLISH", score=1))
    elif row.minus_di14 > row.plus_di14:
        contributions.append(Contribution(rule_id="DI_BEARISH", score=-1))

    if row.bb_position20 > config.bb_midline:
        contributions.append(Contribution(rule_id="BB_ABOVE_MIDLINE", score=1))
    elif row.bb_position20 < config.bb_midline:
        contributions.append(Contribution(rule_id="BB_BELOW_MIDLINE", score=-1))

    score = sum(c.score for c in contributions)
    strength = abs(score) * 100 // config.max_abs_score
    direction, reasons = _decide(
        score, config.max_abs_score, config.buy_score_threshold, config.sell_score_threshold
    )

    return StrategyDecision(
        strategy_family=StrategyFamily.SYSTEMATIC_QUANT,
        strategy_version=SYSTEMATIC_QUANT_VERSION,
        feature_version=row.feature_version,
        symbol=symbol,
        timeframe=timeframe,
        analysis_open_time=row.open_time,
        direction=direction,
        strategy_score=score,
        max_abs_strategy_score=config.max_abs_score,
        signal_strength=strength,
        confidence=None,
        contributions=tuple(contributions),
        quality_reasons=reasons,
    )


# --------------------------------------------------------------------------- #
# Technical strategy dispatch -- simple if/match, never a mutable registry.
# --------------------------------------------------------------------------- #

def evaluate_technical_strategy(
    row: FeatureRow, strategy_family: StrategyFamily
) -> StrategyDecision:
    if strategy_family is StrategyFamily.TREND_FOLLOWING:
        return evaluate_trend_following(row)
    if strategy_family is StrategyFamily.MEAN_REVERSION:
        return evaluate_mean_reversion(row)
    if strategy_family is StrategyFamily.BREAKOUT:
        return evaluate_breakout(row)
    if strategy_family is StrategyFamily.SYSTEMATIC_QUANT:
        return evaluate_systematic_quant(row)
    if strategy_family is StrategyFamily.AUTO:
        raise MultiStrategyInputError(
            "AUTO is a router request, not a concrete evaluator -- use route_auto()"
        )
    if strategy_family is StrategyFamily.NEWS:
        raise MultiStrategyInputError(
            "NEWS evaluation is owned by A9C and is not implemented in A9B"
        )
    raise UnsupportedStrategyFamilyError(f"unsupported strategy_family: {strategy_family!r}")
