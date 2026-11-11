"""OpenAiExplanationProvider: request shape, strict structured output,
error mapping, sanitization, retry-ownership, lifecycle, and concurrency.
Fully offline — no OpenAI network call, no real API key.
"""

from __future__ import annotations

import asyncio
import json

import pytest

from app.ai_failures import AiProviderFailureReason
from app.ai_schema import build_strict_openai_schema
from app.explanations.facts import build_fact_catalog
from app.explanations.gemini_prompt import (
    GEMINI_PROMPT_VERSION,
    GEMINI_SYSTEM_INSTRUCTION,
    build_gemini_input,
)
from app.explanations.models import ProviderExplanationOutput
from app.explanations.openai_config import (
    OPENAI_CITATION_INSTRUCTION,
    OPENAI_INSTRUCTION_VERSION,
    OPENAI_MAX_OUTPUT_TOKENS,
    OPENAI_MODEL,
    OPENAI_MODEL_SEQUENCE,
    OPENAI_PROVIDER_VERSION,
    OPENAI_REASONING_EFFORT,
    OPENAI_RESPONSE_SCHEMA_NAME,
    OPENAI_STORE_RESPONSE,
    OpenAiSettings,
)
from app.explanations.openai_provider import (
    OPENAI_SYSTEM_INSTRUCTION,
    OpenAiExplanationProvider,
    build_openai_provider,
)
from app.explanations.prompt import build_provider_request
from app.explanations.provider import ExplanationProvider, ProviderError

from .conftest import make_context
from .openai_fakes import (
    FakeContentPart,
    FakeIncompleteDetails,
    FakeOpenAiClient,
    FakeOutputMessage,
    FakeResponse,
    FakeResponsesResource,
    FakeUsage,
    make_connection_error,
    make_refusal_response,
    make_status_error,
    make_timeout_error,
)

SECRET = "sentinel-secret-must-not-leak"


def run(coro):
    return asyncio.run(coro)


def _request():
    return build_provider_request(build_fact_catalog(make_context()))


def _provider(resource: FakeResponsesResource, **kwargs) -> OpenAiExplanationProvider:
    return OpenAiExplanationProvider(FakeOpenAiClient(resource), **kwargs)


def _ok() -> FakeResponsesResource:
    return FakeResponsesResource(result=FakeResponse())


# --- request shape / config -------------------------------------------


def test_satisfies_the_provider_protocol():
    assert isinstance(_provider(_ok()), ExplanationProvider)


def test_configured_model_is_luna():
    resource = _ok()
    run(_provider(resource).generate(_request()))
    assert len(resource.calls) == 1
    assert resource.calls[0]["model"] == OPENAI_MODEL == "gpt-6-luna"


def test_fallback_cascade_is_off_initially():
    """One model in the sequence means exactly one attempt — the initial
    rollout deliberately has no provider-side fallback."""
    assert OPENAI_MODEL_SEQUENCE == (OPENAI_MODEL,)


def test_store_is_always_false():
    resource = _ok()
    run(_provider(resource).generate(_request()))
    assert resource.calls[0]["store"] is False is OPENAI_STORE_RESPONSE


def test_streaming_is_never_enabled():
    resource = _ok()
    run(_provider(resource).generate(_request()))
    assert resource.calls[0]["stream"] is False


def test_no_tools_are_ever_enabled():
    resource = _ok()
    run(_provider(resource).generate(_request()))
    assert "tools" not in resource.calls[0]
    assert "tool_choice" not in resource.calls[0]


def test_reasoning_effort_is_none():
    resource = _ok()
    run(_provider(resource).generate(_request()))
    assert resource.calls[0]["reasoning"] == {"effort": OPENAI_REASONING_EFFORT}
    assert OPENAI_REASONING_EFFORT == "none"


def test_max_output_tokens_exact():
    resource = _ok()
    run(_provider(resource).generate(_request()))
    assert resource.calls[0]["max_output_tokens"] == OPENAI_MAX_OUTPUT_TOKENS == 4096


def test_instructions_open_with_the_shared_system_instruction_unmodified():
    """The shared, provider-neutral prompt is never re-authored for
    OpenAI: it is sent byte-identically, as the prefix. Only the
    OpenAI-only citation-placement block follows it."""
    resource = _ok()
    run(_provider(resource).generate(_request()))
    sent = resource.calls[0]["instructions"]
    assert sent.startswith(GEMINI_SYSTEM_INSTRUCTION)
    assert sent == OPENAI_SYSTEM_INSTRUCTION


