import pytest

from app.config import Settings


def test_database_url_defaults_to_none(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    settings = Settings(_env_file=None)
    assert settings.database_url is None


def test_require_database_url_raises_when_unset(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    settings = Settings(_env_file=None)
    with pytest.raises(RuntimeError, match="DATABASE_URL is not configured"):
        settings.require_database_url()


def test_require_database_url_returns_value_from_env(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/vsignal")
    settings = Settings(_env_file=None)
    assert settings.require_database_url() == "postgresql://user:pass@localhost:5432/vsignal"
