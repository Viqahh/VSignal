"""Lazily-created, cached SQLAlchemy Engine(s) keyed by resolved URL.

No engine is built at import time. Persistence operations that run without a
configured database fail clearly with ``PersistenceConfigurationError`` — the
application still imports, and ``GET /health`` is unaffected.
"""

from __future__ import annotations

from sqlalchemy import Engine, create_engine

from app.config import settings

from .errors import PersistenceConfigurationError

_ENGINES: dict[str, Engine] = {}


def normalize_url(url: str) -> str:
    """Force the explicit psycopg driver and reject non-PostgreSQL URLs."""
    if url.startswith("postgresql+psycopg://"):
        return url
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    raise PersistenceConfigurationError(
        "DATABASE_URL must be a PostgreSQL URL (postgresql://…); "
        f"got scheme {url.split('://', 1)[0]!r}"
    )


def resolve_database_url() -> str:
    try:
        raw = settings.require_database_url()
    except RuntimeError as exc:  # DATABASE_URL not configured
        raise PersistenceConfigurationError(str(exc)) from exc
    return normalize_url(raw)


def get_engine(url: str | None = None) -> Engine:
    resolved = normalize_url(url) if url is not None else resolve_database_url()
    engine = _ENGINES.get(resolved)
    if engine is None:
        engine = create_engine(resolved, pool_pre_ping=True, future=True)
        _ENGINES[resolved] = engine
    return engine


def dispose_engines() -> None:
    """Test helper: drop all cached engines (and their pools)."""
    for engine in _ENGINES.values():
        engine.dispose()
    _ENGINES.clear()
