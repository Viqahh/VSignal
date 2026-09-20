"""A3B2 product-policy layer: freshness/clock-skew validation and
construction of the accepted A3A `ReferenceQuote`, decoupled from the
concrete provider.

`ReferenceQuoteService.fetch_reference_quote()` never raises to its
caller — every failure mode (provider unavailable/rate-limited/invalid,
a stale or future-skewed observation, or any other unexpected error)
degrades to `None`. This is deliberate: a missing, stale, rate-limited,
or invalid reference quote must never destroy deterministic Technical
Analysis. The analysis HTTP boundary always calls
`build_analysis_snapshot(candles, reference_quote=<this result>)`
regardless of which branch is taken.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from app.analysis import InvalidReferenceQuoteError, ReferenceQuote, build_reference_quote
from app.market_data.errors import MarketDataError
from app.market_data.symbols import validate_symbol

from .errors import ReferenceQuoteError, ReferenceQuoteInvalid, ReferenceQuoteStale
from .models import (
    REFERENCE_QUOTE_MAX_AGE_SECONDS,
    REFERENCE_QUOTE_MAX_FUTURE_SKEW_SECONDS,
    QuoteObservation,
)
from .provider import ReferenceQuoteProvider


def check_freshness(observation: QuoteObservation, reference_time: datetime) -> None:
    """Frozen A3B2 v0.1 freshness contract, evaluated against the same
    injectable server clock the analysis HTTP flow already uses.
    `observation.as_of` is never rewritten — only compared. Raises
    `ReferenceQuoteStale` for an observation too old or too far in the
    future; raises `ReferenceQuoteInvalid` if either timestamp is not
    exact UTC (defensive — the provider/clock are both expected to
    already produce exact UTC). Raises nothing when fresh."""
    if observation.as_of.utcoffset() != timedelta(0):
        raise ReferenceQuoteInvalid("reference-quote observation timestamp is not exact UTC")
    if reference_time.utcoffset() != timedelta(0):
        raise ReferenceQuoteInvalid("reference_time is not exact UTC")

    max_future_skew = timedelta(seconds=REFERENCE_QUOTE_MAX_FUTURE_SKEW_SECONDS)
    if observation.as_of > reference_time + max_future_skew:
        raise ReferenceQuoteStale(
            "Binance trade time is too far in the future relative to the "
            "server reference time"
        )

    age = reference_time - observation.as_of
    max_age = timedelta(seconds=REFERENCE_QUOTE_MAX_AGE_SECONDS)
    if age > max_age:
        raise ReferenceQuoteStale(f"Binance reference-quote observation is stale (age={age})")


class ReferenceQuoteService:
    def __init__(self, provider: ReferenceQuoteProvider) -> None:
        self._provider = provider

    def fetch_reference_quote(
        self, *, symbol: str, reference_time: datetime
    ) -> ReferenceQuote | None:
        """Return a trusted, fresh `ReferenceQuote` for `symbol`, or
        `None` if no usable one could be obtained right now. Never
        raises.

        This service owns the provider-neutral symbol-integrity
        boundary: the requested `symbol` is canonicalized *before* the
        provider is ever called (so an unsupported symbol never causes
        provider traffic), and a provider observation is trusted only
        when its own `symbol` exactly matches the canonical requested
        symbol. A provider-neutral implementation could otherwise
        (accidentally or maliciously) return an observation for a
        different, individually-valid supported symbol; silently
        accepting that would let a quote for the wrong instrument reach
        risk evaluation. Such a mismatch is unusable provider data, not
        a request error — it degrades to `None` exactly like any other
        provider fault, never propagating a mismatched symbol into A3A.
        """
        try:
            canonical_symbol = validate_symbol(symbol)
            observation = self._provider.fetch_latest(canonical_symbol)
            if observation.symbol != canonical_symbol:
                raise ReferenceQuoteInvalid(
                    "reference-quote observation symbol does not match the "
                    "requested symbol"
                )
            check_freshness(observation, reference_time)
            return build_reference_quote(
                canonical_symbol,
                observation.price,
                source=observation.source,
                as_of=observation.as_of,
            )
        except (ReferenceQuoteError, InvalidReferenceQuoteError, MarketDataError):
            return None
        except Exception:  # noqa: BLE001 - intentional total safety net; see module docstring
            return None
