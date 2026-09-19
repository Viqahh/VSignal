"""Shared helpers for A3B2 reference-quote provider/service tests.

All tests are deterministic: fixed reference times and an
`httpx.MockTransport` in place of the network. Nothing here touches
Binance.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

import httpx

REFERENCE_TIME = datetime(2024, 6, 1, 12, 0, 0, tzinfo=UTC)


def make_client(
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    base_url: str = "http://mock.binance",
) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler), base_url=base_url)


def trade_item(
    *,
    price: str = "65432.10000000",
    time_ms: int = 1704110400123,
    trade_id: int = 1,
    qty: str = "0.00100000",
    quote_qty: str = "65.43210000",
    is_buyer_maker: bool = True,
) -> dict:
    """One Binance Spot `GET /api/v3/trades` item in the real shape."""
    return {
        "id": trade_id,
        "price": price,
        "qty": qty,
        "quoteQty": quote_qty,
        "time": time_ms,
        "isBuyerMaker": is_buyer_maker,
        "isBestMatch": True,
    }


def static_handler(rows: list, status_code: int = 200):
    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, json=rows)

    return _handler
