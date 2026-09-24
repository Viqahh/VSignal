"""One-shot D163F Twelve Data verification; operator-safe output only."""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime, timedelta

from app.cross_asset.capability import (
    TWELVE_DATA_CANDIDATES,
    CandidateProbe,
    CapabilityStatus,
    DataKind,
)
from app.cross_asset.preflight import run_free_preflight
from app.cross_asset.settings import CrossAssetSettings

INSTRUMENTS = ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "XAUUSD")
TIMEFRAMES = ("M1", "M5", "M30", "H1", "H4", "D1")


def _wait_for_fresh_minute() -> None:
    now = datetime.now(UTC)
    boundary = now.replace(second=0, microsecond=0) + timedelta(minutes=1, seconds=3)
    time.sleep((boundary - now).total_seconds())


def main() -> None:
    settings = CrossAssetSettings()
    if not settings.has_twelve_data_credential():
        print("TWELVE_DATA_API_KEY=MISSING", flush=True)
        return

    spent = 0
    for instrument in INSTRUMENTS:
        _wait_for_fresh_minute()
        for timeframe in TIMEFRAMES:
            probe = CandidateProbe(
                provider="TWELVE_DATA",
                instrument=instrument,
                data_kind=(
                    DataKind.D1_CANDLES
                    if timeframe == "D1"
                    else DataKind.INTRADAY_CANDLES
                ),
                candidate_ticker=TWELVE_DATA_CANDIDATES[instrument],
                timeframe=timeframe,
            )
            report = run_free_preflight(settings=settings, plan=(probe,))
            result = report[0]
            spent += report.total_requests
            print(json.dumps(result.model_dump(mode="json"), sort_keys=True), flush=True)
            if (
                result.status is CapabilityStatus.BLOCKED
                and result.note == "free-tier request limit reached"
            ):
                print(json.dumps({"stopped": "FREE_TIER_LIMIT", "requests": spent}), flush=True)
                return
    print(json.dumps({"completed": True, "requests": spent}), flush=True)


if __name__ == "__main__":
    main()
