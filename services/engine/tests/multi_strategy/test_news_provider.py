"""`AlphaVantageNewsProvider`: exact request contract, response handling,
and malformed-item resilience. No live Alpha Vantage -- every test uses
`httpx.MockTransport`."""

from __future__ import annotations

import inspect
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app.multi_strategy import news_provider as news_provider_module
from app.multi_strategy.news import (
    NEWS_PROVIDER_INVALID_RESPONSE,
    NEWS_PROVIDER_RATE_LIMITED,
    NEWS_PROVIDER_UNAVAILABLE,
    NewsProviderError,
)
from app.multi_strategy.news_provider import AlphaVantageNewsProvider

BASE_URL = "https://www.alphavantage.co/query"
REFERENCE_TIME = datetime(2024, 6, 1, 12, 0, tzinfo=UTC)


def _provider(handler) -> AlphaVantageNewsProvider:
    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    return AlphaVantageNewsProvider(BASE_URL, "test-api-key", client=client)


def _feed_response(feed: list[dict]) -> httpx.Response:
    return httpx.Response(200, json={"feed": feed})


def test_exact_request_query_contract():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        return _feed_response([])

    provider = _provider(handler)
    provider.fetch_news(symbol="BTCUSDT", reference_time=REFERENCE_TIME)

    parsed = urlparse(captured["url"])
    assert f"{parsed.scheme}://{parsed.netloc}{parsed.path}" == BASE_URL
    qs = parse_qs(parsed.query)
    assert qs["function"] == ["NEWS_SENTIMENT"]
    assert qs["tickers"] == ["CRYPTO:BTC"]
    assert qs["sort"] == ["LATEST"]
    assert qs["limit"] == ["50"]
    assert qs["apikey"] == ["test-api-key"]
    assert qs["time_from"] == ["20240601T0600"]
    assert qs["time_to"] == ["20240601T1200"]


