"""4B-1C launcher lifecycle: genuine-agent detection and the single-instance lock.

The functions under test are extracted verbatim from the launcher and run in
zsh with stubbed log/fail, so what is tested is the shipped text.
"""

import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

LAUNCHER = Path(__file__).resolve().parents[1] / "VSignal.app/Contents/Resources/vsignal-launcher"


def function(name: str) -> str:
    text = LAUNCHER.read_text()
    match = re.search(rf"^{name}\(\) {{.*?^}}\n", text, re.S | re.M)
    assert match, name
    return match.group(0)


PRELUDE = 'log() { print -r -- "$*" }\nfail() { print -r -- "FAIL: $*"; exit 1 }\n'


# The mobile branch with a verifier that always refuses.
MOBILE = (function("check_mobile_capable_start")
          + "mobile_py() { print -r -- NO_GRANT; return 2 }\n")


def zsh(script: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["zsh", "-c", script, *args], capture_output=True, text=True, timeout=30)


class AgentDetection(unittest.TestCase):
    def test_a_shell_mentioning_the_module_is_not_an_agent_but_a_python_agent_is(self):
        shell = subprocess.Popen(["/bin/sh", "-c", "sleep 20 # -m mt5.vsignal_agent run"])
        agent = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(20)",
                                  "-m", "mt5.vsignal_agent", "run"])
        try:
            time.sleep(0.3)
            found = zsh(PRELUDE + function("agent_pids") + "agent_pids").stdout.split()
            self.assertIn(str(agent.pid), found)
            self.assertNotIn(str(shell.pid), found)
        finally:
            shell.kill()
            agent.kill()


class LauncherLock(unittest.TestCase):
    def script(self, rundir: str, tail: str) -> str:
        return (PRELUDE + f'RUNDIR="{rundir}"\n' + function("acquire_lock") +
                "acquire_lock\n" + tail)

    def test_a_second_launcher_is_refused_while_the_first_holds_the_lock(self):
        with tempfile.TemporaryDirectory() as rundir:
            first = subprocess.Popen(["zsh", "-c", self.script(rundir, "sleep 5"),
                                      "vsignal-launcher"])
            try:
                for _ in range(50):
                    if (Path(rundir) / "launcher.lock/pid").exists():
                        break
                    time.sleep(0.1)
                second = zsh(self.script(rundir, "print acquired"), "vsignal-launcher")
                self.assertIn("already starting or stopping", second.stdout)
                self.assertNotIn("acquired", second.stdout)
            finally:
                first.kill()

    def test_the_lock_is_released_on_exit_and_a_stale_lock_is_reclaimed(self):
        with tempfile.TemporaryDirectory() as rundir:
            done = zsh(self.script(rundir, "print acquired"), "vsignal-launcher")
            self.assertIn("acquired", done.stdout)
            self.assertFalse((Path(rundir) / "launcher.lock").exists())
            stale = Path(rundir) / "launcher.lock"
            stale.mkdir()
            (stale / "pid").write_text("999999")
            again = zsh(self.script(rundir, "print acquired"), "vsignal-launcher")
            self.assertIn("acquired", again.stdout)



class NativeLaunch(unittest.TestCase):
    def test_services_do_not_inherit_the_app_identity(self):
        text = LAUNCHER.read_text()
        gates = re.search(r"typeset -ga SEND_GATES=\(.*?\)\n", text, re.S).group(0)
        scrub = re.search(r"typeset -ga SCRUB=\(\).*?SCRUB\+=\(-u __CFBundleIdentifier\)\n",
                          text, re.S).group(0)
        script = gates + scrub + 'env $SCRUB /usr/bin/printenv __CFBundleIdentifier; print "rc=$?"'
        out = subprocess.run(["zsh", "-c", script], capture_output=True, text=True,
                             env={"PATH": "/usr/bin:/bin",
                                  "__CFBundleIdentifier": "local.vsignal.launcher"})
        self.assertNotIn("local.vsignal.launcher", out.stdout, out.stderr)
        self.assertIn("rc=1", out.stdout, out.stderr)

    def test_a_refused_double_click_is_logged_before_config_and_lock(self):
        with tempfile.TemporaryDirectory() as home:
            stub = Path(home) / "bin"
            stub.mkdir()
            (stub / "osascript").write_text("#!/bin/sh\nexit 0\n")
            (stub / "osascript").chmod(0o755)
            support = Path(home) / "Library/Application Support/VSignal"
            support.mkdir(parents=True)
            (support / "config.env").write_text('VSIGNAL_RUNTIME_DIR=""\n')
            subprocess.run(["zsh", str(LAUNCHER), "gui"], capture_output=True, text=True,
                           timeout=30,
                           env={"HOME": home, "PATH": f"{stub}:/usr/bin:/bin"})
            log = (support / "launcher.log").read_text()
            self.assertIn("app opened at", log)
            self.assertIn("ERROR: Set VSIGNAL_RUNTIME_DIR", log)


