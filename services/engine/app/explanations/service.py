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
    Fact,
    ProviderExplanationOutput,
    ProviderResponse,
)
from .observability import (
    ExplanationOutcome,
    log_explanation_outcome,
    provider_failure_outcome,
)
from .prompt import (
    CRYPTO_V3_PROMPT_CONSTRAINTS,
    PROMPT_CONSTRAINTS,
    ExplanationProviderRequest,
    build_provider_request,
)
from .provider import ExplanationProvider, ProviderError

#: D164: the concrete Gemini adapter owns the bounded primary/fallback
#: sequence (15s + 1s + 15s). The provider-neutral service gets one outer
#: attempt only, preventing service retry x model fallback multiplication.
MAX_ATTEMPTS = 1
TIMEOUT_SECONDS = 32.0


class ExplanationService:
    def __init__(
        self,
        provider: ExplanationProvider | None,
        *,
        surface: str = "STANDARD",
        timeout_seconds: float = TIMEOUT_SECONDS,
        max_attempts: int = MAX_ATTEMPTS,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be > 0")
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        self._provider = provider
        self._surface = surface
        self._timeout_seconds = timeout_seconds
        self._max_attempts = max_attempts

    async def explain(self, context: AnalysisContext) -> ExplanationResult:
        return await self.explain_facts(
            facts=build_fact_catalog(context),
            provenance=_build_provenance(context),
        )

    async def explain_facts(
        self,
        *,
        facts: tuple[Fact, ...],
        provenance: ExplanationProvenance,
    ) -> ExplanationResult:
        """Explain one server-owned fact catalog through the accepted boundary.

        This exact seam lets newer deterministic artifacts reuse the D164
        provider, validation, timeout, and fallback policy without pretending
        to be the legacy ``AnalysisContext``.
        """

        if self._provider is None:
            log_explanation_outcome(self._surface, ExplanationOutcome.UNAVAILABLE)
            return ExplanationResult(status=ExplanationStatus.UNAVAILABLE, provenance=provenance)

        request = build_provider_request(
            facts,
            positioning_constraints=(
                CRYPTO_V3_PROMPT_CONSTRAINTS
                if self._surface == "CRYPTO_V3"
                else PROMPT_CONSTRAINTS
            ),
        )
        allowed_fact_ids = frozenset(request.allowed_fact_ids)

        response, timed_out, provider_error = await self._generate_with_retry(request)

        if response is None:
            if timed_out:
                log_explanation_outcome(self._surface, ExplanationOutcome.PROVIDER_TIMEOUT)
                return ExplanationResult(status=ExplanationStatus.TIMEOUT, provenance=provenance)
            no_response_detail = "provider produced no response"
            detail = str(provider_error) if provider_error is not None else no_response_detail
            log_explanation_outcome(
                self._surface,
                provider_failure_outcome(
                    provider_error.reason if provider_error is not None else None
                ),
            )
            return ExplanationResult(
                status=ExplanationStatus.PROVIDER_ERROR,
                provenance=provenance,
                failure_detail=detail,
                failure_code=provider_error.reason if provider_error is not None else None,
            )

        latency_ms, output = response

        try:
            sections = ProviderExplanationOutput.model_validate(output.output)
        except ValidationError as exc:
            log_explanation_outcome(
                self._surface, ExplanationOutcome.STRUCTURED_OUTPUT_INVALID
            )
            return ExplanationResult(
                status=ExplanationStatus.INVALID_RESPONSE,
                provenance=provenance,
                failure_detail=str(exc),
            )

        if not validate_fact_references(sections, allowed_fact_ids):
            log_explanation_outcome(self._surface, ExplanationOutcome.UNKNOWN_FACT_REFERENCE)
            return ExplanationResult(
                status=ExplanationStatus.GROUNDING_FAILURE,
                provenance=provenance,
                failure_detail="unknown fact reference",
            )

        if not validate_numeric_grounding(sections, facts):
            log_explanation_outcome(
                self._surface, ExplanationOutcome.NUMERIC_GROUNDING_FAILURE
            )
            return ExplanationResult(
                status=ExplanationStatus.GROUNDING_FAILURE,
                provenance=provenance,
                failure_detail="unsupported numeric claim",
            )

        claim_hit = validate_claims(sections)
        if claim_hit is not None:
            log_explanation_outcome(
                self._surface, ExplanationOutcome.CLAIM_VALIDATION_FAILURE
            )
            return ExplanationResult(
                status=ExplanationStatus.INVALID_RESPONSE,
                provenance=provenance,
                failure_detail=f"unsupported claim: {claim_hit}",
            )

        log_explanation_outcome(self._surface, ExplanationOutcome.AVAILABLE)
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
