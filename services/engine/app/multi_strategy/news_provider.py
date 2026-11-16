"""The one concrete A9C NEWS provider: Alpha Vantage `NEWS_SENTIMENT`.

Uses the already-installed `httpx` (no new dependency), mirroring the
accepted `app.reference_quotes.binance.BinanceReferenceQuoteProvider`
pattern: one bounded timeout, no retries, every transport/status/payload
failure maps to a stable `NewsProviderError` with a sanitized `reason` --
never a raw response body, provider message, API key, or traceback.

The client's `symbol`/`reference_time` are the only caller inputs; the
Alpha Vantage ticker, API key, and request window are entirely
server-owned (`news.NEWS_SYMBOL_MAP`, an injected API key, and the frozen
`news.NEWS_LOOKBACK_SECONDS`).
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

import httpx
from pydantic import ValidationError

from app.market_data.symbols import validate_symbol

from .news import (
    ALPHA_VANTAGE_NEWS_SENTIMENT,
    NEWS_LOOKBACK_SECONDS,
    NEWS_PROVIDER_INVALID_RESPONSE,
    NEWS_PROVIDER_RATE_LIMITED,
    NEWS_PROVIDER_UNAVAILABLE,
    NEWS_SYMBOL_MAP,
    NewsEvent,
    NewsProviderError,
    compute_event_id,
)

__all__ = ["AlphaVantageNewsProvider"]

_TIME_FORMAT = "%Y%m%dT%H%M"
_TIME_PUBLISHED_FORMAT = "%Y%m%dT%H%M%S"

#: Alpha Vantage refuses under HTTP 200 with a short message instead of a
#: feed. These are the keys it uses and the quota wordings it puts in them
#: -- the same markers the accepted cross-asset adapter matches
#: (`app.cross_asset.alpha_vantage`), restated here rather than imported so
#: neither package depends on the other. Matched case-insensitively against
#: the vendor's short message only; the body never leaves `_raise_for_inband_refusal`.
_INBAND_REFUSAL_KEYS = ("Note", "Information", "Error Message")
_RATE_LIMIT_MARKERS = ("rate limit", "call frequency", "higher api call volume")

logger = logging.getLogger("vsignal.news_provider")

#: The failure classes a `NEWS_PROVIDER_*` reason code cannot tell apart.
#: `NEWS_PROVIDER_UNAVAILABLE` alone is reached by a timeout, a transport
#: error, an HTTP 5xx, any other non-200, and a non-quota in-band refusal
#: -- five operator facts with different remedies (wait, check egress,
#: wait, check the request, check the key). The reason code is a public
#: contract and does not change; this names the class in the server log
#: so an operator can tell which one happened.
_FAILURE_TIMEOUT = "TIMEOUT"
_FAILURE_TRANSPORT = "TRANSPORT_ERROR"
_FAILURE_HTTP_STATUS = "HTTP_STATUS"
_FAILURE_INBAND_REFUSAL = "INBAND_REFUSAL"
_FAILURE_INVALID_RESPONSE = "INVALID_RESPONSE"


def _log_failure(failure_class: str, *, detail: str) -> None:
    """Log the failure class and one bounded, non-sensitive discriminator.

    `detail` is only ever a value this module produced from its own closed
    sets -- an HTTP status code, an exception *type* name, one of the
    vendor's three refusal key names, or a fixed payload-shape label. The
    vendor's message, the response body, the request URL, the query
    parameters and the API key are never passed here and never logged,
    which is the same guarantee `NewsProviderError`'s public `reason`
    already makes.
    """
    logger.warning(
        "news_provider_failure provider=%s class=%s detail=%s",
        ALPHA_VANTAGE_NEWS_SENTIMENT,
        failure_class,
        detail,
    )


class AlphaVantageNewsProvider:
    """Stateless per instance beyond the shared `httpx.Client` -- no
    mutable per-request state."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        client: httpx.Client | None = None,
        timeout: float = 10.0,
    ) -> None:
        self._url = base_url
        self._api_key = api_key
        self._owns_client = client is None
        self._client = client or httpx.Client(timeout=timeout)

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> AlphaVantageNewsProvider:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def fetch_news(self, *, symbol: str, reference_time: datetime) -> tuple[NewsEvent, ...]:
        canonical_symbol = validate_symbol(symbol)
        ticker = NEWS_SYMBOL_MAP.get(canonical_symbol)
        if ticker is None:
            raise NewsProviderError(
                f"no NEWS ticker mapping for symbol {canonical_symbol!r}",
                reason=NEWS_PROVIDER_INVALID_RESPONSE,
            )
        if reference_time.tzinfo is None or reference_time.utcoffset() != timedelta(0):
            raise NewsProviderError(
                "reference_time must be timezone-aware UTC", reason=NEWS_PROVIDER_INVALID_RESPONSE
            )

        time_from = reference_time - timedelta(seconds=NEWS_LOOKBACK_SECONDS)
        params = {
            "function": "NEWS_SENTIMENT",
            "tickers": ticker,
            "time_from": time_from.strftime(_TIME_FORMAT),
            "time_to": reference_time.strftime(_TIME_FORMAT),
            "sort": "LATEST",
            "limit": 50,
            "apikey": self._api_key,
        }

        try:
            response = self._client.get(self._url, params=params)
        except httpx.TimeoutException as exc:
            _log_failure(_FAILURE_TIMEOUT, detail=type(exc).__name__)
            raise NewsProviderError(
                "Alpha Vantage request timed out", reason=NEWS_PROVIDER_UNAVAILABLE
            ) from exc
        except httpx.HTTPError as exc:
            _log_failure(_FAILURE_TRANSPORT, detail=type(exc).__name__)
            raise NewsProviderError(
                f"Alpha Vantage request failed: {type(exc).__name__}",
                reason=NEWS_PROVIDER_UNAVAILABLE,
            ) from exc

        status = response.status_code
        if status == 429:
            _log_failure(_FAILURE_HTTP_STATUS, detail=str(status))
            raise NewsProviderError(
                f"Alpha Vantage rate limited (HTTP {status})", reason=NEWS_PROVIDER_RATE_LIMITED
            )
        if status >= 500:
            _log_failure(_FAILURE_HTTP_STATUS, detail=str(status))
            raise NewsProviderError(
                f"Alpha Vantage server error (HTTP {status})", reason=NEWS_PROVIDER_UNAVAILABLE
            )
        if status != 200:
            _log_failure(_FAILURE_HTTP_STATUS, detail=str(status))
            raise NewsProviderError(
                f"unexpected Alpha Vantage status (HTTP {status})",
                reason=NEWS_PROVIDER_UNAVAILABLE,
            )

        try:
            payload = response.json()
        except ValueError as exc:
            _log_failure(_FAILURE_INVALID_RESPONSE, detail="not_json")
            raise NewsProviderError(
                "Alpha Vantage response was not valid JSON", reason=NEWS_PROVIDER_INVALID_RESPONSE
            ) from exc

        if not isinstance(payload, dict):
            _log_failure(_FAILURE_INVALID_RESPONSE, detail="payload_not_object")
            raise NewsProviderError(
                "Alpha Vantage payload is not an object", reason=NEWS_PROVIDER_INVALID_RESPONSE
            )
        _raise_for_inband_refusal(payload)

        feed = payload.get("feed")
        if not isinstance(feed, list):
            _log_failure(_FAILURE_INVALID_RESPONSE, detail="feed_missing")
            raise NewsProviderError(
                "Alpha Vantage payload missing a 'feed' array",
                reason=NEWS_PROVIDER_INVALID_RESPONSE,
            )
        if not feed:
            return ()

        events_by_id: dict[str, NewsEvent] = {}
        for item in feed:
            event = _normalize_item(item, canonical_symbol, reference_time)
            if event is None:
                continue
            existing = events_by_id.get(event.event_id)
            if existing is None or (event.source, event.title, event.url) < (
                existing.source,
                existing.title,
                existing.url,
            ):
                events_by_id[event.event_id] = event

        if not events_by_id:
            _log_failure(_FAILURE_INVALID_RESPONSE, detail="no_normalizable_items")
            raise NewsProviderError(
                "Alpha Vantage feed contained no normalizable items",
                reason=NEWS_PROVIDER_INVALID_RESPONSE,
            )

        return tuple(
            sorted(events_by_id.values(), key=lambda event: (event.published_at, event.event_id))
        )


