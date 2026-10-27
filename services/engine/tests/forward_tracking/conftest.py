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


def _assert_not_a11e_smoke_database(url: str) -> None:
    """Positively establish that `url` is **not** an A11E smoke instance.

    This fixture module is destructive: it runs migrations and `TRUNCATE`s
    the three forward stores before every test. Pointed at a live smoke
    database it destroys exactly the evidence an authorized run exists to
    produce -- which is what happened during A11E Run #2, wiping a sealed
    signal and 27 real events.

    **Fail closed, not fail open.** The first version of this guard
    returned "not a smoke database" for any exception, so an unreadable
    marker *authorized* the destruction. Absence must be **proved**:
    anything else -- an unreachable server, a permission error, an
    unparseable URL, a query that returns no answer -- aborts the session
    before a single migration or `TRUNCATE` runs.

    Existence is read from PostgreSQL's own catalog via `to_regclass`,
    which needs **no `SELECT` privilege on the marker table**, so a smoke
    instance whose marker rows are unreadable is still detected. And the
    table **existing at all** is disqualifying, empty or not: a stamped
    instance whose rows were cleared is still a smoke instance.
    """
    try:
        from sqlalchemy import create_engine, text

        engine = create_engine(url)
        try:
            with engine.connect() as conn:
                present = conn.execute(
                    text("select to_regclass(:qualified) is not null"),
                    {"qualified": f"public.{_SMOKE_MARKER_TABLE}"},
                ).scalar()
        finally:
            engine.dispose()
    except Exception as exc:  # unreachable, denied, malformed -- all fatal
        _refuse_smoke_database(
            f"the database could not be inspected ({type(exc).__name__}), so "
            f"the absence of {_SMOKE_MARKER_TABLE!r} could not be "
            "established"
        )
        return
    if present is None:
        _refuse_smoke_database(
            "the marker inspection returned no answer, so the absence of "
            f"{_SMOKE_MARKER_TABLE!r} could not be established"
        )
        return
    if present:
        _refuse_smoke_database(
            f"it carries {_SMOKE_MARKER_TABLE!r} (whether or not that table "
            "holds rows), so it is an A11E smoke instance"
        )


def _refuse_smoke_database(reason: str) -> None:
    """Abort the session, **without deleting a row or dropping anything**."""
    pytest.exit(
        "refusing to run the forward-tracking suite against this database: "
        f"{reason}. This fixture migrates and TRUNCATEs the forward stores, "
        "which would destroy live run evidence -- it did exactly that once. "
        "Point VSIGNAL_TEST_DATABASE_URL at its own reachable, throwaway "
        "instance. Nothing was migrated, truncated or dropped.",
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
    # Before the migration, before any truncation: absence of the marker
    # must be positively established, or the session aborts.
    _assert_not_a11e_smoke_database(TEST_DATABASE_URL)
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
    _assert_not_a11e_smoke_database(TEST_DATABASE_URL)
    with get_engine().begin() as conn:
        conn.execute(text(f"TRUNCATE {', '.join(_FORWARD_TABLES)} CASCADE"))
    yield


@pytest.fixture()
def conn():
    from app.persistence.db import get_engine

    with get_engine().begin() as connection:
        yield connection
