"""Concrete `ExplanationProvider` adapter for the OpenAI Responses API.

No OpenAI SDK type ever crosses into the provider-neutral domain models
(`context.py`/`facts.py`/`models.py`/`grounding.py`/`claims.py`/
`service.py`/`provider.py`) — this module is the only place under
`app/explanations/` that imports `openai`, and `app/explanations/gemini.py`
remains the only place that imports `google.genai`. Neither adapter
imports the other.

The prompt is deliberately **not** re-authored here: the system
instruction and the canonical input serialization are imported unchanged
from `gemini_prompt.py`. Their content is provider-neutral (mechanical
numeric-rendering rules that A1A's `validate_numeric_grounding` /
`validate_fact_references` / `validate_claims` then enforce), so sending
byte-identical instructions is what makes an OpenAI-vs-Gemini comparison
mean anything, and it keeps one prompt as the single source of truth
rather than two that can drift. The module name is historical; renaming
it is cosmetic churn and belongs in its own change.

No tools are ever enabled (no web search, no file search, no function
calling). Every call sets `store=False`, so no retrievable response
object is kept — which is not the same as zero retention; see
`openai_config.py`. SDK-level HTTP retries
are disabled at client construction. This adapter owns one bounded model
sequence — a single attempt under the accepted initial configuration —
and the outer service makes one call only.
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
from app.ai_schema import build_strict_openai_schema

from .gemini_prompt import GEMINI_SYSTEM_INSTRUCTION, build_gemini_input
from .models import ProviderExplanationOutput, ProviderResponse
from .openai_config import (
    OPENAI_ATTEMPT_TIMEOUT_SECONDS,
    OPENAI_CITATION_INSTRUCTION,
    OPENAI_FALLBACK_BACKOFF_SECONDS,
    OPENAI_MAX_OUTPUT_TOKENS,
    OPENAI_MODEL_SEQUENCE,
    OPENAI_REASONING_EFFORT,
    OPENAI_RESPONSE_SCHEMA_NAME,
    OPENAI_SDK_RETRY_ATTEMPTS,
    OPENAI_STORE_RESPONSE,
    OpenAiSettings,
)
from .prompt import ExplanationProviderRequest
from .provider import ProviderError

#: The documented `incomplete_details.reason` enumeration. Allow-listed
#: rather than interpolated blindly, so a future provider-side value
#: cannot inject unexpected text into a message.
_INCOMPLETE_REASONS = frozenset({"max_output_tokens", "max_messages", "content_filter", "steered"})

#: The documented `response.status` enumeration. The SDK *types* this as a
#: `Literal`, but it does not *enforce* it: the client is constructed with
#: `_strict_response_validation` left at its default, so an unexpected
#: value is constructed as-is rather than rejected. Interpolating it into
#: an error message would therefore put provider-controlled text into a
#: `ProviderError` and its `repr()`.
_RESPONSE_STATUSES = frozenset(
    {"completed", "failed", "in_progress", "cancelled", "queued", "incomplete"}
)

#: Substituted for any status outside the allowlist.
_UNRECOGNIZED = "unrecognized"


#: The shared instruction, unmodified, plus the OpenAI-only citation
#: placement rules. Composed rather than re-authored: the shared text
#: stays the single source of truth for everything mechanical, and
#: Gemini sends exactly what it sent before.
OPENAI_SYSTEM_INSTRUCTION = f"{GEMINI_SYSTEM_INSTRUCTION}\n{OPENAI_CITATION_INSTRUCTION}"


class _AsyncResponsesResource(Protocol):
    async def create(self, **kwargs: Any) -> Any: ...


class _AsyncOpenAiClient(Protocol):
    @property
    def responses(self) -> _AsyncResponsesResource: ...

    async def close(self) -> None: ...


def _sanitized_status_error(exc: APIStatusError) -> ProviderError:
    """Map an `openai.APIStatusError` to a sanitized, policy-classified
    `ProviderError` — never the raw response body, headers, request
    payload, or exception `str()`/`repr()` (the SDK embeds the provider's
    raw response body in those)."""
    status = getattr(exc, "status_code", None)
    if status == 400:
        return ProviderError("openai malformed request (400)", retryable=False)
    if status == 401:
        return ProviderError(
            "openai authentication failed (401)",
            retryable=False,
            reason=AiProviderFailureReason.AUTH_CONFIG,
        )
    if status == 403:
        return ProviderError(
            "openai permission denied (403)",
            retryable=False,
            reason=AiProviderFailureReason.AUTH_CONFIG,
        )
    if status == 404:
        return ProviderError("openai resource not found (404)", retryable=False)
    if status == 408:
        return ProviderError(
            "openai request timeout (408)",
            retryable=True,
            reason=AiProviderFailureReason.TIMEOUT,
        )
    if status == 409:
        return ProviderError("openai conflict (409)", retryable=False)
    if status == 422:
        return ProviderError("openai unprocessable request (422)", retryable=False)
    if status == 429:
        return ProviderError(
            "openai rate limited (429)",
            retryable=True,
            reason=AiProviderFailureReason.RATE_LIMITED,
        )
    if status is not None and 500 <= status < 600:
        return ProviderError(
            f"openai transient server error ({status})",
            retryable=True,
            reason=AiProviderFailureReason.TRANSIENT,
        )
    return ProviderError(f"openai request error ({status})", retryable=False)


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


class OpenAiExplanationProvider:
    """Stateless per instance beyond the shared client reference — no
    mutable per-request state, so concurrent `generate()` calls never
    overwrite each other's request payload, model metadata, token
    accounting, or output."""

    def __init__(
        self,
        client: _AsyncOpenAiClient,
        *,
        models: Sequence[str] = OPENAI_MODEL_SEQUENCE,
        attempt_timeout_seconds: float = OPENAI_ATTEMPT_TIMEOUT_SECONDS,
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

    async def generate(self, request: ExplanationProviderRequest) -> ProviderResponse:
        input_text = build_gemini_input(request)
        # Adapted for OpenAI's strict structured-output subset — never
        # the raw `ProviderExplanationOutput.model_json_schema()`, whose
        # `required` list omits an optional field and which carries
        # annotation keywords strict mode does not accept.
        # `ProviderExplanationOutput` itself is unmodified, and
        # `ExplanationService` remains the final authoritative validator
        # of whatever OpenAI actually returns.
        schema = build_strict_openai_schema(ProviderExplanationOutput.model_json_schema())

        response = None
        successful_model = self._models[0]
        for index, model in enumerate(self._models):
            try:
                response = await asyncio.wait_for(
                    self._client.responses.create(
                        model=model,
                        input=input_text,
                        instructions=OPENAI_SYSTEM_INSTRUCTION,
                        max_output_tokens=OPENAI_MAX_OUTPUT_TOKENS,
                        reasoning={"effort": OPENAI_REASONING_EFFORT},
                        text={
                            "format": {
                                "type": "json_schema",
                                "name": OPENAI_RESPONSE_SCHEMA_NAME,
                                "schema": schema,
                                "strict": True,
                            }
                        },
                        store=OPENAI_STORE_RESPONSE,
                        stream=False,
                    ),
                    timeout=self._attempt_timeout_seconds,
                )
                successful_model = model
                break
            except TimeoutError:
                error = ProviderError(
                    "openai request timeout",
                    retryable=True,
                    reason=AiProviderFailureReason.TIMEOUT,
                )
            except APITimeoutError:
                # Must precede APIConnectionError: APITimeoutError is a
                # subclass of it and carries no status code.
                error = ProviderError(
                    "openai request timeout",
                    retryable=True,
                    reason=AiProviderFailureReason.TIMEOUT,
                )
            except APIConnectionError:
                error = ProviderError(
                    "openai connection error",
                    retryable=True,
                    reason=AiProviderFailureReason.TRANSIENT,
                )
            except APIStatusError as exc:
                error = _sanitized_status_error(exc)
            except APIError:
                # Any other SDK-level API error: classified definitively
                # rather than retried, and its text never surfaced.
                error = ProviderError("openai request error", retryable=False)

            if not error.retryable or index == len(self._models) - 1:
                raise error from None
            await self._sleeper(self._backoff_seconds)

        assert response is not None

        if extract_refusal(response):
            # Deliberately carries no model-authored refusal text.
            raise ProviderError("openai refused the request", retryable=False)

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
            raise ProviderError(
                f"openai response did not complete ({detail})",
                retryable=False,
            )

        if not response.output_text:
            raise ProviderError("openai returned no output", retryable=False)

        try:
            output = json.loads(response.output_text)
        except ValueError as exc:
            raise ProviderError("openai malformed structured response", retryable=False) from exc

        token_usage = None
        if response.usage is not None:
            token_usage = response.usage.total_tokens

        return ProviderResponse(
            provider="OPENAI",
            model=response.model or successful_model,
            output=output,
            token_usage=token_usage,
        )

    async def aclose(self) -> None:
        await self._client.close()


def build_openai_provider(
    settings: OpenAiSettings | None = None,
) -> OpenAiExplanationProvider | None:
    """Returns `None` (compatible with A1A's `ExplanationService(None)` ->
    `UNAVAILABLE`) when no `OPENAI_API_KEY` is configured. Never crashes
    application startup merely because OpenAI is unavailable."""
    settings = settings or OpenAiSettings()
    if settings.openai_api_key is None:
        return None

    client = AsyncOpenAI(
        api_key=settings.openai_api_key.get_secret_value(),
        max_retries=OPENAI_SDK_RETRY_ATTEMPTS,
        timeout=OPENAI_ATTEMPT_TIMEOUT_SECONDS,
    )
    return OpenAiExplanationProvider(
        client,
        backoff_seconds=OPENAI_FALLBACK_BACKOFF_SECONDS,
    )
