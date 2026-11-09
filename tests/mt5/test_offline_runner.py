"""MVP2-B2 W1: the offline runner that wires the monitor loop to the backend.

Everything here is synthetic and local. The observer is never executed — it is
reviewed source behind G1 and G2 — so these tests publish the files a 5 second
timer would. The backend is either an in-process fake or a stdlib loopback
stub bound to port 0 on 127.0.0.1; no MT5, no broker, no provider, no
notification and no network beyond that stub.

Consent stays off and delivery stays DISABLED: the stub never reports either,
and nothing here can reserve or send anything.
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

from mt5.local_gold_bridge import CHALLENGE_FILE, Bounds
from mt5.local_gold_runner import (
    FIXTURE_TRANSPORT_REQUIRED,
    ROUTE,
    Backend,
    BackendError,
    Operational,
    _NoRedirect,
    run,
)

BRIDGE_TOKEN = "synthetic-bridge-token-for-offline-tests-1"
OWNER_TOKEN = "synthetic-owner-token-for-offline-tests-02"
VERIFIED = {"verification": "VERIFIED"}


def fixture_opener():
    """A transport a test injects, with the same no-redirect handler."""
    return build_opener(_NoRedirect).open


class HostClock:
    """What a wall clock gives: the same instant until time actually passes.

    A scripted clock that jumped on every read could never show whether the
    candle boundary moved between accepting evidence and running a cycle, so
    this one advances only where a real run waits — in `sleep`.
    """

    def __init__(self, start=NOW):
        self.now = start

    def __call__(self):
        return self.now

    def advance(self, minutes=15):
        self.now += timedelta(minutes=minutes)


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

    fixture_transport = True  # in process: nothing here can reach a network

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

    def cycle(self) -> dict:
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
        # The cycle path is off by default because `/cycle` is not bar-scoped;
        # a fixture turns it on to exercise the wiring, and authorizes nothing.
        kwargs.setdefault("allow_unbound_cycle", True)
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

    def test_a_redirect_is_refused_and_no_token_is_leaked(self):
        moved = []

        class Moved(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                return

            def do_POST(self):  # noqa: N802
                moved.append(self.headers.get("Authorization"))
                self.send_response(302)
                self.send_header("Location", "http://evil.example/api/local/gold/challenge")
                self.end_headers()

        server = ThreadingHTTPServer(("127.0.0.1", 0), Moved)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        backend = Backend(
            f"http://127.0.0.1:{server.server_address[1]}{ROUTE}",
            bridge_token=BRIDGE_TOKEN,
            owner_token=OWNER_TOKEN,
            opener=fixture_opener(),
            timeout=5,
        )
        with self.assertRaises(BackendError) as refused:
            backend.challenge()
        # One refusal, naming the route and nothing else.
        self.assertNotIn(BRIDGE_TOKEN, str(refused.exception))
        self.assertNotIn(OWNER_TOKEN, str(refused.exception))
        self.assertEqual(moved, [f"Bearer {BRIDGE_TOKEN}"])  # the first hop only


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
    """A real-network transport sends nothing in W1, whatever is approved.

    The stub below is a real socket the default opener would reach; every test
    here asserts it was never touched.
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
        # The default opener: exactly what an unauthorized operational run
        # would hold.
        self.backend = Backend(
            f"http://127.0.0.1:{self.server.server_address[1]}{ROUTE}",
            bridge_token=BRIDGE_TOKEN,
            owner_token=OWNER_TOKEN,
            timeout=5,
        )

    def test_a_real_transport_is_refused_before_the_first_challenge(self):
        self.write(tick=TICK, challenge="a" * 32)
        for unbound in (False, True):
            with self.subTest(allow_unbound_cycle=unbound):
                with self.assertRaises(ValueError) as refused:
                    run(
                        self.folder,
                        windows=1,
                        clock=HostClock(),
                        backend=self.backend,
                        operational=approvals(),
                        allow_unbound_cycle=unbound,
                        poll_attempts=1,
                        sleep=lambda _seconds: None,
                    )
                self.assertIn("not authorized (G6)", str(refused.exception))
        self.assertEqual(self.hits, [])  # nothing reached the socket

    def test_every_endpoint_refuses_itself_on_a_real_transport(self):
        for call in (
            self.backend.challenge,
            lambda: self.backend.evidence({"capture_challenge": "a" * 32}),
            lambda: self.backend.failure("SOURCE_UNAVAILABLE"),
            self.backend.cycle,
        ):
            with self.subTest(call=call), self.assertRaises(BackendError) as refused:
                call()
            self.assertEqual(str(refused.exception), FIXTURE_TRANSPORT_REQUIRED)
        self.assertEqual(self.hits, [])

    def test_an_unknown_backend_object_is_not_taken_for_a_fixture(self):
        class Anything:
            challenge = staticmethod(lambda: "a" * 32)

        with self.assertRaises(ValueError):
            run(
                self.folder,
                windows=1,
                clock=HostClock(),
                backend=Anything(),
                operational=approvals(),
            )

    def test_an_injected_transport_is_what_makes_a_fixture_run(self):
        self.assertFalse(self.backend.fixture_transport)
        injected = Backend(
            self.backend.base_url,
            bridge_token=BRIDGE_TOKEN,
            owner_token=OWNER_TOKEN,
            opener=fixture_opener(),
            timeout=5,
        )
        self.assertTrue(injected.fixture_transport)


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

    def test_the_cycle_path_is_disabled_by_default(self):
        # `/cycle` is not bar-scoped, so the runner does not call it unless a
        # fixture explicitly accepts that gap.
        backend = self.observer(FakeBackend(self.folder))
        report = self.execute(backend, allow_unbound_cycle=False)
        self.assertEqual(backend.cycles, 0)
        self.assertEqual(len(backend.submitted), 1)
        self.assertEqual(report["cycles_run"], 0)
        self.assertEqual(report["cycles"][0]["reason"], "CYCLE_NOT_BAR_SCOPED")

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
        backend.cycle = lambda: {  # type: ignore[method-assign]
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


class StubBackend(ThreadingHTTPServer):
    """A loopback stand-in with the engine's own refusals, and nothing else."""

    allow_reuse_address = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), StubHandler)
        self.challenges: set[str] = set()
        self.used: set[str] = set()
        self.bars: set[str] = set()
        self.cycles: list[str] = []
        self.counter = 0
        self.last_bar = ""

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}{ROUTE}"


