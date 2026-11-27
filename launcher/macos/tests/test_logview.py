import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "VSignal.app/Contents/Resources"))
from logview import redact, tail  # noqa: E402


class Redaction(unittest.TestCase):
    def test_ids_logins_and_secrets_never_reach_the_screen(self):
        out = redact("NO\t0\t22:28:39.199\tNotifications\tnotification 'VSignal x' sent to "
                     "'ABCD1234'\nMH\t0\t23:00:22\tTrades\t'1004819258': market sell 0.01\n"
                     "MetaQuotes ID 0A1B2C3D, token=abc123, from 103.177.96.18, "
                     "deal #224308624 based on order #312826818 VSG:793b6f47e8840ff8")
        for secret in ("ABCD1234", "1004819258", "0A1B2C3D", "abc123", "103.177.96.18",
                       "224308624", "312826818", "793b6f47e8840ff8"):
            self.assertNotIn(secret, out)
        self.assertIn("market sell 0.01", out)

    def test_the_tail_is_redacted(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            logs = Path(folder) / "logs"
            logs.mkdir()
            (logs / "20261126.log").write_bytes(
                "a\r\nx sent to 'C0FFEE12'\r\n".encode("utf-16"))
            self.assertEqual(tail(Path(folder), 1), "x sent to '<ID>'")

    def test_latest_modified_log_wins_over_filename(self):
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            logs = Path(folder) / "logs"
            logs.mkdir()
            older = logs / "20261126.log"
            newer = logs / "metaeditor.log"
            older.write_bytes("stale".encode("utf-16"))
            newer.write_bytes("current".encode("utf-16"))
            os.utime(older, (1, 1))
            os.utime(newer, (2, 2))
            self.assertEqual(tail(Path(folder)), "current")
