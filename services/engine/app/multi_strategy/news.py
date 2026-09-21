"""A9C provider-neutral NEWS domain: the frozen symbol mapping, deterministic
event identity, deterministic fresh-event selection, `NewsService` (provider
abstraction / degradation only), and the pure `evaluate_news()` evaluator.

Never imports Alpha Vantage HTTP here -- see `news_provider.py` for the one
concrete adapter. This module knows nothing about HTTP status codes,
`httpx`, or JSON payload shapes.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from math import isfinite
from types import MappingProxyType
from typing import Protocol
from urllib.parse import urlparse

from pydantic import BaseModel, model_validator

from app.features.models import FeatureRow
from app.market_data.errors import MarketDataError
from app.market_data.models import Candle
from app.market_data.symbols import validate_symbol
from app.signals.models import Direction
from app.trading_modes.domain import validate_timeframe_v2
from app.trading_modes.features import FEATURE_VERSION_V2

from .domain import NEWS_VERSION, StrategyFamily
from .errors import MultiStrategyInputError
from .models import NewsRoutingContext, NewsRoutingStatus, StrategyDecision

__all__ = [
    "NEWS_LOOKBACK_SECONDS",
    "NEWS_SYMBOL_MAP",
    "ALPHA_VANTAGE_NEWS_SENTIMENT",
    "NO_FRESH_RELEVANT_NEWS",
    "NEWS_AWAITING_POST_PUBLICATION_CANDLE",
    "INSUFFICIENT_NEWS_REACTION_HISTORY",
    "NEWS_WITHOUT_MARKET_REACTION_CONFIRMATION",
    "NEWS_PROVIDER_NOT_CONFIGURED",
    "NEWS_PROVIDER_RATE_LIMITED",
    "NEWS_PROVIDER_UNAVAILABLE",
    "NEWS_PROVIDER_INVALID_RESPONSE",
    "NewsProviderError",
    "NewsEvent",
    "compute_event_id",
    "NewsFetchResult",
    "NewsProvider",
    "NewsService",
    "NewsEvidence",
    "NewsEvaluation",
    "select_fresh_event",
    "evaluate_news",
]

#: A9A-frozen NEWS freshness window (D119 §8). Not environment-configurable.
NEWS_LOOKBACK_SECONDS = 21_600

#: Read-only, server-owned canonical-symbol -> Alpha Vantage ticker mapping.
#: The client never supplies this ticker. No reachable mutable backing dict.
NEWS_SYMBOL_MAP: Mapping[str, str] = MappingProxyType(
    {
        "BTCUSDT": "CRYPTO:BTC",
        "ETHUSDT": "CRYPTO:ETH",
        "BNBUSDT": "CRYPTO:BNB",
        "SOLUSDT": "CRYPTO:SOL",
    }
)

#: Frozen provider identity recorded on every normalized `NewsEvent`.
ALPHA_VANTAGE_NEWS_SENTIMENT = "ALPHA_VANTAGE_NEWS_SENTIMENT"

#: Stable NEWS StrategyDecision quality-reason codes.
NO_FRESH_RELEVANT_NEWS = "NO_FRESH_RELEVANT_NEWS"
NEWS_AWAITING_POST_PUBLICATION_CANDLE = "NEWS_AWAITING_POST_PUBLICATION_CANDLE"
INSUFFICIENT_NEWS_REACTION_HISTORY = "INSUFFICIENT_NEWS_REACTION_HISTORY"
NEWS_WITHOUT_MARKET_REACTION_CONFIRMATION = "NEWS_WITHOUT_MARKET_REACTION_CONFIRMATION"

#: Stable provider-degradation reason codes. Never a raw provider message,
#: API key, response body, or traceback.
NEWS_PROVIDER_NOT_CONFIGURED = "NEWS_PROVIDER_NOT_CONFIGURED"
NEWS_PROVIDER_RATE_LIMITED = "NEWS_PROVIDER_RATE_LIMITED"
NEWS_PROVIDER_UNAVAILABLE = "NEWS_PROVIDER_UNAVAILABLE"
NEWS_PROVIDER_INVALID_RESPONSE = "NEWS_PROVIDER_INVALID_RESPONSE"

_DIRECTIONAL_VOLUME_THRESHOLD = 1.0
_REACTION_ATR_MULTIPLIER = Decimal("0.5")


class NewsProviderError(Exception):
    """Raised by a concrete `NewsProvider` implementation on fetch failure.
    `NewsService` always converts this into an explicit `NewsFetchResult`
    degradation -- it is never propagated to `NewsService`'s own caller."""

    def __init__(self, message: str, *, reason: str = NEWS_PROVIDER_UNAVAILABLE) -> None:
        super().__init__(message)
        self.reason = reason


