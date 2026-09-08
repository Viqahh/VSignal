"""URL normalisation — pure, no database."""

import pytest

from app.persistence.db import normalize_url
from app.persistence.errors import PersistenceConfigurationError


@pytest.mark.parametrize(
    "given, expected",
    [
        ("postgresql+psycopg://u@h:5432/db", "postgresql+psycopg://u@h:5432/db"),
        ("postgresql://u:p@h:5432/db", "postgresql+psycopg://u:p@h:5432/db"),
        ("postgres://u@h/db", "postgresql+psycopg://u@h/db"),
    ],
)
def test_normalize_url_forces_psycopg_driver(given, expected):
    assert normalize_url(given) == expected


@pytest.mark.parametrize("bad", ["sqlite:///x.db", "mysql://u@h/db", "not-a-url"])
def test_non_postgres_url_rejected(bad):
    with pytest.raises(PersistenceConfigurationError):
        normalize_url(bad)


def test_importing_persistence_does_not_require_a_database():
    import app.persistence  # noqa: F401 - import must not raise without DATABASE_URL
