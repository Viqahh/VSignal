"""MVP2-B2 W1: the offline runner that wires the monitor loop to the backend.

Everything here is synthetic and local. The observer is never executed — it is
reviewed source behind G1 and G2 — so these tests publish the files a 5 second
timer would. Every backend is an in-process fake answering the four calls
directly: `Backend` sends nothing in W1, so no socket carries the flow. The
one real socket in this file is a counting server that exists to prove
nothing ever reaches it.

Consent stays off and delivery stays DISABLED: no fake reports either, and
nothing here can reserve or send anything.
"""

import json
import tempfile
import threading
import unittest
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import build_opener

from test_offline_bridge_monitor import BAR, BARS, NOW, TICK, WEEKDAYS, Clock, snapshot_text

from mt5.local_gold_bridge import CHALLENGE_FILE, Bounds, monitor
from mt5.local_gold_runner import (
    ROUTE,
    TRANSPORT_DISABLED,
    Backend,
    BackendError,
    Operational,
    _NoRedirect,
    run,
)

BRIDGE_TOKEN = "synthetic-bridge-token-for-offline-tests-1"
OWNER_TOKEN = "synthetic-owner-token-for-offline-tests-02"
VERIFIED = {"verification": "VERIFIED"}


def network_opener():
    """A transport that really could reach a socket, injected on purpose.

    Injecting it proves nothing: W1 consults no opener at all.
    """
    return build_opener(_NoRedirect).open


class HostClock:
    """A wall clock: it creeps forward on every read and jumps where a run waits.

    The creep is what a host clock actually does, and the witnessing needs it:
    an observation whose two bounds are the same instant proves nothing. It is
    one second per read, far inside a 15 minute window, so the candle boundary
    still moves only where the run sleeps — which is what the boundary-race
    tests depend on. `monotonic` mirrors it exactly, so a fixture carries no
    clock drift of its own.
    """

    def __init__(self, start=NOW, step=timedelta(seconds=1)):
        self.now = start
        self.step = step

    def __call__(self):
        self.now += self.step
        return self.now

    def monotonic(self):
        return int(self.now.timestamp() * 1_000_000_000)

    def advance(self, minutes=15):
        self.now += timedelta(minutes=minutes)


class StuckClock(HostClock):
    """A host clock that never moves: it can witness nothing."""

    def __init__(self, start=NOW):
        super().__init__(start, step=timedelta(0))


def approvals(**changes) -> Operational:
    """Approvals a fixture may inject. Injecting one authorizes nothing."""
    return Operational(
        **{
            "bounds": Bounds(
                max_consecutive_mismatches=3, max_missed_bars=4, max_provider_calls_per_day=96
            ),
            "calendar": WEEKDAYS,
            "offset_seconds": 0,
            "utc_dst_proof_id": "SYNTHETIC-ONLY",
            "session_calendar_id": "SYNTHETIC-ONLY",
            "monitoring_bounds_id": "SYNTHETIC-ONLY",
            "monitoring_window_id": "SYNTHETIC-ONLY",
            **changes,
        }
    )


class FakeBackend:
    """The four endpoints, in process. Records every call it is asked to make."""

    def __init__(self, folder, *, responses=None, evidence_error=False, cycle_error=False):
        self.folder = folder
        self.responses = list(responses or [])
        self.evidence_error = evidence_error
        self.cycle_error = cycle_error
        self.issued: list[str] = []
        self.submitted: list[dict] = []
        self.cycles = 0
        self.failures: list[str] = []
        self.publish = None
        # What the engine's clock would say it completed, in UTC.
        self.processed_bar: str | None = None
        self.requested: list[str] = []

    def challenge(self) -> str:
        nonce = chr(ord("a") + len(self.issued)) * 32
        self.issued.append(nonce)
        if self.publish is not None:
            self.publish(nonce, len(self.issued) - 1)
        return nonce

    def evidence(self, payload: dict) -> dict:
        if self.evidence_error:
            raise BackendError("/evidence refused: 409")
        self.submitted.append(payload)
        return self.responses.pop(0) if self.responses else dict(VERIFIED)

    def cycle(self, bar_open_utc) -> dict:
        self.requested.append(bar_open_utc.isoformat())
        if self.cycle_error:
            raise BackendError("/cycle refused: 503")
        self.cycles += 1
        return {
            "cycle": "RECORDED",
            "bar_open_utc": self.processed_bar,
            "verification": "VERIFIED",
            "alert": "SUPPRESSED",
            "delivery": "DISABLED",
        }

    def failure(self, reason: str) -> dict:
        self.failures.append(reason)
        return {}


class RunnerTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def write(self, *, tick=TICK, challenge=None, bar=BAR, **changes):
        running = (
            datetime.strptime(bar, "%Y.%m.%d %H:%M:%S") + timedelta(minutes=15)  # noqa: DTZ007
        ).strftime("%Y.%m.%d %H:%M:%S")
        path = self.folder / f"VSignal_MT5_2A_XAUUSD_m_{tick}.txt"
        path.write_text(
            snapshot_text(tick=tick, challenge=challenge, bar=bar, running=running, **changes)
        )
        return path

    def observer(self, backend, *, bars=None, offset_bars=0, echo=None, step=1):
        """Publish the candle each issued nonce asks for, as the EA's timer would."""

        def publish(nonce, index):
            bar = (bars or BARS)[index * step + offset_bars]
            backend.processed_bar = (bars or BARS)[index * step].replace(tzinfo=UTC).isoformat()
            self.write(
                tick=TICK + 900_000 * index,
                challenge=echo if echo is not None else nonce,
                bar=bar.strftime("%Y.%m.%d %H:%M:%S"),
                tick_time_server=(bar + timedelta(minutes=20)).strftime("%Y.%m.%d %H:%M:%S"),
            )

        backend.publish = publish
        return backend

    def execute(self, backend, *, windows=1, operational=None, **kwargs):
        clock = kwargs.setdefault("clock", HostClock())
        kwargs.setdefault("poll_attempts", 1)
        kwargs.setdefault("sleep", lambda _seconds: clock.advance())
        kwargs.setdefault("monotonic", clock.monotonic)
        return run(
            self.folder,
            windows=windows,
            backend=backend,
            operational=operational or approvals(),
            **kwargs,
        )


