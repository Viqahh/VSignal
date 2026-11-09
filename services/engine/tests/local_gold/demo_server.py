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
from app.local_gold import ApprovedPolicy, BrokerEvidence, Journal

OWNER_TOKEN = "synthetic-owner-key-for-local-ui-only-0001"
BRIDGE_TOKEN = "synthetic-bridge-key-for-local-ui-only-0002"


def candles(now: datetime) -> tuple[CrossAssetCandle, ...]:
    latest = now.replace(minute=now.minute // 15 * 15, second=0, microsecond=0) - timedelta(
        minutes=15
    )
    start = latest - timedelta(minutes=15 * 59)
    return tuple(
        CrossAssetCandle(
            provider=CrossAssetProviderId.TWELVE_DATA,
            instrument="XAUUSD",
            asset_class="METAL",
            timeframe="M15",
            open_time=start + timedelta(minutes=15 * index),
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
    def fetch(self, *_args, **_kwargs):
        return candles(datetime.now(UTC))


def create_demo(db_path: Path) -> FastAPI:
    """Use the real comparison/decision route with synthetic data in a separate process."""
    now = datetime.now(UTC)
    latest = candles(now)[-1]
    policy = ApprovedPolicy(
        approval_id="SYNTHETIC-ONLY",
        chart_price_basis="BID",
        source_rights_id="SYNTHETIC-ONLY",
        utc_dst_proof_id="SYNTHETIC-ONLY",
        broker_utc_offset_seconds=0,
        valid_from_utc=now - timedelta(hours=1),
        valid_until_utc=now + timedelta(hours=1),
        max_bridge_lag_seconds=10,
        max_quote_age_seconds=600,
        max_bar_age_seconds=900,
        max_reference_age_seconds=900,
        max_price_delta=Decimal("0"),
        alert_expiry_seconds=60,
        cooldown_seconds=0,
        max_monitor_gap_seconds=600,
    )
    os.environ.update(
        VSIGNAL_LOCAL_GOLD_ENABLED="true",
        VSIGNAL_LOCAL_GOLD_OWNER_TOKEN=OWNER_TOKEN,
        VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN=BRIDGE_TOKEN,
        VSIGNAL_LOCAL_GOLD_DB=str(db_path),
    )
    os.environ.pop("VSIGNAL_LOCAL_GOLD_APPROVED_POLICY", None)
    gold_api._policy = lambda: policy
    gold_api.LiveCrossAssetMarketDataGateway = SyntheticGateway
    Journal(db_path).ingest(
        BrokerEvidence(
            nonce=secrets.token_hex(16),
            chart_price_basis="BID",
            tick_time_msc_raw=int(now.timestamp() * 1000),
            snapshot_sha256=f"{int(now.timestamp() * 1000):064x}",
            bridge_read_before_utc=now - timedelta(seconds=2),
            bridge_read_after_utc=now,
            file_modified_utc=now - timedelta(seconds=2),
            terminal_capture_utc=now,
            tick_time_server=(now - timedelta(seconds=1)).replace(tzinfo=None),
            closed_open_server=latest.open_time.replace(tzinfo=None),
            running_open_server=(latest.open_time + timedelta(minutes=15)).replace(tzinfo=None),
            bid=latest.close,
            ask=latest.close + Decimal("0.1"),
            open=latest.open,
            high=latest.high,
            low=latest.low,
            close=latest.close,
        )
    )
    app = FastAPI(title="VSignal SYNTHETIC local Gold demo")
    app.include_router(gold_api.router)
    app.include_router(gold_exec_api.router)
    return app


if __name__ == "__main__":
    import tempfile

    import uvicorn

    with tempfile.TemporaryDirectory(prefix="vsignal-synthetic-gold-") as directory:
        print("SYNTHETIC DEMO ONLY: no MT5, provider, notification or approved broker proof")
        uvicorn.run(create_demo(Path(directory) / "gold.db"), host="127.0.0.1", port=8000)