class DemoSessionStop(unittest.TestCase):
    def test_stop_vsignal_ends_a_demo_session_before_stopping_services(self):
        body = function("cmd_stop")
        end = body.index("demo_py end --reason STOP_VSIGNAL")
        self.assertLess(end, body.index("stop_one agent"))
        self.assertIn("demo_session_active &&", body)



class DemoCapableColdStart(unittest.TestCase):
    """4B-2: a reviewed Demo-capable build starts on the owner's policy alone, with
    the kill switch still engaged and no authorization claimed."""

    def run_check(self, armed: str, verifier_rc: int, bridge: str = "readonly"):
        with tempfile.TemporaryDirectory() as tmp:
            stub = Path(tmp) / "py"
            stub.write_text(f'#!/bin/sh\necho "verifier $*"\nexit {verifier_rc}\n')
            stub.chmod(0o755)
            script = (PRELUDE + "typeset -ga SCRUB=()\n" + MOBILE + function("check_demo_capable_cold_start")
                      + f'PY={stub}; RES=/res; RUNTIME={tmp}; STATE=/state\n'
                      + f'VSIGNAL_MT5_DEMO_BRIDGE={bridge}\n'
                      + 'VSIGNAL_MT5_DEMO_BINDING=' + "a" * 32 + '\n'
                      + 'VSIGNAL_MT5_DEMO_LOGIN=1004819258\n'
                      + 'check_demo_capable_cold_start "$1"; print -r -- "STARTED"\n')
            return zsh(script, "zsh", armed)  # -c: the first argument is $0

    def test_only_the_owner_policy_lets_a_capable_build_start(self):
        both = "DEMO_SEND_AUTHORIZED=True\nHOST_DEMO_COMMAND_AUTHORIZED=True"
        ok = self.run_check(both, 0)
        self.assertIn("STARTED", ok.stdout)
        self.assertIn("verifier /res/verify_demo_authorization.py --policy /state/workspaces", ok.stdout)
        self.assertIn("kill switch engaged", ok.stdout)
        for armed, rc, bridge in ((both, 1, "readonly"),       # no current owner policy
                                  (both, 0, "off"),            # account not observed
                                  ("DEMO_SMOKE_SEND_REVIEW_ID='x'", 0, "readonly"),
                                  ("HOST_MOBILE_SEND_AUTHORIZED=True", 0, "readonly")):
            refused = self.run_check(armed, rc, bridge)
            self.assertIn("FAIL:", refused.stdout)
            self.assertNotIn("STARTED", refused.stdout)

    def test_the_cold_start_claims_no_authorization_and_keeps_the_kill_switch(self):
        self.assertNotIn("AUTHORIZED=1", function("check_demo_capable_cold_start"))
        self.assertNotIn("AUTHORIZED=1", function("check_runtime_sending_off"))
        start = function("cmd_start")
        self.assertLess(start.index("check_runtime_sending_off"), start.index("engage_kill_switch"))

    def test_check_and_start_use_the_same_gate_rule(self):
        """`check` (which the refresh runs) accepts a capable build exactly when start does."""
        both = "DEMO_SEND_AUTHORIZED=True\\nHOST_DEMO_COMMAND_AUTHORIZED=True"
        for report, rc, ok in ((both, 0, True), (both, 1, False),
                               ("DEMO_SEND_AUTHORIZED=False", 1, True),
                               (both + "\\nHOST_DEMO_UAT_REVIEW_ID='legacy-1'", 0, False),
                               (both + "\\nDEMO_UAT_SEND_REVIEW_ID='legacy-1'", 0, False),
                               (both + "\\nHOST_MOBILE_SEND_AUTHORIZED=True", 0, False)):
            with tempfile.TemporaryDirectory() as tmp, self.subTest(report=report, rc=rc):
                stub = Path(tmp) / "py"
                stub.write_text(f"#!/bin/sh\nexit {rc}\n")
                stub.chmod(0o755)
                out = zsh(PRELUDE + "typeset -ga SCRUB=()\nAUTHORIZED=0\n"
                          + MOBILE + function("check_demo_capable_cold_start")
                          + function("check_runtime_sending_off")
                          + f'runtime_send_gates() {{ print -- "{report}" }}\n'
                          + f"PY={stub}; RES=/res; RUNTIME={tmp}; STATE=/state\n"
                          + "VSIGNAL_MT5_DEMO_BRIDGE=readonly; VSIGNAL_MT5_DEMO_LOGIN=1004819258\n"
                          + "VSIGNAL_MT5_DEMO_BINDING=" + "a" * 32 + "\n"
                          + "if ( check_runtime_sending_off ) >/dev/null 2>&1; then print OK;"
                          + " else print REFUSED; fi")
                self.assertEqual(out.stdout.strip(), "OK" if ok else "REFUSED", out.stderr)
        self.assertIn("( check_runtime_sending_off )", LAUNCHER.read_text())
        self.assertIn('send_gates.py" "$RUNTIME"', function("runtime_send_gates"))


