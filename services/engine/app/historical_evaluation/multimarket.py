"""Frozen A10B3A multi-market universe; no acquisition or replay."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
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
    "REPLAY_ELIGIBLE_CROSS_ASSET_CELLS",
    "REPLAY_INELIGIBLE_CROSS_ASSET_CELLS",
    "REPLAY_SESSION_CONTINUITY_UNVERIFIED",
    "SEALED_CROSS_ASSET_CELLS",
    "HistoricalAssetClass",
    "HistoricalEligibility",
    "HistoricalInstrumentContract",
    "HISTORICAL_UNIVERSE",
    "historical_contract_for",
    "historical_replay_disposition",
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
    #: Timeframes with sealed historical **evidence**. Storage authority.
    eligible_timeframes: tuple[str, ...]
    runtime_verified_timeframes: tuple[str, ...]
    session_family: SessionFamily
    historical_provider_identity: str | None = None
    historical_dataset_version: str | None = None
    historical_dataset_hash: str | None = None
    reason: str | None = None
    #: Timeframes eligible as a production historical **replay base cell**.
    #: A subset of ``eligible_timeframes``: sealed evidence can exist for a
    #: series the conservative causal replay contract cannot warm up on.
    #: ``None`` means "all of them", which is the normal case.
    replay_eligible_timeframes: tuple[str, ...] | None = None
    #: ``{timeframe: reason}`` for sealed-but-replay-ineligible timeframes.
    replay_ineligible: Mapping[str, str] = field(default_factory=dict)

    @property
    def replay_timeframes(self) -> tuple[str, ...]:
        """The production replay base timeframes, never a storage question."""
        if self.replay_eligible_timeframes is None:
            return self.eligible_timeframes
        return self.replay_eligible_timeframes

    def replay_disposition(self, timeframe: str) -> str | None:
        """Why this sealed timeframe is not a replay base cell, or ``None``."""
        return self.replay_ineligible.get(timeframe)

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "replay_ineligible", MappingProxyType(dict(self.replay_ineligible))
        )
        replay = self.replay_eligible_timeframes
        if replay is not None:
            if not set(replay) <= set(self.eligible_timeframes):
                raise ValueError(
                    "replay-eligible timeframes must be sealed evidence first"
                )
            downgraded = set(self.eligible_timeframes) - set(replay)
            if set(self.replay_ineligible) != downgraded:
                raise ValueError(
                    "every sealed-but-replay-ineligible timeframe needs a reason, "
                    "and a reason requires a downgrade"
                )
        elif self.replay_ineligible:
            raise ValueError("a reason requires an explicit replay-eligible set")
        if self.eligibility is not HistoricalEligibility.ELIGIBLE and (
            replay is not None or self.replay_ineligible
        ):
            raise ValueError(
                "replay eligibility is only meaningful for sealed evidence"
            )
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

#: The historical-replay disposition of a sealed series whose provider
#: contract does not establish what a systematic absence means.
#:
#: XAUUSD M30 and H1 carry a highly regular absent interval around
#: 22:00-23:00 UTC. Twelve Data's published Commodity Aggregate contract
#: currently describes XAU/USD as 24/7, and regularity alone is not evidence
#: that overrides ``a10-cross-asset-session-policy-v0.2``'s conservatism. So
#: the absence cannot be asserted to be a scheduled closure, and under the
#: causal replay contract the 60-observation window cannot span it: those two
#: series yield segments of 46 and 23 bars.
#:
#: This is a replay-eligibility downgrade, in the same spirit as the earlier
#: H4 exclusion. The series are **not** corrupt, the bytes stay sealed and
#: verifiable, live capability is untouched, and they remain usable as sealed
#: lower-timeframe OHLC evidence wherever the accepted outcome policy asks
#: for them. They are simply not eligible to be a production replay base cell.
REPLAY_SESSION_CONTINUITY_UNVERIFIED = "REPLAY_SESSION_CONTINUITY_UNVERIFIED"

#: ``{instrument: {timeframe: reason}}``. Sealed evidence, not a replay base.
REPLAY_INELIGIBLE_CROSS_ASSET_CELLS: Mapping[str, Mapping[str, str]] = (
    MappingProxyType(
        {
            "XAUUSD": MappingProxyType(
                {
                    "M30": REPLAY_SESSION_CONTINUITY_UNVERIFIED,
                    "H1": REPLAY_SESSION_CONTINUITY_UNVERIFIED,
                }
            )
        }
    )
)

#: The production historical-replay base universe: 29 cells. **Derived** from
#: the sealed registry minus the explicit downgrades, so the two can never
#: drift and there is exactly one place a downgrade is recorded.
REPLAY_ELIGIBLE_CROSS_ASSET_CELLS: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        instrument: tuple(
            timeframe
            for timeframe in timeframes
            if timeframe
            not in REPLAY_INELIGIBLE_CROSS_ASSET_CELLS.get(instrument, {})
        )
        for instrument, timeframes in SEALED_CROSS_ASSET_CELLS.items()
    }
)
assert sum(len(values) for values in REPLAY_ELIGIBLE_CROSS_ASSET_CELLS.values()) == 29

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
    """A cell sealed by A10B3C: eligible, with its sealed evidence bound.

    ``eligible_timeframes`` stays the sealed-evidence answer. The replay base
    universe is recorded separately, so a replay downgrade can never remove a
    sealed series or a live capability.
    """
    downgraded = REPLAY_INELIGIBLE_CROSS_ASSET_CELLS.get(instrument, {})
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
        replay_eligible_timeframes=(
            None
            if not downgraded
            else REPLAY_ELIGIBLE_CROSS_ASSET_CELLS[instrument]
        ),
        replay_ineligible=dict(downgraded),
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


def historical_replay_disposition(instrument: str, timeframe: str) -> str | None:
    """Why a sealed cell is not a production replay base cell, or ``None``.

    The single question planning and preflight ask. Sealed readability and
    live capability are deliberately unaffected by the answer.
    """
    return historical_contract_for(instrument).replay_disposition(timeframe)


def historical_contract_for(instrument: str) -> HistoricalInstrumentContract:
    try:
        return HISTORICAL_UNIVERSE[instrument.strip().upper()]
    except KeyError as exc:
        raise ValueError(
            f"instrument {instrument!r} is outside the frozen historical universe"
        ) from exc