def compute_event_id(*, symbol: str, url: str, published_at: datetime) -> str:
    """The one canonical event-identity helper (A9A §11). Deterministic
    across separate fetches of the same provider article regardless of
    `fetched_at`: uses only `symbol`/`url`/`published_at`."""
    canonical_symbol = validate_symbol(symbol)
    trimmed_url = url.strip()
    canonical_published_at = published_at.astimezone(UTC).isoformat(timespec="seconds")
    material = (
        "alpha-vantage-news-v0.1\n"
        + canonical_symbol
        + "\n"
        + trimmed_url
        + "\n"
        + canonical_published_at
    )
    return sha256(material.encode("utf-8")).hexdigest()


def _require_utc(value: datetime, label: str) -> None:
    if value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise ValueError(f"{label} must be a timezone-aware UTC datetime, got {value!r}")


def _require_canonical_utc_input(value: datetime, label: str) -> None:
    if value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise MultiStrategyInputError(
            f"{label} must be a timezone-aware UTC datetime, got {value!r}"
        )


def _validate_url(url: str) -> None:
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"NewsEvent.url must be http(s) with a host, got {url!r}")


class NewsEvent(BaseModel):
    """One normalized, provider-neutral news article identity. Carries no
    article body, no summary, and no provider sentiment."""

    model_config = {"frozen": True}

    event_id: str
    symbol: str
    provider: str
    source: str
    title: str
    url: str
    published_at: datetime
    fetched_at: datetime

    @model_validator(mode="after")
    def _check_invariants(self) -> NewsEvent:
        if self.provider != ALPHA_VANTAGE_NEWS_SENTIMENT:
            raise ValueError(f"unsupported news provider: {self.provider!r}")
        try:
            canonical_symbol = validate_symbol(self.symbol)
        except MarketDataError as exc:
            raise ValueError(str(exc)) from exc
        if self.symbol != canonical_symbol:
            raise ValueError(f"NewsEvent.symbol must be canonical, got {self.symbol!r}")
        if not self.source.strip():
            raise ValueError("NewsEvent.source must be non-empty after trim")
        if not self.title.strip():
            raise ValueError("NewsEvent.title must be non-empty after trim")
        _validate_url(self.url)
        _require_utc(self.published_at, "published_at")
        _require_utc(self.fetched_at, "fetched_at")
        expected_id = compute_event_id(
            symbol=self.symbol, url=self.url, published_at=self.published_at
        )
        if self.event_id != expected_id:
            raise ValueError("event_id does not match the canonical deterministic hash")
        return self


class NewsFetchResult(BaseModel):
    """Provider-availability result only -- never itself a BUY/SELL
    decision."""

    model_config = {"frozen": True}

    status: NewsRoutingStatus
    events: tuple[NewsEvent, ...]
    degradation_reason: str | None

    @model_validator(mode="after")
    def _check_invariants(self) -> NewsFetchResult:
        if self.status is NewsRoutingStatus.AVAILABLE:
            if self.degradation_reason is not None:
                raise ValueError("degradation_reason must be None when status is AVAILABLE")
        else:
            if self.events != ():
                raise ValueError("events must be empty when status is UNAVAILABLE")
            if not self.degradation_reason:
                raise ValueError("degradation_reason must be non-empty when status is UNAVAILABLE")
        return self


