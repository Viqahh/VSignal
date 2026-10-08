"""A10B5 multi-process execution: acceleration that cannot move a result.

The acceptance question is not "does it go faster" but "is the artifact the
same". Every test here compares a `--workers 4` run against a `--workers 1`
baseline over the *same* fixtures and demands exact equality of the things
that carry scientific meaning: unit identities, observation counts and
content hashes, sealed shard digests, aggregate payloads, unit digests,
reconciliation, target counters, the report payload and the report hash.

Scheduling is deliberately outside the evaluation identity. If adding
workers moved the report hash, that would be the design being wrong, not the
test.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from app.historical_evaluation.crypto_replay import (
    CRYPTO_ASSET_FAMILY,
    CryptoExecutionUnit,
    crypto_observation_directory,
    crypto_window_bars,
)
from app.historical_evaluation.dataset import DatasetSeriesKey
from app.historical_evaluation.full_replay import (
    MAX_WORKERS,
    FullReplayError,
    FullReplayPreflight,
    aggregate_unit_path,
    crypto_unit_path,
    observation_shard_directory,
    run_full_replay,
    selection_namespace,
)
from app.historical_evaluation.observations import (
    iter_sealed_observations,
    observation_data_path,
    read_sealed_shard,
)
from app.historical_evaluation.replay import (
    ReplaySelection,
    ReplayShard,
    fixture_dataset_identity,
)
from app.multi_strategy.domain import StrategyFamily
from app.trading_modes.domain import TradingStyle

from .crypto_replay_helpers import persist as persist_crypto
from .crypto_replay_helpers import summary_for, volatile
from .replay_helpers import EURUSD_D1, EURUSD_H1, fx_daily, fx_hourly, persist

_IDENTITY = fixture_dataset_identity("a10b5-parallel")
_YEAR = 2022
_CRYPTO_H1 = DatasetSeriesKey("BTCUSDT", "H1")
_CRYPTO_M1 = DatasetSeriesKey("BTCUSDT", "M1")
_WH1 = crypto_window_bars("H1")
_WM1 = crypto_window_bars("M1")

#: A subset that spans every axis the review asked for: both families, M1 and
#: a higher timeframe, AUTO, a manual technical family, and manual NEWS.
_AUTO = ReplaySelection(
    style=TradingStyle.SWING, requested_strategy=StrategyFamily.AUTO
)
_TECHNICAL = ReplaySelection(
    style=TradingStyle.SWING, requested_strategy=StrategyFamily.TREND_FOLLOWING
)
_NEWS = ReplaySelection(
    style=TradingStyle.SCALPING, requested_strategy=StrategyFamily.NEWS
)
_CRYPTO_AUTO = ReplaySelection(
    style=TradingStyle.SCALPING, requested_strategy=StrategyFamily.AUTO
)


def _zero_volume(candles: list, index: int) -> list:
    """One genuine no-trade candle, as the exchange really returned."""
    from decimal import Decimal

    out = list(candles)
    out[index] = out[index].model_copy(
        update={"volume": Decimal("0"), "quote_volume": Decimal("0")}
    )
    return out


def _roots(tmp_path: Path) -> tuple[Path, Path, dict]:
    """One pair of sealed fixture roots, shared by every run in a test."""
    cross = tmp_path / "cross"
    crypto = tmp_path / "crypto"
    series = {}
    if not cross.exists():
        persist(cross, EURUSD_D1, fx_daily(70))
        persist(cross, EURUSD_H1, fx_hourly(70))
    if not crypto.exists():
        series["h1"] = volatile(_WH1 + 6)
        # The production shape: a no-trade candle inside an M1 series, which
        # is where the zero-volume ANALYSIS_UNAVAILABLE disposition fires.
        series["m1"] = _zero_volume(volatile(_WM1 + 6, timeframe="M1"), _WM1 + 1)
        persist_crypto(crypto, _CRYPTO_H1, series["h1"])
        persist_crypto(crypto, _CRYPTO_M1, series["m1"])
    return cross, crypto, series


def _plan(series: dict) -> FullReplayPreflight:
    return FullReplayPreflight(
        identity=_IDENTITY,
        executions=tuple(
            (key, selection, _YEAR)
            for key in (EURUSD_D1, EURUSD_H1)
            for selection in (_AUTO, _TECHNICAL)
        ),
        years=(_YEAR,),
        crypto_dataset_hash="a" * 64,
        crypto_executions=tuple(
            (key, selection, _YEAR)
            for key in (_CRYPTO_H1, _CRYPTO_M1)
            for selection in (_CRYPTO_AUTO, _NEWS)
        ),
        crypto_summaries={
            "BTCUSDT/H1": summary_for(_CRYPTO_H1, series["h1"]),
            "BTCUSDT/M1": summary_for(_CRYPTO_M1, series["m1"]),
        },
    )


def _run(tmp_path: Path, label: str, *, workers: int, series: dict, cross, crypto):
    out = tmp_path / label
    return run_full_replay(
        cross,
        checkpoint_root=out / "checkpoints",
        report_path=out / "report.json",
        observation_root=out / "observations",
        crypto_root=crypto,
        preflight=_plan(series),
        workers=workers,
    )


# -- the subset really does span every axis --------------------------------


def test_the_equivalence_subset_spans_both_families_and_every_axis(
    tmp_path: Path,
) -> None:
    cross, crypto, series = _roots(tmp_path)
    units = _plan(series).canonical_units()
    assert len(units) == 8
    assert {unit.asset_family for unit in units} == {
        "CROSS_ASSET",
        CRYPTO_ASSET_FAMILY,
    }
    assert {unit.timeframe for unit in units} == {"D1", "H1", "M1"}
    assert {unit.selection.requested_strategy for unit in units} == {
        StrategyFamily.AUTO,
        StrategyFamily.TREND_FOLLOWING,
        StrategyFamily.NEWS,
    }
    # And the M1 crypto series genuinely carries the zero-volume shape.
    assert any(candle.volume == 0 for candle in series["m1"])


# -- the acceptance gate: serial vs parallel -------------------------------


def _unit_facts(run) -> dict[str, dict[str, object]]:
    """Everything about a unit that carries meaning, keyed by identity."""
    return {
        unit.unit_id: {
            "selection": unit.unit.selection.identity(),
            "asset_family": unit.asset_family,
            "observation_count": unit.observation_count,
            "observation_digest": unit.observation_digest,
            "unit_digest": unit.digest(),
            "source": dict(unit.source),
            "aggregate": unit.aggregate.payload(),
        }
        for unit in run.units
    }


@pytest.mark.parametrize("workers", [2, 4])
def test_parallel_units_are_identical_to_serial(tmp_path: Path, workers: int) -> None:
    cross, crypto, series = _roots(tmp_path)
    serial = _run(tmp_path, "serial", workers=1, series=series, cross=cross, crypto=crypto)
    parallel = _run(
        tmp_path, f"par{workers}", workers=workers, series=series, cross=cross, crypto=crypto
    )
    assert _unit_facts(serial) == _unit_facts(parallel)
    assert len(serial.units) == len(parallel.units) == 8
    assert serial.resumed_shards == parallel.resumed_shards == 0


@pytest.mark.parametrize("workers", [2, 4])
def test_the_report_payload_and_hash_do_not_depend_on_scheduling(
    tmp_path: Path, workers: int
) -> None:
    """Scheduling is outside the evaluation identity, by design."""
    cross, crypto, series = _roots(tmp_path)
    serial = _run(tmp_path, "serial", workers=1, series=series, cross=cross, crypto=crypto)
    parallel = _run(
        tmp_path, f"par{workers}", workers=workers, series=series, cross=cross, crypto=crypto
    )
    assert parallel.aggregate.payload() == serial.aggregate.payload()
    assert parallel.reconciliation == serial.reconciliation
    assert parallel.core["targets"] == serial.core["targets"]
    assert parallel.core["target_breakdowns"] == serial.core["target_breakdowns"]
    assert parallel.core["breakdowns"] == serial.core["breakdowns"]
    assert parallel.core["counts"] == serial.core["counts"]
    assert parallel.core["slot_counts"] == serial.core["slot_counts"]
    assert parallel.core["metrics"] == serial.core["metrics"]
    assert parallel.core["source_units"] == serial.core["source_units"]
    assert parallel.core == serial.core
    assert parallel.run_identity == serial.run_identity
    assert parallel.report_hash == serial.report_hash
    # And no worker count leaked into the sealed report.
    assert "worker" not in json.dumps(serial.core).lower()


def test_the_sealed_bytes_are_identical_on_disk(tmp_path: Path) -> None:
    """Not just the in-memory objects: the artifacts themselves."""
    cross, crypto, series = _roots(tmp_path)
    serial = _run(tmp_path, "serial", workers=1, series=series, cross=cross, crypto=crypto)
    parallel = _run(tmp_path, "par4", workers=4, series=series, cross=cross, crypto=crypto)
    for run, label in ((serial, "serial"), (parallel, "par4")):
        del run
        assert (tmp_path / label / "report.json").exists()
    serial_report = json.loads((tmp_path / "serial" / "report.json").read_text())
    parallel_report = json.loads((tmp_path / "par4" / "report.json").read_text())
    assert serial_report == parallel_report

    for selection in (_AUTO, _TECHNICAL):
        for key in (EURUSD_D1, EURUSD_H1):
            rows = []
            for label in ("serial", "par4"):
                path = observation_data_path(
                    observation_shard_directory(
                        tmp_path / label / "observations", selection, key
                    ),
                    _YEAR,
                )
                rows.append(path.read_bytes())
            assert rows[0] == rows[1], f"{key.instrument}/{key.timeframe}"
    for selection in (_CRYPTO_AUTO, _NEWS):
        for key in (_CRYPTO_H1, _CRYPTO_M1):
            unit = CryptoExecutionUnit(
                dataset_hash="a" * 64,
                symbol=key.symbol,
                timeframe=key.timeframe,
                year=_YEAR,
                selection=selection,
            )
            rows = []
            for label in ("serial", "par4"):
                path = observation_data_path(
                    crypto_observation_directory(
                        tmp_path / label / "observations", unit
                    ),
                    _YEAR,
                )
                rows.append(path.read_bytes())
            assert rows[0] == rows[1], f"{key.symbol}/{key.timeframe}"


def test_every_sealed_shard_reverifies_after_a_parallel_run(tmp_path: Path) -> None:
    cross, crypto, series = _roots(tmp_path)
    run = _run(tmp_path, "par4", workers=4, series=series, cross=cross, crypto=crypto)
    headers = sorted((tmp_path / "par4" / "observations").glob("**/*.observations.json"))
    assert len(headers) == len(run.units) == 8
    rows = 0
    for header in headers:
        shard = read_sealed_shard(header.parent, _YEAR)
        assert shard is not None, header
        rows += shard.observation_count
        assert len(list(iter_sealed_observations(shard))) == shard.observation_count
    assert rows == run.core["observation_count"]


# -- exactly one writer per unit -------------------------------------------


def test_each_unit_is_sealed_exactly_once(tmp_path: Path) -> None:
    """One task per unit, so one process ever writes it."""
    cross, crypto, series = _roots(tmp_path)
    run = _run(tmp_path, "par4", workers=4, series=series, cross=cross, crypto=crypto)
    identifiers = [unit.unit_id for unit in run.units]
    assert len(set(identifiers)) == len(identifiers) == 8
    seals = sorted(
        (tmp_path / "par4" / "checkpoints").glob("**/*.aggregate.json")
    )
    assert len(seals) == 8
    # No temporary file survived, in either tree.
    assert not list((tmp_path / "par4").glob("**/*.tmp"))


def test_unit_paths_cannot_collide_across_the_declared_subset(series=None) -> None:
    """Family, selection digest, instrument, timeframe and year all separate."""
    checkpoints = Path("/tmp/does-not-need-to-exist")
    cross_paths = {
        aggregate_unit_path(
            checkpoints,
            ReplayShard(
                composite_hash=_IDENTITY.composite_hash,
                instrument=key.instrument,
                timeframe=key.timeframe,
                year=_YEAR,
            ),
            selection,
        )
        for key in (EURUSD_D1, EURUSD_H1)
        for selection in (_AUTO, _TECHNICAL)
    }
    crypto_paths = {
        crypto_unit_path(
            checkpoints,
            CryptoExecutionUnit(
                dataset_hash="a" * 64,
                symbol=key.symbol,
                timeframe=key.timeframe,
                year=_YEAR,
                selection=selection,
            ),
        )
        for key in (_CRYPTO_H1, _CRYPTO_M1)
        for selection in (_CRYPTO_AUTO, _NEWS)
    }
    assert len(cross_paths) == 4
    assert len(crypto_paths) == 4
    assert not (cross_paths & crypto_paths)
    assert selection_namespace(_AUTO) != selection_namespace(_TECHNICAL)


# -- process-local state ---------------------------------------------------


def test_each_worker_builds_its_own_cursor_and_cache() -> None:
    """The runner owns the only mutable state, and a worker resets it."""
    from app.historical_evaluation import full_replay as module

    runner = module._UnitRunner(
        root=Path("/x"),
        crypto_root=None,
        plan=FullReplayPreflight(identity=_IDENTITY, executions=(), years=(_YEAR,)),
        checkpoint_root=Path("/x"),
        observation_root=None,
        lower_evidence=None,
        series_hashes={EURUSD_D1: "inherited"},
    )
    module._worker_init(runner)
    assert module._WORKER is runner
    # A verification this process did not perform is not trusted.
    assert runner.series_hashes == {}
    # And the cursor factory is reached per unit, never shared.
    assert module._cursor_for(None, _plan_unit()) is None


def _plan_unit():
    from app.historical_evaluation.full_replay import CROSS_ASSET_FAMILY, PlannedUnit

    return PlannedUnit(
        asset_family=CROSS_ASSET_FAMILY,
        dataset_identity=_IDENTITY.composite_hash,
        instrument="EURUSD",
        timeframe="D1",
        year=_YEAR,
        selection=_AUTO,
    )


# -- resume ----------------------------------------------------------------


def test_a_parallel_run_reuses_what_a_parallel_run_sealed(tmp_path: Path) -> None:
    cross, crypto, series = _roots(tmp_path)
    first = _run(tmp_path, "resume", workers=4, series=series, cross=cross, crypto=crypto)
    assert first.resumed_shards == 0
    again = run_full_replay(
        cross,
        checkpoint_root=tmp_path / "resume" / "checkpoints",
        report_path=tmp_path / "resume" / "report2.json",
        observation_root=tmp_path / "resume" / "observations",
        crypto_root=crypto,
        preflight=_plan(series),
        workers=4,
    )
    assert again.resumed_shards == 8, "every sealed unit must be reused"
    assert again.report_hash == first.report_hash
    assert _unit_facts(again) == _unit_facts(first)


def test_a_partial_parallel_run_resumes_to_the_serial_baseline(
    tmp_path: Path,
) -> None:
    """Produce part of the set, relaunch, and land on the clean baseline."""
    cross, crypto, series = _roots(tmp_path)
    baseline = _run(
        tmp_path, "baseline", workers=1, series=series, cross=cross, crypto=crypto
    )
    plan = _plan(series)
    partial_plan = replace(
        plan,
        executions=plan.executions[:2],
        crypto_executions=plan.crypto_executions[:1],
    )
    out = tmp_path / "partial"
    partial = run_full_replay(
        cross,
        checkpoint_root=out / "checkpoints",
        report_path=out / "report.json",
        observation_root=out / "observations",
        crypto_root=crypto,
        preflight=partial_plan,
        workers=4,
    )
    assert len(partial.units) == 3
    assert partial.resumed_shards == 0

    finished = run_full_replay(
        cross,
        checkpoint_root=out / "checkpoints",
        report_path=out / "report2.json",
        observation_root=out / "observations",
        crypto_root=crypto,
        preflight=plan,
        workers=4,
    )
    assert finished.resumed_shards == 3, "only the missing units may execute"
    assert len(finished.units) == 8
    assert finished.report_hash == baseline.report_hash
    assert _unit_facts(finished) == _unit_facts(baseline)


# -- failure is closed -----------------------------------------------------


def test_a_worker_failure_seals_no_report_and_leaves_resumable_units(
    tmp_path: Path,
) -> None:
    """One unit's series is removed after the plan is built, so its worker
    raises. The run must fail, write no report, and leave what succeeded."""
    cross, crypto, series = _roots(tmp_path)
    out = tmp_path / "fail"
    plan = _plan(series)
    # A declared crypto cell with no verified summary: `_run_crypto_unit`
    # refuses it, inside a worker.
    broken = replace(plan, crypto_summaries={"BTCUSDT/H1": plan.crypto_summaries["BTCUSDT/H1"]})
    with pytest.raises(FullReplayError, match="no verified crypto series summary"):
        run_full_replay(
            cross,
            checkpoint_root=out / "checkpoints",
            report_path=out / "report.json",
            observation_root=out / "observations",
            crypto_root=crypto,
            preflight=broken,
            workers=4,
        )
    assert not (out / "report.json").exists(), "no COMPLETE report may be written"

    # Contract A: the parent survived and owns the pool, so it finished the
    # cleanup the terminated workers could not. **Zero** replay-owned
    # temporaries may remain once control is back here.
    assert not list(out.glob("**/*.tmp")), "the parent must clean up after a managed failure"

    # And every shard that did seal still re-verifies.
    sealed = list((out / "observations").glob("**/*.observations.json"))
    for header in sealed:
        year = int(header.name.split(".")[0])
        assert read_sealed_shard(header.parent, year) is not None

    # And the run resumes: the units that did seal are reused.
    finished = run_full_replay(
        cross,
        checkpoint_root=out / "checkpoints",
        report_path=out / "report.json",
        observation_root=out / "observations",
        crypto_root=crypto,
        preflight=plan,
        workers=4,
    )
    assert finished.resumed_shards > 0
    assert len(finished.units) == 8
    assert not list(out.glob("**/*.tmp"))
    baseline = _run(
        tmp_path, "baseline", workers=1, series=series, cross=cross, crypto=crypto
    )
    assert finished.report_hash == baseline.report_hash


# -- the knob itself -------------------------------------------------------


@pytest.mark.parametrize("workers", [0, -1, MAX_WORKERS + 1, 99])
def test_an_unreasonable_worker_count_is_refused(
    tmp_path: Path, workers: int
) -> None:
    cross, crypto, series = _roots(tmp_path)
    with pytest.raises(FullReplayError, match="workers must be between"):
        _run(tmp_path, "bad", workers=workers, series=series, cross=cross, crypto=crypto)


def test_the_default_is_one_worker_so_nothing_changes_unless_asked() -> None:
    import inspect

    signature = inspect.signature(run_full_replay)
    assert signature.parameters["workers"].default == 1
    assert MAX_WORKERS == 8


def test_the_operator_cli_defaults_to_one_worker_and_caps_the_rest() -> None:
    source = (Path(__file__).resolve().parents[2] / "scripts" / "replay_a10b5_full.py").read_text()
    assert '"--workers", type=int, default=1' in source
    assert "choices=range(1, MAX_WORKERS + 1)" in source


# -- contract A: managed worker failure, parent-side cleanup ---------------


def _broken_plan(series: dict):
    """A plan whose BTCUSDT/M1 units have no verified summary, so their
    worker raises inside `_run_crypto_unit` while the parent survives."""
    plan = _plan(series)
    return replace(
        plan, crypto_summaries={"BTCUSDT/H1": plan.crypto_summaries["BTCUSDT/H1"]}
    )


@pytest.mark.parametrize("attempt", range(10))
def test_managed_worker_failure_leaves_zero_temporaries(
    tmp_path: Path, attempt: int
) -> None:
    """Repeated because this is a race: the pool terminates siblings that may
    be mid-write, and the parent must still come back to a clean tree."""
    cross, crypto, series = _roots(tmp_path)
    out = tmp_path / f"fail{attempt}"
    with pytest.raises(FullReplayError, match="no verified crypto series summary"):
        run_full_replay(
            cross,
            checkpoint_root=out / "checkpoints",
            report_path=out / "report.json",
            observation_root=out / "observations",
            crypto_root=crypto,
            preflight=_broken_plan(series),
            workers=4,
        )
    assert not (out / "report.json").exists()
    assert not list(out.glob("**/*.tmp")), sorted(
        str(p.relative_to(out)) for p in out.glob("**/*.tmp")
    )
    for header in (out / "observations").glob("**/*.observations.json"):
        year = int(header.name.split(".")[0])
        assert read_sealed_shard(header.parent, year) is not None


def test_cleanup_runs_only_after_every_worker_is_joined(monkeypatch) -> None:
    """Cleaning before the join would race a live writer, so the order is
    asserted rather than assumed."""
    from app.historical_evaluation import full_replay as module

    order: list[str] = []

    class _Pool:
        def __init__(self, *args, **kwargs):
            pass

        def imap_unordered(self, *args, **kwargs):
            raise RuntimeError("worker exploded")

        def terminate(self):
            order.append("terminate")

        def join(self):
            order.append("join")

        def close(self):  # pragma: no cover - not reached on this path
            order.append("close")

    class _Context:
        def Pool(self, *args, **kwargs):  # noqa: N802 - mirrors the real API
            return _Pool()

    monkeypatch.setattr(module.multiprocessing, "get_context", lambda name: _Context())
    monkeypatch.setattr(
        module,
        "_remove_abandoned_temporaries",
        lambda *a, **k: order.append("cleanup") or 0,
    )
    runner = module._UnitRunner(
        root=Path("/x"),
        crypto_root=None,
        plan=FullReplayPreflight(identity=_IDENTITY, executions=(), years=(_YEAR,)),
        checkpoint_root=Path("/x"),
        observation_root=None,
        lower_evidence=None,
    )
    with pytest.raises(RuntimeError, match="worker exploded"):
        module._execute_units(
            runner, [_plan_unit()], workers=4, progress=None
        )
    assert order == ["terminate", "join", "cleanup"]


def test_cleanup_only_ever_names_derived_temporary_paths(tmp_path: Path) -> None:
    """No glob, no directory removal: only `.tmp` siblings of declared units."""
    from app.historical_evaluation import full_replay as module

    cross, crypto, series = _roots(tmp_path)
    units = _plan(series).canonical_units()
    for planned in units:
        paths = module._unit_temporaries(
            planned,
            checkpoint_root=tmp_path / "cp",
            observation_root=tmp_path / "obs",
        )
        assert paths
        for path in paths:
            assert path.name.endswith(".tmp"), path
            assert not path.name.endswith(".json") , path
    # Crypto units have no A10B4 checkpoint, cross-asset ones do.
    crypto_paths = module._unit_temporaries(
        next(u for u in units if u.is_crypto),
        checkpoint_root=tmp_path / "cp",
        observation_root=tmp_path / "obs",
    )
    cross_paths = module._unit_temporaries(
        next(u for u in units if not u.is_crypto),
        checkpoint_root=tmp_path / "cp",
        observation_root=tmp_path / "obs",
    )
    assert len(crypto_paths) == 3  # unit seal + header + ndjson
    assert len(cross_paths) == 4  # aggregate + B4 checkpoint + header + ndjson
    assert any(p.name.endswith(".observations.ndjson.tmp") for p in crypto_paths)
    assert any(p.name.endswith(".observations.ndjson.tmp") for p in cross_paths)


def test_cleanup_never_deletes_a_sealed_artifact(tmp_path: Path) -> None:
    """A valid run's artifacts survive a cleanup pass over the same units."""
    from app.historical_evaluation import full_replay as module

    cross, crypto, series = _roots(tmp_path)
    run = _run(tmp_path, "keep", workers=4, series=series, cross=cross, crypto=crypto)
    out = tmp_path / "keep"
    before = {
        path: path.read_bytes()
        for path in sorted(out.glob("**/*"))
        if path.is_file()
    }
    assert before
    assert len(run.units) == 8
    removed = module._remove_abandoned_temporaries(
        _plan(series).canonical_units(),
        checkpoint_root=out / "checkpoints",
        observation_root=out / "observations",
    )
    assert removed == 0, "there was nothing stale to remove"
    after = {
        path: path.read_bytes()
        for path in sorted(out.glob("**/*"))
        if path.is_file()
    }
    assert after == before


