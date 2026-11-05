"""Concrete `ChartVisionProvider` adapter for the OpenAI Responses API.

No OpenAI SDK type ever crosses into the provider-neutral A2A domain
(`context.py`/`models.py`/`image.py`/`reconcile.py`/`claims.py`/
`service.py`/`provider.py`) — this module is the only place under
`app/chart_review/` that imports `openai`, and `gemini.py` remains the
only place that imports `google.genai`. Neither adapter imports the
other, and neither imports `app.explanations`.

No tools are ever enabled (no web search, no file search, no function
calling, no image generation). Every call sets `store=False`, so no
retrievable response object is kept — which is not the same as the
screenshot being unretained anywhere; see `openai_config.py`.
SDK-level HTTP retries are disabled at client construction. This adapter
owns one bounded model sequence — a single attempt under the accepted
initial configuration — and the outer service makes one call only.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable, Sequence
from typing import Any, Protocol

from openai import (
    APIConnectionError,
    APIError,
    APIStatusError,
    APITimeoutError,
    AsyncOpenAI,
)

from app.ai_failures import AiProviderFailureReason

from .gemini_prompt import GEMINI_CHART_SYSTEM_INSTRUCTION
from .image import ChartImagePayload
from .models import ChartVisionProviderResponse
from .openai_config import (
    OPENAI_CHART_ATTEMPT_TIMEOUT_SECONDS,
    OPENAI_CHART_FALLBACK_BACKOFF_SECONDS,
    OPENAI_CHART_MAX_OUTPUT_TOKENS,
    OPENAI_CHART_MODEL_SEQUENCE,
    OPENAI_CHART_REASONING_EFFORT,
    OPENAI_CHART_RESPONSE_SCHEMA_NAME,
    OPENAI_CHART_SDK_RETRY_ATTEMPTS,
    OPENAI_CHART_STORE_RESPONSE,
    OpenAiChartSettings,
)
from .openai_prompt import build_openai_chart_input, build_openai_chart_response_schema
from .prompt import ChartVisionProviderRequest
from .provider import ChartVisionProviderError

#: The documented `incomplete_details.reason` enumeration. Allow-listed
#: rather than interpolated blindly, so a future provider-side value
#: cannot inject unexpected text into a message.
_INCOMPLETE_REASONS = frozenset({"max_output_tokens", "max_messages", "content_filter", "steered"})

#: The documented `response.status` enumeration. The SDK *types* this as a
#: `Literal`, but it does not *enforce* it: the client is constructed with
#: `_strict_response_validation` left at its default, so an unexpected
#: value is constructed as-is rather than rejected. Interpolating it into
#: an error message would therefore put provider-controlled text into a
#: `ChartVisionProviderError` and its `repr()`.
_RESPONSE_STATUSES = frozenset(
    {"completed", "failed", "in_progress", "cancelled", "queued", "incomplete"}
)

#: Substituted for any status outside the allowlist.
_UNRECOGNIZED = "unrecognized"


class _AsyncResponsesResource(Protocol):
    async def create(self, **kwargs: Any) -> Any: ...


class _AsyncOpenAiClient(Protocol):
    @property
    def responses(self) -> _AsyncResponsesResource: ...

    async def close(self) -> None: ...


def _sanitized_status_error(exc: APIStatusError) -> ChartVisionProviderError:
    """Map an `openai.APIStatusError` to a sanitized, policy-classified
    `ChartVisionProviderError` — never the raw response body, headers,
    request payload (which carries the screenshot), or exception
    `str()`/`repr()`."""
    status = getattr(exc, "status_code", None)
    if status == 400:
        return ChartVisionProviderError(
            "openai chart vision malformed request (400)", retryable=False
        )
    if status == 401:
        return ChartVisionProviderError(
            "openai chart vision authentication failed (401)",
            retryable=False,
            reason=AiProviderFailureReason.AUTH_CONFIG,
        )
    if status == 403:
        return ChartVisionProviderError(
            "openai chart vision permission denied (403)",
            retryable=False,
            reason=AiProviderFailureReason.AUTH_CONFIG,
        )
    if status == 404:
        return ChartVisionProviderError(
            "openai chart vision resource not found (404)", retryable=False
        )
    if status == 408:
        return ChartVisionProviderError(
            "openai chart vision request timeout (408)",
            retryable=True,
            reason=AiProviderFailureReason.TIMEOUT,
        )
    if status == 409:
        return ChartVisionProviderError("openai chart vision conflict (409)", retryable=False)
    if status == 413:
        # Distinct from a generic 4xx on this surface: the screenshot is
        # the only large part of the request, so an oversized-payload
        # rejection is actionable rather than opaque. An image within the
        # absolute per-image patch cap is resized down to the `high`
        # budget rather than rejected, so reaching this branch means the
        # screenshot exceeded the hard cap outright — and the engine does
        # not yet bound image dimensions (P1-1).
        return ChartVisionProviderError(
            "openai chart vision payload too large (413)", retryable=False
        )
    if status == 422:
        return ChartVisionProviderError(
            "openai chart vision unprocessable request (422)", retryable=False
        )
    if status == 429:
        return ChartVisionProviderError(
            "openai chart vision rate limited (429)",
            retryable=True,
            reason=AiProviderFailureReason.RATE_LIMITED,
        )
    if status is not None and 500 <= status < 600:
        return ChartVisionProviderError(
            f"openai chart vision transient server error ({status})",
            retryable=True,
            reason=AiProviderFailureReason.TRANSIENT,
        )
    return ChartVisionProviderError(
        f"openai chart vision request error ({status})", retryable=False
    )


def extract_refusal(response: Any) -> bool:
    """True when the response carries a refusal content part.

    A refusal is documented as **not** following the requested schema, so
    it must be detected structurally rather than parsed. The SDK's
    `output_text` convenience property aggregates only `output_text`
    parts and silently ignores a refusal, so a refused response would
    otherwise be indistinguishable from an empty one — and the refusal
    text itself is model-authored prose that must never reach a message
    or a log.
    """
    for item in getattr(response, "output", None) or ():
        if getattr(item, "type", None) != "message":
            continue
        for content in getattr(item, "content", None) or ():
            if getattr(content, "type", None) == "refusal":
                return True
    return False


class OpenAiChartVisionProvider:
    """Stateless per instance beyond the shared client reference — no
    mutable per-request state, so concurrent `generate()` calls never
    overwrite each other's request payload, image bytes, model metadata,
    token accounting, or output."""

    def __init__(
        self,
        client: _AsyncOpenAiClient,
        *,
        models: Sequence[str] = OPENAI_CHART_MODEL_SEQUENCE,
        attempt_timeout_seconds: float = OPENAI_CHART_ATTEMPT_TIMEOUT_SECONDS,
        backoff_seconds: float = 0.0,
        sleeper: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        if not models or len(models) > 2:
            raise ValueError("models must contain one or two entries")
        if attempt_timeout_seconds <= 0 or backoff_seconds < 0:
            raise ValueError("invalid OpenAI timeout/backoff")
        self._client = client
        self._models = tuple(models)
        self._attempt_timeout_seconds = attempt_timeout_seconds
        self._backoff_seconds = backoff_seconds
        self._sleeper = sleeper

    async def generate(
        self, request: ChartVisionProviderRequest, payload: ChartImagePayload
    ) -> ChartVisionProviderResponse:
        message = build_openai_chart_input(request, payload)
        # Adapted for OpenAI's strict structured-output subset — never
        # the raw `ChartReading.model_json_schema()`, which omits 11 of
        # 12 root properties from `required` and `const`-pins the image
        # provenance fields. `ChartReading` itself is unmodified, and
        # `ChartReviewService` remains the final authoritative validator.
        schema = build_openai_chart_response_schema()

        response = None
        successful_model = self._models[0]
        for index, model in enumerate(self._models):
            try:
                response = await asyncio.wait_for(
                    self._client.responses.create(
                        model=model,
                        input=message,
                        instructions=GEMINI_CHART_SYSTEM_INSTRUCTION,
                        max_output_tokens=OPENAI_CHART_MAX_OUTPUT_TOKENS,
                        reasoning={"effort": OPENAI_CHART_REASONING_EFFORT},
                        text={
                            "format": {
                                "type": "json_schema",
                                "name": OPENAI_CHART_RESPONSE_SCHEMA_NAME,
                                "schema": schema,
                                "strict": True,
                            }
                        },
                        store=OPENAI_CHART_STORE_RESPONSE,
                        stream=False,
                    ),
                    timeout=self._attempt_timeout_seconds,
                )
                successful_model = model
                break
            except TimeoutError:
                error = ChartVisionProviderError(
                    "openai chart vision request timeout",
                    retryable=True,
                    reason=AiProviderFailureReason.TIMEOUT,
                )
            except APITimeoutError:
                # Must precede APIConnectionError: APITimeoutError is a
                # subclass of it and carries no status code.
                error = ChartVisionProviderError(
                    "openai chart vision request timeout",
                    retryable=True,
                    reason=AiProviderFailureReason.TIMEOUT,
                )
            except APIConnectionError:
                error = ChartVisionProviderError(
                    "openai chart vision connection error",
                    retryable=True,
                    reason=AiProviderFailureReason.TRANSIENT,
                )
            except APIStatusError as exc:
                error = _sanitized_status_error(exc)
            except APIError:
                # Any other SDK-level API error: classified definitively
                # rather than retried, and its text never surfaced.
                error = ChartVisionProviderError(
                    "openai chart vision request error", retryable=False
                )

            if not error.retryable or index == len(self._models) - 1:
                raise error from None
            await self._sleeper(self._backoff_seconds)

        assert response is not None

        if extract_refusal(response):
            # Deliberately carries no model-authored refusal text.
            raise ChartVisionProviderError(
                "openai chart vision refused the request", retryable=False
            )

        if response.status != "completed":
            # `incomplete_details.reason` is a fixed provider-side
            # enumeration, not free text, so naming it is safe and is
            # the difference between an actionable truncation report and
            # an opaque parse failure.
            # `isinstance` first, and not merely for tidiness: a set
            # membership test on an unhashable value (a list or dict the
            # provider sent where a string belongs) raises TypeError,
            # which would escape this adapter uncaught and be stringified
            # by the service's own failure handling.
            reason = getattr(getattr(response, "incomplete_details", None), "reason", None)
            status = response.status
            if not (isinstance(status, str) and status in _RESPONSE_STATUSES):
                status = _UNRECOGNIZED
            detail = f"status={status}"
            if isinstance(reason, str) and reason in _INCOMPLETE_REASONS:
                detail = f"{detail}, reason={reason}"
            raise ChartVisionProviderError(
                f"openai chart vision response did not complete ({detail})",
                retryable=False,
            )

        if not response.output_text:
            raise ChartVisionProviderError(
                "openai chart vision returned no output", retryable=False
            )

        try:
            output = json.loads(response.output_text)
        except ValueError as exc:
            raise ChartVisionProviderError(
                "openai chart vision malformed structured response", retryable=False
            ) from exc

        token_usage = None
        if response.usage is not None:
            token_usage = response.usage.total_tokens

        return ChartVisionProviderResponse(
            provider="OPENAI",
            model=response.model or successful_model,
            output=output,
            token_usage=token_usage,
        )

    async def aclose(self) -> None:
        await self._client.close()


def build_openai_chart_vision_provider(
    settings: OpenAiChartSettings | None = None,
) -> OpenAiChartVisionProvider | None:
    """Returns `None` (compatible with `ChartReviewService(None)` ->
    `UNAVAILABLE`) when no `OPENAI_API_KEY` is configured. Never crashes
    application startup merely because OpenAI is unavailable."""
    settings = settings or OpenAiChartSettings()
    if settings.openai_api_key is None:
        return None

    client = AsyncOpenAI(
        api_key=settings.openai_api_key.get_secret_value(),
        max_retries=OPENAI_CHART_SDK_RETRY_ATTEMPTS,
        timeout=OPENAI_CHART_ATTEMPT_TIMEOUT_SECONDS,
    )
    return OpenAiChartVisionProvider(
        client,
        backoff_seconds=OPENAI_CHART_FALLBACK_BACKOFF_SECONDS,
    )
