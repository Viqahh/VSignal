"""Provider-neutral reference-quote boundary — the only contract
`ReferenceQuoteService` depends on. Mirrors the shape of A2's own
`ChartVisionProvider`/A1's `ExplanationProvider` protocols: one
provider-neutral method, no vendor SDK type crossing into this
interface.
"""

from __future__ import annotations

from typing import Protocol

from .models import QuoteObservation


class ReferenceQuoteProvider(Protocol):
    def fetch_latest(self, symbol: str) -> QuoteObservation:
        """Return the latest executed-trade observation for `symbol`.
        Raises a `ReferenceQuoteError` subclass (see `errors.py`) on any
        transport, status, or payload failure — never returns a
        fabricated or partial observation."""
        ...
