"""Fixtures for A11B persistence tests.

Integration tests need the real disposable PostgreSQL named by
``VSIGNAL_TEST_DATABASE_URL``, exactly as `tests/persistence/conftest.py`
does. Without it they are skipped and the pure identity/model/boundary tests
still run.
"""

from __future__ import annotations

import os

import pytest

TEST_DATABASE_URL = os.environ.get("VSIGNAL_TEST_DATABASE_URL")
requires_db = pytest.mark.skipif(
    not TEST_DATABASE_URL, reason="VSIGNAL_TEST_DATABASE_URL is not set"
)

if TEST_DATABASE_URL:
    os.environ["DATABASE_URL"] = TEST_DATABASE_URL

_FORWARD_TABLES = (
    "forward_outcome_events",
    "forward_decision_opportunities",
    "forward_signals",
)


@pytest.fixture(scope="session")
def _alembic_config():
    from alembic.config import Config

    cfg = Config()
    cfg.set_main_option("script_location", "alembic")
    cfg.set_main_option("sqlalchemy.url", TEST_DATABASE_URL or "")
    return cfg


@pytest.fixture(scope="session", autouse=True)
def _migrated_database(_alembic_config):
    if not TEST_DATABASE_URL:
        yield
        return
    from alembic import command
    from app.config import settings
    from app.persistence.db import dispose_engines

    settings.database_url = TEST_DATABASE_URL
    dispose_engines()
    command.upgrade(_alembic_config, "head")
    yield
    dispose_engines()


@pytest.fixture(autouse=True)
def _clean_forward_tables(_migrated_database):
    if not TEST_DATABASE_URL:
        yield
        return
    from sqlalchemy import text

    from app.persistence.db import get_engine

    with get_engine().begin() as conn:
        conn.execute(text(f"TRUNCATE {', '.join(_FORWARD_TABLES)} CASCADE"))
    yield


@pytest.fixture()
def conn():
    from app.persistence.db import get_engine

    with get_engine().begin() as connection:
        yield connection
