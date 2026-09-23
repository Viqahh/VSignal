"""Non-candle cross-asset market data types (D159).

A provider's output is not automatically a candle. Forcing everything
into ``CrossAssetCandle`` is how a single daily *value* becomes a bar with
``open == high == low == close`` -- a fabricated OHLC shape that looks
analysable and is not. Three concepts therefore stay distinct:

1. ``CrossAssetCandle`` (accepted, frozen in ``providers``) -- a real
   open/high/low/close series, suitable for technical analysis.
2. ``ProviderQuote`` -- one current or reference price. Not a candle, not
   historical evidence, and never a bar of any timeframe.
3. ``ReferenceSeriesPoint`` -- a date plus one value or close, such as a
   published WTI daily benchmark. Not OHLC, because the provider did not
   supply OHLC.
4. ``DailyOhlcBar`` (D160) -- genuine end-of-day OHLC keyed by a
   **session date**. Real OHLC, but no intraday instant: the provider
   states a trading date, not a moment. It is deliberately *not* a
   ``CrossAssetCandle``, because becoming one would require inventing an
   ``open_time`` -- the same mistake D157 closed for Twelve Data's D1.

None of these carries a fabricated volume, and the two price-only types
cannot be silently widened into a candle: they have no OHLC fields to
widen into.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, PlainSerializer, model_validator

from .domain import CANONICAL_INSTRUMENTS, VolumeSemantics

__all__ = [
    "QuoteKind",
    "ProviderQuote",
    "ReferenceSeriesPoint",
    "DailyOhlcBar",
]

DecimalStr = Annotated[Decimal, PlainSerializer(str, return_type=str, when_used="json")]


class QuoteKind(StrEnum):
    """What a single price actually is."""

    #: A current or near-current exchange/reference rate.
    SPOT = "SPOT"
    #: A published daily benchmark or settlement value.
    DAILY_BENCHMARK = "DAILY_BENCHMARK"


class ProviderQuote(BaseModel):
    """One price, with no pretence of being a bar."""

    model_config = {"frozen": True}

    provider: str
    instrument: str
    kind: QuoteKind
    price: DecimalStr
    #: When the provider says the price was observed, as aware UTC --
    #: ``None`` when the provider gave no timestamp, or gave one whose
    #: timezone semantics are not established. An absent observation time
    #: is honest; a guessed one silently mislabels the price.
    as_of: datetime | None = None

    @model_validator(mode="after")
    def _check(self) -> ProviderQuote:
        if self.instrument not in CANONICAL_INSTRUMENTS:
            raise ValueError(f"instrument '{self.instrument}' is not canonical")
        if not self.price.is_finite() or self.price <= 0:
            raise ValueError("price must be a finite positive decimal")
        if self.as_of is not None:
            if self.as_of.tzinfo is None or self.as_of.utcoffset() is None:
                raise ValueError("as_of must be timezone-aware when present")
            if self.as_of.utcoffset() != timedelta(0):
                raise ValueError("as_of must be normalized to UTC")
        return self


class ReferenceSeriesPoint(BaseModel):
    """A date and one value from a published reference series.

    Deliberately a **date**, not a datetime: a daily benchmark has no
    verified intraday instant, and inventing a UTC time for it would be
    the same mistake as inventing a D1 candle timestamp.
    """

    model_config = {"frozen": True}

    provider: str
    instrument: str
    observed_on: date
    value: DecimalStr

    @model_validator(mode="after")
    def _check(self) -> ReferenceSeriesPoint:
        if self.instrument not in CANONICAL_INSTRUMENTS:
            raise ValueError(f"instrument '{self.instrument}' is not canonical")
        if not self.value.is_finite() or self.value <= 0:
            raise ValueError("value must be a finite positive decimal")
        return self


class DailyOhlcBar(BaseModel):
    """Genuine end-of-day OHLC, keyed by a session date (D160).

    The distinction from ``CrossAssetCandle`` is the *timestamp*, not the
    prices. A cash-index EOD row carries real open/high/low/close but only
    a trading date: the session's open and close instants depend on the
    exchange's calendar, holidays and any half-day schedule, none of which
    VSignal has frozen. Forcing that date into ``open_time`` would invent
    an instant -- exactly what D157 refused to do for Twelve Data's D1 --
    so the honest type keeps the date and nothing more.

    This is a real ``D1_CANDLES`` capability. It simply does not require
    an intraday instant to be one.
    """

    model_config = {"frozen": True}

    provider: str
    instrument: str
    session_date: date
    open: DecimalStr
    high: DecimalStr
    low: DecimalStr
    close: DecimalStr
    volume: DecimalStr | None = None

    @model_validator(mode="after")
    def _check(self) -> DailyOhlcBar:
        spec = CANONICAL_INSTRUMENTS.get(self.instrument)
        if spec is None:
            raise ValueError(f"instrument '{self.instrument}' is not canonical")

        for name in ("open", "high", "low", "close"):
            value: Decimal = getattr(self, name)
            if not value.is_finite():
                raise ValueError(f"{name} must be a finite decimal")

        if self.high < self.low:
            raise ValueError("high < low")
        if not (self.low <= self.open <= self.high):
            raise ValueError("open outside [low, high]")
        if not (self.low <= self.close <= self.high):
            raise ValueError("close outside [low, high]")

        if self.volume is not None:
            if spec.volume_semantics is VolumeSemantics.NO_EXCHANGE_VOLUME:
                raise ValueError(
                    f"'{self.instrument}' has no consolidated exchange volume; "
                    "volume must be None"
                )
            if not self.volume.is_finite() or self.volume < 0:
                raise ValueError("volume must be a finite, non-negative decimal")
        return self
