"""Offline fakes for the Gemini adapter — no google-genai network call, no
real SDK client, no API key. Only object shapes the adapter actually reads
(`.status`, `.output_text`, `.model`, `.usage.total_tokens`) are faked."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

import httpx
from google.genai._gaos.errors import GenAiError


def make_genai_error(status_code: int, *, body: str = "raw body from gemini") -> GenAiError:
    response = httpx.Response(
        status_code,
        request=httpx.Request("POST", "https://example.invalid/v1/interactions"),
        text=body,
    )
    return GenAiError("boom", response, body)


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

    async def aclose(self) -> None:
        self.aclose_called = True
