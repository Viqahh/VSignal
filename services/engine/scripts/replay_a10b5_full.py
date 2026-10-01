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
from app.historical_evaluation.dataset import (  # noqa: E402
    DATASET_SYMBOLS,
    DATASET_TIMEFRAMES,
)
from app.historical_evaluation.full_replay import (  # noqa: E402
    FullReplayError,
    preflight_full_replay,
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
from app.multi_strategy.domain import StrategyFamily  # noqa: E402
from app.trading_modes.domain import TradingStyle  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[3]


def resolve_root(raw: str) -> Path:
    """Same discipline as the A10B3C operator: never a root inside the repo."""
    root = Path(raw).expanduser().resolve()
    if root == REPO_ROOT or REPO_ROOT in root.parents:
        raise FullReplayError(f"refusing a dataset root inside the repository: {root}")
    return root


def _print(label: str, value: object) -> None:
    print(f"{label}={value}", flush=True)


def _preflight(root: Path, *, crypto_root: Path | None = None) -> None:
    """Deterministic, sanitized preflight. Identities, counts, hashes only."""
    plan = preflight_full_replay(root)
    print("A10B5 PREFLIGHT", flush=True)
    for label, value in sorted(plan.summary().items()):
        _print(label, value)

    # Accepted crypto v0.1 is part of the accepted universe. B5 has no
    # accepted replay seam for it yet, so the preflight verifies the dataset
    # and says so explicitly rather than quietly reporting a cross-asset-only
    # run as the full universe.
    _print("crypto_cells_accepted", len(DATASET_SYMBOLS) * len(DATASET_TIMEFRAMES))
    _print(
        "crypto_selections_accepted",
        len(list(TradingStyle)) * len(list(StrategyFamily)),
    )
    # Verify the supplied root with the accepted verifier, never by
    # comparing a constant: a mismatch is an error, not a flag to carry on.
    if crypto_root is None:
        raise FullReplayError(
            "the accepted universe includes crypto v0.1; supply --crypto-root"
        )
    manifest = verify_persisted_dataset(crypto_root)
    _print("crypto_dataset_hash", manifest.dataset_hash)
    if manifest.dataset_hash != ACCEPTED_CRYPTO_DATASET_HASH:
        raise FullReplayError(
            "the supplied crypto root does not verify to the accepted v0.1 hash"
        )
    _print("crypto_dataset_verified", True)
    _print("crypto_replay_seam", "NOT_IMPLEMENTED")
    _print("blocker", "CRYPTO_REPLAY_SEAM_NOT_IMPLEMENTED")
    _print("blocker", "PRODUCTION_LOWER_TIMEFRAME_EVIDENCE_NOT_WIRED")

    # Which base families can be given genuine finer-timeframe evidence from
    # sealed data alone, and which structurally cannot.
    for key in plan.cells():
        finer = [
            candidate
            for candidate in LOWER_TIMEFRAME_PREFERENCE[key.timeframe]
            if (key.instrument, candidate)
            in {(item.instrument, item.timeframe) for item in plan.cells()}
        ]
        if finer:
            _print(f"lower_evidence_sealed[{key.instrument}/{key.timeframe}]", ",".join(finer))

    for cell, years in sorted(plan.gap_diagnostics.items()):
        _print(f"recorded_gaps[{cell}]", dict(sorted(years.items())))

    # Projected Stage-A work: every execution unit streams its cell once.
    projected = 0
    for key in plan.cells():
        observed = sum(1 for _ in iter_cross_asset_series(root, key))
        projected += observed * len(plan.selections()[f"{key.instrument}/{key.timeframe}"])
    _print("projected_stage_a_decisions", projected)


def _run(args: argparse.Namespace) -> None:
    """A run called FULL REPLAY must be given everything a full run needs."""
    for name in ("root", "crypto_root", "checkpoints", "observations", "report"):
        if not getattr(args, name, None):
            raise FullReplayError(f"a full replay requires --{name.replace('_', '-')}")
    resolve_root(args.root)
    # Verified here too, so `run` can never execute a cross-asset-only plan
    # and call it the full universe.
    if verify_persisted_dataset(resolve_root(args.crypto_root)).dataset_hash != (
        ACCEPTED_CRYPTO_DATASET_HASH
    ):
        raise FullReplayError(
            "the supplied crypto root does not verify to the accepted v0.1 hash"
        )
    raise FullReplayError(
        "the crypto replay seam is not implemented, so a complete A10B5 "
        "production run is not yet possible; use `rehearse` for a bounded "
        "cross-asset rehearsal, which seals a REHEARSAL report"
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
            _preflight(
                resolve_root(args.root),
                crypto_root=resolve_root(args.crypto_root) if args.crypto_root else None,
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
