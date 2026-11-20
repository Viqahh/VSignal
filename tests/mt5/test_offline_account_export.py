import io
import json
import os
import stat
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

from mt5.account_export import (
    MAX_AGE_SECONDS,
    broker_snapshot,
    main,
    observe,
    parse_export,
    read_export,
    write_owner_only,
)
from mt5.offline_compare import InvalidInput

FIXTURE = Path(__file__).parent / "fixtures" / "monex_account_2026-11-10_redacted.txt"
NOW = datetime(2026, 11, 10, 12, 0, 0, tzinfo=UTC)

BASE = {
    "account_mode": "DEMO", "server": "Monex-Demo", "symbol": "XAUUSD.m",
    "credentials": "NONE", "trading_capability": "NONE; read-only observation",
    "timestamp_basis": "broker/server chart time; UTC offset and DST UNVERIFIED",
    "quote_freshness": "UNVERIFIED", "masked_login": "*****123",
    "account_currency": "USD", "leverage": "100",
    "balance": "10000.00", "equity": "9987.60", "free_margin": "9775.26",
    "used_margin": "212.34", "margin_level_percent": "4703.59",
    "floating_profit": "-12.40", "positions_total": "1",
    "positions_symbol_count": "1", "positions_symbol_long_volume": "0.01",
    "positions_symbol_short_volume": "0.00",
    "tick_time_server": "2026.11.10 10:50:29", "tick_time_msc_raw": "1794826229990",
    "bid": "4027.91", "ask": "4028.11", "digits": "2", "point": "0.01",
    "tick_size": "0.01", "tick_value": "1", "contract_size": "100",
    "volume_min": "0.01", "volume_step": "0.01", "volume_max": "50.00",
    "spread_mode": "FLOATING",
    "spread_points": "20", "stops_level_points": "0", "freeze_level_points": "0",
    "chart_price_basis": "BID", "profit_currency": "USD",
}
FLAT = {"positions_total": "0", "positions_symbol_count": "0",
        "positions_symbol_long_volume": "0.00", "positions_symbol_short_volume": "0.00",
        "used_margin": "0.00", "margin_level_percent": "0.00", "floating_profit": "0.00",
        "equity": "10000.00", "free_margin": "10000.00"}


def export(drop=None, **changes):
    fields = dict(BASE)
    fields.update(changes)
    if drop is not None:
        fields.pop(drop)
    return "VSignal MT5 account read-only snapshot\r\n" + "".join(
        f"{k}={v}\r\n" for k, v in fields.items())


