"""D163G.2 scanner eligibility is derived from accepted OHLC evidence."""

from app.scanner import CANONICAL_SCANNER_UNIVERSE, eligible_scanner_universe

#: Cross-assets with accepted intraday OHLC evidence. Silver and US100 are
#: here on cTrader evidence; NDX is in no scan at all, because the official
#: cash index has no live provider and is not an alias for US100.
INTRADAY_CROSS = (
    "EURUSD",
    "GBPUSD",
    "USDJPY",
    "AUDUSD",
    "XAUUSD",
    "XAGUSD",
    "US100",
)


def test_all_seven_scanner_timeframes_have_an_evidence_driven_universe():
    for timeframe in ("M1", "M5", "M15", "M30", "H1", "H4"):
        assert eligible_scanner_universe(timeframe) == (
            *CANONICAL_SCANNER_UNIVERSE,
            *INTRADAY_CROSS,
        )
    assert eligible_scanner_universe("D1") == (
        *CANONICAL_SCANNER_UNIVERSE,
        *INTRADAY_CROSS[:-1],
        "SPX",
        "US100",
        "DJI",
    )
    for timeframe in ("M1", "M5", "M15", "M30", "H1", "H4", "D1"):
        assert "NDX" not in eligible_scanner_universe(timeframe)


def test_reference_only_unavailable_and_proxy_symbols_never_enter_scanner():
    forbidden = {
        "WTIUSD",
        "BRENTUSD",
        "DAX40",
        "GLD",
        "SLV",
        "USO",
        "QQQ",
        "ES",
        "NQ",
    }
    for timeframe in ("M1", "M5", "M15", "M30", "H1", "H4", "D1"):
        assert forbidden.isdisjoint(eligible_scanner_universe(timeframe))


def test_unsupported_timeframe_has_no_eligible_universe():
    assert eligible_scanner_universe("W1") == ()
