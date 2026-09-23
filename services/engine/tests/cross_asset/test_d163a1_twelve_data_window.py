"""D163A.1 Twelve Data free-window evidence regressions — offline only."""

from app.cross_asset import VERIFIED_CAPABILITIES, DataKind


def test_d163a1_01_exact_five_passes_are_recorded_as_m15_only():
    passed = {"EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "XAUUSD"}

    for instrument in passed:
        records = [
            record
            for record in VERIFIED_CAPABILITIES[instrument]
            if record.verified_in == "D163A1"
        ]
        assert len(records) == 1
        record = records[0]
        assert record.provider == "TWELVE_DATA"
        assert record.instrument == instrument
        assert record.data_kind is DataKind.INTRADAY_CANDLES
        assert record.timeframe == "M15"


def test_d163a1_02_blocked_silver_is_not_evidence():
    assert not any(
        record.verified_in == "D163A1"
        for record in VERIFIED_CAPABILITIES["XAGUSD"]
    )


def test_d163a1_03_no_other_timeframe_is_implied():
    for instrument in ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "XAUUSD"):
        record = next(
            record
            for record in VERIFIED_CAPABILITIES[instrument]
            if record.verified_in == "D163A1"
        )
        assert record.timeframe == "M15"
        assert record.timeframe not in {"M1", "M5", "M30", "H1", "H4", "D1"}
