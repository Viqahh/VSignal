import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from mt5.offline_compare import InvalidInput, _match_exact, _read, main, parse_reference, parse_snapshot


def snapshot(**changes):
    fields = {
        "account_mode": "DEMO", "server": "Monex-Demo", "symbol": "XAUUSD.m",
        "timestamp_basis": "broker/server chart time; UTC offset and DST UNVERIFIED",
        "quote_freshness": "UNVERIFIED", "tick_time_server": "2026.10.29 10:50:29",
        "tick_time_msc_raw": "1793271029990", "bid": "4027.91", "ask": "4028.11",
        "digits": "2", "point": "0.01", "tick_size": "0.01", "tick_value": "1",
        "contract_size": "100", "volume_min": "0.01", "volume_step": "0.01",
        "spread_mode": "FLOATING", "spread_points": "20", "stops_level_points": "0",
        "freeze_level_points": "0", "chart_price_basis": "BID", "profit_currency": "USD",
        "session_time_basis": "raw broker session seconds; UTC offset UNVERIFIED",
        "session.MONDAY.0": "0,86400",
        "M15.closed_open_server": "2026.10.29 10:30:00",
        "M15.open": "4029.18", "M15.high": "4031.15", "M15.low": "4027.36",
        "M15.close": "4027.92", "M15.running_open_server": "2026.10.29 10:45:00",
        "H1.closed_open_server": "2026.10.29 09:00:00",
        "H1.open": "4024.69", "H1.high": "4035.35", "H1.low": "4024.06",
        "H1.close": "4034.74", "H1.running_open_server": "2026.10.29 10:00:00",
    }
    fields.update(changes)
    return "VSignal MT5-2A local broker snapshot\n" + "\n".join(f"{k}={v}" for k, v in fields.items()) + "\n"


def reference(*, offset=2, missing=False, extra=None):
    rows = []
    for tf, local, values in (
        ("M15", "2026-10-29 10:30:00", ("4029.17", "4031.15", "4027.30", "4028.00")),
        ("H1", "2026-10-29 09:00:00", ("4024.70", "4035.30", "4024.06", "4034.70")),
    ):
        if missing and tf == "M15":
            continue
        utc = datetime.fromisoformat(local).replace(tzinfo=timezone.utc) - timedelta(hours=offset)
        rows.append({"timeframe": tf, "open_time": utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
                     "completed": True, "returned_symbol": "XAU/USD",
                     "returned_interval": {"M15": "15min", "H1": "1h"}[tf],
                     "acquired_at_utc": "2026-10-29T12:00:00Z",
                     "source_provenance": "owner_transcription",
                     **dict(zip(("open", "high", "low", "close"), values))})
    if extra is not None:
        rows.append(extra)
    return json.dumps({"provider": "TWELVE_DATA", "symbol": "XAU/USD", "timezone": "UTC", "candles": rows})


