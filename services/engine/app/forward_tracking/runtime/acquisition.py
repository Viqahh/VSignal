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
from uuid import uuid4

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

    Four concepts are kept strictly apart, and only the second ever reaches
    the frozen `requested_window_*` fields:

    1. the **desired** range (`desired_window_*`) -- audit only;
    2. the **actual normalized provider-request** range;
    3. the **returned bars** (`bars`);
    4. the **coverage watermark**, the latest key the response proves.

    The returned span may decide *whether* an acquisition proves anything,
    but it is never written into fields named `requested_window_*`.

    `coverage_watermark` is `None` whenever the response proves nothing --
    an empty or ambiguous answer, and every failure mode. A failed
    acquisition emits no `ACQUISITION_COVERAGE` and therefore can never
    certify a gap or advance coverage.
    """

    provider: str
    requested_timeframe: str
    #: The **actual normalized provider-request scope**: the first and last
    #: canonical bar-open keys the real outbound call asked for, both
    #: inclusive, exactly as A11A/A11C froze these fields. They are not the
    #: oldest/newest returned key and not the observed response span.
    #:
    #: `None` when the adapter cannot express or prove its real request as a
    #: bounded canonical-key interval -- every accepted cross-asset candle
    #: adapter is count-capped (`limit=`) with no start/end -- or when the
    #: call failed. `None` means no `ACQUISITION_COVERAGE` is emitted at
    #: all: genuine bars are still ingested with their provenance, and owed
    #: keys stay `EVIDENCE_UNAVAILABLE`. Provider limitation becomes
    #: uncertainty, never false completeness.
    requested_window_start: datetime | None
    requested_window_end: datetime | None
    coverage_watermark: datetime | None
    provider_as_of: datetime
    data_semantics: str
    bars: tuple[ForwardEvidenceBar, ...]
    #: One server-owned identity per **real provider call** (§7.2b: "one row
    #: per acquisition"). Retrying the persistence of one result keeps it;
    #: a new call mints a new one. `None` means **no outbound call was
    #: issued** -- a cross-asset capability rejection fails closed before
    #: any transport is touched -- so its presence is the honest test of
    #: whether a provider was actually contacted. A call that was issued
    #: and then failed keeps its id.
    acquisition_request_id: str | None = None
    failure: str | None = None
    #: What A11D *wanted*, kept for audit and for the resolver's own range
    #: arithmetic. Deliberately separate from the proven scope above: the
    #: desired range is not evidence of anything.
    desired_window_start: datetime | None = None
    desired_window_end: datetime | None = None

    @property
    def proves_coverage(self) -> bool:
        return (
            self.coverage_watermark is not None
            and self.requested_window_start is not None
            and self.requested_window_end is not None
        )

    def __post_init__(self) -> None:
        if not self.proves_coverage:
            if self.coverage_watermark is not None:
                raise ForwardTrackingError(
                    "a coverage watermark requires a proven request window"
                )
            return
        assert self.requested_window_start is not None
        assert self.requested_window_end is not None
        assert self.coverage_watermark is not None
        if self.requested_window_start > self.requested_window_end:
            raise ForwardTrackingError("a proven window must be ordered")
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

    That applies to the lower bound as well, which is why a start key whose
    own bar has not closed is refused outright rather than yielding the
    degenerate window `[start, start]`. Such a window looks bounded but
    asks a provider for a bar that cannot exist yet: the forming row is
    filtered out afterwards, so the durable stream stayed safe, but the
    request itself contradicted A11C's `WAITING / NOT_DUE` and spent
    quota before any evidence could exist. `advance_forward_signal()`
    never gets here -- it returns on A11C's own `WAITING` answer without
    calling a provider -- so this is defence in depth against a future
    caller, and it makes "no provider call for a not-due key" structural
    rather than incidental. The exact close instant **is** due, matching
    `classify_absence()` exactly.
    """
    if not on_canonical_grid(start_key, timeframe):
        raise ForwardTrackingError(f"{start_key.isoformat()} is off the {timeframe} grid")
    if expected_close_time(start_key, timeframe) > reference_time:
        raise ForwardTrackingError(
            f"{start_key.isoformat()} is not due at {reference_time.isoformat()}: "
            "its bar has not closed, so no provider may be asked for it"
        )
    step = timedelta(seconds=TIMEFRAME_SECONDS_V2[timeframe])
    end_key = start_key
    while expected_close_time(end_key + step, timeframe) <= reference_time:
        end_key += step
    return start_key, end_key


