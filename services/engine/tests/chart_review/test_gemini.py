"""GeminiChartVisionProvider: request shape, structured output, error
mapping, sanitization, retry-ownership, lifecycle, and concurrency. Fully
offline — no google-genai network call, no real API key.

Two layers, mirroring A1B's own two-layer strategy:
1. Fake-client tests against `gemini_fakes.py` doubles.
2. Real-SDK compatibility tests: a real `google.genai.Client`/`AsyncClient`
   wired to an `httpx.MockTransport`, so HTTP responses/failures pass
   through the actual pinned SDK's own translation/retry-resolution layer.
"""

from __future__ import annotations

import asyncio
import base64
import json
from collections.abc import Callable

import httpx
import pytest
from google import genai
from google.genai import types

from app.ai_failures import AiProviderFailureReason
from app.chart_review.gemini import GeminiChartVisionProvider
from app.chart_review.gemini_config import (
    GEMINI_CHART_FALLBACK_MODEL,
    GEMINI_CHART_MAX_OUTPUT_TOKENS,
    GEMINI_CHART_MEDIA_RESOLUTION,
    GEMINI_CHART_MODEL,
    GEMINI_CHART_SDK_RETRY_ATTEMPTS,
    GEMINI_CHART_STORE_INTERACTION,
    GEMINI_CHART_THINKING_LEVEL,
)
from app.chart_review.gemini_prompt import build_gemini_chart_response_schema
from app.chart_review.image import build_chart_image_payload
from app.chart_review.models import ChartReading
from app.chart_review.prompt import build_chart_vision_request
from app.chart_review.provider import ChartVisionProviderError

from .gemini_fakes import (
    FakeGeminiClient,
    FakeInteraction,
    FakeInteractionsResource,
    FakeUsage,
    make_connection_error,
    make_status_error,
    make_timeout_error,
)


def run(coro):
    return asyncio.run(coro)


def _payload(data: bytes = b"fake-chart-screenshot-bytes"):
    return build_chart_image_payload(data, mime_type="image/png")


def _request(payload=None):
    payload = payload or _payload()
    return build_chart_vision_request(
        payload.envelope, user_selected_symbol="BTCUSDT", user_selected_timeframe="H1"
    )


# --- request shape / config -------------------------------------------


def test_correct_model_id_passed():
    resource = FakeInteractionsResource(result=FakeInteraction(output_text="{}"))
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    payload = _payload()
    run(provider.generate(_request(payload), payload))
    assert len(resource.calls) == 1
    assert resource.calls[0]["model"] == GEMINI_CHART_MODEL == "gemini-3.5-flash-lite"


def test_store_is_always_false():
    resource = FakeInteractionsResource(result=FakeInteraction(output_text="{}"))
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    payload = _payload()
    run(provider.generate(_request(payload), payload))
    assert resource.calls[0]["store"] is False
    assert resource.calls[0]["store"] == GEMINI_CHART_STORE_INTERACTION


def test_thinking_level_is_low():
    resource = FakeInteractionsResource(result=FakeInteraction(output_text="{}"))
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    payload = _payload()
    run(provider.generate(_request(payload), payload))
    sent = resource.calls[0]["generation_config"]["thinking_level"]
    assert sent == GEMINI_CHART_THINKING_LEVEL == "low"


def test_max_output_tokens_exact():
    resource = FakeInteractionsResource(result=FakeInteraction(output_text="{}"))
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    payload = _payload()
    run(provider.generate(_request(payload), payload))
    sent = resource.calls[0]["generation_config"]["max_output_tokens"]
    assert sent == GEMINI_CHART_MAX_OUTPUT_TOKENS == 4096


def test_no_tools_no_background_no_previous_interaction_id():
    resource = FakeInteractionsResource(result=FakeInteraction(output_text="{}"))
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    payload = _payload()
    run(provider.generate(_request(payload), payload))
    kwargs = resource.calls[0]
    assert "tools" not in kwargs
    assert "background" not in kwargs
    assert "previous_interaction_id" not in kwargs
    assert kwargs["stream"] is False