class NewsProvider(Protocol):
    def fetch_news(self, *, symbol: str, reference_time: datetime) -> tuple[NewsEvent, ...]: ...


class NewsService:
    """Converts a concrete `NewsProvider`'s success/failure into an explicit
    `NewsFetchResult`. Never raises to its own caller."""

    def __init__(self, provider: NewsProvider | None) -> None:
        self._provider = provider

    def fetch(self, *, symbol: str, reference_time: datetime) -> NewsFetchResult:
        if self._provider is None:
            return NewsFetchResult(
                status=NewsRoutingStatus.UNAVAILABLE,
                events=(),
                degradation_reason=NEWS_PROVIDER_NOT_CONFIGURED,
            )
        try:
            events = tuple(self._provider.fetch_news(symbol=symbol, reference_time=reference_time))
        except NewsProviderError as exc:
            return NewsFetchResult(
                status=NewsRoutingStatus.UNAVAILABLE, events=(), degradation_reason=exc.reason
            )
        except Exception:  # noqa: BLE001 - total safety net; never leak a raw exception
            return NewsFetchResult(
                status=NewsRoutingStatus.UNAVAILABLE,
                events=(),
                degradation_reason=NEWS_PROVIDER_UNAVAILABLE,
            )
        return NewsFetchResult(
            status=NewsRoutingStatus.AVAILABLE, events=events, degradation_reason=None
        )


class NewsEvidence(BaseModel):
    """Deterministic audit evidence for one NEWS evaluation. Never includes
    provider sentiment as directional evidence."""

    model_config = {"frozen": True}

    event: NewsEvent
    reaction_anchor_close_time: datetime | None
    reaction_anchor_close: Decimal | None
    news_reaction_return: Decimal | None


class NewsEvaluation(BaseModel):
    """The full result of one `evaluate_news()` call."""

    model_config = {"frozen": True}

    status: NewsRoutingStatus
    decision: StrategyDecision | None
    routing_context: NewsRoutingContext
    evidence: NewsEvidence | None
    unavailable_reason: str | None

    @model_validator(mode="after")
    def _check_invariants(self) -> NewsEvaluation:
        if self.status is NewsRoutingStatus.UNAVAILABLE:
            if self.decision is not None:
                raise ValueError("decision must be None when status is UNAVAILABLE")
            if self.evidence is not None:
                raise ValueError("evidence must be None when status is UNAVAILABLE")
            if not self.unavailable_reason:
                raise ValueError("unavailable_reason must be non-empty when status is UNAVAILABLE")
            if self.routing_context.status is not NewsRoutingStatus.UNAVAILABLE:
                raise ValueError("routing_context.status must be UNAVAILABLE")
            if self.routing_context.eligible_for_auto:
                raise ValueError("eligible_for_auto must be False when status is UNAVAILABLE")
            if self.routing_context.degradation_reason != self.unavailable_reason:
                raise ValueError("routing degradation reason must match unavailable_reason")
        else:
            if self.decision is None:
                raise ValueError("decision must be present when status is AVAILABLE")
            if self.unavailable_reason is not None:
                raise ValueError("unavailable_reason must be None when status is AVAILABLE")
            if self.routing_context.status is not NewsRoutingStatus.AVAILABLE:
                raise ValueError("routing_context.status must be AVAILABLE")
            if self.routing_context.degradation_reason is not None:
                raise ValueError(
                    "routing_context.degradation_reason must be None when status is AVAILABLE"
                )
        return self


def select_fresh_event(
    events: Sequence[NewsEvent], *, symbol: str, reference_time: datetime
) -> NewsEvent | None:
    """Deterministic, provider-array-order-independent selection: greatest
    `published_at` within the frozen lookback window, ties broken by the
    lexicographically smallest `event_id`."""
    window_start = reference_time - timedelta(seconds=NEWS_LOOKBACK_SECONDS)
    eligible = [
        event
        for event in events
        if event.symbol == symbol and window_start <= event.published_at <= reference_time
    ]
    if not eligible:
        return None
    latest_published_at = max(event.published_at for event in eligible)
    tied = [event for event in eligible if event.published_at == latest_published_at]
    return min(tied, key=lambda event: event.event_id)


