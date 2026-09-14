"""Regression coverage for the historical-guard scope-adaptation compatibility
fix (VSignal Historical Research Guard Scope Adaptation).

Proves both sides of the new rule with a self-contained temporary git repo:

A. A mutation under a frozen legacy production path is still detected.
B. A new sibling product package (e.g. ``app/explanations/``) does not, by
   its mere existence, invalidate the historical guard.

Also asserts that every one of the six adapted guards shares the identical
explicit frozen-legacy-path allowlist, and that none of the six historical
baseline SHAs were moved as part of this compatibility fix.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import tests.baseline_diagnosis.test_no_production_change as baseline_diagnosis_guard
import tests.ml_dataset.test_no_production_change as ml_dataset_guard
from research.ml_economic_target import verify as ml_economic_target_verify
from research.ml_model import verify as ml_model_verify
from research.r2_dataset import leakage as r2_dataset_leakage
from research.r2_model import verify as r2_model_verify

_EXPECTED_FROZEN_LEGACY_PRODUCTION_PATHS = (
    "services/engine/app/__init__.py",
    "services/engine/app/api",
    "services/engine/app/backtest",
    "services/engine/app/config.py",
    "services/engine/app/features",
    "services/engine/app/main.py",
    "services/engine/app/market_data",
    "services/engine/app/persistence",
    "services/engine/app/risk",
    "services/engine/app/signals",
    "services/engine/alembic",
)

_EXPECTED_STARTING_SHAS = {
    "baseline_diagnosis": "a6382c16cd06b774bffed1e06beaa08b77bbd8b1",
    "ml_dataset": "0fb40e4c14ad156c9e27caa885deed12b1dab005",
    "ml_model": "1978a2f4518118db2ab987f393870d174486c072",
    "ml_economic_target": "98da38317bac1147b4c8da206c2a024b9001b52f",
    "r2_dataset": "715d0bc5008de9ffc1b5b7c5ac2544119203de5d",
    "r2_model": "0226a2225bfb4e2a313ba83881ecb78b27029d10",
}


def test_all_six_guards_share_the_identical_frozen_legacy_allowlist():
    modules = (
        baseline_diagnosis_guard._FROZEN_LEGACY_PRODUCTION_PATHS,
        ml_dataset_guard._FROZEN_LEGACY_PRODUCTION_PATHS,
        ml_model_verify._FROZEN_LEGACY_PRODUCTION_PATHS,
        ml_economic_target_verify._FROZEN_LEGACY_PRODUCTION_PATHS,
        r2_dataset_leakage._FROZEN_LEGACY_PRODUCTION_PATHS,
        r2_model_verify._FROZEN_LEGACY_PRODUCTION_PATHS,
    )
    for paths in modules:
        assert paths == _EXPECTED_FROZEN_LEGACY_PRODUCTION_PATHS
    assert "services/engine/app/explanations" not in _EXPECTED_FROZEN_LEGACY_PRODUCTION_PATHS


def test_historical_baseline_shas_were_not_moved():
    assert baseline_diagnosis_guard._STARTING_SHA == _EXPECTED_STARTING_SHAS["baseline_diagnosis"]
    assert ml_dataset_guard._STARTING_SHA == _EXPECTED_STARTING_SHAS["ml_dataset"]
    assert ml_model_verify.GIT_STARTING_SHA == _EXPECTED_STARTING_SHAS["ml_model"]
    assert (
        ml_economic_target_verify.GIT_STARTING_SHA == _EXPECTED_STARTING_SHAS["ml_economic_target"]
    )
    assert r2_dataset_leakage.GIT_STARTING_SHA == _EXPECTED_STARTING_SHAS["r2_dataset"]
    assert r2_model_verify.GIT_STARTING_SHA == _EXPECTED_STARTING_SHAS["r2_model"]


def _run(*args: str, cwd: Path) -> str:
    return subprocess.run(
        args, cwd=cwd, capture_output=True, text=True, check=True, timeout=30
    ).stdout.strip()


def _init_legacy_repo(root: Path) -> str:
    """A minimal repo shaped like the real legacy production surface plus a
    sibling product package, matching ``_EXPECTED_FROZEN_LEGACY_PRODUCTION_PATHS``."""
    legacy_dirs = (
        "app/api",
        "app/backtest",
        "app/features",
        "app/market_data",
        "app/persistence",
        "app/risk",
        "app/signals",
        "alembic/versions",
    )
    for rel in legacy_dirs:
        (root / "services/engine" / rel).mkdir(parents=True, exist_ok=True)
        (root / "services/engine" / rel / "x.py").write_text("x = 1\n")
    (root / "services/engine/app/__init__.py").write_text("")
    (root / "services/engine/app/config.py").write_text("CONFIG = 1\n")
    (root / "services/engine/app/main.py").write_text("APP = 1\n")

    _run("git", "init", "-q", cwd=root)
    _run("git", "config", "user.email", "test@example.com", cwd=root)
    _run("git", "config", "user.name", "Test", cwd=root)
    _run("git", "add", "-A", cwd=root)
    _run("git", "commit", "-q", "-m", "baseline legacy production surface", cwd=root)
    return _run("git", "rev-parse", "HEAD", cwd=root)


def _diff_frozen_paths(root: Path, starting_sha: str) -> str:
    return _run(
        "git", "diff", "--stat", starting_sha, "--", *_EXPECTED_FROZEN_LEGACY_PRODUCTION_PATHS,
        cwd=root,
    )


def test_new_sibling_product_package_does_not_invalidate_the_guard(tmp_path: Path):
    baseline_sha = _init_legacy_repo(tmp_path)

    explanations_dir = tmp_path / "services/engine/app/explanations"
    explanations_dir.mkdir(parents=True)
    (explanations_dir / "service.py").write_text("SERVICE = 1\n")
    _run("git", "add", "-A", cwd=tmp_path)
    _run("git", "commit", "-q", "-m", "add sibling product package", cwd=tmp_path)

    assert _diff_frozen_paths(tmp_path, baseline_sha) == ""


def test_mutation_under_a_frozen_legacy_path_is_still_detected(tmp_path: Path):
    baseline_sha = _init_legacy_repo(tmp_path)

    (tmp_path / "services/engine/app/features/x.py").write_text("x = 2\n")
    _run("git", "add", "-A", cwd=tmp_path)
    _run("git", "commit", "-q", "-m", "mutate a frozen legacy path", cwd=tmp_path)

    assert _diff_frozen_paths(tmp_path, baseline_sha) != ""


def test_alembic_mutation_is_still_detected(tmp_path: Path):
    baseline_sha = _init_legacy_repo(tmp_path)

    (tmp_path / "services/engine/alembic/versions/x.py").write_text("x = 2\n")
    _run("git", "add", "-A", cwd=tmp_path)
    _run("git", "commit", "-q", "-m", "mutate alembic", cwd=tmp_path)

    assert _diff_frozen_paths(tmp_path, baseline_sha) != ""


def test_new_sibling_package_plus_a_legacy_mutation_is_still_detected(tmp_path: Path):
    """A legacy mutation must still fail even when it lands alongside an
    unrelated new sibling product-package addition in the same commit."""
    baseline_sha = _init_legacy_repo(tmp_path)

    explanations_dir = tmp_path / "services/engine/app/explanations"
    explanations_dir.mkdir(parents=True)
    (explanations_dir / "service.py").write_text("SERVICE = 1\n")
    (tmp_path / "services/engine/app/signals/x.py").write_text("x = 2\n")
    _run("git", "add", "-A", cwd=tmp_path)
    _run("git", "commit", "-q", "-m", "sibling package + legacy mutation", cwd=tmp_path)

    assert _diff_frozen_paths(tmp_path, baseline_sha) != ""