class StubHandler(BaseHTTPRequestHandler):
    def log_message(self, *_args):  # noqa: D102 - keep the test output quiet
        return

    def reply(self, status: int, body: dict) -> None:
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_POST(self):  # noqa: N802 - BaseHTTPRequestHandler's own spelling
        server = self.server
        route = self.path.removeprefix(ROUTE)
        token = self.headers.get("Authorization", "")
        wanted = OWNER_TOKEN if route == "/cycle" else BRIDGE_TOKEN
        if token != f"Bearer {wanted}":
            return self.reply(401, {"error": "local authorization required"})
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        body = json.loads(raw or b"{}")
        if route == "/challenge":
            server.counter += 1
            nonce = f"{server.counter:032x}"
            server.challenges.add(nonce)
            return self.reply(200, {"challenge": nonce, "issued_at_utc": "2026-10-29T10:45:00Z"})
        if route == "/evidence":
            nonce = body.get("capture_challenge")
            if nonce not in server.challenges or nonce in server.used:
                return self.reply(409, {"error": "capture challenge unusable"})
            server.used.add(nonce)
            bar = body.get("closed_open_server")
            if bar in server.bars:
                return self.reply(409, {"error": "duplicate broker evidence"})
            server.bars.add(bar)
            server.last_bar = bar
            return self.reply(200, {"verification": "VERIFIED", "alert": "SUPPRESSED",
                                    "consent": False, "delivery": "DISABLED"})
        if route == "/cycle":
            server.cycles.append("RECORDED")
            # The engine names the candle it processed; the runner checks it.
            return self.reply(200, {"cycle": "RECORDED", "verification": "VERIFIED",
                                    "bar_open_utc": f"{server.last_bar}+00:00",
                                    "alert": "SUPPRESSED", "delivery": "DISABLED"})
        if route == "/failure":
            if body.get("reason") not in ("INVALID_SNAPSHOT", "SOURCE_UNAVAILABLE"):
                return self.reply(422, {"error": "invalid source failure"})
            return self.reply(200, {"verification": "UNAVAILABLE"})
        return self.reply(404, {"error": "unavailable"})


class LoopbackTests(RunnerTestCase):
    """The same flow over HTTP, against a stub that answers like the engine."""

    def setUp(self):
        super().setUp()
        self.stub = StubBackend()
        thread = threading.Thread(target=self.stub.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.stub.server_close)
        self.addCleanup(self.stub.shutdown)
        # Injected explicitly: W1 refuses the default real-network transport,
        # so even this loopback stub is reached through a fixture opener.
        self.backend = Backend(
            self.stub.url,
            bridge_token=BRIDGE_TOKEN,
            owner_token=OWNER_TOKEN,
            opener=fixture_opener(),
            timeout=5,
        )

    def publishing(self, *, echo=None, bars=None):
        """The EA's part: one capture per issued nonce, published after it."""
        issue = self.backend.challenge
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

        self.backend.challenge = challenge  # type: ignore[method-assign]
        return self.backend

    def execute(self, **kwargs):
        clock = kwargs.setdefault("clock", HostClock())
        kwargs.setdefault("poll_attempts", 1)
        kwargs.setdefault("sleep", lambda _seconds: clock.advance())
        kwargs.setdefault("allow_unbound_cycle", True)
        return run(
            self.folder,
            backend=self.backend,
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

    def test_a_wrong_token_is_one_refusal_not_a_crash(self):
        backend = Backend(
            self.stub.url,
            bridge_token=OWNER_TOKEN[::-1],
            owner_token=OWNER_TOKEN,
            opener=fixture_opener(),
            timeout=5,
        )
        with self.assertRaises(BackendError):
            backend.challenge()

    def test_failure_reports_use_the_backend_contract(self):
        self.assertEqual(
            self.backend.failure("SOURCE_UNAVAILABLE")["verification"], "UNAVAILABLE"
        )
        with self.assertRaises(BackendError):
            self.backend.failure("SOMETHING_ELSE")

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