# -- contract B: a stale temporary found after a whole-process crash ------


def test_a_stale_orphan_from_a_crash_is_unreadable_and_superseded(
    tmp_path: Path,
) -> None:
    """Separate contract: nothing could have cleaned up after power loss, so
    a pre-existing temporary must be inert and safely superseded."""
    cross, crypto, series = _roots(tmp_path)
    out = tmp_path / "crash"
    plan = _plan(series)
    # A valid partial run first, so there are real seals beside the orphan.
    partial = replace(
        plan,
        executions=plan.executions[:2],
        crypto_executions=plan.crypto_executions[:1],
    )
    run_full_replay(
        cross,
        checkpoint_root=out / "checkpoints",
        report_path=out / "partial.json",
        observation_root=out / "observations",
        crypto_root=crypto,
        preflight=partial,
        workers=4,
    )
    sealed_before = {
        path: path.read_bytes()
        for path in sorted(out.glob("**/*"))
        if path.is_file()
    }

    # Now forge the crash artifact: a half-written NDJSON temporary for a
    # unit that never sealed, with no completion header beside it.
    missing = next(
        unit for unit in plan.canonical_units()
        if unit.is_crypto and unit.timeframe == "M1"
    )
    unit = CryptoExecutionUnit(
        dataset_hash=missing.dataset_identity,
        symbol=missing.instrument,
        timeframe=missing.timeframe,
        year=missing.year,
        selection=missing.selection,
    )
    directory = crypto_observation_directory(out / "observations", unit)
    directory.mkdir(parents=True, exist_ok=True)
    orphan = directory / f"{missing.year}.observations.ndjson.tmp"
    orphan.write_text('{"truncated": true}\n' * 3, encoding="utf-8")
    assert orphan.exists()
    # Unreadable as a unit: the header is the completion marker and absent.
    assert not (directory / f"{missing.year}.observations.json").exists()
    assert read_sealed_shard(directory, missing.year) is None

    finished = run_full_replay(
        cross,
        checkpoint_root=out / "checkpoints",
        report_path=out / "report.json",
        observation_root=out / "observations",
        crypto_root=crypto,
        preflight=plan,
        workers=4,
    )
    # Superseded, not appended to, and no orphan survives completion.
    assert not orphan.exists()
    assert not list(out.glob("**/*.tmp"))
    shard = read_sealed_shard(directory, missing.year)
    assert shard is not None
    assert len(list(iter_sealed_observations(shard))) == shard.observation_count

    # The seals that existed beside it are byte-identical.
    for path, payload in sealed_before.items():
        if path.name.endswith("partial.json"):
            continue
        assert path.read_bytes() == payload, path

    baseline = _run(
        tmp_path, "crashbase", workers=1, series=series, cross=cross, crypto=crypto
    )
    assert finished.report_hash == baseline.report_hash


