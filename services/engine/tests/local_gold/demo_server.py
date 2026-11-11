"""Synthetic loopback fixture for manual browser checks; never connects to MT5 or providers."""

from __future__ import annotations

import os
import secrets
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from fastapi import FastAPI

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
    return app


if __name__ == "__main__":
    import tempfile

    import uvicorn

    with tempfile.TemporaryDirectory(prefix="vsignal-synthetic-gold-") as directory:
        print("SYNTHETIC DEMO ONLY: no MT5, provider, notification or approved broker proof")
        app = create_demo(Path(directory) / "gold.db", Path(directory) / "gold-h1.db")
        uvicorn.run(app, host="127.0.0.1", port=8000)
