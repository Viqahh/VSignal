"""`ChartReviewService` — orchestrates one AI Chart Review over a
server-owned `ChartReviewContext` and an already-validated
`ChartImagePayload`.

No public FastAPI route calls this yet; it is an internal service consumed
directly by trusted server code (A3 will decide how/whether to expose it).
"""

from __future__ import annotations

import asyncio
import time

from pydantic import ValidationError

from .claims import validate_chart_reading_claims
from .context import ChartReviewContext
from .image import ChartImageInput, ChartImagePayload
from .models import (
    CHART_READING_SCHEMA_VERSION,
    CHART_RECONCILIATION_VERSION,
    CHART_REVIEW_CONTRACT_VERSION,
    CHART_REVIEW_PROMPT_VERSION,
    AiChartReading,
    AuthoritativeMarketSnapshot,
    ChartReading,
    ChartReviewProvenance,
    ChartReviewResult,
    ChartReviewStatus,
    ChartVisionProviderResponse,
)
from .prompt import ChartVisionProviderRequest, build_chart_vision_request
from .provider import ChartVisionProvider, ChartVisionProviderError
from .reconciliation import reconcile

#: D164: the concrete Gemini adapter owns the bounded primary/fallback
#: sequence (20s + 1s + 20s). This service gets one outer attempt only.
MAX_ATTEMPTS = 1
TIMEOUT_SECONDS = 42.0

#: Fixed, sanitized `failure_detail` strings only — see `models.FailureDetail`.
#: Never `str(exc)`/`repr(exc)`/raw provider text/raw pydantic validation
#: input; a concrete SDK exception or provider response can contain
#: request/response bodies, internal IDs, or user-derived content that must
#: never reach a `ChartReviewResult`.
_NO_RESPONSE_DETAIL = "provider produced no response"
_PROVIDER_ERROR_DETAIL = "chart vision provider error"
_INVALID_RESPONSE_DETAIL = "invalid chart vision response"
_CONTENT_POLICY_DETAIL = "chart vision response violates content policy"


