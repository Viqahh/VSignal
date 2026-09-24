"""One-shot D163F.1 Massive verification; operator-safe output only."""

from __future__ import annotations

import json
import time

from app.cross_asset.capability import D163F1_PROBE_PLAN, CapabilityStatus
from app.cross_asset.preflight import run_free_preflight
from app.cross_asset.settings import CrossAssetSettings


def main() -> None:
    settings = CrossAssetSettings()
    if not settings.has_massive_credential():
        print("MASSIVE_API_KEY=MISSING", flush=True)
        return

    spent = 0
    for index, probe in enumerate(D163F1_PROBE_PLAN):
        report = run_free_preflight(settings=settings, plan=(probe,))
        result = report[0]
        spent += report.total_requests
        print(json.dumps(result.model_dump(mode="json"), sort_keys=True), flush=True)
        if result.status is not CapabilityStatus.PASS:
            print(json.dumps({"stopped": result.status, "requests": spent}), flush=True)
            return
        if index + 1 < len(D163F1_PROBE_PLAN):
            # Massive Basic documents 5 calls/minute. This is pacing, not a
            # retry or poll: every candidate is still requested exactly once.
            time.sleep(13)
    print(json.dumps({"completed": True, "requests": spent}), flush=True)


if __name__ == "__main__":
    main()
