"""Apply this release's History migrations to the company database (`MigrateHistory`).

DATABASE_URL comes from the environment (DPAPI, set by vsignal.ps1). The run is
refused unless its host:port/database equals `--database`, uses the migration
chain shipped in this release, and must finish at that chain's head. Output is
one JSON line; credentials never appear in it.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

import process_guard

RELEASE = Path(__file__).resolve().parents[2]
ENGINE = RELEASE / "services" / "engine"
TIMEOUTS = "-c lock_timeout=5s -c statement_timeout=60s"


def _current(url: str) -> str | None:
    from alembic.runtime.migration import MigrationContext
    from app.persistence.db import normalize_url
    from sqlalchemy import create_engine, pool

    engine = create_engine(normalize_url(url), poolclass=pool.NullPool)
    try:
        with engine.connect() as connection:
            return MigrationContext.configure(connection).get_current_revision()
    finally:
        engine.dispose()


def migrate(expected: str) -> dict:
    from alembic import command
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from validate_config import InvalidConfig, database_target

    url = os.environ.get("DATABASE_URL", "")
    target = database_target(url)
    if target != expected:
        raise InvalidConfig(f"DATABASE_URL points to {target}, not {expected}")
    config = Config()  # no ini file: no logging config, nothing echoed
    config.set_main_option("script_location", str(ENGINE / "alembic"))
    head = ScriptDirectory.from_config(config).get_current_head()
    os.environ["PGOPTIONS"] = TIMEOUTS
    before = _current(url)
    command.upgrade(config, "head")
    after = _current(url)
    if after != head:
        raise RuntimeError(f"database finished at {after}, expected {head}")
    return {"target": target, "before": before, "after": after, "head": head}


def _redact(text: str, url: str) -> str:
    """Remove the URL and its credentials, percent-encoded and decoded."""
    secrets = [url]
    try:
        parts = urlsplit(url)
        raw = parts.netloc.rpartition("@")[0]  # user:password as written
        secrets += [raw, *raw.split(":", 1)]
    except ValueError:
        pass
    secrets += [unquote(secret) for secret in secrets]
    for secret in sorted(filter(None, set(secrets)), key=len, reverse=True):
        text = text.replace(secret, "***")
    return text


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", required=True, help="expected host:port/database")
    args = parser.parse_args(argv)
    os.chdir(RELEASE)  # the directory engine settings would read a .env from
    try:
        process_guard.isolate()  # before validate_config imports engine settings
        import validate_config

        try:
            result, code = {"result": "MIGRATED", **migrate(args.database)}, 0
        except validate_config.InvalidConfig as exc:
            result, code = {"result": "REFUSED", "reason": str(exc)}, 2
    except process_guard.GuardRefused as exc:
        result, code = {"result": "REFUSED", "reason": str(exc)}, 2
    except Exception as exc:  # noqa: BLE001 - report every failure, redacted
        first = str(exc).splitlines()[0] if str(exc) else ""
        reason = _redact(f"{type(exc).__name__}: {first}", os.environ.get("DATABASE_URL", ""))
        result, code = {"result": "FAILED", "reason": reason}, 1
    print(json.dumps(result))
    return code


if __name__ == "__main__":
    sys.exit(main())
