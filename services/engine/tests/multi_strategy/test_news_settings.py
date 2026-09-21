"""A9C package-local NEWS settings: `NewsSettings`."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.multi_strategy.settings import NewsSettings


def test_missing_api_key_is_valid_at_startup(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("ALPHA_VANTAGE_API_KEY", raising=False)
    settings = NewsSettings(_env_file=None)
    assert settings.alpha_vantage_api_key is None


def test_blank_api_key_normalizes_to_none():
    settings = NewsSettings(alpha_vantage_api_key="   ", _env_file=None)
    assert settings.alpha_vantage_api_key is None


def test_present_api_key_is_kept():
    settings = NewsSettings(alpha_vantage_api_key="secret-key", _env_file=None)
    assert settings.alpha_vantage_api_key == "secret-key"


def test_default_base_url_exact():
    settings = NewsSettings(_env_file=None)
    assert settings.alpha_vantage_base_url == "https://www.alphavantage.co/query"


def test_settings_object_is_frozen():
    settings = NewsSettings(_env_file=None)
    with pytest.raises(ValidationError):
        settings.alpha_vantage_api_key = "tampered"  # type: ignore[misc]


def test_env_var_populates_api_key(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("ALPHA_VANTAGE_API_KEY", "from-env")
    settings = NewsSettings(_env_file=None)
    assert settings.alpha_vantage_api_key == "from-env"
