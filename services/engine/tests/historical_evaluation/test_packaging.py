"""Offline packaging/import regression, mirroring the accepted A8B/A9B
proofs (`tests/trading_modes/test_packaging.py`,
`tests/multi_strategy/test_packaging.py`)."""

from __future__ import annotations

import os
import subprocess
import sys
import tomllib
from pathlib import Path

_ENGINE_ROOT = Path(__file__).resolve().parents[2]


def test_pyproject_registers_historical_evaluation_package():
    data = tomllib.loads((_ENGINE_ROOT / "pyproject.toml").read_text())
    packages = data["tool"]["setuptools"]["packages"]
    assert "app.historical_evaluation" in packages


def test_historical_evaluation_importable_outside_source_tree(tmp_path):
    assert not str(tmp_path).startswith(str(_ENGINE_ROOT))

    env = dict(os.environ)
    env.pop("PYTHONPATH", None)

    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import app.historical_evaluation as m; print(m.__name__)",
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "app.historical_evaluation"
