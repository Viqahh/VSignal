"""Deterministic cross-asset supervisor analysis (D163B).

This module is deliberately independent from the accepted crypto signal stack.
It consumes either genuine OHLC observations or date/value reference points and
never widens the latter into candles.  Provider acquisition lives at the HTTP
service boundary; every function here is deterministic and provider-free.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Annotated

from pydantic import BaseModel, Field, PlainSerializer, field_validator, model_validator

from app.explanations.models import ProviderExplanationOutput
from app.multi_strategy.domain import StrategyFamily, validate_strategy_family
from app.signals.models import Direction
from app.trading_modes.domain import TradingStyle, validate_trading_style

from .capability import CapabilityEvidence
from .domain import CANONICAL_INSTRUMENTS, AssetClass, interval_seconds
from .providers import CrossAssetCandle
from .quotes import DailyOhlcBar, ReferenceSeriesPoint

DecimalStr = Annotated[Decimal, PlainSerializer(str, return_type=str, when_used="json")]

ANALYSIS_VERSION = "cross-asset-analysis-v0.1"
FEATURE_VERSION = "cross-asset-features-v0.1"
RISK_VERSION = "cross-asset-risk-v0.1"
MINIMUM_OBSERVATIONS = 60
INTRADAY_ACTIVE_MAX_AGE: Mapping[str, timedelta] = MappingProxyType(
    {
        "M1": timedelta(minutes=30),
        "M5": timedelta(hours=1),
        "M15": timedelta(hours=4),
        "M30": timedelta(hours=6),
        "H1": timedelta(hours=12),
        "H4": timedelta(hours=24),
    }
)
INTRADAY_CLOSED_SESSION_MAX_AGE = timedelta(hours=72)
D1_MAX_SESSION_AGE_DAYS = 5
DAILY_REFERENCE_MAX_AGE_DAYS = 7


class CrossAssetRuntimeError(Exception):
    code = "CROSS_ASSET_ANALYSIS_ERROR"
    http_status = 500


class CapabilityUnavailable(CrossAssetRuntimeError):
    code = "CROSS_ASSET_ANALYSIS_UNAVAILABLE"
    http_status = 422


class IncompatibleAnalysisInput(CrossAssetRuntimeError):
    code = "CROSS_ASSET_ANALYSIS_INCOMPATIBLE"
    http_status = 400


class InsufficientCrossAssetHistory(CrossAssetRuntimeError):
    code = "CROSS_ASSET_INSUFFICIENT_HISTORY"
    http_status = 503


class InvalidCrossAssetHistory(CrossAssetRuntimeError):
    code = "CROSS_ASSET_INVALID_HISTORY"
    http_status = 502


class StaleCrossAssetData(CrossAssetRuntimeError):
    code = "CROSS_ASSET_STALE_DATA"
    http_status = 503


class DataShape(StrEnum):
    OHLC = "OHLC"
    DAILY_REFERENCE = "DAILY_REFERENCE"


class MarketState(StrEnum):
    TRENDING_UP = "TRENDING_UP"
    TRENDING_DOWN = "TRENDING_DOWN"
    RANGE = "RANGE"
    VOLATILE = "VOLATILE"


class EvidenceBias(StrEnum):
    BULLISH = "BULLISH"
    BEARISH = "BEARISH"
    NEUTRAL = "NEUTRAL"


class ExplanationStatus(StrEnum):
    GENERATED = "GENERATED"
    DETERMINISTIC_FALLBACK = "DETERMINISTIC_FALLBACK"


class CrossAssetAnalysisRequest(BaseModel):
    model_config = {"extra": "forbid", "frozen": True}

    instrument: str
    timeframe: str | None
    style: TradingStyle
    strategy: StrategyFamily


class IndicatorEvidence(BaseModel):
    model_config = {"frozen": True}

    indicator: str
    value: DecimalStr
    bias: EvidenceBias
    score: int
    description: str


class CrossAssetExplanation(BaseModel):
    model_config = {"frozen": True}

    status: ExplanationStatus
    summary: str
    points: tuple[str, ...]
    sections: ProviderExplanationOutput | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )


class CrossAssetAnalysis(BaseModel):
    """The exact public D163B analysis artifact.

    ``latest_observation`` intentionally remains a string: intraday OHLC has
    an ISO datetime while D1 OHLC/reference data has an ISO date.  Converting
    the latter to midnight would invent an observation instant.
    """

    model_config = {"frozen": True}

    contract_version: str = ANALYSIS_VERSION
    feature_version: str = FEATURE_VERSION
    risk_version: str = RISK_VERSION
    instrument: str
    asset_class: AssetClass
    timeframe: str | None
    data_shape: DataShape
    direction: Direction
    signal_strength: int
    confidence: None = None
    strategy_requested: StrategyFamily
    strategy_used: StrategyFamily
    style: TradingStyle
    market_state: MarketState
    indicators: tuple[IndicatorEvidence, ...]
    entry: DecimalStr | None
    stop_loss: DecimalStr | None
    take_profit: DecimalStr | None
    generated_at: datetime
    latest_observation: str
    provider: str
    source_symbol: str | None = Field(default=None, exclude_if=lambda value: value is None)
    quote_basis: str | None = Field(default=None, exclude_if=lambda value: value is None)
    data_semantics: str
    capability_provenance: CapabilityEvidence
    explanation: CrossAssetExplanation

    @model_validator(mode="after")
    def _check(self) -> CrossAssetAnalysis:
        if self.contract_version != ANALYSIS_VERSION:
            raise ValueError("unsupported cross-asset contract version")
        if self.instrument not in CANONICAL_INSTRUMENTS:
            raise ValueError("instrument is not canonical")
        if not 0 <= self.signal_strength <= 100:
            raise ValueError("signal_strength must be within 0..100")
        if self.generated_at.tzinfo is None or self.generated_at.utcoffset() is None:
            raise ValueError("generated_at must be timezone-aware")
        if self.generated_at.utcoffset() != UTC.utcoffset(self.generated_at):
            raise ValueError("generated_at must be UTC")
        levels = (self.entry, self.stop_loss, self.take_profit)
        if self.direction is Direction.NO_TRADE:
            if any(level is not None for level in levels):
                raise ValueError("NO_TRADE must not carry actionable levels")
        else:
            if any(level is None for level in levels):
                raise ValueError("BUY/SELL requires entry, stop_loss and take_profit")
            assert self.entry is not None
            assert self.stop_loss is not None
            assert self.take_profit is not None
            if not all(level.is_finite() and level > 0 for level in levels if level is not None):
                raise ValueError("trade levels must be finite positive decimals")
            if self.direction is Direction.BUY and not (
                self.stop_loss < self.entry < self.take_profit
            ):
                raise ValueError("BUY requires stop_loss < entry < take_profit")
            if self.direction is Direction.SELL and not (
                self.take_profit < self.entry < self.stop_loss
            ):
                raise ValueError("SELL requires take_profit < entry < stop_loss")
        return self


class RuntimeCapability(BaseModel):
    model_config = {"frozen": True}

    data_shape: DataShape
    timeframe: str | None
    provider: str
    evidence: CapabilityEvidence


_DAILY_STYLES = frozenset({TradingStyle.SWING, TradingStyle.POSITION})
_OHLC_STRATEGIES = frozenset(
    {
        StrategyFamily.AUTO,
        StrategyFamily.TREND_FOLLOWING,
        StrategyFamily.MEAN_REVERSION,
        StrategyFamily.BREAKOUT,
        StrategyFamily.SYSTEMATIC_QUANT,
    }
)
_REFERENCE_STRATEGIES = frozenset(
    {
        StrategyFamily.AUTO,
        StrategyFamily.TREND_FOLLOWING,
        StrategyFamily.MEAN_REVERSION,
        StrategyFamily.SYSTEMATIC_QUANT,
    }
)

STYLE_COMPATIBILITY: Mapping[tuple[DataShape, str | None], frozenset[TradingStyle]] = (
    MappingProxyType(
        {
            (DataShape.OHLC, "M1"): frozenset(
                {TradingStyle.SCALPING, TradingStyle.DAY_TRADE}
            ),
            (DataShape.OHLC, "M5"): frozenset(
                {TradingStyle.SCALPING, TradingStyle.DAY_TRADE}
            ),
            (DataShape.OHLC, "M15"): frozenset(
                {TradingStyle.SCALPING, TradingStyle.DAY_TRADE}
            ),
            (DataShape.OHLC, "M30"): frozenset(
                {TradingStyle.DAY_TRADE, TradingStyle.SWING}
            ),
            (DataShape.OHLC, "H1"): frozenset(
                {TradingStyle.DAY_TRADE, TradingStyle.SWING}
            ),
            (DataShape.OHLC, "H4"): _DAILY_STYLES,
            (DataShape.OHLC, "D1"): _DAILY_STYLES,
            (DataShape.DAILY_REFERENCE, None): _DAILY_STYLES,
        }
    )
)
STRATEGY_COMPATIBILITY: Mapping[DataShape, frozenset[StrategyFamily]] = MappingProxyType(
    {
        DataShape.OHLC: _OHLC_STRATEGIES,
        DataShape.DAILY_REFERENCE: _REFERENCE_STRATEGIES,
    }
)


def validate_compatibility(
    *,
    capability: RuntimeCapability,
    style: TradingStyle | str,
    strategy: StrategyFamily | str,
) -> tuple[TradingStyle, StrategyFamily]:
    canonical_style = validate_trading_style(style)
    canonical_strategy = validate_strategy_family(strategy)
    allowed_styles = STYLE_COMPATIBILITY.get(
        (capability.data_shape, capability.timeframe), frozenset()
    )
    if canonical_style not in allowed_styles:
        raise IncompatibleAnalysisInput(
            f"style '{canonical_style.value}' is unavailable for "
            f"{capability.data_shape.value} {capability.timeframe or 'daily reference'}"
        )
    if canonical_strategy not in STRATEGY_COMPATIBILITY[capability.data_shape]:
        raise IncompatibleAnalysisInput(
            f"strategy '{canonical_strategy.value}' is unavailable for "
            f"{capability.data_shape.value} data"
        )
    return canonical_style, canonical_strategy


def _mean(values: Sequence[Decimal]) -> Decimal:
    return sum(values, Decimal(0)) / Decimal(len(values))


def _std(values: Sequence[Decimal]) -> Decimal:
    average = _mean(values)
    variance = sum((value - average) ** 2 for value in values) / Decimal(len(values))
    return variance.sqrt()


def _returns(values: Sequence[Decimal]) -> tuple[Decimal, ...]:
    return tuple(
        (current / previous) - Decimal(1)
        for previous, current in zip(values, values[1:], strict=False)
        if previous > 0
    )


def _rsi(values: Sequence[Decimal], period: int = 14) -> Decimal:
    changes = [current - previous for previous, current in zip(values, values[1:], strict=False)]
    window = changes[-period:]
    gains = sum((change for change in window if change > 0), Decimal(0)) / Decimal(period)
    losses = sum((-change for change in window if change < 0), Decimal(0)) / Decimal(period)
    if losses == 0:
        return Decimal(100) if gains > 0 else Decimal(50)
    relative_strength = gains / losses
    return Decimal(100) - (Decimal(100) / (Decimal(1) + relative_strength))


def _features(
    closes: Sequence[Decimal],
    *,
    highs: Sequence[Decimal] | None = None,
    lows: Sequence[Decimal] | None = None,
) -> dict[str, Decimal]:
    ma20 = _mean(closes[-20:])
    ma50 = _mean(closes[-50:])
    prior_ma20 = _mean(closes[-21:-1])
    returns = _returns(closes)
    result = {
        "price": closes[-1],
        "ma20": ma20,
        "ma50": ma50,
        "ma20_slope": (ma20 / prior_ma20) - Decimal(1),
        "momentum10": (closes[-1] / closes[-11]) - Decimal(1),
        "rsi14": _rsi(closes),
        "volatility20": _std(returns[-20:]),
        "drawdown20": (closes[-1] / max(closes[-20:])) - Decimal(1),
        "zscore20": (
            Decimal(0) if _std(closes[-20:]) == 0 else (closes[-1] - ma20) / _std(closes[-20:])
        ),
    }
    if highs is not None and lows is not None:
        true_ranges: list[Decimal] = []
        for index in range(1, len(closes)):
            true_ranges.append(
                max(
                    highs[index] - lows[index],
                    abs(highs[index] - closes[index - 1]),
                    abs(lows[index] - closes[index - 1]),
                )
            )
        result.update(
            {
                "atr14": _mean(true_ranges[-14:]),
                "prior_high20": max(highs[-21:-1]),
                "prior_low20": min(lows[-21:-1]),
            }
        )
    return result


def _market_state(features: Mapping[str, Decimal]) -> MarketState:
    if features["volatility20"] >= Decimal("0.025"):
        return MarketState.VOLATILE
    if features["price"] > features["ma20"] > features["ma50"]:
        return MarketState.TRENDING_UP
    if features["price"] < features["ma20"] < features["ma50"]:
        return MarketState.TRENDING_DOWN
    return MarketState.RANGE


def _auto_strategy(features: Mapping[str, Decimal], data_shape: DataShape) -> StrategyFamily:
    if data_shape is DataShape.OHLC:
        if (
            features["price"] > features["prior_high20"]
            or features["price"] < features["prior_low20"]
        ):
            return StrategyFamily.BREAKOUT
    if abs(features["ma20_slope"]) >= Decimal("0.001") and (
        features["price"] > features["ma20"] > features["ma50"]
        or features["price"] < features["ma20"] < features["ma50"]
    ):
        return StrategyFamily.TREND_FOLLOWING
    if features["rsi14"] <= 32 or features["rsi14"] >= 68:
        return StrategyFamily.MEAN_REVERSION
    return StrategyFamily.SYSTEMATIC_QUANT


def _score(
    features: Mapping[str, Decimal], strategy: StrategyFamily
) -> tuple[int, tuple[IndicatorEvidence, ...]]:
    evidence: list[IndicatorEvidence] = []

    def add(name: str, value: Decimal, score: int, description: str) -> None:
        evidence.append(
            IndicatorEvidence(
                indicator=name,
                value=value,
                bias=(
                    EvidenceBias.BULLISH
                    if score > 0
                    else EvidenceBias.BEARISH
                    if score < 0
                    else EvidenceBias.NEUTRAL
                ),
                score=score,
                description=description,
            )
        )

    price = features["price"]
    if strategy is StrategyFamily.TREND_FOLLOWING:
        add(
            "MA20_RELATION",
            (price / features["ma20"]) - 1,
            2 if price > features["ma20"] else -2 if price < features["ma20"] else 0,
            "Price versus 20-observation mean",
        )
        add(
            "MA50_RELATION",
            (features["ma20"] / features["ma50"]) - 1,
            (
                2
                if features["ma20"] > features["ma50"]
                else -2
                if features["ma20"] < features["ma50"]
                else 0
            ),
            "Short versus long mean",
        )
        slope = features["ma20_slope"]
        add(
            "MA20_SLOPE",
            slope,
            2 if slope > 0 else -2 if slope < 0 else 0,
            "20-observation mean slope",
        )
    elif strategy is StrategyFamily.MEAN_REVERSION:
        rsi = features["rsi14"]
        add("RSI14", rsi, 3 if rsi <= 32 else -3 if rsi >= 68 else 0, "RSI-style oscillator")
        zscore = features["zscore20"]
        add(
            "ZSCORE20",
            zscore,
            2 if zscore <= -1 else -2 if zscore >= 1 else 0,
            "Distance from 20-observation mean",
        )
    elif strategy is StrategyFamily.BREAKOUT:
        upper = features["prior_high20"]
        lower = features["prior_low20"]
        add(
            "RANGE_BREAKOUT20",
            price,
            4 if price > upper else -4 if price < lower else 0,
            "Close versus prior 20-observation high/low range",
        )
        momentum = features["momentum10"]
        add(
            "MOMENTUM10",
            momentum,
            2 if momentum > 0 else -2 if momentum < 0 else 0,
            "Ten-observation momentum confirmation",
        )
    else:
        add(
            "MA20_RELATION",
            (price / features["ma20"]) - 1,
            2 if price > features["ma20"] else -2 if price < features["ma20"] else 0,
            "Price versus 20-observation mean",
        )
        momentum = features["momentum10"]
        add(
            "MOMENTUM10",
            momentum,
            2 if momentum > 0 else -2 if momentum < 0 else 0,
            "Ten-observation momentum",
        )
        rsi = features["rsi14"]
        add(
            "RSI14", rsi, 1 if 50 < rsi < 70 else -1 if 30 < rsi < 50 else 0, "RSI-style confluence"
        )
    return sum(item.score for item in evidence), tuple(evidence)


def _direction(score: int) -> Direction:
    if score >= 3:
        return Direction.BUY
    if score <= -3:
        return Direction.SELL
    return Direction.NO_TRADE


def cross_asset_risk_levels(
    *,
    direction: Direction,
    entry: Decimal,
    features: Mapping[str, Decimal],
    asset_class: AssetClass,
    data_shape: DataShape,
) -> tuple[Decimal | None, Decimal | None, Decimal | None]:
    if direction is Direction.NO_TRADE:
        return None, None, None
    if data_shape is DataShape.DAILY_REFERENCE:
        distance = entry * features["volatility20"] * Decimal("2.5")
        reward_multiple = Decimal("1.8")
    else:
        atr = features["atr14"]
        multiplier = {
            AssetClass.FOREX: Decimal("1.5"),
            AssetClass.METAL: Decimal("2.0"),
            AssetClass.INDEX: Decimal("2.2"),
        }[asset_class]
        distance = atr * multiplier
        reward_multiple = {
            AssetClass.FOREX: Decimal("1.8"),
            AssetClass.METAL: Decimal("2.0"),
            AssetClass.INDEX: Decimal("2.0"),
        }[asset_class]
    if distance <= 0 or distance >= entry:
        return None, None, None
    if direction is Direction.BUY:
        return entry, entry - distance, entry + distance * reward_multiple
    return entry, entry + distance, entry - distance * reward_multiple


def _fallback_explanation(
    *,
    direction: Direction,
    strategy: StrategyFamily,
    state: MarketState,
    data_shape: DataShape,
    evidence: Sequence[IndicatorEvidence],
) -> CrossAssetExplanation:
    semantics = (
        "closed OHLC bars"
        if data_shape is DataShape.OHLC
        else "daily benchmark/reference values; no candle indicators were used"
    )
    return CrossAssetExplanation(
        status=ExplanationStatus.DETERMINISTIC_FALLBACK,
        summary=(
            f"{direction.value} was produced by the deterministic "
            f"{strategy.value} rules in a {state.value} market state."
        ),
        points=tuple([semantics, *(item.description for item in evidence)]),
    )


def _market_is_in_weekend_closure(reference_time: datetime) -> bool:
    """Conservative FX/metals closure window without pretending to own a holiday calendar."""
    utc_time = reference_time.astimezone(UTC)
    return utc_time.weekday() == 5 or (
        utc_time.weekday() == 6 and utc_time.hour < 22
    )


def _validate_freshness(
    *,
    capability: RuntimeCapability,
    latest: date | datetime,
    generated_at: datetime,
) -> None:
    """Reject clearly stale inputs while allowing normal session/publication lag.

    Intraday data gets a wider wall-clock allowance during the weekend close.
    Daily OHLC and reference series use conservative calendar-day budgets that
    cover weekends and ordinary holiday/publication delays without a fragile
    exchange-holiday calendar.
    """
    if capability.timeframe in INTRADAY_ACTIVE_MAX_AGE:
        assert isinstance(latest, datetime)
        close_time = latest + timedelta(seconds=interval_seconds(capability.timeframe))
        max_age = (
            INTRADAY_CLOSED_SESSION_MAX_AGE
            if _market_is_in_weekend_closure(generated_at)
            else INTRADAY_ACTIVE_MAX_AGE[capability.timeframe]
        )
        if generated_at - close_time > max_age:
            raise StaleCrossAssetData(
                f"latest {capability.timeframe} market data is too old for analysis"
            )
        return

    assert isinstance(latest, date) and not isinstance(latest, datetime)
    max_days = (
        DAILY_REFERENCE_MAX_AGE_DAYS
        if capability.data_shape is DataShape.DAILY_REFERENCE
        else D1_MAX_SESSION_AGE_DAYS
    )
    if (generated_at.date() - latest).days > max_days:
        raise StaleCrossAssetData("latest daily market data is too old for analysis")


class CrossAssetSignalDecision(BaseModel):
    """Stage A: everything decided before any risk geometry exists.

    The split is causal, not cosmetic. Risk levels are derived from an
    *entry price*, and under `NEXT_BAR_OPEN` that price is not known until
    the next bar opens -- so a decision that already contains levels has
    silently used the decision bar's own close as its entry. Keeping the
    two halves apart lets historical replay apply the accepted risk policy
    to the reference entry it is actually entitled to, while the live path
    composes both halves exactly as before.
    """

    model_config = {"frozen": True}

    direction: Direction
    signal_strength: int
    strategy_requested: StrategyFamily
    strategy_used: StrategyFamily
    style: TradingStyle
    market_state: MarketState
    indicators: tuple[IndicatorEvidence, ...]
    features: Mapping[str, DecimalStr]
    latest_observation: str
    data_semantics: str

    @field_validator("features", mode="after")
    @classmethod
    def _freeze_features(cls, value: Mapping[str, Decimal]) -> Mapping[str, Decimal]:
        """`frozen=True` protects the attribute, not the mapping behind it.

        Stage A is an immutable decision snapshot: Stage B reads these
        features to build risk geometry, so a caller mutating the dict
        after the fact would silently change the geometry attributed to a
        past decision.
        """
        return MappingProxyType(dict(value))


def cross_asset_signal_decision(
    *,
    instrument: str,
    capability: RuntimeCapability,
    style: TradingStyle | str,
    requested_strategy: StrategyFamily | str,
    observations: Sequence[CrossAssetCandle | DailyOhlcBar | ReferenceSeriesPoint],
    generated_at: datetime,
) -> CrossAssetSignalDecision:
    """Validate, build features, select the strategy, and decide direction.

    This is the whole of ``analyze_cross_asset`` up to but excluding risk
    geometry, extracted verbatim so the two callers cannot diverge.
    """
    canonical_style, canonical_strategy = validate_compatibility(
        capability=capability, style=style, strategy=requested_strategy
    )
    if len(observations) < MINIMUM_OBSERVATIONS:
        raise InsufficientCrossAssetHistory(
            f"analysis requires at least {MINIMUM_OBSERVATIONS} closed observations; "
            f"received {len(observations)}"
        )
    if generated_at.tzinfo is None or generated_at.utcoffset() is None:
        raise InvalidCrossAssetHistory("generated_at must be timezone-aware")

    spec = CANONICAL_INSTRUMENTS.get(instrument)
    if spec is None:
        raise InvalidCrossAssetHistory("instrument is not canonical")
    if capability.data_shape is DataShape.DAILY_REFERENCE:
        if any(not isinstance(item, ReferenceSeriesPoint) for item in observations):
            raise InvalidCrossAssetHistory("reference analysis accepts ReferenceSeriesPoint only")
        points = tuple(observations)
        assert all(isinstance(item, ReferenceSeriesPoint) for item in points)
        if any(
            item.instrument != instrument or item.provider != capability.provider for item in points
        ):
            raise InvalidCrossAssetHistory(
                "reference observation identity does not match the requested capability"
            )
        dates = [item.observed_on for item in points]
        if dates != sorted(dates) or len(dates) != len(set(dates)):
            raise InvalidCrossAssetHistory("reference observations must be ascending and unique")
        if dates[-1] > generated_at.date():
            raise InvalidCrossAssetHistory("reference history contains a future observation")
        closes = [item.value for item in points]
        if any(value <= 0 for value in closes):
            raise InvalidCrossAssetHistory("reference values must be positive")
        _validate_freshness(
            capability=capability, latest=dates[-1], generated_at=generated_at
        )
        features = _features(closes)
        latest_observation = dates[-1].isoformat()
        semantics = "Daily benchmark/reference series; no OHLC, ATR, wick or breakout semantics."
    else:
        expected_type: type[CrossAssetCandle] | type[DailyOhlcBar]
        if capability.timeframe in INTRADAY_ACTIVE_MAX_AGE:
            expected_type = CrossAssetCandle
        elif capability.timeframe == "D1":
            expected_type = DailyOhlcBar
        else:
            raise InvalidCrossAssetHistory("OHLC capability timeframe is unsupported")
        if any(not isinstance(item, expected_type) for item in observations):
            raise InvalidCrossAssetHistory(
                f"{capability.timeframe} OHLC analysis received the wrong observation type"
            )
        ohlc = tuple(observations)
        if any(
            item.instrument != instrument
            or (item.provider.value if isinstance(item, CrossAssetCandle) else item.provider)
            != capability.provider
            or (isinstance(item, CrossAssetCandle) and item.timeframe != capability.timeframe)
            for item in ohlc
        ):
            raise InvalidCrossAssetHistory(
                "OHLC observation identity does not match the requested capability"
            )
        opens = [item.open for item in ohlc]
        closes = [item.close for item in ohlc]
        highs = [item.high for item in ohlc]
        lows = [item.low for item in ohlc]
        if any(value <= 0 for value in (*opens, *closes, *highs, *lows)):
            raise InvalidCrossAssetHistory("OHLC prices must be positive")
        if any(isinstance(item, CrossAssetCandle) and not item.is_closed for item in ohlc):
            raise InvalidCrossAssetHistory("OHLC analysis accepts closed bars only")
        keys: list[date | datetime] = [
            item.open_time if isinstance(item, CrossAssetCandle) else item.session_date
            for item in ohlc
        ]
        if keys != sorted(keys) or len(keys) != len(set(keys)):
            raise InvalidCrossAssetHistory("OHLC observations must be ascending and unique")
        if isinstance(ohlc[-1], CrossAssetCandle):
            close_time = ohlc[-1].open_time + timedelta(
                seconds=interval_seconds(ohlc[-1].timeframe)
            )
            if close_time > generated_at:
                raise InvalidCrossAssetHistory("OHLC history contains an unfinished bar")
        elif ohlc[-1].session_date > generated_at.date():
            raise InvalidCrossAssetHistory("OHLC history contains a future session")
        _validate_freshness(
            capability=capability, latest=keys[-1], generated_at=generated_at
        )
        features = _features(closes, highs=highs, lows=lows)
        last_key = keys[-1]
        latest_observation = last_key.isoformat().replace("+00:00", "Z")
        semantics = "Real closed OHLC bars; volume is not used."

    used_strategy = (
        _auto_strategy(features, capability.data_shape)
        if canonical_strategy is StrategyFamily.AUTO
        else canonical_strategy
    )
    score, evidence = _score(features, used_strategy)
    evidence = (
        *evidence,
        IndicatorEvidence(
            indicator="VOLATILITY20",
            value=features["volatility20"],
            bias=EvidenceBias.NEUTRAL,
            score=0,
            description="Rolling 20-observation return volatility",
        ),
        IndicatorEvidence(
            indicator="DRAWDOWN20",
            value=features["drawdown20"],
            bias=EvidenceBias.NEUTRAL,
            score=0,
            description="Drawdown from the 20-observation high",
        ),
        *(
            (
                IndicatorEvidence(
                    indicator="ATR14",
                    value=features["atr14"],
                    bias=EvidenceBias.NEUTRAL,
                    score=0,
                    description="OHLC true-range volatility used by risk policy",
                ),
            )
            if capability.data_shape is DataShape.OHLC
            else ()
        ),
    )
    direction = _direction(score)
    signal_strength = min(100, abs(score) * 100 // 6)
    return CrossAssetSignalDecision(
        direction=direction,
        signal_strength=signal_strength,
        strategy_requested=canonical_strategy,
        strategy_used=used_strategy,
        style=canonical_style,
        market_state=_market_state(features),
        indicators=evidence,
        features=features,
        latest_observation=latest_observation,
        data_semantics=semantics,
    )



def analyze_cross_asset(
    *,
    instrument: str,
    capability: RuntimeCapability,
    style: TradingStyle | str,
    requested_strategy: StrategyFamily | str,
    observations: Sequence[CrossAssetCandle | DailyOhlcBar | ReferenceSeriesPoint],
    generated_at: datetime,
) -> CrossAssetAnalysis:
    decision = cross_asset_signal_decision(
        instrument=instrument,
        capability=capability,
        style=style,
        requested_strategy=requested_strategy,
        observations=observations,
        generated_at=generated_at,
    )
    spec = CANONICAL_INSTRUMENTS[instrument]
    features = decision.features
    evidence = decision.indicators
    direction = decision.direction
    signal_strength = decision.signal_strength
    entry, stop, target = cross_asset_risk_levels(
        direction=direction,
        entry=features["price"],
        features=features,
        asset_class=spec.asset_class,
        data_shape=capability.data_shape,
    )
    if direction is not Direction.NO_TRADE and entry is None:
        direction = Direction.NO_TRADE
        signal_strength = 0

    return CrossAssetAnalysis(
        instrument=instrument,
        asset_class=spec.asset_class,
        timeframe=capability.timeframe,
        data_shape=capability.data_shape,
        direction=direction,
        signal_strength=signal_strength,
        strategy_requested=decision.strategy_requested,
        strategy_used=decision.strategy_used,
        style=decision.style,
        market_state=decision.market_state,
        indicators=evidence,
        entry=entry,
        stop_loss=stop,
        take_profit=target,
        generated_at=generated_at.astimezone(UTC),
        latest_observation=decision.latest_observation,
        provider=capability.provider,
        data_semantics=decision.data_semantics,
        capability_provenance=capability.evidence,
        explanation=_fallback_explanation(
            direction=direction,
            strategy=decision.strategy_used,
            state=decision.market_state,
            data_shape=capability.data_shape,
            evidence=evidence,
        ),
    )
