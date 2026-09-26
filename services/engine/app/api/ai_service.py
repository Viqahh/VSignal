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
from app.chart_review import (
    ChartImagePayload,
    ChartReviewContext,
    ChartReviewResult,
    ChartReviewService,
)
from app.chart_review.provider import ChartVisionProvider
from app.explanations import ExplanationService
from app.explanations.provider import ExplanationProvider
from app.explanations.v3 import build_v3_explanation_input
from app.multi_strategy.analysis import AnalysisBuildResultV3

from .ai_models import (
    ExplanationHttpResponse,
    ExplanationV3HttpResponse,
    context_unavailable_result,
    map_internal_explanation_allowlist,
)


class _AnalysisAcquirer(Protocol):
    def build_analysis(self, *, symbol: str, timeframe: str) -> AnalysisBuildResult: ...


class _AnalysisV3Acquirer(Protocol):
    def build_analysis(
        self,
        *,
        symbol: str,
        timeframe: str,
        trading_style: str,
        strategy_family: str,
    ) -> AnalysisBuildResultV3: ...


class _ChartReviewContextAcquirer(Protocol):
    def build_chart_review_context(
        self, *, symbol: str, timeframe: str
    ) -> ChartReviewContext: ...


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


class ExplanationV3HttpService:
    """D165 orchestration over the exact v3 deterministic artifact."""

    def __init__(
        self,
        analysis_service: _AnalysisV3Acquirer,
        provider_factory: Callable[[], ExplanationProvider | None],
    ) -> None:
        self._analysis_service = analysis_service
        self._provider_factory = provider_factory

    async def explain(
        self,
        *,
        symbol: str,
        timeframe: str,
        trading_style: str,
        strategy_family: str,
    ) -> ExplanationV3HttpResponse:
        build = await run_in_threadpool(
            self._analysis_service.build_analysis,
            symbol=symbol,
            timeframe=timeframe,
            trading_style=trading_style,
            strategy_family=strategy_family,
        )
        facts, provenance = build_v3_explanation_input(build)
        provider = _safe_build_provider(self._provider_factory)
        try:
            internal = await ExplanationService(provider, surface="CRYPTO_V3").explain_facts(
                facts=facts,
                provenance=provenance,
            )
        finally:
            await _safe_aclose(provider)
        return ExplanationV3HttpResponse(
            analysis=build.analysis,
            ai_explanation=map_internal_explanation_allowlist(internal),
        )


class ChartReviewHttpService:
    """Chart Review orchestration over a server-owned context acquirer."""

    def __init__(
        self,
        analysis_service: _ChartReviewContextAcquirer,
        provider_factory: Callable[[], ChartVisionProvider | None],
    ) -> None:
        self._analysis_service = analysis_service
        self._provider_factory = provider_factory

    async def review(
        self, *, symbol: str, timeframe: str, payload: ChartImagePayload
    ) -> ChartReviewResult:
        context = await run_in_threadpool(
            self._analysis_service.build_chart_review_context,
            symbol=symbol,
            timeframe=timeframe,
        )

        provider = _safe_build_provider(self._provider_factory)
        try:
            return await ChartReviewService(provider).review(
                context,
                payload,
                user_selected_symbol=context.selected_symbol,
                user_selected_timeframe=context.selected_timeframe,
            )
        finally:
            await _safe_aclose(provider)
