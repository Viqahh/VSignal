from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.api import cross_asset_analysis_service as service_module
from app.api.cross_asset_analysis_service import (
    LiveCrossAssetMarketDataGateway,
    resolve_runtime_capability,
)
from app.cross_asset.capability import DataKind, verified_capabilities_for
from app.cross_asset.quotes import ReferenceSeriesPoint
from app.cross_asset.runtime import DataShape

NOW = datetime(2026, 9, 24, tzinfo=UTC)


def _points(instrument: str) -> tuple[ReferenceSeriesPoint, ...]:
    return tuple(
        ReferenceSeriesPoint(
            provider="ALPHA_VANTAGE",
            instrument=instrument,
            observed_on=(NOW - timedelta(days=index)).date(),
            value=Decimal("30") + index,
        )
        for index in range(3)
    )


def test_d163d_evidence_is_exact() -> None:
    evidence = tuple(
        item
        for item in verified_capabilities_for("XAGUSD")
        if item.verified_in == "D163D"
    )
    assert len(evidence) == 1
    item = evidence[0]
    assert item.provider == "ALPHA_VANTAGE"
    assert item.instrument == "XAGUSD"
    assert item.data_kind is DataKind.DAILY_REFERENCE
    assert item.timeframe is None
    assert item.verified_in == "D163D"


def test_gateway_dispatches_silver_to_metal_and_oil_to_crude(monkeypatch) -> None:
    calls: list[tuple[str, str]] = []

    class Provider:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            pass

        def fetch_metal_daily(self, *, instrument: str, limit: int):
            calls.append(("metal", instrument))
            return _points(instrument)

        def fetch_crude_daily(self, *, instrument: str, limit: int):
            calls.append(("crude", instrument))
            return _points(instrument)

    monkeypatch.setattr(service_module, "AlphaVantageCrossAssetProvider", Provider)
    gateway = LiveCrossAssetMarketDataGateway()

    silver = resolve_runtime_capability(instrument="XAGUSD", timeframe=None)
    assert silver.data_shape is DataShape.DAILY_REFERENCE
    gateway.fetch(silver, instrument="XAGUSD", limit=120)
    for instrument in ("WTIUSD", "BRENTUSD"):
        capability = resolve_runtime_capability(instrument=instrument, timeframe=None)
        gateway.fetch(capability, instrument=instrument, limit=120)

    assert calls == [
        ("metal", "XAGUSD"),
        ("crude", "WTIUSD"),
        ("crude", "BRENTUSD"),
    ]