class MobileCapableStart(unittest.TestCase):
    """A mobile-capable build starts only under the owner's one-message authorization."""

    BOTH = "MOBILE_SEND_AUTHORIZED=True\\nHOST_MOBILE_SEND_AUTHORIZED=True"

    def decide(self, report: str, verify_rc: int = 0, gates_rc: int = 0):
        return zsh(PRELUDE + "typeset -ga SCRUB=()\nAUTHORIZED=0\n"
                   + function("check_mobile_capable_start")
                   + function("check_demo_capable_cold_start")
                   + function("check_runtime_sending_off")
                   + f'runtime_send_gates() {{ print -- "{report}"; return {gates_rc} }}\n'
                   + f"mobile_py() {{ print -r -- \"verify $*\"; return {verify_rc} }}\n"
                   + "PY=/usr/bin/false; RES=/res; RUNTIME=/; STATE=/state\n"
                   + "VSIGNAL_MT5_DEMO_BRIDGE=readonly; VSIGNAL_MT5_DEMO_LOGIN=1004819258\n"
                   + "VSIGNAL_MT5_DEMO_BINDING=" + "a" * 32 + "\n"
                   + "check_runtime_sending_off; print -r -- STARTED").stdout

    def test_both_flags_and_a_confirmed_grant_are_required(self):
        out = self.decide(self.BOTH)
        self.assertIn("STARTED", out)
        self.assertIn("verify verify-start", out)
        for report, verify, gates in (
            (self.BOTH, 2, 0),                                  # no grant
            ("MOBILE_SEND_AUTHORIZED=True", 0, 0),              # inconsistent
            ("HOST_MOBILE_SEND_AUTHORIZED=True", 0, 0),
            (self.BOTH + "\\nDEMO_SEND_AUTHORIZED=True", 0, 0),  # any order gate
            (self.BOTH + "\\nHOST_DEMO_COMMAND_AUTHORIZED=True", 0, 0),
            (self.BOTH + "\\nHOST_DEMO_UAT_REVIEW_ID='x'", 0, 0),
            ("REFUSED: anything", 0, 2),                        # gates not established
        ):
            with self.subTest(report=report):
                self.assertNotIn("STARTED", self.decide(report, verify, gates))

    def test_it_claims_no_order_authorization_and_order_authorization_refuses_it(self):
        self.assertNotIn("AUTHORIZED=1", function("check_mobile_capable_start"))
        body = function("check_demo_only_authorization")
        self.assertLess(body.index("Could not establish"), body.index("mobile send gate armed"))

    def test_stop_ends_an_open_authorization_before_the_services(self):
        body = function("cmd_stop")
        self.assertLess(body.index("mobile_open && { mobile_py revoke"),
                        body.index("stop_one agent"))
        for state, expected in (('{"active": true, "open": false}', "kept"),
                                ('{"active": true, "open": true}', "ended"), ("", "ended")):
            with tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / "mobile-test.json").write_text("{}")
                out = zsh(function("mobile_open") + f"SUPPORT={tmp}\n"
                          + f"mobile_py() {{ print -r -- '{state}' }}\n"
                          + "mobile_open && print ended || print kept")
                self.assertEqual(out.stdout.strip(), expected)

    def test_the_id_reaches_the_module_only_through_a_pipe(self):
        body = function("cmd_mobile_id")
        self.assertIn("with hidden answer", body)
        self.assertIn("2>/dev/null | mobile_py enter-id", body)
        self.assertIn("head -n 1 | mobile_py enter-id", body)
        self.assertNotIn("MOBILE_ID", LAUNCHER.read_text())
        self.assertEqual(body.count("mobile_py enter-id 2>&1"), 2)  # no argument follows


