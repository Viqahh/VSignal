"""GeminiExplanationProvider: request shape, structured output, error
mapping, sanitization, retry-ownership, lifecycle, and concurrency. Fully
offline — no google-genai network call, no real API key."""

from __future__ import annotations

import asyncio

import pytest

from app.ai_failures import AiProviderFailureReason
from app.explanations.facts import build_fact_catalog
from app.explanations.gemini import GeminiExplanationProvider
from app.explanations.gemini_config import (
    GEMINI_FALLBACK_MODEL,
    GEMINI_MAX_OUTPUT_TOKENS,
    GEMINI_MODEL,
    GEMINI_THINKING_LEVEL,
)
from app.explanations.models import ProviderExplanationOutput
from app.explanations.prompt import build_provider_request
from app.explanations.provider import ProviderError

from .conftest import make_context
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


def _request():
    context = make_context()
    return build_provider_request(build_fact_catalog(context))


def test_correct_model_id_passed():
    resource = FakeInteractionsResource(result=FakeInteraction())
    provider = GeminiExplanationProvider(FakeGeminiClient(resource))
    run(provider.generate(_request()))
    assert len(resource.calls) == 1
    assert resource.calls[0]["model"] == GEMINI_MODEL == "gemini-3.5-flash-lite"


def test_store_is_always_false():
    resource = FakeInteractionsResource(result=FakeInteraction())
    provider = GeminiExplanationProvider(FakeGeminiClient(resource))
    run(provider.generate(_request()))
    assert resource.calls[0]["store"] is False


def test_thinking_level_is_low():
    resource = FakeInteractionsResource(result=FakeInteraction())
    provider = GeminiExplanationProvider(FakeGeminiClient(resource))
    run(provider.generate(_request()))
    sent = resource.calls[0]["generation_config"]["thinking_level"]
    assert sent == GEMINI_THINKING_LEVEL == "low"


def test_max_output_tokens_exact():
    resource = FakeInteractionsResource(result=FakeInteraction())
    provider = GeminiExplanationProvider(FakeGeminiClient(resource))
    run(provider.generate(_request()))
    sent = resource.calls[0]["generation_config"]["max_output_tokens"]
    assert sent == GEMINI_MAX_OUTPUT_TOKENS == 4096


def test_no_tools_no_background_no_previous_interaction_id():
    resource = FakeInteractionsResource(result=FakeInteraction())
    provider = GeminiExplanationProvider(FakeGeminiClient(resource))
    run(provider.generate(_request()))
    kwargs = resource.calls[0]
    assert "tools" not in kwargs
    assert "background" not in kwargs
    assert "previous_interaction_id" not in kwargs
    assert kwargs["stream"] is False


def test_structured_response_schema_passed_to_gemini():
    resource = FakeInteractionsResource(result=FakeInteraction())
    provider = GeminiExplanationProvider(FakeGeminiClient(resource))
    run(provider.generate(_request()))
    response_format = resource.calls[0]["response_format"]
    assert response_format["type"] == "text"
    assert response_format["mime_type"] == "application/json"
    assert response_format["schema"] == ProviderExplanationOutput.model_json_schema()


def test_deterministic_serialized_request_sent_as_input():
    resource = FakeInteractionsResource(result=FakeInteraction())
    provider = GeminiExplanationProvider(FakeGeminiClient(resource))
    request = _request()
    run(provider.generate(request))
    run(provider.generate(request))
    assert resource.calls[0]["input"] == resource.calls[1]["input"]


def test_valid_json_yields_provider_response():
    resource = FakeInteractionsResource(
        result=FakeInteraction(output_text='{"a": 1}', model="gemini-3.8-flash")
    )
    provider = GeminiExplanationProvider(FakeGeminiClient(resource))
    response = run(provider.generate(_request()))
    assert response.provider == "GEMINI"
    assert response.model == "gemini-3.8-flash"
    assert response.output == {"a": 1}


def test_token_usage_mapped_when_available():
    resource = FakeInteractionsResource(result=FakeInteraction(usage=FakeUsage(total_tokens=42)))
    provider = GeminiExplanationProvider(FakeGeminiClient(resource))
    response = run(provider.generate(_request()))
    assert response.token_usage == 42


def test_token_usage_none_when_unavailable():
    resource = FakeInteractionsResource(result=FakeInteraction(usage=None))
    provider = GeminiExplanationProvider(FakeGeminiClient(resource))
    response = run(provider.generate(_request()))
    assert response.token_usage is None