class ApprovalTests(unittest.TestCase):
    """Nothing operational starts without an explicit, approved value."""

    def test_bounds_have_no_defaults(self):
        fields = ("max_consecutive_mismatches", "max_missed_bars", "max_provider_calls_per_day")
        for field in fields:
            with self.subTest(field=field), self.assertRaises(ValueError):
                Bounds(**{  # type: ignore[arg-type]
                    "max_consecutive_mismatches": 1,
                    "max_missed_bars": 1,
                    "max_provider_calls_per_day": 1,
                    field: 0,
                })

    def test_every_approval_is_required(self):
        for change in (
            {"calendar": {}},
            {"calendar": {"MONDAY": []}},
            {"calendar": {"MONDAY": [[0]]}},
            {"offset_seconds": "0"},
            {"offset_seconds": 1.5},
            {"utc_dst_proof_id": " "},
            {"session_calendar_id": ""},
            {"monitoring_bounds_id": ""},
            {"monitoring_window_id": ""},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                approvals(**change)

    def test_bounds_must_be_bounds(self):
        with self.assertRaises(ValueError):
            approvals(bounds={"max_missed_bars": 1})

    def test_approvals_file_must_carry_every_field(self):
        complete = {
            "bounds": {
                "max_consecutive_mismatches": 2,
                "max_missed_bars": 2,
                "max_provider_calls_per_day": 10,
            },
            "calendar": WEEKDAYS,
            "offset_seconds": 0,
            "utc_dst_proof_id": "SYNTHETIC-ONLY",
            "session_calendar_id": "SYNTHETIC-ONLY",
            "monitoring_bounds_id": "SYNTHETIC-ONLY",
            "monitoring_window_id": "SYNTHETIC-ONLY",
        }
        self.assertEqual(Operational.from_json(json.dumps(complete)).offset_seconds, 0)
        for missing in complete:
            partial = {key: value for key, value in complete.items() if key != missing}
            with self.subTest(missing=missing), self.assertRaises((TypeError, ValueError)):
                Operational.from_json(json.dumps(partial))
        with self.assertRaises(ValueError):
            Operational.from_json(json.dumps([]))


class BackendGuardTests(unittest.TestCase):
    """The transport refuses anything but the owner's own loopback backend."""

    def test_only_loopback_http_is_accepted(self):
        for url in (
            f"https://127.0.0.1:8000{ROUTE}",
            f"http://example.com{ROUTE}",
            "http://127.0.0.1:8000/api/other",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                Backend(url, bridge_token=BRIDGE_TOKEN, owner_token=OWNER_TOKEN)

    def test_two_distinct_long_tokens_are_required(self):
        for bridge, owner in (
            ("short", OWNER_TOKEN),
            (BRIDGE_TOKEN, "short"),
            (BRIDGE_TOKEN, BRIDGE_TOKEN),
        ):
            with self.subTest(bridge=bridge), self.assertRaises(ValueError):
                Backend(f"http://127.0.0.1:8000{ROUTE}", bridge_token=bridge, owner_token=owner)


class UrlGuardTests(unittest.TestCase):
    """The transport is parsed, never sliced, and never follows a redirect."""

    def backend(self, url):
        return Backend(url, bridge_token=BRIDGE_TOKEN, owner_token=OWNER_TOKEN)

    def test_userinfo_cannot_disguise_another_host(self):
        for url in (
            # Reads as loopback to a string test; resolves to evil.example.
            f"http://127.0.0.1:80@evil.example{ROUTE}",
            f"http://127.0.0.1@evil.example{ROUTE}",
            f"http://user:pass@127.0.0.1:8000{ROUTE}",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                self.backend(url)

    def test_scheme_host_path_query_and_fragment_are_all_checked(self):
        for url in (
            f"https://127.0.0.1:8000{ROUTE}",
            f"file://127.0.0.1{ROUTE}",
            f"http://evil.example{ROUTE}",
            f"http://127.0.0.1.evil.example{ROUTE}",
            f"http://[::2]:8000{ROUTE}",
            "http://127.0.0.1:8000/api/local/gold/evidence",
            "http://127.0.0.1:8000/",
            f"http://127.0.0.1:8000{ROUTE}?next=http://evil.example",
            f"http://127.0.0.1:8000{ROUTE}#evil",
            f"http://127.0.0.1:99999{ROUTE}",
            f"http://127.0.0.1:notaport{ROUTE}",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                self.backend(url)

    def test_loopback_forms_are_accepted(self):
        for url in (
            f"http://127.0.0.1:8000{ROUTE}",
            f"http://localhost:8000{ROUTE}",
            f"http://[::1]:8000{ROUTE}",
            f"http://127.0.0.1{ROUTE}",
        ):
            with self.subTest(url=url):
                self.assertEqual(self.backend(url).base_url, url)

    def test_no_opener_is_consulted_and_no_token_is_leaked(self):
        """A valid target is still never contacted, so redirects cannot arise."""
        def refuse(*_args, **_kwargs):
            raise AssertionError("the transport was consulted")

        backend = Backend(
            f"http://127.0.0.1:8000{ROUTE}",
            bridge_token=BRIDGE_TOKEN,
            owner_token=OWNER_TOKEN,
            opener=refuse,
            timeout=5,
        )
        with self.assertRaises(BackendError) as refused:
            backend.challenge()
        self.assertEqual(str(refused.exception), TRANSPORT_DISABLED)
        self.assertNotIn(BRIDGE_TOKEN, str(refused.exception))
        self.assertNotIn(OWNER_TOKEN, str(refused.exception))


class InjectionGuardTests(RunnerTestCase):
    """Approvals are the only way into accepting behaviour."""

    def test_operational_arguments_are_not_injectable(self):
        backend = FakeBackend(self.folder)
        for kwarg in (
            {"issue": lambda: "a" * 32},
            {"submit": lambda _evidence: dict(VERIFIED)},
            {"report": lambda _reason: None},
            {"expected": lambda: None},
            {"bounds": Bounds(
                max_consecutive_mismatches=1, max_missed_bars=1, max_provider_calls_per_day=1
            )},
            {"calendar": WEEKDAYS},
            {"offset_seconds": 0},
            # The witness clock is the run's own: an injected one would let a
            # caller choose what the observation claims.
            {"host_clock": lambda: NOW},
        ):
            for mode in ({}, {"backend": backend, "operational": approvals()}):
                with self.subTest(kwarg=sorted(kwarg), accepting=bool(mode)):
                    with self.assertRaises(ValueError) as refused:
                        run(self.folder, windows=1, clock=HostClock(), **mode, **kwarg)
                    self.assertIn("not injectable", str(refused.exception))

    def test_fixture_seams_are_still_injectable(self):
        report = run(
            self.folder,
            windows=1,
            clock=HostClock(),
            poll_attempts=1,
            sleep=lambda _seconds: None,
        )
        self.assertEqual(report["observed"], 0)

    def test_the_command_line_has_no_operational_mode(self):
        from unittest import mock

        import mt5.local_gold_runner as runner

        approvals_file = self.folder / "approvals.json"
        approvals_file.write_text("{}")
        printed: list[str] = []
        argv = ["local_gold_runner", str(self.folder), "--windows", "1",
                "--approvals", str(approvals_file)]
        with mock.patch("sys.argv", argv), mock.patch("builtins.print", printed.append):
            self.assertEqual(runner.main(), 2)
        self.assertIn("not authorized (G6)", printed[0])
        self.assertIn("observes only", printed[0])


class ActivationGuardTests(RunnerTestCase):
    """The production transport sends nothing in W1, whatever it was handed.

    The server below is a real socket a working transport would reach. Every
    test here asserts it was never touched — including the cases that hand the
    backend a network-capable opener and turn the cycle path on.
    """

    def setUp(self):
        super().setUp()
        self.hits: list[str] = []
        hits = self.hits

        class Counting(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                return

            def do_POST(self):  # noqa: N802
                hits.append(self.path)
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"{}")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Counting)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        url = f"http://127.0.0.1:{self.server.server_address[1]}{ROUTE}"

        def backend(**extra):
            return Backend(
                url, bridge_token=BRIDGE_TOKEN, owner_token=OWNER_TOKEN, timeout=5, **extra
            )

        # The default opener, and one a caller injected that really can reach
        # the socket above. Neither is a permission.
        self.backends = {
            "default opener": backend(),
            "injected network opener": backend(opener=network_opener()),
        }

    def test_a_real_backend_is_refused_before_the_first_challenge(self):
        self.write(tick=TICK, challenge="a" * 32)
        for name, backend in self.backends.items():
            with self.subTest(transport=name):
                with self.assertRaises(ValueError) as refused:
                    run(
                        self.folder,
                        windows=1,
                        clock=HostClock(),
                        backend=backend,
                        operational=approvals(),
                        poll_attempts=1,
                        sleep=lambda _seconds: None,
                    )
                self.assertIn("authorized (G6)", str(refused.exception))
        self.assertEqual(self.hits, [])  # nothing reached the socket

    def test_every_endpoint_refuses_itself_on_a_real_backend(self):
        for name, backend in self.backends.items():
            for call in (
                backend.challenge,
                lambda backend=backend: backend.evidence({"capture_challenge": "a" * 32}),
                lambda backend=backend: backend.failure("SOURCE_UNAVAILABLE"),
                lambda backend=backend: backend.cycle(NOW),
            ):
                with self.subTest(transport=name, call=call):
                    with self.assertRaises(BackendError) as refused:
                        call()
                    self.assertEqual(str(refused.exception), TRANSPORT_DISABLED)
        self.assertEqual(self.hits, [])

    def test_a_subclass_of_the_production_backend_is_refused_too(self):
        """The refusal is by type, so re-enabling the transport is not enough."""
        class Reenabled(Backend):
            def _post(self, path, token, payload):
                raise AssertionError("a request was built")

        with self.assertRaises(ValueError) as refused:
            run(
                self.folder,
                windows=1,
                clock=HostClock(),
                backend=Reenabled(
                    f"http://127.0.0.1:{self.server.server_address[1]}{ROUTE}",
                    bridge_token=BRIDGE_TOKEN,
                    owner_token=OWNER_TOKEN,
                ),
                operational=approvals(),
            )
        self.assertIn("authorized (G6)", str(refused.exception))
        self.assertEqual(self.hits, [])


class WiringTests(RunnerTestCase):
    """One accepted capture per window, and one cycle per accepted candle."""

    def test_accepted_capture_runs_exactly_one_cycle(self):
        backend = self.observer(FakeBackend(self.folder))
        report = self.execute(backend, windows=3)
        self.assertEqual(report["states"], ["OBSERVED"] * 3)
        self.assertEqual(len(backend.submitted), 3)
        self.assertEqual(backend.cycles, 3)
        self.assertEqual(report["cycles_run"], 3)
        self.assertEqual(report["authorized_window_id"], "SYNTHETIC-ONLY")
        self.assertEqual(
            [entry["bar_server"] for entry in report["cycles"]],
            [bar.isoformat() for bar in BARS[:3]],
        )

    def test_nothing_is_cycled_twice_for_one_candle(self):
        # The observer answers both windows with the same candle: the second
        # is a replay, refused before it can be submitted or cycled.
        backend = self.observer(FakeBackend(self.folder), bars=[BARS[0], BARS[0]], step=0)
        report = self.execute(backend, windows=2)
        self.assertEqual(backend.cycles, 1)
        self.assertEqual(len(backend.submitted), 1)
        # Under the approved offset the repeat is not even the candle this
        # window may carry, so it is refused before identity is consulted.
        self.assertIn("CANDLE_MISMATCH", report["details"])

    def test_challenge_mismatch_is_never_submitted(self):
        backend = self.observer(FakeBackend(self.folder), echo="f" * 32)  # never issued
        report = self.execute(backend)
        self.assertEqual(backend.submitted, [])
        self.assertEqual(backend.cycles, 0)
        self.assertIn("CHALLENGE_MISMATCH", report["details"])

    def test_unchallenged_capture_is_never_submitted(self):
        backend = FakeBackend(self.folder)
        backend.publish = lambda _nonce, _index: self.write(tick=TICK + 1)
        report = self.execute(backend)
        self.assertEqual(backend.submitted, [])
        self.assertEqual(backend.cycles, 0)
        self.assertIn("UNCHALLENGED", report["details"])

    def test_capture_for_another_candle_is_refused(self):
        # A future bar with this window's own nonce: refused on the approved
        # offset's expected candle, never by inferring broker time.
        backend = self.observer(FakeBackend(self.folder), offset_bars=3)
        report = self.execute(backend)
        self.assertEqual(backend.submitted, [])
        self.assertEqual(backend.cycles, 0)
        self.assertIn("CANDLE_MISMATCH", report["details"])

    def test_unverified_verdict_never_reaches_the_cycle(self):
        for verdict in ("STALE", "MISMATCH", "UNAVAILABLE"):
            with self.subTest(verdict=verdict):
                self.setUp()
                backend = self.observer(
                    FakeBackend(self.folder, responses=[{"verification": verdict}])
                )
                self.execute(backend)
                self.assertEqual(len(backend.submitted), 1)
                self.assertEqual(backend.cycles, 0)

    def test_refused_evidence_never_reaches_the_cycle(self):
        backend = self.observer(FakeBackend(self.folder, evidence_error=True))
        report = self.execute(backend)
        self.assertEqual(backend.cycles, 0)
        self.assertEqual(report["details"], ["SUBMIT_FAILED"])

    def test_a_failed_cycle_is_recorded_and_never_retried(self):
        backend = self.observer(FakeBackend(self.folder, cycle_error=True))
        report = self.execute(backend, windows=2)
        self.assertEqual(report["cycles"][0]["cycle"], "UNAVAILABLE")
        self.assertEqual(len(report["cycles"]), 2)  # one attempt per accepted candle

    def test_silent_window_reports_the_source_failure(self):
        backend = FakeBackend(self.folder)  # nothing is ever published
        report = self.execute(backend, windows=2)
        self.assertEqual(backend.submitted, [])
        self.assertEqual(backend.cycles, 0)
        self.assertEqual(backend.failures, ["SOURCE_UNAVAILABLE"] * 2)
        self.assertEqual(report["gaps"][0]["detail"], "NO_SNAPSHOT")

    def test_bounds_stop_the_run(self):
        backend = FakeBackend(self.folder)
        report = self.execute(
            backend,
            windows=4,
            operational=approvals(
                bounds=Bounds(
                    max_consecutive_mismatches=9, max_missed_bars=2, max_provider_calls_per_day=9
                )
            ),
        )
        self.assertEqual(report["stop_reason"], "MAX_MISSED_BARS")
        self.assertTrue(report["bounds_enforced"])

    def test_a_boundary_crossed_during_submission_runs_no_cycle(self):
        clock = HostClock()
        backend = self.observer(FakeBackend(self.folder))
        submit = backend.evidence

        def slow(payload):
            response = submit(payload)
            clock.advance()  # the candle boundary passes while evidence is in flight
            return response

        backend.evidence = slow  # type: ignore[method-assign]
        report = self.execute(backend, clock=clock)
        self.assertEqual(backend.cycles, 0)
        self.assertEqual(report["cycles"][0]["reason"], "BOUNDARY_MOVED")
        self.assertEqual(report["cycles_run"], 0)

    def test_a_cycle_about_another_candle_is_not_counted(self):
        backend = self.observer(FakeBackend(self.folder))
        backend.cycle = lambda _bar: {  # type: ignore[method-assign]
            "cycle": "RECORDED",
            "bar_open_utc": "2026-10-29T12:00:00+00:00",  # not the accepted candle
            "verification": "VERIFIED",
        }
        report = self.execute(backend)
        self.assertEqual(report["cycles"][0]["cycle"], "UNBOUND")
        self.assertEqual(report["cycles"][0]["reason"], "CYCLE_BAR_MISMATCH")
        self.assertEqual(report["cycles_run"], 0)

    def test_pre_existing_files_survive_a_restart_without_being_consumed(self):
        # What an earlier run or a manual capture left behind is never this
        # run's capture; the restarted run still takes its own.
        self.write(tick=TICK - 1, challenge="a" * 32)
        backend = self.observer(FakeBackend(self.folder))
        report = self.execute(backend, windows=1)
        self.assertEqual(len(backend.submitted), 1)
        self.assertEqual(backend.submitted[0]["closed_open_server"], BARS[0].isoformat())
        self.assertEqual(report["cycles_run"], 1)


class HostObservationTests(RunnerTestCase):
    """The monitor path witnesses the capture it accepts (W2 contract one)."""

    def test_accepted_evidence_carries_a_host_observation(self):
        backend = self.observer(FakeBackend(self.folder))
        self.execute(backend)
        evidence = backend.submitted[0]
        before = datetime.fromisoformat(evidence["host_observed_before_utc"])
        after = datetime.fromisoformat(evidence["host_observed_after_utc"])
        read_before = datetime.fromisoformat(evidence["bridge_read_before_utc"])
        read_after = datetime.fromisoformat(evidence["bridge_read_after_utc"])
        # The order the backend's own model requires, and a positive elapsed.
        self.assertLess(before, after)
        self.assertLessEqual(before, read_before)
        # Strict: the read's own two stamps are taken on either side of the
        # file I/O, so they can never be the same instant on a moving clock.
        self.assertLess(read_before, read_after)
        self.assertLessEqual(read_after, after)
        self.assertGreater(evidence["host_monotonic_elapsed_ns"], 0)
        # The lower bound predates the nonce this capture echoes, so it is a
        # real bound on the file's arrival and not a restatement of the read.
        self.assertEqual(evidence["capture_challenge"], backend.issued[0])
        self.assertLess(before, read_before)

    def test_the_wall_and_monotonic_bounds_agree(self):
        backend = self.observer(FakeBackend(self.folder))
        self.execute(backend)
        evidence = backend.submitted[0]
        wall = (datetime.fromisoformat(evidence["host_observed_after_utc"])
                - datetime.fromisoformat(evidence["host_observed_before_utc"]))
        # The backend compares these two to bound host clock drift.
        self.assertEqual(
            evidence["host_monotonic_elapsed_ns"], int(wall.total_seconds() * 1_000_000_000)
        )

    def test_an_unobserved_run_submits_no_observation_at_all(self):
        """Legacy: with no host clock the bridge invents nothing (MVP 1 path)."""
        backend = self.observer(FakeBackend(self.folder))
        clock = HostClock()
        monitor_report = monitor(
            self.folder,
            windows=1,
            clock=clock,
            poll_attempts=1,
            sleep=lambda _seconds: clock.advance(),
            issue=backend.challenge,
            submit=backend.evidence,
            bounds=approvals().bounds,
        )
        self.assertEqual(monitor_report["observed"], 1)
        for field in ("host_observed_before_utc", "host_observed_after_utc",
                      "host_monotonic_elapsed_ns"):
            self.assertNotIn(field, backend.submitted[0])

    def test_a_host_clock_that_never_moves_witnesses_nothing(self):
        backend = self.observer(FakeBackend(self.folder))
        clock = StuckClock()
        report = self.execute(
            backend, clock=clock, sleep=lambda _seconds: None, monotonic=clock.monotonic
        )
        # Fail closed: no claim is made, nothing is submitted and nothing cycles.
        self.assertEqual(backend.submitted, [])
        self.assertEqual(backend.cycles, 0)
        self.assertIn("HOST_CLOCK_UNUSABLE", report["details"])

    def test_a_backwards_host_clock_witnesses_nothing(self):
        backend = self.observer(FakeBackend(self.folder))
        clock = HostClock(step=timedelta(seconds=-1))
        report = self.execute(
            backend, clock=clock, sleep=lambda _seconds: None, monotonic=clock.monotonic
        )
        self.assertEqual(backend.submitted, [])
        self.assertIn("HOST_CLOCK_UNUSABLE", report["details"])


class BarScopedCycleTests(RunnerTestCase):
    """The cycle request names the candle its evidence was about (contract two)."""

    def test_the_request_names_the_accepted_candle(self):
        backend = self.observer(FakeBackend(self.folder))
        report = self.execute(backend, windows=2)
        # Offset zero in these approvals, so the requested UTC candle is the
        # raw bar of the capture that was just accepted — per window.
        self.assertEqual(
            backend.requested,
            [bar.replace(tzinfo=UTC).isoformat() for bar in BARS[:2]],
        )
        self.assertEqual(report["cycles_run"], 2)

    def test_the_request_is_shifted_by_the_approved_offset(self):
        backend = FakeBackend(self.folder)

        def publish(nonce, index):
            bar = BARS[index] + timedelta(hours=2)  # broker time, two hours ahead
            backend.processed_bar = BARS[index].replace(tzinfo=UTC).isoformat()
            self.write(
                tick=TICK + 900_000 * index,
                challenge=nonce,
                bar=bar.strftime("%Y.%m.%d %H:%M:%S"),
                tick_time_server=(bar + timedelta(minutes=20)).strftime("%Y.%m.%d %H:%M:%S"),
            )

        backend.publish = publish
        report = self.execute(backend, operational=approvals(offset_seconds=7200))
        # The candle named is UTC: the raw broker bar less the approved offset.
        self.assertEqual(backend.requested, [BARS[0].replace(tzinfo=UTC).isoformat()])
        self.assertEqual(report["cycles_run"], 1)

    def test_an_engine_that_refuses_the_named_candle_runs_no_cycle(self):
        backend = self.observer(FakeBackend(self.folder))
        backend.cycle_error = True  # what a 409 from the real handler looks like
        report = self.execute(backend)
        self.assertEqual(backend.cycles, 0)
        self.assertEqual(report["cycles"][0]["cycle"], "UNAVAILABLE")
        self.assertEqual(report["cycles_run"], 0)

    def test_a_refused_cycle_is_never_retried_for_the_same_candle(self):
        backend = self.observer(FakeBackend(self.folder, cycle_error=True))
        report = self.execute(backend, windows=2)
        # One request per accepted candle, and no second attempt at either.
        self.assertEqual(len(backend.requested), 2)
        self.assertEqual(len(set(backend.requested)), 2)
        self.assertEqual(report["cycles_run"], 0)


class ApprovalGateTests(RunnerTestCase):
    """Without the approvals, the run observes and sends nothing."""

    def test_observing_mode_issues_submits_and_cycles_nothing(self):
        self.write(tick=TICK, challenge="a" * 32)
        report = run(
            self.folder,
            windows=1,
            clock=Clock(),
            poll_attempts=1,
            sleep=lambda _seconds: None,
        )
        self.assertNotIn("cycles_run", report)
        self.assertFalse(report["bounds_enforced"])
        self.assertEqual(report["observed"], 0)

    def test_half_configured_accepting_mode_is_refused(self):
        backend = FakeBackend(self.folder)
        for kwargs in ({"backend": backend}, {"operational": approvals()}):
            with self.subTest(kwargs=sorted(kwargs)), self.assertRaises(ValueError):
                run(self.folder, windows=1, clock=Clock(), **kwargs)


class StubEngine:
    """The engine's own refusals, in process: one nonce once, one bar once.

    It stands where an HTTP stub used to: the transport is not under test —
    `Backend` sends nothing in W1 — so this fake answers the four calls
    directly and the flow touches no socket.
    """

    def __init__(self):
        self.challenges: set[str] = set()
        self.used: set[str] = set()
        self.bars: set[str] = set()
        self.cycles: list[str] = []
        self.counter = 0
        self.last_bar = ""
        self.requested: list[str] = []

    def challenge(self) -> str:
        self.counter += 1
        nonce = f"{self.counter:032x}"
        self.challenges.add(nonce)
        return nonce

    def evidence(self, payload: dict) -> dict:
        nonce = payload.get("capture_challenge")
        if nonce not in self.challenges or nonce in self.used:
            raise BackendError("/evidence refused: 409")  # unusable challenge
        self.used.add(nonce)
        bar = payload.get("closed_open_server")
        if bar in self.bars:
            raise BackendError("/evidence refused: 409")  # duplicate evidence
        self.bars.add(bar)
        self.last_bar = str(bar)
        return {"verification": "VERIFIED", "alert": "SUPPRESSED",
                "consent": False, "delivery": "DISABLED"}

    def cycle(self, bar_open_utc) -> dict:
        # The engine's own W2 refusal: a request about another candle is 409 and
        # claims nothing. Here the offset is zero, so the candle it completes is
        # the raw bar of the evidence it just accepted.
        completed = f"{self.last_bar}+00:00"
        self.requested.append(bar_open_utc.isoformat())
        if bar_open_utc.isoformat() != completed:
            raise BackendError("/cycle refused: 409")
        self.cycles.append("RECORDED")
        return {"cycle": "RECORDED", "verification": "VERIFIED",
                "bar_open_utc": completed,
                "alert": "SUPPRESSED", "delivery": "DISABLED"}

    def failure(self, reason: str) -> dict:
        if reason not in ("INVALID_SNAPSHOT", "SOURCE_UNAVAILABLE"):
            raise BackendError("/failure refused: 422")
        return {"verification": "UNAVAILABLE"}


class StubEngineTests(RunnerTestCase):
    """The same flow end to end, against a fake that refuses like the engine."""

    def setUp(self):
        super().setUp()
        self.stub = StubEngine()
        self.backend = self.stub

    def publishing(self, *, echo=None, bars=None):
        """The EA's part: one capture per issued nonce, published after it."""
        issue = self.stub.challenge
        state = {"index": 0}

        def challenge() -> str:
            nonce = issue()
            index = state["index"]
            state["index"] += 1
            bar = (bars or BARS)[index]
            self.write(
                tick=TICK + 900_000 * index,
                challenge=echo if echo is not None else nonce,
                bar=bar.strftime("%Y.%m.%d %H:%M:%S"),
                tick_time_server=(bar + timedelta(minutes=20)).strftime("%Y.%m.%d %H:%M:%S"),
            )
            return nonce

        self.stub.challenge = challenge  # type: ignore[method-assign]
        return self.stub

    def execute(self, **kwargs):
        clock = kwargs.setdefault("clock", HostClock())
        kwargs.setdefault("poll_attempts", 1)
        kwargs.setdefault("sleep", lambda _seconds: clock.advance())
        kwargs.setdefault("monotonic", clock.monotonic)
        return run(
            self.folder,
            backend=self.stub,
            operational=approvals(),
            **kwargs,
        )

    def test_end_to_end_challenge_capture_evidence_cycle(self):
        self.publishing()
        report = self.execute(windows=2)
        self.assertEqual(report["states"], ["OBSERVED", "OBSERVED"])
        self.assertEqual(self.stub.cycles, ["RECORDED"] * 2)
        self.assertEqual(report["cycles_run"], 2)
        self.assertEqual(len(self.stub.used), 2)

    def test_rejected_evidence_runs_no_cycle(self):
        self.publishing(echo="f" * 32)  # a nonce this backend never issued
        report = self.execute(windows=1)
        self.assertEqual(self.stub.cycles, [])
        self.assertIn("CHALLENGE_MISMATCH", report["details"])

    def test_failure_reports_use_the_backend_contract(self):
        self.assertEqual(
            self.stub.failure("SOURCE_UNAVAILABLE")["verification"], "UNAVAILABLE"
        )
        with self.assertRaises(BackendError):
            self.stub.failure("SOMETHING_ELSE")

    def test_restart_fails_closed_on_a_challenge_it_did_not_write(self):
        self.publishing()
        first = self.execute(windows=1)
        self.assertEqual(first["cycles_run"], 1)
        # A crashed run leaves its challenge behind. The next run must not
        # assume that file is its own, so it stops rather than overwrite it.
        # The CLI turns this into one refusal; nothing is submitted or cycled.
        with self.assertRaises(FileExistsError):
            self.execute(windows=1, clock=HostClock(datetime(
                2026, 10, 29, 11, 5, 29, tzinfo=UTC)))
        self.assertEqual(self.stub.cycles, ["RECORDED"])

    def test_restart_after_clearing_the_stale_challenge_cycles_once_more(self):
        self.publishing()
        self.execute(windows=1)
        (self.folder / CHALLENGE_FILE).unlink()  # the owner's documented restart step
        second = self.execute(windows=1, clock=HostClock(datetime(
            2026, 10, 29, 11, 5, 29, tzinfo=UTC)))
        # The file the first run left is not this run's capture; only the one
        # answering the new nonce is, and it is cycled exactly once.
        self.assertEqual(second["cycles_run"], 1)
        self.assertEqual(self.stub.cycles, ["RECORDED"] * 2)
        self.assertEqual(len(self.stub.bars), 2)


if __name__ == "__main__":  # pragma: no cover - the suite runs under discovery
    unittest.main()