def test_structured_response_schema_is_sanitized_gemini_schema():
    resource = FakeInteractionsResource(result=FakeInteraction(output_text="{}"))
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    payload = _payload()
    run(provider.generate(_request(payload), payload))
    response_format = resource.calls[0]["response_format"]
    assert response_format["type"] == "text"
    assert response_format["mime_type"] == "application/json"
    assert response_format["schema"] == build_gemini_chart_response_schema()
    # The schema actually sent is never the raw, unmodified ChartReading
    # schema — it must be the sanitized derivative, since the raw schema
    # still carries provider-unsupported keywords (see
    # test_gemini_prompt.py for the full recursive-walk proof).
    assert response_format["schema"] != ChartReading.model_json_schema()


# --- input: bytes/mime/resolution/hints ---------------------------------


def test_actual_payload_bytes_are_base64_encoded_in_request():
    data = b"deterministic screenshot bytes for encoding check"
    payload = build_chart_image_payload(data, mime_type="image/png")
    resource = FakeInteractionsResource(result=FakeInteraction(output_text="{}"))
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    run(provider.generate(_request(payload), payload))
    sent_input = resource.calls[0]["input"]
    image_item = next(item for item in sent_input if item["type"] == "image")
    assert base64.b64decode(image_item["data"]) == data


def test_exact_mime_type_preserved():
    payload = build_chart_image_payload(b"jpeg bytes", mime_type="image/jpeg")
    resource = FakeInteractionsResource(result=FakeInteraction(output_text="{}"))
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    run(provider.generate(_request(payload), payload))
    image_item = next(item for item in resource.calls[0]["input"] if item["type"] == "image")
    assert image_item["mime_type"] == "image/jpeg"


def test_resolution_high_present_on_image_item():
    payload = _payload()
    resource = FakeInteractionsResource(result=FakeInteraction(output_text="{}"))
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    run(provider.generate(_request(payload), payload))
    image_item = next(item for item in resource.calls[0]["input"] if item["type"] == "image")
    assert image_item["resolution"] == GEMINI_CHART_MEDIA_RESOLUTION == "high"


def test_exactly_one_image_supplied():
    payload = _payload()
    resource = FakeInteractionsResource(result=FakeInteraction(output_text="{}"))
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    run(provider.generate(_request(payload), payload))
    image_items = [item for item in resource.calls[0]["input"] if item["type"] == "image"]
    assert len(image_items) == 1


def test_no_file_api_or_uri_reference():
    payload = _payload()
    resource = FakeInteractionsResource(result=FakeInteraction(output_text="{}"))
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    run(provider.generate(_request(payload), payload))
    image_item = next(item for item in resource.calls[0]["input"] if item["type"] == "image")
    assert "file_id" not in image_item
    assert "uri" not in image_item
    assert "url" not in image_item


def test_user_hints_are_text_only_never_binding():
    payload = _payload()
    resource = FakeInteractionsResource(result=FakeInteraction(output_text="{}"))
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    request = build_chart_vision_request(
        payload.envelope, user_selected_symbol="ETHUSDT", user_selected_timeframe="M15"
    )
    run(provider.generate(request, payload))
    text_item = next(item for item in resource.calls[0]["input"] if item["type"] == "text")
    parsed = json.loads(text_item["text"])
    assert parsed["user_selected_symbol_hint"] == "ETHUSDT"
    assert parsed["user_selected_timeframe_hint"] == "M15"


def test_prompt_forbids_copying_hints_unless_visible():
    from app.chart_review.gemini_prompt import GEMINI_CHART_SYSTEM_INSTRUCTION

    resource = FakeInteractionsResource(result=FakeInteraction(output_text="{}"))
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    payload = _payload()
    run(provider.generate(_request(payload), payload))
    assert resource.calls[0]["system_instruction"] == GEMINI_CHART_SYSTEM_INSTRUCTION
    lowered = GEMINI_CHART_SYSTEM_INSTRUCTION.lower()
    assert "never copy a user-selected symbol/timeframe hint" in lowered


