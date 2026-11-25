import importlib.util
import os
import plistlib
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "shadow_collector", Path(__file__).parents[1] / "shadow_collector.py")
sc = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(sc)


class ShadowCollectorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.saved = (sc.HOME, sc.BASE, sc.DATA, sc.AGENT)
        sc.HOME = self.root
        sc.BASE, sc.DATA = self.root / "base", self.root / "data"
        sc.AGENT = self.root / "LaunchAgents/x.plist"
        sc.DATA.mkdir()

    def tearDown(self):
        sc.HOME, sc.BASE, sc.DATA, sc.AGENT = self.saved
        self.tmp.cleanup()

    def test_job_is_a_low_priority_schedule_with_no_secrets_or_restart_loop(self):
        job = plistlib.loads(plistlib.dumps(sc.job(self.root / "r")))
        self.assertNotIn("KeepAlive", job)
        self.assertEqual(len(job["StartCalendarInterval"]), 4)
        self.assertTrue(job["RunAtLoad"])
        self.assertEqual(job["ProgramArguments"][0], "/usr/bin/sandbox-exec")
        self.assertEqual(job["Umask"], 0o077)
        self.assertFalse([k for k in job["EnvironmentVariables"] if "VSIGNAL" in k])

    def test_install_refuses_without_a_person_at_the_terminal(self):
        (self.root / "rel").mkdir()
        sc.BASE.mkdir()
        (sc.BASE / "prepared").symlink_to(self.root / "rel")
        stdin, sys.stdin = sys.stdin, open(os.devnull)
        try:
            with self.assertRaisesRegex(RuntimeError, "interactive owner step"):
                sc.install()
        finally:
            sys.stdin.close()
            sys.stdin = stdin
        self.assertFalse(sc.AGENT.exists())

    def test_uninstall_keeps_the_ledgers(self):
        (sc.DATA / "a.ndjson").write_text("x")
        with patch.object(sc, "launchctl") as launchctl:  # never the owner's own running job
            sc.uninstall()
        launchctl.assert_called_once()
        self.assertEqual((sc.DATA / "a.ndjson").read_text(), "x")

    @unittest.skipUnless(Path("/usr/bin/sandbox-exec").exists(), "macOS sandbox only")
    def test_sandbox_denies_network_processes_account_state_and_other_writes(self):
        state = self.root / "Library/Application Support/VSignal/state"
        ea = self.root / "t/MQL5/Files"
        for d in (state, ea):
            d.mkdir(parents=True)
            (d / "f").write_text("secret")
        (self.root / "ok").write_text("bars")
        profile = self.root / "p.sb"
        profile.write_text(sc.sandbox())

        def run(code):
            return subprocess.run(
                ["/usr/bin/sandbox-exec", "-f", str(profile), sys.executable, "-I", "-c", code],
                capture_output=True, text=True).returncode
        self.assertEqual(run(f"open({str(self.root / 'ok')!r}).read()"), 0)
        self.assertEqual(run(f"open({str(sc.DATA / 'w')!r},'w').write('x')"), 0)
        for denied in (
            "import socket; socket.create_connection(('127.0.0.1', 8018), 2)",
            "import socket; s=socket.socket(); s.bind(('127.0.0.1', 0)); s.listen()",
            "import os; os.fork()",
            "import subprocess; subprocess.run(['/usr/bin/true'], check=True)",
            f"open({str(state / 'f')!r}).read()", f"open({str(ea / 'f')!r}).read()",
            f"open({str(ea / 'VSignalDemoCommand.txt')!r}, 'w')",
            f"open({str(self.root / 'elsewhere')!r}, 'w')",
        ):
            self.assertNotEqual(run(denied), 0, denied)


if __name__ == "__main__":
    unittest.main()