@pytest.mark.parametrize("status", [400, 401, 403, 404, 409, 422])
def test_non_retryable_status_codes(status):
    resource = FakeInteractionsResource(exc_factory=lambda s=status: make_status_error(s))
    provider = GeminiExplanationProvider(FakeGeminiClient(resource))
    with pytest.raises(ProviderError) as excinfo:
        run(provider.generate(_request()))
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
    provider = GeminiExplanationProvider(FakeGeminiClient(resource))
    with pytest.raises(ProviderError) as excinfo:
        run(provider.generate(_request()))
    assert excinfo.value.reason is reason


@pytest.mark.parametrize("status", [408, 429, 500, 502, 503, 504])
def test_retryable_status_codes(status):
    resource = FakeInteractionsResource(exc_factory=lambda s=status: make_status_error(s))
    provider = GeminiExplanationProvider(FakeGeminiClient(resource))
    with pytest.raises(ProviderError) as excinfo:
        run(provider.generate(_request()))
    assert excinfo.value.retryable is True


def test_transport_timeout_is_retryable():
    resource = FakeInteractionsResource(exc_factory=make_timeout_error)
    provider = GeminiExplanationProvider(FakeGeminiClient(resource))
    with pytest.raises(ProviderError) as excinfo:
        run(provider.generate(_request()))
    assert excinfo.value.retryable is True


def test_connection_error_is_retryable():
    resource = FakeInteractionsResource(exc_factory=make_connection_error)
    provider = GeminiExplanationProvider(FakeGeminiClient(resource))
    with pytest.raises(ProviderError) as excinfo:
        run(provider.generate(_request()))
    assert excinfo.value.retryable is True


def test_sanitized_error_contains_no_secret_or_raw_body():
    secret = "sk-super-secret-12345"
    resource = FakeInteractionsResource(
        exc_factory=lambda: make_status_error(429, body=f"leaked {secret} in body")
    )
    provider = GeminiExplanationProvider(FakeGeminiClient(resource))
    with pytest.raises(ProviderError) as excinfo:
        run(provider.generate(_request()))
    message = str(excinfo.value)
    assert secret not in message
    assert "leaked" not in message
    assert message == "gemini rate limited (429)"


def test_retryable_failure_uses_only_primary_then_fallback():
    resource = FakeInteractionsResource(exc_factory=lambda: make_status_error(429))
    provider = GeminiExplanationProvider(FakeGeminiClient(resource))
    with pytest.raises(ProviderError):
        run(provider.generate(_request()))
    assert [call["model"] for call in resource.calls] == [
        GEMINI_MODEL,
        GEMINI_FALLBACK_MODEL,
    ]


@pytest.mark.parametrize("status", [429, 500])
def test_transient_primary_failure_falls_back_once_and_reports_actual_model(status):
    def result_factory(kwargs):
        if kwargs["model"] == GEMINI_MODEL:
            raise make_status_error(status)
        return FakeInteraction(output_text='{"a": 1}', model=GEMINI_FALLBACK_MODEL)

    resource = FakeInteractionsResource(result_factory=result_factory)
    provider = GeminiExplanationProvider(FakeGeminiClient(resource))
    response = run(provider.generate(_request()))

    assert response.model == GEMINI_FALLBACK_MODEL
    assert [call["model"] for call in resource.calls] == [
        GEMINI_MODEL,
        GEMINI_FALLBACK_MODEL,
    ]


@pytest.mark.parametrize("exc_factory", [make_timeout_error, make_connection_error])
def test_timeout_or_connection_failure_falls_back_once(exc_factory):
    def result_factory(kwargs):
        if kwargs["model"] == GEMINI_MODEL:
            raise exc_factory()
        return FakeInteraction(output_text='{"a": 1}', model=GEMINI_FALLBACK_MODEL)

    resource = FakeInteractionsResource(result_factory=result_factory)
    response = run(GeminiExplanationProvider(FakeGeminiClient(resource)).generate(_request()))
    assert response.model == GEMINI_FALLBACK_MODEL
    assert len(resource.calls) == 2


def test_invalid_structured_output_does_not_trigger_model_fallback():
    resource = FakeInteractionsResource(result=FakeInteraction(output_text="not-json"))
    provider = GeminiExplanationProvider(FakeGeminiClient(resource))
    with pytest.raises(ProviderError):
        run(provider.generate(_request()))
    assert len(resource.calls) == 1


