"""Server-owned acquisition for D163B cross-asset analysis."""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from app.cross_asset.alpha_vantage import AlphaVantageCrossAssetProvider
from app.cross_asset.capability import (
    KNOWN_PROVIDER_IDS,
    NEVER_IMPLICIT_PROVIDERS,
    CapabilityEvidence,
    DataKind,
    EvidenceScope,
    verified_capabilities_for,
)
from app.cross_asset.ctrader import CtraderCrossAssetProvider
from app.cross_asset.domain import validate_instrument
from app.cross_asset.errors import CrossAssetError
from app.cross_asset.fmp import FmpIndexProvider
from app.cross_asset.massive import MassiveCrossAssetProvider
from app.cross_asset.mt5_reference import Mt5ReferenceProvider, selected_cross_asset_source
from app.cross_asset.providers import CrossAssetCandle
from app.cross_asset.quotes import DailyOhlcBar, ReferenceSeriesPoint
from app.cross_asset.runtime import (
    CapabilityUnavailable,
    CrossAssetAnalysis,
    DataShape,
    RuntimeCapability,
    analyze_cross_asset,
)
from app.cross_asset.twelve_data import TwelveDataCrossAssetProvider
from app.multi_strategy.domain import StrategyFamily
from app.trading_modes.domain import TradingStyle

RUNTIME_HISTORY_LIMIT = 120


@dataclass(frozen=True)
class CrossAssetAnalysisBuildResult:
    """One analysis plus the exact trusted observations it consumed."""

    analysis: CrossAssetAnalysis
    capability: RuntimeCapability
    observations: tuple[CrossAssetCandle | DailyOhlcBar | ReferenceSeriesPoint, ...]
    market_data_elapsed_ns: int


def default_clock() -> datetime:
    return datetime.now(UTC)


class CrossAssetMarketDataGateway(Protocol):
    def fetch(
        self,
        capability: RuntimeCapability,
        *,
        instrument: str,
        limit: int,
        reference_time: datetime | None = None,
    ) -> Sequence[CrossAssetCandle | DailyOhlcBar | ReferenceSeriesPoint]: ...


class LiveCrossAssetMarketDataGateway:
    """Dispatch only through already-accepted capability/provider pairs."""

    @property
    def provenance(self) -> str | None:
        return "MT5_REFERENCE" if selected_cross_asset_source() == "MT5_REFERENCE" else None

    def fetch(
        self,
        capability: RuntimeCapability,
        *,
        instrument: str,
        limit: int,
        reference_time: datetime | None = None,
    ) -> Sequence[CrossAssetCandle | DailyOhlcBar | ReferenceSeriesPoint]:
        # A request-scoped instant prevents the adapter and runtime from disagreeing
        # when a candle closes during a provider fetch. Legacy direct gateway
        # callers without reference_time retain the real-clock behavior.
        provider_clock = (
            (lambda: reference_time) if reference_time is not None else default_clock
        )
        if capability.provider == "MT5_REFERENCE" and capability.timeframe is not None:
            return Mt5ReferenceProvider().fetch_candles(
                instrument=instrument, timeframe=capability.timeframe, limit=limit
            )
        if capability.provider == "TWELVE_DATA" and capability.timeframe is not None:
            with TwelveDataCrossAssetProvider(clock=provider_clock) as provider:
                if capability.timeframe == "D1":
                    return provider.fetch_daily(instrument=instrument, limit=limit)
                return provider.fetch_candles(
                    instrument=instrument, timeframe=capability.timeframe, limit=limit
                )
        if capability.provider == "FMP" and capability.timeframe == "D1":
            with FmpIndexProvider() as provider:
                return provider.fetch_index_daily(instrument=instrument, limit=limit)
        if capability.provider == "MASSIVE" and capability.timeframe is not None:
            with MassiveCrossAssetProvider(clock=provider_clock) as provider:
                if capability.timeframe == "D1":
                    return provider.fetch_daily(instrument=instrument, limit=limit)
                return provider.fetch_candles(
                    instrument=instrument,
                    timeframe=capability.timeframe,
                    limit=limit,
                )
        if capability.provider == "CTRADER" and capability.timeframe is not None:
            with CtraderCrossAssetProvider(clock=provider_clock) as provider:
                if capability.timeframe == "D1":
                    return provider.fetch_daily(instrument=instrument, limit=limit)
                return provider.fetch_candles(
                    instrument=instrument,
                    timeframe=capability.timeframe,
                    limit=limit,
                )
        if (
            capability.provider == "ALPHA_VANTAGE"
            and capability.data_shape is DataShape.DAILY_REFERENCE
        ):
            with AlphaVantageCrossAssetProvider() as provider:
                if instrument == "XAGUSD":
                    points = provider.fetch_metal_daily(
                        instrument=instrument, limit=limit
                    )
                elif instrument in ("WTIUSD", "BRENTUSD"):
                    points = provider.fetch_crude_daily(
                        instrument=instrument, limit=limit
                    )
                else:
                    raise CapabilityUnavailable(
                        f"no accepted daily-reference adapter exists for '{instrument}'"
                    )
            return tuple(sorted(points, key=lambda point: point.observed_on))
        raise CapabilityUnavailable(f"no accepted runtime adapter exists for '{instrument}'")


