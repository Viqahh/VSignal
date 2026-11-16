"""Synthetic loopback fixture for manual browser checks; never connects to MT5 or providers."""

from __future__ import annotations

import os
import secrets
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from fastapi import FastAPI, Request

from app.api import local_gold as gold_api
from app.api import local_gold_exec as gold_exec_api
from app.cross_asset.providers import CrossAssetCandle, CrossAssetProviderId
from app.local_gold import ApprovedPolicy, BrokerEvidence, Journal, completed_bar, period

OWNER_TOKEN = "synthetic-owner-key-for-local-ui-only-0001"
BRIDGE_TOKEN = "synthetic-bridge-key-for-local-ui-only-0002"


def candles(now: datetime, timeframe: str = "M15") -> tuple[CrossAssetCandle, ...]:
    step = period(timeframe)
    latest = completed_bar(now, timeframe)
    start = latest - step * 59
    return tuple(
        CrossAssetCandle(
            provider=CrossAssetProviderId.TWELVE_DATA,
            instrument="XAUUSD",
            asset_class="METAL",
            timeframe=timeframe,
            open_time=start + step * index,
            open=Decimal("2500") + index,
            high=Decimal("2503") + index,
            low=Decimal("2499") + index,
            close=Decimal("2502") + index,
            volume=None,
            is_closed=True,
        )
        for index in range(60)
    )


class SyntheticGateway:
    def fetch(self, capability=None, *_args, **_kwargs):
        timeframe = getattr(capability, "timeframe", None) or "M15"
        return candles(datetime.now(UTC), timeframe)


def synthetic_policy(now: datetime, timeframe: str = "M15") -> ApprovedPolicy:
    """Synthetic approval for one timeframe. Names no real approval."""
    seconds = int(period(timeframe).total_seconds())
    return ApprovedPolicy(
        approval_id="SYNTHETIC-ONLY" if timeframe == "M15" else f"SYNTHETIC-ONLY-{timeframe}",
        timeframe=timeframe,
        chart_price_basis="BID",
        reference_price_basis="BID",
        reference_basis_proof_id="SYNTHETIC-ONLY",
        source_rights_id="SYNTHETIC-ONLY",
        utc_dst_proof_id="SYNTHETIC-ONLY",
        broker_utc_offset_seconds=0,
        valid_from_utc=now - timedelta(hours=1),
        valid_until_utc=now + timedelta(hours=1),
        max_bridge_lag_seconds=10,
        max_quote_age_seconds=600,
        max_bar_age_seconds=seconds,
        max_reference_age_seconds=seconds,
        max_price_delta=Decimal("0"),
        alert_expiry_seconds=60,
        cooldown_seconds=0,
        max_monitor_gap_seconds=600 if timeframe == "M15" else seconds,
    )


def seed(journal: Journal, now: datetime) -> None:
    """One synthetic capture of the journal timeframe's completed candle."""
    latest = candles(now, journal.timeframe)[-1]
    journal.ingest(
        BrokerEvidence(
            nonce=secrets.token_hex(16),
            timeframe=journal.timeframe,
            chart_price_basis="BID",
            tick_time_msc_raw=int(now.timestamp() * 1000),
            snapshot_sha256=f"{int(now.timestamp() * 1000):064x}",
            bridge_read_before_utc=now - timedelta(seconds=2),
            bridge_read_after_utc=now,
            file_modified_utc=now - timedelta(seconds=2),
            terminal_capture_utc=now,
            tick_time_server=(now - timedelta(seconds=1)).replace(tzinfo=None),
            closed_open_server=latest.open_time.replace(tzinfo=None),
            running_open_server=(latest.open_time + period(journal.timeframe)).replace(
                tzinfo=None
            ),
            bid=latest.close,
            ask=latest.close + Decimal("0.1"),
            open=latest.open,
            high=latest.high,
            low=latest.low,
            close=latest.close,
        )
    )


