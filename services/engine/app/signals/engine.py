"""Deterministic rule-based signal evaluator: ``evaluate_signal(row) -> SignalDecision``.

Pure. No wall clock, randomness, network, database, or LLM. For an identical
``FeatureRow`` and strategy version the result is identical every time. Scoring
formulas are frozen by ``docs/SIGNAL_SPEC.md`` (§"trend-baseline-v0.1").
"""

from __future__ import annotations

from math import isfinite

from app.features.models import FeatureRow
from app.market_data.errors import MarketDataError
from app.market_data.symbols import validate_symbol, validate_timeframe

from .errors import SignalCalculationError, SignalInputError
from .models import (
    FEATURES_NOT_READY,
    RSI_EXTREME_REDUCED_CANDIDATE,
    SCORE_BELOW_BUY_SELL_THRESHOLD,
    Contribution,
    Direction,
    SignalDecision,
)
from .strategy import (
    EXPECTED_FEATURE_VERSION,
    STRATEGY_VERSION,
    TREND_BASELINE_V0_1,
    StrategyConfig,
)

# Numeric FeatureRow fields Phase 4 scoring reads directly (all must be finite).
_REQUIRED_NUMERIC_FIELDS = (
    "ema20",
    "ema50",
    "ema100",
    "ema20_slope",
    "ema50_slope",
    "close_vs_ema100",
    "rsi14",
    "adx14",
    "volume_zscore20",
)

_BULLISH = "BULLISH"
_BEARISH = "BEARISH"
_NEUTRAL = "NEUTRAL"


def evaluate_signal(row: FeatureRow) -> SignalDecision:
    """Evaluate one ready FeatureRow under the frozen ``trend-baseline-v0.1``
    strategy. Phase 4 has no runtime strategy configuration: the config is not a
    parameter, so every ``SignalDecision`` from this function is produced by
    exactly the rules that ``strategy_version = "trend-baseline-v0.1"`` names.
    """
    config = TREND_BASELINE_V0_1
    _validate_contract(row)

    if not row.is_ready:
        return SignalDecision(
            strategy_version=STRATEGY_VERSION,
            feature_version=row.feature_version,
            symbol=row.symbol,
            timeframe=row.timeframe,
            analysis_open_time=row.open_time,
            direction=Direction.NO_TRADE,
            raw_score=None,
            technical_score=None,
            signal_strength=None,
            confidence=None,
            contributions=(),
            quality_reasons=(FEATURES_NOT_READY,),
        )

    _require_finite_scoring_fields(row)

    directional = _directional_contributions(row, config)
    raw_score = sum(c.score for c in directional)
    limit = config.max_abs_directional_score
    if not -limit <= raw_score <= limit:
        raise SignalCalculationError(f"raw_score {raw_score} outside [-{limit}, {limit}]")

    penalty = _rsi_extreme_penalty(row, raw_score, config)
    technical_score = raw_score + sum(c.score for c in penalty)
    contributions = tuple(directional) + tuple(penalty)
    _reconcile(directional, penalty, raw_score, technical_score)

    direction, quality_reasons = _decide(raw_score, technical_score, bool(penalty), config)
    signal_strength = abs(technical_score) * 100 // limit

    return SignalDecision(
        strategy_version=STRATEGY_VERSION,
        feature_version=row.feature_version,
        symbol=row.symbol,
        timeframe=row.timeframe,
        analysis_open_time=row.open_time,
        direction=direction,
        raw_score=raw_score,
        technical_score=technical_score,
        signal_strength=signal_strength,
        confidence=None,
        contributions=contributions,
        quality_reasons=quality_reasons,
    )


# --------------------------------------------------------------------------- #
# Input contract
# --------------------------------------------------------------------------- #

def _validate_contract(row: FeatureRow) -> None:
    if row.feature_version != EXPECTED_FEATURE_VERSION:
        raise SignalInputError(
            f"unsupported feature_version {row.feature_version!r}; "
            f"expected {EXPECTED_FEATURE_VERSION!r}"
        )
    try:
        canonical_symbol = validate_symbol(row.symbol)
        canonical_timeframe = validate_timeframe(row.timeframe)
    except MarketDataError as exc:  # UnsupportedSymbol / UnsupportedTimeframe
        raise SignalInputError(str(exc)) from exc
    if row.symbol != canonical_symbol or row.timeframe != canonical_timeframe:
        raise SignalInputError(
            "signal input must use canonical values "
            f"(got symbol={row.symbol!r}, timeframe={row.timeframe!r})"
        )


def _require_finite_scoring_fields(row: FeatureRow) -> None:
    for field in _REQUIRED_NUMERIC_FIELDS:
        value = getattr(row, field)
        if value is None or not isfinite(value):
            raise SignalInputError(
                f"ready FeatureRow has invalid {field}: {value!r}"
            )
    if not isinstance(row.breakout_high20, bool) or not isinstance(row.breakdown_low20, bool):
        raise SignalInputError("breakout/breakdown flags must be booleans")


# --------------------------------------------------------------------------- #
# Directional scoring rules (order matters for the audit trail)
# --------------------------------------------------------------------------- #

def _ema_direction(row: FeatureRow) -> str:
    if row.ema20 > row.ema50:
        return _BULLISH
    if row.ema20 < row.ema50:
        return _BEARISH
    return _NEUTRAL


def _directional_contributions(
    row: FeatureRow, config: StrategyConfig
) -> list[Contribution]:
    out: list[Contribution] = []
    out += _trend_structure(row)
    out += _ema_slope(row, config)
    out += _rsi_zone(row, config)
    out += _adx_confirm(row, config)
    out += _breakout(row)
    out += _volume_confirm(row, config)
    return out