class SendGates(unittest.TestCase):
    """The flags are read from their real source, and any doubt refuses."""

    ROOT = Path(__file__).resolve().parents[3]

    def run_on(self, *edits):
        import shutil

        with tempfile.TemporaryDirectory() as tmp:
            runtime = Path(tmp)
            shutil.copytree(self.ROOT / "services/engine/app", runtime / "services/engine/app",
                            ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copytree(self.ROOT / "mt5", runtime / "mt5",
                            ignore=shutil.ignore_patterns("__pycache__"))
            for name, old, new in edits:
                path = runtime / name
                text = path.read_text()
                self.assertIn(old, text)
                path.write_text(text.replace(old, new, 1))
            return subprocess.run(
                [sys.executable, str(LAUNCHER.with_name("send_gates.py")), tmp],
                capture_output=True, text=True, timeout=60,
                env={"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1",
                     "PYTHONPATH": f"{runtime}/services/engine:{runtime}"})

    def test_the_default_build_reports_every_gate_off(self):
        out = self.run_on()
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        for name in ("MOBILE_SEND_AUTHORIZED", "HOST_MOBILE_SEND_AUTHORIZED",
                     "DEMO_SEND_AUTHORIZED", "HOST_DEMO_COMMAND_AUTHORIZED"):
            self.assertIn(f"{name}=False\n", out.stdout)

    def test_the_engine_mobile_flag_is_seen_and_doubt_refuses(self):
        alerts, host = "services/engine/app/platform/alerts.py", "mt5/demo_terminal.py"
        line = "MOBILE_SEND_AUTHORIZED = False"
        self.assertIn("\nMOBILE_SEND_AUTHORIZED=True\n", self.run_on(
            (alerts, line, "MOBILE_SEND_AUTHORIZED = True")).stdout)
        for edit in (
            (alerts, line, "MOBILE_SENDING = False"),                       # missing
            (alerts, line, line + "\nMOBILE_SEND_AUTHORIZED = False"),      # repeated
            (alerts, line, "MOBILE_SEND_AUTHORIZED = bool(0)"),             # computed
            (alerts, line, "MOBILE_SEND_AUTHORIZED = 0"),                   # wrong type
            (host, "HOST_MOBILE_SEND_AUTHORIZED = False",
             "HOST_MOBILE_SEND_AUTHORIZED = False\nimport app.platform.alerts as _a\n"
             "_a.MOBILE_SEND_AUTHORIZED = True"),                           # set elsewhere
            ("services/engine/app/platform/demo_bridge.py", "DEMO_SEND_AUTHORIZED = False",
             "DEMO_SEND_AUTHORIZED = False\nMOBILE_SEND_AUTHORIZED = False"),
            ("services/engine/app/local_gold_mt5_exec.py", "DEMO_SEND_AUTHORIZED = False",
             "DEMO_SEND_AUTHORIZED = True"),
        ):
            with self.subTest(edit=edit):
                out = self.run_on(edit)
                self.assertEqual(out.returncode, 2, out.stdout)
                self.assertIn("REFUSED:", out.stdout)


class ReconciliationRecovery(unittest.TestCase):
    def test_an_unresolved_outcome_brings_the_agent_back_read_only(self):
        for unresolved, wanted in ((0, "WANTED"), (1, "OFF"), (2, "OFF")):
            out = zsh("VSIGNAL_AGENT_ENABLED=false\nsession_active() { false }\n"
                      "demo_session_active() { false }\nmobile_beside() { false }\n"
                      f"demo_py() {{ return {unresolved} }}\n"
                      + function("demo_unresolved") + function("agent_wanted")
                      + "agent_wanted && print WANTED || print OFF")
            self.assertEqual(out.stdout.strip(), wanted)
        self.assertIn("demo_unresolved || mobile_beside; } && VSIGNAL_MT5_DEMO_BRIDGE=readonly",
                      function("start_agent"))
        self.assertIn("start_agent", function("cmd_start"))


if __name__ == "__main__":
    unittest.main()
