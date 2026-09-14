"""Gemini secret/configuration handling: key present/absent, never exposed
by repr. No real API key anywhere in this file."""

from __future__ import annotations

from app.explanations.gemini import build_gemini_provider
from app.explanations.gemini_config import GEMINI_SDK_RETRY_ATTEMPTS, GeminiSettings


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
    assert GEMINI_SDK_RETRY_ATTEMPTS == 1  # "1 attempt" == no SDK-level retry
    settings = GeminiSettings(gemini_api_key="not-a-real-key-000", _env_file=None)
    provider = build_gemini_provider(settings)
    assert provider is not None
    resolved = provider._client._api_client._http_options.retry_options.attempts
    assert resolved == 1