class ParseTest(unittest.TestCase):
    def test_valid_export_reports_masked_identity_and_aggregate_positions(self):
        parsed = parse_export(export())
        self.assertEqual(parsed["fields"]["masked_login"], "*****123")
        self.assertEqual(parsed["counts"]["positions_total"], 1)
        self.assertEqual(str(parsed["money"]["equity"]), "9987.60")

    def test_shipped_fixture_is_valid(self):
        self.assertTrue(parse_export(FIXTURE.read_bytes().decode()))

    def test_flat_account_with_no_positions_is_valid(self):
        self.assertTrue(parse_export(export(**FLAT)))

    def test_another_demo_broker_uses_the_same_read_only_contract(self):
        parsed = parse_export(export(server="Broker-Other-Demo", symbol="GOLDx"))
        self.assertEqual(parsed["fields"]["server"], "Broker-Other-Demo")
        self.assertEqual(parsed["fields"]["symbol"], "GOLDx")

    def test_rejects_wrong_identity_or_capability_claim(self):
        for key, value in (("account_mode", "REAL"), ("account_mode", "CONTEST"),
                           ("server", "bad/server"), ("symbol", "bad/symbol"),
                           ("credentials", "STORED"),
                           ("trading_capability", "ORDER_SEND"),
                           ("quote_freshness", "VERIFIED"),
                           ("timestamp_basis", "UTC")):
            with self.subTest(key=key, value=value), self.assertRaises(InvalidInput):
                parse_export(export(**{key: value}))

    def test_rejects_unmasked_or_malformed_login(self):
        for value in ("123456789", "*12", "****abc", "***1234x", "*****12"):
            with self.subTest(value=value), self.assertRaises(InvalidInput):
                parse_export(export(masked_login=value))

    def test_rejects_any_field_outside_the_contract(self):
        for extra in ("login=123456789", "password=hunter2", "investor_password=x",
                      "position_ticket=550123456", "token=abc"):
            with self.subTest(extra=extra), self.assertRaises(InvalidInput):
                parse_export(export() + extra + "\r\n")

    def test_rejects_missing_duplicate_and_malformed_lines(self):
        with self.assertRaises(InvalidInput):
            parse_export(export(drop="balance"))
        with self.assertRaises(InvalidInput):
            parse_export(export() + "balance=1.00\r\n")
        with self.assertRaises(InvalidInput):
            parse_export(export() + "no-separator\r\n")
        with self.assertRaises(InvalidInput):
            parse_export(export().replace("VSignal MT5 account read-only snapshot", "other"))

    def test_rejects_account_arithmetic_that_does_not_reconcile(self):
        for changes in (
            {"equity": "9999.00"},                    # equity != balance + floating
            {"free_margin": "9000.00"},               # free != equity - used
            {"margin_level_percent": "5000.00"},      # level != 100 * equity / used
            {"used_margin": "0.00", "free_margin": "9987.60"},  # level without margin
            {"balance": "-1.00"},
            {"positions_symbol_count": "2"},          # more than positions_total
            {"positions_symbol_long_volume": "0.00",
             "positions_symbol_short_volume": "0.00"},  # count without volume
        ):
            with self.subTest(changes=changes), self.assertRaises(InvalidInput):
                parse_export(export(**changes))

    def test_rejects_margin_or_floating_profit_without_an_open_position(self):
        with self.assertRaises(InvalidInput):
            parse_export(export(**{**FLAT, "used_margin": "212.34",
                                   "free_margin": "9787.66"}))
        with self.assertRaises(InvalidInput):
            parse_export(export(**{**FLAT, "floating_profit": "-12.40",
                                   "equity": "9987.60", "free_margin": "9987.60"}))

    def test_accepts_cent_rounding_in_margin_level(self):
        # 100 * 9987.60 / 212.34 = 4703.588...; the terminal writes two decimals.
        for level in ("4703.58", "4703.59", "4703.60"):
            with self.subTest(level=level):
                self.assertTrue(parse_export(export(margin_level_percent=level)))
        with self.assertRaises(InvalidInput):
            parse_export(export(margin_level_percent="4705.00"))

    def test_rejects_a_maximum_volume_below_the_minimum(self):
        with self.assertRaises(InvalidInput):
            parse_export(export(volume_max="0.001"))
        self.assertTrue(parse_export(export(volume_max="0.01")))

    def test_rejects_invalid_quote_specification_or_integers(self):
        for changes in ({"ask": "4027.90"}, {"bid": "0"}, {"digits": "13"},
                        {"leverage": "0"}, {"tick_time_msc_raw": "0"},
                        {"point": "0"}, {"spread_mode": "WIDE"},
                        {"chart_price_basis": "ASK"}, {"account_currency": "usd"},
                        {"profit_currency": "US"},
                        {"tick_time_server": "2026-11-10 10:50:29"}):
            with self.subTest(changes=changes), self.assertRaises(InvalidInput):
                parse_export(export(**changes))


