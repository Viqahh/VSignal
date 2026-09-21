"""A9C NEWS domain: symbol mapping, event identity, deterministic
selection, `NewsService` degradation, and the pure `evaluate_news()`
evaluator."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.multi_strategy.domain import NEWS_VERSION
from app.multi_strategy.news import (
    ALPHA_VANTAGE_NEWS_SENTIMENT,
    INSUFFICIENT_NEWS_REACTION_HISTORY,
    NEWS_AWAITING_POST_PUBLICATION_CANDLE,
    NEWS_LOOKBACK_SECONDS,
    NEWS_PROVIDER_NOT_CONFIGURED,
    NEWS_SYMBOL_MAP,
    NEWS_WITHOUT_MARKET_REACTION_CONFIRMATION,
    NO_FRESH_RELEVANT_NEWS,
    NewsEvent,
    NewsFetchResult,
    NewsProviderError,
    NewsRoutingStatus,
    NewsService,
    compute_event_id,
    evaluate_news,
    select_fresh_event,
)
from app.signals.models import Direction

from .helpers_a9c import make_candle, make_feature_row, make_news_event

REFERENCE_TIME = datetime(2024, 6, 1, 12, 0, tzinfo=UTC)


def test_symbol_mapping_exact():
    assert dict(NEWS_SYMBOL_MAP) == {
        "BTCUSDT": "CRYPTO:BTC",
        "ETHUSDT": "CRYPTO:ETH",
        "BNBUSDT": "CRYPTO:BNB",
        "SOLUSDT": "CRYPTO:SOL",
    }


def test_symbol_mapping_rejects_mutation():
    with pytest.raises(TypeError):
        NEWS_SYMBOL_MAP["BTCUSDT"] = "CRYPTO:XYZ"  # type: ignore[index]


def test_lookback_seconds_exact():
    assert NEWS_LOOKBACK_SECONDS == 21_600


def test_event_id_exact_deterministic_sha256():
    published_at = datetime(2024, 6, 1, 10, 0, 0, tzinfo=UTC)
    event_id = compute_event_id(
        symbol="BTCUSDT", url="https://example.com/a", published_at=published_at
    )
    assert event_id == compute_event_id(
        symbol="BTCUSDT", url="https://example.com/a", published_at=published_at
    )
    assert len(event_id) == 64
    int(event_id, 16)  # valid hex


def test_fetched_at_does_not_affect_event_id():
    published_at = datetime(2024, 6, 1, 10, 0, 0, tzinfo=UTC)
    event1 = make_news_event(published_at=published_at, fetched_at=published_at)
    event2 = make_news_event(published_at=published_at, fetched_at=published_at + timedelta(days=5))
    assert event1.event_id == event2.event_id


def test_url_and_published_at_normalization_changes_identity():
    published_at = datetime(2024, 6, 1, 10, 0, 0, tzinfo=UTC)
    base = compute_event_id(
        symbol="BTCUSDT", url="https://example.com/a", published_at=published_at
    )
    different_url = compute_event_id(
        symbol="BTCUSDT", url="https://example.com/b", published_at=published_at
    )
    different_time = compute_event_id(
        symbol="BTCUSDT",
        url="https://example.com/a",
        published_at=published_at + timedelta(seconds=1),
    )
    assert base != different_url
    assert base != different_time


def test_invalid_event_identity_rejected():
    published_at = datetime(2024, 6, 1, 10, 0, 0, tzinfo=UTC)
    with pytest.raises(ValidationError):
        NewsEvent(
            event_id="not-the-real-hash",
            symbol="BTCUSDT",
            provider=ALPHA_VANTAGE_NEWS_SENTIMENT,
            source="Reuters",
            title="t",
            url="https://example.com/a",
            published_at=published_at,
            fetched_at=published_at,
        )


def test_event_rejects_non_http_url():
    published_at = datetime(2024, 6, 1, 10, 0, 0, tzinfo=UTC)
    with pytest.raises(ValidationError):
        make_news_event(published_at=published_at, url="ftp://example.com/a")


@pytest.mark.parametrize("field", ["title", "source"])
def test_event_rejects_blank_required_field(field):
    published_at = datetime(2024, 6, 1, 10, 0, 0, tzinfo=UTC)
    kwargs = {"published_at": published_at, field: "   "}
    with pytest.raises(ValidationError):
        make_news_event(**kwargs)


# --------------------------------------------------------------------------- #
# select_fresh_event
# --------------------------------------------------------------------------- #


def test_fresh_window_lower_upper_bounds():
    lower = make_news_event(published_at=REFERENCE_TIME - timedelta(seconds=NEWS_LOOKBACK_SECONDS))
    upper = make_news_event(url="https://example.com/upper", published_at=REFERENCE_TIME)
    events = (lower, upper)
    selected = select_fresh_event(events, symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert selected.event_id == upper.event_id  # greatest published_at wins


def test_future_event_excluded():
    future = make_news_event(published_at=REFERENCE_TIME + timedelta(seconds=1))
    selected = select_fresh_event((future,), symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert selected is None


def test_too_old_event_excluded():
    too_old = make_news_event(
        published_at=REFERENCE_TIME - timedelta(seconds=NEWS_LOOKBACK_SECONDS + 1)
    )
    selected = select_fresh_event((too_old,), symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert selected is None


def test_latest_published_event_selected():
    older = make_news_event(
        url="https://example.com/older", published_at=REFERENCE_TIME - timedelta(hours=2)
    )
    newer = make_news_event(
        url="https://example.com/newer", published_at=REFERENCE_TIME - timedelta(hours=1)
    )
    selected = select_fresh_event((older, newer), symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert selected.event_id == newer.event_id


def test_tie_breaks_to_smallest_event_id():
    published_at = REFERENCE_TIME - timedelta(hours=1)
    a = make_news_event(url="https://example.com/a", published_at=published_at)
    b = make_news_event(url="https://example.com/b", published_at=published_at)
    expected = min(a, b, key=lambda e: e.event_id)
    selected = select_fresh_event((a, b), symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert selected.event_id == expected.event_id


def test_provider_array_order_never_changes_selection():
    published_at = REFERENCE_TIME - timedelta(hours=1)
    a = make_news_event(url="https://example.com/a", published_at=published_at)
    b = make_news_event(url="https://example.com/b", published_at=published_at)
    forward = select_fresh_event((a, b), symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    backward = select_fresh_event((b, a), symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert forward.event_id == backward.event_id


def test_symbol_filter_excludes_other_symbols():
    other = make_news_event(
        symbol="ETHUSDT",
        url="https://example.com/eth",
        published_at=REFERENCE_TIME - timedelta(hours=1),
    )
    selected = select_fresh_event((other,), symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert selected is None


# --------------------------------------------------------------------------- #
# NewsService
# --------------------------------------------------------------------------- #


def test_news_service_no_provider_is_not_configured():
    service = NewsService(provider=None)
    result = service.fetch(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert result.status is NewsRoutingStatus.UNAVAILABLE
    assert result.degradation_reason == NEWS_PROVIDER_NOT_CONFIGURED
    assert result.events == ()


class _FakeProvider:
    def __init__(self, *, events=(), error: Exception | None = None):
        self._events = events
        self._error = error

    def fetch_news(self, *, symbol, reference_time):
        if self._error is not None:
            raise self._error
        return self._events


def test_news_service_successful_call_is_available():
    event = make_news_event(published_at=REFERENCE_TIME - timedelta(hours=1))
    service = NewsService(provider=_FakeProvider(events=(event,)))
    result = service.fetch(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert result.status is NewsRoutingStatus.AVAILABLE
    assert result.events == (event,)


def test_news_service_converts_provider_error_to_degradation():
    service = NewsService(
        provider=_FakeProvider(error=NewsProviderError("boom", reason="NEWS_PROVIDER_RATE_LIMITED"))
    )
    result = service.fetch(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert result.status is NewsRoutingStatus.UNAVAILABLE
    assert result.degradation_reason == "NEWS_PROVIDER_RATE_LIMITED"


def test_news_service_converts_unexpected_exception_to_unavailable():
    service = NewsService(provider=_FakeProvider(error=RuntimeError("boom")))
    result = service.fetch(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert result.status is NewsRoutingStatus.UNAVAILABLE


# --------------------------------------------------------------------------- #
# evaluate_news
# --------------------------------------------------------------------------- #


def _unavailable_result(reason="NEWS_PROVIDER_UNAVAILABLE") -> NewsFetchResult:
    return NewsFetchResult(
        status=NewsRoutingStatus.UNAVAILABLE, events=(), degradation_reason=reason
    )


def test_provider_unavailable_yields_no_decision():
    candle = make_candle(open_time=REFERENCE_TIME - timedelta(hours=1))
    features = make_feature_row(open_time=candle.open_time)
    evaluation = evaluate_news(_unavailable_result(), features, candle, [candle], REFERENCE_TIME)
    assert evaluation.status is NewsRoutingStatus.UNAVAILABLE
    assert evaluation.decision is None
    assert evaluation.unavailable_reason == "NEWS_PROVIDER_UNAVAILABLE"
    assert evaluation.routing_context.eligible_for_auto is False


def test_no_fresh_relevant_news():
    candle = make_candle(open_time=REFERENCE_TIME - timedelta(hours=1))
    features = make_feature_row(open_time=candle.open_time)
    empty = NewsFetchResult(status=NewsRoutingStatus.AVAILABLE, events=(), degradation_reason=None)
    evaluation = evaluate_news(empty, features, candle, [candle], candle.close_time)
    assert evaluation.status is NewsRoutingStatus.AVAILABLE
    assert evaluation.decision.direction is Direction.NO_TRADE
    assert evaluation.decision.quality_reasons == (NO_FRESH_RELEVANT_NEWS,)
    assert evaluation.decision.strategy_family.value == "NEWS"
    assert evaluation.decision.strategy_version == NEWS_VERSION
    assert evaluation.decision.strategy_score is None
    assert evaluation.decision.signal_strength is None
    assert evaluation.decision.confidence is None
    assert evaluation.evidence is None


def test_published_at_equal_to_close_time_awaits_candle():
    candle = make_candle(open_time=REFERENCE_TIME - timedelta(hours=1))
    features = make_feature_row(open_time=candle.open_time)
    event = make_news_event(published_at=candle.close_time)
    fetch = NewsFetchResult(
        status=NewsRoutingStatus.AVAILABLE, events=(event,), degradation_reason=None
    )
    evaluation = evaluate_news(fetch, features, candle, [candle], candle.close_time)
    assert evaluation.decision.quality_reasons == (NEWS_AWAITING_POST_PUBLICATION_CANDLE,)
    assert evaluation.evidence.event.event_id == event.event_id
    assert evaluation.evidence.news_reaction_return is None


def test_published_at_after_close_awaits_candle():
    candle = make_candle(open_time=REFERENCE_TIME - timedelta(hours=1))
    features = make_feature_row(open_time=candle.open_time)
    event = make_news_event(published_at=candle.close_time + timedelta(seconds=1))
    fetch = NewsFetchResult(
        status=NewsRoutingStatus.AVAILABLE, events=(event,), degradation_reason=None
    )
    evaluation = evaluate_news(
        fetch, features, candle, [candle], candle.close_time + timedelta(seconds=1)
    )
    assert evaluation.decision.quality_reasons == (NEWS_AWAITING_POST_PUBLICATION_CANDLE,)


def test_no_anchor_insufficient_history():
    candle = make_candle(open_time=REFERENCE_TIME)
    features = make_feature_row(open_time=candle.open_time)
    # published_at is before candle.close_time but no history candle closes
    # before it either.
    event = make_news_event(published_at=candle.open_time)
    fetch = NewsFetchResult(
        status=NewsRoutingStatus.AVAILABLE, events=(event,), degradation_reason=None
    )
    evaluation = evaluate_news(fetch, features, candle, [candle], candle.close_time)
    assert evaluation.decision.quality_reasons == (INSUFFICIENT_NEWS_REACTION_HISTORY,)
    assert evaluation.evidence.reaction_anchor_close_time is None


def _reaction_case(*, reaction_return: Decimal, volume_zscore20: float, atr14_pct: float):
    anchor = make_candle(open_time=REFERENCE_TIME - timedelta(hours=1), close="100")
    analysis_candle = make_candle(
        open_time=REFERENCE_TIME, close=str(Decimal("100") * (1 + reaction_return))
    )
    features = make_feature_row(
        open_time=analysis_candle.open_time, volume_zscore20=volume_zscore20, atr14_pct=atr14_pct
    )
    event = make_news_event(published_at=anchor.close_time)
    fetch = NewsFetchResult(
        status=NewsRoutingStatus.AVAILABLE, events=(event,), degradation_reason=None
    )
    history = [anchor, analysis_candle]
    return evaluate_news(fetch, features, analysis_candle, history, analysis_candle.close_time)


def test_anchor_selection_uses_latest_close_before_published_at():
    older = make_candle(open_time=REFERENCE_TIME - timedelta(hours=2), close="90")
    newer_anchor = make_candle(open_time=REFERENCE_TIME - timedelta(hours=1), close="100")
    analysis_candle = make_candle(open_time=REFERENCE_TIME, close="103")
    features = make_feature_row(
        open_time=analysis_candle.open_time, volume_zscore20=2.0, atr14_pct=0.01
    )
    event = make_news_event(published_at=newer_anchor.close_time)
    fetch = NewsFetchResult(
        status=NewsRoutingStatus.AVAILABLE, events=(event,), degradation_reason=None
    )
    evaluation = evaluate_news(
        fetch,
        features,
        analysis_candle,
        [older, newer_anchor, analysis_candle],
        analysis_candle.close_time,
    )
    assert evaluation.evidence.reaction_anchor_close == newer_anchor.close
    assert (
        evaluation.evidence.news_reaction_return == analysis_candle.close / newer_anchor.close - 1
    )


def test_positive_confirmed_reaction_is_buy():
    evaluation = _reaction_case(
        reaction_return=Decimal("0.03"), volume_zscore20=2.0, atr14_pct=0.01
    )
    assert evaluation.decision.direction is Direction.BUY
    assert evaluation.decision.quality_reasons == ()
    assert evaluation.routing_context.eligible_for_auto is True


def test_negative_confirmed_reaction_is_sell():
    evaluation = _reaction_case(
        reaction_return=Decimal("-0.03"), volume_zscore20=2.0, atr14_pct=0.01
    )
    assert evaluation.decision.direction is Direction.SELL
    assert evaluation.routing_context.eligible_for_auto is True


def test_insufficient_volume_is_no_trade():
    evaluation = _reaction_case(
        reaction_return=Decimal("0.03"), volume_zscore20=0.5, atr14_pct=0.01
    )
    assert evaluation.decision.direction is Direction.NO_TRADE
    assert evaluation.decision.quality_reasons == (NEWS_WITHOUT_MARKET_REACTION_CONFIRMATION,)
    assert evaluation.routing_context.eligible_for_auto is False


def test_reaction_below_atr_threshold_is_no_trade():
    evaluation = _reaction_case(
        reaction_return=Decimal("0.001"), volume_zscore20=2.0, atr14_pct=0.01
    )
    assert evaluation.decision.direction is Direction.NO_TRADE
    assert evaluation.decision.quality_reasons == (NEWS_WITHOUT_MARKET_REACTION_CONFIRMATION,)


def test_zero_reaction_is_no_trade():
    evaluation = _reaction_case(reaction_return=Decimal("0"), volume_zscore20=5.0, atr14_pct=0.0)
    assert evaluation.decision.direction is Direction.NO_TRADE
    assert evaluation.decision.quality_reasons == (NEWS_WITHOUT_MARKET_REACTION_CONFIRMATION,)


def test_news_decision_always_scoreless():
    for reaction, vz, atr in [
        (Decimal("0.03"), 2.0, 0.01),
        (Decimal("0"), 2.0, 0.01),
    ]:
        evaluation = _reaction_case(reaction_return=reaction, volume_zscore20=vz, atr14_pct=atr)
        assert evaluation.decision.strategy_score is None
        assert evaluation.decision.max_abs_strategy_score is None
        assert evaluation.decision.signal_strength is None
        assert evaluation.decision.confidence is None


def test_provider_sentiment_never_influences_direction():
    """`NewsEvent` has no sentiment field at all -- there is nothing for a
    provider sentiment value to influence. This test documents that
    invariant structurally: the model accepts no such field."""
    assert "sentiment" not in NewsEvent.model_fields
