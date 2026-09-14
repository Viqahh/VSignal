"""Concrete `ExplanationProvider` adapter for the Google Gemini API,
via `google-genai`'s Interactions API (`client.aio.interactions.create`).

No Gemini SDK type ever crosses into the provider-neutral domain models
(`context.py`/`facts.py`/`models.py`/`grounding.py`/`claims.py`/
`service.py`/`provider.py`) — this module is the only place that imports
`google.genai`.

No external grounding/tools (Search, URL Context, Code Execution, function
calling, etc.) are ever enabled. Every call is stateless (`store=False`).
SDK-level HTTP retries are disabled at client construction — A1A's
`ExplanationService` remains the single retry owner.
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
    GEMINI_MAX_OUTPUT_TOKENS,
    GEMINI_MODEL,
    GEMINI_SDK_RETRY_ATTEMPTS,
    GEMINI_STORE_INTERACTION,
    GEMINI_THINKING_LEVEL,
    GeminiSettings,
)
from .gemini_prompt import GEMINI_SYSTEM_INSTRUCTION, build_gemini_input
from .models import ProviderExplanationOutput, ProviderResponse
from .prompt import ExplanationProviderRequest
from .provider import ProviderError


class _AsyncInteractionsResource(Protocol):
    async def create(self, **kwargs: Any) -> Any: ...


class _AsyncGeminiClient(Protocol):
    @property
    def interactions(self) -> _AsyncInteractionsResource: ...

    async def aclose(self) -> None: ...


def _sanitized_status_error(exc: APIError) -> ProviderError:
    """Map a translated `google.genai._gaos.lib.compat_errors.APIError` (the
    REAL exception type the Interactions bridge raises, via
    `async_wrap_sdk_call`) to a sanitized, policy-classified `ProviderError`
    — never the raw response body, headers, request payload, or exception
    `str()`/`repr()` (which the real SDK embeds the raw response body in)."""
    status = exc.status_code
    if status == 400:
        return ProviderError("gemini malformed request (400)", retryable=False)
    if status == 401:
        return ProviderError("gemini authentication failed (401)", retryable=False)
    if status == 403:
        return ProviderError("gemini permission denied (403)", retryable=False)
    if status == 404:
        return ProviderError("gemini resource not found (404)", retryable=False)
    if status == 408:
        return ProviderError("gemini request timeout (408)", retryable=True)
    if status == 409:
        return ProviderError("gemini conflict (409)", retryable=False)
    if status == 422:
        return ProviderError("gemini unprocessable request (422)", retryable=False)
    if status == 429:
        return ProviderError("gemini rate limited (429)", retryable=True)
    if status is not None and 500 <= status < 600:
        return ProviderError(f"gemini transient server error ({status})", retryable=True)
    return ProviderError(f"gemini request error ({status})", retryable=False)


class GeminiExplanationProvider:
    """Stateless per instance beyond the shared client reference — no
    mutable per-request state, so concurrent `generate()` calls never
    overwrite each other's request payload, model metadata, token
    accounting, or output."""

    def __init__(self, client: _AsyncGeminiClient) -> None:
        self._client = client

    async def generate(self, request: ExplanationProviderRequest) -> ProviderResponse:
        input_text = build_gemini_input(request)
        schema = ProviderExplanationOutput.model_json_schema()

        try:
            interaction = await self._client.interactions.create(
                model=GEMINI_MODEL,
                input=input_text,
                system_instruction=GEMINI_SYSTEM_INSTRUCTION,
                generation_config={
                    "thinking_level": GEMINI_THINKING_LEVEL,
                    "max_output_tokens": GEMINI_MAX_OUTPUT_TOKENS,
                },
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": schema,
                },
                store=GEMINI_STORE_INTERACTION,
                stream=False,
            )
        except APITimeoutError as exc:
            # `APITimeoutError` is a subclass of `APIConnectionError` and
            # carries no `status_code` — must be caught before the broader
            # `APIConnectionError`/`APIError` branches below.
            raise ProviderError("gemini request timeout", retryable=True) from exc
        except APIConnectionError as exc:
            # Transport-level failure (connection refused, DNS, etc.) that
            # never reached an HTTP status response.
            raise ProviderError("gemini connection error", retryable=True) from exc
        except APIError as exc:
            # Covers every `APIStatusError` subclass (`BadRequestError`,
            # `AuthenticationError`, `RateLimitError`, ...) uniformly via the
            # shared `.status_code` attribute — never message substring
            # matching, never the raw `str(exc)` (which embeds the raw
            # response body).
            raise _sanitized_status_error(exc) from exc

        if interaction.status != "completed":
            raise ProviderError(
                f"gemini interaction did not complete (status={interaction.status})",
                retryable=False,
            )
        if not interaction.output_text:
            raise ProviderError("gemini returned no output", retryable=False)

        try:
            output = json.loads(interaction.output_text)
        except ValueError as exc:
            raise ProviderError("gemini malformed structured response", retryable=False) from exc

        token_usage = None
        if interaction.usage is not None:
            token_usage = interaction.usage.total_tokens

        return ProviderResponse(
            provider="GEMINI",
            model=interaction.model or GEMINI_MODEL,
            output=output,
            token_usage=token_usage,
        )

    async def aclose(self) -> None:
        await self._client.aclose()


def build_gemini_provider(
    settings: GeminiSettings | None = None,
) -> GeminiExplanationProvider | None:
    """Returns `None` (compatible with A1A's `ExplanationService(None)` ->
    `UNAVAILABLE`) when no `GEMINI_API_KEY` is configured. Never crashes
    application startup merely because Gemini is unavailable."""
    settings = settings or GeminiSettings()
    if settings.gemini_api_key is None:
        return None

    client = genai.Client(
        api_key=settings.gemini_api_key.get_secret_value(),
        http_options=types.HttpOptions(
            retry_options=types.HttpRetryOptions(attempts=GEMINI_SDK_RETRY_ATTEMPTS)
        ),
    )
    # Verified `google-genai==2.23.0` defect: `BaseApiClient.__init__` calls
    # `_api_client.retry_args()` (intended for the legacy tenacity-based
    # `Models`/`Files` retry path) unconditionally, and that function mutates
    # the *shared* `HttpRetryOptions` object in place, coercing
    # `attempts=0` -> `attempts=1`. `client.aio.interactions` is a lazy
    # property that only translates this object into its own
    # `RetryConfig.max_retries` on first access, so correcting the value
    # here — after `Client.__init__`'s one-time coercion has already run,
    # before `.interactions` is ever accessed below — is the only verified
    # way to make the Interactions bridge's resolved `max_retries == 0`.
    # See `GEMINI_SDK_RETRY_ATTEMPTS` in `gemini_config.py` for the full
    # empirical trace.
    client._api_client._http_options.retry_options.attempts = GEMINI_SDK_RETRY_ATTEMPTS
    return GeminiExplanationProvider(client.aio)