# --- privacy -------------------------------------------------------------


def test_raw_image_bytes_never_in_request_repr():
    marker = b"MARKER_NEVER_IN_REQUEST_REPR_qwerty"
    payload = build_chart_image_payload(marker, mime_type="image/png")
    resource = FakeInteractionsResource(result=FakeInteraction(output_text="{}"))
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    run(provider.generate(_request(payload), payload))
    assert marker not in repr(resource.calls[0]).encode()


def test_base64_encoded_image_never_in_request_or_kwargs_repr():
    marker = b"MARKER_BASE64_NEVER_IN_KWARGS_REPR_09182"
    payload = build_chart_image_payload(marker, mime_type="image/png")
    resource = FakeInteractionsResource(result=FakeInteraction(output_text="{}"))
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    run(provider.generate(_request(payload), payload))
    kwargs = resource.calls[0]
    b64_marker = base64.b64encode(marker).decode("utf-8")
    assert b64_marker not in repr(kwargs)
    assert marker not in repr(kwargs).encode()
    content = kwargs["input"]
    assert b64_marker not in repr(content)
    image_item = next(item for item in content if item["type"] == "image")
    assert b64_marker not in repr(image_item)
    # The real data is still there, just not exposed by repr() -- the SDK
    # (and json.dumps) must still see the full underlying string.
    assert image_item["data"] == b64_marker


def test_base64_image_never_in_exception_or_result_repr():
    marker = b"MARKER_BASE64_NEVER_IN_EXC_abcxyz"
    payload = build_chart_image_payload(marker, mime_type="image/png")
    resource = FakeInteractionsResource(exc_factory=lambda: make_status_error(500))
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    b64_marker = base64.b64encode(marker)
    with pytest.raises(ChartVisionProviderError) as excinfo:
        run(provider.generate(_request(payload), payload))
    assert b64_marker not in repr(excinfo.value).encode()
    assert marker not in repr(excinfo.value).encode()


def test_api_key_never_in_built_provider_repr():
    """`build_gemini_chart_vision_provider()` never stores settings/the raw
    key on the provider object — only the already-constructed SDK client,
    which itself never exposes the key via `repr()`."""
    from app.chart_review.gemini import build_gemini_chart_vision_provider
    from app.chart_review.gemini_config import GeminiChartSettings

    secret_value = "sk-test-key-never-in-any-repr-000111"
    settings = GeminiChartSettings(gemini_api_key=secret_value, _env_file=None)
    provider = build_gemini_chart_vision_provider(settings)
    assert provider is not None
    assert secret_value not in repr(provider)
    assert secret_value not in repr(provider._client)


def test_sdk_exception_secret_never_leaks_through_sanitized_exception():
    secret = "sk-super-secret-chart-vision-98765"
    resource = FakeInteractionsResource(
        exc_factory=lambda: make_status_error(429, body=f"leaked {secret} in body")
    )
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    payload = _payload()
    with pytest.raises(ChartVisionProviderError) as excinfo:
        run(provider.generate(_request(payload), payload))
    message = str(excinfo.value)
    assert secret not in message
    assert "leaked" not in message
    assert message == "gemini chart vision rate limited (429)"


# --- structured response --------------------------------------------------


def test_valid_json_yields_provider_response():
    resource = FakeInteractionsResource(
        result=FakeInteraction(output_text='{"readable": true}', model="gemini-3.8-flash")
    )
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    payload = _payload()
    response = run(provider.generate(_request(payload), payload))
    assert response.provider == "GEMINI"
    assert response.model == "gemini-3.8-flash"
    assert response.output == {"readable": True}


def test_token_usage_mapped_when_available():
    resource = FakeInteractionsResource(
        result=FakeInteraction(output_text="{}", usage=FakeUsage(total_tokens=321))
    )
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    payload = _payload()
    response = run(provider.generate(_request(payload), payload))
    assert response.token_usage == 321


