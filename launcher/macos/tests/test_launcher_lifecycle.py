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


if __name__ == "__main__":
    unittest.main()
