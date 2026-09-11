"""§41 — Phase 11 changes no production contract or accepted evidence since
the R1 starting SHA. Best-effort: skipped when ``.git`` is unavailable."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[4]
_STARTING_SHA = "0fb40e4c14ad156c9e27caa885deed12b1dab005"
_PRODUCTION_PATHS = ("services/engine/app", "services/engine/alembic")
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
    diff = _git_diff(_PRODUCTION_PATHS)
    if diff is None:
        pytest.skip("git history unavailable")
    assert diff == "", f"unexpected production diff vs {_STARTING_SHA}:\n{diff}"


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