def test_the_citation_block_is_the_only_openai_specific_addition():
    """Phase 3 Gate C (R5): every live OpenAI explanation repeated the
    fact ids inline in prose, and once used the brackets for free
    commentary. The correction is OpenAI-only, because Gemini is
    production and no Gemini baseline was run."""
    resource = _ok()
    run(_provider(resource).generate(_request()))
    sent = resource.calls[0]["instructions"]
    assert sent.removeprefix(GEMINI_SYSTEM_INSTRUCTION).strip() == (
        OPENAI_CITATION_INSTRUCTION.strip()
    )
    lowered = OPENAI_CITATION_INSTRUCTION.lower()
    assert "cite facts only in the fact_refs field" in lowered
    assert "bracketed list of fact identifiers" in lowered
    assert "never put commentary of any kind inside square brackets" in lowered


def test_the_citation_block_has_not_leaked_into_the_shared_instruction():
    """The citation correction is OpenAI-only. The shared instruction
    carries the language requirement, which both providers need, and
    must still carry no citation-placement text."""
    assert GEMINI_PROMPT_VERSION == "gemini-explanation-prompt-v0.2"
    lowered = GEMINI_SYSTEM_INSTRUCTION.lower()
    assert "citation placement" not in lowered
    assert "fact_refs field of an evidence item" not in lowered


def test_the_openai_instruction_version_moved_with_the_text():
    """Provider-specific identity stays truthful: the OpenAI surface no
    longer sends what v0.1 sent."""
    assert OPENAI_INSTRUCTION_VERSION == "openai-explanation-instruction-v0.2"
    assert OPENAI_PROVIDER_VERSION == "openai-responses-v0.2"


def test_fact_refs_remains_required_by_the_strict_schema():
    """The citation block is presentation only. Structured citations are
    still mandatory, so the correction cannot quietly remove them."""
    schema = build_strict_openai_schema(ProviderExplanationOutput.model_json_schema())
    item = schema["$defs"]["EvidenceItem"]
    assert "fact_refs" in item["required"]


def test_input_is_the_shared_canonical_serialization():
    resource = _ok()
    request = _request()
    run(_provider(resource).generate(request))
    assert resource.calls[0]["input"] == build_gemini_input(request)


def test_response_format_is_strict_json_schema():
    resource = _ok()
    run(_provider(resource).generate(_request()))
    fmt = resource.calls[0]["text"]["format"]
    assert fmt["type"] == "json_schema"
    assert fmt["strict"] is True
    assert fmt["name"] == OPENAI_RESPONSE_SCHEMA_NAME


def test_schema_sent_is_the_strict_adaptation_not_the_raw_model_schema():
    resource = _ok()
    run(_provider(resource).generate(_request()))
    sent = resource.calls[0]["text"]["format"]["schema"]
    raw = ProviderExplanationOutput.model_json_schema()
    assert sent == build_strict_openai_schema(raw)
    assert sent != raw
    assert sent["required"] == list(sent["properties"])


# --- successful response ----------------------------------------------


def test_parses_structured_output_and_reports_provider():
    payload = {"market_context": "a", "limitations": []}
    resource = FakeResponsesResource(
        result=FakeResponse(output_text=json.dumps(payload), usage=FakeUsage(123))
    )
    result = run(_provider(resource).generate(_request()))
    assert result.provider == "OPENAI"
    assert result.output == payload
    assert result.token_usage == 123


def test_reports_the_model_the_provider_echoed():
    resource = FakeResponsesResource(result=FakeResponse(model="gpt-6-luna-2026-10-01"))
    result = run(_provider(resource).generate(_request()))
    assert result.model == "gpt-6-luna-2026-10-01"


def test_falls_back_to_the_attempted_model_when_none_echoed():
    resource = FakeResponsesResource(result=FakeResponse(model=""))
    result = run(_provider(resource).generate(_request()))
    assert result.model == OPENAI_MODEL


def test_absent_usage_is_reported_as_unknown_not_zero():
    resource = FakeResponsesResource(result=FakeResponse(usage=None))
    assert run(_provider(resource).generate(_request())).token_usage is None


