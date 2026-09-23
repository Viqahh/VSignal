"""Provider-neutral cross-asset market-data boundary.

Three things live here and nothing else:

1. ``CrossAssetCandle`` -- the normalized DTO every adapter must produce.
   Prices are ``Decimal``, timestamps are timezone-aware UTC, and
   ``volume`` is ``None`` whenever no consolidated exchange volume exists.
2. ``CrossAssetProvider`` -- the ``Protocol`` an adapter satisfies. The
   catalog and the API depend on this, never on a concrete vendor.
3. The frozen provider *mapping*: which vendor, if any, is responsible for
   an instrument and under which vendor ticker.

**Unresolved mappings are explicit.** An instrument with no verified
vendor ticker is represented as ``ProviderMapping(provider=None,
provider_ticker=None)`` and fails closed. It is never guessed, never
aliased onto a similar-looking ticker, and -- for indices -- never
silently substituted with a tracking ETF: an S&P 500 index level and an
SPY share price are different instruments, and presenting one as the
other would be fabricated data.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Annotated, Protocol, runtime_checkable

from pydantic import BaseModel, PlainSerializer, field_validator

from .domain import CANONICAL_INSTRUMENTS, AssetClass, validate_instrument
from .errors import CrossAssetDataInvalid

__all__ = [
    "CrossAssetProviderId",
    "CrossAssetDataStatus",
    "ProviderMapping",
    "PROVIDER_MAPPINGS",
    "provider_mapping_for",
    "CrossAssetCandle",
    "CrossAssetProvider",
]

DecimalStr = Annotated[Decimal, PlainSerializer(str, return_type=str, when_used="json")]


class CrossAssetProviderId(StrEnum):
    """Vendors this boundary knows about. Membership here is *not* an
    entitlement claim -- it only says an adapter exists."""

    TWELVE_DATA = "TWELVE_DATA"


class CrossAssetDataStatus(StrEnum):
    """What the supervisor surface may honestly say about an instrument.

    ``MARKET_AVAILABLE`` is always true for a canonical instrument: it is
    part of the official VSignal market universe. The data status is the
    separate question of whether candles can actually be served right now.
    """

    #: A vendor ticker is frozen *and* a credential is configured.
    DATA_CONNECTED = "DATA_CONNECTED"
    #: No vendor is frozen for this instrument, or no credential is
    #: configured for the vendor that is. Fetches fail closed.
    PROVIDER_NOT_AVAILABLE = "PROVIDER_NOT_AVAILABLE"


class ProviderMapping(BaseModel):
    """How one canonical instrument reaches one vendor.

    ``provider`` and ``provider_ticker`` are both ``None`` for an
    unresolved mapping -- the honest representation of "not verified yet".
    """

    model_config = {"frozen": True}

    provider: CrossAssetProviderId | None
    provider_ticker: str | None
    #: Why a mapping is unresolved, for the catalog and for reviewers.
    note: str | None = None

    @property
    def is_resolved(self) -> bool:
        return self.provider is not None and self.provider_ticker is not None


_UNVERIFIED_ENERGY = ProviderMapping(
    provider=None,
    provider_ticker=None,
    note=(
        "No crude-oil vendor ticker has been verified for this instrument. "
        "A guessed commodity ticker could silently resolve to a different "
        "contract, benchmark or continuation series, so the mapping is left "
        "unresolved and fetches fail closed."
    ),
)

_UNVERIFIED_INDEX = ProviderMapping(
    provider=None,
    provider_ticker=None,
    note=(
        "No cash-index vendor has been selected or entitlement verified. "
        "Alpha Vantage INDEX_DATA is an allowed future candidate. A tracking "
        "ETF is explicitly NOT an acceptable substitute: an ETF share price "
        "is a different instrument from the index level."
    ),
)

#: Frozen canonical instrument -> vendor mapping.
#:
#: Twelve Data's spot FX and spot-metal tickers are the standard
#: ``BASE/QUOTE`` slash form, which is why only those six are frozen here.
#: Energy and index mappings are deliberately unresolved (see the notes).
PROVIDER_MAPPINGS: Mapping[str, ProviderMapping] = MappingProxyType(
    {
        "EURUSD": ProviderMapping(
            provider=CrossAssetProviderId.TWELVE_DATA, provider_ticker="EUR/USD"
        ),
        "GBPUSD": ProviderMapping(
            provider=CrossAssetProviderId.TWELVE_DATA, provider_ticker="GBP/USD"
        ),
        "USDJPY": ProviderMapping(
            provider=CrossAssetProviderId.TWELVE_DATA, provider_ticker="USD/JPY"
        ),
        "AUDUSD": ProviderMapping(
            provider=CrossAssetProviderId.TWELVE_DATA, provider_ticker="AUD/USD"
        ),
        "XAUUSD": ProviderMapping(
            provider=CrossAssetProviderId.TWELVE_DATA, provider_ticker="XAU/USD"
        ),
        "XAGUSD": ProviderMapping(
            provider=CrossAssetProviderId.TWELVE_DATA, provider_ticker="XAG/USD"
        ),
        "WTIUSD": _UNVERIFIED_ENERGY,
        "BRENTUSD": _UNVERIFIED_ENERGY,
        "SPX": _UNVERIFIED_INDEX,
        "NDX": _UNVERIFIED_INDEX,
        "DJI": _UNVERIFIED_INDEX,
        "DAX40": _UNVERIFIED_INDEX,
    }
)

# Every canonical instrument has exactly one mapping entry, resolved or not.
assert set(PROVIDER_MAPPINGS) == set(CANONICAL_INSTRUMENTS)


def provider_mapping_for(instrument: str) -> ProviderMapping:
    return PROVIDER_MAPPINGS[validate_instrument(instrument)]


class CrossAssetCandle(BaseModel):
    """One normalized cross-asset bar.

    ``volume`` is ``Decimal | None``. ``None`` is a first-class, honest
    value meaning "no consolidated exchange volume exists for this
    instrument" -- it is never coerced to ``0``, and an adapter must not
    invent one for spot FX or spot metals.
    """

    model_config = {"frozen": True}

    provider: CrossAssetProviderId
    instrument: str
    asset_class: AssetClass
    timeframe: str

    open_time: datetime
    open: DecimalStr
    high: DecimalStr
    low: DecimalStr
    close: DecimalStr
    volume: DecimalStr | None = None

    is_closed: bool

    @field_validator("open_time")
    @classmethod
    def _require_utc(cls, value: datetime) -> datetime:
        """Timestamps are timezone-aware UTC. A naive datetime is rejected
        rather than assumed to be UTC -- a wrong assumption silently shifts
        every bar."""
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("open_time must be timezone-aware")
        return value

    @field_validator("high")
    @classmethod
    def _high_is_highest(cls, value: Decimal, info) -> Decimal:
        low = info.data.get("low")
        if low is not None and value < low:
            raise ValueError("high < low")
        return value


@runtime_checkable
class CrossAssetProvider(Protocol):
    """What every cross-asset adapter must offer.

    Implementations raise the typed errors in ``app.cross_asset.errors``
    and never return partial, padded or synthesized bars.
    """

    provider_id: CrossAssetProviderId

    def fetch_candles(
        self, *, instrument: str, timeframe: str, limit: int
    ) -> Sequence[CrossAssetCandle]:
        ...


def ensure_ascending_unique(candles: Sequence[CrossAssetCandle]) -> None:
    """Reject a provider page whose bars are not strictly ascending.

    A duplicated or out-of-order ``open_time`` means the vendor page cannot
    be trusted as a time series, so it fails closed instead of being sorted
    into a plausible-looking shape.
    """
    previous: datetime | None = None
    for candle in candles:
        if previous is not None and candle.open_time <= previous:
            raise CrossAssetDataInvalid(
                "provider returned non-ascending or duplicate open_time"
            )
        previous = candle.open_time
