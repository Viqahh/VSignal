"""Shared A9C (NEWS / risk-v0.3 / analysis-v0.3) test builders.

Not a test module itself (no ``test_`` prefix, not collected by pytest).
Reuses the accepted A9B ``conftest.make_feature_row`` unmodified and adds
candle/news-event/`StrategyDecision` builders A9C's own tests need.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from app.market_data.models import Candle
from app.multi_strategy.domain import STRATEGY_VERSIONS, StrategyFamily
from app.multi_strategy.models import MAX_ABS_STRATEGY_SCORE, StrategyDecision
from app.multi_strategy.news import ALPHA_VANTAGE_NEWS_SENTIMENT, NewsEvent, compute_event_id
from app.signals.models import Direction
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2
from app.trading_modes.features import FEATURE_VERSION_V2

from .conftest import OPEN_TIME, make_feature_row

__all__ = [
    "OPEN_TIME",
    "make_feature_row",
    "make_candle",
    "make_history",
    "make_news_event",
    "make_strategy_decision",
    "aligned_v3",
]


def make_candle(
    *,
    open_time: datetime = OPEN_TIME,
    close: str | Decimal = "100",
    symbol: str = "BTCUSDT",
    timeframe: str = "H1",
    is_closed: bool = True,
    fetched_at: datetime | None = None,
) -> Candle:
    interval = timedelta(seconds=TIMEFRAME_SECONDS_V2.get(timeframe, 3600))
    close_dec = close if isinstance(close, Decimal) else Decimal(str(close))
    return Candle(
        symbol=symbol,
        timeframe=timeframe,
        open_time=open_time,
        close_time=open_time + interval - timedelta(milliseconds=1),
        open=Decimal("100"),
        high=max(close_dec, Decimal("100")) * Decimal("1.01"),
        low=min(close_dec, Decimal("100")) * Decimal("0.99"),
        close=close_dec,
        volume=Decimal("10"),
        quote_volume=Decimal("1000"),
        trade_count=5,
        is_closed=is_closed,
        fetched_at=fetched_at or (open_time + timedelta(days=1)),
    )


def make_history(
    n: int,
    *,
    start: datetime = OPEN_TIME - timedelta(hours=10),
    symbol: str = "BTCUSDT",
    timeframe: str = "H1",
    close: str | Decimal = "100",
) -> list[Candle]:
    interval = timedelta(seconds=TIMEFRAME_SECONDS_V2.get(timeframe, 3600))
    return [
        make_candle(open_time=start + interval * i, close=close, symbol=symbol, timeframe=timeframe)
        for i in range(n)
    ]


def make_news_event(
    *,
    symbol: str = "BTCUSDT",
    url: str = "https://example.com/article",
    title: str = "Test headline",
    source: str = "Reuters",
    published_at: datetime,
    fetched_at: datetime | None = None,
) -> NewsEvent:
    event_id = compute_event_id(symbol=symbol, url=url, published_at=published_at)
    return NewsEvent(
        event_id=event_id,
        symbol=symbol,
        provider=ALPHA_VANTAGE_NEWS_SENTIMENT,
        source=source,
        title=title,
        url=url,
        published_at=published_at,
        fetched_at=fetched_at or published_at,
    )


def make_strategy_decision(
    direction: Direction,
    *,
    family: StrategyFamily = StrategyFamily.TREND_FOLLOWING,
    symbol: str = "BTCUSDT",
    timeframe: str = "H1",
    open_time: datetime = OPEN_TIME,
) -> StrategyDecision:
    """A directly-constructed `StrategyDecision`, not run through a real
    evaluator -- mirrors `tests/trading_modes/helpers_a8c.make_signal_v2`'s
    role for risk-v0.3 tests, which only need a *valid* decision shape, not
    real scoring."""
    version = STRATEGY_VERSIONS[family]
    if family is StrategyFamily.NEWS:
        score = None
        max_abs = None
        strength = None
    else:
        max_abs = MAX_ABS_STRATEGY_SCORE[family]
        if direction is Direction.BUY:
            score = max_abs
        elif direction is Direction.SELL:
            score = -max_abs
        else:
            score = 0
        strength = abs(score) * 100 // max_abs
    reasons = () if direction is not Direction.NO_TRADE else ("SCORE_BELOW_BUY_SELL_THRESHOLD",)
    return StrategyDecision(
        strategy_family=family,
        strategy_version=version,
        feature_version=FEATURE_VERSION_V2,
        symbol=symbol,
        timeframe=timeframe,
        analysis_open_time=open_time,
        direction=direction,
        strategy_score=score,
        max_abs_strategy_score=max_abs,
        signal_strength=strength,
        confidence=None,
        contributions=(),
        quality_reasons=reasons,
    )


def aligned_v3(
    direction: Direction,
    *,
    family: StrategyFamily = StrategyFamily.TREND_FOLLOWING,
    atr14: float | None = 4.0,
    structure_low20: float | None = 99.0,
    structure_high20: float | None = 101.0,
    close: str | Decimal = "100",
    is_ready: bool = True,
    timeframe: str = "H1",
):
    decision = make_strategy_decision(direction, family=family, timeframe=timeframe)
    features = make_feature_row(
        atr14=atr14,
        structure_low20=structure_low20,
        structure_high20=structure_high20,
        is_ready=is_ready,
        timeframe=timeframe,
    )
    candle = make_candle(close=close, timeframe=timeframe)
    return decision, features, candle
