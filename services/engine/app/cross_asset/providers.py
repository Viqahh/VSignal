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
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Annotated, Literal, Protocol, runtime_checkable

from pydantic import BaseModel, Field, PlainSerializer, model_validator

from .domain import (
    CANONICAL_INSTRUMENTS,
    CROSS_ASSET_TIMEFRAMES,
    AssetClass,
    VolumeSemantics,
    validate_instrument,
)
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
    ALPHA_VANTAGE = "ALPHA_VANTAGE"
    FMP = "FMP"
    MASSIVE = "MASSIVE"
    CTRADER = "CTRADER"
    #: The monitored MT5 terminal's own candles, not a vendor feed.
    MT5_BROKER = "MT5_BROKER"
    #: Dedicated reference terminal, never the selected trading account.
    MT5_REFERENCE = "MT5_REFERENCE"


class CrossAssetDataStatus(StrEnum):
    """What the supervisor surface may honestly say about an instrument.

    Market availability and data status are different questions: a
    canonical instrument is part of the official VSignal market universe
    either way.

    There is deliberately **no** "connected" value here. Configuration is
    not connectivity: a frozen ticker plus a non-blank credential says
    only that a fetch *may now be attempted*, not that one has ever
    succeeded, that the key is valid, that the plan is entitled to the
    instrument, or that the vendor is reachable. Claiming connectivity
    from configuration alone would be an unverified claim, so a live
    status can only be introduced by a later slice that actually performs
    a controlled provider request.
    """

    #: A vendor ticker is frozen *and* a non-blank credential is present.
    #: A fetch may be attempted; nothing about its outcome is implied.
    PROVIDER_CONFIGURED = "PROVIDER_CONFIGURED"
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

_UNVERIFIED_NDX = ProviderMapping(
    provider=None,
    provider_ticker=None,
    note=(
        "The official Nasdaq 100 cash index has no accepted live provider. "
        "Massive served genuine NDX daily bars, but the live recovery audit "
        "found no fresh intraday route for it, and the live Nasdaq-100 "
        "product is now the separately identified FP Markets cTrader "
        "instrument US100. US100 is NOT an alias for NDX: it is a different "
        "instrument with its own price, spread and session calendar, so this "
        "mapping stays unresolved rather than pointing at it. A tracking ETF "
        "and an index future remain unacceptable substitutes."
    ),
)

#: Frozen canonical instrument -> vendor mapping.
#:
#: Twelve Data's spot FX and spot-metal tickers are the standard
#: ``BASE/QUOTE`` slash form, which is why only those six are frozen here.
#: Energy and unverified index mappings are deliberately unresolved (see
#: the notes). D163A promoted only the exact FMP cash-index candidates that
#: returned genuine date-keyed OHLC in the controlled free-tier preflight.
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
            provider=CrossAssetProviderId.CTRADER, provider_ticker="XAGUSD"
        ),
        "WTIUSD": _UNVERIFIED_ENERGY,
        "BRENTUSD": _UNVERIFIED_ENERGY,
        "SPX": ProviderMapping(
            provider=CrossAssetProviderId.FMP, provider_ticker="^GSPC"
        ),
        "NDX": _UNVERIFIED_NDX,
        "US100": ProviderMapping(
            provider=CrossAssetProviderId.CTRADER, provider_ticker="US100"
        ),
        "DJI": ProviderMapping(
            provider=CrossAssetProviderId.FMP, provider_ticker="^DJI"
        ),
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
    #: Present only for broker reference bars; omitted from vendor payloads.
    source_symbol: str | None = Field(default=None, exclude_if=lambda value: value is None)
    quote_basis: Literal["BID", "LAST"] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def _enforce_invariants(self) -> CrossAssetCandle:
        """Every cross-asset invariant, checked on the whole model.

        Field validators run in declaration order and see only the fields
        already parsed, so a cross-field rule written as a field validator
        silently does nothing when the fields arrive in the wrong order --
        the D156 ``high >= low`` check depended on ``low`` being declared
        first. Model-level validation has the complete object, so none of
        these rules can be bypassed by field ordering.
        """
        spec = CANONICAL_INSTRUMENTS.get(self.instrument)
        if spec is None:
            raise ValueError(
                f"instrument '{self.instrument}' is not a canonical cross-asset "
                "instrument"
            )
        if self.asset_class is not spec.asset_class:
            raise ValueError(
                f"asset_class {self.asset_class} does not match the canonical "
                f"asset class {spec.asset_class} for '{self.instrument}'"
            )
        if self.timeframe not in CROSS_ASSET_TIMEFRAMES:
            raise ValueError(f"timeframe '{self.timeframe}' is not canonical")

        # Aware *and* actually UTC: an aware +02:00 timestamp is a correct
        # instant but the wrong stored representation, and downstream code
        # that formats `open_time` without converting would print a local
        # wall time as though it were UTC.
        if self.open_time.tzinfo is None or self.open_time.utcoffset() is None:
            raise ValueError("open_time must be timezone-aware")
        if self.open_time.utcoffset() != timedelta(0):
            raise ValueError("open_time must be normalized to UTC")

        for name in ("open", "high", "low", "close"):
            value: Decimal = getattr(self, name)
            # NaN and +/-Infinity survive `Decimal(str)` and would poison
            # every comparison downstream, silently: NaN fails every
            # ordering test rather than raising.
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
