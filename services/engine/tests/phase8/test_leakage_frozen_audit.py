"""Regression test for a real bug found and fixed after Phase 8 v0.2 was
accepted: ``leakage._REPO_ROOT`` was one directory level short
(``.../VSignal/services`` instead of ``.../VSignal``), so ``git diff``'s
repo-root-relative frozen pathspecs never matched anything from that ``cwd`` —
Git silently reports success with an empty diff for an unmatched pathspec, so
the audit reported ``PASS`` unconditionally, even with a real change staged
under a frozen path. This directly reproduces that failure mode against the
real working tree (never git add/commit; always restores the file).
"""

from __future__ import annotations

import subprocess

import pytest

from research.phase8 import leakage


def test_repo_root_is_the_actual_git_top_level():
    top = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=leakage._REPO_ROOT, capture_output=True, text=True, check=True, timeout=10,
    ).stdout.strip()
    assert str(leakage._REPO_ROOT) == top


def test_frozen_code_audit_detects_a_real_change_under_a_frozen_path():
    status, _evidence = leakage._frozen_code_audit()
    if status == "NOT_APPLICABLE":
        pytest.skip(
            f"{leakage.GIT_STARTING_SHA} unresolvable in this checkout "
            "(e.g. a shallow clone missing that ancestor) — nothing to assert here"
        )
    assert status == "PASS"  # clean tree before the probe

    target = leakage._REPO_ROOT / "services/engine/app/features/__init__.py"
    original = target.read_text(encoding="utf-8")
    try:
        target.write_text(original + "\n# leakage-audit regression probe\n", encoding="utf-8")
        status, evidence = leakage._frozen_code_audit()
        assert status == "FAIL"
        assert "features/__init__.py" in evidence
    finally:
        target.write_text(original, encoding="utf-8")

    # restored -> back to PASS
    status, _evidence = leakage._frozen_code_audit()
    assert status == "PASS"
