"""MigrateHistory: intended target, release chain, final revision, no credentials."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).parent
ROOT = HERE.parents[1]


def run(url: str, database: str) -> tuple[int, dict, str]:
    env = {k: v for k, v in os.environ.items() if k != "PGOPTIONS"}
    env.update(DATABASE_URL=url, PYTHONPATH=f"{ROOT / 'services/engine'}{os.pathsep}{ROOT}")
    done = subprocess.run(
        [sys.executable, str(HERE / "migrate_history.py"), "--database", database],
        env=env, capture_output=True, text=True, timeout=120, check=False,
    )
    return done.returncode, json.loads(done.stdout.strip().splitlines()[-1]), done.stdout + done.stderr


def test_wrong_target_is_refused_before_connecting():
    code, result, output = run(
        "postgresql://history:S3cretPw@db.company.example/history?sslmode=require",
        "db.other.example:5432/history",
    )
    assert code == 2 and result["result"] == "REFUSED"
    assert "db.company.example:5432/history" in result["reason"]
    assert "S3cretPw" not in output


def test_connection_failure_is_reported_without_credentials():
    code, result, output = run(
        "postgresql://history:S3cretPw@127.0.0.1:1/history", "127.0.0.1:1/history"
    )
    assert code == 1 and result["result"] == "FAILED"
    assert "S3cretPw" not in output and "postgresql://" not in output


@pytest.mark.skipif(not os.environ.get("VSIGNAL_TEST_DATABASE_URL"),
                    reason="VSIGNAL_TEST_DATABASE_URL is not set")
def test_upgrade_runs_this_release_chain_to_its_head():
    from urllib.parse import urlsplit

    from alembic.config import Config
    from alembic.script import ScriptDirectory

    url = os.environ["VSIGNAL_TEST_DATABASE_URL"]
    parts = urlsplit(url)
    target = f"{parts.hostname}:{parts.port or 5432}{parts.path}"
    config = Config()
    config.set_main_option("script_location", str(ROOT / "services/engine/alembic"))
    head = ScriptDirectory.from_config(config).get_current_head()
    code, result, output = run(url, target)
    assert code == 0, result
    assert result["result"] == "MIGRATED" and result["after"] == result["head"] == head
    assert head == "0007_history_analysis_v3_type"
    assert (parts.password or "\0") not in output
    code, result, _ = run(url, target)  # idempotent at head
    assert code == 0 and result["before"] == result["after"] == head
