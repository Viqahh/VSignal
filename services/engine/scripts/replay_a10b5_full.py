"""A10B5 operator entry point: preflight, then the full replay.

Sanitized output only -- paths, counts, identities and hashes. No price, no
decision and no credential is ever printed. Provider-free: this script makes
no network request of any kind.

    python scripts/replay_a10b5_full.py preflight --root <sealed v0.2 root>
    python scripts/replay_a10b5_full.py run --root <...> --checkpoints <...> \
        --report <...> [--shard-limit N]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.historical_evaluation.cross_asset_dataset import (  # noqa: E402
    CROSS_ASSET_REPLAY_KEYS,
    CROSS_ASSET_SERIES_KEYS,
    iter_cross_asset_series,
)
from app.historical_evaluation.crypto_replay import (  # noqa: E402
    CRYPTO_ASSET_FAMILY,
    CRYPTO_CELLS,
    CRYPTO_SELECTIONS,
)
from app.historical_evaluation.full_replay import (  # noqa: E402
    CROSS_ASSET_FAMILY,
    MAX_WORKERS,
    FullReplayError,
    PlannedUnit,
    preflight_full_replay,
    preflight_full_universe,
    run_full_replay,
    verify_full_replay_report,
)
from app.historical_evaluation.lower_evidence import (  # noqa: E402
    production_lower_evidence,
)

REPO_ROOT = Path(__file__).resolve().parents[3]


def resolve_root(raw: str) -> Path:
    """Same discipline as the A10B3C operator: never a root inside the repo."""
    root = Path(raw).expanduser().resolve()
    if root == REPO_ROOT or REPO_ROOT in root.parents:
        raise FullReplayError(f"refusing a dataset root inside the repository: {root}")
    return root


def _print(label: str, value: object) -> None:
    print(f"{label}={value}", flush=True)


def _preflight(root: Path, *, crypto_root: Path) -> None:
    """Deterministic, sanitized preflight over BOTH accepted roots.

    Identities, counts and hashes only -- never a price, a decision or a
    path that could enter canonical identity.
    """
    plan = preflight_full_universe(root, crypto_root)
    print("A10B5 PREFLIGHT", flush=True)
    for label, value in sorted(plan.summary().items()):
        _print(label, value)
    _print("plan_identity", plan.plan_identity())

    # The deterministic lower-evidence availability audit, as recorded --
    # never a second, hand-rolled derivation of the same thing.
    audit = plan.lower_evidence
    if audit is not None:
        for cell, availability in sorted(audit.cells.items()):
            _print(
                f"lower_evidence[{cell}]",
                "accepted=" + (",".join(availability.accepted) or "-")
                + " sealed=" + (",".join(availability.sealed) or "-"),
            )
        for family in (CROSS_ASSET_FAMILY, CRYPTO_ASSET_FAMILY):
            payload = audit.family_payload(family)
            for label in (
                "cells",
                "cells_with_sealed_lower_evidence",
                "cells_with_no_lower_timeframe_by_policy",
                "cells_with_unsealed_accepted_lower",
            ):
                _print(f"lower_evidence_{family}_{label}", payload[label])

    for cell, years in sorted(plan.gap_diagnostics.items()):
        _print(f"recorded_gaps[{cell}]", dict(sorted(years.items())))

    # Projected Stage-A work: each execution unit streams its cell once.
    # Cheap -- bar counts only, no analysis.
    cross_bars = {}
    for key in plan.cells():
        cross_bars[key] = sum(1 for _ in iter_cross_asset_series(root, key))
    cross_projected = sum(
        cross_bars[key]
        * len(plan.selections()[f"{key.instrument}/{key.timeframe}"])
        for key in plan.cells()
    )
    crypto_projected = sum(
        summary.candle_count * len(CRYPTO_SELECTIONS)
        for summary in plan.crypto_summaries.values()
    )
    _print("projected_stage_a_cross_asset", cross_projected)
    _print("projected_stage_a_crypto", crypto_projected)
    _print("projected_stage_a_total", cross_projected + crypto_projected)
    # One observation per candidate; candidates are slots minus warm-up, and
    # warm-up is per cell-selection, so this is an upper bound.
    _print("projected_observation_rows_upper_bound", cross_projected + crypto_projected)
    _print("projected_output_bytes", "UNKNOWN")
    for blocker in plan.blockers():
        _print("blocker", blocker)


def _run(args: argparse.Namespace) -> None:
    """A run called FULL REPLAY must be given everything a full run needs."""
    for name in ("root", "crypto_root", "checkpoints", "observations", "report"):
        if not getattr(args, name, None):
            raise FullReplayError(f"a full replay requires --{name.replace('_', '-')}")
    root = resolve_root(args.root)
    crypto_root = resolve_root(args.crypto_root)
    # `preflight_full_universe` is the single authoritative verification
    # gate: it verifies the composite manifest and the whole 8.3M-candle
    # crypto dataset, refuses a full plan if either fails, and binds the
    # verified crypto root the run is then checked against. Verifying here
    # as well would mean a second full pass before an already-long job.
    #
    # Refuse *before* any Stage A work: a plan that cannot be sealed as a
    # production result must not spend hours proving it.
    plan = preflight_full_universe(root, crypto_root)
    if not plan.production_run_ready:
        raise FullReplayError(
            "this plan cannot be sealed as a production result, so the full "
            f"replay will not start: {list(plan.blockers())}"
        )
    # A ready plan is thousands of units and hundreds of millions of
    # Stage-A decisions. The operator says so explicitly, every time.
    if not args.confirm_production_run:
        raise FullReplayError(
            "this plan is production-ready; pass --confirm-production-run to "
            f"start {plan.summary()['total_units']} execution units"
        )
    print("A10B5 FULL PRODUCTION REPLAY", flush=True)
    for label, value in sorted(plan.summary().items()):
        _print(label, value)

    def progress(unit: PlannedUnit, reused: bool) -> None:
        print(
            f"unit={unit.asset_family}/{unit.instrument}/{unit.timeframe}"
            f"/{unit.year}/{unit.selection.style.value}"
            f"/{unit.selection.requested_strategy.value} "
            f"{'REUSED' if reused else 'REPLAYED'}",
            flush=True,
        )

    _print("workers", args.workers)
    run = run_full_replay(
        root,
        checkpoint_root=Path(args.checkpoints).expanduser().resolve(),
        report_path=Path(args.report).expanduser().resolve(),
        observation_root=Path(args.observations).expanduser().resolve(),
        crypto_root=crypto_root,
        preflight=plan,
        workers=args.workers,
        lower_evidence=production_lower_evidence(
            root,
            crypto_root,
            cross_asset_family=CROSS_ASSET_FAMILY,
            crypto_family=CRYPTO_ASSET_FAMILY,
            cross_asset_cells=[
                (key.instrument, key.timeframe) for key in CROSS_ASSET_REPLAY_KEYS
            ],
            cross_asset_sources=[
                (key.instrument, key.timeframe) for key in CROSS_ASSET_SERIES_KEYS
            ],
            crypto_cells=[(key.symbol, key.timeframe) for key in CRYPTO_CELLS],
        ),
        progress=progress,
    )
    _print("status", run.status)
    _print("units_completed", len(run.units))
    _print("units_reused", run.resumed_shards)
    _print("observations", run.core["observation_count"])
    _print("run_identity", run.run_identity)
    _print("report_hash", run.report_hash)
    _print("reconciliation_all_hold", all(run.reconciliation.values()))


def _rehearse(args: argparse.Namespace) -> None:
    """An explicitly bounded, explicitly labelled cross-asset rehearsal."""
    root = resolve_root(args.root)
    plan = preflight_full_replay(root)
    print("A10B5 REHEARSAL (NOT a full production run)", flush=True)
    for label, value in sorted(plan.summary().items()):
        _print(label, value)

    def progress(unit: PlannedUnit, reused: bool) -> None:
        print(
            f"unit={unit.instrument}/{unit.timeframe}/{unit.year}"
            f"/{unit.selection.style.value}"
            f"/{unit.selection.requested_strategy.value} "
            f"{'REUSED' if reused else 'REPLAYED'}",
            flush=True,
        )

    run = run_full_replay(
        root,
        checkpoint_root=Path(args.checkpoints).expanduser().resolve(),
        report_path=Path(args.report).expanduser().resolve(),
        preflight=plan,
        observation_root=(
            Path(args.observations).expanduser().resolve() if args.observations else None
        ),
        unit_limit=args.unit_limit or 1,
        workers=args.workers,
        progress=progress,
    )
    _print("status", run.status)
    _print("units_completed", len(run.units))
    _print("units_reused", run.resumed_shards)
    _print("observations", run.core["observation_count"])
    _print("run_identity", run.run_identity)
    _print("report_hash", run.report_hash)
    _print("report_path", run.report_path)
    _print("reconciliation_equations", len(run.reconciliation))
    _print("reconciliation_all_hold", all(run.reconciliation.values()))
    _print("report_is_a_complete_production_report", run.status == "COMPLETE")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command", choices=("preflight", "run", "rehearse", "verify")
    )
    parser.add_argument("--root")
    parser.add_argument("--checkpoints")
    parser.add_argument("--report")
    parser.add_argument("--crypto-root")
    parser.add_argument("--observations")
    parser.add_argument("--unit-limit", type=int)
    parser.add_argument("--confirm-production-run", action="store_true")
    # Execution acceleration only. Default 1 keeps the serial path, and the
    # cap is deliberate: an unattended multi-day job must not size itself to
    # the machine.
    parser.add_argument(
        "--workers", type=int, default=1, choices=range(1, MAX_WORKERS + 1)
    )
    args = parser.parse_args()
    try:
        if args.command == "preflight":
            if not args.crypto_root:
                raise FullReplayError(
                    "the accepted universe includes crypto v0.1; supply --crypto-root"
                )
            _preflight(
                resolve_root(args.root), crypto_root=resolve_root(args.crypto_root)
            )
        elif args.command == "verify":
            # Production verification re-checks the evidence on disk, so it
            # needs the evidence. Without these roots it would only confirm
            # that a report hashes to itself, which proves nothing about the
            # observation rows, the A10B4 checkpoints or the unit seals.
            for name in ("report", "observations", "checkpoints"):
                if not getattr(args, name, None):
                    raise FullReplayError(
                        f"production verification requires --{name}"
                    )
            core = verify_full_replay_report(
                Path(args.report).expanduser().resolve(),
                observation_root=Path(args.observations).expanduser().resolve(),
                checkpoint_root=Path(args.checkpoints).expanduser().resolve(),
            )
            _print("run_identity", core["run_identity"])
            _print("report_hash_verified", True)
            _print("execution_units", core["execution_units_completed"])
            _print("reconciliation_all_hold", core["reconciliation"]["all_hold"])
            _print("evidence_verified", "OBSERVATIONS+CHECKPOINTS+UNIT_SEALS")
        elif args.command == "rehearse":
            _rehearse(args)
        else:
            _run(args)
    except Exception as exc:  # sanitized operator surface
        print(f"BLOCKED: {type(exc).__name__}: {exc}", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
