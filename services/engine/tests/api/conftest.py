"""Shared helpers for A3B1/A3B2 analysis-endpoint tests.

Two levels, mirroring `tests/market_data/test_api.py`'s own pattern:

- `StubMarketDataService`/`StubQuoteService` record the exact kwargs
  `AnalysisHttpService` passes to them and return a pre-built result —
  for testing `AnalysisHttpService`'s own acquisition-window/clock logic
  in isolation.
- `WavyKlineProvider` is a fake Binance klines provider
  (`.fetch_klines(...)`) returning real raw kline rows spanning the exact
  requested range, so a real `MarketDataService` + the real
  `app.analysis` pipeline can be exercised end-to-end through the actual
  HTTP route — proving real composition, not a hand-built shortcut.
  `FakeTradesProvider` is the equivalent for A3B2's reference-quote
  provider (`.fetch_latest(...)`), and `MockBinanceTransport` builds a
  real `httpx.MockTransport`-backed `BinanceReferenceQuoteProvider` for
  end-to-end tests that must inspect the actual outbound HTTP request.

**Every A3B1/A3B2 `TestClient` test must override `get_quote_service`**
(directly or via `tests.api.test_analysis._use()`'s own default
`StubQuoteService(result=None)`) — see `test_no_test_can_reach_the_real_
binance_base_url` in `test_analysis.py` for the structural guard.

A3B3 additions: `StubAnalysisAcquirer` stands in for `AnalysisHttpService`
in `ExplanationHttpService`/`ChartReviewHttpService`-level tests (duck-
typed: only `build_analysis(*, symbol, timeframe)` is required).
`FakeExplanationProvider`/`FakeChartVisionProvider` are deterministic
fake A1/A2 providers. `broken_context_unavailable_build_result()`
synthesizes the one `AnalysisBuildResult` shape that trips A3A's own
`ExplanationContextUnrepresentableRiskStateError` guard (not reachable
through the real pipeline — see `tests/analysis/
test_explanation_context_compatibility.py`, whose technique this
mirrors). **Every A3B3 `TestClient` test must also override
`get_explanation_provider_factory`/`get_chart_vision_provider_factory`**
— see `test_ai_boundaries.py` for the structural guard.
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.analysis import ReferenceQuote
from app.analysis.service import build_analysis_snapshot
from app.explanations.models import ProviderResponse
from app.explanations.provider import ProviderError
from app.market_data.models import Candle
from app.market_data.symbols import TIMEFRAME_SECONDS
from app.reference_quotes.errors import ReferenceQuoteError
from app.reference_quotes.models import QuoteObservation

REFERENCE_TIME = datetime(2024, 6, 1, tzinfo=UTC)


class StubMarketDataService:
    def __init__(self, *, result: list[Candle] | None = None, error: Exception | None = None):
        self.result = result if result is not None else []
        self.error = error
        self.calls: list[dict] = []

    def get_candles(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.result


class StubQuoteService:
    """Stands in for `ReferenceQuoteService` in `AnalysisHttpService`-level
    tests. Never touches the network. Matches the real service's own
    never-raises contract: it always simply returns `self.result`
    (`ReferenceQuote | None`)."""

    def __init__(self, *, result: ReferenceQuote | None = None):
        self.result = result
        self.calls: list[dict] = []

    def fetch_reference_quote(self, **kwargs):
        self.calls.append(kwargs)
        return self.result


class StubQuoteProvider:
    """A fake `ReferenceQuoteProvider` for `ReferenceQuoteService`-level
    tests: returns a fixed `QuoteObservation` or raises a fixed
    `ReferenceQuoteError`, recording every `fetch_latest()` call."""

    def __init__(
        self,
        *,
        result: QuoteObservation | None = None,
        error: ReferenceQuoteError | None = None,
    ) -> None:
        self.result = result
        self.error = error
        self.calls: list[str] = []

    def fetch_latest(self, symbol: str) -> QuoteObservation:
        self.calls.append(symbol)
        if self.error is not None:
            raise self.error
        assert self.result is not None
        return self.result


def make_candles(
    closes: Sequence[float],
    *,
    timeframe: str = "H1",
    symbol: str = "BTCUSDT",
    start: datetime = REFERENCE_TIME - timedelta(hours=200),
    fetched_at: datetime = REFERENCE_TIME,
) -> list[Candle]:
    secs = TIMEFRAME_SECONDS.get(timeframe, 3600)
    interval = timedelta(seconds=secs)
    candles: list[Candle] = []
    prev_close = closes[0]
    for i, close in enumerate(closes):
        o = prev_close
        hi = max(o, close) * 1.005
        lo = min(o, close) * 0.995
        vol = 1000.0 + i
        open_time = start + interval * i
        candles.append(
            Candle(
                symbol=symbol,
                timeframe=timeframe,
                open_time=open_time,
                close_time=open_time + interval - timedelta(milliseconds=1),
                open=Decimal(str(o)),
                high=Decimal(str(hi)),
                low=Decimal(str(lo)),
                close=Decimal(str(close)),
                volume=Decimal(str(vol)),
                quote_volume=Decimal(str(vol)),
                trade_count=1,
                is_closed=True,
                fetched_at=fetched_at,
            )
        )
        prev_close = close
    return candles


def wavy_closes(n: int) -> list[float]:
    return [100.0 + 10.0 * math.sin(i / 5.0) + i * 0.05 for i in range(n)]


def kline_row(
    open_ms: int,
    *,
    interval_ms: int,
    open: str,
    high: str,
    low: str,
    close: str,
    volume: str = "1000.0",
    quote_volume: str = "1000.0",
    trades: int = 1,
) -> list:
    """One Binance Spot kline row in the real 12-field shape."""
    close_ms = open_ms + interval_ms - 1
    return [
        open_ms,
        open,
        high,
        low,
        close,
        volume,
        close_ms,
        quote_volume,
        trades,
        "0",
        "0",
        "0",
    ]


class WavyKlineProvider:
    """A fake Binance provider returning deterministic, real-shaped
    kline rows covering exactly the `[start_ms, end_ms)` window it is
    asked for, at the requested `interval_ms` — including, when
    `extra_forming_bar=True`, one additional row starting exactly at
    `end_ms` to simulate a currently-forming (not yet closed) candle
    that a live exchange could still include in that range."""

    def __init__(self, *, extra_forming_bar: bool = False) -> None:
        self.calls: list[dict] = []
        self.extra_forming_bar = extra_forming_bar

    def fetch_klines(
        self, *, symbol: str, interval: str, start_ms: int, end_ms: int, interval_ms: int
    ) -> list[list]:
        self.calls.append(
            dict(symbol=symbol, interval=interval, start_ms=start_ms, end_ms=end_ms)
        )
        rows = []
        i = 0
        open_ms = start_ms
        stop_ms = end_ms + interval_ms if self.extra_forming_bar else end_ms
        prev_close = 100.0
        while open_ms < stop_ms:
            close = 100.0 + 10.0 * math.sin(i / 5.0) + i * 0.05
            o = prev_close
            hi = max(o, close) * 1.005
            lo = min(o, close) * 0.995
            vol = 1000.0 + i
            rows.append(
                kline_row(
                    open_ms,
                    interval_ms=interval_ms,
                    open=f"{o:.8f}",
                    high=f"{hi:.8f}",
                    low=f"{lo:.8f}",
                    close=f"{close:.8f}",
                    volume=f"{vol:.8f}",
                    quote_volume=f"{vol:.8f}",
                )
            )
            prev_close = close
            open_ms += interval_ms
            i += 1
        return rows


class FakeTradesProvider:
    """A fake `ReferenceQuoteProvider` returning a fixed, real-shaped
    `GET /api/v3/trades` observation for real end-to-end tests through
    `MarketDataService`/`ReferenceQuoteService` together — proving real
    composition rather than a hand-built shortcut."""

    def __init__(
        self,
        *,
        price: str = "65432.10000000",
        as_of: datetime,
        symbol: str = "BTCUSDT",
    ) -> None:
        self.price = price
        self.as_of = as_of
        self.symbol = symbol
        self.calls: list[str] = []

    def fetch_latest(self, symbol: str) -> QuoteObservation:
        self.calls.append(symbol)
        return QuoteObservation(
            symbol=self.symbol,
            price=Decimal(self.price),
            source="BINANCE_SPOT_LAST_TRADE",
            as_of=self.as_of,
        )


# --- A3B3: AI orchestration test fakes -------------------------------------


class StubAnalysisAcquirer:
    """Duck-typed stand-in for `AnalysisHttpService` in
    `ExplanationHttpService`/`ChartReviewHttpService`-level tests: returns
    a pre-built `AnalysisBuildResult` (or raises a pre-built exception)
    directly, recording every `build_analysis()` call."""

    def __init__(self, *, result=None, error: Exception | None = None):
        self.result = result
        self.error = error
        self.calls: list[dict] = []

    def build_analysis(self, *, symbol: str, timeframe: str):
        self.calls.append({"symbol": symbol, "timeframe": timeframe})
        if self.error is not None:
            raise self.error
        return self.result

    def build_chart_review_context(self, *, symbol: str, timeframe: str):
        self.calls.append({"symbol": symbol, "timeframe": timeframe})
        if self.error is not None:
            raise self.error
        return self.result.build_chart_review_context()


def valid_explanation_output_payload(fact_id: str = "technical.bias") -> dict:
    """A minimal, schema-conformant, fully-grounded raw provider payload
    — mirrors `tests/explanations/conftest.py`'s own
    `valid_output_payload()`. `"technical.bias"` is always present in the
    fact catalog regardless of risk status."""
    return {
        "market_context": "The market is trading near its recent range on the H1 timeframe.",
        "why_technical_bias_exists": "The technical score reflects the current trend stack.",
        "supporting_evidence": [
            {"statement": "Technical Bias favors the current direction.", "fact_refs": [fact_id]}
        ],
        "contradicting_evidence": [
            {
                "statement": "No significant contradicting evidence was found.",
                "fact_refs": [fact_id],
            }
        ],
        "risk_invalidation": "A close back past the invalidation level would change this.",
        "what_would_change_interpretation": "A reversal in trend structure would change this.",
        "limitations": ["This explanation covers only the supplied facts."],
    }


class FakeExplanationProvider:
    """A deterministic fake `ExplanationProvider`. Exactly one of
    `response`/`provider_error`/`raise_timeout`/`raise_unexpected` should
    be set to select the outcome; `generate()` records every call."""

    def __init__(
        self,
        *,
        response: ProviderResponse | None = None,
        provider_error: ProviderError | None = None,
        raise_timeout: bool = False,
        raise_unexpected: Exception | None = None,
    ) -> None:
        self.response = response
        self.provider_error = provider_error
        self.raise_timeout = raise_timeout
        self.raise_unexpected = raise_unexpected
        self.calls = 0
        self.closed = 0
        self.close_should_raise: Exception | None = None

    async def generate(self, request) -> ProviderResponse:
        self.calls += 1
        if self.raise_timeout:
            raise TimeoutError("simulated timeout")
        if self.raise_unexpected is not None:
            raise self.raise_unexpected
        if self.provider_error is not None:
            raise self.provider_error
        assert self.response is not None
        return self.response

    async def aclose(self) -> None:
        self.closed += 1
        if self.close_should_raise is not None:
            raise self.close_should_raise


def make_available_explanation_response(
    *, provider: str = "fake-provider", model: str = "fake-model-v1"
) -> ProviderResponse:
    return ProviderResponse(
        provider=provider, model=model, output=valid_explanation_output_payload()
    )


class FakeChartVisionProvider:
    """A deterministic fake `ChartVisionProvider`. Exactly one of
    `response`/`provider_error`/`raise_timeout`/`raise_unexpected` should
    be set to select the outcome; `generate()` records every call."""

    def __init__(
        self,
        *,
        response=None,
        provider_error: Exception | None = None,
        raise_timeout: bool = False,
        raise_unexpected: Exception | None = None,
    ) -> None:
        self.response = response
        self.provider_error = provider_error
        self.raise_timeout = raise_timeout
        self.raise_unexpected = raise_unexpected
        self.calls = 0
        self.closed = 0
        self.close_should_raise: Exception | None = None

    async def generate(self, request, payload):
        self.calls += 1
        if self.raise_timeout:
            raise TimeoutError("simulated timeout")
        if self.raise_unexpected is not None:
            raise self.raise_unexpected
        if self.provider_error is not None:
            raise self.provider_error
        assert self.response is not None
        return self.response

    async def aclose(self) -> None:
        self.closed += 1
        if self.close_should_raise is not None:
            raise self.close_should_raise


def make_available_chart_vision_response(
    *, output: dict | None = None, provider: str = "fake-provider", model: str = "fake-model-v1"
):
    from app.chart_review.models import ChartVisionProviderResponse

    return ChartVisionProviderResponse(
        provider=provider, model=model, output=output if output is not None else {"readable": True}
    )


def broken_context_unavailable_build_result(*, symbol: str = "BTCUSDT"):
    """Synthesize the one `AnalysisBuildResult` shape that trips A3A's
    `ExplanationContextUnrepresentableRiskStateError` guard: a directional
    Technical Bias, an `AVAILABLE` risk scenario (a trusted quote existed
    and `evaluate_risk()` ran), but `risk_decision.entry is None`. Not
    reachable through the real pipeline under the current accepted
    `risk-v0.1` implementation — constructed here by taking a real,
    successful directional+quote result and synthetically replacing its
    `risk_decision`, exactly mirroring `tests/analysis/
    test_explanation_context_compatibility.py`'s own technique."""
    closes = [100.0 + 0.05 * i for i in range(140)]
    candles = make_candles(closes, symbol=symbol, start=REFERENCE_TIME - timedelta(hours=200))
    quote = ReferenceQuote(
        symbol=symbol, price=candles[-1].close, source="TEST", as_of=REFERENCE_TIME
    )
    result = build_analysis_snapshot(candles, reference_quote=quote)
    assert result.analysis.technical_analysis.technical_bias.value != "NO_TRADE"
    assert result.analysis.risk_scenario.status.value == "AVAILABLE"
    unrepresentable_risk_decision = result.risk_decision.model_copy(update={"entry": None})
    return dataclasses.replace(result, risk_decision=unrepresentable_risk_decision)