def _raise_for_inband_refusal(payload: dict[str, object]) -> None:
    """Classify an HTTP 200 in-band refusal into a stable reason code.

    The daily request quota is spent in-band: Alpha Vantage answers 200
    with a quota message under `Information` (the legacy per-minute
    carrier is `Note`) and no `feed`. Reporting that as
    `NEWS_PROVIDER_UNAVAILABLE` makes an exhausted quota indistinguishable
    from a provider outage, which are different operator facts with
    different remedies, so the vendor's own wording decides. Only the
    short message is inspected and only the reason code leaves this
    function -- never the body, which may be echoed vendor input.
    """
    for key in _INBAND_REFUSAL_KEYS:
        if key not in payload:
            continue
        # The key's presence is the refusal -- as before this classification
        # existed -- so an empty or non-string message still fails closed
        # instead of falling through to the `feed` parser. The message only
        # chooses between the two degradation classes.
        message = payload.get(key)
        lowered = message.lower() if isinstance(message, str) else ""
        if key == "Note" or any(marker in lowered for marker in _RATE_LIMIT_MARKERS):
            _log_failure(_FAILURE_INBAND_REFUSAL, detail=f"{key}/rate_limited")
            raise NewsProviderError(
                f"Alpha Vantage rate-limited the request in-band ({key})",
                reason=NEWS_PROVIDER_RATE_LIMITED,
            )
        _log_failure(_FAILURE_INBAND_REFUSAL, detail=f"{key}/not_quota")
        raise NewsProviderError(
            f"Alpha Vantage refused the request in-band ({key})",
            reason=NEWS_PROVIDER_UNAVAILABLE,
        )


