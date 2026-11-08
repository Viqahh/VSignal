"""OpenAiChartVisionProvider: request shape, multimodal input, strict
structured output, error mapping, image-byte redaction, retry-ownership,
lifecycle, and concurrency. Fully offline — no OpenAI network call, no
real API key.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json

import pytest

from app.ai_failures import AiProviderFailureReason
from app.ai_schema import build_strict_openai_schema
from app.chart_review.gemini_prompt import (
    GEMINI_CHART_SYSTEM_INSTRUCTION,
    build_gemini_chart_text_prompt,
)
from app.chart_review.image import build_chart_image_payload
from app.chart_review.models import ChartReading
from app.chart_review.openai_config import (
    OPENAI_CHART_IMAGE_DETAIL,
    OPENAI_CHART_MAX_OUTPUT_TOKENS,
    OPENAI_CHART_MODEL,
    OPENAI_CHART_MODEL_SEQUENCE,
    OPENAI_CHART_REASONING_EFFORT,
    OPENAI_CHART_RESPONSE_SCHEMA_NAME,
    OPENAI_CHART_STORE_RESPONSE,
    OpenAiChartSettings,
)
from app.chart_review.openai_prompt import build_openai_chart_response_schema
from app.chart_review.openai_vision import (
    OpenAiChartVisionProvider,
    build_openai_chart_vision_provider,
)
from app.chart_review.prompt import build_chart_vision_request
from app.chart_review.provider import ChartVisionProvider, ChartVisionProviderError

from .openai_fakes import (
    FakeOpenAiClient,
    FakeResponse,
    FakeResponsesResource,
    FakeUsage,
    make_connection_error,
    make_refusal_response,
    make_status_error,
    make_timeout_error,
)

SECRET = "sentinel-secret-must-not-leak"
SENTINEL_BYTES = b"\x89PNG-sentinel-screenshot-bytes-must-not-leak"


def run(coro):
    return asyncio.run(coro)


def _payload(data: bytes = SENTINEL_BYTES):
    return build_chart_image_payload(data, mime_type="image/png")


def _request(payload=None):
    payload = payload or _payload()
    return build_chart_vision_request(
        payload.envelope, user_selected_symbol="BTCUSDT", user_selected_timeframe="H1"
    )


def _provider(resource: FakeResponsesResource, **kwargs) -> OpenAiChartVisionProvider:
    return OpenAiChartVisionProvider(FakeOpenAiClient(resource), **kwargs)


def _ok() -> FakeResponsesResource:
    return FakeResponsesResource(result=FakeResponse())


def _generate(resource: FakeResponsesResource, **kwargs):
    payload = _payload()
    provider = _provider(resource, **kwargs)
    return run(provider.generate(_request(payload), payload))


# --- request shape / config -------------------------------------------


def test_satisfies_the_provider_protocol():
    assert isinstance(_provider(_ok()), ChartVisionProvider)


def test_configured_model_is_terra():
    """Per-surface model choice: the screenshot-extraction task runs a
    stronger tier than the text-only explanation surface."""
    resource = _ok()
    _generate(resource)
    assert resource.calls[0]["model"] == OPENAI_CHART_MODEL == "gpt-6.1-terra"


def test_fallback_cascade_is_off_initially():
    assert OPENAI_CHART_MODEL_SEQUENCE == (OPENAI_CHART_MODEL,)


def test_store_is_always_false_so_the_screenshot_is_not_retained():
    resource = _ok()
    _generate(resource)
    assert resource.calls[0]["store"] is False is OPENAI_CHART_STORE_RESPONSE


def test_streaming_is_never_enabled():
    resource = _ok()
    _generate(resource)
    assert resource.calls[0]["stream"] is False


def test_no_tools_are_ever_enabled():
    resource = _ok()
    _generate(resource)
    assert "tools" not in resource.calls[0]
    assert "tool_choice" not in resource.calls[0]


def test_reasoning_effort_is_none():
    resource = _ok()
    _generate(resource)
    assert resource.calls[0]["reasoning"] == {"effort": OPENAI_CHART_REASONING_EFFORT}


def test_max_output_tokens_exact():
    resource = _ok()
    _generate(resource)
    assert resource.calls[0]["max_output_tokens"] == OPENAI_CHART_MAX_OUTPUT_TOKENS == 4096


def test_instructions_are_the_shared_system_instruction():
    resource = _ok()
    _generate(resource)
    assert resource.calls[0]["instructions"] == GEMINI_CHART_SYSTEM_INSTRUCTION


def test_response_format_is_strict_json_schema():
    resource = _ok()
    _generate(resource)
    fmt = resource.calls[0]["text"]["format"]
    assert fmt["type"] == "json_schema"
    assert fmt["strict"] is True
    assert fmt["name"] == OPENAI_CHART_RESPONSE_SCHEMA_NAME


def test_schema_sent_is_the_strict_adaptation_not_the_raw_model_schema():
    resource = _ok()
    _generate(resource)
    sent = resource.calls[0]["text"]["format"]["schema"]
    raw = ChartReading.model_json_schema()
    assert sent == build_openai_chart_response_schema() == build_strict_openai_schema(raw)
    assert sent != raw


def test_image_provenance_is_pinned_in_the_sent_schema():
    resource = _ok()
    _generate(resource)
    sent = resource.calls[0]["text"]["format"]["schema"]
    observation = sent["$defs"]["ImageObservation_str_"]
    assert observation["properties"]["authoritative"]["enum"] == [False]
    assert observation["properties"]["source"]["enum"] == ["IMAGE_EXTRACTION"]


# --- multimodal input -------------------------------------------------


def test_content_order_is_text_then_image():
    resource = _ok()
    _generate(resource)
    content = resource.calls[0]["input"][0]["content"]
    assert [part["type"] for part in content] == ["input_text", "input_image"]


def test_exactly_one_image_part_is_sent():
    resource = _ok()
    _generate(resource)
    content = resource.calls[0]["input"][0]["content"]
    assert sum(1 for part in content if part["type"] == "input_image") == 1


def test_text_part_is_the_shared_canonical_serialization():
    resource = _ok()
    payload = _payload()
    request = _request(payload)
    run(_provider(resource).generate(request, payload))
    text = resource.calls[0]["input"][0]["content"][0]["text"]
    assert text == build_gemini_chart_text_prompt(request)


def test_image_detail_is_high():
    resource = _ok()
    _generate(resource)
    image = resource.calls[0]["input"][0]["content"][1]
    assert image["detail"] == OPENAI_CHART_IMAGE_DETAIL == "high"


def test_image_travels_inline_as_a_data_url_with_the_declared_mime_type():
    resource = _ok()
    _generate(resource)
    image = resource.calls[0]["input"][0]["content"][1]
    assert image["image_url"].startswith("data:image/png;base64,")
    assert "file_id" not in image


def test_the_exact_screenshot_bytes_reach_the_provider():
    """The bytes must survive encoding unchanged — a chart reading of a
    corrupted image would be silently wrong rather than failing."""
    resource = _ok()
    payload = _payload()
    run(_provider(resource).generate(_request(payload), payload))
    encoded = resource.calls[0]["input"][0]["content"][1]["image_url"]
    decoded = base64.b64decode(encoded.split(",", 1)[1])
    assert decoded == SENTINEL_BYTES
    assert hashlib.sha256(decoded).hexdigest() == hashlib.sha256(payload.data).hexdigest()


def test_image_bytes_are_redacted_from_the_input_repr():
    """A stray `repr(kwargs)` in a log must never print the screenshot."""
    resource = _ok()
    _generate(resource)
    rendered = repr(resource.calls[0])
    assert "<redacted-inline-image>" in rendered
    assert base64.b64encode(SENTINEL_BYTES).decode() not in rendered


def test_image_bytes_are_redacted_from_the_image_part_repr():
    resource = _ok()
    _generate(resource)
    image = resource.calls[0]["input"][0]["content"][1]
    assert repr(image["image_url"]) == "<redacted-inline-image>"
    # The wire value itself is unchanged.
    assert str(image["image_url"]).startswith("data:image/png;base64,")


def test_raw_bytes_never_appear_in_the_request_or_its_repr():
    resource = _ok()
    payload = _payload()
    request = _request(payload)
    run(_provider(resource).generate(request, payload))
    assert SENTINEL_BYTES not in repr(request).encode()
    assert SENTINEL_BYTES not in repr(resource.calls[0]).encode()


# --- successful response ----------------------------------------------


def test_parses_structured_output_and_reports_provider():
    payload_json = {"readable": True}
    resource = FakeResponsesResource(
        result=FakeResponse(output_text=json.dumps(payload_json), usage=FakeUsage(321))
    )
    result = _generate(resource)
    assert result.provider == "OPENAI"
    assert result.output == payload_json
    assert result.token_usage == 321


def test_reports_the_model_the_provider_echoed():
    resource = FakeResponsesResource(result=FakeResponse(model="gpt-6.1-terra-2026-10-01"))
    assert _generate(resource).model == "gpt-6.1-terra-2026-10-01"


def test_absent_usage_is_reported_as_unknown_not_zero():
    resource = FakeResponsesResource(result=FakeResponse(usage=None))
    assert _generate(resource).token_usage is None


# --- refusal / incomplete / empty / malformed -------------------------


def test_refusal_is_a_definitive_failure_without_leaking_its_text():
    resource = FakeResponsesResource(result=make_refusal_response(SECRET))
    with pytest.raises(ChartVisionProviderError) as exc_info:
        _generate(resource)
    assert exc_info.value.retryable is False
    assert "refused" in str(exc_info.value)
    assert SECRET not in str(exc_info.value)
    assert SECRET not in repr(exc_info.value)


def test_truncated_response_is_classified_not_parsed():
    from .openai_fakes import FakeIncompleteDetails

    resource = FakeResponsesResource(
        result=FakeResponse(
            status="incomplete",
            output_text='{"readable": tr',
            incomplete_details=FakeIncompleteDetails("max_output_tokens"),
        )
    )
    with pytest.raises(ChartVisionProviderError) as exc_info:
        _generate(resource)
    assert "max_output_tokens" in str(exc_info.value)
    assert exc_info.value.retryable is False


def test_unknown_incomplete_reason_is_not_interpolated():
    from .openai_fakes import FakeIncompleteDetails

    resource = FakeResponsesResource(
        result=FakeResponse(status="incomplete", incomplete_details=FakeIncompleteDetails(SECRET))
    )
    with pytest.raises(ChartVisionProviderError) as exc_info:
        _generate(resource)
    assert SECRET not in str(exc_info.value)


def test_empty_output_is_rejected():
    resource = FakeResponsesResource(result=FakeResponse(output_text=""))
    with pytest.raises(ChartVisionProviderError, match="no output"):
        _generate(resource)


def test_malformed_json_is_rejected_without_echoing_it():
    resource = FakeResponsesResource(result=FakeResponse(output_text=SECRET))
    with pytest.raises(ChartVisionProviderError) as exc_info:
        _generate(resource)
    assert "malformed" in str(exc_info.value)
    assert SECRET not in str(exc_info.value)


# --- error mapping ----------------------------------------------------


@pytest.mark.parametrize(
    ("status", "retryable", "reason"),
    [
        (400, False, AiProviderFailureReason.PROVIDER_ERROR),
        (401, False, AiProviderFailureReason.AUTH_CONFIG),
        (403, False, AiProviderFailureReason.AUTH_CONFIG),
        (404, False, AiProviderFailureReason.PROVIDER_ERROR),
        (408, True, AiProviderFailureReason.TIMEOUT),
        (409, False, AiProviderFailureReason.PROVIDER_ERROR),
        (413, False, AiProviderFailureReason.PROVIDER_ERROR),
        (422, False, AiProviderFailureReason.PROVIDER_ERROR),
        (429, True, AiProviderFailureReason.RATE_LIMITED),
        (500, True, AiProviderFailureReason.TRANSIENT),
        (503, True, AiProviderFailureReason.TRANSIENT),
    ],
)
def test_http_status_mapping(status, retryable, reason):
    resource = FakeResponsesResource(exc_factory=lambda: make_status_error(status))
    with pytest.raises(ChartVisionProviderError) as exc_info:
        _generate(resource)
    assert exc_info.value.retryable is retryable
    assert exc_info.value.reason is reason


def test_oversized_payload_is_reported_distinctly():
    """An image within the absolute per-image patch cap is resized down
    rather than rejected, so reaching this branch means the screenshot
    exceeded the hard cap outright — a reachable production outcome that
    must not be reported as a generic client error."""
    resource = FakeResponsesResource(exc_factory=lambda: make_status_error(413))
    with pytest.raises(ChartVisionProviderError, match="payload too large"):
        _generate(resource)


@pytest.mark.parametrize("status", [400, 401, 413, 429, 500])
def test_raw_provider_body_never_leaks(status):
    resource = FakeResponsesResource(exc_factory=lambda: make_status_error(status, body=SECRET))
    with pytest.raises(ChartVisionProviderError) as exc_info:
        _generate(resource)
    assert SECRET not in str(exc_info.value)
    assert SECRET not in repr(exc_info.value)


def test_screenshot_bytes_never_leak_through_an_error():
    resource = FakeResponsesResource(exc_factory=lambda: make_status_error(400))
    with pytest.raises(ChartVisionProviderError) as exc_info:
        _generate(resource)
    assert SENTINEL_BYTES not in repr(exc_info.value).encode()
    assert base64.b64encode(SENTINEL_BYTES).decode() not in repr(exc_info.value)


def test_client_timeout_maps_to_timeout():
    resource = FakeResponsesResource(exc_factory=make_timeout_error)
    with pytest.raises(ChartVisionProviderError) as exc_info:
        _generate(resource)
    assert exc_info.value.reason is AiProviderFailureReason.TIMEOUT


def test_connection_error_maps_to_transient():
    resource = FakeResponsesResource(exc_factory=make_connection_error)
    with pytest.raises(ChartVisionProviderError) as exc_info:
        _generate(resource)
    assert exc_info.value.reason is AiProviderFailureReason.TRANSIENT


def test_timeout_error_is_not_absorbed_by_the_connection_branch():
    resource = FakeResponsesResource(exc_factory=make_timeout_error)
    with pytest.raises(ChartVisionProviderError) as exc_info:
        _generate(resource)
    assert exc_info.value.reason is not AiProviderFailureReason.TRANSIENT


def test_attempt_deadline_is_enforced():
    resource = FakeResponsesResource(result=FakeResponse(), delay=0.2)
    with pytest.raises(ChartVisionProviderError) as exc_info:
        _generate(resource, attempt_timeout_seconds=0.01)
    assert exc_info.value.reason is AiProviderFailureReason.TIMEOUT


# --- retry ownership --------------------------------------------------


def test_single_model_sequence_makes_exactly_one_attempt_on_a_retryable_error():
    resource = FakeResponsesResource(exc_factory=lambda: make_status_error(500))
    with pytest.raises(ChartVisionProviderError):
        _generate(resource)
    assert len(resource.calls) == 1


def test_a_two_model_sequence_still_works_if_a_fallback_is_enabled_later():
    resource = FakeResponsesResource(
        exc_sequence=[make_status_error(500), None], result=FakeResponse(model="second")
    )
    result = _generate(resource, models=("gpt-6.1-terra", "gpt-6-astra"), backoff_seconds=0.0)
    assert [call["model"] for call in resource.calls] == ["gpt-6.1-terra", "gpt-6-astra"]
    assert result.model == "second"


def test_a_non_retryable_error_never_advances_the_sequence():
    resource = FakeResponsesResource(exc_factory=lambda: make_status_error(401))
    with pytest.raises(ChartVisionProviderError):
        _generate(resource, models=("gpt-6.1-terra", "gpt-6-astra"))
    assert len(resource.calls) == 1


def test_rejects_an_unbounded_model_sequence():
    with pytest.raises(ValueError):
        _provider(_ok(), models=("a", "b", "c"))


@pytest.mark.parametrize(("timeout", "backoff"), [(0.0, 0.0), (-1.0, 0.0), (1.0, -1.0)])
def test_rejects_invalid_deadlines(timeout, backoff):
    with pytest.raises(ValueError):
        _provider(_ok(), attempt_timeout_seconds=timeout, backoff_seconds=backoff)


# --- lifecycle / construction -----------------------------------------


def test_aclose_closes_the_client():
    client = FakeOpenAiClient(_ok())
    run(OpenAiChartVisionProvider(client).aclose())
    assert client.close_calls == 1


def test_builder_returns_none_without_a_key():
    assert build_openai_chart_vision_provider(OpenAiChartSettings(openai_api_key=None)) is None


def test_builder_constructs_a_provider_with_a_key():
    provider = build_openai_chart_vision_provider(
        OpenAiChartSettings(openai_api_key="sk-test-not-real")
    )
    assert isinstance(provider, OpenAiChartVisionProvider)


def test_api_key_is_not_exposed_by_settings_repr():
    settings = OpenAiChartSettings(openai_api_key=SECRET)
    assert SECRET not in repr(settings)
    assert SECRET not in str(settings)
    assert settings.openai_api_key is not None
    assert settings.openai_api_key.get_secret_value() == SECRET


# --- concurrency ------------------------------------------------------


def test_concurrent_calls_do_not_cross_contaminate_image_bytes():
    def per_call(kwargs):
        encoded = kwargs["input"][0]["content"][1]["image_url"].split(",", 1)[1]
        digest = hashlib.sha256(base64.b64decode(encoded)).hexdigest()
        return FakeResponse(output_text=json.dumps({"readable": True, "digest": digest}))

    resource = FakeResponsesResource(result_factory=per_call)
    provider = _provider(resource)
    first_payload = _payload(b"first-screenshot-bytes")
    second_payload = _payload(b"second-screenshot-bytes")

    async def scenario():
        return await asyncio.gather(
            provider.generate(_request(first_payload), first_payload),
            provider.generate(_request(second_payload), second_payload),
        )

    first, second = run(scenario())
    assert first.output["digest"] == hashlib.sha256(b"first-screenshot-bytes").hexdigest()
    assert second.output["digest"] == hashlib.sha256(b"second-screenshot-bytes").hexdigest()


# --- untrusted `response.status` --------------------------------------


def test_an_unrecognized_status_is_not_interpolated():
    """The SDK types `status` as a `Literal` but does not enforce it, so
    the value is provider-controlled text until it is allow-listed."""
    resource = FakeResponsesResource(result=FakeResponse(status=SECRET))
    with pytest.raises(ChartVisionProviderError) as exc_info:
        _generate(resource)
    assert SECRET not in str(exc_info.value)
    assert SECRET not in repr(exc_info.value)
    assert "status=unrecognized" in str(exc_info.value)


@pytest.mark.parametrize(
    "status",
    [
        "status=completed\nAuthorization: leaked",
        '{"injected": "json"}',
        "../../etc/passwd",
        "",
        "COMPLETED",
    ],
)
def test_hostile_status_values_are_replaced(status):
    resource = FakeResponsesResource(result=FakeResponse(status=status))
    with pytest.raises(ChartVisionProviderError) as exc_info:
        _generate(resource)
    message = str(exc_info.value)
    assert message == "openai chart vision response did not complete (status=unrecognized)"


@pytest.mark.parametrize("status", ["failed", "in_progress", "cancelled", "queued", "incomplete"])
def test_documented_statuses_are_still_reported_verbatim(status):
    resource = FakeResponsesResource(result=FakeResponse(status=status))
    with pytest.raises(ChartVisionProviderError) as exc_info:
        _generate(resource)
    assert f"status={status}" in str(exc_info.value)


def test_an_unrecognized_status_still_reports_a_known_incomplete_reason():
    from .openai_fakes import FakeIncompleteDetails

    resource = FakeResponsesResource(
        result=FakeResponse(
            status=SECRET, incomplete_details=FakeIncompleteDetails("max_output_tokens")
        )
    )
    with pytest.raises(ChartVisionProviderError) as exc_info:
        _generate(resource)
    assert SECRET not in str(exc_info.value)
    assert "status=unrecognized, reason=max_output_tokens" in str(exc_info.value)


def test_a_non_string_status_is_replaced():
    resource = FakeResponsesResource(result=FakeResponse(status=object()))
    with pytest.raises(ChartVisionProviderError) as exc_info:
        _generate(resource)
    assert "status=unrecognized" in str(exc_info.value)


def test_a_screenshot_is_never_read_from_an_unrecognized_status_response():
    resource = FakeResponsesResource(
        result=FakeResponse(status=SECRET, output_text='{"readable": true}')
    )
    with pytest.raises(ChartVisionProviderError):
        _generate(resource)


@pytest.mark.parametrize("value", [["completed"], {"status": "completed"}, {"completed"}])
def test_an_unhashable_status_does_not_crash_the_adapter(value):
    """A set membership test on an unhashable value raises TypeError,
    which would escape the adapter uncaught instead of becoming a
    classified, sanitized provider error."""
    resource = FakeResponsesResource(result=FakeResponse(status=value))
    with pytest.raises(ChartVisionProviderError) as exc_info:
        _generate(resource)
    assert (
        str(exc_info.value)
        == "openai chart vision response did not complete (status=unrecognized)"
    )


@pytest.mark.parametrize("value", [["max_output_tokens"], {"reason": "max_output_tokens"}])
def test_an_unhashable_incomplete_reason_does_not_crash_the_adapter(value):
    from .openai_fakes import FakeIncompleteDetails

    resource = FakeResponsesResource(
        result=FakeResponse(status="incomplete", incomplete_details=FakeIncompleteDetails(value))
    )
    with pytest.raises(ChartVisionProviderError) as exc_info:
        _generate(resource)
    assert (
        str(exc_info.value) == "openai chart vision response did not complete (status=incomplete)"
    )


def test_an_unhashable_status_and_reason_together_are_both_sanitized():
    from .openai_fakes import FakeIncompleteDetails

    resource = FakeResponsesResource(
        result=FakeResponse(
            status={"a": SECRET}, incomplete_details=FakeIncompleteDetails([SECRET])
        )
    )
    with pytest.raises(ChartVisionProviderError) as exc_info:
        _generate(resource)
    assert SECRET not in str(exc_info.value)
    assert SECRET not in repr(exc_info.value)
    assert "status=unrecognized" in str(exc_info.value)
