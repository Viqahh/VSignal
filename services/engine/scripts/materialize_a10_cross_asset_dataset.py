"""A10B3C operator for the external cross-asset v0.2 component."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.cross_asset.providers import CrossAssetProviderId  # noqa: E402
from app.cross_asset.settings import CrossAssetSettings  # noqa: E402
from app.historical_evaluation.cross_asset_acquisition import (  # noqa: E402
    CrossAssetHistoricalTransport,
    acquire_cross_asset_component,
)
from app.historical_evaluation.cross_asset_dataset import (  # noqa: E402
    CROSS_ASSET_SERIES_KEYS,
    init_cross_asset_snapshot,
    read_cross_asset_state,
    seal_composite_manifest,
    series_paths,
    verify_composite_manifest,
)
from app.historical_evaluation.dataset import (  # noqa: E402
    FROZEN_WINDOW_END,
    FROZEN_WINDOW_START,
)
from app.historical_evaluation.multimarket import (  # noqa: E402
    ACCEPTED_CRYPTO_DATASET_HASH,
)
from app.historical_evaluation.persistence import verify_persisted_dataset  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[3]


class OperatorError(Exception):
    pass


def resolve_root(raw: str) -> Path:
    root = Path(raw).expanduser().resolve()
    if root == REPO_ROOT or REPO_ROOT in root.parents:
        raise OperatorError(f"refusing a dataset root inside the repository: {root}")
    return root


def _check_root(root: Path) -> None:
    if not root.exists():
        return
    if not root.is_dir():
        raise OperatorError("dataset root is not a directory")
    entries = list(root.iterdir())
    if entries and not (root / "snapshot.json").exists():
        raise OperatorError("refusing a non-empty directory without an A10B3C snapshot")


def _crypto_hash(crypto_root: Path) -> str:
    manifest = verify_persisted_dataset(crypto_root)
    if manifest.dataset_hash != ACCEPTED_CRYPTO_DATASET_HASH:
        raise OperatorError("crypto v0.1 verification does not match accepted evidence")
    return manifest.dataset_hash


def _print_plan(root: Path) -> None:
    print("A10B3C SANITIZED PLAN", flush=True)
    print(f"external_root={root}", flush=True)
    print(
        f"window=[{FROZEN_WINDOW_START.isoformat()}, {FROZEN_WINDOW_END.isoformat()})",
        flush=True,
    )
    print(f"included_cells={len(CROSS_ASSET_SERIES_KEYS)}", flush=True)
    for key in CROSS_ASSET_SERIES_KEYS:
        print(
            json.dumps(
                {
                    "provider": key.provider.value,
                    "instrument": key.instrument,
                    "timeframe": key.timeframe,
                },
                sort_keys=True,
            ),
            flush=True,
        )


def _print_manifest(manifest: dict[str, object]) -> None:
    series = manifest["series"]
    assert isinstance(series, list)
    total = sum(
        item["candle_count"]
        for item in series
        if isinstance(item, dict) and isinstance(item.get("candle_count"), int)
    )
    print("VERIFIED COMPOSITE DATASET")
    print(f"dataset_version={manifest['dataset_version']}")
    print(f"series={len(series)}")
    print(f"cross_asset_candles={total}")
    print(f"composite_hash={manifest['composite_hash']}")


def run_status(root: Path) -> int:
    print("OPERATIONAL STATUS — NOT DATASET VERIFICATION")
    total_requests = 0
    complete = 0
    for key in CROSS_ASSET_SERIES_KEYS:
        state = read_cross_asset_state(series_paths(root, key), key)
        if state is None:
            print(f"{key.instrument:<7} {key.timeframe:<3} NOT_STARTED")
            continue
        total_requests += state.request_count
        complete += state.status == "COMPLETE"
        print(
            f"{key.instrument:<7} {key.timeframe:<3} {state.status:<11} "
            f"candles={state.committed_candle_count} requests={state.request_count}"
        )
    print(f"complete={complete}/{len(CROSS_ASSET_SERIES_KEYS)} requests={total_requests}")
    return 0


def run_materialize(root: Path, crypto_root: Path) -> int:
    _check_root(root)
    _print_plan(root)
    settings = CrossAssetSettings()
    if not settings.has_twelve_data_credential() or not settings.has_fmp_credential():
        raise OperatorError("required configured provider credential is missing")
    crypto_hash = _crypto_hash(crypto_root)
    init_cross_asset_snapshot(root)
    last_twelve_request = 0.0

    def pace(provider: CrossAssetProviderId) -> None:
        nonlocal last_twelve_request
        if provider is not CrossAssetProviderId.TWELVE_DATA:
            return
        remaining = 8.0 - (time.monotonic() - last_twelve_request)
        if remaining > 0:
            time.sleep(remaining)
        last_twelve_request = time.monotonic()

    with CrossAssetHistoricalTransport(settings) as transport:
        acquire_cross_asset_component(transport, root, before_request=pace)
    seal_composite_manifest(root, crypto_dataset_hash=crypto_hash)
    first = verify_composite_manifest(root, crypto_dataset_hash=crypto_hash)
    second = verify_composite_manifest(root, crypto_dataset_hash=crypto_hash)
    if first != second:
        raise OperatorError("independent composite verification passes disagree")
    _print_manifest(first)
    return 0


def run_verify(root: Path, crypto_root: Path) -> int:
    crypto_hash = _crypto_hash(crypto_root)
    first = verify_composite_manifest(root, crypto_dataset_hash=crypto_hash)
    second = verify_composite_manifest(root, crypto_dataset_hash=crypto_hash)
    if first != second:
        raise OperatorError("independent composite verification passes disagree")
    _print_manifest(first)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("plan", "status", "materialize", "verify"))
    parser.add_argument("--root", required=True)
    parser.add_argument("--crypto-root")
    args = parser.parse_args()
    root = resolve_root(args.root)
    if args.command == "plan":
        _print_plan(root)
        return 0
    if args.command == "status":
        return run_status(root)
    if not args.crypto_root:
        raise OperatorError("--crypto-root is required for materialize/verify")
    crypto_root = resolve_root(args.crypto_root)
    if args.command == "materialize":
        return run_materialize(root, crypto_root)
    return run_verify(root, crypto_root)


if __name__ == "__main__":
    raise SystemExit(main())