def test_missing_output_text_is_non_retryable_error():
    resource = FakeInteractionsResource(result=FakeInteraction(output_text=None))
    provider = GeminiExplanationProvider(FakeGeminiClient(resource))
    with pytest.raises(ProviderError) as excinfo:
        run(provider.generate(_request()))
    assert excinfo.value.retryable is False


def test_malformed_json_is_non_retryable_error():
    resource = FakeInteractionsResource(result=FakeInteraction(output_text="not valid json"))
    provider = GeminiExplanationProvider(FakeGeminiClient(resource))
    with pytest.raises(ProviderError) as excinfo:
        run(provider.generate(_request()))
    assert "malformed" in str(excinfo.value)
    assert excinfo.value.retryable is False


@pytest.mark.parametrize("status", ["incomplete", "failed", "cancelled", "budget_exceeded"])
def test_incomplete_or_failed_interaction_is_non_retryable_error(status):
    resource = FakeInteractionsResource(result=FakeInteraction(status=status))
    provider = GeminiExplanationProvider(FakeGeminiClient(resource))
    with pytest.raises(ProviderError) as excinfo:
        run(provider.generate(_request()))
    assert excinfo.value.retryable is False


def test_client_reused_across_requests():
    resource = FakeInteractionsResource(result=FakeInteraction())
    client = FakeGeminiClient(resource)
    provider = GeminiExplanationProvider(client)
    run(provider.generate(_request()))
    run(provider.generate(_request()))
    assert len(resource.calls) == 2
    assert provider._client is client


def test_aclose_closes_underlying_client():
    resource = FakeInteractionsResource(result=FakeInteraction())
    client = FakeGeminiClient(resource)
    provider = GeminiExplanationProvider(client)
    run(provider.aclose())
    assert client.aclose_called is True
    assert client.aclose_calls == 1


def test_fallback_uses_injected_bounded_backoff_and_resource_closes_once():
    delays: list[float] = []

    async def sleeper(delay: float) -> None:
        delays.append(delay)

    def result_factory(kwargs):
        if kwargs["model"] == GEMINI_MODEL:
            raise make_status_error(429)
        return FakeInteraction(output_text='{"ok": true}', model=GEMINI_FALLBACK_MODEL)

    client = FakeGeminiClient(FakeInteractionsResource(result_factory=result_factory))
    provider = GeminiExplanationProvider(
        client,
        backoff_seconds=1.0,
        sleeper=sleeper,
    )
    run(provider.generate(_request()))
    run(provider.aclose())
    assert delays == [1.0]
    assert client.aclose_calls == 1


def test_concurrent_generate_calls_do_not_cross_contaminate():
    def result_factory(kwargs):
        # Echo back a marker derived from this call's own input length.
        marker = len(kwargs["input"])
        return FakeInteraction(output_text=f'{{"marker": {marker}}}')

    resource = FakeInteractionsResource(result_factory=result_factory, delay=0.01)
    provider = GeminiExplanationProvider(FakeGeminiClient(resource))

    async def one_call():
        return await provider.generate(_request())

    async def main():
        return await asyncio.gather(*(one_call() for _ in range(5)))

    results = run(main())
    markers = [r.output["marker"] for r in results]
    # Every concurrent call used the same deterministic request -> same
    # input length -> same marker; none overwrote another's output.
    assert markers == [markers[0]] * 5
    assert len(resource.calls) == 5


def test_concurrent_fallbacks_keep_model_choice_request_local():
    def result_factory(kwargs):
        if kwargs["model"] == GEMINI_MODEL:
            raise make_status_error(429)
        return FakeInteraction(output_text='{"ok": true}', model=GEMINI_FALLBACK_MODEL)

    resource = FakeInteractionsResource(result_factory=result_factory)
    provider = GeminiExplanationProvider(FakeGeminiClient(resource))

    async def main():
        return await asyncio.gather(*(provider.generate(_request()) for _ in range(4)))

    results = run(main())
    assert [result.model for result in results] == [GEMINI_FALLBACK_MODEL] * 4
    assert [call["model"] for call in resource.calls].count(GEMINI_MODEL) == 4
    assert [call["model"] for call in resource.calls].count(GEMINI_FALLBACK_MODEL) == 4
