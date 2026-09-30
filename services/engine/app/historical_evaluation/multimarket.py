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
    "PROPOSED_MULTI_MARKET_DATASET_VERSION",
    "HistoricalAssetClass",
    "HistoricalEligibility",
    "HistoricalInstrumentContract",
    "HISTORICAL_UNIVERSE",
    "historical_contract_for",
]


ACCEPTED_CRYPTO_DATASET_HASH = (
    "ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7"
)
# Identity only. No v0.2 manifest, hash, series, or dataset exists yet.
PROPOSED_MULTI_MARKET_DATASET_VERSION = "historical-dataset-v0.2"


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
_PARTIAL_REASON = (
    "Runtime OHLC exists, but historical range, pagination, session coverage, "
    "and dataset sealing are unproven."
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


def _partial(
    instrument: str,
    asset_class: HistoricalAssetClass,
    timeframes: tuple[str, ...],
    session_family: SessionFamily,
) -> HistoricalInstrumentContract:
    return HistoricalInstrumentContract(
        instrument=instrument,
        asset_class=asset_class,
        eligibility=HistoricalEligibility.PARTIAL,
        eligible_timeframes=_NO_TIMEFRAMES,
        runtime_verified_timeframes=timeframes,
        session_family=session_family,
        reason=_PARTIAL_REASON,
    )


def _unsupported(
    instrument: str, asset_class: HistoricalAssetClass, reason: str
) -> HistoricalInstrumentContract:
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
            instrument: _partial(
                instrument,
                HistoricalAssetClass.FOREX,
                _ALL_TIMEFRAMES,
                SessionFamily.OTC_WEEKDAY,
            )
            for instrument in ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD")
        },
        "XAUUSD": _partial(
            "XAUUSD", HistoricalAssetClass.METAL, _ALL_TIMEFRAMES, SessionFamily.OTC_WEEKDAY
        ),
        "XAGUSD": _partial(
            "XAGUSD", HistoricalAssetClass.METAL, _ALL_TIMEFRAMES, SessionFamily.OTC_WEEKDAY
        ),
        "NDX": _partial(
            "NDX", HistoricalAssetClass.INDEX, _ALL_TIMEFRAMES,
            SessionFamily.CASH_INDEX_EXCHANGE,
        ),
        "SPX": _partial(
            "SPX", HistoricalAssetClass.INDEX, ("D1",),
            SessionFamily.CASH_INDEX_EXCHANGE,
        ),
        "DJI": _partial(
            "DJI", HistoricalAssetClass.INDEX, ("D1",),
            SessionFamily.CASH_INDEX_EXCHANGE,
        ),
        "WTIUSD": _unsupported(
            "WTIUSD", HistoricalAssetClass.ENERGY,
            "DAILY_REFERENCE is not genuine historical OHLC.",
        ),
        "BRENTUSD": _unsupported(
            "BRENTUSD", HistoricalAssetClass.ENERGY,
            "DAILY_REFERENCE is not genuine historical OHLC.",
        ),
        "DAX40": _unsupported(
            "DAX40", HistoricalAssetClass.INDEX,
            "No accepted canonical OHLC capability exists.",
        ),
        # US100 is a *live* product only. Its fresh OHLC comes from one
        # broker's cTrader feed, which is a broker-specific price series
        # rather than an exchange-published index history, and no historical
        # window for it has been acquired, verified or sealed. Declaring it
        # unsupported keeps the universe complete without inventing
        # historical eligibility: `historical-dataset-v0.2` gains no cell.
        "US100": _unsupported(
            "US100", HistoricalAssetClass.INDEX,
            "Live broker-feed product only; no acquired historical series.",
        ),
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