# --- refusal / incomplete / empty / malformed -------------------------


def test_refusal_is_a_definitive_failure():
    resource = FakeResponsesResource(result=make_refusal_response())
    with pytest.raises(ProviderError) as exc_info:
        run(_provider(resource).generate(_request()))
    assert exc_info.value.retryable is False


def test_refusal_text_is_never_surfaced():
    resource = FakeResponsesResource(result=make_refusal_response(SECRET))
    with pytest.raises(ProviderError) as exc_info:
        run(_provider(resource).generate(_request()))
    assert SECRET not in str(exc_info.value)
    assert SECRET not in repr(exc_info.value)


def test_refusal_detected_even_though_output_text_is_empty():
    """Without the structural check a refusal would be reported as
    'returned no output', hiding a content-policy outcome behind a
    generic emptiness error."""
    resource = FakeResponsesResource(result=make_refusal_response())
    with pytest.raises(ProviderError) as exc_info:
        run(_provider(resource).generate(_request()))
    assert "refused" in str(exc_info.value)


def test_truncated_response_is_classified_not_parsed():
    """`max_output_tokens` covers reasoning tokens too, so truncation is
    a real operational mode and must be reported as such rather than as
    a malformed-JSON error."""
    resource = FakeResponsesResource(
        result=FakeResponse(
            status="incomplete",
            output_text='{"market_context": "trunc',
            incomplete_details=FakeIncompleteDetails("max_output_tokens"),
        )
    )
    with pytest.raises(ProviderError) as exc_info:
        run(_provider(resource).generate(_request()))
    message = str(exc_info.value)
    assert "max_output_tokens" in message
    assert exc_info.value.retryable is False


def test_unknown_incomplete_reason_is_not_interpolated():
    resource = FakeResponsesResource(
        result=FakeResponse(
            status="incomplete", incomplete_details=FakeIncompleteDetails(SECRET)
        )
    )
    with pytest.raises(ProviderError) as exc_info:
        run(_provider(resource).generate(_request()))
    assert SECRET not in str(exc_info.value)


def test_failed_status_is_a_definitive_failure():
    resource = FakeResponsesResource(result=FakeResponse(status="failed"))
    with pytest.raises(ProviderError) as exc_info:
        run(_provider(resource).generate(_request()))
    assert exc_info.value.retryable is False
    assert "failed" in str(exc_info.value)


def test_empty_output_is_rejected():
    resource = FakeResponsesResource(result=FakeResponse(output_text=""))
    with pytest.raises(ProviderError, match="no output"):
        run(_provider(resource).generate(_request()))


def test_malformed_json_is_rejected():
    resource = FakeResponsesResource(result=FakeResponse(output_text="not json"))
    with pytest.raises(ProviderError, match="malformed"):
        run(_provider(resource).generate(_request()))


def test_malformed_payload_text_is_never_surfaced():
    resource = FakeResponsesResource(result=FakeResponse(output_text=SECRET))
    with pytest.raises(ProviderError) as exc_info:
        run(_provider(resource).generate(_request()))
    assert SECRET not in str(exc_info.value)
    assert SECRET not in repr(exc_info.value)


def test_a_non_message_output_item_is_not_mistaken_for_a_refusal():
    resource = FakeResponsesResource(
        result=FakeResponse(
            output_text='{"market_context": "a"}',
            output=[
                FakeOutputMessage(
                    [FakeContentPart(type="output_text", text="a")], type="reasoning"
                )
            ],
        )
    )
    assert run(_provider(resource).generate(_request())).output == {"market_context": "a"}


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
        (422, False, AiProviderFailureReason.PROVIDER_ERROR),
        (429, True, AiProviderFailureReason.RATE_LIMITED),
        (500, True, AiProviderFailureReason.TRANSIENT),
        (503, True, AiProviderFailureReason.TRANSIENT),
    ],
)
def test_http_status_mapping(status, retryable, reason):
    resource = FakeResponsesResource(exc_factory=lambda: make_status_error(status))
    with pytest.raises(ProviderError) as exc_info:
        run(_provider(resource).generate(_request()))
    assert exc_info.value.retryable is retryable
    assert exc_info.value.reason is reason


