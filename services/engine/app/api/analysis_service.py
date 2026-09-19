"""Server-owned market-data acquisition + A3A composition for A3B1's
deterministic analysis HTTP boundary.

No FastAPI import here — this is a plain service layer, kept thin and
testable independently of the route. It never constructs/mutates a
`Candle` itself (the accepted `MarketDataService` owns normalization,
canonical symbol/timeframe handling, parsing, gap validation, and
closed-candle filtering) and never performs feature/signal/risk
calculation itself (the accepted `app.analysis.build_analysis_snapshot()`
owns that).

A3B2 adds one optional collaborator: a `ReferenceQuoteService` (see
`app.reference_quotes`) that resolves a fresh, trusted `ReferenceQuote`
for the same request, or `None` if no usable one is currently available.
That service never raises — a missing/stale/invalid/rate-limited quote
degrades only `risk_scenario`, never the deterministic candle analysis
itself.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from app.analysis import AnalysisBuildResult, build_analysis_snapshot
from app.market_data.service import MarketDataService
from app.market_data.symbols import TIMEFRAME_SECONDS, validate_symbol, validate_timeframe
from app.reference_quotes import ReferenceQuoteService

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
    `MarketDataService`, resolves an optional fresh `ReferenceQuote` via
    `ReferenceQuoteService`, then composes both through the accepted A3A
    `build_analysis_snapshot()`. Beyond the caller's public
    `symbol`/`timeframe` selection, no client-authored fact ever reaches
    this class — no candles, no current price, no feature/signal/risk
    values, no quote metadata. When `quote_service` is omitted (A3B1's
    original shape) every analysis is built with `reference_quote=None`,
    exactly as before A3B2."""

    def __init__(
        self,
        market_data_service: MarketDataService,
        *,
        quote_service: ReferenceQuoteService | None = None,
        clock: Callable[[], datetime] = default_clock,
    ) -> None:
        self._market_data_service = market_data_service
        self._quote_service = quote_service
        self._clock = clock

    def build_analysis(self, *, symbol: str, timeframe: str) -> AnalysisBuildResult:
        # Symbol (and timeframe) are validated before any network call —
        # an invalid symbol must never cause reference-quote traffic, and
        # an invalid timeframe must never cause either quote or candle
        # traffic. `MarketDataService.get_candles()` re-validates both
        # internally too (defense in depth, not duplication of logic —
        # the same `app.market_data.symbols` functions are reused here).
        canonical_symbol = validate_symbol(symbol)
        canonical_timeframe = validate_timeframe(timeframe)
        interval_seconds = TIMEFRAME_SECONDS[canonical_timeframe]

        reference_time = self._clock()

        reference_quote = None
        if self._quote_service is not None:
            reference_quote = self._quote_service.fetch_reference_quote(
                symbol=canonical_symbol, reference_time=reference_time
            )

        total_bars = ANALYSIS_HISTORY_BARS + _HISTORY_MARGIN_BARS
        start = reference_time - timedelta(seconds=interval_seconds * total_bars)

        candles = self._market_data_service.get_candles(
            symbol=symbol,
            timeframe=timeframe,
            start=start,
            end=reference_time,
            reference_time=reference_time,
        )

        # reference_quote is None whenever no concrete quote source is
        # configured, or the quote service could not obtain a fresh,
        # usable observation (unavailable/rate-limited/stale/invalid —
        # ReferenceQuoteService never raises for any of those).
        # build_analysis_snapshot() itself guarantees that yields
        # risk_scenario.status == UNAVAILABLE_NO_REFERENCE_ENTRY, never a
        # candle.close/next-bar-open/AI/user-entered substitute.
        return build_analysis_snapshot(candles, reference_quote=reference_quote)