def test_token_usage_none_when_unavailable():
    resource = FakeInteractionsResource(result=FakeInteraction(output_text="{}", usage=None))
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    payload = _payload()
    response = run(provider.generate(_request(payload), payload))
    assert response.token_usage is None


def test_malformed_json_raises_sanitized_non_retryable_error():
    resource = FakeInteractionsResource(result=FakeInteraction(output_text="not valid json"))
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    payload = _payload()
    with pytest.raises(ChartVisionProviderError) as excinfo:
        run(provider.generate(_request(payload), payload))
    assert excinfo.value.retryable is False
    assert "malformed" in str(excinfo.value)


def test_missing_output_text_raises_sanitized_error():
    resource = FakeInteractionsResource(result=FakeInteraction(output_text=None))
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    payload = _payload()
    with pytest.raises(ChartVisionProviderError) as excinfo:
        run(provider.generate(_request(payload), payload))
    assert excinfo.value.retryable is False


@pytest.mark.parametrize("status", ["incomplete", "failed", "cancelled", "budget_exceeded"])
def test_non_completed_interaction_raises_sanitized_error(status):
    resource = FakeInteractionsResource(result=FakeInteraction(status=status))
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    payload = _payload()
    with pytest.raises(ChartVisionProviderError) as excinfo:
        run(provider.generate(_request(payload), payload))
    assert excinfo.value.retryable is False


def test_adapter_never_reconciles_or_sets_authoritative():
    """The adapter's raw dict output has no `classification` key and no
    `authoritative` promotion — reconciliation belongs to
    ChartReviewService/reconcile() only."""
    resource = FakeInteractionsResource(
        result=FakeInteraction(output_text='{"readable": true}')
    )
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    payload = _payload()
    response = run(provider.generate(_request(payload), payload))
    assert "classification" not in response.output
    assert "authoritative" not in response.output


# --- fake-client error mapping ---------------------------------------------


@pytest.mark.parametrize("status", [400, 401, 403, 404, 409, 422])
def test_non_retryable_status_codes(status):
    resource = FakeInteractionsResource(exc_factory=lambda s=status: make_status_error(s))
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    payload = _payload()
    with pytest.raises(ChartVisionProviderError) as excinfo:
        run(provider.generate(_request(payload), payload))
    assert excinfo.value.retryable is False
    assert len(resource.calls) == 1


@pytest.mark.parametrize(
    ("status", "reason"),
    [
        (401, AiProviderFailureReason.AUTH_CONFIG),
        (403, AiProviderFailureReason.AUTH_CONFIG),
        (408, AiProviderFailureReason.TIMEOUT),
        (429, AiProviderFailureReason.RATE_LIMITED),
        (500, AiProviderFailureReason.TRANSIENT),
    ],
)
def test_failure_reason_is_sanitized_and_specific(status, reason):
    resource = FakeInteractionsResource(exc_factory=lambda: make_status_error(status))
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    payload = _payload()
    with pytest.raises(ChartVisionProviderError) as excinfo:
        run(provider.generate(_request(payload), payload))
    assert excinfo.value.reason is reason


@pytest.mark.parametrize("status", [408, 429, 500, 502, 503, 504])
def test_retryable_status_codes(status):
    resource = FakeInteractionsResource(exc_factory=lambda s=status: make_status_error(s))
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    payload = _payload()
    with pytest.raises(ChartVisionProviderError) as excinfo:
        run(provider.generate(_request(payload), payload))
    assert excinfo.value.retryable is True


def test_transport_timeout_is_retryable():
    resource = FakeInteractionsResource(exc_factory=make_timeout_error)
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    payload = _payload()
    with pytest.raises(ChartVisionProviderError) as excinfo:
        run(provider.generate(_request(payload), payload))
    assert excinfo.value.retryable is True


