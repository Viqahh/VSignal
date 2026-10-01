"""Frozen A10B3A multi-market universe; no acquisition or replay."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType

from app.cross_asset.domain import CANONICAL_INSTRUMENTS

from .dataset import DATASET_PROVIDER_IDENTITY, DATASET_SYMBOLS, DATASET_TIMEFRAMES
from .domain import HISTORICAL_DATASET_VERSION
from .sessions import SessionFamily

__all__ = [
    "ACCEPTED_CRYPTO_DATASET_HASH",
    "CROSS_ASSET_PROVIDER_IDENTITY",
    "PROPOSED_MULTI_MARKET_DATASET_VERSION",
    "SEALED_COMPOSITE_DATASET_HASH",
    "SEALED_CROSS_ASSET_CELLS",
    "HistoricalAssetClass",
    "HistoricalEligibility",
    "HistoricalInstrumentContract",
    "HISTORICAL_UNIVERSE",
    "historical_contract_for",
]


ACCEPTED_CRYPTO_DATASET_HASH = (
    "ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7"
)
PROPOSED_MULTI_MARKET_DATASET_VERSION = "historical-dataset-v0.2"
#: The A10B3C composite hash. Sealed evidence, recorded once.
SEALED_COMPOSITE_DATASET_HASH = (
    "c08bee77d211b750f915cfe833af66f97cf641f0ac7ebc6012f04f2c9817562c"
)
CROSS_ASSET_PROVIDER_IDENTITY = "Twelve Data + Financial Modeling Prep"


class HistoricalAssetClass(StrEnum):
    CRYPTO = "CRYPTO"
    FOREX = "FOREX"
    METAL = "METAL"
    ENERGY = "ENERGY"
    INDEX = "INDEX"


class HistoricalEligibility(StrEnum):
    ELIGIBLE = "ELIGIBLE"
    PARTIAL = "PARTIAL"
    UNSUPPORTED = "UNSUPPORTED"


@dataclass(frozen=True)
class HistoricalInstrumentContract:
    instrument: str
    asset_class: HistoricalAssetClass
    eligibility: HistoricalEligibility
    eligible_timeframes: tuple[str, ...]
    runtime_verified_timeframes: tuple[str, ...]
    session_family: SessionFamily
    historical_provider_identity: str | None = None
    historical_dataset_version: str | None = None
    historical_dataset_hash: str | None = None
    reason: str | None = None

    def __post_init__(self) -> None:
        canonical = set(DATASET_TIMEFRAMES)
        for name, timeframes in (
            ("eligible_timeframes", self.eligible_timeframes),
            ("runtime_verified_timeframes", self.runtime_verified_timeframes),
        ):
            if len(timeframes) != len(set(timeframes)) or not set(timeframes) <= canonical:
                raise ValueError(f"{name} must contain unique canonical timeframes")

        evidence = (
            self.historical_provider_identity,
            self.historical_dataset_version,
            self.historical_dataset_hash,
        )
        if self.eligibility is HistoricalEligibility.ELIGIBLE:
            if not self.eligible_timeframes or any(value is None for value in evidence):
                raise ValueError("ELIGIBLE requires timeframes and sealed historical evidence")
            if self.reason is not None:
                raise ValueError("ELIGIBLE must not carry an ineligibility reason")
        else:
            if self.eligible_timeframes or any(value is not None for value in evidence):
                raise ValueError("non-eligible instruments cannot carry historical eligibility")
            if not self.reason:
                raise ValueError("PARTIAL and UNSUPPORTED require a reason")
        if (
            self.eligibility is HistoricalEligibility.PARTIAL
            and not self.runtime_verified_timeframes
        ):
            raise ValueError("PARTIAL requires exact runtime-verified OHLC timeframes")
        if (
            self.eligibility is HistoricalEligibility.UNSUPPORTED
            and self.runtime_verified_timeframes
        ):
            raise ValueError("UNSUPPORTED cannot claim runtime-verified OHLC")


_ALL_TIMEFRAMES = DATASET_TIMEFRAMES
_NO_TIMEFRAMES: tuple[str, ...] = ()

#: The exact A10B3C sealed cross-asset subset -- 31 cells. This module owns
#: it because eligibility is a universe question; ``cross_asset_dataset``
#: consumes it for storage and key validation. One table, two readers: a
#: second copy is how `HISTORICAL_UNIVERSE` came to disagree with the sealed
#: registry in the first place.
_SEALED_INTRADAY = ("M1", "M5", "M15", "M30", "H1")
_SEALED_FX = ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD")
SEALED_CROSS_ASSET_CELLS: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        **{instrument: (*_SEALED_INTRADAY, "D1") for instrument in _SEALED_FX},
        "XAUUSD": _SEALED_INTRADAY,
        "SPX": ("D1",),
        "DJI": ("D1",),
    }
)
assert sum(len(values) for values in SEALED_CROSS_ASSET_CELLS.values()) == 31

_SEALED_SESSION_FAMILY = {
    **{instrument: SessionFamily.OTC_WEEKDAY for instrument in (*_SEALED_FX, "XAUUSD")},
    "SPX": SessionFamily.CASH_INDEX_EXCHANGE,
    "DJI": SessionFamily.CASH_INDEX_EXCHANGE,
}
_CANONICAL_ASSET_CLASS = {
    instrument: HistoricalAssetClass(spec.asset_class.value)
    for instrument, spec in CANONICAL_INSTRUMENTS.items()
}
_SEALED_ASSET_CLASS = {
    **{instrument: HistoricalAssetClass.FOREX for instrument in _SEALED_FX},
    "XAUUSD": HistoricalAssetClass.METAL,
    "SPX": HistoricalAssetClass.INDEX,
    "DJI": HistoricalAssetClass.INDEX,
}

#: Canonical instruments with no sealed historical series. Live runtime
#: capability is irrelevant here: XAGUSD and US100 have fresh OHLC at every
#: live timeframe and no acquired, verified, sealed historical window.
_NO_SEALED_SERIES: Mapping[str, str] = MappingProxyType(
    {
        "XAGUSD": "No acquired historical series; live OHLC is not historical evidence.",
        "NDX": "No acquired historical series; the live product is US100.",
        "US100": "Live broker-feed product only; no acquired historical series.",
        "WTIUSD": "DAILY_REFERENCE is not genuine historical OHLC.",
        "BRENTUSD": "DAILY_REFERENCE is not genuine historical OHLC.",
        "DAX40": "No accepted canonical OHLC capability exists.",
    }
)


def _crypto(instrument: str) -> HistoricalInstrumentContract:
    return HistoricalInstrumentContract(
        instrument=instrument,
        asset_class=HistoricalAssetClass.CRYPTO,
        eligibility=HistoricalEligibility.ELIGIBLE,
        eligible_timeframes=_ALL_TIMEFRAMES,
        runtime_verified_timeframes=_NO_TIMEFRAMES,
        session_family=SessionFamily.CRYPTO_24_7,
        historical_provider_identity=DATASET_PROVIDER_IDENTITY,
        historical_dataset_version=HISTORICAL_DATASET_VERSION,
        historical_dataset_hash=ACCEPTED_CRYPTO_DATASET_HASH,
    )


def _sealed_cross_asset(
    instrument: str, timeframes: tuple[str, ...]
) -> HistoricalInstrumentContract:
    """A cell sealed by A10B3C: eligible, with its sealed evidence bound."""
    return HistoricalInstrumentContract(
        instrument=instrument,
        asset_class=_SEALED_ASSET_CLASS[instrument],
        eligibility=HistoricalEligibility.ELIGIBLE,
        eligible_timeframes=timeframes,
        runtime_verified_timeframes=_NO_TIMEFRAMES,
        session_family=_SEALED_SESSION_FAMILY[instrument],
        historical_provider_identity=CROSS_ASSET_PROVIDER_IDENTITY,
        historical_dataset_version=PROPOSED_MULTI_MARKET_DATASET_VERSION,
        historical_dataset_hash=SEALED_COMPOSITE_DATASET_HASH,
    )


def _unsupported(instrument: str, reason: str) -> HistoricalInstrumentContract:
    asset_class = _CANONICAL_ASSET_CLASS[instrument]
    return HistoricalInstrumentContract(
        instrument=instrument,
        asset_class=asset_class,
        eligibility=HistoricalEligibility.UNSUPPORTED,
        eligible_timeframes=_NO_TIMEFRAMES,
        runtime_verified_timeframes=_NO_TIMEFRAMES,
        session_family=(
            SessionFamily.OTC_WEEKDAY
            if asset_class in {HistoricalAssetClass.METAL, HistoricalAssetClass.ENERGY}
            else SessionFamily.CASH_INDEX_EXCHANGE
        ),
        reason=reason,
    )


HISTORICAL_UNIVERSE: Mapping[str, HistoricalInstrumentContract] = MappingProxyType(
    {
        **{instrument: _crypto(instrument) for instrument in DATASET_SYMBOLS},
        **{
            instrument: _sealed_cross_asset(instrument, timeframes)
            for instrument, timeframes in SEALED_CROSS_ASSET_CELLS.items()
        },
        **{
            instrument: _unsupported(instrument, reason)
            for instrument, reason in _NO_SEALED_SERIES.items()
        },
    }
)

assert set(HISTORICAL_UNIVERSE) == set(DATASET_SYMBOLS) | set(CANONICAL_INSTRUMENTS)


def historical_contract_for(instrument: str) -> HistoricalInstrumentContract:
    try:
        return HISTORICAL_UNIVERSE[instrument.strip().upper()]
    except KeyError as exc:
        raise ValueError(
            f"instrument {instrument!r} is outside the frozen historical universe"
        ) from exc