class OfflineComparisonTest(unittest.TestCase):
    def test_synthetic_offsets_exact_match_and_signed_differences(self):
        bars = parse_snapshot(snapshot())
        for offset in (2, 3):
            with self.subTest(offset=offset):
                refs = parse_reference(reference(offset=offset))
                self.assertEqual(refs[("M15", datetime(2026, 10, 29, 10, 30, tzinfo=timezone.utc) - timedelta(hours=offset))]["owner_metadata_unverified"]["source_provenance"], "owner_transcription")
                for tf in ("M15", "H1"):
                    utc = bars[tf]["closed"].replace(tzinfo=timezone.utc) - timedelta(hours=offset)
                    result = _match_exact(tf, utc, bars[tf]["ohlc"], refs)
                    self.assertEqual(result["status"], "MATCHED_INTERVAL")
                    self.assertEqual(result["trade_readiness"], "NOT_ASSESSED")
                    self.assertEqual(result["reference_metadata_unverified"]["returned_interval"], {"M15": "15min", "H1": "1h"}[tf])
                self.assertEqual(_match_exact("M15", bars["M15"]["closed"].replace(tzinfo=timezone.utc) - timedelta(hours=offset), bars["M15"]["ohlc"], refs)["signed_difference"],
                                 {"open": "0.01", "high": "0.00", "low": "0.06", "close": "-0.08"})

    def test_real_sample_always_time_unverified_without_differences(self):
        literal = (Path(__file__).parent / "fixtures" / "monex_2026-10-29_redacted.txt").read_bytes()
        self.assertEqual(literal.count(b"session."), 5)
        self.assertIn(b"bid=4026.63\nask=4026.89\n", literal)
        self.assertIn(b"tick_time_msc_raw=1793271029990\n", literal)
        self.assertIn(b"spread_points=26\n", literal)
        self.assertNotIn(b"account_number", literal)
        with tempfile.TemporaryDirectory() as folder:
            broker = Path(folder) / "broker.txt"
            provider = Path(folder) / "reference.json"
            broker.write_bytes(b"\xef\xbb\xbf" + literal.replace(b"\n", b"\r\n"))
            provider.write_text(reference())
            bars = parse_snapshot(_read(broker, 32768))
            self.assertEqual(str(bars["M15"]["ohlc"]["open"]), "4029.18")
            self.assertEqual(str(bars["H1"]["ohlc"]["close"]), "4034.74")
            out = io.StringIO()
            with patch("sys.argv", ["offline_compare", str(broker), str(provider)]), redirect_stdout(out):
                self.assertEqual(main(), 0)
            result = json.loads(out.getvalue())
            self.assertEqual(result["status"], "TIME_UNVERIFIED")
            self.assertEqual(result["quote_freshness"], "UNVERIFIED")
            self.assertEqual(result["owner_reference_metadata_unverified"][0]["source_provenance"], "owner_transcription")
            self.assertNotIn("signed_difference", result)
            self.assertNotIn("MATCHED_INTERVAL", out.getvalue())

    def test_wrong_identity_missing_and_running_broker_bars(self):
        for change in ({"server": "Other-Demo"}, {"symbol": "XAUUSD"},
                       {"M15.close": ""}, {"M15.running_open_server": "2026.10.29 10:30:00"},
                       {"M15.high": "4020"}, {"account_number": "123"}):
            with self.subTest(change=change), self.assertRaises(InvalidInput):
                parse_snapshot(snapshot(**change))
        with self.assertRaises(InvalidInput):
            parse_snapshot(snapshot() + "bid=1\n")
        for change in ({"M15.closed_open_server": "2026.10.29 10:31:00"},
                       {"M15.running_open_server": "2026.10.29 10:46:00"},
                       {"H1.closed_open_server": "2026.10.29 09:15:00"},
                       {"H1.running_open_server": "2026.10.29 10:01:00"}):
            with self.subTest(change=change), self.assertRaises(InvalidInput):
                parse_snapshot(snapshot(**change))

    def test_reference_identity_duplicates_missing_running_and_bad_prices(self):
        source = json.loads(reference())
        for change in ({"provider": "OTHER"}, {"symbol": "XAUUSD.m"},
                       {"timezone": "GMT+2"}, {"verified": True}, {"offset": 2}):
            with self.subTest(change=change), self.assertRaises(InvalidInput):
                parse_reference(json.dumps({**source, **change}))
        refs = parse_reference(reference(missing=True))
        bars = parse_snapshot(snapshot())
        utc = bars["M15"]["closed"].replace(tzinfo=timezone.utc) - timedelta(hours=2)
        self.assertEqual(_match_exact("M15", utc, bars["M15"]["ohlc"], refs), {"status": "MISSING_REFERENCE_BAR"})
        self.assertEqual(_match_exact("M15", utc + timedelta(minutes=15), bars["M15"]["ohlc"], parse_reference(reference())), {"status": "MISSING_REFERENCE_BAR"})
        for row_change in ({"completed": False}, {"high": "NaN"}, {"low": "9999"}):
            bad = json.loads(reference())
            bad["candles"][0].update(row_change)
            with self.subTest(row_change=row_change), self.assertRaises(InvalidInput):
                parse_reference(json.dumps(bad))
        for row_change in ({"returned_symbol": "XAUUSD.m"}, {"returned_interval": "M15"},
                           {"returned_interval": "H1"},
                           {"acquired_at_utc": "not-a-time"}, {"acquired_at_utc": "2026-10-29T08:00:00Z"},
                           {"source_provenance": "verified"}, {"open_time": "2026-10-29T08:37:00Z"}):
            bad = json.loads(reference())
            bad["candles"][0].update(row_change)
            with self.subTest(row_change=row_change), self.assertRaises(InvalidInput):
                parse_reference(json.dumps(bad))
        bad = json.loads(reference())
        bad["candles"][1]["returned_interval"] = "H1"
        with self.assertRaises(InvalidInput):
            parse_reference(json.dumps(bad))
        bad = json.loads(reference())
        bad["candles"][1]["open_time"] = "2026-10-29T07:30:00Z"
        with self.assertRaises(InvalidInput):
            parse_reference(json.dumps(bad))
        bad = json.loads(reference())
        earlier = {**bad["candles"][0], "open_time": "2026-10-29T08:15:00Z"}
        bad["candles"].append(earlier)
        with self.assertRaises(InvalidInput):
            parse_reference(json.dumps(bad))
        bad["candles"][-1]["open_time"] = "2026-10-29T10:30:00Z"
        self.assertEqual(len(parse_reference(json.dumps(bad))), 3)  # a session gap is valid
        duplicate = json.loads(reference())
        duplicate["candles"].append(duplicate["candles"][0])
        with self.assertRaises(InvalidInput):
            parse_reference(json.dumps(duplicate))
        with self.assertRaises(InvalidInput):
            parse_reference('{"provider":"TWELVE_DATA","provider":"OTHER"}')

    def test_ambiguous_nonexistent_and_session_gap_never_unlock_time(self):
        # Both repeated and skipped local labels need broker DST evidence; no zone is assumed.
        with tempfile.TemporaryDirectory() as folder:
            broker = Path(folder) / "broker.txt"
            provider = Path(folder) / "reference.json"
            provider.write_text(reference())
            # The tick must sit inside the running M15 bar, so each case carries its own.
            for closed, running, tick in (("2026.10.25 02:30:00", "2026.10.25 02:45:00", "2026.10.25 02:50:29"),
                                          ("2026.03.29 02:30:00", "2026.03.29 02:45:00", "2026.03.29 02:50:29"),
                                          ("2026.10.23 20:00:00", "2026.10.26 00:00:00", "2026.10.26 00:05:29")):
                with self.subTest(closed=closed):
                    broker.write_text(snapshot(**{"M15.closed_open_server": closed,
                                                  "M15.running_open_server": running,
                                                  "tick_time_server": tick}))
                    out = io.StringIO()
                    with patch("sys.argv", ["offline_compare", str(broker), str(provider)]), redirect_stdout(out):
                        self.assertEqual(main(), 0)
                    self.assertEqual(json.loads(out.getvalue())["status"], "TIME_UNVERIFIED")
                    self.assertNotIn("signed_difference", out.getvalue())
        with self.assertRaises(InvalidInput):
            _match_exact("M15", datetime(2026, 10, 25, 2, 30), {}, {})

    def test_unsafe_and_oversized_inputs(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target = root / "target"
            target.write_bytes(b"x" * 32769)
            with self.assertRaises(InvalidInput):
                _read(target, 32768)
            link = root / "link"
            link.symlink_to(target)
            with self.assertRaises(InvalidInput):
                _read(link, 32768)


if __name__ == "__main__":
    unittest.main()
