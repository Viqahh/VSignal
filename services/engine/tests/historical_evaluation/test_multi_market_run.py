"""A10B5 multi-market integration: one run path, both asset families.

A tiny full-universe plan is impossible to build from real roots in a test,
so these use explicitly constructed plans over tiny sealed fixtures. What is
proved is the *orchestration*: that both families actually execute, that the
report and run identity describe what ran, and that COMPLETE stays out of
reach while the production lower-evidence cursor is missing.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path

import pytest

from app.historical_evaluation.aggregation import (
    CROSS_ASSET_TARGET_POLICY,
    CRYPTO_TARGET_LEVELS,
    CRYPTO_TARGET_POLICY,
)
from app.historical_evaluation.cross_asset_dataset import CROSS_ASSET_REPLAY_KEYS
from app.historical_evaluation.crypto_replay import (
    CRYPTO_ASSET_FAMILY,
    CRYPTO_CELLS,
    CRYPTO_SELECTIONS,
    CryptoExecutionUnit,
    crypto_observation_directory,
    crypto_window_bars,
)
from app.historical_evaluation.dataset import DatasetSeriesKey
from app.historical_evaluation.full_replay import (
    CROSS_ASSET_FAMILY,
    CRYPTO_ROOT_BLOCKER,
    LOWER_EVIDENCE_BLOCKER,
    REHEARSAL_STATUS,
    REPLAY_YEARS,
    REPLAYABILITY_BLOCKER,
    FullReplayError,
    FullReplayPreflight,
    PlannedUnit,
    accepted_selections,
    crypto_unit_path,
    run_full_replay,
    verify_full_replay_report,
)
from app.historical_evaluation.lower_evidence import (
    LOWER_EVIDENCE_CURSOR_VERSION,
)
from app.historical_evaluation.observations import (
    observation_header_path,
    read_sealed_shard,
)
from app.historical_evaluation.replay import (
    ReplaySelection,
    fixture_dataset_identity,
)
from app.multi_strategy.domain import StrategyFamily
from app.trading_modes.domain import TradingStyle

from .crypto_replay_helpers import persist as persist_crypto
from .crypto_replay_helpers import summary_for, volatile
from .replay_helpers import EURUSD_D1, fx_daily, persist

_IDENTITY = fixture_dataset_identity("a10b5-multi-market")
_YEAR = 2022
_CRYPTO_KEY = DatasetSeriesKey("BTCUSDT", "H1")
_W = crypto_window_bars("H1")
_CROSS_SELECTION = ReplaySelection(
    style=TradingStyle.SWING, requested_strategy=StrategyFamily.AUTO
)
_CRYPTO_SELECTION = ReplaySelection(
    style=TradingStyle.SCALPING, requested_strategy=StrategyFamily.AUTO
)
_CRYPTO_HASH = "a" * 64


def _roots(tmp_path: Path) -> tuple[Path, Path, list]:
    """Idempotent: a resume test calls this twice against the same roots."""
    cross = tmp_path / "cross"
    crypto = tmp_path / "crypto"
    candles = volatile(_W + 6)
    if not cross.exists():
        persist(cross, EURUSD_D1, fx_daily(70, start=date(2022, 10, 1)))
    if not crypto.exists():
        persist_crypto(crypto, _CRYPTO_KEY, candles)
    return cross, crypto, candles


def _plan(candles: list, *, with_crypto: bool = True) -> FullReplayPreflight:
    return FullReplayPreflight(
        identity=_IDENTITY,
        executions=((EURUSD_D1, _CROSS_SELECTION, _YEAR),),
        years=(_YEAR,),
        crypto_dataset_hash=_CRYPTO_HASH if with_crypto else None,
        crypto_executions=(
            ((_CRYPTO_KEY, _CRYPTO_SELECTION, _YEAR),) if with_crypto else ()
        ),
        crypto_summaries=(
            {"BTCUSDT/H1": summary_for(_CRYPTO_KEY, candles)} if with_crypto else {}
        ),
    )


def _run(tmp_path: Path, *, with_crypto: bool = True, label: str = "run"):
    cross, crypto, candles = _roots(tmp_path)
    return run_full_replay(
        cross,
        checkpoint_root=tmp_path / f"cp-{label}",
        report_path=tmp_path / f"report-{label}.json",
        observation_root=tmp_path / f"obs-{label}",
        crypto_root=crypto,
        preflight=_plan(candles, with_crypto=with_crypto),
    )


# -- execution --------------------------------------------------------------


def test_a_multi_market_plan_executes_both_families(tmp_path: Path) -> None:
    """The P1 finding: crypto must actually run, not just appear in metadata."""
    run = _run(tmp_path)
    families = {unit.asset_family for unit in run.units}
    assert families == {CROSS_ASSET_FAMILY, CRYPTO_ASSET_FAMILY}
    assert run.core["execution_units_declared"] == 2
    assert run.core["execution_units_completed"] == 2
    assert run.core["execution_units_declared_by_family"] == {
        CROSS_ASSET_FAMILY: 1,
        CRYPTO_ASSET_FAMILY: 1,
    }
    assert run.core["execution_units_completed_by_family"] == {
        CROSS_ASSET_FAMILY: 1,
        CRYPTO_ASSET_FAMILY: 1,
    }
    # Both target populations are present and separate.
    assert set(run.aggregate.eligible_by_policy) <= {
        CROSS_ASSET_TARGET_POLICY,
        CRYPTO_TARGET_POLICY,
    }
    assert CRYPTO_TARGET_POLICY in run.aggregate.eligible_by_policy


def test_both_families_seal_their_own_observation_shards(tmp_path: Path) -> None:
    run = _run(tmp_path, label="obs")
    assert all(unit.observation_digest is not None for unit in run.units)
    crypto_unit = next(unit for unit in run.units if unit.asset_family == CRYPTO_ASSET_FAMILY)
    sealed = read_sealed_shard(
        crypto_observation_directory(
            tmp_path / "obs-obs",
            CryptoExecutionUnit(
                dataset_hash=_CRYPTO_HASH,
                symbol="BTCUSDT",
                timeframe="H1",
                year=_YEAR,
                selection=_CRYPTO_SELECTION,
            ),
        ),
        _YEAR,
    )
    assert sealed is not None
    assert sealed.digest() == crypto_unit.observation_digest


def test_a_plan_declaring_crypto_requires_a_crypto_root(tmp_path: Path) -> None:
    cross, _, candles = _roots(tmp_path)
    with pytest.raises(FullReplayError, match="crypto_root"):
        run_full_replay(
            cross,
            checkpoint_root=tmp_path / "cp",
            report_path=tmp_path / "r.json",
            observation_root=tmp_path / "obs",
            preflight=_plan(candles),
        )


def test_a_cross_only_plan_is_not_the_full_universe(tmp_path: Path) -> None:
    run = _run(tmp_path, with_crypto=False, label="crossonly")
    assert run.core["structurally_full_universe"] is False
    assert "CRYPTO_DATASET_NOT_VERIFIED" in run.core["blockers"]
    assert run.core["execution_units_declared_by_family"][CRYPTO_ASSET_FAMILY] == 0
    # And no crypto version block appears in the identity of a run with none.
    assert "crypto" not in run.core["run_identity_inputs"]


# -- the full universe is validated structurally ---------------------------


def _full_plan(*, drop_crypto_cell: bool = False) -> FullReplayPreflight:
    crypto_cells = CRYPTO_CELLS[:-1] if drop_crypto_cell else CRYPTO_CELLS
    return FullReplayPreflight(
        identity=_IDENTITY,
        executions=tuple(
            (key, selection, year)
            for key in CROSS_ASSET_REPLAY_KEYS
            for selection in accepted_selections(key)
            for year in REPLAY_YEARS
        ),
        years=REPLAY_YEARS,
        crypto_dataset_hash=_CRYPTO_HASH,
        crypto_executions=tuple(
            (key, selection, year)
            for key in crypto_cells
            for selection in CRYPTO_SELECTIONS
            for year in REPLAY_YEARS
        ),
    )


def test_the_accepted_full_universe_validates(tmp_path: Path) -> None:
    plan = _full_plan()
    assert plan.is_structurally_full
    assert plan.is_production_window
    assert len(plan.canonical_units()) == 2886
    assert len(plan.executions) == 870
    assert len(plan.crypto_executions) == 2016
    summary = plan.summary()
    assert summary["total_units"] == 2886
    assert summary["cross_asset_units"] == 870
    # The distinction the rebaseline exists for.
    assert summary["sealed_cross_asset_cells"] == 31
    assert summary["replay_eligible_cross_asset_cells"] == 29
    assert summary["sealed_but_replay_ineligible"] == {
        "XAUUSD/H1": "REPLAY_SESSION_CONTINUITY_UNVERIFIED",
        "XAUUSD/M30": "REPLAY_SESSION_CONTINUITY_UNVERIFIED",
    }
    assert summary["crypto_units"] == 2016
    # Still not runnable: a hand-built plan carries no lower-evidence audit,
    # no measured replayability and no verified operational crypto root --
    # all three are established only by the real two-root preflight.
    assert plan.blockers() == (
        LOWER_EVIDENCE_BLOCKER,
        REPLAYABILITY_BLOCKER,
        CRYPTO_ROOT_BLOCKER,
    )
    assert plan.production_run_ready is False


def test_dropping_one_crypto_cell_fails_full_plan_validation() -> None:
    plan = _full_plan(drop_crypto_cell=True)
    assert not plan.is_structurally_full
    assert "CRYPTO_CELLS_INCOMPLETE" in plan.structural_shortfalls()
    # The count is derived from the declared list, so it shrinks honestly.
    assert len(plan.canonical_units()) == 2886 - 24 * len(REPLAY_YEARS)


def test_a_subset_year_plan_is_structurally_full_but_not_production() -> None:
    plan = FullReplayPreflight(
        identity=_IDENTITY,
        executions=tuple(
            (key, selection, 2022)
            for key in CROSS_ASSET_REPLAY_KEYS
            for selection in accepted_selections(key)
        ),
        years=(2022,),
        crypto_dataset_hash=_CRYPTO_HASH,
        crypto_executions=tuple(
            (key, selection, 2022)
            for key in CRYPTO_CELLS
            for selection in CRYPTO_SELECTIONS
        ),
    )
    assert plan.is_structurally_full
    assert not plan.is_production_window
    assert "NOT_THE_PRODUCTION_EVALUATION_WINDOW" in plan.blockers()


def test_reversed_enumeration_gives_the_same_canonical_plan() -> None:
    forward = _full_plan()
    reversed_plan = FullReplayPreflight(
        identity=forward.identity,
        executions=tuple(reversed(forward.executions)),
        years=forward.years,
        crypto_dataset_hash=forward.crypto_dataset_hash,
        crypto_executions=tuple(reversed(forward.crypto_executions)),
    )
    assert reversed_plan.plan_identity() == forward.plan_identity()
    assert reversed_plan.declared_units_digest() == forward.declared_units_digest()
    assert reversed_plan.canonical_units() == forward.canonical_units()


def test_the_canonical_order_is_family_then_symbol_then_selection() -> None:
    units = _full_plan().canonical_units()
    assert [unit.sort_key() for unit in units] == sorted(
        unit.sort_key() for unit in units
    )
    assert units[0].asset_family == CROSS_ASSET_FAMILY
    assert units[-1].asset_family == CRYPTO_ASSET_FAMILY


# -- COMPLETE safety --------------------------------------------------------


def _promote(report: Path, **overrides) -> None:
    stored = json.loads(report.read_text())
    core = dict(stored["core"])
    core.update(
        structurally_full_universe=True,
        production_evaluation_window=True,
        production_run_ready=True,
        blockers=[],
    )
    # Lower evidence is part of what COMPLETE means, so a hand-promoted
    # report must claim it too -- on the units as well as in the core.
    core["lower_evidence"] = {
        **core.get("lower_evidence", {}),
        "lower_evidence_cursor_version": LOWER_EVIDENCE_CURSOR_VERSION,
        "audited": True,
        "unopenable": [],
    }
    core["source_units"] = [
        {
            **unit,
            "source": {
                **unit["source"],
                "lower_evidence": {
                    **unit["source"].get("lower_evidence", {}),
                    "lower_evidence_cursor_version": LOWER_EVIDENCE_CURSOR_VERSION,
                },
            },
        }
        for unit in core["source_units"]
    ]
    core.update(overrides)
    stored["core"] = core
    stored["status"] = "COMPLETE"
    stored["report_hash"] = hashlib.sha256(
        json.dumps(core, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()
    report.write_text(json.dumps(stored))


def test_a_multi_market_run_still_cannot_seal_complete(tmp_path: Path) -> None:
    run = _run(tmp_path, label="safety")
    assert run.status == REHEARSAL_STATUS
    assert LOWER_EVIDENCE_BLOCKER in run.core["blockers"]
    with pytest.raises(FullReplayError, match="REHEARSAL"):
        verify_full_replay_report(run.report_path)


def test_a_cross_only_completion_cannot_verify_as_complete(tmp_path: Path) -> None:
    """930 of 2,946 must never read as a finished production run."""
    run = _run(tmp_path, label="partial")
    stored = json.loads(run.report_path.read_text())
    cross_only = [
        entry
        for entry in stored["core"]["source_units"]
        if entry["asset_family"] == CROSS_ASSET_FAMILY
    ]
    _promote(
        run.report_path,
        source_units=cross_only,
        execution_units_completed=1,
        execution_units_completed_by_family={
            CROSS_ASSET_FAMILY: 1,
            CRYPTO_ASSET_FAMILY: 0,
        },
    )
    with pytest.raises(FullReplayError, match="every declared execution unit"):
        verify_full_replay_report(run.report_path)


def test_a_crypto_only_completion_cannot_verify_as_complete(tmp_path: Path) -> None:
    run = _run(tmp_path, label="cryptoonly")
    stored = json.loads(run.report_path.read_text())
    crypto_only = [
        entry
        for entry in stored["core"]["source_units"]
        if entry["asset_family"] == CRYPTO_ASSET_FAMILY
    ]
    _promote(
        run.report_path,
        source_units=crypto_only,
        execution_units_completed=1,
        execution_units_completed_by_family={
            CROSS_ASSET_FAMILY: 0,
            CRYPTO_ASSET_FAMILY: 1,
        },
    )
    with pytest.raises(FullReplayError, match="every declared execution unit"):
        verify_full_replay_report(run.report_path)


def test_the_right_count_with_the_wrong_units_cannot_verify(tmp_path: Path) -> None:
    """Count equality is not enough: the identity set is bound."""
    run = _run(tmp_path, label="wrongids")
    _promote(run.report_path)
    verify_full_replay_report(run.report_path)

    stored = json.loads(run.report_path.read_text())
    units = [dict(entry) for entry in stored["core"]["source_units"]]
    units[0]["unit_id"] = units[0]["unit_id"].replace("EURUSD", "GBPUSD")
    _promote(run.report_path, source_units=units)
    with pytest.raises(FullReplayError, match="not the declared ones"):
        verify_full_replay_report(run.report_path)


# -- resume -----------------------------------------------------------------


def _crypto_unit() -> CryptoExecutionUnit:
    return CryptoExecutionUnit(
        dataset_hash=_CRYPTO_HASH,
        symbol="BTCUSDT",
        timeframe="H1",
        year=_YEAR,
        selection=_CRYPTO_SELECTION,
    )


def test_an_exact_crypto_unit_resumes_without_running_stage_a(
    tmp_path: Path, monkeypatch
) -> None:
    first = _run(tmp_path, label="resume")
    import app.historical_evaluation.full_replay as module

    calls: list[int] = []
    original = module.replay_crypto_unit
    monkeypatch.setattr(
        module,
        "replay_crypto_unit",
        lambda *a, **k: (calls.append(1), original(*a, **k))[1],
    )
    again = _run(tmp_path, label="resume")
    assert calls == []
    assert again.resumed_shards == 2
    assert again.report_hash == first.report_hash


def test_a_tampered_crypto_observation_shard_forces_a_replay(
    tmp_path: Path,
) -> None:
    first = _run(tmp_path, label="tamper")
    header = observation_header_path(
        crypto_observation_directory(tmp_path / "obs-tamper", _crypto_unit()), _YEAR
    )
    header.unlink()
    again = _run(tmp_path, label="tamper")
    assert again.resumed_shards == 1  # the cross-asset unit only
    assert again.report_hash == first.report_hash


def test_a_tampered_crypto_unit_seal_forces_a_replay(tmp_path: Path) -> None:
    _run(tmp_path, label="seal")
    path = crypto_unit_path(tmp_path / "cp-seal", _crypto_unit())
    stored = json.loads(path.read_text())
    stored["content"]["observation_count"] = 99
    path.write_text(json.dumps(stored))
    again = _run(tmp_path, label="seal")
    assert again.resumed_shards == 1


def test_a_changed_crypto_selection_does_not_resume(tmp_path: Path) -> None:
    _run(tmp_path, label="sel")
    cross, crypto, candles = _roots(tmp_path)
    other = ReplaySelection(
        style=TradingStyle.POSITION, requested_strategy=StrategyFamily.BREAKOUT
    )
    plan = FullReplayPreflight(
        identity=_IDENTITY,
        executions=(),
        years=(_YEAR,),
        crypto_dataset_hash=_CRYPTO_HASH,
        crypto_executions=((_CRYPTO_KEY, other, _YEAR),),
        crypto_summaries={"BTCUSDT/H1": summary_for(_CRYPTO_KEY, candles)},
    )
    run = run_full_replay(
        cross,
        checkpoint_root=tmp_path / "cp-sel",
        report_path=tmp_path / "report-sel2.json",
        observation_root=tmp_path / "obs-sel",
        crypto_root=crypto,
        preflight=plan,
    )
    assert run.resumed_shards == 0


# -- identity and report ----------------------------------------------------


def test_the_run_identity_changes_with_a_crypto_observation_digest(
    tmp_path: Path,
) -> None:
    first = _run(tmp_path, label="id1")
    cross, crypto, candles = _roots(tmp_path)
    # A different crypto series means different rows, so a different digest.
    other_candles = volatile(_W + 7, base=2000)
    persist_crypto(tmp_path / "crypto2", _CRYPTO_KEY, other_candles)
    plan = _plan(other_candles)
    second = run_full_replay(
        cross,
        checkpoint_root=tmp_path / "cp-id2",
        report_path=tmp_path / "report-id2.json",
        observation_root=tmp_path / "obs-id2",
        crypto_root=tmp_path / "crypto2",
        preflight=plan,
    )
    assert second.run_identity != first.run_identity


def test_the_report_names_both_selection_universes_and_policies(
    tmp_path: Path,
) -> None:
    core = _run(tmp_path, label="report").core
    universes = core["selection_universe"]
    assert set(universes) == {"cross_asset", "crypto"}
    assert universes["crypto"]["BTCUSDT/H1"]
    policies = core["target_policies"]
    assert policies[CROSS_ASSET_FAMILY]["target_policy"] == CROSS_ASSET_TARGET_POLICY
    assert policies[CRYPTO_ASSET_FAMILY]["target_policy"] == CRYPTO_TARGET_POLICY
    assert policies[CRYPTO_ASSET_FAMILY]["target_levels"] == list(CRYPTO_TARGET_LEVELS)
    assert "target_policy" not in core
    families = {entry["asset_family"] for entry in core["source_units"]}
    assert families == {CROSS_ASSET_FAMILY, CRYPTO_ASSET_FAMILY}
    # Crypto carries no faked cross-asset fields.
    crypto_entry = next(
        entry
        for entry in core["source_units"]
        if entry["asset_family"] == CRYPTO_ASSET_FAMILY
    )
    assert "series_hash" not in crypto_entry["source"]
    assert "checkpoint_digest" not in crypto_entry["source"]
    assert crypto_entry["source"]["dataset_hash"] == _CRYPTO_HASH


def test_the_run_identity_binds_both_verified_dataset_identities(
    tmp_path: Path,
) -> None:
    recorded = _run(tmp_path, label="bind").core["run_identity_inputs"]
    assert recorded["crypto"]["dataset_hash"] == _CRYPTO_HASH
    assert recorded["cross_asset"]["composite_hash"] == _IDENTITY.composite_hash
    assert recorded["crypto"]["risk_version"] == "risk-v0.3"
    assert recorded["crypto"]["target_policy"] == CRYPTO_TARGET_POLICY
    assert sorted(recorded["executed_families"]) == [
        CROSS_ASSET_FAMILY,
        CRYPTO_ASSET_FAMILY,
    ]


# -- operator verification --------------------------------------------------


def test_operator_verification_covers_both_families(tmp_path: Path) -> None:
    run = _run(tmp_path, label="verify")
    _promote(run.report_path)
    verify_full_replay_report(
        run.report_path,
        observation_root=tmp_path / "obs-verify",
        checkpoint_root=tmp_path / "cp-verify",
    )

    observation_header_path(
        crypto_observation_directory(tmp_path / "obs-verify", _crypto_unit()), _YEAR
    ).unlink()
    with pytest.raises(FullReplayError, match="observation shard is missing"):
        verify_full_replay_report(
            run.report_path,
            observation_root=tmp_path / "obs-verify",
            checkpoint_root=tmp_path / "cp-verify",
        )


def test_a_tampered_crypto_seal_fails_operator_verification(tmp_path: Path) -> None:
    run = _run(tmp_path, label="sealv")
    _promote(run.report_path)
    path = crypto_unit_path(tmp_path / "cp-sealv", _crypto_unit())
    stored = json.loads(path.read_text())
    stored["unit_digest"] = "0" * 64
    path.write_text(json.dumps(stored))
    with pytest.raises(FullReplayError, match="crypto unit seal"):
        verify_full_replay_report(
            run.report_path, checkpoint_root=tmp_path / "cp-sealv"
        )


def test_the_selection_namespace_is_not_truncated() -> None:
    from app.historical_evaluation.full_replay import selection_namespace

    assert len(selection_namespace(_CROSS_SELECTION)) == 64
    assert len(_crypto_unit().selection_namespace()) == 64
    assert len({selection_namespace(item) for item in CRYPTO_SELECTIONS}) == len(
        CRYPTO_SELECTIONS
    )


def test_a_planned_unit_identity_separates_the_families() -> None:
    cross = PlannedUnit(
        asset_family=CROSS_ASSET_FAMILY,
        dataset_identity="x" * 64,
        instrument="EURUSD",
        timeframe="D1",
        year=2022,
        selection=_CROSS_SELECTION,
    )
    crypto = PlannedUnit(
        asset_family=CRYPTO_ASSET_FAMILY,
        dataset_identity="x" * 64,
        instrument="EURUSD",
        timeframe="D1",
        year=2022,
        selection=_CROSS_SELECTION,
    )
    assert cross.canonical_id() != crypto.canonical_id()
    assert cross.canonical_id().startswith(CROSS_ASSET_FAMILY)
