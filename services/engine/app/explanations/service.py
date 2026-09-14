"""``ExplanationService`` — orchestrates one AI Explanation over a
server-owned ``AnalysisContext``.

No public FastAPI route calls this yet; it is an internal service consumed
directly by trusted server code (A3 will decide how/whether to expose it).
"""

from __future__ import annotations

import asyncio
import time

from pydantic import ValidationError

from .claims import validate_claims
from .context import AnalysisContext
from .facts import build_fact_catalog
from .grounding import validate_fact_references, validate_numeric_grounding
from .models import (
    EXPLANATION_CONTRACT_VERSION,
    EXPLANATION_PROMPT_VERSION,
    EXPLANATION_SCHEMA_VERSION,
    ExplanationProvenance,
    ExplanationResult,
    ExplanationStatus,
    ProviderExplanationOutput,
    ProviderResponse,
)
from .prompt import ExplanationProviderRequest, build_provider_request
from .provider import ExplanationProvider, ProviderError

#: Frozen A1A retry/timeout policy. A future A1B provider adapter does not
#: change these values without a new, separately reviewed decision.
#:
#: TIMEOUT_SECONDS was raised from 10.0 to 15.0 after a controlled A1B
#: live-latency diagnostic (real GeminiExplanationProvider, real Gemini
#: request, synthetic AnalysisContext, no live Binance) observed a valid
#: AVAILABLE response at 10.947s elapsed -- above the old 10.0s per-attempt
#: budget, which was demonstrably too aggressive for real Gemini latency.
#: 15.0 gives that observed latency bounded headroom without moving to a
#: per-attempt budget as large as the two-attempt worst case (~30s) would
#: allow if raised further. MAX_ATTEMPTS is unchanged.
MAX_ATTEMPTS = 2
TIMEOUT_SECONDS = 15.0


class ExplanationService:
    def __init__(
        self,
        provider: ExplanationProvider | None,
        *,
        timeout_seconds: float = TIMEOUT_SECONDS,
        max_attempts: int = MAX_ATTEMPTS,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be > 0")
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        self._provider = provider
        self._timeout_seconds = timeout_seconds
        self._max_attempts = max_attempts

    async def explain(self, context: AnalysisContext) -> ExplanationResult:
        provenance = _build_provenance(context)

        if self._provider is None:
            return ExplanationResult(status=ExplanationStatus.UNAVAILABLE, provenance=provenance)

        fact_catalog = build_fact_catalog(context)
        request = build_provider_request(fact_catalog)
        allowed_fact_ids = frozenset(request.allowed_fact_ids)

        response, timed_out, provider_error = await self._generate_with_retry(request)

        if response is None:
            if timed_out:
                return ExplanationResult(status=ExplanationStatus.TIMEOUT, provenance=provenance)
            no_response_detail = "provider produced no response"
            detail = str(provider_error) if provider_error is not None else no_response_detail
            return ExplanationResult(
                status=ExplanationStatus.PROVIDER_ERROR,
                provenance=provenance,
                failure_detail=detail,
            )

        latency_ms, output = response

        try:
            sections = ProviderExplanationOutput.model_validate(output.output)
        except ValidationError as exc:
            return ExplanationResult(
                status=ExplanationStatus.INVALID_RESPONSE,
                provenance=provenance,
                failure_detail=str(exc),
            )

        if not validate_fact_references(sections, allowed_fact_ids):
            return ExplanationResult(
                status=ExplanationStatus.GROUNDING_FAILURE,
                provenance=provenance,
                failure_detail="unknown fact reference",
            )

        if not validate_numeric_grounding(sections, fact_catalog):
            return ExplanationResult(
                status=ExplanationStatus.GROUNDING_FAILURE,
                provenance=provenance,
                failure_detail="unsupported numeric claim",
            )

        claim_hit = validate_claims(sections)
        if claim_hit is not None:
            return ExplanationResult(
                status=ExplanationStatus.INVALID_RESPONSE,
                provenance=provenance,
                failure_detail=f"unsupported claim: {claim_hit}",
            )

        return ExplanationResult(
            status=ExplanationStatus.AVAILABLE,
            provenance=provenance,
            sections=sections,
            provider=output.provider,
            model=output.model,
            latency_ms=latency_ms,
            token_usage=output.token_usage,
        )

    async def _generate_with_retry(
        self, request: ExplanationProviderRequest
    ) -> tuple[tuple[float, ProviderResponse] | None, bool, ProviderError | None]:
        timed_out = False
        provider_error: ProviderError | None = None
        start = time.monotonic()

        attempts = 0
        while attempts < self._max_attempts:
            attempts += 1
            try:
                output = await asyncio.wait_for(
                    self._provider.generate(request), timeout=self._timeout_seconds
                )
                latency_ms = (time.monotonic() - start) * 1000.0
                return (latency_ms, output), False, None
            except TimeoutError:
                timed_out = True
                provider_error = None
                continue
            except ProviderError as exc:
                timed_out = False
                provider_error = exc
                if not exc.retryable:
                    break
                continue
            except Exception as exc:  # noqa: BLE001 - last-resort provider-failure boundary
                # An ordinary, unexpected exception from a future provider
                # adapter must never escape as an application exception or
                # break deterministic analysis (A0 §"graceful AI fallback").
                # A well-behaved adapter should translate its own expected
                # SDK/network failures into ProviderError instead of
                # reaching this branch; this is the safety net for the
                # unexpected case only. BaseException (CancelledError,
                # KeyboardInterrupt, SystemExit) is deliberately not caught.
                timed_out = False
                provider_error = ProviderError(
                    f"unexpected provider exception: {exc!r}", retryable=False
                )
                break

        return None, timed_out, provider_error


def _build_provenance(context: AnalysisContext) -> ExplanationProvenance:
    return ExplanationProvenance(
        context_version=context.context_version,
        contract_version=EXPLANATION_CONTRACT_VERSION,
        prompt_version=EXPLANATION_PROMPT_VERSION,
        schema_version=EXPLANATION_SCHEMA_VERSION,
        symbol=context.candle.symbol,
        timeframe=context.candle.timeframe,
        analysis_open_time=context.candle.open_time,
        market_data_as_of=context.market_data_as_of,
        market_data_provider=context.candle.provider,
        technical_bias=context.signal.direction.value,
        strategy_version=context.signal.strategy_version,
        feature_version=context.features.feature_version,
        risk_version=context.risk.risk_version,
        risk_status=context.risk.status,
    )
