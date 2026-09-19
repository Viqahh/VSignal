"""Binance Spot public REST last-trade reference-quote provider.

Only `GET /api/v3/trades?symbol=<symbol>&limit=1` is used — public data,
no API key. This is a new Option-A product-track capability and a
sibling to (not a modification of) the frozen legacy
`app.market_data.binance.BinanceSpotProvider`, which remains part of the
refined historical research surface (`docs/DECISIONS.md` D87) and is
never touched here.

`GET /api/v3/ticker/price` is deliberately not used: its response has no
trade-event timestamp, and A3B2's freshness contract requires the actual
Binance trade time, not a synthetic server-receipt time.

HTTP behaviour is deliberately small: one bounded timeout, no retries;
every transport/status/payload failure maps to a stable, sanitized
`ReferenceQuoteError` subclass — never a raw response body, `repr()`, or
traceback.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

import httpx

from .errors import ReferenceQuoteInvalid, ReferenceQuoteRateLimited, ReferenceQuoteUnavailable
from .models import BINANCE_SPOT_LAST_TRADE, QuoteObservation

_TRADES_PATH = "/api/v3/trades"

#: Binance millisecond-epoch trade times far outside this range cannot be
#: real trade timestamps; reject them explicitly rather than let
#: `datetime.fromtimestamp` raise an unsanitized platform-specific error.
_MIN_TRADE_TIME_MS = 0
_MAX_TRADE_TIME_MS = 10_000_000_000_000  # year ~2286, generous upper bound


class BinanceReferenceQuoteProvider:
    """Stateless per instance beyond the shared `httpx.Client` — no
    mutable per-request state, so concurrent `fetch_latest()` calls never
    interfere with each other."""

    def __init__(
        self,
        base_url: str,
        *,
        client: httpx.Client | None = None,
        timeout: float = 10.0,
    ) -> None:
        self._owns_client = client is None
        self._client = client or httpx.Client(base_url=base_url, timeout=timeout)

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> BinanceReferenceQuoteProvider:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def fetch_latest(self, symbol: str) -> QuoteObservation:
        params = {"symbol": symbol, "limit": 1}
        try:
            response = self._client.get(_TRADES_PATH, params=params)
        except httpx.TimeoutException as exc:
            raise ReferenceQuoteUnavailable(
                "Binance reference-quote request timed out"
            ) from exc
        except httpx.HTTPError as exc:
            raise ReferenceQuoteUnavailable(
                f"Binance reference-quote request failed: {type(exc).__name__}"
            ) from exc

        status = response.status_code
        if status in (429, 418):
            raise ReferenceQuoteRateLimited(f"Binance rate limited (HTTP {status})")
        if status >= 500:
            raise ReferenceQuoteUnavailable(f"Binance server error (HTTP {status})")
        if status != 200:
            raise ReferenceQuoteUnavailable(f"unexpected Binance status (HTTP {status})")

        try:
            payload = response.json()
        except ValueError as exc:
            raise ReferenceQuoteInvalid(
                "Binance reference-quote response was not valid JSON"
            ) from exc

        if not isinstance(payload, list):
            raise ReferenceQuoteInvalid(
                f"Binance trades payload is not an array: {type(payload).__name__}"
            )
        if not payload:
            raise ReferenceQuoteInvalid("Binance trades payload is empty")

        item = payload[0]
        if not isinstance(item, dict):
            raise ReferenceQuoteInvalid("Binance trade item is not an object")

        price = _parse_price(item.get("price"))
        as_of = _parse_trade_time(item.get("time"))

        return QuoteObservation(
            symbol=symbol, price=price, source=BINANCE_SPOT_LAST_TRADE, as_of=as_of
        )


def _parse_price(raw: object) -> Decimal:
    if not isinstance(raw, str):
        raise ReferenceQuoteInvalid("Binance trade price is missing or not a string")
    try:
        price = Decimal(raw)
    except InvalidOperation as exc:
        raise ReferenceQuoteInvalid("Binance trade price is not a valid decimal") from exc
    if not price.is_finite() or price <= 0:
        raise ReferenceQuoteInvalid(f"Binance trade price must be finite and > 0, got {raw!r}")
    return price


def _parse_trade_time(raw: object) -> datetime:
    # `bool` is a subclass of `int` in Python — reject it explicitly
    # before the `isinstance(raw, int)` check would otherwise accept it.
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise ReferenceQuoteInvalid(
            "Binance trade time is missing or not an integer millisecond epoch"
        )
    if raw < _MIN_TRADE_TIME_MS or raw > _MAX_TRADE_TIME_MS:
        raise ReferenceQuoteInvalid(f"Binance trade time is out of range: {raw!r}")
    try:
        return datetime.fromtimestamp(raw / 1000, tz=UTC)
    except (OverflowError, OSError, ValueError) as exc:
        raise ReferenceQuoteInvalid(f"Binance trade time is out of range: {raw!r}") from exc
