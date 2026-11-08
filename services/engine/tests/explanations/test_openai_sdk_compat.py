"""Real-SDK compatibility for the OpenAI explanation adapter.

A genuine `openai.AsyncOpenAI` client wired to an `httpx2.MockTransport`,
so every HTTP response and failure passes through the actual pinned
SDK's own request serialization, response parsing, exception translation
and retry resolution. Nothing here reaches the network: `MockTransport`
answers every request in-process, and the API key is a literal
placeholder.

`openai==3.46.0` builds on `httpx2`, not on the engine's own `httpx` —
that is why this module imports `httpx2`.

These tests exist because the fake-client suite cannot see three things
that only the real SDK decides: whether `max_retries=0` actually yields
one HTTP attempt, what the request body really looks like once the SDK
has serialized the kwargs, and how `output_text` behaves when the
response carries a refusal rather than text.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable

import httpx2
import pytest
from openai import AsyncOpenAI

from app.ai_failures import AiProviderFailureReason
from app.explanations.facts import build_fact_catalog
from app.explanations.openai_config import (
    OPENAI_MODEL,
    OPENAI_SDK_RETRY_ATTEMPTS,
    OPENAI_STORE_RESPONSE,
)
from app.explanations.openai_provider import OpenAiExplanationProvider
from app.explanations.prompt import build_provider_request
from app.explanations.provider import ProviderError

from .conftest import make_context

SECRET = "sentinel-secret-must-not-leak"

_USAGE = {
    "input_tokens": 10,
    "output_tokens": 5,
    "total_tokens": 15,
    "input_tokens_details": {"cached_tokens": 0},
    "output_tokens_details": {"reasoning_tokens": 0},
}


def run(coro):
    return asyncio.run(coro)


def _request():
    return build_provider_request(build_fact_catalog(make_context()))


def _response_body(
    *,
    status: str = "completed",
    content: list[dict] | None = None,
    incomplete_reason: str | None = None,
) -> dict:
    if content is None:
        content = [
            {"type": "output_text", "text": '{"market_context": "ok"}', "annotations": []}
        ]
    body: dict = {
        "id": "resp_1",
        "object": "response",
        "created_at": 0,
        "status": status,
        "model": OPENAI_MODEL,
        "output": [
            {
                "id": "msg_1",
                "type": "message",
                "role": "assistant",
                "status": "completed",
                "content": content,
            }
        ],
        "parallel_tool_calls": False,
        "tool_choice": "auto",
        "tools": [],
        "usage": _USAGE,
    }
    if incomplete_reason is not None:
        body["incomplete_details"] = {"reason": incomplete_reason}
    return body


def _client(
    handler: Callable[[httpx2.Request], httpx2.Response],
) -> AsyncOpenAI:
    """A real `AsyncOpenAI` whose transport is offline. `max_retries` is
    the accepted configuration value, not a test-local convenience."""
    return AsyncOpenAI(
        api_key="sk-placeholder-not-a-real-key",
        max_retries=OPENAI_SDK_RETRY_ATTEMPTS,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler)),
    )


def _drive(handler, **provider_kwargs):
    """Run one `generate()` against `handler`, returning
    `(result_or_none, raised_or_none, requests)`."""
    requests: list[httpx2.Request] = []

    def recording(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return handler(request)

    async def scenario():
        client = _client(recording)
        provider = OpenAiExplanationProvider(client, **provider_kwargs)
        try:
            return await provider.generate(_request()), None
        except ProviderError as exc:
            return None, exc
        finally:
            await provider.aclose()

    result, error = run(scenario())
    return result, error, requests


# --- retry ownership --------------------------------------------------


def test_sdk_makes_exactly_one_http_attempt_on_a_retryable_status():
    """The SDK default is 2 retries. If `max_retries=0` were not honoured
    at construction, a single 500 would become three HTTP requests and
    the adapter's bounded-attempt policy would be a fiction."""
    _, error, requests = _drive(lambda _: httpx2.Response(500, json={"error": "boom"}))
    assert isinstance(error, ProviderError)
    assert len(requests) == 1


def test_sdk_makes_exactly_one_http_attempt_on_a_rate_limit():
    _, error, requests = _drive(lambda _: httpx2.Response(429, json={"error": "slow down"}))
    assert isinstance(error, ProviderError)
    assert error.reason is AiProviderFailureReason.RATE_LIMITED
    assert len(requests) == 1


def test_configured_sdk_retry_attempts_is_zero():
    assert OPENAI_SDK_RETRY_ATTEMPTS == 0


# --- request serialization --------------------------------------------


def test_serialized_request_carries_the_strict_json_schema():
    _, error, requests = _drive(lambda _: httpx2.Response(200, json=_response_body()))
    assert error is None
    body = json.loads(requests[0].content)
    fmt = body["text"]["format"]
    assert fmt["type"] == "json_schema"
    assert fmt["strict"] is True
    assert fmt["schema"]["required"] == list(fmt["schema"]["properties"])
    assert fmt["schema"]["additionalProperties"] is False


