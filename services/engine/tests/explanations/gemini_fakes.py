"""Offline fakes for the Gemini adapter — no google-genai network call, no
real SDK client, no API key. Only object shapes the adapter actually reads
(`.status`, `.output_text`, `.model`, `.usage.total_tokens`) are faked."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

import httpx
from google.genai._gaos.lib.compat_errors import (
    APIConnectionError,
    APIError,
    APITimeoutError,
)


def make_status_error(status_code: int, *, body: str = "raw body from gemini") -> APIError:
    """Build the REAL translated exception the Interactions bridge raises
    for an HTTP-status failure (`compat_errors.APIError.generate(...)`, the
    same call `wrap_sdk_error()` makes internally) — not the raw, untranslated
    `GenAiError` the SDK never actually lets reach the adapter."""
    request = httpx.Request("POST", "https://example.invalid/v1/interactions")
    response = httpx.Response(status_code, request=request, text=body)
    return APIError.generate(status_code, body, None, response)


def make_timeout_error() -> APITimeoutError:
    """Build the REAL translated exception for a client-side timeout."""
    request = httpx.Request("POST", "https://example.invalid/v1/interactions")
    return APITimeoutError(request)


def make_connection_error() -> APIConnectionError:
    """Build the REAL translated exception for a transport connection
    failure."""
    request = httpx.Request("POST", "https://example.invalid/v1/interactions")
    return APIConnectionError(message="connection refused", request=request)


class FakeUsage:
    def __init__(self, total_tokens: int) -> None:
        self.total_tokens = total_tokens


class FakeInteraction:
    def __init__(
        self,
        *,
        status: str = "completed",
        output_text: str | None = "{}",
        model: str = "gemini-3.8-flash",
        usage: FakeUsage | None = None,
    ) -> None:
        self.status = status
        self.output_text = output_text
        self.model = model
        self.usage = usage


class FakeInteractionsResource:
    """Records every call's kwargs; can be configured to return a fixed
    result, raise a fixed exception, or compute a per-call result from the
    call's own input (for concurrency-isolation tests)."""

    def __init__(
        self,
        *,
        result: FakeInteraction | None = None,
        exc_factory: Callable[[], BaseException] | None = None,
        result_factory: Callable[[dict], FakeInteraction] | None = None,
        delay: float = 0.0,
    ) -> None:
        self._result = result
        self._exc_factory = exc_factory
        self._result_factory = result_factory
        self._delay = delay
        self.calls: list[dict[str, Any]] = []

    async def create(self, **kwargs: Any) -> FakeInteraction:
        self.calls.append(kwargs)
        if self._delay:
            await asyncio.sleep(self._delay)
        if self._exc_factory is not None:
            raise self._exc_factory()
        if self._result_factory is not None:
            return self._result_factory(kwargs)
        assert self._result is not None
        return self._result


class FakeGeminiClient:
    def __init__(self, interactions: FakeInteractionsResource) -> None:
        self.interactions = interactions
        self.aclose_called = False
        self.aclose_calls = 0

    async def aclose(self) -> None:
        self.aclose_called = True
        self.aclose_calls += 1
