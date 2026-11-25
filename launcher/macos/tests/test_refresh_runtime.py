import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / "refresh_runtime.py"
spec = importlib.util.spec_from_file_location("vsignal_refresh", SOURCE)
refresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refresh)


class ActivationTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.support = Path(self.temp.name)
        self.runtime = self.support / "runtime"
        self.runtime.mkdir()
        (self.runtime / "account-marker").write_text("unchanged")
        (self.support / "runtime-releases").mkdir()
        self.candidate = self.support / "runtime-releases/new"
        self.candidate.mkdir()
        self.patchers = [
            patch.object(refresh, "SUPPORT", self.support),
            patch.object(refresh, "RUNTIME", self.runtime),
            patch.object(refresh, "safe_state"),
            patch.object(refresh, "owned_ports", return_value=True),
            patch.object(refresh, "listeners", return_value=set()),
        ]
        for item in self.patchers:
            item.start()
            self.addCleanup(item.stop)

    def test_success_keeps_previous_runtime(self):
        with patch.object(refresh.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)), \
             patch.object(refresh, "health"):
            refresh.activate(self.candidate, "approved")
        self.assertEqual(self.runtime.resolve(), self.candidate.resolve())
        previous = list((self.support / "runtime-releases").glob("previous-*"))
        self.assertEqual(len(previous), 1)
        self.assertEqual((previous[0] / "account-marker").read_text(), "unchanged")

    def test_failed_health_restores_previous_runtime(self):
        commands = []

        def record(command, **kwargs):
            commands.append(command[-1])
            return subprocess.CompletedProcess(command, 0)

        with patch.object(refresh.subprocess, "run", side_effect=record), \
             patch.object(refresh, "health", side_effect=RuntimeError("unhealthy")):
            with self.assertRaisesRegex(RuntimeError, "unhealthy"):
                refresh.activate(self.candidate, "approved")
        self.assertFalse(self.runtime.is_symlink())
        self.assertEqual((self.runtime / "account-marker").read_text(), "unchanged")
        self.assertEqual(commands[-2:], ["stop", "start"])

    def test_failed_second_refresh_restores_previous_link(self):
        previous = self.support / "runtime-releases/previous-approved"
        self.runtime.rename(previous)
        self.runtime.symlink_to(previous, target_is_directory=True)
        with patch.object(refresh.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)), \
             patch.object(refresh, "health", side_effect=RuntimeError("unhealthy")):
            with self.assertRaisesRegex(RuntimeError, "unhealthy"):
                refresh.activate(self.candidate, "approved")
        self.assertTrue(self.runtime.is_symlink())
        self.assertEqual(self.runtime.resolve(), previous.resolve())


class AppInstall(unittest.TestCase):
    def test_the_app_follows_the_runtime_and_the_old_one_is_kept_as_no_application(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            app = home / "Applications/VSignal.app/Contents/Resources"
            app.mkdir(parents=True)
            (app / "vsignal-launcher").write_text("old")
            (app / "gone.py").write_text("old only")
            source = home / "candidate/launcher/macos/VSignal.app/Contents/Resources"
            source.mkdir(parents=True)
            (source / "vsignal-launcher").write_text("new")
            (home / "VSignal").mkdir()
            with patch.object(refresh, "SUPPORT", home / "VSignal"), \
                 patch.object(refresh.Path, "home", return_value=home):
                refresh.install_app(home / "candidate")
            self.assertEqual((app / "vsignal-launcher").read_text(), "new")
            self.assertFalse((app / "gone.py").exists())
            kept = next((home / "VSignal/app-previous").iterdir())
            self.assertFalse(kept.name.endswith(".app"))
            self.assertEqual((kept / "Contents/Resources/gone.py").read_text(), "old only")


class CapableRefresh(unittest.TestCase):
    """A Demo-capable refresh needs the bridge readonly; nothing else is loosened."""

    def check(self, **changes):
        base = {"VSIGNAL_RUNTIME_DIR": "", "VSIGNAL_STATE_DIR": "", "VSIGNAL_ENGINE_PORT": "8018",
                "VSIGNAL_WEB_PORT": "3017", "VSIGNAL_MT5_MODE": "off",
                "VSIGNAL_AGENT_ENABLED": "false", "VSIGNAL_MT5_STOP_ON_QUIT": "false",
                "VSIGNAL_EXECUTION_AUTHORIZATION": "", "VSIGNAL_MT5_DEMO_BRIDGE": "readonly"}
        with tempfile.TemporaryDirectory() as tmp:
            support = Path(tmp)
            base.update(VSIGNAL_RUNTIME_DIR=str(support / "runtime"),
                        VSIGNAL_STATE_DIR=str(support / "state"), **changes)
            config = support / "config.env"
            config.write_text("".join(f'{k}="{v}"\n' for k, v in base.items()))
            config.chmod(0o600)
            with patch.object(refresh, "SUPPORT", support), \
                 patch.object(refresh, "RUNTIME", support / "runtime"), \
                 patch.object(refresh, "STATE", support / "state"):
                refresh.safe_state()

    def test_bridge_off_and_readonly_are_accepted(self):
        self.check()
        self.check(VSIGNAL_MT5_DEMO_BRIDGE="off")

    def test_anything_else_is_still_refused(self):
        for name, value in (("VSIGNAL_MT5_DEMO_BRIDGE", "send"), ("VSIGNAL_MT5_DEMO_BRIDGE", ""),
                            ("VSIGNAL_AGENT_ENABLED", "true"), ("VSIGNAL_MT5_MODE", "launch"),
                            ("VSIGNAL_EXECUTION_AUTHORIZATION", "some-review-id")):
            with self.subTest(name=name, value=value), self.assertRaisesRegex(RuntimeError, name):
                self.check(**{name: value})


if __name__ == "__main__":
    unittest.main()
