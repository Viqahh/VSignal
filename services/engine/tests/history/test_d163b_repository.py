from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import UUID

from app.history.repository import _entry_row_to_dict


def test_repository_projects_exact_cross_asset_data_observation() -> None:
    timestamp = datetime(2026, 9, 23, 12, tzinfo=UTC)
    row = SimpleNamespace(
        _mapping={
            "id": UUID("11111111-1111-1111-1111-111111111111"),
            "owner_key": "a" * 64,
            "history_schema_version": "history-entry-v0.1",
            "artifact_type": "CROSS_ASSET_ANALYSIS",
            "artifact_contract_version": "cross-asset-analysis-v0.1",
            "symbol": "WTIUSD",
            "timeframe": "D1",
            "analysis_open_time": timestamp,
            "market_data_as_of": timestamp,
            "market_data_provider": "ALPHA_VANTAGE",
            "data_observation": "2026-09-22",
            "technical_bias": "BUY",
            "feature_version": "cross-asset-features-v0.1",
            "strategy_version": "TREND_FOLLOWING",
            "risk_version": "cross-asset-risk-v0.1",
            "risk_status": "AVAILABLE",
            "artifact_status": "DETERMINISTIC_FALLBACK",
            "reconciliation_classification": None,
            "image_digest": None,
            "payload_json": "{}",
            "payload_digest": "b" * 64,
            "idempotency_key": UUID("22222222-2222-2222-2222-222222222222"),
            "saved_at": timestamp,
        }
    )

    assert _entry_row_to_dict(row)["data_observation"] == "2026-09-22"