def _trend_structure(row: FeatureRow) -> list[Contribution]:
    e20, e50, e100 = row.ema20, row.ema50, row.ema100
    if e20 > e50 > e100:
        return [Contribution(rule_id="TREND_FULL_BULL", score=3)]
    if e20 < e50 < e100:
        return [Contribution(rule_id="TREND_FULL_BEAR", score=-3)]

    out: list[Contribution] = []
    if e20 > e50:
        out.append(Contribution(rule_id="TREND_EMA20_ABOVE_EMA50", score=1))
    elif e20 < e50:
        out.append(Contribution(rule_id="TREND_EMA20_BELOW_EMA50", score=-1))

    if row.close_vs_ema100 > 0:
        out.append(Contribution(rule_id="PRICE_ABOVE_EMA100", score=1))
    elif row.close_vs_ema100 < 0:
        out.append(Contribution(rule_id="PRICE_BELOW_EMA100", score=-1))
    return out


def _ema_slope(row: FeatureRow, config: StrategyConfig) -> list[Contribution]:
    threshold = config.ema_slope_noise_threshold
    s20, s50 = row.ema20_slope, row.ema50_slope
    if s20 > threshold and s50 > threshold:
        return [Contribution(rule_id="EMA_SLOPE_BULL", score=1)]
    if s20 < -threshold and s50 < -threshold:
        return [Contribution(rule_id="EMA_SLOPE_BEAR", score=-1)]
    return []


def _rsi_zone(row: FeatureRow, config: StrategyConfig) -> list[Contribution]:
    rsi = row.rsi14
    if config.rsi_bull_min <= rsi <= config.rsi_bull_max:
        return [Contribution(rule_id="RSI_BULL_ZONE", score=1)]
    if config.rsi_bear_min <= rsi <= config.rsi_bear_max:
        return [Contribution(rule_id="RSI_BEAR_ZONE", score=-1)]
    return []


def _adx_confirm(row: FeatureRow, config: StrategyConfig) -> list[Contribution]:
    if row.adx14 < config.adx_trend_threshold:
        return []
    direction = _ema_direction(row)
    if direction == _BULLISH:
        return [Contribution(rule_id="ADX_BULL_CONFIRM", score=1)]
    if direction == _BEARISH:
        return [Contribution(rule_id="ADX_BEAR_CONFIRM", score=-1)]
    return []


def _breakout(row: FeatureRow) -> list[Contribution]:
    if row.breakout_high20 and row.breakdown_low20:
        raise SignalInputError(
            "FeatureRow has both breakout_high20 and breakdown_low20 true"
        )
    if row.breakout_high20:
        return [Contribution(rule_id="BREAKOUT_HIGH20", score=1)]
    if row.breakdown_low20:
        return [Contribution(rule_id="BREAKDOWN_LOW20", score=-1)]
    return []


def _volume_confirm(row: FeatureRow, config: StrategyConfig) -> list[Contribution]:
    if row.volume_zscore20 <= config.volume_z_confirm_threshold:
        return []
    if row.breakout_high20:
        return [Contribution(rule_id="VOLUME_BREAKOUT_CONFIRM", score=1)]
    if row.breakdown_low20:
        return [Contribution(rule_id="VOLUME_BREAKDOWN_CONFIRM", score=-1)]
    return []


# --------------------------------------------------------------------------- #
# RSI-extreme quality penalty, decision, reconciliation
# --------------------------------------------------------------------------- #

def _rsi_extreme_penalty(
    row: FeatureRow, raw_score: int, config: StrategyConfig
) -> list[Contribution]:
    penalty = config.rsi_extreme_penalty
    if raw_score > 0 and row.rsi14 > config.rsi_long_extreme:
        return [Contribution(rule_id="RSI_LONG_EXTREME_PENALTY", score=-penalty)]
    if raw_score < 0 and row.rsi14 < config.rsi_short_extreme:
        return [Contribution(rule_id="RSI_SHORT_EXTREME_PENALTY", score=penalty)]
    return []


def _decide(
    raw_score: int, technical_score: int, penalty_applied: bool, config: StrategyConfig
) -> tuple[Direction, tuple[str, ...]]:
    if technical_score >= config.buy_score_threshold:
        return Direction.BUY, ()
    if technical_score <= config.sell_score_threshold:
        return Direction.SELL, ()

    reasons = [SCORE_BELOW_BUY_SELL_THRESHOLD]
    raw_met_threshold = (
        raw_score >= config.buy_score_threshold
        or raw_score <= config.sell_score_threshold
    )
    if penalty_applied and raw_met_threshold:
        reasons.append(RSI_EXTREME_REDUCED_CANDIDATE)
    return Direction.NO_TRADE, tuple(reasons)


def _reconcile(
    directional: list[Contribution],
    penalty: list[Contribution],
    raw_score: int,
    technical_score: int,
) -> None:
    all_contribs = directional + penalty
    if any(c.score == 0 for c in all_contribs):
        raise SignalCalculationError("a contribution was emitted with score 0")
    ids = [c.rule_id for c in all_contribs]
    if len(ids) != len(set(ids)):
        raise SignalCalculationError("duplicate contribution rule_id")
    if sum(c.score for c in directional) != raw_score:
        raise SignalCalculationError("directional contributions do not sum to raw_score")
    if sum(c.score for c in all_contribs) != technical_score:
        raise SignalCalculationError(
            "contributions (incl. penalty) do not sum to technical_score"
        )
