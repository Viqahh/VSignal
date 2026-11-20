"""Import one MetaTrader chart export as broker candle history. Offline.

The owner exports the monitored chart's own bars from MetaTrader's UI and
passes the file here. Nothing runs in the terminal, the approved EA is not
touched, no broker permission is added and no network is reached.

    python -m mt5.local_gold_history JOURNAL.db EXPORT.csv POLICY.json \
        --attestation-id OWNER-2026-11-16

The approval supplies the broker, symbol, timeframe and UTC offset: the export
itself carries only dates and prices and is never asked to name what it is.

`--verify` reads the same journal and writes nothing. It answers the one
question that has to be settled before monitoring starts: does this journal
hold an unbroken run of completed candles, long enough to decide, ending at
the candle that has just closed? It reuses the engine's own contiguity rule,
so it agrees with what a comparison would find rather than approximating it,
and it names the bars that are missing instead of filling them.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

MAX_EXPORT_BYTES = 8 * 1024 * 1024


def verify(
    database: Path, policy_path: Path, timeframe: str, now: datetime | None = None
) -> tuple[int, dict]:
    """Report this journal's continuity. Reads only; writes nothing, ever."""
    from app.local_gold import (
        ApprovedPolicy,
        Journal,
        aligned,
        completed_bar,
        period,
    )
    from app.local_gold_broker_data import MINIMUM_BROKER_CANDLES, _run_to_newest

    policy = ApprovedPolicy.model_validate_json(policy_path.read_bytes())
    if policy.timeframe != timeframe:
        return 2, {"timeframe": timeframe, "error": "approval names another timeframe"}
    journal = Journal(database, timeframe)
    step = period(timeframe)
    rows = [
        row for row in journal.closed_candles()
        if aligned(row["bar_open_server"], timeframe)
    ]
    latest = journal.latest()
    run = _run_to_newest(
        rows, step, timeframe, latest.sessions if latest is not None else None
    )
    # The candle the engine would be comparing right now, in broker time, so a
    # journal that stops one candle short is told apart from one that is current.
    due = (
        completed_bar(now or datetime.now(UTC), timeframe)
        + timedelta(seconds=policy.broker_utc_offset_seconds)
    ).replace(tzinfo=None)
    missing: list[str] = []
    if run and len(run) < len(rows):
        # `_run_to_newest` stopped at a gap its schedule does not account for.
        # Name the bars in it rather than filling them.
        before = rows[rows.index(run[0]) - 1]["bar_open_server"]
        moment = before + step
        while moment < run[0]["bar_open_server"] and len(missing) < 12:
            missing.append(moment.isoformat())
            moment += step
    newest = run[-1]["bar_open_server"] if run else None
    report = {
        "timeframe": timeframe,
        "bars_held": len(rows),
        "unbroken_run": len(run),
        "required": MINIMUM_BROKER_CANDLES,
        "newest_bar_server": newest.isoformat() if newest else None,
        "due_bar_server": due.isoformat(),
        "deep_enough": len(run) >= MINIMUM_BROKER_CANDLES,
        # One candle behind is normal: the capture for the candle that just
        # closed has not been submitted yet. More than that is a hole.
        "current": bool(newest and due - newest <= step),
        "missing_after": missing[0] if missing else None,
        "missing_bars_server": missing,
    }
    report["ready"] = report["deep_enough"] and report["current"]
    return (0 if report["ready"] else 1), report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("export", type=Path, nargs="?")
    parser.add_argument("approved_policy", type=Path)
    parser.add_argument("--timeframe", choices=("M15", "H1"), default="M15")
    parser.add_argument("--attestation-id")
    parser.add_argument(
        "--verify", action="store_true",
        help="report this journal's continuity and write nothing. Exit 0 only"
             " when the run is deep enough to decide and reaches the candle"
             " that has just closed.",
    )
    args = parser.parse_args(argv)

    if args.verify:
        if args.export is not None or args.attestation_id:
            parser.error("--verify reads the journal only: pass no export and no attestation")
        code, report = verify(args.database, args.approved_policy, args.timeframe)
        print(json.dumps(report, sort_keys=True))
        return code
    if args.export is None:
        parser.error("an export file is required")
    if not args.attestation_id:
        parser.error("--attestation-id is required")

    from app.local_gold import ApprovedPolicy, Journal
    from app.local_gold_history import HistoryRefused, bootstrap

    if not args.export.is_file():
        parser.error("export file required")
    if args.export.stat().st_size > MAX_EXPORT_BYTES:
        parser.error("export is too large to be one chart's history")
    policy = ApprovedPolicy.model_validate_json(args.approved_policy.read_bytes())
    journal = Journal(args.database, args.timeframe)
    try:
        result = bootstrap(
            journal,
            args.export.read_text(encoding="utf-8", errors="strict"),
            policy=policy,
            attestation_id=args.attestation_id,
            now=datetime.now(UTC),
        )
    except (HistoryRefused, UnicodeError) as refusal:
        print(f"history refused, nothing written: {refusal}", file=sys.stderr)
        return 2
    print(
        f"{result.bars_written} of {result.bars_read} {result.timeframe} bars imported for "
        f"{result.server}/{result.symbol}\n"
        f"  {result.first_bar_server.isoformat()} .. {result.last_bar_server.isoformat()}\n"
        f"  source sha256 {result.source_sha256}\n"
        f"  attested {result.attestation_id}\n"
        "Bootstrapped bars are history, never evidence: a decision still needs a live capture."
    )
    return 0


if __name__ == "__main__":  # pragma: no cover - thin CLI
    raise SystemExit(main())
