"""`ReferenceQuoteService.fetch_reference_quote()`: never raises to its
caller, and constructs the accepted A3A `ReferenceQuote` (via
`build_reference_quote`) only for a fresh, valid observation.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.reference_quotes.errors import (
    ReferenceQuoteInvalid,
    ReferenceQuoteRateLimited,
    ReferenceQuoteUnavailable,
)
from app.reference_quotes.models import BINANCE_SPOT_LAST_TRADE, QuoteObservation
from app.reference_quotes.service import ReferenceQuoteService

REFERENCE_TIME = datetime(2024, 6, 1, 12, 0, 0, tzinfo=UTC)


class _FakeProvider:
    def __init__(self, *, result=None, error=None):
        self.result = result
        self.error = error
        self.calls: list[str] = []

    def fetch_latest(self, symbol: str):
        self.calls.append(symbol)
        if self.error is not None:
            raise self.error
        return self.result


class _ExplodingProvider:
    """An intentionally misbehaving provider raising a raw, unexpected
    exception — never one of the sanitized `ReferenceQuoteError`
    subclasses — to prove the service's total safety net."""

    def fetch_latest(self, symbol: str):
        raise RuntimeError("boom: leaked internal detail")


def _observation(as_of: datetime, price: str = "65432.1") -> QuoteObservation:
    return QuoteObservation(
        symbol="BTCUSDT", price=Decimal(price), source=BINANCE_SPOT_LAST_TRADE, as_of=as_of
    )


def test_valid_fresh_observation_becomes_accepted_reference_quote():
    provider = _FakeProvider(result=_observation(REFERENCE_TIME))
    service = ReferenceQuoteService(provider)
    quote = service.fetch_reference_quote(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert quote is not None
    assert quote.symbol == "BTCUSDT"
    assert quote.price == Decimal("65432.1")
    assert quote.source == BINANCE_SPOT_LAST_TRADE
    assert quote.as_of == REFERENCE_TIME
    assert provider.calls == ["BTCUSDT"]


def test_provider_unavailable_degrades_to_none():
    provider = _FakeProvider(error=ReferenceQuoteUnavailable("down"))
    service = ReferenceQuoteService(provider)
    assert service.fetch_reference_quote(symbol="BTCUSDT", reference_time=REFERENCE_TIME) is None


def test_provider_rate_limited_degrades_to_none():
    provider = _FakeProvider(error=ReferenceQuoteRateLimited("429"))
    service = ReferenceQuoteService(provider)
    assert service.fetch_reference_quote(symbol="BTCUSDT", reference_time=REFERENCE_TIME) is None


def test_provider_invalid_degrades_to_none():
    provider = _FakeProvider(error=ReferenceQuoteInvalid("bad payload"))
    service = ReferenceQuoteService(provider)
    assert service.fetch_reference_quote(symbol="BTCUSDT", reference_time=REFERENCE_TIME) is None


def test_stale_observation_degrades_to_none():
    stale = _observation(REFERENCE_TIME - timedelta(seconds=31))
    provider = _FakeProvider(result=stale)
    service = ReferenceQuoteService(provider)
    assert service.fetch_reference_quote(symbol="BTCUSDT", reference_time=REFERENCE_TIME) is None


def test_future_skewed_observation_degrades_to_none():
    future = _observation(REFERENCE_TIME + timedelta(seconds=6))
    provider = _FakeProvider(result=future)
    service = ReferenceQuoteService(provider)
    assert service.fetch_reference_quote(symbol="BTCUSDT", reference_time=REFERENCE_TIME) is None


def test_unexpected_provider_exception_degrades_to_none_not_raises():
    service = ReferenceQuoteService(_ExplodingProvider())
    result = service.fetch_reference_quote(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert result is None


def test_non_positive_price_observation_degrades_to_none():
    """Defensive: even if a provider somehow returned an invalid
    observation without raising, `build_reference_quote()`'s own
    validation still catches it and the service still returns `None`."""
    bad = QuoteObservation(
        symbol="BTCUSDT", price=Decimal("-1"), source=BINANCE_SPOT_LAST_TRADE, as_of=REFERENCE_TIME
    )
    provider = _FakeProvider(result=bad)
    service = ReferenceQuoteService(provider)
    assert service.fetch_reference_quote(symbol="BTCUSDT", reference_time=REFERENCE_TIME) is None


# --- symbol-integrity boundary (external-review hardening, D90) -----------


def test_lowercase_whitespace_symbol_is_canonicalized_before_provider_call():
    provider = _FakeProvider(result=_observation(REFERENCE_TIME))
    service = ReferenceQuoteService(provider)
    quote = service.fetch_reference_quote(symbol=" btcusdt ", reference_time=REFERENCE_TIME)
    assert quote is not None
    assert quote.symbol == "BTCUSDT"
    # The provider must receive the already-canonicalized symbol, never
    # the raw client-shaped input.
    assert provider.calls == ["BTCUSDT"]


def test_unsupported_symbol_never_invokes_provider():
    provider = _FakeProvider(result=_observation(REFERENCE_TIME))
    service = ReferenceQuoteService(provider)
    result = service.fetch_reference_quote(symbol="DOGEUSDT", reference_time=REFERENCE_TIME)
    assert result is None
    assert provider.calls == []


def test_observation_matching_requested_canonical_symbol_is_accepted():
    provider = _FakeProvider(result=_observation(REFERENCE_TIME))
    service = ReferenceQuoteService(provider)
    quote = service.fetch_reference_quote(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert quote is not None
    assert quote.symbol == "BTCUSDT"


def test_observation_with_another_supported_symbol_degrades_to_none():
    """A provider-neutral implementation could (accidentally or
    maliciously) return an observation for a different, individually
    valid supported symbol. That must never be silently accepted or
    normalized -- it is unusable provider data and must degrade exactly
    like any other provider fault."""
    mismatched = QuoteObservation(
        symbol="ETHUSDT",
        price=Decimal("65432.1"),
        source=BINANCE_SPOT_LAST_TRADE,
        as_of=REFERENCE_TIME,
    )
    provider = _FakeProvider(result=mismatched)
    service = ReferenceQuoteService(provider)
    result = service.fetch_reference_quote(symbol="BTCUSDT", reference_time=REFERENCE_TIME)
    assert result is None


def test_provider_receives_canonical_symbol_exactly():
    provider = _FakeProvider(result=_observation(REFERENCE_TIME))
    service = ReferenceQuoteService(provider)
    service.fetch_reference_quote(symbol="btcusdt", reference_time=REFERENCE_TIME)
    assert provider.calls == ["BTCUSDT"]
