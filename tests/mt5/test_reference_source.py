from pathlib import Path


def test_reference_ea_is_read_only_and_uses_closed_bars():
    source = (Path(__file__).parents[2] / "mt5" / "VSigReference.mq5").read_text()
    assert "CopyRates(symbol,PERIODS[period],1,121,bars)" in source
    assert "SymbolInfoSessionTrade" in source
    assert "TimeTradeServer()" in source and "TimeGMT()" in source
    for forbidden in ("OrderSend(", "SendNotification(", "WebRequest(", "ChartOpen("):
        assert forbidden not in source
