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

from app.historical_evaluation.full_replay import (  # noqa: E402
    FullReplayError,
    preflight_full_replay,
    run_full_replay,
    verify_full_replay_report,
)
from app.historical_evaluation.replay import ReplayShard  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[3]


def resolve_root(raw: str) -> Path:
    """Same discipline as the A10B3C operator: never a root inside the repo."""
    root = Path(raw).expanduser().resolve()
    if root == REPO_ROOT or REPO_ROOT in root.parents:
        raise FullReplayError(f"refusing a dataset root inside the repository: {root}")
    return root


def _print(label: str, value: object) -> None:
    print(f"{label}={value}", flush=True)


def _preflight(root: Path) -> None:
    plan = preflight_full_replay(root)
    print("A10B5 PREFLIGHT", flush=True)
    for label, value in sorted(plan.summary().items()):
        _print(label, value)


def _run(args: argparse.Namespace) -> None:
    root = resolve_root(args.root)
    plan = preflight_full_replay(root)
    print("A10B5 FULL REPLAY", flush=True)
    for label, value in sorted(plan.summary().items()):
        _print(label, value)

    def progress(shard: ReplayShard, reused: bool) -> None:
        print(
            f"shard={shard.instrument}/{shard.timeframe}/{shard.year} "
            f"{'REUSED' if reused else 'REPLAYED'}",
            flush=True,
        )

    run = run_full_replay(
        root,
        checkpoint_root=Path(args.checkpoints).expanduser().resolve(),
        report_path=Path(args.report).expanduser().resolve(),
        preflight=plan,
        shard_limit=args.shard_limit,
        progress=progress,
    )
    _print("shards_completed", len(run.units))
    _print("shards_reused", run.resumed_shards)
    _print("run_identity", run.run_identity)
    _print("report_hash", run.report_hash)
    _print("report_path", run.report_path)
    _print("reconciliation_equations", len(run.reconciliation))
    _print("reconciliation_all_hold", all(run.reconciliation.values()))
    verify_full_replay_report(run.report_path)
    _print("report_verified", True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("preflight", "run", "verify"))
    parser.add_argument("--root")
    parser.add_argument("--checkpoints")
    parser.add_argument("--report")
    parser.add_argument("--shard-limit", type=int)
    args = parser.parse_args()
    try:
        if args.command == "preflight":
            _preflight(resolve_root(args.root))
        elif args.command == "verify":
            core = verify_full_replay_report(Path(args.report).expanduser().resolve())
            _print("run_identity", core["run_identity"])
            _print("reconciliation_all_hold", core["reconciliation"]["all_hold"])
        else:
            _run(args)
    except Exception as exc:  # sanitized operator surface
        print(f"BLOCKED: {type(exc).__name__}: {exc}", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
