"""A3B3 AI orchestration services — no FastAPI import here, kept thin and
independently testable, exactly like `analysis_service.py`'s own
`AnalysisHttpService`.

Both services take an already-constructed analysis-acquisition
collaborator (duck-typed: anything exposing
`build_analysis(*, symbol, timeframe) -> AnalysisBuildResult`, matching
`AnalysisHttpService`'s own public signature exactly — usually the real
`AnalysisHttpService`, but a test may substitute a stub that returns a
canned `AnalysisBuildResult` directly) and a provider *factory* (a
zero-argument callable returning a provider or `None`, never an
already-constructed provider) so that:

- the synchronous, `httpx`-based `AnalysisHttpService.build_analysis()`
  never runs directly on the asyncio event loop (it is offloaded to
  Starlette's worker thread pool via `run_in_threadpool`);
- a Gemini provider is constructed — if at all — only *after* the
  deterministic analysis has already succeeded and the corresponding A1/
  A2 context has already been built successfully;
- a provider builder raising an ordinary `Exception` (configuration,
  SDK-client construction, or a future SDK regression) degrades to
  "provider unavailable" rather than failing the whole request;
- the provider is always closed (`await provider.aclose()`) exactly once,
  in a `finally` block, for every outcome — success, every AI failure
  status, and an unexpected service error — and a cleanup exception from
  `aclose()` itself is swallowed rather than replacing an already-valid
  response. `BaseException` is never caught anywhere in this module.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from starlette.concurrency import run_in_threadpool

from app.analysis import AnalysisBuildResult, ExplanationContextUnrepresentableRiskStateError
from app.chart_review import ChartImagePayload, ChartReviewResult, ChartReviewService
from app.chart_review.provider import ChartVisionProvider
from app.explanations import ExplanationService
from app.explanations.provider import ExplanationProvider

from .ai_models import (
    ExplanationHttpResponse,
    context_unavailable_result,
    map_internal_explanation_allowlist,
)


class _AnalysisAcquirer(Protocol):
    def build_analysis(self, *, symbol: str, timeframe: str) -> AnalysisBuildResult: ...


async def _safe_aclose(provider: object | None) -> None:
    """Close an actually-constructed provider, swallowing any ordinary
    exception from `aclose()` itself so a cleanup failure never replaces
    an already-valid response. `BaseException` is never caught."""
    if provider is None:
        return
    try:
        await provider.aclose()  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001 - deliberate cleanup-failure boundary
        pass


def _safe_build_provider(factory: Callable[[], object | None]) -> object | None:
    """Invoke a provider factory, treating any ordinary `Exception` it
    raises (configuration, SDK-client construction, a future SDK
    regression) as "provider unavailable" rather than letting it fail the
    whole request. `BaseException` is never caught."""
    try:
        return factory()
    except Exception:  # noqa: BLE001 - deliberate provider-construction boundary
        return None


class ExplanationHttpService:
    """A3B3 orchestration for `POST /api/v1/explanations/{symbol}`."""

    def __init__(
        self,
        analysis_service: _AnalysisAcquirer,
        provider_factory: Callable[[], ExplanationProvider | None],
    ) -> None:
        self._analysis_service = analysis_service
        self._provider_factory = provider_factory

    async def explain(self, *, symbol: str, timeframe: str) -> ExplanationHttpResponse:
        build = await run_in_threadpool(
            self._analysis_service.build_analysis, symbol=symbol, timeframe=timeframe
        )

        try:
            context = build.build_analysis_context()
        except ExplanationContextUnrepresentableRiskStateError:
            # The deterministic snapshot remains fully valid and
            # unchanged; only AI Explanation degrades. No provider is
            # ever constructed or called for this branch.
            return ExplanationHttpResponse(
                analysis=build.analysis,
                ai_explanation=context_unavailable_result(),
            )

        provider = _safe_build_provider(self._provider_factory)
        try:
            internal = await ExplanationService(provider).explain(context)
        finally:
            await _safe_aclose(provider)

        return ExplanationHttpResponse(
            analysis=build.analysis,
            ai_explanation=map_internal_explanation_allowlist(internal),
        )


class ChartReviewHttpService:
    """A3B3 orchestration for `POST /api/v1/chart-review/{symbol}`. The
    injected `analysis_service` must never resolve a `ReferenceQuote` —
    see `get_chart_review_analysis_service` in `chart_review.py`, which
    always constructs `AnalysisHttpService(..., quote_service=None, ...)`
    for this route, mechanically guaranteeing zero reference-quote
    provider calls."""

    def __init__(
        self,
        analysis_service: _AnalysisAcquirer,
        provider_factory: Callable[[], ChartVisionProvider | None],
    ) -> None:
        self._analysis_service = analysis_service
        self._provider_factory = provider_factory

    async def review(
        self, *, symbol: str, timeframe: str, payload: ChartImagePayload
    ) -> ChartReviewResult:
        build = await run_in_threadpool(
            self._analysis_service.build_analysis, symbol=symbol, timeframe=timeframe
        )
        context = build.build_chart_review_context()

        provider = _safe_build_provider(self._provider_factory)
        try:
            return await ChartReviewService(provider).review(
                context,
                payload,
                user_selected_symbol=build.candle.symbol,
                user_selected_timeframe=build.candle.timeframe,
            )
        finally:
            await _safe_aclose(provider)
