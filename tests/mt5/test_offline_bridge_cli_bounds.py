"""D5 at the command line: the bounds the automatic loop may not run without.

`--monitor --post` is the one automatic monitoring loop. It is refused unless
all three owner bounds are given explicitly for that run, and the bound flags
mean nothing anywhere else. Offline: the only outbound path, `_send`, is
replaced, so a test that does not replace it sends nothing because nothing
calls it.
"""

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from test_offline_bridge_monitor import TICK, MonitorTestCase, snapshot_text

from mt5 import local_gold_bridge as bridge

BOUNDS = [
    "--max-consecutive-mismatches", "3",
    "--max-missed-bars", "2",
    "--max-provider-calls-per-day", "1",
]
TOKEN = {"VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN": "b" * 32}


def refusal(argv: list[str], env: dict | None = None) -> str:
    """Run the CLI expecting argparse to refuse it, and return what it said."""
    stderr = io.StringIO()
    with mock.patch("sys.argv", ["local_gold_bridge.py", *argv]), \
            mock.patch.dict("os.environ", env or {}, clear=False), \
            redirect_stderr(stderr):
        try:
            bridge.main()
        except SystemExit as exit_code:
            assert exit_code.code == 2, exit_code.code
        else:
            raise AssertionError("the CLI accepted an unapproved run")
    return stderr.getvalue()


class BoundsCliTestCase(MonitorTestCase):
    def setUp(self):
        super().setUp()
        # The loop's real sleeper would wait out a whole window between polls.
        # Nothing here depends on wall-clock timing, so it is a no-op.
        patch = mock.patch("time.sleep", lambda _seconds: None)
        patch.start()
        self.addCleanup(patch.stop)
        # CLI transport tests exercise wiring; timed arming has its own moving-clock test.
        margin = mock.patch.object(bridge, "ARM_MARGIN_SECONDS", 0)
        margin.start()
        self.addCleanup(margin.stop)

    def test_posting_without_the_three_bounds_is_refused(self):
        said = refusal(["--monitor", str(self.folder), "--windows", "1", "--post"], TOKEN)
        self.assertIn("approved monitoring bounds (D5) required", said)
        for flag in ("--max-consecutive-mismatches", "--max-missed-bars",
                     "--max-provider-calls-per-day"):
            self.assertIn(flag, said)

    def test_a_partial_set_of_bounds_is_not_a_set_of_bounds(self):
        said = refusal(
            ["--monitor", str(self.folder), "--windows", "1", "--post",
             "--max-consecutive-mismatches", "3", "--max-missed-bars", "2"],
            TOKEN,
        )
        self.assertIn("approved monitoring bounds (D5) required", said)

    def test_a_zero_bound_is_not_an_unlimited_one(self):
        said = refusal(
            ["--monitor", str(self.folder), "--windows", "1", "--post",
             "--max-consecutive-mismatches", "0", "--max-missed-bars", "2",
             "--max-provider-calls-per-day", "1"],
            TOKEN,
        )
        self.assertIn("unapproved monitoring bound: max_consecutive_mismatches", said)

    def test_bounds_mean_nothing_without_post(self):
        said = refusal(["--monitor", str(self.folder), "--windows", "1", *BOUNDS])
        self.assertIn("monitoring bounds only apply to --monitor --post", said)

    def test_bounds_mean_nothing_without_monitor(self):
        said = refusal([str(self.folder / "snapshot.txt"), *BOUNDS])
        self.assertIn("monitoring bounds only apply to --monitor --post", said)

    def test_posting_without_a_bridge_token_is_refused(self):
        said = refusal(
            ["--monitor", str(self.folder), "--windows", "1", "--post", *BOUNDS],
            {"VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN": ""},
        )
        self.assertIn("bridge token missing", said)

    def test_a_dry_run_still_sends_nothing(self):
        """No --post, no bounds: the loop reports what it saw and submits nothing."""
        stdout = io.StringIO()
        with mock.patch.object(bridge, "_send", side_effect=AssertionError("sent")), \
                mock.patch("sys.argv", ["local_gold_bridge.py", "--monitor",
                                        str(self.folder), "--windows", "1"]), \
                redirect_stdout(stdout):
            self.assertEqual(bridge.main(), 0)
        report = json.loads(stdout.getvalue())
        self.assertFalse(report["bounds_enforced"])
        self.assertEqual(report["observed"], 0)

    def test_an_approved_run_issues_its_own_challenge_and_submits_the_capture(self):
        """The whole wiring, with only the loopback transport replaced."""
        calls: list[tuple[str, object]] = []

        def send(url: str, token: str, payload: bytes) -> dict:
            self.assertEqual(token, "b" * 32)
            calls.append((url, payload))
            if url.endswith("/challenge"):
                nonce = "a" * 32
                # What the observer does once the challenge is published: the
                # loop publishes it itself, so the file may be written here.
                self.publish(challenge=nonce)
                return {"challenge": nonce}
            return {"verification": "VERIFIED"}

        stdout = io.StringIO()
        with mock.patch.object(bridge, "_send", send), \
                mock.patch.dict("os.environ", TOKEN, clear=False), \
                mock.patch("sys.argv", ["local_gold_bridge.py", "--monitor",
                                        str(self.folder), "--windows", "1",
                                        "--post", *BOUNDS]), \
                redirect_stdout(stdout):
            self.assertEqual(bridge.main(), 0)

        report = json.loads(stdout.getvalue())
        self.assertEqual(report["states"], ["OBSERVED"], report["details"])
        self.assertTrue(report["bounds_enforced"])
        self.assertEqual([url for url, _ in calls], [
            bridge.DEFAULT_BACKEND.removesuffix("/evidence") + "/challenge",
            bridge.DEFAULT_BACKEND,
        ])
        # The published challenge is this run's, and it was written as a file.
        self.assertTrue((self.folder / bridge.CHALLENGE_FILE).exists())
        submitted = json.loads(calls[1][1])
        self.assertEqual(submitted["capture_challenge"], "a" * 32)
        # Witnessed, because the loop reads the host clock around the capture.
        self.assertIn("host_observed_before_utc", submitted)

    def test_h1_posts_on_its_own_route(self):
        """Its own challenge file, its own snapshot names, its own route."""
        urls: list[str] = []

        def send(url: str, _token: str, _payload: bytes) -> dict:
            urls.append(url)
            if "/challenge" not in url:
                return {"verification": "VERIFIED"}
            nonce = "a" * 32
            path = self.folder / f"{bridge.SNAPSHOT_PREFIX['H1']}{TICK}.txt"
            path.write_text(snapshot_text(challenge=nonce, observed_timeframe="H1"))
            return {"challenge": nonce}

        stdout = io.StringIO()
        with mock.patch.object(bridge, "_send", send), \
                mock.patch.dict("os.environ", TOKEN, clear=False), \
                mock.patch("sys.argv", ["local_gold_bridge.py", "--monitor",
                                        str(self.folder), "--windows", "1",
                                        "--timeframe", "H1", "--post", *BOUNDS]), \
                redirect_stdout(stdout):
            self.assertEqual(bridge.main(), 0)
        report = json.loads(stdout.getvalue())
        self.assertEqual(report["states"], ["OBSERVED"], report["details"])
        self.assertTrue(all(url.endswith("?timeframe=H1") for url in urls), urls)
        self.assertTrue((self.folder / bridge.CHALLENGE_FILES["H1"]).exists())


if __name__ == "__main__":
    unittest.main()
