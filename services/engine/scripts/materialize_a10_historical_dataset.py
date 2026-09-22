"""A10B2B2 operator runner for the accepted historical dataset.

A thin command layer over the **accepted** A10B2B1 functions. It decides
*where* the dataset lives and *when* to run, and delegates every semantic
to `acquire_production_dataset` and `verify_persisted_dataset` — it does
not reimplement acquisition, persistence, gap handling or verification.

Lives outside `tests/` and is never collected by pytest; the live
`preflight` command is the only path here that touches the network, and
only when a human runs it.

Usage:
    SCRIPT=scripts/materialize_a10_historical_dataset.py
    ./.venv/bin/python $SCRIPT preflight
    ./.venv/bin/python $SCRIPT status --root <EXTERNAL_PATH>
    ./.venv/bin/python $SCRIPT verify --root <EXTERNAL_PATH>
    ./.venv/bin/python $SCRIPT materialize --root <EXTERNAL_PATH>

The dataset root must live OUTSIDE this repository; see `resolve_root`.
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.config import settings  # noqa: E402
from app.historical_evaluation.acquisition import acquire_production_dataset  # noqa: E402
from app.historical_evaluation.dataset import (  # noqa: E402
    CANONICAL_SERIES_KEYS,
    FROZEN_WINDOW_END,
    FROZEN_WINDOW_START,
)
from app.historical_evaluation.persistence import (  # noqa: E402
    SNAPSHOT_FILENAME,
    read_series_state,
    series_paths,
    verify_persisted_dataset,
)
from app.market_data.binance import BinanceSpotProvider  # noqa: E402
from app.market_data.models import MARKET, PROVIDER  # noqa: E402
from app.market_data.parsing import parse_kline_row  # noqa: E402
from app.market_data.validation import validate_candle  # noqa: E402
from app.trading_modes.domain import binance_interval_v2, interval_ms_v2  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[3]

#: The one preflight range: five M1 bars well inside the frozen window, so
#: the accepted provider makes exactly one page request.
PREFLIGHT_SYMBOL = "BTCUSDT"
PREFLIGHT_TIMEFRAME = "M1"
PREFLIGHT_START = datetime(2022, 1, 1, 0, 0, tzinfo=UTC)
PREFLIGHT_END = datetime(2022, 1, 1, 0, 5, tzinfo=UTC)

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


class OperatorError(Exception):
    """An operator-level refusal: an unsafe root, or failed preflight."""


def _to_ms(value: datetime) -> int:
    return int((value - _EPOCH).total_seconds() * 1000)


# --------------------------------------------------------------------------- #
# Root safety
# --------------------------------------------------------------------------- #


def resolve_root(raw: str) -> Path:
    """Resolve and vet the dataset root.

    The real dataset is millions of candles and must never land inside the
    repository — not in the working tree, and not somewhere a stray `git
    add -A` could sweep up. There is deliberately **no default**: the
    operator states where the data goes, every time.
    """
    root = Path(raw).expanduser().resolve()
    if root == REPO_ROOT or REPO_ROOT in root.parents:
        raise OperatorError(
            f"refusing a dataset root inside the repository: {root}\n"
            f"the repository is {REPO_ROOT}; use an external path such as "
            f"{REPO_ROOT.parent / 'VSignal-data' / 'a10' / 'historical-dataset-v0.1'}"
        )
    return root


def check_existing_root(root: Path) -> None:
    """A pre-existing root is reusable only if it is empty or is one of our
    snapshots. An unrelated directory is never adopted, and nothing is ever
    deleted — recovery runs through the accepted checkpoints alone."""
    if not root.exists():
        return
    if not root.is_dir():
        raise OperatorError(f"dataset root is not a directory: {root}")
    entries = list(root.iterdir())
    if not entries:
        return
    if not (root / SNAPSHOT_FILENAME).exists():
        raise OperatorError(
            f"refusing to write into a non-empty directory with no {SNAPSHOT_FILENAME}: "
            f"{root}\nchoose an empty directory or an existing A10 dataset root"
        )


# --------------------------------------------------------------------------- #
# preflight
# --------------------------------------------------------------------------- #


def run_preflight(provider: BinanceSpotProvider) -> int:
    """One live Binance Spot klines request, validated end to end.

    Proves this environment can reach the accepted endpoint and that what
    comes back still satisfies the accepted parser and validator. It is
    connectivity evidence, not data: nothing is persisted, and no dataset
    file is created.
    """
    start_ms, end_ms = _to_ms(PREFLIGHT_START), _to_ms(PREFLIGHT_END)
    print("A10B2B2A LIVE PREFLIGHT — one Binance Spot historical klines request")
    print(f"  base url   : {settings.binance_base_url}")
    print(f"  symbol     : {PREFLIGHT_SYMBOL}")
    print(f"  timeframe  : {PREFLIGHT_TIMEFRAME}")
    print(f"  range      : [{PREFLIGHT_START.isoformat()}, {PREFLIGHT_END.isoformat()})")
    print(f"  started at : {datetime.now(UTC).isoformat()}")

    rows = provider.fetch_klines(
        symbol=PREFLIGHT_SYMBOL,
        interval=binance_interval_v2(PREFLIGHT_TIMEFRAME),
        start_ms=start_ms,
        end_ms=end_ms,
        interval_ms=interval_ms_v2(PREFLIGHT_TIMEFRAME),
    )
    if not rows:
        raise OperatorError("preflight FAILED: Binance returned no rows for the range")

    fetched_at = datetime.now(UTC)
    candles = [
        parse_kline_row(
            row,
            symbol=PREFLIGHT_SYMBOL,
            timeframe=PREFLIGHT_TIMEFRAME,
            fetched_at=fetched_at,
        )
        for row in rows
    ]

    previous = None
    for candle in candles:
        validate_candle(candle)
        if candle.provider != PROVIDER or candle.market != MARKET:
            raise OperatorError(
                f"preflight FAILED: candle provider/market is "
                f"{candle.provider}/{candle.market}"
            )
        if candle.symbol != PREFLIGHT_SYMBOL or candle.timeframe != PREFLIGHT_TIMEFRAME:
            raise OperatorError("preflight FAILED: candle is not BTCUSDT/M1")
        if not (PREFLIGHT_START <= candle.open_time < PREFLIGHT_END):
            raise OperatorError(
                f"preflight FAILED: open time {candle.open_time.isoformat()} is outside "
                "the requested range"
            )
        if candle.close_time >= PREFLIGHT_END:
            raise OperatorError("preflight FAILED: candle close crosses the requested range")
        if not candle.is_closed:
            raise OperatorError("preflight FAILED: candle is not closed")
        if previous is not None and candle.open_time <= previous:
            raise OperatorError("preflight FAILED: open times are not ascending and unique")
        previous = candle.open_time

    print(f"  rows       : {len(rows)}")
    print(f"  first open : {candles[0].open_time.isoformat()}")
    print(f"  last open  : {candles[-1].open_time.isoformat()}")
    print(f"  parser     : OK ({len(candles)} candles)")
    print(f"  validator  : OK ({len(candles)} candles)")
    print("  persisted  : none (preflight creates no dataset files)")
    print("PREFLIGHT PASS")
    return 0


# --------------------------------------------------------------------------- #
# materialize / verify / status
# --------------------------------------------------------------------------- #


def _print_manifest(manifest) -> None:
    total = sum(summary.candle_count for summary in manifest.series_summaries)
    print("VERIFIED DATASET")
    print(f"  dataset version  : {manifest.dataset_version}")
    print(f"  provider identity: {manifest.provider_identity}")
    print(
        f"  window           : [{manifest.window_start.isoformat()}, "
        f"{manifest.window_end.isoformat()})"
    )
    print(f"  series           : {len(manifest.series_summaries)}")
    print(f"  candles          : {total}")
    print(f"  dataset hash     : {manifest.dataset_hash}")


def run_materialize(root: Path) -> int:
    """Acquire, then verify. Nothing else.

    Materialization is acquisition plus dataset verification — no replay,
    no metrics, no win rate. A `KeyboardInterrupt` is deliberately not
    caught: an interrupted run must exit as interrupted, leaving the
    accepted durable checkpoint to resume from on the next invocation.
    """
    check_existing_root(root)
    root.mkdir(parents=True, exist_ok=True)
    print(f"A10 dataset materialization into {root}")
    print(f"  base url: {settings.binance_base_url}")

    with BinanceSpotProvider(settings.binance_base_url) as provider:
        acquire_production_dataset(provider, root)
    print("acquisition complete; verifying persisted dataset")
    _print_manifest(verify_persisted_dataset(root))
    return 0


def run_verify(root: Path) -> int:
    """Verification only: the accepted two-pass verifier, no provider."""
    print(f"verifying persisted dataset at {root}")
    _print_manifest(verify_persisted_dataset(root))
    return 0


def run_status(root: Path) -> int:
    """Operational progress only.

    Reads checkpoints and file sizes to answer "how far did the download
    get?". It deliberately cannot answer "is this dataset valid?" — that
    requires re-reading every candle through both accepted passes, which
    is what `verify` does.
    """
    print("OPERATIONAL STATUS — NOT DATASET VERIFICATION")
    print(f"  root     : {root}")
    print(f"  snapshot : {'present' if (root / SNAPSHOT_FILENAME).exists() else 'missing'}")
    print(
        f"  window   : [{FROZEN_WINDOW_START.isoformat()}, {FROZEN_WINDOW_END.isoformat()})"
    )

    counts = {"NOT_STARTED": 0, "IN_PROGRESS": 0, "COMPLETE": 0}
    total_candles = 0
    total_bytes = 0
    for key in CANONICAL_SERIES_KEYS:
        paths = series_paths(root, key)
        try:
            state = read_series_state(paths, key)
        except Exception as exc:  # a corrupt checkpoint is reportable, not fatal
            print(f"  {key.symbol:<9} {key.timeframe:<4} UNREADABLE ({exc})")
            continue
        if state is None:
            counts["NOT_STARTED"] += 1
            print(f"  {key.symbol:<9} {key.timeframe:<4} NOT_STARTED")
            continue
        counts[state.status] += 1
        total_candles += state.committed_candle_count
        total_bytes += state.committed_byte_offset
        print(
            f"  {key.symbol:<9} {key.timeframe:<4} {state.status:<12} "
            f"candles={state.committed_candle_count} bytes={state.committed_byte_offset} "
            f"next_ms={state.next_request_start_ms} last_open={state.last_open_time}"
        )

    print(
        f"  summary  : {counts['COMPLETE']}/{len(CANONICAL_SERIES_KEYS)} complete, "
        f"{counts['IN_PROGRESS']} in progress, {counts['NOT_STARTED']} not started"
    )
    print(f"  committed: {total_candles} candles, {total_bytes} bytes")
    print("  dataset validity and hash are established only by `verify`.")
    return 0


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="materialize_a10_historical_dataset",
        description="Operator runner for the accepted A10 historical dataset.",
    )
    # `required=True`: there is no implicit action, least of all a download.
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("preflight", help="one live Binance klines request; persists nothing")
    for name, help_text in (
        ("materialize", "acquire the dataset, then verify it"),
        ("verify", "verify an existing persisted dataset"),
        ("status", "operational progress only; not verification"),
    ):
        command = sub.add_parser(name, help=help_text)
        command.add_argument(
            "--root", required=True, help="dataset root; must be OUTSIDE this repository"
        )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "preflight":
            with BinanceSpotProvider(settings.binance_base_url) as provider:
                return run_preflight(provider)
        root = resolve_root(args.root)
        if args.command == "materialize":
            return run_materialize(root)
        if args.command == "verify":
            return run_verify(root)
        return run_status(root)
    except OperatorError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