def test_connection_error_is_retryable():
    resource = FakeInteractionsResource(exc_factory=make_connection_error)
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    payload = _payload()
    with pytest.raises(ChartVisionProviderError) as excinfo:
        run(provider.generate(_request(payload), payload))
    assert excinfo.value.retryable is True


def test_unknown_deterministic_4xx_is_non_retryable():
    resource = FakeInteractionsResource(exc_factory=lambda: make_status_error(451))
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    payload = _payload()
    with pytest.raises(ChartVisionProviderError) as excinfo:
        run(provider.generate(_request(payload), payload))
    assert excinfo.value.retryable is False


def test_retryable_failure_uses_only_primary_then_fallback():
    resource = FakeInteractionsResource(exc_factory=lambda: make_status_error(429))
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    payload = _payload()
    with pytest.raises(ChartVisionProviderError):
        run(provider.generate(_request(payload), payload))
    assert [call["model"] for call in resource.calls] == [
        GEMINI_CHART_MODEL,
        GEMINI_CHART_FALLBACK_MODEL,
    ]


@pytest.mark.parametrize("status", [429, 500])
def test_transient_primary_failure_falls_back_once_and_reports_actual_model(status):
    def result_factory(kwargs):
        if kwargs["model"] == GEMINI_CHART_MODEL:
            raise make_status_error(status)
        return FakeInteraction(
            output_text='{"readable": true}', model=GEMINI_CHART_FALLBACK_MODEL
        )

    resource = FakeInteractionsResource(result_factory=result_factory)
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    payload = _payload()
    response = run(provider.generate(_request(payload), payload))

    assert response.model == GEMINI_CHART_FALLBACK_MODEL
    assert [call["model"] for call in resource.calls] == [
        GEMINI_CHART_MODEL,
        GEMINI_CHART_FALLBACK_MODEL,
    ]


@pytest.mark.parametrize("exc_factory", [make_timeout_error, make_connection_error])
def test_timeout_or_connection_failure_falls_back_once(exc_factory):
    def result_factory(kwargs):
        if kwargs["model"] == GEMINI_CHART_MODEL:
            raise exc_factory()
        return FakeInteraction(
            output_text='{"readable": true}', model=GEMINI_CHART_FALLBACK_MODEL
        )

    resource = FakeInteractionsResource(result_factory=result_factory)
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    payload = _payload()
    response = run(provider.generate(_request(payload), payload))
    assert response.model == GEMINI_CHART_FALLBACK_MODEL
    assert len(resource.calls) == 2


def test_invalid_structured_output_does_not_trigger_model_fallback():
    resource = FakeInteractionsResource(result=FakeInteraction(output_text="not-json"))
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    payload = _payload()
    with pytest.raises(ChartVisionProviderError):
        run(provider.generate(_request(payload), payload))
    assert len(resource.calls) == 1


# --- lifecycle / concurrency -----------------------------------------------


def test_client_reused_across_requests():
    resource = FakeInteractionsResource(result=FakeInteraction(output_text="{}"))
    client = FakeGeminiClient(resource)
    provider = GeminiChartVisionProvider(client)
    payload = _payload()
    run(provider.generate(_request(payload), payload))
    run(provider.generate(_request(payload), payload))
    assert len(resource.calls) == 2
    assert provider._client is client


def test_aclose_closes_underlying_client():
    resource = FakeInteractionsResource(result=FakeInteraction(output_text="{}"))
    client = FakeGeminiClient(resource)
    provider = GeminiChartVisionProvider(client)
    run(provider.aclose())
    assert client.aclose_called is True
    assert client.aclose_calls == 1


def test_fallback_uses_injected_bounded_backoff_and_resource_closes_once():
    delays: list[float] = []

    async def sleeper(delay: float) -> None:
        delays.append(delay)

    def result_factory(kwargs):
        if kwargs["model"] == GEMINI_CHART_MODEL:
            raise make_status_error(429)
        return FakeInteraction(
            output_text='{"readable": true}', model=GEMINI_CHART_FALLBACK_MODEL
        )

    client = FakeGeminiClient(FakeInteractionsResource(result_factory=result_factory))
    provider = GeminiChartVisionProvider(
        client,
        backoff_seconds=1.0,
        sleeper=sleeper,
    )
    payload = _payload()
    run(provider.generate(_request(payload), payload))
    run(provider.aclose())
    assert delays == [1.0]
    assert client.aclose_calls == 1


