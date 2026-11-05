from __future__ import annotations

from app.api import cross_asset_analysis_service as service_module
from app.api.cross_asset_analysis_service import (
    LiveCrossAssetMarketDataGateway,
    resolve_runtime_capability,
)
from app.cross_asset.capability import VERIFIED_CAPABILITIES, DataKind

ALL_TIMEFRAMES = ("M1", "M5", "M15", "M30", "H1", "H4", "D1")
FX = ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD")


def test_d163f_records_only_the_29_pass_results() -> None:
    for instrument in FX:
        records = VERIFIED_CAPABILITIES[instrument]
        assert {record.timeframe for record in records} == set(ALL_TIMEFRAMES)
        assert sum(record.verified_in == "D163F" for record in records) == 6

    gold = tuple(
        record
        for record in VERIFIED_CAPABILITIES["XAUUSD"]
        if record.verified_in in {"D163A1", "D163F"}
    )
    assert {
        record.timeframe for record in gold if record.timeframe is not None
    } == set(ALL_TIMEFRAMES[:-1])
    assert not any(
        record.verified_in == "D163F" and record.timeframe == "D1"
        for record in gold
    )
    assert all(
        record.provider == "TWELVE_DATA"
        and record.data_kind
        is (DataKind.D1_CANDLES if record.timeframe == "D1" else DataKind.INTRADAY_CANDLES)
        for instrument in (*FX, "XAUUSD")
        for record in VERIFIED_CAPABILITIES[instrument]
        if record.verified_in == "D163F"
    )


def test_d163f_leaves_non_candidates_unchanged() -> None:
    for instrument in ("XAGUSD", "WTIUSD", "BRENTUSD", "SPX", "DJI", "NDX", "DAX40"):
        assert not any(
            record.verified_in == "D163F"
            for record in VERIFIED_CAPABILITIES[instrument]
        )


def test_gateway_dispatches_exact_twelve_timeframe(monkeypatch) -> None:
    calls: list[tuple[str, str | None, int]] = []

    class FakeTwelve:
        def __init__(self, *, clock):
            self.clock = clock

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def fetch_candles(self, *, instrument: str, timeframe: str, limit: int):
            calls.append((instrument, timeframe, limit))
            return ()

        def fetch_daily(self, *, instrument: str, limit: int):
            calls.append((instrument, None, limit))
            return ()

    monkeypatch.setattr(service_module, "TwelveDataCrossAssetProvider", FakeTwelve)
    gateway = LiveCrossAssetMarketDataGateway()
    gateway.fetch(
        resolve_runtime_capability(instrument="EURUSD", timeframe="H1"),
        instrument="EURUSD",
        limit=120,
    )
    gateway.fetch(
        resolve_runtime_capability(instrument="EURUSD", timeframe="D1"),
        instrument="EURUSD",
        limit=120,
    )
    assert calls == [("EURUSD", "H1", 120), ("EURUSD", None, 120)]