@pytest.mark.parametrize("status", [400, 401, 403, 429, 500])
def test_raw_provider_body_never_leaks(status):
    resource = FakeResponsesResource(exc_factory=lambda: make_status_error(status, body=SECRET))
    with pytest.raises(ProviderError) as exc_info:
        run(_provider(resource).generate(_request()))
    assert SECRET not in str(exc_info.value)
    assert SECRET not in repr(exc_info.value)


def test_client_timeout_maps_to_timeout():
    resource = FakeResponsesResource(exc_factory=make_timeout_error)
    with pytest.raises(ProviderError) as exc_info:
        run(_provider(resource).generate(_request()))
    assert exc_info.value.reason is AiProviderFailureReason.TIMEOUT
    assert exc_info.value.retryable is True


def test_connection_error_maps_to_transient():
    resource = FakeResponsesResource(exc_factory=make_connection_error)
    with pytest.raises(ProviderError) as exc_info:
        run(_provider(resource).generate(_request()))
    assert exc_info.value.reason is AiProviderFailureReason.TRANSIENT


def test_timeout_error_is_not_absorbed_by_the_connection_branch():
    """`APITimeoutError` subclasses `APIConnectionError`, so the handler
    order decides whether a timeout is reported as TIMEOUT or as a
    generic transient failure."""
    resource = FakeResponsesResource(exc_factory=make_timeout_error)
    with pytest.raises(ProviderError) as exc_info:
        run(_provider(resource).generate(_request()))
    assert exc_info.value.reason is not AiProviderFailureReason.TRANSIENT


def test_attempt_deadline_is_enforced():
    resource = FakeResponsesResource(result=FakeResponse(), delay=0.2)
    provider = _provider(resource, attempt_timeout_seconds=0.01)
    with pytest.raises(ProviderError) as exc_info:
        run(provider.generate(_request()))
    assert exc_info.value.reason is AiProviderFailureReason.TIMEOUT


# --- retry ownership --------------------------------------------------


def test_single_model_sequence_makes_exactly_one_attempt_on_a_retryable_error():
    resource = FakeResponsesResource(exc_factory=lambda: make_status_error(500))
    with pytest.raises(ProviderError):
        run(_provider(resource).generate(_request()))
    assert len(resource.calls) == 1


def test_a_two_model_sequence_still_works_if_a_fallback_is_enabled_later():
    resource = FakeResponsesResource(
        exc_sequence=[make_status_error(500), None], result=FakeResponse(model="second")
    )
    provider = _provider(
        resource, models=("gpt-6-luna", "gpt-6.1-terra"), backoff_seconds=0.0
    )
    result = run(provider.generate(_request()))
    assert [call["model"] for call in resource.calls] == ["gpt-6-luna", "gpt-6.1-terra"]
    assert result.model == "second"


def test_a_non_retryable_error_never_advances_the_sequence():
    resource = FakeResponsesResource(exc_factory=lambda: make_status_error(401))
    provider = _provider(resource, models=("gpt-6-luna", "gpt-6.1-terra"))
    with pytest.raises(ProviderError):
        run(provider.generate(_request()))
    assert len(resource.calls) == 1


def test_rejects_an_unbounded_model_sequence():
    with pytest.raises(ValueError):
        _provider(_ok(), models=("a", "b", "c"))


def test_rejects_an_empty_model_sequence():
    with pytest.raises(ValueError):
        _provider(_ok(), models=())


@pytest.mark.parametrize(("timeout", "backoff"), [(0.0, 0.0), (-1.0, 0.0), (1.0, -1.0)])
def test_rejects_invalid_deadlines(timeout, backoff):
    with pytest.raises(ValueError):
        _provider(_ok(), attempt_timeout_seconds=timeout, backoff_seconds=backoff)


# --- lifecycle / construction -----------------------------------------


def test_aclose_closes_the_client():
    client = FakeOpenAiClient(_ok())
    provider = OpenAiExplanationProvider(client)
    run(provider.aclose())
    assert client.close_calls == 1


def test_builder_returns_none_without_a_key():
    assert build_openai_provider(OpenAiSettings(openai_api_key=None)) is None


def test_builder_constructs_a_provider_with_a_key():
    provider = build_openai_provider(OpenAiSettings(openai_api_key="sk-test-not-real"))
    assert isinstance(provider, OpenAiExplanationProvider)


