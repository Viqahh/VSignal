"""§41 — Phase 11 changes no production contract or accepted evidence since
the R1 starting SHA. Best-effort: skipped when ``.git`` is unavailable."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[4]
_STARTING_SHA = "0fb40e4c14ad156c9e27caa885deed12b1dab005"
#: The frozen legacy production surface that existed at the R1 baseline —
#: not the whole future `app/` namespace. A new, separately reviewed
#: product-track package (e.g. `app/explanations/`) added beside these
#: paths is not a production-integrity violation; a change *inside* any of
#: these paths still is.
#:
#: Refined for A3B1 (VSignal Historical Research Guard Refinement for
#: Intentional A3B HTTP Surface): `services/engine/app/api` is narrowed to
#: exactly the two files that existed under it at every one of the six
#: historical baselines (`__init__.py`/`market_data.py`, mechanically
#: verified byte-for-byte unchanged since) — a new sibling product route
#: file (e.g. `app/api/analysis.py`) is no longer treated as production
#: drift. `services/engine/app/main.py` is removed entirely: it is
#: application composition/router registration, not an engine any
#: accepted Phase 8/R1/11/12/R2 research artifact was derived from, and
#: the accepted Option A product track legitimately registers new routers
#: there over time. This does not mean `main.py` is untested — its
#: behavior is covered by product/API regression tests
#: (`tests/api/`/`tests/market_data/`), not by this historical-research
#: baseline diff.
_FROZEN_LEGACY_PRODUCTION_PATHS = (
    "services/engine/app/__init__.py",
    "services/engine/app/api/__init__.py",
    "services/engine/app/api/market_data.py",
    "services/engine/app/backtest",
    "services/engine/app/config.py",
    "services/engine/app/features",
    "services/engine/app/market_data",
    "services/engine/app/persistence",
    "services/engine/app/risk",
    "services/engine/app/signals",
    "services/engine/alembic/env.py",
    "services/engine/alembic/script.py.mako",
    "services/engine/alembic/versions/0001_phase6_initial.py",
    "services/engine/alembic/versions/0002_phase7_backtest_runs.py",
)
_PHASE8_EVIDENCE = "services/engine/research/phase8/results"
_R1_EVIDENCE = "services/engine/research/baseline_diagnosis/results"


def _git_diff(paths) -> str | None:
    try:
        out = subprocess.run(
            ["git", "diff", "--stat", _STARTING_SHA, "--", *paths],
            cwd=_REPO_ROOT, capture_output=True, text=True, check=True, timeout=30,
        )
    except Exception:  # noqa: BLE001 - no .git / no such ref: skip, not a failure
        return None
    return out.stdout.strip()


def test_no_production_code_change_since_r1():
    diff = _git_diff(_FROZEN_LEGACY_PRODUCTION_PATHS)
    if diff is None:
        pytest.skip("git history unavailable")
    assert diff == "", f"unexpected frozen legacy production diff vs {_STARTING_SHA}:\n{diff}"


def test_phase8_evidence_unchanged():
    diff = _git_diff((_PHASE8_EVIDENCE,))
    if diff is None:
        pytest.skip("git history unavailable")
    assert diff == "", f"Phase 8 evidence must not change:\n{diff}"


def test_r1_evidence_unchanged():
    diff = _git_diff((_R1_EVIDENCE,))
    if diff is None:
        pytest.skip("git history unavailable")
    assert diff == "", f"R1 evidence must not change:\n{diff}"
