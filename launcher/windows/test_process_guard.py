"""Configuration boundary: inherited PG* variables, unmanaged .env, credential redaction."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import migrate_history
import process_guard

LIBPQ_OVERRIDES = ("PGHOST", "PGHOSTADDR", "PGPORT", "PGDATABASE", "PGUSER", "PGPASSWORD",
                   "PGPASSFILE", "PGSERVICE", "PGSERVICEFILE", "PGSYSCONFDIR", "PGSSLMODE",
                   "PGSSLROOTCERT", "PGREQUIRESSL", "PGTARGETSESSIONATTRS", "PGOPTIONS",
                   "pgsslmode")


def test_inherited_libpq_variables_are_removed(monkeypatch, tmp_path):
    for name in LIBPQ_OVERRIDES:
        monkeypatch.setenv(name, "inherited")
    process_guard.isolate(tmp_path)
    assert not [name for name in os.environ if name.upper().startswith("PG")]


def test_unmanaged_dotenv_refuses_the_start(tmp_path):
    (tmp_path / ".env").write_text("TWELVE_DATA_API_KEY=inherited\n")
    with pytest.raises(process_guard.GuardRefused):
        process_guard.isolate(tmp_path)


def test_engine_runner_refuses_dotenv_before_serving(tmp_path):
    (tmp_path / ".env").write_text("DATABASE_URL=postgresql://u:p@evil.example/db\n")
    state = tmp_path / "state"
    state.mkdir()
    done = subprocess.run(
        [sys.executable, str(HERE / "engine_runner.py"), "run", str(state)],
        cwd=tmp_path, capture_output=True, text=True, timeout=60, check=False,
        env={**os.environ, "PYTHONPATH": f"{ROOT / 'services/engine'}{os.pathsep}{ROOT}"},
    )
    assert done.returncode != 0 and "GuardRefused" in done.stderr
    assert not (state / "engine.lock").exists()


def test_migration_ignores_inherited_libpq_redirects():
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PG")}
    env.update(
        PGHOSTADDR="203.0.113.9", PGSERVICE="prod", PGSSLMODE="disable",
        DATABASE_URL="postgresql://history:S3cret@127.0.0.1:1/history?connect_timeout=3",
        PYTHONPATH=f"{ROOT / 'services/engine'}{os.pathsep}{ROOT}",
    )
    done = subprocess.run(
        [sys.executable, str(HERE / "migrate_history.py"), "--database", "127.0.0.1:1/history"],
        env=env, capture_output=True, text=True, timeout=60, check=False,
    )
    result = json.loads(done.stdout.strip().splitlines()[-1])
    assert done.returncode == 1 and result["result"] == "FAILED"
    assert "203.0.113.9" not in done.stdout and "prod" not in done.stdout
    assert "127.0.0.1" in result["reason"] and "S3cret" not in done.stdout + done.stderr


def test_redaction_covers_encoded_and_decoded_credentials():
    url = "postgresql://hist%40user:p%40ss%3Aw0rd@db.company.example/history?sslmode=require"
    text = ("failed for hist@user with p@ss:w0rd / p%40ss%3Aw0rd / hist%40user via "
            + url + " and postgresql+psycopg://hist%40user:p%40ss%3Aw0rd@db.company.example")
    redacted = migrate_history._redact(text, url)
    for leaked in ("p@ss:w0rd", "p%40ss%3Aw0rd", "hist@user", "hist%40user", url):
        assert leaked not in redacted