def test_a_successful_parallel_run_leaves_zero_temporaries(tmp_path: Path) -> None:
    cross, crypto, series = _roots(tmp_path)
    _run(tmp_path, "clean4", workers=4, series=series, cross=cross, crypto=crypto)
    assert not list((tmp_path / "clean4").glob("**/*.tmp"))


def test_a_serial_run_is_unchanged_and_leaves_zero_temporaries(
    tmp_path: Path,
) -> None:
    """workers=1 never creates a pool, so nothing about it moved."""
    cross, crypto, series = _roots(tmp_path)
    run = _run(tmp_path, "clean1", workers=1, series=series, cross=cross, crypto=crypto)
    assert not list((tmp_path / "clean1").glob("**/*.tmp"))
    assert len(run.units) == 8


def test_the_cleanup_removes_a_present_temporary_and_nothing_else(
    tmp_path: Path,
) -> None:
    """Deterministic unit proof of the mechanism, not a timing hope."""
    from app.historical_evaluation import full_replay as module

    cross, crypto, series = _roots(tmp_path)
    out = tmp_path / "mech"
    units = _plan(series).canonical_units()
    planted = []
    for planned in units:
        for path in module._unit_temporaries(
            planned,
            checkpoint_root=out / "checkpoints",
            observation_root=out / "observations",
        ):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("partial", encoding="utf-8")
            planted.append(path)
    # A sealed-looking neighbour beside each temporary, to prove it survives.
    bystanders = []
    for path in planted:
        final = path.with_name(path.name[: -len(".tmp")])
        final.write_text("sealed", encoding="utf-8")
        bystanders.append(final)

    removed = module._remove_abandoned_temporaries(
        units,
        checkpoint_root=out / "checkpoints",
        observation_root=out / "observations",
    )
    assert removed == len(planted) > 0
    assert not any(path.exists() for path in planted)
    assert all(path.read_text() == "sealed" for path in bystanders)
    # Idempotent: a second pass finds nothing and still removes nothing else.
    assert (
        module._remove_abandoned_temporaries(
            units,
            checkpoint_root=out / "checkpoints",
            observation_root=out / "observations",
        )
        == 0
    )
    assert all(path.read_text() == "sealed" for path in bystanders)


