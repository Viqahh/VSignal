"""§30 — R1 changes no production contract; §3 — Phase 8 evidence is preserved
byte-for-byte. Best-effort: skipped when ``.git`` is unavailable (e.g. a
source tarball with no history)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[4]
_STARTING_SHA = "a6382c16cd06b774bffed1e06beaa08b77bbd8b1"
_PRODUCTION_PATHS = ("services/engine/app", "services/engine/alembic")
_PHASE8_EVIDENCE = "services/engine/research/phase8/results"


def _git_diff(paths) -> str | None:
    try:
        out = subprocess.run(
            ["git", "diff", "--stat", _STARTING_SHA, "--", *paths],
            cwd=_REPO_ROOT, capture_output=True, text=True, check=True, timeout=30,
        )
    except Exception:  # noqa: BLE001 - no .git / no such ref: skip, not a failure
        return None
    return out.stdout.strip()


def test_no_production_code_change_since_phase8_v0_2():
    diff = _git_diff(_PRODUCTION_PATHS)
    if diff is None:
        pytest.skip("git history unavailable")
    assert diff == "", f"unexpected production diff vs {_STARTING_SHA}:\n{diff}"


def test_phase8_v0_2_evidence_unchanged():
    diff = _git_diff((_PHASE8_EVIDENCE,))
    if diff is None:
        pytest.skip("git history unavailable")
    assert diff == "", f"Phase 8 evidence must not change:\n{diff}"