class ObserveTest(unittest.TestCase):
    def _written(self, directory, text, age_seconds):
        path = Path(directory) / "VSignal_MT5_ACCT_1794826229990.txt"
        path.write_bytes(text.encode())
        stamp = (NOW - timedelta(seconds=age_seconds)).timestamp()
        os.utime(path, (stamp, stamp))
        return path

    def test_fresh_export_is_observed_with_unverified_broker_time(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self._written(directory, export(), 30)
            result = observe(path, now=NOW)
        self.assertEqual(result["status"], "ACCOUNT_OBSERVED")
        self.assertEqual(result["broker_time_utc_rule"], "UNVERIFIED")
        self.assertEqual(result["quote_freshness"], "UNVERIFIED")
        self.assertEqual(result["execution_authorization"], "NONE")
        self.assertEqual(result["trade_readiness"], "NOT_ASSESSED")
        self.assertEqual(result["positions"]["detail"], "AGGREGATE_ONLY")
        self.assertEqual(result["masked_login"], "*****123")
        self.assertEqual(result["host_observed_age_seconds"], 30.0)
        self.assertEqual(result["host_observed_at_utc"], "2026-11-10T12:00:00Z")
        self.assertNotIn("123456789", json.dumps(result))

    def test_rejects_stale_export_and_export_newer_than_the_host_clock(self):
        with tempfile.TemporaryDirectory() as directory:
            stale = self._written(directory, export(), MAX_AGE_SECONDS + 1)
            with self.assertRaises(InvalidInput):
                observe(stale, now=NOW)
            self.assertTrue(observe(stale, now=NOW, max_age_seconds=MAX_AGE_SECONDS + 5))
            future = self._written(directory, export(), -10)
            with self.assertRaises(InvalidInput):
                observe(future, now=NOW)

    def test_requires_a_utc_aware_host_clock(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self._written(directory, export(), 5)
            for clock in (NOW.replace(tzinfo=None),
                          NOW.replace(tzinfo=timezone(timedelta(hours=2)))):
                with self.subTest(clock=clock), self.assertRaises(InvalidInput):
                    observe(path, now=clock)

    def test_refuses_symlink_oversized_and_control_characters(self):
        with tempfile.TemporaryDirectory() as directory:
            real = self._written(directory, export(), 5)
            link = Path(directory) / "link.txt"
            link.symlink_to(real)
            with self.assertRaises(InvalidInput):
                read_export(link)
            with self.assertRaises(InvalidInput):
                read_export(real, limit=10)
            bad = self._written(directory, export(masked_login="**\x001234"), 5)
            with self.assertRaises(InvalidInput):
                read_export(bad)
            with self.assertRaises(InvalidInput):
                read_export(Path(directory) / "missing.txt")


class CommandTest(unittest.TestCase):
    def _run(self, path, *args):
        stream = io.StringIO()
        with redirect_stdout(stream):
            code = main([str(path), *args])
        return code, stream.getvalue()

    def test_command_prints_observation_or_refusal(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "VSignal_MT5_ACCT_1794826229990.txt"
            path.write_bytes(export().encode())
            code, output = self._run(path)
            self.assertEqual(code, 0)
            payload = json.loads(output)
            self.assertEqual(payload["status"], "ACCOUNT_OBSERVED")
            self.assertEqual(payload["broker_time_utc_rule"], "UNVERIFIED")

            path.write_bytes(export(server="bad/server").encode())
            code, output = self._run(path)
            self.assertEqual(code, 2)
            self.assertEqual(json.loads(output)["status"], "INVALID_EXPORT")

    def test_command_refuses_a_nonpositive_freshness_bound(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "VSignal_MT5_ACCT_1794826229990.txt"
            path.write_bytes(export().encode())
            with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                main([str(path), "--max-age-seconds", "0"])


class BridgeTest(unittest.TestCase):
    """The key=value -> JSON conversion the engine's adapter consumes."""

    def _observed(self, directory, **changes):
        path = Path(directory) / "VSignal_MT5_ACCT_1794826229990.txt"
        path.write_bytes(export(**changes).encode())
        return observe(path, now=datetime.now(UTC))

    def test_a_flat_account_converts_with_an_enumerable_empty_book(self):
        with tempfile.TemporaryDirectory() as directory:
            snapshot = broker_snapshot(self._observed(directory, **FLAT))
        self.assertEqual(snapshot["positions"], [])
        self.assertNotIn("positions_unavailable", snapshot)
        self.assertIs(snapshot["is_demo"], True)
        self.assertIs(snapshot["symbol_spec"]["trade_allowed"], False)
        self.assertEqual(snapshot["symbol_spec"]["volume_max"], "50.00")
        self.assertEqual(snapshot["symbol_spec"]["digits"], 2)
        self.assertEqual(snapshot["login_masked"], "*****123")
        self.assertEqual(snapshot["balance"], "10000.00")

    def test_open_positions_become_explicitly_unavailable(self):
        with tempfile.TemporaryDirectory() as directory:
            snapshot = broker_snapshot(self._observed(directory))
        self.assertNotIn("positions", snapshot)
        self.assertIn("aggregates only", snapshot["positions_unavailable"])
        self.assertIn("not zero", snapshot["positions_unavailable"])
        self.assertIn("1 open position(s)", snapshot["positions_unavailable"])

    def test_the_snapshot_carries_no_credential_key_and_no_trade_readiness(self):
        with tempfile.TemporaryDirectory() as directory:
            snapshot = broker_snapshot(self._observed(directory, **FLAT))
        # The adapter refuses these keys outright; the bridge never emits them.
        for secret in ("password", "investor_password", "login", "token"):
            self.assertNotIn(secret, snapshot)
        self.assertNotIn("123456789", json.dumps(snapshot))
        unverified = snapshot["mt5_export_unverified"]
        self.assertEqual(unverified["broker_time_utc_rule"], "UNVERIFIED")
        self.assertEqual(unverified["trade_readiness"], "NOT_ASSESSED")
        self.assertEqual(unverified["execution_authorization"], "NONE")
        self.assertEqual(unverified["commission_per_lot"], "NOT_EXPORTED")
        self.assertEqual(unverified["candles"], "NOT_EXPORTED")
        self.assertEqual(unverified["order_history"], "NOT_EXPORTED")
        self.assertEqual(unverified["tick_time_server"], "2026.11.10 10:50:29")

    def test_only_a_validated_observation_converts(self):
        for payload in ({"status": "INVALID_EXPORT"}, {}, {"status": "ACCOUNT_UNKNOWN"}):
            with self.subTest(payload=payload), self.assertRaises(InvalidInput):
                broker_snapshot(payload)

    def test_the_command_writes_the_broker_json_once(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "VSignal_MT5_ACCT_1794826229990.txt"
            source.write_bytes(export(**FLAT).encode())
            target = Path(directory) / "mt5_account.json"
            stream = io.StringIO()
            with redirect_stdout(stream):
                code = main([str(source), "--broker-json", str(target)])
            self.assertEqual(code, 0)
            payload = json.loads(stream.getvalue())
            self.assertEqual(payload["broker_json_written"], str(target))
            self.assertEqual(payload["broker_json_mode"], "0600")
            self.assertEqual(json.loads(target.read_text())["server"], "Monex-Demo")
            # Never overwrite a snapshot the engine may already be reading.
            stream = io.StringIO()
            with redirect_stdout(stream):
                self.assertEqual(main([str(source), "--broker-json", str(target)]), 2)
            self.assertEqual(json.loads(stream.getvalue())["status"],
                             "BROKER_JSON_NOT_WRITTEN")

    def test_a_refused_export_writes_no_broker_json(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "VSignal_MT5_ACCT_1794826229990.txt"
            source.write_bytes(export(server="bad/server").encode())
            target = Path(directory) / "mt5_account.json"
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main([str(source), "--broker-json", str(target)]), 2)
            self.assertFalse(target.exists())




class BrokerJsonPermissionTest(unittest.TestCase):
    """The broker JSON carries account financials, so it is owner-only."""

    def _snapshot(self, directory):
        path = Path(directory) / "VSignal_MT5_ACCT_1794826229990.txt"
        path.write_bytes(export(**FLAT).encode())
        return broker_snapshot(observe(path, now=datetime.now(UTC)))

    def test_the_file_is_created_owner_only(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "mt5_account.json"
            write_owner_only(target, self._snapshot(directory))
            mode = stat.S_IMODE(target.stat().st_mode)
            self.assertEqual(oct(mode), "0o600")
            self.assertEqual(json.loads(target.read_text())["server"], "Monex-Demo")

    def test_a_permissive_umask_cannot_widen_the_mode(self):
        previous = os.umask(0o000)
        try:
            with tempfile.TemporaryDirectory() as directory:
                target = Path(directory) / "mt5_account.json"
                write_owner_only(target, self._snapshot(directory))
                self.assertEqual(oct(stat.S_IMODE(target.stat().st_mode)), "0o600")
        finally:
            os.umask(previous)

    def test_the_command_writes_an_owner_only_file(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "VSignal_MT5_ACCT_1794826229990.txt"
            source.write_bytes(export(**FLAT).encode())
            target = Path(directory) / "mt5_account.json"
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main([str(source), "--broker-json", str(target)]), 0)
            self.assertEqual(oct(stat.S_IMODE(target.stat().st_mode)), "0o600")

    def test_the_create_stays_exclusive(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "mt5_account.json"
            snapshot = self._snapshot(directory)
            write_owner_only(target, snapshot)
            with self.assertRaises(FileExistsError):
                write_owner_only(target, snapshot)

    def test_unsafe_paths_are_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            snapshot = self._snapshot(root)
            # Relative: the engine reads this file by an absolute path.
            with self.assertRaises(InvalidInput):
                write_owner_only(Path("mt5_account.json"), snapshot)
            # A missing or non-directory parent.
            with self.assertRaises(InvalidInput):
                write_owner_only(root / "missing" / "mt5_account.json", snapshot)
            plain = root / "a_file"
            plain.write_text("x")
            with self.assertRaises(InvalidInput):
                write_owner_only(plain / "mt5_account.json", snapshot)
            # A symlinked parent directory.
            (root / "real").mkdir()
            (root / "link").symlink_to(root / "real")
            with self.assertRaises(InvalidInput):
                write_owner_only(root / "link" / "mt5_account.json", snapshot)
            # A symlink planted at the target itself: refused, never followed.
            victim = root / "victim.json"
            trap = root / "trap.json"
            trap.symlink_to(victim)
            with self.assertRaises(OSError):
                write_owner_only(trap, snapshot)
            self.assertFalse(victim.exists())


if __name__ == "__main__":
    unittest.main()