def test_a_managed_failure_removes_a_pre_existing_temporary(
    tmp_path: Path,
) -> None:
    """Deterministic integration proof: plant a temporary for a unit the
    broken plan will fail on, then require the parent to have removed it."""
    from app.historical_evaluation import full_replay as module

    cross, crypto, series = _roots(tmp_path)
    out = tmp_path / "managed"
    broken = _broken_plan(series)
    target = next(
        unit for unit in broken.canonical_units()
        if unit.is_crypto and unit.timeframe == "M1"
    )
    temporaries = module._unit_temporaries(
        target,
        checkpoint_root=out / "checkpoints",
        observation_root=out / "observations",
    )
    for path in temporaries:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("partial", encoding="utf-8")
    assert all(path.exists() for path in temporaries)

    with pytest.raises(FullReplayError, match="no verified crypto series summary"):
        run_full_replay(
            cross,
            checkpoint_root=out / "checkpoints",
            report_path=out / "report.json",
            observation_root=out / "observations",
            crypto_root=crypto,
            preflight=broken,
            workers=4,
        )
    assert not any(path.exists() for path in temporaries), (
        "the parent must remove replay-owned temporaries after a managed failure"
    )
    assert not list(out.glob("**/*.tmp"))
    assert not (out / "report.json").exists()
