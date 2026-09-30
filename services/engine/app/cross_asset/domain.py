"""Canonical cross-asset instrument identities (D156, supervisor MVP).

VSignal owns the identity; a provider owns only a spelling. ``EURUSD`` is
the canonical instrument whether a vendor writes it ``EUR/USD``,
``EURUSD=X`` or ``FX:EURUSD``, so no provider spelling ever appears in
this module. Provider tickers live exclusively in the adapter layer
(``app.cross_asset.providers``).

This is a **sibling** boundary. The accepted crypto universe in
``app.market_data.symbols`` (``BTCUSDT``/``ETHUSDT``/``BNBUSDT``/
``SOLUSDT``) is neither imported into this registry nor modified, and the
legacy ``app/market_data/`` package is untouched. The seven canonical
timeframes are **reused** from the accepted v2/v3 contract
(``app.trading_modes.domain``) rather than redefined here.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType

from pydantic import BaseModel

from app.market_data.errors import UnsupportedTimeframe
from app.trading_modes.domain import (
    TIMEFRAME_SECONDS_V2,
    TIMEFRAME_TO_BINANCE_V2,
    validate_timeframe_v2,
)

from .errors import UnsupportedCrossAssetTimeframe, UnsupportedInstrument

__all__ = [
    "AssetClass",
    "VolumeSemantics",
    "InstrumentSpec",
    "CANONICAL_INSTRUMENTS",
    "CROSS_ASSET_TIMEFRAMES",
    "validate_instrument",
    "validate_cross_asset_timeframe",
    "instruments_by_asset_class",
    "interval_seconds",
]

#: The seven accepted canonical VSignal timeframes, reused verbatim from the
#: accepted v2/v3 ``TradingStyle``/timeframe contract. Cross-asset code never
#: defines its own interval vocabulary and never mutates that contract.
CROSS_ASSET_TIMEFRAMES: tuple[str, ...] = tuple(TIMEFRAME_TO_BINANCE_V2)


class AssetClass(StrEnum):
    """The four cross-asset classes added by the supervisor MVP.

    ``CRYPTO`` is deliberately absent: crypto remains the accepted
    ``app.market_data.symbols`` universe and is not re-modelled here.
    """

    FOREX = "FOREX"
    METAL = "METAL"
    ENERGY = "ENERGY"
    INDEX = "INDEX"


class VolumeSemantics(StrEnum):
    """What ``volume`` means for an instrument -- it is *not* comparable
    across asset classes.

    Spot FX and spot metals have no central exchange, so no consolidated
    traded volume exists; a provider's "volume" there is a tick count or a
    venue subset, never exchange volume. Representing that as ``0`` or as
    an exchange figure would be fabrication, so those instruments are
    ``NO_EXCHANGE_VOLUME`` and their candles carry ``volume = None``.
    """

    #: Consolidated exchange volume is meaningful and may be populated.
    EXCHANGE_VOLUME = "EXCHANGE_VOLUME"
    #: No consolidated exchange volume exists; ``volume`` stays ``None``.
    NO_EXCHANGE_VOLUME = "NO_EXCHANGE_VOLUME"
    #: No provider is frozen yet, so volume semantics are not yet known.
    UNKNOWN = "UNKNOWN"


class InstrumentSpec(BaseModel):
    """Immutable canonical metadata for one cross-asset instrument.

    ``quote_currency`` is set only where it is genuinely meaningful (FX
    pairs, spot metals and USD-quoted energy). A cash equity index is a
    number, not a currency pair, so ``quote_currency`` is ``None`` and the
    index's own currency of denomination is carried by ``denominated_in``.
    """

    model_config = {"frozen": True}

    instrument: str
    display_name: str
    asset_class: AssetClass
    quote_currency: str | None = None
    denominated_in: str
    volume_semantics: VolumeSemantics


def _spec(
    instrument: str,
    display_name: str,
    asset_class: AssetClass,
    *,
    quote_currency: str | None,
    denominated_in: str,
    volume_semantics: VolumeSemantics,
) -> InstrumentSpec:
    return InstrumentSpec(
        instrument=instrument,
        display_name=display_name,
        asset_class=asset_class,
        quote_currency=quote_currency,
        denominated_in=denominated_in,
        volume_semantics=volume_semantics,
    )


_SPOT_FX = dict(volume_semantics=VolumeSemantics.NO_EXCHANGE_VOLUME)

#: The canonical cross-asset universe. Ordered by asset class, then by the
#: supervisor's stated order within each class, so the catalog surface is
#: deterministic. Immutable: a caller cannot register a new instrument at
#: runtime.
CANONICAL_INSTRUMENTS: Mapping[str, InstrumentSpec] = MappingProxyType(
    {
        spec.instrument: spec
        for spec in (
            # -- FOREX: major spot pairs, no central exchange volume --------
            _spec("EURUSD", "EUR/USD", AssetClass.FOREX,
                  quote_currency="USD", denominated_in="USD", **_SPOT_FX),
            _spec("GBPUSD", "GBP/USD", AssetClass.FOREX,
                  quote_currency="USD", denominated_in="USD", **_SPOT_FX),
            _spec("USDJPY", "USD/JPY", AssetClass.FOREX,
                  quote_currency="JPY", denominated_in="JPY", **_SPOT_FX),
            _spec("AUDUSD", "AUD/USD", AssetClass.FOREX,
                  quote_currency="USD", denominated_in="USD", **_SPOT_FX),
            # -- METAL: spot bullion, quoted in USD per troy ounce ----------
            _spec("XAUUSD", "Gold (XAU/USD)", AssetClass.METAL,
                  quote_currency="USD", denominated_in="USD", **_SPOT_FX),
            _spec("XAGUSD", "Silver (XAG/USD)", AssetClass.METAL,
                  quote_currency="USD", denominated_in="USD", **_SPOT_FX),
            # -- ENERGY: no provider frozen yet, so semantics are UNKNOWN ---
            _spec("WTIUSD", "WTI Crude Oil", AssetClass.ENERGY,
                  quote_currency="USD", denominated_in="USD",
                  volume_semantics=VolumeSemantics.UNKNOWN),
            _spec("BRENTUSD", "Brent Crude Oil", AssetClass.ENERGY,
                  quote_currency="USD", denominated_in="USD",
                  volume_semantics=VolumeSemantics.UNKNOWN),
            # -- INDEX: a cash index level, never an ETF proxy --------------
            # A cash index is a computed level, not a traded instrument, so it
            # has no volume of its own. Constituent share volume belongs to the
            # constituents and index-future or ETF volume belongs to a
            # different instrument; attaching either to the index level would
            # be exactly the substitution this package refuses to make.
            _spec("SPX", "S&P 500", AssetClass.INDEX,
                  quote_currency=None, denominated_in="USD", **_SPOT_FX),
            # Two distinct Nasdaq-100 products, deliberately both listed and
            # deliberately not aliased to each other.
            #
            # `NDX` is the official cash index. `US100` is FP Markets' own
            # cash-index CFD served over cTrader. They track the same
            # underlying basket but they are not the same instrument: the
            # broker product has its own spread, its own session calendar and
            # its own price, so presenting one as the other would be the
            # substitution this package exists to refuse. `US100` is the live
            # product because it is the one with verified fresh OHLC; `NDX`
            # keeps its identity and simply has no accepted live provider.
            _spec("NDX", "Nasdaq 100 (NDX cash index)", AssetClass.INDEX,
                  quote_currency=None, denominated_in="USD", **_SPOT_FX),
            _spec("US100", "Nasdaq 100 (US100)", AssetClass.INDEX,
                  quote_currency=None, denominated_in="USD", **_SPOT_FX),
            _spec("DJI", "Dow Jones Industrial Average", AssetClass.INDEX,
                  quote_currency=None, denominated_in="USD", **_SPOT_FX),
            _spec("DAX40", "DAX 40", AssetClass.INDEX,
                  quote_currency=None, denominated_in="EUR", **_SPOT_FX),
        )
    }
)


def validate_instrument(instrument: str) -> str:
    """Return the normalized canonical instrument or raise.

    Same discipline as the accepted ``validate_symbol``: no arbitrary
    pass-through, no provider spelling accepted, no silent aliasing of a
    near-miss onto a registered instrument.
    """
    normalized = instrument.strip().upper()
    if normalized not in CANONICAL_INSTRUMENTS:
        raise UnsupportedInstrument(
            f"instrument '{instrument}' is not supported; "
            f"allowed: {', '.join(CANONICAL_INSTRUMENTS)}"
        )
    return normalized


def validate_cross_asset_timeframe(timeframe: str) -> str:
    """Return the normalized canonical timeframe, reusing the accepted v2
    validator and re-typing its error into this boundary's vocabulary."""
    try:
        return validate_timeframe_v2(timeframe)
    except UnsupportedTimeframe as exc:
        raise UnsupportedCrossAssetTimeframe(str(exc)) from exc


def interval_seconds(timeframe: str) -> int:
    """Canonical bar length, reused from the accepted v2 contract."""
    return TIMEFRAME_SECONDS_V2[validate_cross_asset_timeframe(timeframe)]


def instruments_by_asset_class(asset_class: AssetClass) -> tuple[InstrumentSpec, ...]:
    return tuple(
        spec
        for spec in CANONICAL_INSTRUMENTS.values()
        if spec.asset_class is asset_class
    )