def test_concurrent_generate_calls_do_not_mix_image_bytes_or_metadata():
    def result_factory(kwargs):
        image_item = next(item for item in kwargs["input"] if item["type"] == "image")
        marker = len(image_item["data"])
        return FakeInteraction(output_text=f'{{"marker": {marker}}}')

    resource = FakeInteractionsResource(result_factory=result_factory, delay=0.01)
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))

    payloads = [
        build_chart_image_payload(f"bytes-{i}".encode() * (i + 1), mime_type="image/png")
        for i in range(5)
    ]

    async def one_call(payload):
        return await provider.generate(_request(payload), payload)

    async def main():
        return await asyncio.gather(*(one_call(p) for p in payloads))

    results = run(main())
    expected_markers = [
        len(base64.b64encode(f"bytes-{i}".encode() * (i + 1))) for i in range(5)
    ]
    actual_markers = [r.output["marker"] for r in results]
    assert actual_markers == expected_markers
    assert len(resource.calls) == 5


def test_concurrent_fallbacks_keep_model_choice_request_local():
    def result_factory(kwargs):
        if kwargs["model"] == GEMINI_CHART_MODEL:
            raise make_status_error(429)
        return FakeInteraction(
            output_text='{"readable": true}', model=GEMINI_CHART_FALLBACK_MODEL
        )

    resource = FakeInteractionsResource(result_factory=result_factory)
    provider = GeminiChartVisionProvider(FakeGeminiClient(resource))
    payloads = [
        build_chart_image_payload(f"bytes-{index}".encode(), mime_type="image/png")
        for index in range(4)
    ]

    async def main():
        return await asyncio.gather(
            *(provider.generate(_request(payload), payload) for payload in payloads)
        )

    results = run(main())
    assert [result.model for result in results] == [GEMINI_CHART_FALLBACK_MODEL] * 4
    assert [call["model"] for call in resource.calls].count(GEMINI_CHART_MODEL) == 4
    assert [call["model"] for call in resource.calls].count(
        GEMINI_CHART_FALLBACK_MODEL
    ) == 4


# =====================================================================
# Real-SDK offline compatibility tests (httpx.MockTransport)
# =====================================================================


def _build_client(handler: Callable[[httpx.Request], httpx.Response]) -> genai.Client:
    transport = httpx.MockTransport(handler)
    client = genai.Client(
        api_key="fake-key-for-offline-test",
        http_options=types.HttpOptions(
            retry_options=types.HttpRetryOptions(
                attempts=GEMINI_CHART_SDK_RETRY_ATTEMPTS,
                initial_delay=0.001,
                max_delay=0.002,
            ),
            async_client_args={"transport": transport},
        ),
    )
    client._api_client._http_options.retry_options.attempts = GEMINI_CHART_SDK_RETRY_ATTEMPTS
    return client


def test_real_sdk_interactions_resolved_max_retries_is_zero():
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("transport should not be reached by this test")

    client = _build_client(handler)
    retry_config = client.aio.interactions.sdk_configuration.retry_config
    assert retry_config.max_retries == 0


def test_real_sdk_makes_exactly_two_http_attempts_on_retryable_failure():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(429, json={"error": {"message": "rate limited"}}, request=request)

    client = _build_client(handler)
    provider = GeminiChartVisionProvider(client.aio)
    payload = _payload()
    with pytest.raises(ChartVisionProviderError):
        run(provider.generate(_request(payload), payload))
    assert calls["n"] == 2


