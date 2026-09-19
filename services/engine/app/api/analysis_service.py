"""Server-owned market-data acquisition + A3A composition for A3B1's
deterministic analysis HTTP boundary.

No FastAPI import here — this is a plain service layer, kept thin and
testable independently of the route. It never constructs/mutates a
`Candle` itself (the accepted `MarketDataService` owns normalization,
canonical symbol/timeframe handling, parsing, gap validation, and
closed-candle filtering) and never performs feature/signal/risk
calculation itself (the accepted `app.analysis.build_analysis_snapshot()`
owns that).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from app.analysis import AnalysisBuildResult, build_analysis_snapshot
from app.market_data.service import MarketDataService
from app.market_data.symbols import TIMEFRAME_SECONDS, validate_timeframe

#: Recent closed-candle history requested per analysis request.
#: Intentionally above `features-v0.1`'s EMA100-bound warm-up requirement
#: (~100 bars) so the latest `FeatureRow` A3A selects is reliably
#: `is_ready`. A pure operational constant of this HTTP boundary — not a
#: feature-engine contract value, and not duplicated from one.
ANALYSIS_HISTORY_BARS = 140

#: Extra bars requested beyond `ANALYSIS_HISTORY_BARS`. A `[start, end)`
#: window ending at `reference_time` still spans the currently-forming
#: (not yet closed) candle at that boundary; `MarketDataService` filters
#: it out via `filter_closed()`, so this margin ensures that filtering
#: never drops the closed-candle count below `ANALYSIS_HISTORY_BARS`.
_HISTORY_MARGIN_BARS = 5


def default_clock() -> datetime:
    """Production default server clock. Tests inject a fixed UTC
    datetime instead, so acquisition range and closed-candle filtering
    are deterministic offline."""
    return datetime.now(tz=UTC)


class AnalysisHttpService:
    """Fetches server-owned, authoritative candles via the accepted
    `MarketDataService`, then composes them through the accepted A3A
    `build_analysis_snapshot()`. Beyond the caller's public
    `symbol`/`timeframe` selection, no client-authored fact ever reaches
    this class — no candles, no current price, no feature/signal/risk
    values. This slice (A3B1) has no live `ReferenceQuote` source, so
    every analysis is built with `reference_quote=None`."""

    def __init__(
        self,
        market_data_service: MarketDataService,
        *,
        clock: Callable[[], datetime] = default_clock,
    ) -> None:
        self._market_data_service = market_data_service
        self._clock = clock

    def build_analysis(self, *, symbol: str, timeframe: str) -> AnalysisBuildResult:
        canonical_timeframe = validate_timeframe(timeframe)
        interval_seconds = TIMEFRAME_SECONDS[canonical_timeframe]

        reference_time = self._clock()
        total_bars = ANALYSIS_HISTORY_BARS + _HISTORY_MARGIN_BARS
        start = reference_time - timedelta(seconds=interval_seconds * total_bars)

        candles = self._market_data_service.get_candles(
            symbol=symbol,
            timeframe=timeframe,
            start=start,
            end=reference_time,
            reference_time=reference_time,
        )

        # reference_quote=None is deliberate for A3B1: there is no
        # concrete authoritative live quote source yet (that is A3B2).
        # build_analysis_snapshot() itself guarantees this yields
        # risk_scenario.status == UNAVAILABLE_NO_REFERENCE_ENTRY, never a
        # candle.close/next-bar-open/AI/user-entered substitute.
        return build_analysis_snapshot(candles, reference_quote=None)