def _news_decision(
    symbol: str,
    timeframe: str,
    open_time: datetime,
    direction: Direction,
    reasons: tuple[str, ...],
) -> StrategyDecision:
    return StrategyDecision(
        strategy_family=StrategyFamily.NEWS,
        strategy_version=NEWS_VERSION,
        feature_version=FEATURE_VERSION_V2,
        symbol=symbol,
        timeframe=timeframe,
        analysis_open_time=open_time,
        direction=direction,
        strategy_score=None,
        max_abs_strategy_score=None,
        signal_strength=None,
        confidence=None,
        contributions=(),
        quality_reasons=reasons,
    )


def _available_evaluation(
    decision: StrategyDecision, *, evidence: NewsEvidence | None
) -> NewsEvaluation:
    eligible_for_auto = decision.direction in (Direction.BUY, Direction.SELL)
    return NewsEvaluation(
        status=NewsRoutingStatus.AVAILABLE,
        decision=decision,
        routing_context=NewsRoutingContext(
            status=NewsRoutingStatus.AVAILABLE,
            eligible_for_auto=eligible_for_auto,
            degradation_reason=None,
        ),
        evidence=evidence,
        unavailable_reason=None,
    )


def _find_reaction_anchor(history: Sequence[Candle], published_at: datetime) -> Candle | None:
    """The latest trusted closed candle whose `close_time <= published_at`.
    Never a future candle."""
    candidates = [
        candle for candle in history if candle.is_closed and candle.close_time <= published_at
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda candle: candle.close_time)


def _news_direction(
    features: FeatureRow, news_reaction_return: Decimal
) -> tuple[Direction, tuple[str, ...]]:
    volume_confirmed = features.volume_zscore20 >= _DIRECTIONAL_VOLUME_THRESHOLD
    reaction_threshold = _REACTION_ATR_MULTIPLIER * Decimal(str(features.atr14_pct))
    reaction_confirmed = (
        news_reaction_return != 0 and abs(news_reaction_return) >= reaction_threshold
    )

    if volume_confirmed and reaction_confirmed:
        if news_reaction_return > 0:
            return Direction.BUY, ()
        return Direction.SELL, ()
    return Direction.NO_TRADE, (NEWS_WITHOUT_MARKET_REACTION_CONFIRMATION,)


def _validate_common_contract(features: FeatureRow) -> tuple[str, str]:
    if features.feature_version != FEATURE_VERSION_V2:
        raise MultiStrategyInputError(
            f"unsupported feature_version {features.feature_version!r}; "
            f"expected {FEATURE_VERSION_V2!r}"
        )
    try:
        canonical_symbol = validate_symbol(features.symbol)
        canonical_timeframe = validate_timeframe_v2(features.timeframe)
    except MarketDataError as exc:
        raise MultiStrategyInputError(str(exc)) from exc
    if features.symbol != canonical_symbol or features.timeframe != canonical_timeframe:
        raise MultiStrategyInputError(
            "NEWS evaluation input must use canonical v2 values "
            f"(got symbol={features.symbol!r}, timeframe={features.timeframe!r})"
        )
    if not features.is_ready:
        raise MultiStrategyInputError("evaluate_news requires a ready FeatureRow")
    return canonical_symbol, canonical_timeframe