def test_empty_feed_is_available_zero_events():
    provider = _provider(lambda request: _feed_response([]))
    events = provider.fetch_news(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert events == ()


def test_valid_feed_parses_into_events():
    feed = [
        {
            "title": "Bitcoin rallies",
            "url": "https://example.com/a",
            "source": "Reuters",
            "time_published": "20240601T100000",
            "overall_sentiment_score": 0.9,
        }
    ]
    provider = _provider(lambda request: _feed_response(feed))
    events = provider.fetch_news(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert len(events) == 1
    assert events[0].title == "Bitcoin rallies"
    assert events[0].published_at == datetime(2024, 6, 1, 10, 0, 0, tzinfo=UTC)


def test_http_429_is_rate_limited():
    provider = _provider(lambda request: httpx.Response(429, json={}))
    with pytest.raises(NewsProviderError) as exc_info:
        provider.fetch_news(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert exc_info.value.reason == NEWS_PROVIDER_RATE_LIMITED


def test_http_5xx_is_unavailable():
    provider = _provider(lambda request: httpx.Response(500, json={}))
    with pytest.raises(NewsProviderError) as exc_info:
        provider.fetch_news(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert exc_info.value.reason == NEWS_PROVIDER_UNAVAILABLE


def test_bad_json_is_invalid_response():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not json")

    provider = _provider(handler)
    with pytest.raises(NewsProviderError) as exc_info:
        provider.fetch_news(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert exc_info.value.reason == NEWS_PROVIDER_INVALID_RESPONSE


def test_top_level_note_is_rate_limited():
    provider = _provider(lambda request: httpx.Response(200, json={"Note": "quota exceeded"}))
    with pytest.raises(NewsProviderError) as exc_info:
        provider.fetch_news(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert exc_info.value.reason == NEWS_PROVIDER_RATE_LIMITED
    assert "quota exceeded" not in str(exc_info.value)


def test_top_level_information_is_unavailable():
    provider = _provider(lambda request: httpx.Response(200, json={"Information": "maintenance"}))
    with pytest.raises(NewsProviderError) as exc_info:
        provider.fetch_news(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert exc_info.value.reason == NEWS_PROVIDER_UNAVAILABLE
    assert "maintenance" not in str(exc_info.value)


def test_information_quota_message_is_rate_limited():
    """The daily request quota is refused in-band under HTTP 200 with the
    vendor's rate-limit wording in `Information`. Classifying that as
    UNAVAILABLE made an exhausted quota look like a provider outage."""
    body = {
        "Information": (
            "Thank you for using Alpha Vantage! Our standard API rate limit is "
            "25 requests per day."
        )
    }
    provider = _provider(lambda request: httpx.Response(200, json=body))
    with pytest.raises(NewsProviderError) as exc_info:
        provider.fetch_news(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert exc_info.value.reason == NEWS_PROVIDER_RATE_LIMITED
    assert "25 requests per day" not in str(exc_info.value)


@pytest.mark.parametrize(
    "marker",
    ["rate limit", "call frequency", "higher API call volume"],
)
def test_inband_quota_markers_are_rate_limited(marker):
    body = {"Error Message": f"please upgrade: {marker} reached"}
    provider = _provider(lambda request: httpx.Response(200, json=body))
    with pytest.raises(NewsProviderError) as exc_info:
        provider.fetch_news(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert exc_info.value.reason == NEWS_PROVIDER_RATE_LIMITED


def test_inband_refusal_key_fails_closed_without_a_usable_message():
    """The key's presence is the refusal. An empty or non-string message
    must not fall through to the feed parser."""
    body = {"Information": "", "feed": [{"title": "x", "url": "https://e.com/a",
            "source": "S", "time_published": "20240601T100000"}]}
    provider = _provider(lambda request: httpx.Response(200, json=body))
    with pytest.raises(NewsProviderError) as exc_info:
        provider.fetch_news(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert exc_info.value.reason == NEWS_PROVIDER_UNAVAILABLE


def test_inband_refusal_never_echoes_the_vendor_body():
    secret_ish = "apikey=SHOULD-NOT-APPEAR rate limit"
    provider = _provider(
        lambda request: httpx.Response(200, json={"Information": secret_ish})
    )
    with pytest.raises(NewsProviderError) as exc_info:
        provider.fetch_news(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert "SHOULD-NOT-APPEAR" not in str(exc_info.value)


def test_top_level_error_message_is_unavailable():
    provider = _provider(lambda request: httpx.Response(200, json={"Error Message": "bad request"}))
    with pytest.raises(NewsProviderError) as exc_info:
        provider.fetch_news(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert exc_info.value.reason == NEWS_PROVIDER_UNAVAILABLE
    assert "bad request" not in str(exc_info.value)


def test_missing_feed_is_invalid_response():
    provider = _provider(lambda request: httpx.Response(200, json={}))
    with pytest.raises(NewsProviderError) as exc_info:
        provider.fetch_news(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert exc_info.value.reason == NEWS_PROVIDER_INVALID_RESPONSE


def test_non_list_feed_is_invalid_response():
    provider = _provider(lambda request: httpx.Response(200, json={"feed": "not-a-list"}))
    with pytest.raises(NewsProviderError) as exc_info:
        provider.fetch_news(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert exc_info.value.reason == NEWS_PROVIDER_INVALID_RESPONSE


def test_all_malformed_non_empty_feed_is_invalid_response():
    feed = [{"title": "no other fields"}, {"url": "https://example.com/x"}]
    provider = _provider(lambda request: _feed_response(feed))
    with pytest.raises(NewsProviderError) as exc_info:
        provider.fetch_news(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert exc_info.value.reason == NEWS_PROVIDER_INVALID_RESPONSE


def test_one_malformed_one_valid_item_yields_deterministic_valid_event():
    feed = [
        {"title": "broken"},  # missing url/source/time_published
        {
            "title": "Valid headline",
            "url": "https://example.com/valid",
            "source": "Bloomberg",
            "time_published": "20240601T093000",
        },
    ]
    provider = _provider(lambda request: _feed_response(feed))
    events = provider.fetch_news(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert len(events) == 1
    assert events[0].title == "Valid headline"


def test_time_published_parsed_as_exact_utc():
    feed = [
        {
            "title": "t",
            "url": "https://example.com/a",
            "source": "Reuters",
            "time_published": "20240601T235959",
        }
    ]
    provider = _provider(lambda request: _feed_response(feed))
    events = provider.fetch_news(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert events[0].published_at == datetime(2024, 6, 1, 23, 59, 59, tzinfo=UTC)
    assert events[0].published_at.tzinfo is UTC


def test_duplicate_event_ids_resolve_deterministically():
    published = "20240601T093000"
    feed = [
        {
            "title": "Z headline",
            "url": "https://example.com/dup",
            "source": "Z",
            "time_published": published,
        },
        {
            "title": "A headline",
            "url": "https://example.com/dup",
            "source": "A",
            "time_published": published,
        },
    ]
    provider = _provider(lambda request: _feed_response(feed))
    events_forward = provider.fetch_news(symbol="BTCUSDT", reference_time=REFERENCE_TIME)

    reversed_feed = list(reversed(feed))
    provider2 = _provider(lambda request: _feed_response(reversed_feed))
    events_backward = provider2.fetch_news(symbol="BTCUSDT", reference_time=REFERENCE_TIME)

    assert len(events_forward) == 1
    assert events_forward[0].source == "A"  # stable lexical tuple (source, title, url) wins
    assert events_forward[0].source == events_backward[0].source
    # The FULL selected event payload -- not merely the winning source --
    # must be identical regardless of provider array order, including
    # fetched_at (now the injected reference_time, never a wall clock).
    assert events_forward[0].model_dump() == events_backward[0].model_dump()


def test_fetched_at_equals_injected_reference_time():
    """D124: `NewsEvent.fetched_at` must equal the caller's own
    `reference_time` -- the provider must never call an independent wall
    clock."""
    feed = [
        {
            "title": "t",
            "url": "https://example.com/a",
            "source": "Reuters",
            "time_published": "20240601T093000",
        }
    ]
    provider = _provider(lambda request: _feed_response(feed))
    events = provider.fetch_news(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert len(events) == 1
    assert events[0].fetched_at == REFERENCE_TIME


def test_repeated_fetch_with_same_response_is_fully_deterministic():
    """Two independent fetches of the same provider response with the
    same injected `reference_time` must produce the exact same complete
    normalized `NewsEvent` payload -- not merely the same `event_id`."""
    feed = [
        {
            "title": "Bitcoin rallies",
            "url": "https://example.com/a",
            "source": "Reuters",
            "time_published": "20240601T100000",
        }
    ]
    provider1 = _provider(lambda request: _feed_response(feed))
    events1 = provider1.fetch_news(symbol="BTCUSDT", reference_time=REFERENCE_TIME)

    provider2 = _provider(lambda request: _feed_response(feed))
    events2 = provider2.fetch_news(symbol="BTCUSDT", reference_time=REFERENCE_TIME)

    assert len(events1) == len(events2) == 1
    assert events1[0].model_dump() == events2[0].model_dump()


def test_news_provider_module_has_no_wall_clock_call():
    """Behavioral proof above already shows determinism; this narrow
    source-level assertion additionally guards against a future
    regression reintroducing an independent `datetime.now()` call."""
    source = inspect.getsource(news_provider_module)
    assert "datetime.now(" not in source


def test_no_raw_provider_message_or_api_key_leaked():
    provider = _provider(
        lambda request: httpx.Response(200, json={"Error Message": "super-secret-detail"})
    )
    with pytest.raises(NewsProviderError) as exc_info:
        provider.fetch_news(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    message = str(exc_info.value)
    assert "super-secret-detail" not in message
    assert "test-api-key" not in message