def test_real_sdk_makes_exactly_two_http_attempts_on_transport_failure():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        raise httpx.ConnectTimeout("timed out", request=request)

    client = _build_client(handler)
    provider = GeminiChartVisionProvider(client.aio)
    payload = _payload()
    with pytest.raises(ChartVisionProviderError):
        run(provider.generate(_request(payload), payload))
    assert calls["n"] == 2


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
    provider = GeminiChartVisionProvider(client.aio)
    payload = _payload()
    with pytest.raises(ChartVisionProviderError) as excinfo:
        run(provider.generate(_request(payload), payload))
    assert excinfo.value.retryable is retryable


def test_real_sdk_connect_timeout_is_retryable():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timed out", request=request)

    client = _build_client(handler)
    provider = GeminiChartVisionProvider(client.aio)
    payload = _payload()
    with pytest.raises(ChartVisionProviderError) as excinfo:
        run(provider.generate(_request(payload), payload))
    assert excinfo.value.retryable is True


def test_real_sdk_connect_error_is_retryable():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    client = _build_client(handler)
    provider = GeminiChartVisionProvider(client.aio)
    payload = _payload()
    with pytest.raises(ChartVisionProviderError) as excinfo:
        run(provider.generate(_request(payload), payload))
    assert excinfo.value.retryable is True


def test_real_sdk_transmits_sanitized_schema_and_exact_image_bytes():
    """Inspects the REAL serialized httpx.MockTransport request body (not
    the fake resource) and proves: (1) the sanitized schema -- not the raw
    ChartReading.model_json_schema() -- is what google-genai actually
    transmits over the wire, and (2) the outbound base64 image data decodes
    to the exact original screenshot bytes. Fully offline."""
    marker = b"MARKER_REAL_HTTP_BODY_CHECK_0123456789"
    captured: dict[str, bytes] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = request.content
        return httpx.Response(
            200,
            json={
                "id": "interaction-1",
                "status": "completed",
                "model": "gemini-3.8-flash",
                "steps": [{"type": "model_output", "content": [{"type": "text", "text": "{}"}]}],
            },
            request=request,
        )

    client = _build_client(handler)
    provider = GeminiChartVisionProvider(client.aio)
    payload = build_chart_image_payload(marker, mime_type="image/png")
    run(provider.generate(_request(payload), payload))

    body = json.loads(captured["body"])
    sent_schema = body["response_format"]["schema"]

    for unsupported in ("const", "default", "pattern"):
        assert unsupported not in json.dumps(sent_schema)
    assert sent_schema == build_gemini_chart_response_schema()

    raw_schema_text = json.dumps(ChartReading.model_json_schema())
    assert any(kw in raw_schema_text for kw in ("const", "default", "pattern"))

    sent_content = body["input"][0]["content"]
    image_item = next(item for item in sent_content if item["type"] == "image")
    assert base64.b64decode(image_item["data"]) == marker
    assert image_item["data"] == base64.b64encode(marker).decode("utf-8")


# --- boundary ---------------------------------------------------------


def test_no_research_package_imported_by_gemini_modules():
    import ast
    from pathlib import Path

    import app.chart_review as chart_review_pkg

    forbidden = {"research", "ml_model", "ml_economic_target", "r2_dataset", "r2_model"}
    package_dir = Path(chart_review_pkg.__file__).parent
    for name in ("gemini.py", "gemini_config.py", "gemini_prompt.py"):
        path = package_dir / name
        tree = ast.parse(path.read_text())
        roots: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                roots.add(node.module.split(".")[0])
        assert not roots & forbidden, f"{path} imports a forbidden root: {roots}"


def test_no_explanations_package_imported_by_gemini_modules():
    import ast
    from pathlib import Path

    import app.chart_review as chart_review_pkg

    package_dir = Path(chart_review_pkg.__file__).parent
    for name in ("gemini.py", "gemini_config.py", "gemini_prompt.py"):
        path = package_dir / name
        tree = ast.parse(path.read_text())
        roots: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                roots.add(node.module.split(".")[0])
        assert "explanations" not in roots
