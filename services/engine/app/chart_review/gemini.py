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
mode. SDK-level HTTP retries are disabled at client construction —
`ChartReviewService` remains the single retry owner.

This adapter never reconciles, never decides
`MATCH`/`SYMBOL_MISMATCH`/etc., and never sets `authoritative=True` on
anything — `ChartReviewService` remains responsible for `ChartReading`
validation, claim validation, deterministic reconciliation, and the
authoritative/image-derived separation.
"""

from __future__ import annotations

import json
from typing import Any, Protocol

from google import genai
from google.genai import types
from google.genai._gaos.lib.compat_errors import (
    APIConnectionError,
    APIError,
    APITimeoutError,
)

from .gemini_config import (
    GEMINI_CHART_MAX_OUTPUT_TOKENS,
    GEMINI_CHART_MODEL,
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
            "gemini chart vision authentication failed (401)", retryable=False
        )
    if status == 403:
        return ChartVisionProviderError(
            "gemini chart vision permission denied (403)", retryable=False
        )
    if status == 404:
        return ChartVisionProviderError(
            "gemini chart vision resource not found (404)", retryable=False
        )
    if status == 408:
        return ChartVisionProviderError(
            "gemini chart vision request timeout (408)", retryable=True
        )
    if status == 409:
        return ChartVisionProviderError("gemini chart vision conflict (409)", retryable=False)
    if status == 422:
        return ChartVisionProviderError(
            "gemini chart vision unprocessable request (422)", retryable=False
        )
    if status == 429:
        return ChartVisionProviderError(
            "gemini chart vision rate limited (429)", retryable=True
        )
    if status is not None and 500 <= status < 600:
        return ChartVisionProviderError(
            f"gemini chart vision transient server error ({status})", retryable=True
        )
    return ChartVisionProviderError(
        f"gemini chart vision request error ({status})", retryable=False
    )


class GeminiChartVisionProvider:
    """Stateless per instance beyond the shared client reference — no
    mutable per-request state, so concurrent `generate()` calls never
    overwrite each other's request payload, image bytes, model metadata,
    token accounting, or output."""

    def __init__(self, client: _AsyncGeminiClient) -> None:
        self._client = client

    async def generate(
        self, request: ChartVisionProviderRequest, payload: ChartImagePayload
    ) -> ChartVisionProviderResponse:
        content = build_gemini_chart_content(request, payload)
        # Sanitized for Gemini's documented structured-output subset —
        # never the raw ChartReading.model_json_schema() (which contains
        # provider-unsupported keywords like const/default/pattern).
        # ChartReading itself is unmodified; ChartReviewService's own
        # ChartReading.model_validate() remains the final authoritative
        # validator of whatever Gemini actually returns.
        schema = build_gemini_chart_response_schema()

        try:
            interaction = await self._client.interactions.create(
                model=GEMINI_CHART_MODEL,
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
            )
        except APITimeoutError as exc:
            # `APITimeoutError` is a subclass of `APIConnectionError` and
            # carries no `status_code` — must be caught before the broader
            # `APIConnectionError`/`APIError` branches below.
            raise ChartVisionProviderError(
                "gemini chart vision request timeout", retryable=True
            ) from exc
        except APIConnectionError as exc:
            # Transport-level failure (connection refused, DNS, etc.) that
            # never reached an HTTP status response.
            raise ChartVisionProviderError(
                "gemini chart vision connection error", retryable=True
            ) from exc
        except APIError as exc:
            # Covers every `APIStatusError` subclass uniformly via the
            # shared `.status_code` attribute — never message substring
            # matching, never the raw `str(exc)` (which embeds the raw
            # response body).
            raise _sanitized_status_error(exc) from exc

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
            model=interaction.model or GEMINI_CHART_MODEL,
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
    return GeminiChartVisionProvider(client.aio)
