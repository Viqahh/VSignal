"""Concrete `ChartVisionProvider` adapter for the Google Gemini API, via
`google-genai`'s Interactions API (`client.aio.interactions.create`).

No Gemini SDK type ever crosses into the provider-neutral domain models
(`context.py`/`image.py`/`models.py`/`provider.py`/`prompt.py`/
`reconciliation.py`/`claims.py`/`service.py`) — this module (plus
`gemini_config.py`/`gemini_prompt.py`) is the only place in
`app.chart_review` that imports `google.genai`.

No external grounding/tools (Search, URL Context, Code Execution, function
calling, File Search, Computer Use, etc.) are ever enabled. Every call is
stateless (`store=False`), no `previous_interaction_id`, no background
mode. SDK-level HTTP retries are disabled at client construction. This
adapter owns one bounded primary/fallback model sequence; the outer service
makes one call only.

This adapter never reconciles, never decides
`MATCH`/`SYMBOL_MISMATCH`/etc., and never sets `authoritative=True` on
anything — `ChartReviewService` remains responsible for `ChartReading`
validation, claim validation, deterministic reconciliation, and the
authoritative/image-derived separation.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable, Sequence
from typing import Any, Protocol

from google import genai
from google.genai import types
from google.genai._gaos.lib.compat_errors import (
    APIConnectionError,
    APIError,
    APITimeoutError,
)

from app.ai_failures import AiProviderFailureReason

from .gemini_config import (
    GEMINI_CHART_ATTEMPT_TIMEOUT_SECONDS,
    GEMINI_CHART_FALLBACK_BACKOFF_SECONDS,
    GEMINI_CHART_MAX_OUTPUT_TOKENS,
    GEMINI_CHART_MODEL_SEQUENCE,
    GEMINI_CHART_SDK_RETRY_ATTEMPTS,
    GEMINI_CHART_STORE_INTERACTION,
    GEMINI_CHART_THINKING_LEVEL,
    GeminiChartSettings,
)
from .gemini_prompt import (
    GEMINI_CHART_SYSTEM_INSTRUCTION,
    build_gemini_chart_content,
    build_gemini_chart_response_schema,
)
from .image import ChartImagePayload
from .models import ChartVisionProviderResponse
from .prompt import ChartVisionProviderRequest
from .provider import ChartVisionProviderError


class _AsyncInteractionsResource(Protocol):
    async def create(self, **kwargs: Any) -> Any: ...


class _AsyncGeminiClient(Protocol):
    @property
    def interactions(self) -> _AsyncInteractionsResource: ...

    async def aclose(self) -> None: ...


def _sanitized_status_error(exc: APIError) -> ChartVisionProviderError:
    """Map a translated `google.genai._gaos.lib.compat_errors.APIError`
    (the REAL exception type the Interactions bridge raises, via
    `async_wrap_sdk_call`) to a sanitized, policy-classified
    `ChartVisionProviderError` — never the raw response body, headers,
    request payload, or exception `str()`/`repr()` (which the real SDK
    embeds the raw response body in)."""
    status = exc.status_code
    if status == 400:
        return ChartVisionProviderError(
            "gemini chart vision malformed request (400)", retryable=False
        )
    if status == 401:
        return ChartVisionProviderError(
            "gemini chart vision authentication failed (401)",
            retryable=False,
            reason=AiProviderFailureReason.AUTH_CONFIG,
        )
    if status == 403:
        return ChartVisionProviderError(
            "gemini chart vision permission denied (403)",
            retryable=False,
            reason=AiProviderFailureReason.AUTH_CONFIG,
        )
    if status == 404:
        return ChartVisionProviderError(
            "gemini chart vision resource not found (404)", retryable=False
        )
    if status == 408:
        return ChartVisionProviderError(
            "gemini chart vision request timeout (408)",
            retryable=True,
            reason=AiProviderFailureReason.TIMEOUT,
        )
    if status == 409:
        return ChartVisionProviderError("gemini chart vision conflict (409)", retryable=False)
    if status == 422:
        return ChartVisionProviderError(
            "gemini chart vision unprocessable request (422)", retryable=False
        )
    if status == 429:
        return ChartVisionProviderError(
            "gemini chart vision rate limited (429)",
            retryable=True,
            reason=AiProviderFailureReason.RATE_LIMITED,
        )
    if status is not None and 500 <= status < 600:
        return ChartVisionProviderError(
            f"gemini chart vision transient server error ({status})",
            retryable=True,
            reason=AiProviderFailureReason.TRANSIENT,
        )
    return ChartVisionProviderError(
        f"gemini chart vision request error ({status})", retryable=False
    )


class GeminiChartVisionProvider:
    """Stateless per instance beyond the shared client reference — no
    mutable per-request state, so concurrent `generate()` calls never
    overwrite each other's request payload, image bytes, model metadata,
    token accounting, or output."""

    def __init__(
        self,
        client: _AsyncGeminiClient,
        *,
        models: Sequence[str] = GEMINI_CHART_MODEL_SEQUENCE,
        attempt_timeout_seconds: float = GEMINI_CHART_ATTEMPT_TIMEOUT_SECONDS,
        backoff_seconds: float = 0.0,
        sleeper: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        if not models or len(models) > 2:
            raise ValueError("models must contain one or two entries")
        if attempt_timeout_seconds <= 0 or backoff_seconds < 0:
            raise ValueError("invalid Gemini timeout/backoff")
        self._client = client
        self._models = tuple(models)
        self._attempt_timeout_seconds = attempt_timeout_seconds
        self._backoff_seconds = backoff_seconds
        self._sleeper = sleeper

    async def generate(
        self, request: ChartVisionProviderRequest, payload: ChartImagePayload
    ) -> ChartVisionProviderResponse:
        content = build_gemini_chart_content(request, payload)
        # Sanitized for Gemini's documented structured-output subset —
        # never the raw ChartReading.model_json_schema() (which carries
        # one or more keywords in the configured unsupported set; exactly
        # which ones is Pydantic's representation detail).
        # ChartReading itself is unmodified; ChartReviewService's own
        # ChartReading.model_validate() remains the final authoritative
        # validator of whatever Gemini actually returns.
        schema = build_gemini_chart_response_schema()

        interaction = None
        successful_model = self._models[0]
        for index, model in enumerate(self._models):
            try:
                interaction = await asyncio.wait_for(
                    self._client.interactions.create(
                        model=model,
                        input=content,
                        system_instruction=GEMINI_CHART_SYSTEM_INSTRUCTION,
                        generation_config={
                            "thinking_level": GEMINI_CHART_THINKING_LEVEL,
                            "max_output_tokens": GEMINI_CHART_MAX_OUTPUT_TOKENS,
                        },
                        response_format={
                            "type": "text",
                            "mime_type": "application/json",
                            "schema": schema,
                        },
                        store=GEMINI_CHART_STORE_INTERACTION,
                        stream=False,
                    ),
                    timeout=self._attempt_timeout_seconds,
                )
                successful_model = model
                break
            except TimeoutError:
                error = ChartVisionProviderError(
                    "gemini chart vision request timeout",
                    retryable=True,
                    reason=AiProviderFailureReason.TIMEOUT,
                )
            except APITimeoutError:
                error = ChartVisionProviderError(
                    "gemini chart vision request timeout",
                    retryable=True,
                    reason=AiProviderFailureReason.TIMEOUT,
                )
            except APIConnectionError:
                error = ChartVisionProviderError(
                    "gemini chart vision connection error",
                    retryable=True,
                    reason=AiProviderFailureReason.TRANSIENT,
                )
            except APIError as exc:
                error = _sanitized_status_error(exc)

            if not error.retryable or index == len(self._models) - 1:
                raise error from None
            await self._sleeper(self._backoff_seconds)

        assert interaction is not None

        if interaction.status != "completed":
            raise ChartVisionProviderError(
                f"gemini chart vision interaction did not complete (status={interaction.status})",
                retryable=False,
            )
        if not interaction.output_text:
            raise ChartVisionProviderError(
                "gemini chart vision returned no output", retryable=False
            )

        try:
            output = json.loads(interaction.output_text)
        except ValueError as exc:
            raise ChartVisionProviderError(
                "gemini chart vision malformed structured response", retryable=False
            ) from exc

        token_usage = None
        if interaction.usage is not None:
            token_usage = interaction.usage.total_tokens

        return ChartVisionProviderResponse(
            provider="GEMINI",
            model=interaction.model or successful_model,
            output=output,
            token_usage=token_usage,
        )

    async def aclose(self) -> None:
        await self._client.aclose()


def build_gemini_chart_vision_provider(
    settings: GeminiChartSettings | None = None,
) -> GeminiChartVisionProvider | None:
    """Returns `None` (compatible with `ChartReviewService(None)` ->
    `UNAVAILABLE`) when no `GEMINI_API_KEY` is configured. Never crashes
    application startup merely because Gemini is unavailable."""
    settings = settings or GeminiChartSettings()
    if settings.gemini_api_key is None:
        return None

    client = genai.Client(
        api_key=settings.gemini_api_key.get_secret_value(),
        http_options=types.HttpOptions(
            retry_options=types.HttpRetryOptions(attempts=GEMINI_CHART_SDK_RETRY_ATTEMPTS)
        ),
    )
    # Verified `google-genai==2.23.0` defect (see `gemini_config.py` for
    # the full empirical trace, independently re-verified for this
    # chart-vision client): `BaseApiClient.__init__` calls
    # `_api_client.retry_args()` unconditionally, mutating the *shared*
    # `HttpRetryOptions` object in place and coercing `attempts=0` ->
    # `attempts=1`. `client.aio.interactions` is a lazy property that only
    # translates this object into its own `RetryConfig.max_retries` on
    # first access, so correcting the value here — after `Client.__init__`
    # 's one-time coercion has already run, before `.interactions` is ever
    # accessed below — is the only verified way to make the Interactions
    # bridge's resolved `max_retries == 0`.
    client._api_client._http_options.retry_options.attempts = GEMINI_CHART_SDK_RETRY_ATTEMPTS
    return GeminiChartVisionProvider(
        client.aio,
        backoff_seconds=GEMINI_CHART_FALLBACK_BACKOFF_SECONDS,
    )
