"""Offline fakes for the OpenAI chart-vision adapter — no network call, no
real API key.

Only the object shapes the adapter actually reads are faked (`.status`,
`.output_text`, `.output`, `.model`, `.usage.total_tokens`,
`.incomplete_details.reason`). Note that `openai==3.46.0` builds its HTTP
layer on `httpx2`, not on the engine's own `httpx`, so the real
exceptions constructed here take `httpx2` request/response objects.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

import httpx2
from openai import APIConnectionError, APIStatusError, APITimeoutError

_URL = "https://api.openai.invalid/v1/responses"


def make_status_error(status_code: int, *, body: str = "raw body from openai") -> APIStatusError:
    """Build the real `openai.APIStatusError` the SDK raises for an
    HTTP-status failure, with a raw body present — so sanitization tests
    have something that must *not* leak."""
    request = httpx2.Request("POST", _URL)
    response = httpx2.Response(status_code, request=request, text=body)
    return APIStatusError(f"error {status_code}: {body}", response=response, body=body)


def make_timeout_error() -> APITimeoutError:
    return APITimeoutError(httpx2.Request("POST", _URL))


def make_connection_error() -> APIConnectionError:
    return APIConnectionError(message="connection refused", request=httpx2.Request("POST", _URL))


class FakeUsage:
    def __init__(self, total_tokens: int) -> None:
        self.total_tokens = total_tokens


class FakeIncompleteDetails:
    def __init__(self, reason: str | None) -> None:
        self.reason = reason


class FakeContentPart:
    def __init__(self, *, type: str, text: str | None = None, refusal: str | None = None) -> None:
        self.type = type
        self.text = text
        self.refusal = refusal


class FakeOutputMessage:
    def __init__(self, content: list[FakeContentPart], *, type: str = "message") -> None:
        self.type = type
        self.content = content


class FakeResponse:
    """`output_text` is settable here rather than derived, so a test can
    pin the adapter's handling of a shape directly. The real SDK derives
    it from `output`; `test_openai_sdk_compat.py` covers that path with a
    genuine client."""

    def __init__(
        self,
        *,
        status: str = "completed",
        output_text: str | None = "{}",
        model: str = "gpt-6.1-terra",
        usage: FakeUsage | None = None,
        output: list[Any] | None = None,
        incomplete_details: FakeIncompleteDetails | None = None,
    ) -> None:
        self.status = status
        self.output_text = output_text
        self.model = model
        self.usage = usage
        self.output = output if output is not None else []
        self.incomplete_details = incomplete_details


def make_refusal_response(text: str = "I can't help with that") -> FakeResponse:
    """A refused response: the SDK's `output_text` is empty because a
    refusal is not an `output_text` part, which is precisely why the
    adapter must inspect `output` structurally."""
    return FakeResponse(
        output_text="",
        output=[FakeOutputMessage([FakeContentPart(type="refusal", refusal=text)])],
    )


class FakeResponsesResource:
    """Records every call's kwargs; can be configured to return a fixed
    result, raise a fixed exception, or compute a per-call result from the
    call's own input (for concurrency-isolation tests)."""

    def __init__(
        self,
        *,
        result: FakeResponse | None = None,
        exc_factory: Callable[[], BaseException] | None = None,
        result_factory: Callable[[dict], FakeResponse] | None = None,
        exc_sequence: list[BaseException | None] | None = None,
        delay: float = 0.0,
    ) -> None:
        self._result = result
        self._exc_factory = exc_factory
        self._result_factory = result_factory
        self._exc_sequence = exc_sequence
        self._delay = delay
        self.calls: list[dict[str, Any]] = []

    async def create(self, **kwargs: Any) -> FakeResponse:
        index = len(self.calls)
        self.calls.append(kwargs)
        if self._delay:
            await asyncio.sleep(self._delay)
        if self._exc_sequence is not None:
            planned = self._exc_sequence[index] if index < len(self._exc_sequence) else None
            if planned is not None:
                raise planned
        if self._exc_factory is not None:
            raise self._exc_factory()
        if self._result_factory is not None:
            return self._result_factory(kwargs)
        assert self._result is not None
        return self._result


class FakeOpenAiClient:
    def __init__(self, responses: FakeResponsesResource) -> None:
        self.responses = responses
        self.close_called = False
        self.close_calls = 0

    async def close(self) -> None:
        self.close_called = True
        self.close_calls += 1