def test_serialized_request_is_stateless_and_toolless():
    _, _, requests = _drive(lambda _: httpx2.Response(200, json=_response_body()))
    body = json.loads(requests[0].content)
    assert body["store"] is False is OPENAI_STORE_RESPONSE
    assert body["stream"] is False
    assert "tools" not in body
    assert body["reasoning"] == {"effort": "none"}


def test_serialized_request_targets_the_responses_endpoint():
    _, _, requests = _drive(lambda _: httpx2.Response(200, json=_response_body()))
    assert requests[0].url.path.endswith("/responses")


def test_the_real_sdk_accepts_the_adapted_schema_without_complaint():
    """A schema the SDK itself refuses to serialize would fail here
    before any network call."""
    result, error, _ = _drive(lambda _: httpx2.Response(200, json=_response_body()))
    assert error is None
    assert result is not None
    assert result.output == {"market_context": "ok"}


# --- response parsing through the real SDK ----------------------------


def test_successful_response_is_parsed_with_real_usage_accounting():
    result, error, _ = _drive(lambda _: httpx2.Response(200, json=_response_body()))
    assert error is None
    assert result is not None
    assert result.provider == "OPENAI"
    assert result.model == OPENAI_MODEL
    assert result.token_usage == 15


def test_real_refusal_part_is_detected_although_output_text_is_empty():
    """The SDK's `output_text` property ignores refusal parts, so this is
    the shape that would otherwise be misreported as 'no output'."""
    body = _response_body(content=[{"type": "refusal", "refusal": SECRET}])
    _, error, _ = _drive(lambda _: httpx2.Response(200, json=body))
    assert isinstance(error, ProviderError)
    assert "refused" in str(error)
    assert SECRET not in str(error)
    assert error.retryable is False


def test_real_incomplete_response_reports_the_truncation_reason():
    body = _response_body(
        status="incomplete",
        content=[{"type": "output_text", "text": '{"market_con', "annotations": []}],
        incomplete_reason="max_output_tokens",
    )
    _, error, _ = _drive(lambda _: httpx2.Response(200, json=body))
    assert isinstance(error, ProviderError)
    assert "max_output_tokens" in str(error)
    assert error.retryable is False


def test_real_content_filter_incompletion_is_reported():
    body = _response_body(status="incomplete", incomplete_reason="content_filter")
    _, error, _ = _drive(lambda _: httpx2.Response(200, json=body))
    assert isinstance(error, ProviderError)
    assert "content_filter" in str(error)


# --- sanitization through the real SDK --------------------------------


@pytest.mark.parametrize("status", [400, 401, 403, 429, 500])
def test_real_sdk_error_bodies_never_leak(status):
    _, error, _ = _drive(lambda _: httpx2.Response(status, json={"error": {"message": SECRET}}))
    assert isinstance(error, ProviderError)
    assert SECRET not in str(error)
    assert SECRET not in repr(error)


@pytest.mark.parametrize(
    ("status", "reason"),
    [
        (401, AiProviderFailureReason.AUTH_CONFIG),
        (403, AiProviderFailureReason.AUTH_CONFIG),
        (429, AiProviderFailureReason.RATE_LIMITED),
        (500, AiProviderFailureReason.TRANSIENT),
        (503, AiProviderFailureReason.TRANSIENT),
    ],
)
def test_real_sdk_status_classification(status, reason):
    _, error, _ = _drive(lambda _: httpx2.Response(status, json={"error": "x"}))
    assert isinstance(error, ProviderError)
    assert error.reason is reason


def test_real_transport_failure_maps_to_transient():
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("connection refused", request=request)

    _, error, _ = _drive(handler)
    assert isinstance(error, ProviderError)
    assert error.reason is AiProviderFailureReason.TRANSIENT


def test_real_transport_timeout_maps_to_timeout():
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("timed out", request=request)

    _, error, _ = _drive(handler)
    assert isinstance(error, ProviderError)
    assert error.reason is AiProviderFailureReason.TIMEOUT


def test_api_key_never_appears_in_a_failure_message():
    _, error, requests = _drive(lambda _: httpx2.Response(401, json={"error": "nope"}))
    assert isinstance(error, ProviderError)
    assert "sk-placeholder-not-a-real-key" not in str(error)
    assert "sk-placeholder-not-a-real-key" not in repr(error)
    # The key does travel in the Authorization header, as it must.
    assert requests[0].headers.get("authorization") is not None


# --- `response.status` is genuinely untrusted --------------------------


def test_the_real_sdk_does_not_enforce_the_status_literal():
    """The premise of the sanitization: the SDK *types* `status` as a
    `Literal` but constructs an unexpected value as-is, so it is
    provider-controlled text by the time the adapter sees it. If a future
    SDK version started rejecting it, this test would fail and the
    allowlist could be reconsidered."""
    body = _response_body(status=SECRET)
    _, error, _ = _drive(lambda _: httpx2.Response(200, json=body))
    assert isinstance(error, ProviderError)
    assert SECRET not in str(error)
    assert SECRET not in repr(error)
    assert "status=unrecognized" in str(error)


def test_a_real_documented_status_is_still_reported_verbatim():
    body = _response_body(status="failed")
    _, error, _ = _drive(lambda _: httpx2.Response(200, json=body))
    assert isinstance(error, ProviderError)
    assert "status=failed" in str(error)