def _parse_time_published(raw: str) -> datetime | None:
    try:
        parsed = datetime.strptime(raw, _TIME_PUBLISHED_FORMAT)
    except ValueError:
        return None
    return parsed.replace(tzinfo=UTC)


def _normalize_item(item: object, symbol: str, fetched_at: datetime) -> NewsEvent | None:
    """Normalize one Alpha Vantage feed item using only its authoritative
    source fields (`title`/`url`/`source`/`time_published`). Never consumes
    sentiment fields. Returns `None` for any malformed item -- provider
    array order and position never become authoritative. `fetched_at` is
    the caller's own authoritative `reference_time` -- never an
    independent wall-clock call -- so every normalized event from one
    fetch is fully deterministic under an injected clock."""
    if not isinstance(item, dict):
        return None
    title = item.get("title")
    url = item.get("url")
    source = item.get("source")
    time_published = item.get("time_published")
    if not isinstance(title, str) or not title.strip():
        return None
    if not isinstance(url, str) or not url.strip():
        return None
    if not isinstance(source, str) or not source.strip():
        return None
    if not isinstance(time_published, str):
        return None

    published_at = _parse_time_published(time_published)
    if published_at is None:
        return None

    event_id = compute_event_id(symbol=symbol, url=url, published_at=published_at)
    try:
        return NewsEvent(
            event_id=event_id,
            symbol=symbol,
            provider=ALPHA_VANTAGE_NEWS_SENTIMENT,
            source=source,
            title=title,
            url=url,
            published_at=published_at,
            fetched_at=fetched_at,
        )
    except ValidationError:
        return None