class CryptoForwardAcquisition:
    """Accepted Binance Spot candles, through an **exactly bounded** request.

    Uses the additive `get_bounded_history()` sibling rather than
    `get_analysis_history()`. The latter requests its own rolling analysis
    window and accepts no caller range, so if a signal's next owed key were
    older than that window, Binance would never be asked for it -- and
    persisting the desired range as the requested one would have recorded a
    request that never happened.

    Crypto is the one surface whose accepted provider boundary genuinely
    supports an explicit bounded range, so here the desired range **is** the
    real outbound request: `get_bounded_history()` sends exactly these two
    inclusive canonical keys (translated into the provider's frozen
    `[start, end)` convention at that boundary), and they are therefore the
    honest value of the frozen `requested_window_*` fields. The watermark
    stays the latest key the response actually proves covered, so a tail
    the provider truncated is never claimed.
    """

    provider = "BINANCE"
    data_semantics = "OHLC"

    def __init__(self, fetch_bounded: Callable[..., Sequence[Candle]]) -> None:
        #: The accepted `TradingModeMarketDataService.get_bounded_history`
        #: bound method, or an equivalent server-owned callable. A11D does
        #: not build a provider client of its own.
        self._fetch_bounded = fetch_bounded

    def acquire(
        self, signal, *, next_market_key: datetime, reference_time: datetime
    ) -> AcquisitionOutcome:
        start, end = _window(
            timeframe=signal.timeframe,
            start_key=next_market_key,
            reference_time=reference_time,
        )
        request_id = uuid4().hex
        base = dict(
            provider=self.provider,
            requested_timeframe=signal.timeframe,
            provider_as_of=reference_time,
            data_semantics=self.data_semantics,
            acquisition_request_id=request_id,
            desired_window_start=start,
            desired_window_end=end,
        )
        try:
            candles = self._fetch_bounded(
                symbol=signal.instrument,
                timeframe=signal.timeframe,
                start_key=start,
                end_key=end,
                reference_time=reference_time,
            )
        except Exception as exc:  # timeout/rate limit/auth/malformed/down
            # No proven scope, no watermark, no coverage event, no gap --
            # operational uncertainty must never become market evidence.
            return AcquisitionOutcome(
                **base,
                requested_window_start=None,
                requested_window_end=None,
                coverage_watermark=None,
                bars=(),
                failure=type(exc).__name__,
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
        # The request scope is `[start, end]` because that is what was
        # actually sent. The watermark is the newest key the response
        # proves: `fetch_klines()` can stop on a partial page, truncating
        # the *tail*, and nothing beyond the newest returned key may be
        # claimed as covered. An answer with no bars at all proves no
        # watermark, so it emits no coverage and certifies no gap.
        watermark = max((bar.market_key for bar in bars), default=None)
        return AcquisitionOutcome(
            **base,
            requested_window_start=start if watermark is not None else None,
            requested_window_end=end if watermark is not None else None,
            coverage_watermark=watermark,
            bars=bars,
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
        """Count-only providers ingest bars but prove **no** request scope.

        Every accepted cross-asset candle adapter takes `limit=` and no
        start/end: `CrossAssetMarketDataGateway.fetch(capability,
        instrument=, limit=)` reaches `fetch_candles(instrument=,
        timeframe=, limit=)` on Twelve Data (`outputsize` clamp), cTrader (a
        fixed trendbar count), and Massive (its own internal lookback).
        A11D therefore cannot name the canonical key interval that was
        actually requested, so it does not invent one from the rows that
        came back.

        The consequence is deliberate and conservative: genuine returned
        bars still become `EVIDENCE_INGESTED` with their provider
        provenance, **no `ACQUISITION_COVERAGE` is emitted**, and every owed
        key the response did not answer stays `EVIDENCE_UNAVAILABLE`. No
        cross-asset `GAP_RECORDED` can be certified from such an
        acquisition -- including the `K0`/`K2`-returned-`K1`-absent shape,
        because `CrossAssetCandle` plus `ensure_ascending_unique()` proves
        only ascending, duplicate-free timestamps: never that `K1` was
        requested, nor that the page was a complete contiguous one, nor that
        a missing middle key is a market gap rather than partial provider
        output.

        This becomes expressible only if an accepted adapter ever exposes a
        real bounded canonical request scope. Until then: provider
        limitation produces uncertainty, never false completeness.
        """
        start, end = _window(
            timeframe=signal.timeframe,
            start_key=next_market_key,
            reference_time=reference_time,
        )
        unproven = dict(
            requested_window_start=None,
            requested_window_end=None,
            coverage_watermark=None,
            bars=(),
        )
        try:
            capability = self._capability(signal)
        except ForwardTrackingError as exc:
            # Fails closed through the accepted evidence-unavailable path
            # rather than raising out of ingestion -- and **no
            # `acquisition_request_id` is minted**, because the rejection
            # happens before any transport is touched. The id names a real
            # provider call; stamping one here reported an acquisition that
            # never left the process. A gateway failure *after* the call
            # was issued is different and keeps its id below.
            return AcquisitionOutcome(
                provider="NONE",
                requested_timeframe=signal.timeframe,
                provider_as_of=reference_time,
                data_semantics="OHLC",
                acquisition_request_id=None,
                desired_window_start=start,
                desired_window_end=end,
                failure=str(exc),
                **unproven,
            )
        # Minted only now, immediately before the real outbound call.
        request_id = uuid4().hex
        base = dict(
            provider=capability.provider,
            requested_timeframe=signal.timeframe,
            provider_as_of=reference_time,
            data_semantics="OHLC",
            acquisition_request_id=request_id,
            desired_window_start=start,
            desired_window_end=end,
        )
        step = timedelta(seconds=TIMEFRAME_SECONDS_V2[signal.timeframe])
        limit = int((end - start) / step) + 1
        try:
            # The same instant this method already validates against. Bar
            # closedness is decided inside the adapter, and A11D re-filters
            # on `expected_close_time(...) <= reference_time` below -- so
            # leaving the adapter on its own wall clock made the two
            # disagree by the request's own duration. Stating the instant
            # makes closedness reproducible rather than skew-dependent.
            # It saves **no** provider request: the call is issued either
            # way and `limit` comes from the window, not from the clock.
            # Nothing about the evidence, causal cut, `provider_as_of`,
            # coverage or fail-closed rules changes either: the bar that is
            # dropped is the same bar, dropped one layer earlier.
            rows = self._gateway.fetch(
                capability,
                instrument=signal.instrument,
                limit=limit,
                reference_time=reference_time,
            )
        except Exception as exc:
            return AcquisitionOutcome(**base, failure=type(exc).__name__, **unproven)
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
        # Bars yes, coverage no: `unproven` carries the null window and null
        # watermark, and only `bars` is replaced.
        return AcquisitionOutcome(**base, **{**unproven, "bars": bars})


def acquisition_for(signal, *, crypto, cross_asset):
    """Dispatch on the sealed surface. No other surface is observed."""
    if signal.surface is ForwardSurface.CRYPTO_V3:
        return crypto
    if signal.surface is ForwardSurface.CROSS_ASSET:
        return cross_asset
    raise ForwardTrackingError(f"no forward acquisition for {signal.surface}")


_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