def test_api_key_is_not_exposed_by_settings_repr():
    settings = OpenAiSettings(openai_api_key=SECRET)
    assert SECRET not in repr(settings)
    assert SECRET not in str(settings)
    assert settings.openai_api_key is not None
    assert settings.openai_api_key.get_secret_value() == SECRET


# --- concurrency ------------------------------------------------------


def test_concurrent_calls_do_not_cross_contaminate():
    def per_call(kwargs):
        return FakeResponse(output_text=json.dumps({"market_context": kwargs["model"]}))

    resource = FakeResponsesResource(result_factory=per_call)
    provider = _provider(resource)

    async def scenario():
        first, second = await asyncio.gather(
            provider.generate(_request()), provider.generate(_request())
        )
        return first, second

    first, second = run(scenario())
    assert first.output == second.output == {"market_context": OPENAI_MODEL}
    assert len(resource.calls) == 2


# --- untrusted `response.status` --------------------------------------


def test_an_unrecognized_status_is_not_interpolated():
    """The SDK types `status` as a `Literal` but does not enforce it, so
    the value is provider-controlled text until it is allow-listed."""
    resource = FakeResponsesResource(result=FakeResponse(status=SECRET))
    with pytest.raises(ProviderError) as exc_info:
        run(_provider(resource).generate(_request()))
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
    with pytest.raises(ProviderError) as exc_info:
        run(_provider(resource).generate(_request()))
    message = str(exc_info.value)
    assert message == "openai response did not complete (status=unrecognized)"


@pytest.mark.parametrize("status", ["failed", "in_progress", "cancelled", "queued", "incomplete"])
def test_documented_statuses_are_still_reported_verbatim(status):
    """Sanitization must not blind the operator to a real status."""
    resource = FakeResponsesResource(result=FakeResponse(status=status))
    with pytest.raises(ProviderError) as exc_info:
        run(_provider(resource).generate(_request()))
    assert f"status={status}" in str(exc_info.value)


def test_an_unrecognized_status_still_reports_a_known_incomplete_reason():
    resource = FakeResponsesResource(
        result=FakeResponse(
            status=SECRET, incomplete_details=FakeIncompleteDetails("max_output_tokens")
        )
    )
    with pytest.raises(ProviderError) as exc_info:
        run(_provider(resource).generate(_request()))
    assert SECRET not in str(exc_info.value)
    assert "status=unrecognized, reason=max_output_tokens" in str(exc_info.value)


def test_a_non_string_status_is_replaced():
    resource = FakeResponsesResource(result=FakeResponse(status=object()))
    with pytest.raises(ProviderError) as exc_info:
        run(_provider(resource).generate(_request()))
    assert "status=unrecognized" in str(exc_info.value)


@pytest.mark.parametrize("value", [["completed"], {"status": "completed"}, {"completed"}])
def test_an_unhashable_status_does_not_crash_the_adapter(value):
    """A set membership test on an unhashable value raises TypeError,
    which would escape the adapter uncaught instead of becoming a
    classified, sanitized provider error."""
    resource = FakeResponsesResource(result=FakeResponse(status=value))
    with pytest.raises(ProviderError) as exc_info:
        run(_provider(resource).generate(_request()))
    assert str(exc_info.value) == "openai response did not complete (status=unrecognized)"


@pytest.mark.parametrize("value", [["max_output_tokens"], {"reason": "max_output_tokens"}])
def test_an_unhashable_incomplete_reason_does_not_crash_the_adapter(value):
    resource = FakeResponsesResource(
        result=FakeResponse(status="incomplete", incomplete_details=FakeIncompleteDetails(value))
    )
    with pytest.raises(ProviderError) as exc_info:
        run(_provider(resource).generate(_request()))
    assert str(exc_info.value) == "openai response did not complete (status=incomplete)"


def test_an_unhashable_status_and_reason_together_are_both_sanitized():
    resource = FakeResponsesResource(
        result=FakeResponse(
            status={"a": SECRET}, incomplete_details=FakeIncompleteDetails([SECRET])
        )
    )
    with pytest.raises(ProviderError) as exc_info:
        run(_provider(resource).generate(_request()))
    assert str(exc_info.value) == "openai response did not complete (status=unrecognized)"
    assert SECRET not in repr(exc_info.value)