def _validate_alignment(
    features: FeatureRow,
    analysis_candle: Candle,
    history: Sequence[Candle],
    reference_time: datetime,
) -> None:
    if features.symbol != analysis_candle.symbol or features.timeframe != analysis_candle.timeframe:
        raise MultiStrategyInputError("features/analysis_candle symbol or timeframe mismatch")
    if features.open_time != analysis_candle.open_time:
        raise MultiStrategyInputError("features/analysis_candle open_time mismatch")
    if not analysis_candle.is_closed:
        raise MultiStrategyInputError("analysis candle is not closed")

    _require_canonical_utc_input(features.open_time, "features.open_time")
    _require_canonical_utc_input(analysis_candle.open_time, "analysis_candle.open_time")
    _require_canonical_utc_input(analysis_candle.close_time, "analysis_candle.close_time")
    _require_canonical_utc_input(reference_time, "reference_time")

    for i, candle in enumerate(history):
        if candle.symbol != features.symbol or candle.timeframe != features.timeframe:
            raise MultiStrategyInputError(f"history[{i}] symbol/timeframe mismatch")
        _require_canonical_utc_input(candle.open_time, f"history[{i}].open_time")
        _require_canonical_utc_input(candle.close_time, f"history[{i}].close_time")

    if features.volume_zscore20 is None or not isfinite(features.volume_zscore20):
        raise MultiStrategyInputError(
            f"ready FeatureRow has invalid volume_zscore20: {features.volume_zscore20!r}"
        )
    if features.atr14_pct is None or not isfinite(features.atr14_pct):
        raise MultiStrategyInputError(
            f"ready FeatureRow has invalid atr14_pct: {features.atr14_pct!r}"
        )
    if features.atr14_pct < 0:
        raise MultiStrategyInputError(f"atr14_pct must be >= 0, got {features.atr14_pct}")


def evaluate_news(
    fetch_result: NewsFetchResult,
    features: FeatureRow,
    analysis_candle: Candle,
    history: Sequence[Candle],
    reference_time: datetime,
) -> NewsEvaluation:
    """Pure, deterministic NEWS evaluation. No network, no settings read, no
    Gemini, no provider sentiment. `history` must be a trusted chronological
    sequence of closed candles for the same symbol/timeframe."""
    symbol, timeframe = _validate_common_contract(features)
    _validate_alignment(features, analysis_candle, history, reference_time)

    if fetch_result.status is NewsRoutingStatus.UNAVAILABLE:
        reason = fetch_result.degradation_reason
        return NewsEvaluation(
            status=NewsRoutingStatus.UNAVAILABLE,
            decision=None,
            routing_context=NewsRoutingContext(
                status=NewsRoutingStatus.UNAVAILABLE,
                eligible_for_auto=False,
                degradation_reason=reason,
            ),
            evidence=None,
            unavailable_reason=reason,
        )

    event = select_fresh_event(fetch_result.events, symbol=symbol, reference_time=reference_time)
    if event is None:
        decision = _news_decision(
            symbol,
            timeframe,
            analysis_candle.open_time,
            Direction.NO_TRADE,
            (NO_FRESH_RELEVANT_NEWS,),
        )
        return _available_evaluation(decision, evidence=None)

    if event.published_at >= analysis_candle.close_time:
        decision = _news_decision(
            symbol,
            timeframe,
            analysis_candle.open_time,
            Direction.NO_TRADE,
            (NEWS_AWAITING_POST_PUBLICATION_CANDLE,),
        )
        evidence = NewsEvidence(
            event=event,
            reaction_anchor_close_time=None,
            reaction_anchor_close=None,
            news_reaction_return=None,
        )
        return _available_evaluation(decision, evidence=evidence)

    anchor = _find_reaction_anchor(history, event.published_at)
    if anchor is None:
        decision = _news_decision(
            symbol,
            timeframe,
            analysis_candle.open_time,
            Direction.NO_TRADE,
            (INSUFFICIENT_NEWS_REACTION_HISTORY,),
        )
        evidence = NewsEvidence(
            event=event,
            reaction_anchor_close_time=None,
            reaction_anchor_close=None,
            news_reaction_return=None,
        )
        return _available_evaluation(decision, evidence=evidence)

    news_reaction_return = analysis_candle.close / anchor.close - 1
    evidence = NewsEvidence(
        event=event,
        reaction_anchor_close_time=anchor.close_time,
        reaction_anchor_close=anchor.close,
        news_reaction_return=news_reaction_return,
    )

    direction, reasons = _news_direction(features, news_reaction_return)
    decision = _news_decision(symbol, timeframe, analysis_candle.open_time, direction, reasons)
    return _available_evaluation(decision, evidence=evidence)