class ChartReviewService:
    def __init__(
        self,
        provider: ChartVisionProvider | None,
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

    async def review(
        self,
        context: ChartReviewContext,
        payload: ChartImagePayload,
        *,
        user_selected_symbol: str | None = None,
        user_selected_timeframe: str | None = None,
    ) -> ChartReviewResult:
        """`payload` must already be a validated `ChartImagePayload` (built
        via `build_chart_image_payload`) — the provider is never invoked
        with anything else, so image validation structurally precedes
        provider invocation. Only `payload.envelope` (the byte-free
        `ChartImageInput`) ever reaches `ChartReviewResult`/provenance;
        `payload` itself (carrying the raw bytes) is passed to the
        provider and discarded at the end of this call — never stored."""
        image = payload.envelope
        snapshot = _build_snapshot(context)
        provenance = _build_provenance(context, image)

        if self._provider is None:
            return ChartReviewResult(
                status=ChartReviewStatus.UNAVAILABLE,
                provenance=provenance,
                authoritative_market_snapshot=snapshot,
            )

        request = build_chart_vision_request(
            image,
            user_selected_symbol=user_selected_symbol,
            user_selected_timeframe=user_selected_timeframe,
        )

        response, timed_out, provider_error = await self._generate_with_retry(request, payload)

        if response is None:
            if timed_out:
                return ChartReviewResult(
                    status=ChartReviewStatus.TIMEOUT,
                    provenance=provenance,
                    authoritative_market_snapshot=snapshot,
                    failure_code=(
                        provider_error.reason if provider_error is not None else None
                    ),
                )
            detail = _PROVIDER_ERROR_DETAIL if provider_error is not None else _NO_RESPONSE_DETAIL
            return ChartReviewResult(
                status=ChartReviewStatus.PROVIDER_ERROR,
                provenance=provenance,
                authoritative_market_snapshot=snapshot,
                failure_detail=detail,
                failure_code=provider_error.reason if provider_error is not None else None,
            )

        _latency_ms, output = response

        try:
            reading = ChartReading.model_validate(output.output)
        except ValidationError:
            # Never str(exc): pydantic's ValidationError echoes the raw
            # input value(s) it rejected, which may be arbitrary
            # provider-supplied content.
            return ChartReviewResult(
                status=ChartReviewStatus.INVALID_RESPONSE,
                provenance=provenance,
                authoritative_market_snapshot=snapshot,
                failure_detail=_INVALID_RESPONSE_DETAIL,
            )

        claim_hit = validate_chart_reading_claims(reading)
        if claim_hit is not None:
            # Never echo the matched phrase/pattern or any provider prose.
            return ChartReviewResult(
                status=ChartReviewStatus.INVALID_RESPONSE,
                provenance=provenance,
                authoritative_market_snapshot=snapshot,
                failure_detail=_CONTENT_POLICY_DETAIL,
            )

        outcome = reconcile(context, reading)
        ai_reading = AiChartReading(
            reading=reading,
            provider=output.provider,
            model=output.model,
            image_digest=image.content_digest,
            schema_version=CHART_READING_SCHEMA_VERSION,
            prompt_version=CHART_REVIEW_PROMPT_VERSION,
        )

        return ChartReviewResult(
            status=ChartReviewStatus.AVAILABLE,
            provenance=provenance,
            authoritative_market_snapshot=snapshot,
            classification=outcome.classification,
            warnings=outcome.warnings,
            ai_chart_reading=ai_reading,
        )

    async def _generate_with_retry(
        self, request: ChartVisionProviderRequest, payload: ChartImagePayload
    ) -> tuple[
        tuple[float, ChartVisionProviderResponse] | None,
        bool,
        ChartVisionProviderError | None,
    ]:
        timed_out = False
        provider_error: ChartVisionProviderError | None = None
        start = time.monotonic()

        attempts = 0
        while attempts < self._max_attempts:
            attempts += 1
            try:
                output = await asyncio.wait_for(
                    self._provider.generate(request, payload), timeout=self._timeout_seconds
                )
                latency_ms = (time.monotonic() - start) * 1000.0
                return (latency_ms, output), False, None
            except TimeoutError:
                timed_out = True
                provider_error = None
                continue
            except ChartVisionProviderError as exc:
                timed_out = False
                provider_error = exc
                if not exc.retryable:
                    break
                continue
            except Exception:  # noqa: BLE001 - last-resort provider-failure boundary
                # An ordinary, unexpected exception from a future provider
                # adapter must never escape as an application exception or
                # corrupt the authoritative context. A well-behaved adapter
                # should translate its own expected SDK/network failures
                # into ChartVisionProviderError instead of reaching this
                # branch; this is the safety net for the unexpected case
                # only. BaseException is deliberately not caught. The
                # exception's own message/repr is deliberately discarded —
                # it may contain arbitrary SDK/request/response content —
                # `review()` always maps PROVIDER_ERROR to the fixed
                # `_PROVIDER_ERROR_DETAIL` regardless of cause.
                timed_out = False
                provider_error = ChartVisionProviderError(
                    "unexpected provider exception", retryable=False
                )
                break

        return None, timed_out, provider_error


def _build_snapshot(context: ChartReviewContext) -> AuthoritativeMarketSnapshot:
    return AuthoritativeMarketSnapshot(
        symbol=context.selected_symbol,
        timeframe=context.selected_timeframe,
        latest_closed_candle_open_time=context.candle.open_time,
        latest_close=context.candle.close,
        market_data_provider=context.candle.provider,
        market_data_as_of=context.market_data_as_of,
        feature_version=context.features.feature_version,
        strategy_version=context.signal.strategy_version,
        technical_bias=context.signal.direction.value,
        atr14=context.features.atr14,
    )


def _build_provenance(
    context: ChartReviewContext, image: ChartImageInput
) -> ChartReviewProvenance:
    return ChartReviewProvenance(
        context_version=context.context_version,
        contract_version=CHART_REVIEW_CONTRACT_VERSION,
        prompt_version=CHART_REVIEW_PROMPT_VERSION,
        schema_version=CHART_READING_SCHEMA_VERSION,
        reconciliation_version=CHART_RECONCILIATION_VERSION,
        symbol=context.selected_symbol,
        timeframe=context.selected_timeframe,
        analysis_open_time=context.candle.open_time,
        market_data_as_of=context.market_data_as_of,
        image_digest=image.content_digest,
    )
