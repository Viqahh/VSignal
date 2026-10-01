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
    iter_cross_asset_series,
)
from app.historical_evaluation.crypto_replay import (  # noqa: E402
    CRYPTO_SELECTIONS,
)
from app.historical_evaluation.full_replay import (  # noqa: E402
    FullReplayError,
    preflight_full_replay,
    preflight_full_universe,
    run_full_replay,
    verify_full_replay_report,
)
from app.historical_evaluation.multimarket import (  # noqa: E402
    ACCEPTED_CRYPTO_DATASET_HASH,
)
from app.historical_evaluation.outcomes import (  # noqa: E402
    LOWER_TIMEFRAME_PREFERENCE,
)
from app.historical_evaluation.persistence import (  # noqa: E402
    verify_persisted_dataset,
)
from app.historical_evaluation.replay import ReplaySelection, ReplayShard  # noqa: E402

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

    # Which base families can be offered genuine finer-timeframe evidence
    # from sealed data alone, once the production cursor exists.
    for key in plan.cells():
        available = [
            candidate
            for candidate in LOWER_TIMEFRAME_PREFERENCE[key.timeframe]
            if (key.instrument, candidate)
            in {(item.instrument, item.timeframe) for item in plan.cells()}
        ]
        if available:
            _print(
                f"lower_evidence_sealed[{key.instrument}/{key.timeframe}]",
                ",".join(available),
            )
    for symbol in sorted({key.symbol for key, _, _ in plan.crypto_executions}):
        _print(f"lower_evidence_sealed[{symbol}]", "M1,M5,M15,M30,H1,H4")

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
    # Verified here too, so `run` can never execute a cross-asset-only plan
    # and call it the full universe.
    if verify_persisted_dataset(resolve_root(args.crypto_root)).dataset_hash != (
        ACCEPTED_CRYPTO_DATASET_HASH
    ):
        raise FullReplayError(
            "the supplied crypto root does not verify to the accepted v0.1 hash"
        )
    # Refuse *before* any Stage A work: a plan that cannot be sealed as a
    # production result must not spend hours proving it.
    plan = preflight_full_universe(root, resolve_root(args.crypto_root))
    if not plan.production_run_ready:
        raise FullReplayError(
            "this plan cannot be sealed as a production result, so the full "
            f"replay will not start: {list(plan.blockers())}"
        )
    raise FullReplayError(  # pragma: no cover - unreachable while blocked
        "production run path is gated on preflight readiness"
    )


def _rehearse(args: argparse.Namespace) -> None:
    """An explicitly bounded, explicitly labelled cross-asset rehearsal."""
    root = resolve_root(args.root)
    plan = preflight_full_replay(root)
    print("A10B5 REHEARSAL (NOT a full production run)", flush=True)
    for label, value in sorted(plan.summary().items()):
        _print(label, value)

    def progress(shard: ReplayShard, selection: ReplaySelection, reused: bool) -> None:
        print(
            f"unit={shard.instrument}/{shard.timeframe}/{shard.year}"
            f"/{selection.style.value}/{selection.requested_strategy.value} "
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
            core = verify_full_replay_report(
                Path(args.report).expanduser().resolve(),
                observation_root=(
                    Path(args.observations).expanduser().resolve()
                    if args.observations
                    else None
                ),
                checkpoint_root=(
                    Path(args.checkpoints).expanduser().resolve()
                    if args.checkpoints
                    else None
                ),
            )
            _print("run_identity", core["run_identity"])
            _print("reconciliation_all_hold", core["reconciliation"]["all_hold"])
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
