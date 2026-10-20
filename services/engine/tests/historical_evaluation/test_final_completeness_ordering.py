"""The final COMPLETE gate must order completed units the way the plan declared.

``FullReplayPreflight.declared_units_digest`` hashes the plan in
``PlannedUnit.sort_key()`` order -- selection before year. A unit's
``canonical_id`` carries the year as a path segment and the selection only
as a trailing hash, so sorting the ID *string* orders year before selection.
Over the same identities the two orderings give different digests, and a
production run of 2,886 units was refused as "not the declared ones" while
being genuinely complete.

These tests use several years *and* several selections, because with a
single year or a single selection the two orderings coincide and the bug is
invisible.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from app.historical_evaluation.full_replay import (
    FullReplayError,
    FullReplayPreflight,
    _sha256_json,
    run_full_replay,
    verify_full_replay_report,
)
from app.historical_evaluation.replay import (
    ReplaySelection,
    default_selection,
    fixture_dataset_identity,
)
from app.multi_strategy.domain import StrategyFamily
from app.trading_modes.domain import TradingStyle

from .replay_helpers import EURUSD_D1, fx_daily, persist
from .test_full_replay import _promote

_IDENTITY = fixture_dataset_identity("a10b5-ordering")
_YEARS = (2022, 2023)
#: Two accepted selections over the same cell. Their selection namespaces are
#: hashes, so their lexicographic order is unrelated to (style, strategy).
_SELECTIONS = (
    default_selection(EURUSD_D1),
    ReplaySelection(
        style=TradingStyle.POSITION, requested_strategy=StrategyFamily.TREND_FOLLOWING
    ),
)


def _root(tmp_path: Path) -> Path:
    """Two full calendar years of D1 bars, so both years replay."""
    root = tmp_path / "dataset"
    persist(root, EURUSD_D1, fx_daily(560, start=date(2022, 1, 3)))
    return root


def _plan() -> FullReplayPreflight:
    return FullReplayPreflight(
        identity=_IDENTITY,
        executions=tuple(
            (EURUSD_D1, selection, year)
            for year in _YEARS
            for selection in _SELECTIONS
        ),
        years=_YEARS,
    )


def _run(tmp_path: Path):
    plan = _plan()
    assert len(plan.canonical_units()) == len(_YEARS) * len(_SELECTIONS) == 4
    return plan, run_full_replay(
        _root(tmp_path),
        checkpoint_root=tmp_path / "checkpoints",
        report_path=tmp_path / "report.json",
        observation_root=tmp_path / "observations",
        preflight=plan,
    )


def test_this_fixture_actually_separates_the_two_orderings() -> None:
    """Without this, the regressions below would pass under the old bug."""
    units = _plan().canonical_units()
    canonical = [unit.canonical_id() for unit in units]
    assert canonical == [
        unit.canonical_id() for unit in sorted(units, key=lambda u: u.sort_key())
    ]
    assert canonical != sorted(canonical)
    assert _sha256_json(canonical) != _sha256_json(sorted(canonical))


def test_a_complete_multi_year_multi_selection_run_is_accepted(
    tmp_path: Path,
) -> None:
    plan, run = _run(tmp_path)
    core = run.core

    # The report seals the units in the declared canonical order, so hashing
    # them exactly as listed reproduces the declared digest.
    listed = [unit["unit_id"] for unit in core["source_units"]]
    assert listed == [unit.canonical_id() for unit in plan.canonical_units()]
    assert _sha256_json(listed) == plan.declared_units_digest()
    assert core["completed_units_digest"] == plan.declared_units_digest()
    # ...and the old lexicographic digest genuinely does not.
    assert _sha256_json(sorted(listed)) != plan.declared_units_digest()

    _promote(run.report_path)
    verify_full_replay_report(run.report_path)


def test_a_reordered_unit_list_is_refused(tmp_path: Path) -> None:
    """The gate binds the declared order, not merely the declared set."""
    _, run = _run(tmp_path)
    _promote(run.report_path)
    stored = json.loads(run.report_path.read_text())
    units = list(stored["core"]["source_units"])
    _promote(run.report_path, source_units=sorted(units, key=lambda u: u["unit_id"]))
    with pytest.raises(FullReplayError, match="not the declared ones"):
        verify_full_replay_report(run.report_path)


def test_a_substituted_unit_is_still_refused(tmp_path: Path) -> None:
    _, run = _run(tmp_path)
    _promote(run.report_path)
    stored = json.loads(run.report_path.read_text())
    units = list(stored["core"]["source_units"])
    # Same count, no duplicate ID, one identity replaced: only the digest
    # can catch this.
    units[1] = {**units[1], "unit_id": units[1]["unit_id"] + "-substituted"}
    _promote(run.report_path, source_units=units)
    with pytest.raises(FullReplayError, match="not the declared ones"):
        verify_full_replay_report(run.report_path)


def test_a_missing_unit_is_still_refused(tmp_path: Path) -> None:
    _, run = _run(tmp_path)
    _promote(run.report_path)
    stored = json.loads(run.report_path.read_text())
    units = list(stored["core"]["source_units"])
    _promote(run.report_path, source_units=units[:-1])
    with pytest.raises(FullReplayError):
        verify_full_replay_report(run.report_path)


def test_a_duplicated_unit_is_still_refused(tmp_path: Path) -> None:
    _, run = _run(tmp_path)
    _promote(run.report_path)
    stored = json.loads(run.report_path.read_text())
    units = list(stored["core"]["source_units"])
    _promote(run.report_path, source_units=[*units[:-1], dict(units[0])])
    with pytest.raises(FullReplayError, match="more than once"):
        verify_full_replay_report(run.report_path)
