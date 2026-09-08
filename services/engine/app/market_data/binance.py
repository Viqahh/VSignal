"""Binance Spot public REST market-data provider.

Only ``GET /api/v3/klines`` is used. It is public data and needs no API key.
The base URL is configurable so tests can point at a mock transport.

HTTP behaviour is deliberately small: one bounded timeout, no retries, and
every transport/status failure is mapped to a ``MarketDataError``.
"""

from __future__ import annotations

import httpx

from .errors import (
    MarketDataInvalid,
    MarketDataUnavailable,
    ProviderRateLimited,
)

_KLINES_PATH = "/api/v3/klines"


class BinanceSpotProvider:
    #: Binance Spot klines hard page cap.
    MAX_PAGE_SIZE = 1000
    #: Absolute safety cap on pages per history fetch (the service also bounds
    #: the requested range, so real fetches use far fewer).
    MAX_PAGES = 1000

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

    def __enter__(self) -> BinanceSpotProvider:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    # -- single page --------------------------------------------------------

    def _get_page(
        self, *, symbol: str, interval: str, start_ms: int, end_ms: int
    ) -> list:
        params = {
            "symbol": symbol,
            "interval": interval,
            "startTime": start_ms,
            "endTime": end_ms,
            "limit": self.MAX_PAGE_SIZE,
        }
        try:
            response = self._client.get(_KLINES_PATH, params=params)
        except httpx.TimeoutException as exc:
            raise MarketDataUnavailable("Binance request timed out") from exc
        except httpx.HTTPError as exc:
            raise MarketDataUnavailable(
                f"Binance request failed: {type(exc).__name__}"
            ) from exc

        status = response.status_code
        if status in (429, 418):
            raise ProviderRateLimited(f"Binance rate limited (HTTP {status})")
        if status >= 500:
            raise MarketDataUnavailable(f"Binance server error (HTTP {status})")
        if status != 200:
            raise MarketDataUnavailable(f"unexpected Binance status (HTTP {status})")

        try:
            payload = response.json()
        except ValueError as exc:
            raise MarketDataInvalid("Binance response was not valid JSON") from exc
        if not isinstance(payload, list):
            raise MarketDataInvalid(
                f"Binance klines payload is not an array: {type(payload).__name__}"
            )
        return payload

    # -- paginated history ------------------------------------------------

    def fetch_klines(
        self, *, symbol: str, interval: str, start_ms: int, end_ms: int, interval_ms: int
    ) -> list[list]:
        """Fetch raw kline rows for ``[start_ms, end_ms)`` (end exclusive).

        Pages advance chronologically from the last candle without repeating it,
        deduplicate defensively on open time, stop on an empty or partial page,
        and can never loop forever. Rows are returned sorted oldest -> newest.
        """
        rows: list[list] = []
        seen: set[int] = set()
        cursor = start_ms
        pages = 0

        while cursor < end_ms:
            if pages >= self.MAX_PAGES:
                raise MarketDataUnavailable("Binance pagination exceeded safety limit")
            page = self._get_page(
                symbol=symbol, interval=interval, start_ms=cursor, end_ms=end_ms
            )
            pages += 1
            if not page:
                break

            for row in page:
                if not isinstance(row, (list, tuple)) or not row:
                    raise MarketDataInvalid("Binance kline row is empty or not an array")
                open_time = row[0]
                if isinstance(open_time, bool) or not isinstance(open_time, int):
                    raise MarketDataInvalid(
                        f"Binance kline open time is not an integer: {open_time!r}"
                    )
                if open_time >= end_ms or open_time in seen:
                    continue
                seen.add(open_time)
                rows.append(list(row))

            next_cursor = page[-1][0] + interval_ms
            if next_cursor <= cursor:
                break
            cursor = next_cursor
            if len(page) < self.MAX_PAGE_SIZE:
                break

        rows.sort(key=lambda r: r[0])
        return rows
