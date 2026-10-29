"""Offline guardrails for the manually installed MT5-2A script."""

from pathlib import Path
import unittest


SOURCE = (Path(__file__).resolve().parents[2] / "mt5/VSigMonexSnapshot.mq5").read_text()


class SnapshotSourceTests(unittest.TestCase):
    def test_demo_server_symbol_and_connection_gate_precede_file_write(self):
        for required in (
            "ACCOUNT_TRADE_MODE_DEMO",
            'AccountInfoString(ACCOUNT_SERVER) != "Monex-Demo"',
            "_Symbol != SYMBOL_NAME",
            "TERMINAL_CONNECTED",
        ):
            self.assertIn(required, SOURCE)
        self.assertLess(SOURCE.index("ACCOUNT_TRADE_MODE_DEMO"), SOURCE.index("FileOpen("))

    def test_only_position_one_is_exported_as_completed_ohlc(self):
        self.assertIn("CopyRates(SYMBOL_NAME, period, 1, 1, completed)", SOURCE)
        self.assertIn("CopyRates(SYMBOL_NAME, period, 0, 1, running)", SOURCE)
        self.assertIn("closed = completed[0]", SOURCE)
        self.assertIn("running_open = running[0].time", SOURCE)
        self.assertIn("ValidBar(closed)", SOURCE)
        self.assertNotIn("ValidBar(running[0])", SOURCE)

    def test_invalid_properties_tick_bars_and_sessions_refuse_before_file_open(self):
        for required in (
            "tick.time_msc <= 0",
            "tick.ask < tick.bid",
            "MathIsValidNumber(bar.close)",
            "bar.low <= bar.close && bar.close <= bar.high",
            "session_count == 0",
            "!ReadBars(PERIOD_M15",
            "!ReadBars(PERIOD_H1",
        ):
            self.assertIn(required, SOURCE)
            self.assertLess(SOURCE.index(required), SOURCE.index("FileOpen("))

    def test_local_only_no_sensitive_fields_or_forbidden_calls(self):
        self.assertRegex(SOURCE, r"FileOpen\(filename, FILE_WRITE\|FILE_TXT\|FILE_ANSI")
        self.assertIn("quote_freshness=UNVERIFIED", SOURCE)
        self.assertIn("UTC offset and DST UNVERIFIED", SOURCE)
        self.assertNotIn("FILE_COMMON", SOURCE)
        self.assertNotIn("#import", SOURCE)
        self.assertNotRegex(
            SOURCE,
            r"\b(?:OrderSend|CTrade|WebRequest|Socket\w*|AccountInfoDouble|"
            r"History\w*|Position\w*|ACCOUNT_LOGIN|ACCOUNT_BALANCE|"
            r"ACCOUNT_NAME|ACCOUNT_COMPANY|FileOpenHistory)\b",
        )


if __name__ == "__main__":
    unittest.main()
