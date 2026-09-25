"""Gemini secret/configuration handling: key present/absent, never exposed
by repr. No real API key anywhere in this file."""

from __future__ import annotations

from app.explanations.gemini import build_gemini_provider
from app.explanations.gemini_config import (
    GEMINI_FALLBACK_BACKOFF_SECONDS,
    GEMINI_FALLBACK_MODEL,
    GEMINI_MODEL,
    GEMINI_MODEL_SEQUENCE,
    GEMINI_SDK_RETRY_ATTEMPTS,
    GeminiSettings,
)


def test_d164_model_sequence_is_exact_and_bounded():
    assert GEMINI_MODEL == "gemini-3.5-flash-lite"
    assert GEMINI_FALLBACK_MODEL == "gemini-3.8-flash"
    assert GEMINI_MODEL_SEQUENCE == (GEMINI_MODEL, GEMINI_FALLBACK_MODEL)
    assert GEMINI_FALLBACK_BACKOFF_SECONDS == 1.0


def test_configured_with_key_resolves_secret_value():
    settings = GeminiSettings(gemini_api_key="not-a-real-key-000", _env_file=None)
    assert settings.gemini_api_key is not None
    assert settings.gemini_api_key.get_secret_value() == "not-a-real-key-000"


def test_configuration_without_key_yields_disabled_factory_path():
    settings = GeminiSettings(gemini_api_key=None, _env_file=None)
    provider = build_gemini_provider(settings)
    assert provider is None


def test_secret_not_exposed_by_repr_or_str():
    settings = GeminiSettings(gemini_api_key="not-a-real-key-000", _env_file=None)
    assert "not-a-real-key-000" not in repr(settings)
    assert "not-a-real-key-000" not in str(settings)
    assert "not-a-real-key-000" not in repr(settings.gemini_api_key)
    assert "not-a-real-key-000" not in str(settings.gemini_api_key)


def test_configured_provider_disables_sdk_retries():
    assert GEMINI_SDK_RETRY_ATTEMPTS == 0
    settings = GeminiSettings(gemini_api_key="not-a-real-key-000", _env_file=None)
    provider = build_gemini_provider(settings)
    assert provider is not None
    assert provider._models == GEMINI_MODEL_SEQUENCE
    assert provider._backoff_seconds == GEMINI_FALLBACK_BACKOFF_SECONDS
    resolved = provider._client._api_client._http_options.retry_options.attempts
    assert resolved == 0


def test_configured_provider_resolves_zero_max_retries_for_interactions():
    """Guards against the verified `google-genai==2.23.0` defect where
    `attempts=0` passed at `Client()` construction is silently coerced back
    to `1` by the SDK's own legacy-path `retry_args()` helper — the
    Interactions bridge's OWN resolved `RetryConfig.max_retries` (not just
    the `HttpRetryOptions.attempts` field) must be 0."""
    settings = GeminiSettings(gemini_api_key="not-a-real-key-000", _env_file=None)
    provider = build_gemini_provider(settings)
    assert provider is not None
    retry_config = provider._client.interactions.sdk_configuration.retry_config
    assert retry_config.max_retries == 0