def create_demo(db_path: Path, h1_db_path: Path | None = None) -> FastAPI:
    """Use the real comparison/decision route with synthetic data in a separate process.

    With `h1_db_path` the H1 journal is configured too, with its own synthetic
    H1 approval; without it H1 stays unconfigured and its routes refuse, as in
    any environment that has not approved H1.
    """
    now = datetime.now(UTC)
    policy = synthetic_policy(now)
    os.environ.update(
        VSIGNAL_LOCAL_GOLD_ENABLED="true",
        VSIGNAL_LOCAL_GOLD_OWNER_TOKEN=OWNER_TOKEN,
        VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN=BRIDGE_TOKEN,
        VSIGNAL_LOCAL_GOLD_DB=str(db_path),
    )
    os.environ.pop("VSIGNAL_LOCAL_GOLD_APPROVED_POLICY", None)
    gold_api._policy = lambda: policy
    gold_api.LiveCrossAssetMarketDataGateway = SyntheticGateway
    seed(Journal(db_path), now)
    for name in ("VSIGNAL_LOCAL_GOLD_H1_DB", "VSIGNAL_LOCAL_GOLD_H1_APPROVED_POLICY"):
        os.environ.pop(name, None)
    if h1_db_path is not None:
        # H1 goes through the real approval-file reader, never a patched one,
        # so it shares nothing with the M15 policy above.
        h1_policy_path = h1_db_path.with_suffix(".policy.json")
        h1_policy_path.write_text(synthetic_policy(now, "H1").model_dump_json())
        os.environ["VSIGNAL_LOCAL_GOLD_H1_DB"] = str(h1_db_path)
        os.environ["VSIGNAL_LOCAL_GOLD_H1_APPROVED_POLICY"] = str(h1_policy_path)
        seed(Journal(h1_db_path, "H1"), now)
    app = FastAPI(title="VSignal SYNTHETIC local Gold demo")
    app.include_router(gold_api.router)
    app.include_router(gold_exec_api.router)

    @app.get(f"{gold_api.router.prefix}/synthetic-demo")
    def synthetic_demo(request: Request) -> dict:
        """Say, server-side, that this is the synthetic demo and not an engine.

        The G8A scheduler refuses to request a cycle from a backend that cannot
        answer this, so the marker must come from the target itself rather than
        from a flag on the scheduler's command line. It lives here, on the test
        fixture, and deliberately **not** in `app/api/local_gold.py`: a real
        owner-local engine has no such route and answers 404, which is what
        makes the distinction real.

        It is behind the same owner guard as every other route and discloses
        nothing: no price, approval, token or account, only what kind of
        environment this is. `SYNTHETIC_DEMO` is
        `mt5.local_gold_scheduler.SYNTHETIC_MARKER`, repeated as a literal
        because this fixture must not import from `mt5/` — the documented run
        command puts only `services/engine` on the path.
        """
        gold_api._guard(request)
        return {
            "environment": "SYNTHETIC_DEMO",
            "prices": "SYNTHETIC",
            "broker": "NONE",
            "provider": "NONE",
            "orders": "NONE",
        }

    return app


def scheduler_files(directory: Path, now: datetime) -> dict[str, Path]:
    """The files the G8A scheduler needs beside this demo, all synthetic.

    The scheduler is a separate process: it reads an approved-policy *window*
    to decide whether it may cycle at all, and it writes its own state file,
    which this engine then reads to report scheduler health. Both are written
    here so one command line can start a demo the scheduler can drive, and
    neither names a real approval.
    """
    paths = {"state": directory / "scheduler.json"}
    for timeframe in ("M15", "H1"):
        path = directory / f"scheduler-policy-{timeframe}.json"
        path.write_text(synthetic_policy(now, timeframe).model_dump_json())
        paths[timeframe] = path
    # The engine reports the scheduler it is pointed at, and nothing else.
    os.environ["VSIGNAL_LOCAL_GOLD_SCHEDULER_STATE"] = str(paths["state"])
    return paths


if __name__ == "__main__":
    import tempfile

    import uvicorn

    # An explicit directory keeps the demo's files where the owner can read
    # them after a run; without one they live in a temporary directory.
    requested = os.environ.get("VSIGNAL_LOCAL_GOLD_DEMO_DIR", "")
    holder = None if requested else tempfile.TemporaryDirectory(prefix="vsignal-synthetic-gold-")
    directory = Path(requested) if requested else Path(holder.name)  # type: ignore[union-attr]
    directory.mkdir(parents=True, exist_ok=True)
    try:
        print("SYNTHETIC DEMO ONLY: no MT5, provider, notification or approved broker proof")
        app = create_demo(directory / "gold.db", directory / "gold-h1.db")
        files = scheduler_files(directory, datetime.now(UTC))
        print(f"scheduler state: {files['state']}")
        print(f"scheduler policy: M15={files['M15']} H1={files['H1']}")
        uvicorn.run(app, host="127.0.0.1", port=8000)
    finally:
        if holder is not None:
            holder.cleanup()
