"""A3B2 — Concrete Authoritative ReferenceQuote Integration.

A new, sibling Option-A product-track package providing a real,
server-owned reference price for A3B1's analysis endpoint — a Binance
Spot last-executed-trade observation, subject to a frozen freshness/
clock-skew contract, turned into the accepted A3A `ReferenceQuote` only
when usable. Never modifies the frozen legacy
`app.market_data`/`app.market_data.binance` surface. No FastAPI import,
no persistence, no research import, no Gemini/AI dependency — see
`docs/A3B2_REFERENCE_QUOTE.md`.
"""

from .binance import BinanceReferenceQuoteProvider
from .errors import (
    ReferenceQuoteError,
    ReferenceQuoteInvalid,
    ReferenceQuoteRateLimited,
    ReferenceQuoteStale,
    ReferenceQuoteUnavailable,
)
from .models import (
    BINANCE_SPOT_LAST_TRADE,
    REFERENCE_QUOTE_MAX_AGE_SECONDS,
    REFERENCE_QUOTE_MAX_FUTURE_SKEW_SECONDS,
    QuoteObservation,
)
from .provider import ReferenceQuoteProvider
from .service import ReferenceQuoteService, check_freshness

__all__ = [
    "BINANCE_SPOT_LAST_TRADE",
    "REFERENCE_QUOTE_MAX_AGE_SECONDS",
    "REFERENCE_QUOTE_MAX_FUTURE_SKEW_SECONDS",
    "BinanceReferenceQuoteProvider",
    "QuoteObservation",
    "ReferenceQuoteError",
    "ReferenceQuoteInvalid",
    "ReferenceQuoteProvider",
    "ReferenceQuoteRateLimited",
    "ReferenceQuoteService",
    "ReferenceQuoteStale",
    "ReferenceQuoteUnavailable",
    "check_freshness",
]
