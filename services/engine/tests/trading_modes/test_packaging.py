"""Offline packaging/import regression (A8B item 16 / D110 Finding 1).

Proves BOTH:

1. ``services/engine/pyproject.toml`` explicitly registers
   ``app.trading_modes`` in its ``[tool.setuptools] packages`` list; and
2. ``app.trading_modes`` is importable from the installed engine
   environment when the process's working directory is outside the
   repository and ``PYTHONPATH`` does not point at the source tree —
   proving the import does not succeed merely because tests happen to run
   from ``services/engine``.

Requires the local editable install to already be refreshed
(``python -m pip install -e . --no-deps --no-build-isolation`` from
``services/engine``), same as this whole suite depends on.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tomllib
from pathlib import Path

_ENGINE_ROOT = Path(__file__).resolve().parents[2]


def test_pyproject_registers_trading_modes_package():
    data = tomllib.loads((_ENGINE_ROOT / "pyproject.toml").read_text())
    packages = data["tool"]["setuptools"]["packages"]
    assert "app.trading_modes" in packages


def test_trading_modes_importable_outside_source_tree(tmp_path):
    assert not str(tmp_path).startswith(str(_ENGINE_ROOT))

    env = dict(os.environ)
    env.pop("PYTHONPATH", None)

    result = subprocess.run(
        [sys.executable, "-c", "import app.trading_modes; print(app.trading_modes.__name__)"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "app.trading_modes"
