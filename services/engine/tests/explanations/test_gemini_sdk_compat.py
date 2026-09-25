"""Real-SDK offline compatibility tests for the Gemini adapter.

Unlike `test_gemini_provider.py` (which drives `GeminiExplanationProvider`
against hand-written fakes that bypass the SDK entirely), these tests build
a REAL `google.genai.Client`/`AsyncClient` wired to an `httpx.MockTransport`
so HTTP responses/failures pass through the actual pinned
`google-genai==2.23.0` Interactions bridge (`client.aio.interactions`,
`async_wrap_sdk_call`, `compat_errors` translation, retry-config resolution)
before reaching the adapter. Fully offline — no real network call, no real
API key — but exercises the genuine exception surface and retry-config
resolution the adapter must handle correctly.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable

import httpx
import pytest
from google import genai
from google.genai import types

from app.explanations.facts import build_fact_catalog
from app.explanations.gemini import GeminiExplanationProvider
from app.explanations.gemini_config import GEMINI_SDK_RETRY_ATTEMPTS
from app.explanations.prompt import build_provider_request
from app.explanations.provider import ProviderError

from .conftest import make_context


def run(coro):
    return asyncio.run(coro)


def _request():
    context = make_context()
    return build_provider_request(build_fact_catalog(context))


def _build_client(handler: Callable[[httpx.Request], httpx.Response]) -> genai.Client:
    """A real `genai.Client` wired to an offline `httpx.MockTransport`,
    with the same post-construction retry-config correction
    `build_gemini_provider()` applies (see `gemini_config.py` for the
    verified SDK coercion defect this works around)."""
    transport = httpx.MockTransport(handler)
    client = genai.Client(
        api_key="fake-key-for-offline-test",
        http_options=types.HttpOptions(
            retry_options=types.HttpRetryOptions(
                attempts=GEMINI_SDK_RETRY_ATTEMPTS,
                initial_delay=0.001,
                max_delay=0.002,
            ),
            async_client_args={"transport": transport},
        ),
    )
    client._api_client._http_options.retry_options.attempts = GEMINI_SDK_RETRY_ATTEMPTS
    return client


# --- (A) real-SDK error-status translation -------------------------------


@pytest.mark.parametrize(
    ("status", "retryable"),
    [
        (400, False),
        (401, False),
        (403, False),
        (404, False),
        (408, True),
        (409, False),
        (422, False),
        (429, True),
        (500, True),
        (502, True),
        (503, True),
        (504, True),
    ],
)
def test_real_sdk_status_translation_maps_to_policy(status, retryable):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status, json={"error": {"message": "boom", "code": status}}, request=request
        )

    client = _build_client(handler)
    provider = GeminiExplanationProvider(client.aio)
    with pytest.raises(ProviderError) as excinfo:
        run(provider.generate(_request()))
    assert excinfo.value.retryable is retryable


def test_real_sdk_status_error_message_never_leaks_raw_body():
    secret = "sk-super-secret-real-sdk-12345"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429,
            json={"error": {"message": f"leaked {secret} in body", "code": 429}},
            request=request,
        )

    client = _build_client(handler)
    provider = GeminiExplanationProvider(client.aio)
    with pytest.raises(ProviderError) as excinfo:
        run(provider.generate(_request()))
    message = str(excinfo.value)
    assert secret not in message
    assert "leaked" not in message


# --- (B) real-SDK transport-failure translation ---------------------------


def test_real_sdk_connect_timeout_is_retryable():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timed out", request=request)

    client = _build_client(handler)
    provider = GeminiExplanationProvider(client.aio)
    with pytest.raises(ProviderError) as excinfo:
        run(provider.generate(_request()))
    assert excinfo.value.retryable is True


def test_real_sdk_connect_error_is_retryable():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    client = _build_client(handler)
    provider = GeminiExplanationProvider(client.aio)
    with pytest.raises(ProviderError) as excinfo:
        run(provider.generate(_request()))
    assert excinfo.value.retryable is True


# --- (C) real-SDK retry-config resolution ---------------------------------


def test_real_sdk_interactions_resolved_max_retries_is_zero():
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("transport should not be reached by this test")

    client = _build_client(handler)
    retry_config = client.aio.interactions.sdk_configuration.retry_config
    assert retry_config.max_retries == 0


# --- (D) exactly one SDK HTTP attempt per generate() call -----------------


def test_real_sdk_makes_exactly_two_http_attempts_on_retryable_failure():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(429, json={"error": {"message": "rate limited"}}, request=request)

    client = _build_client(handler)
    provider = GeminiExplanationProvider(client.aio)
    with pytest.raises(ProviderError):
        run(provider.generate(_request()))
    assert calls["n"] == 2


def test_real_sdk_makes_exactly_two_http_attempts_on_transport_failure():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        raise httpx.ConnectTimeout("timed out", request=request)

    client = _build_client(handler)
    provider = GeminiExplanationProvider(client.aio)
    with pytest.raises(ProviderError):
        run(provider.generate(_request()))
    assert calls["n"] == 2
