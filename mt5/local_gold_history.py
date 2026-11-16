"""Import one MetaTrader chart export as broker candle history. Offline.

The owner exports the monitored chart's own bars from MetaTrader's UI and
passes the file here. Nothing runs in the terminal, the approved EA is not
touched, no broker permission is added and no network is reached.

    python -m mt5.local_gold_history JOURNAL.db EXPORT.csv POLICY.json \
        --attestation-id OWNER-2026-11-16

The approval supplies the broker, symbol, timeframe and UTC offset: the export
itself carries only dates and prices and is never asked to name what it is.
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

MAX_EXPORT_BYTES = 8 * 1024 * 1024


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("export", type=Path)
    parser.add_argument("approved_policy", type=Path)
    parser.add_argument("--timeframe", choices=("M15", "H1"), default="M15")
    parser.add_argument("--attestation-id", required=True)
    args = parser.parse_args(argv)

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
