"""A10B3B one-shot old-window preflight. Default is a zero-request plan."""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import asdict

from app.cross_asset.providers import CrossAssetProviderId
from app.cross_asset.settings import CrossAssetSettings
from app.historical_evaluation.preflight import (
    HISTORICAL_PREFLIGHT_PLAN,
    PROVIDER_BUDGETS,
    HistoricalPreflightProbe,
    HistoricalPreflightTransport,
    run_historical_preflight,
)

_MIN_REQUEST_INTERVAL = {
    CrossAssetProviderId.TWELVE_DATA: 8.0,
    CrossAssetProviderId.MASSIVE: 13.0,
    CrossAssetProviderId.FMP: 0.0,
}


def _safe(value: object) -> object:
    if hasattr(value, "value"):
        return value.value  # type: ignore[union-attr]
    return value


def _payload(item: object) -> dict[str, object]:
    return {key: _safe(value) for key, value in asdict(item).items()}


def _plan_line(index: int, probe: HistoricalPreflightProbe) -> dict[str, object]:
    provider_index = sum(
        item.provider is probe.provider
        for item in HISTORICAL_PREFLIGHT_PLAN[:index]
    ) + 1
    return {
        "mode": "PLAN",
        "request": index + 1,
        "total_budget": len(HISTORICAL_PREFLIGHT_PLAN),
        "provider": probe.provider.value,
        "provider_request": provider_index,
        "provider_budget": PROVIDER_BUDGETS[probe.provider],
        "instrument": probe.instrument,
        "timeframe": probe.timeframe,
        "requested_start": probe.requested_start,
        "requested_end": probe.requested_end,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--live",
        action="store_true",
        help="execute the frozen plan once; without this flag, print the plan only",
    )
    args = parser.parse_args()

    for index, probe in enumerate(HISTORICAL_PREFLIGHT_PLAN):
        print(json.dumps(_plan_line(index, probe), sort_keys=True), flush=True)
    if not args.live:
        print(json.dumps({"mode": "DRY_RUN", "requests": 0}), flush=True)
        return

    settings = CrossAssetSettings()
    last_request: dict[CrossAssetProviderId, float] = {}
    with HistoricalPreflightTransport(settings) as transport:

        def execute(probe: HistoricalPreflightProbe):
            interval = _MIN_REQUEST_INTERVAL[probe.provider]
            wait = interval - (time.monotonic() - last_request.get(probe.provider, 0.0))
            if wait > 0:
                time.sleep(wait)
            last_request[probe.provider] = time.monotonic()
            return transport.execute(probe)

        report = run_historical_preflight(
            execute=execute,
            has_credential=transport.has_credential,
        )

    for result in report.results:
        print(json.dumps(_payload(result), sort_keys=True), flush=True)
    print(
        json.dumps(
            {
                "mode": "LIVE_COMPLETE",
                "requests": {
                    provider.value: count for provider, count in report.request_counts
                },
                "total_requests": report.total_requests,
            },
            sort_keys=True,
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
