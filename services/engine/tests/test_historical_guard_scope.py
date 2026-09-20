"""Regression coverage for the historical-guard scope refinement
(VSignal Historical Research Guard Refinement for Intentional A3B HTTP
Surface — the A3B1 compatibility fix, following the earlier, narrower
D69 scope adaptation; further refined for A5's own new product-track
migration, D99).

D69 adapted these six guards from diffing the whole `services/engine/app`
tree to an explicit allowlist, so a new *sibling* product package (e.g.
`app/explanations/`) didn't trip them. That allowlist still froze the
*whole* `services/engine/app/api` directory and `services/engine/app/
main.py` wholesale — which became too broad the moment the accepted
Option A product track intentionally added a new HTTP route
(`app/api/analysis.py`/`analysis_service.py`) and registered it in
`app/main.py` (A3B1). This refinement narrows `app/api` to exactly the
two files that existed there at every one of the six historical
baselines (mechanically verified byte-for-byte unchanged since) and
removes `app/main.py` entirely — it is application composition/router
registration, not an engine any accepted Phase 8/R1/11/12/R2 research
artifact was derived from.

D99 (A5) refines the guard again: `services/engine/alembic` was frozen
*wholesale*, which was correct before any product-track database
migration existed, but became too broad the moment A5 legitimately
needed a new migration (`0003_a5_history_journal.py`). The allowlist now
names the exact four legacy Alembic files that existed at every
historical baseline (`env.py`, `script.py.mako`,
`0001_phase6_initial.py`, `0002_phase7_backtest_runs.py`) instead of the
whole `alembic/` directory — a new migration file is no longer, by its
mere existence, production drift, while a mutation to any of those four
frozen files (or to `app/persistence/`, still fully frozen) still is.

Proves, with a self-contained temporary git repo:

A. All six adapted guards share the identical, refined explicit
   frozen-legacy-path allowlist.
B. None of the six historical baseline SHAs were moved.
C. A mutation under a frozen *engine* path (e.g. `app/features/`) is
   still detected.
D. A mutation to the retained legacy API file
   (`app/api/market_data.py`) is still detected.
E. A brand-new product API file (e.g. `app/api/analysis.py`) does not,
   by its mere existence, invalidate the historical guard.
F. A change to `app/main.py` alone does not invalidate the historical
   guard (it is no longer part of the frozen surface).
G. A new product API file landing in the same commit as a mutation to a
   frozen engine/legacy-API path still fails the guard.
H. An Alembic mutation to one of the four frozen legacy files is still
   detected.
I. A mutation to a frozen legacy Alembic file (`env.py`) is still
   detected.
J. Mutating either frozen legacy migration
   (`0001_phase6_initial.py`/`0002_phase7_backtest_runs.py`) is still
   detected.
K. Adding a brand-new migration (e.g. `0003_a5_history_journal.py`)
   alone does not invalidate the historical guard.
L. Adding a new migration in the same commit as a mutation to a frozen
   legacy migration still fails the guard.
M. `app/persistence/` remains fully frozen (a mutation there is still
   detected).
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
    # The refinement's defining properties, asserted directly: the whole
    # `app/api` directory is no longer frozen wholesale, `app/main.py` is
    # not frozen at all, and (D99) the whole `alembic/` directory is no
    # longer frozen wholesale either — only its four legacy files are.
    assert "services/engine/app/api" not in _EXPECTED_FROZEN_LEGACY_PRODUCTION_PATHS
    assert "services/engine/app/main.py" not in _EXPECTED_FROZEN_LEGACY_PRODUCTION_PATHS
    assert "services/engine/app/api/__init__.py" in _EXPECTED_FROZEN_LEGACY_PRODUCTION_PATHS
    assert "services/engine/app/api/market_data.py" in _EXPECTED_FROZEN_LEGACY_PRODUCTION_PATHS
    assert "services/engine/alembic" not in _EXPECTED_FROZEN_LEGACY_PRODUCTION_PATHS
    assert "services/engine/alembic/env.py" in _EXPECTED_FROZEN_LEGACY_PRODUCTION_PATHS
    assert "services/engine/alembic/script.py.mako" in _EXPECTED_FROZEN_LEGACY_PRODUCTION_PATHS
    assert (
        "services/engine/alembic/versions/0001_phase6_initial.py"
        in _EXPECTED_FROZEN_LEGACY_PRODUCTION_PATHS
    )
    assert (
        "services/engine/alembic/versions/0002_phase7_backtest_runs.py"
        in _EXPECTED_FROZEN_LEGACY_PRODUCTION_PATHS
    )
    assert "services/engine/app/persistence" in _EXPECTED_FROZEN_LEGACY_PRODUCTION_PATHS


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
    """A minimal repo shaped like the real, refined legacy production
    surface: the retained engine directories, plus exactly the two
    legacy `app/api/` files (never the whole directory), plus
    `app/main.py` present but explicitly NOT part of the frozen
    allowlist any more."""
    legacy_dirs = (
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
    (root / "services/engine/app/api").mkdir(parents=True, exist_ok=True)
    (root / "services/engine/app/api/__init__.py").write_text("")
    (root / "services/engine/app/api/market_data.py").write_text("ROUTER = 1\n")
    (root / "services/engine/alembic/env.py").write_text("ENV = 1\n")
    (root / "services/engine/alembic/script.py.mako").write_text("MAKO = 1\n")
    (root / "services/engine/alembic/versions/0001_phase6_initial.py").write_text(
        "REVISION = '0001_phase6_initial'\n"
    )
    (root / "services/engine/alembic/versions/0002_phase7_backtest_runs.py").write_text(
        "REVISION = '0002_phase7_backtest_runs'\n"
    )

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


def test_legacy_market_data_api_mutation_is_still_detected(tmp_path: Path):
    """The one API file the guard still protects — a mutation to the
    retained `app/api/market_data.py` must still be caught."""
    baseline_sha = _init_legacy_repo(tmp_path)

    (tmp_path / "services/engine/app/api/market_data.py").write_text("ROUTER = 2\n")
    _run("git", "add", "-A", cwd=tmp_path)
    _run("git", "commit", "-q", "-m", "mutate legacy market_data api", cwd=tmp_path)

    assert _diff_frozen_paths(tmp_path, baseline_sha) != ""


def test_new_product_api_file_does_not_invalidate_the_guard(tmp_path: Path):
    """A brand-new sibling route file under `app/api/` (e.g. A3B1's own
    `analysis.py`) must not, by its mere existence, trip the historical
    guard — it is not one of the two frozen legacy API files."""
    baseline_sha = _init_legacy_repo(tmp_path)

    (tmp_path / "services/engine/app/api/analysis.py").write_text("ROUTER = 1\n")
    (tmp_path / "services/engine/app/api/analysis_service.py").write_text("SERVICE = 1\n")
    _run("git", "add", "-A", cwd=tmp_path)
    _run("git", "commit", "-q", "-m", "add new product api file", cwd=tmp_path)

    assert _diff_frozen_paths(tmp_path, baseline_sha) == ""


def test_app_main_change_alone_does_not_invalidate_the_guard(tmp_path: Path):
    """`app/main.py` is no longer part of the frozen legacy surface —
    router registration there is a legitimate, ongoing product-track
    activity, not historical-research drift."""
    baseline_sha = _init_legacy_repo(tmp_path)

    (tmp_path / "services/engine/app/main.py").write_text("APP = 2\n")
    _run("git", "add", "-A", cwd=tmp_path)
    _run("git", "commit", "-q", "-m", "register a new router in main.py", cwd=tmp_path)

    assert _diff_frozen_paths(tmp_path, baseline_sha) == ""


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


def test_new_product_api_file_plus_a_frozen_legacy_mutation_is_still_detected(tmp_path: Path):
    """Mirrors A3B1's own real-world shape: a new product API file
    (never frozen) landing in the same commit as a mutation to a frozen
    engine/legacy-API path (still frozen) must still fail the guard."""
    baseline_sha = _init_legacy_repo(tmp_path)

    (tmp_path / "services/engine/app/api/analysis.py").write_text("ROUTER = 1\n")
    (tmp_path / "services/engine/app/risk/x.py").write_text("x = 2\n")
    _run("git", "add", "-A", cwd=tmp_path)
    _run("git", "commit", "-q", "-m", "new product api file + frozen engine mutation", cwd=tmp_path)

    assert _diff_frozen_paths(tmp_path, baseline_sha) != ""


def test_alembic_env_mutation_is_still_detected(tmp_path: Path):
    """H/I: a mutation to the frozen legacy `alembic/env.py` is still
    caught — the refinement narrows the frozen surface to exact files,
    it does not stop protecting them."""
    baseline_sha = _init_legacy_repo(tmp_path)

    (tmp_path / "services/engine/alembic/env.py").write_text("ENV = 2\n")
    _run("git", "add", "-A", cwd=tmp_path)
    _run("git", "commit", "-q", "-m", "mutate alembic env.py", cwd=tmp_path)

    assert _diff_frozen_paths(tmp_path, baseline_sha) != ""


def test_frozen_legacy_migrations_mutation_is_still_detected(tmp_path: Path):
    """J: mutating either frozen legacy migration
    (`0001_phase6_initial.py`/`0002_phase7_backtest_runs.py`) is still
    detected."""
    baseline_sha = _init_legacy_repo(tmp_path)

    (tmp_path / "services/engine/alembic/versions/0001_phase6_initial.py").write_text(
        "REVISION = 'mutated'\n"
    )
    _run("git", "add", "-A", cwd=tmp_path)
    _run("git", "commit", "-q", "-m", "mutate 0001 migration", cwd=tmp_path)

    assert _diff_frozen_paths(tmp_path, baseline_sha) != ""

    baseline_sha_2 = _init_legacy_repo(tmp_path / "second")
    (tmp_path / "second/services/engine/alembic/versions/0002_phase7_backtest_runs.py").write_text(
        "REVISION = 'mutated'\n"
    )
    _run("git", "add", "-A", cwd=tmp_path / "second")
    _run("git", "commit", "-q", "-m", "mutate 0002 migration", cwd=tmp_path / "second")

    assert _diff_frozen_paths(tmp_path / "second", baseline_sha_2) != ""


def test_new_migration_file_does_not_invalidate_the_guard(tmp_path: Path):
    """K (D99): adding a brand-new migration (e.g. A5's own
    `0003_a5_history_journal.py`) does not, by its mere existence,
    invalidate the historical guard — it is not one of the four frozen
    legacy Alembic files."""
    baseline_sha = _init_legacy_repo(tmp_path)

    (tmp_path / "services/engine/alembic/versions/0003_a5_history_journal.py").write_text(
        "REVISION = '0003_a5_history_journal'\n"
    )
    _run("git", "add", "-A", cwd=tmp_path)
    _run("git", "commit", "-q", "-m", "add A5 history migration", cwd=tmp_path)

    assert _diff_frozen_paths(tmp_path, baseline_sha) == ""


def test_new_migration_plus_frozen_legacy_migration_mutation_is_still_detected(tmp_path: Path):
    """L (D99): a new migration landing in the same commit as a mutation
    to a frozen legacy migration must still fail the guard."""
    baseline_sha = _init_legacy_repo(tmp_path)

    (tmp_path / "services/engine/alembic/versions/0003_a5_history_journal.py").write_text(
        "REVISION = '0003_a5_history_journal'\n"
    )
    (tmp_path / "services/engine/alembic/versions/0001_phase6_initial.py").write_text(
        "REVISION = 'mutated'\n"
    )
    _run("git", "add", "-A", cwd=tmp_path)
    _run("git", "commit", "-q", "-m", "new migration + frozen legacy mutation", cwd=tmp_path)

    assert _diff_frozen_paths(tmp_path, baseline_sha) != ""


def test_persistence_mutation_is_still_detected(tmp_path: Path):
    """M: `app/persistence/` remains fully frozen."""
    baseline_sha = _init_legacy_repo(tmp_path)

    (tmp_path / "services/engine/app/persistence/x.py").write_text("x = 2\n")
    _run("git", "add", "-A", cwd=tmp_path)
    _run("git", "commit", "-q", "-m", "mutate persistence", cwd=tmp_path)

    assert _diff_frozen_paths(tmp_path, baseline_sha) != ""