def resolve_runtime_capability(
    *, instrument: str, timeframe: str | None, provider: str | None = None
) -> RuntimeCapability:
    """The verified capability to analyse this instrument at this timeframe.

    `provider` narrows the search to one source. It exists because the same
    instrument can be verified for more than one -- Gold is now verified both
    for the vendor feed and for the owner's own MT5 terminal -- and a caller
    that has already chosen its source must be matched against that source's
    capability, not whichever happens to be found first. Omitted, the search
    is exactly what it was.
    """
    canonical = validate_instrument(instrument)
    if provider == "MT5_REFERENCE" and timeframe is not None:
        from app.cross_asset.domain import validate_cross_asset_timeframe

        validated = validate_cross_asset_timeframe(timeframe)
        if validated == "D1":
            raise CapabilityUnavailable(
                "MT5 daily session dates require broker calendar verification"
            )
        return RuntimeCapability(
            data_shape=DataShape.OHLC,
            timeframe=validated,
            provider=provider,
            evidence=CapabilityEvidence(
                provider=provider,
                instrument=canonical,
                data_kind=DataKind.D1_CANDLES if validated == "D1" else DataKind.INTRADAY_CANDLES,
                timeframe=validated,
                scope=EvidenceScope.RUNTIME_OBSERVATION,
                verified_in="P5 request-scoped MT5 reference fetch",
            ),
        )
    for evidence in reversed(verified_capabilities_for(canonical)):
        if provider is not None:
            if evidence.provider != provider:
                continue
        elif evidence.provider in NEVER_IMPLICIT_PROVIDERS:
            continue
        if (
            evidence.data_kind is DataKind.INTRADAY_CANDLES
            and evidence.timeframe == timeframe
        ):
            return RuntimeCapability(
                data_shape=DataShape.OHLC,
                timeframe=evidence.timeframe,
                provider=evidence.provider,
                evidence=evidence,
            )
        if evidence.data_kind is DataKind.D1_CANDLES and evidence.timeframe == timeframe == "D1":
            return RuntimeCapability(
                data_shape=DataShape.OHLC,
                timeframe="D1",
                provider=evidence.provider,
                evidence=evidence,
            )
        if (
            evidence.provider == "ALPHA_VANTAGE"
            and evidence.data_kind is DataKind.DAILY_REFERENCE
            and timeframe is None
        ):
            return RuntimeCapability(
                data_shape=DataShape.DAILY_REFERENCE,
                timeframe=None,
                provider=evidence.provider,
                evidence=evidence,
            )
    rendered_timeframe = timeframe or "DAILY_REFERENCE"
    raise CapabilityUnavailable(
        f"'{canonical}' has no verified runtime analysis capability for '{rendered_timeframe}'"
    )


class CrossAssetAnalysisService:
    def __init__(
        self,
        gateway: CrossAssetMarketDataGateway,
        *,
        clock: Callable[[], datetime] = default_clock,
    ) -> None:
        self._gateway = gateway
        self._clock = clock

    def analyze(
        self,
        *,
        instrument: str,
        timeframe: str | None,
        style: TradingStyle,
        strategy: StrategyFamily,
    ) -> CrossAssetAnalysis:
        return self.build(
            instrument=instrument,
            timeframe=timeframe,
            style=style,
            strategy=strategy,
        ).analysis

    def build(
        self,
        *,
        instrument: str,
        timeframe: str | None,
        style: TradingStyle,
        strategy: StrategyFamily,
    ) -> CrossAssetAnalysisBuildResult:
        canonical = validate_instrument(instrument)
        # A gateway narrows resolution to its own source only when it names a
        # provider this boundary knows. Every other `provenance` -- the
        # synthetic label, an unset one -- resolves exactly as it did before.
        declared = getattr(self._gateway, "provenance", None)
        capability = resolve_runtime_capability(
            instrument=canonical, timeframe=timeframe,
            provider=declared if declared in KNOWN_PROVIDER_IDS else None,
        )
        # Compatibility is evaluated inside ``analyze_cross_asset``.  It is
        # also intentionally evaluated before acquisition by a zero-data call
        # through its public helper so invalid requests spend no provider call.
        from app.cross_asset.runtime import validate_compatibility

        validate_compatibility(capability=capability, style=style, strategy=strategy)
        reference_time = self._clock()
        market_data_started = time.monotonic_ns()
        observations = tuple(
            self._gateway.fetch(
                capability,
                instrument=canonical,
                limit=RUNTIME_HISTORY_LIMIT,
                reference_time=reference_time,
            )
        )
        market_data_elapsed_ns = time.monotonic_ns() - market_data_started
        analysis = analyze_cross_asset(
            instrument=canonical,
            capability=capability,
            style=style,
            requested_strategy=strategy,
            observations=observations,
            generated_at=reference_time,
        )
        if declared == "MT5_REFERENCE" and observations:
            latest = observations[-1]
            assert isinstance(latest, CrossAssetCandle)
            analysis = analysis.model_copy(update={
                "source_symbol": latest.source_symbol,
                "quote_basis": latest.quote_basis,
            })
        return CrossAssetAnalysisBuildResult(
            analysis=analysis,
            capability=capability,
            observations=observations,
            market_data_elapsed_ns=market_data_elapsed_ns,
        )


__all__ = [
    "CrossAssetAnalysisService",
    "CrossAssetAnalysisBuildResult",
    "CrossAssetError",
    "LiveCrossAssetMarketDataGateway",
    "resolve_runtime_capability",
]
