"""Provider-backed forward evidence acquisition.

**A11D adds no provider.** Crypto reuses the accepted Binance Spot candle
stack; cross-asset dispatches only through the accepted capability registry
and the accepted gateway, for the exact instrument/timeframe cell. No
instrument is substituted, no provider ticker is invented, no unverified
capability is promoted, no timeframe is fallen back to, and no replay
dataset is read.

Evidence is always acquired at `signal.timeframe`. There is no
lower-timeframe path: a same-own-timeframe bar holding both barriers stays
`AMBIGUOUS`, which is A11C's accepted answer.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.cross_asset.capability import DataKind, verified_capabilities_for
from app.cross_asset.providers import CrossAssetCandle
from app.cross_asset.runtime import DataShape, RuntimeCapability
from app.market_data.models import Candle
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2

from ..domain import ForwardSurface, ForwardTrackingError
from ..policy import expected_close_time, on_canonical_grid
from ..resolver import ForwardEvidenceBar

__all__ = [
    "AcquisitionOutcome",
    "CrossAssetForwardAcquisition",
    "CryptoForwardAcquisition",
    "acquisition_for",
]


@dataclass(frozen=True)
class AcquisitionOutcome:
    """One acquisition attempt's **normalized** result.

    The window is provider-neutral A11 fact, never a provider's endpoint
    convention: `requested_window_start` and `requested_window_end` are the
    first and last canonical bar-open keys requested, both inclusive, and
    `coverage_watermark` is the latest canonical bar-open the response
    actually proves covered. A11D normalizes each provider's own
    inclusive/exclusive semantics into exactly these three facts.

    `coverage_watermark` is `None` whenever the response proves nothing --
    an empty or ambiguous answer, and every failure mode. A failed
    acquisition emits no `ACQUISITION_COVERAGE` and therefore can never
    certify a gap or advance coverage.
    """

    provider: str
    requested_timeframe: str
    requested_window_start: datetime
    requested_window_end: datetime
    coverage_watermark: datetime | None
    provider_as_of: datetime
    data_semantics: str
    bars: tuple[ForwardEvidenceBar, ...]
    acquisition_request_id: str | None = None
    failure: str | None = None

    def __post_init__(self) -> None:
        if self.coverage_watermark is None:
            return
        if not (
            self.requested_window_start
            <= self.coverage_watermark
            <= self.requested_window_end
        ):
            raise ForwardTrackingError(
                "a coverage watermark must lie inside its own requested window"
            )


def _window(
    *, timeframe: str, start_key: datetime, reference_time: datetime
) -> tuple[datetime, datetime]:
    """The inclusive canonical key range worth asking for.

    The lower bound is the signal's own next needed key, so **no pre-causal
    evidence is ever requested for resolution**. The upper bound is the last
    key whose bar has actually closed by `reference_time`; an in-progress
    bar is not evidence and is not requested as though it were.
    """
    if not on_canonical_grid(start_key, timeframe):
        raise ForwardTrackingError(f"{start_key.isoformat()} is off the {timeframe} grid")
    step = timedelta(seconds=TIMEFRAME_SECONDS_V2[timeframe])
    end_key = start_key
    while expected_close_time(end_key + step, timeframe) <= reference_time:
        end_key += step
    return start_key, end_key


class CryptoForwardAcquisition:
    """Accepted Binance Spot candles, reused unchanged."""

    provider = "BINANCE"
    data_semantics = "OHLC"

    def __init__(self, fetch_history: Callable[..., Sequence[Candle]]) -> None:
        #: The accepted `TradingModeMarketDataService.get_analysis_history`
        #: bound method, or any equivalent server-owned callable. A11D does
        #: not build a provider client of its own.
        self._fetch_history = fetch_history

    def acquire(
        self, signal, *, next_market_key: datetime, reference_time: datetime
    ) -> AcquisitionOutcome:
        start, end = _window(
            timeframe=signal.timeframe,
            start_key=next_market_key,
            reference_time=reference_time,
        )
        base = dict(
            provider=self.provider,
            requested_timeframe=signal.timeframe,
            requested_window_start=start,
            requested_window_end=end,
            provider_as_of=reference_time,
            data_semantics=self.data_semantics,
        )
        try:
            candles = self._fetch_history(
                symbol=signal.instrument,
                timeframe=signal.timeframe,
                reference_time=reference_time,
            )
        except Exception as exc:  # provider timeout/rate limit/auth/malformed
            # No watermark, no coverage event, no gap -- operational
            # uncertainty must never become market evidence.
            return AcquisitionOutcome(
                **base, coverage_watermark=None, bars=(), failure=type(exc).__name__
            )
        bars = tuple(
            ForwardEvidenceBar(
                market_key=candle.open_time,
                # -- normalized, not copied ---------------------------------
                # Binance's accepted `Candle` carries the provider's
                # *inclusive* end, `open + interval - 1ms`, while the frozen
                # A11 evidence contract is the exclusive canonical boundary
                # `open + interval`. Copying the provider value across would
                # fail A11C's own-timeframe check on every real bar, so the
                # convention is normalized here -- which is A11D's job -- and
                # the provider's own value is still what decides whether the
                # bar has closed.
                close_time=expected_close_time(candle.open_time, signal.timeframe),
                open=candle.open,
                high=candle.high,
                low=candle.low,
                close=candle.close,
                provider=candle.provider,
                data_semantics=self.data_semantics,
                provider_as_of=candle.fetched_at,
            )
            for candle in candles
            if candle.is_closed
            and start <= candle.open_time <= end
            and candle.close_time <= reference_time
        )
        return AcquisitionOutcome(
            **base, coverage_watermark=_watermark(bars, start, end), bars=bars
        )


class CrossAssetForwardAcquisition:
    """Only the verified capability cell, through the accepted gateway."""

    def __init__(self, gateway) -> None:
        #: The accepted `LiveCrossAssetMarketDataGateway` (or a fake in
        #: tests). A11D selects the cell; the gateway owns the transport.
        self._gateway = gateway

    def _capability(self, signal) -> RuntimeCapability:
        """The one verified cell for this exact instrument/timeframe.

        Presence in the accepted registry **is** verification, and the
        registry records the exact timeframe probed -- so one `M15`
        observation never licenses `M5`. `INTRADAY_CANDLES` is required
        because a spot quote or a daily reference series is not a bar.
        """
        for evidence in verified_capabilities_for(signal.instrument):
            if (
                evidence.timeframe == signal.timeframe
                and evidence.data_kind is DataKind.INTRADAY_CANDLES
            ):
                return RuntimeCapability(
                    data_shape=DataShape.OHLC,
                    timeframe=signal.timeframe,
                    provider=evidence.provider,
                    evidence=evidence,
                )
        raise ForwardTrackingError(
            f"no verified OHLC capability for {signal.instrument} "
            f"{signal.timeframe}; an unverified cell is never promoted and no "
            "other timeframe or instrument is substituted"
        )

    def acquire(
        self, signal, *, next_market_key: datetime, reference_time: datetime
    ) -> AcquisitionOutcome:
        start, end = _window(
            timeframe=signal.timeframe,
            start_key=next_market_key,
            reference_time=reference_time,
        )
        try:
            capability = self._capability(signal)
        except ForwardTrackingError as exc:
            # Fails closed through the accepted evidence-unavailable path
            # rather than raising out of ingestion.
            return AcquisitionOutcome(
                provider="NONE",
                requested_timeframe=signal.timeframe,
                requested_window_start=start,
                requested_window_end=end,
                coverage_watermark=None,
                provider_as_of=reference_time,
                data_semantics="OHLC",
                bars=(),
                failure=str(exc),
            )
        base = dict(
            provider=capability.provider,
            requested_timeframe=signal.timeframe,
            requested_window_start=start,
            requested_window_end=end,
            provider_as_of=reference_time,
            data_semantics="OHLC",
        )
        step = timedelta(seconds=TIMEFRAME_SECONDS_V2[signal.timeframe])
        limit = int((end - start) / step) + 1
        try:
            rows = self._gateway.fetch(
                capability, instrument=signal.instrument, limit=limit
            )
        except Exception as exc:
            return AcquisitionOutcome(
                **base, coverage_watermark=None, bars=(), failure=type(exc).__name__
            )
        bars = tuple(
            ForwardEvidenceBar(
                market_key=row.open_time,
                close_time=expected_close_time(row.open_time, signal.timeframe),
                open=row.open,
                high=row.high,
                low=row.low,
                close=row.close,
                provider=str(row.provider),
                data_semantics="OHLC",
                provider_as_of=reference_time,
            )
            for row in rows
            if isinstance(row, CrossAssetCandle)
            # A `DailyOhlcBar` or `ReferenceSeriesPoint` is not an intraday
            # bar; only the candle type is evidence here.
            and row.is_closed
            and start <= row.open_time <= end
            and expected_close_time(row.open_time, signal.timeframe) <= reference_time
        )
        return AcquisitionOutcome(
            **base, coverage_watermark=_watermark(bars, start, end), bars=bars
        )


def _watermark(
    bars: Sequence[ForwardEvidenceBar], start: datetime, end: datetime
) -> datetime | None:
    """What this response actually proves was covered.

    The newest returned key, never the requested end: a provider answering
    with less than it was asked for proves only what it returned. An empty
    response proves nothing at all and yields no watermark, so it can never
    certify a gap.
    """
    if not bars:
        return None
    newest = max(bar.market_key for bar in bars)
    return min(max(newest, start), end)


def acquisition_for(signal, *, crypto, cross_asset):
    """Dispatch on the sealed surface. No other surface is observed."""
    if signal.surface is ForwardSurface.CRYPTO_V3:
        return crypto
    if signal.surface is ForwardSurface.CROSS_ASSET:
        return cross_asset
    raise ForwardTrackingError(f"no forward acquisition for {signal.surface}")


_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
