"""Frozen A3B2 constants and the provider-neutral `QuoteObservation` a
concrete provider produces, before any freshness policy is applied.

`QuoteObservation` is deliberately distinct from the accepted A3A
`app.analysis.ReferenceQuote` — it is an unvalidated-for-freshness,
provider-shaped intermediate value; only `ReferenceQuoteService` (see
`service.py`), after checking `REFERENCE_QUOTE_MAX_AGE_SECONDS`/
`REFERENCE_QUOTE_MAX_FUTURE_SKEW_SECONDS`, ever turns one into an
accepted `ReferenceQuote` via `build_reference_quote()`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

#: Stable source-identity constant for a Binance Spot last-trade
#: observation. This is a market reference price — the most recent
#: executed trade — never a guaranteed executable fill price, a bid/ask
#: quote, or a prediction.
BINANCE_SPOT_LAST_TRADE = "BINANCE_SPOT_LAST_TRADE"

#: Frozen A3B2 v0.1 operational freshness contract. A quote observation
#: older than this (relative to the server's own reference clock) is
#: treated as stale and discarded — never silently used anyway.
REFERENCE_QUOTE_MAX_AGE_SECONDS = 30

#: Frozen A3B2 v0.1 allowed exchange/server clock-skew tolerance. A quote
#: observation timestamped more than this far in the future (relative to
#: the server's own reference clock) is treated as unusable and
#: discarded.
REFERENCE_QUOTE_MAX_FUTURE_SKEW_SECONDS = 5


@dataclass(frozen=True)
class QuoteObservation:
    """A provider-reported last-trade observation, before freshness
    policy is applied. `as_of` is the exchange's own trade-event
    timestamp — never the time the server happened to receive the
    response."""

    symbol: str
    price: Decimal
    source: str
    as_of: datetime
