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

#: The table an A11E operator stamps onto its disposable smoke instance.
#: Declared here rather than imported so this guard has no dependency on
#: the A11E runtime module and runs even if that import were to break.
_SMOKE_MARKER_TABLE = "a11e_disposable_marker"


def _is_a11e_smoke_database(url: str) -> bool:
    """Whether `url` is a **live A11E smoke instance**.

    This fixture module is destructive: it runs migrations and `TRUNCATE`s
    the three forward stores before every test. Pointed at a live smoke
    database it therefore destroys exactly the evidence an authorized run
    exists to produce -- which is precisely what happened during A11E Run
    #2, wiping a sealed signal and 27 real events. The operator-side guard
    added afterwards was not enough, because the destruction originates
    *here*, in pytest.

    The marker table is the signal: no migration creates it, so its
    presence means an operator deliberately stamped this instance for a
    smoke run. Any failure to answer the question is treated as "not a
    smoke database", because a database that cannot be read cannot be a
    live smoke target and the normal fresh-database path must keep working.
    """
    try:
        from sqlalchemy import create_engine, text

        engine = create_engine(url)
        try:
            with engine.connect() as conn:
                exists = conn.execute(
                    text(
                        "select count(*) from information_schema.tables "
                        "where table_schema = 'public' and table_name = :t"
                    ),
                    {"t": _SMOKE_MARKER_TABLE},
                ).scalar()
                if not exists:
                    return False
                rows = conn.execute(
                    text(f"select count(*) from {_SMOKE_MARKER_TABLE}")
                ).scalar()
                return bool(rows)
        finally:
            engine.dispose()
    except Exception:
        return False


def _refuse_smoke_database() -> None:
    """Fail closed, **without deleting a row or dropping the marker**."""
    pytest.exit(
        "refusing to run the forward-tracking suite against an A11E smoke "
        f"database: it carries a non-empty {_SMOKE_MARKER_TABLE!r}. This "
        "fixture migrates and TRUNCATEs the forward stores, which would "
        "destroy live run evidence -- it did exactly that once. Point "
        "VSIGNAL_TEST_DATABASE_URL at its own throwaway instance. Nothing "
        "was migrated, truncated or dropped.",
        returncode=2,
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
    # Before the migration, before any truncation: refuse a live smoke
    # instance outright.
    if _is_a11e_smoke_database(TEST_DATABASE_URL):
        _refuse_smoke_database()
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

    # Re-checked per test, not only at session start: a smoke instance
    # could be stamped while the suite is running, and the truncation is
    # the destructive step.
    if _is_a11e_smoke_database(TEST_DATABASE_URL):
        _refuse_smoke_database()
    with get_engine().begin() as conn:
        conn.execute(text(f"TRUNCATE {', '.join(_FORWARD_TABLES)} CASCADE"))
    yield


@pytest.fixture()
def conn():
    from app.persistence.db import get_engine

    with get_engine().begin() as connection:
        yield connection
