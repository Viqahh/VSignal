"""A broker profile is a separate terminal that can only observe."""

import importlib.util
import os
import stat
import tempfile
import unittest
from pathlib import Path

from test_launcher_lifecycle import LAUNCHER, PRELUDE, function, zsh

RES = LAUNCHER.parent


def module():
    spec = importlib.util.spec_from_file_location("broker_profile", RES / "broker_profile.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Profiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.support = self.root / "VSignal"
        self.support.mkdir()
        self.source = self.root / "source"
        (self.source / "config").mkdir(parents=True)
        (self.source / "config/accounts.dat").write_text("SECRET")
        self.experts = self.root / "experts"
        self.experts.mkdir()
        mod = module()
        for name in mod.PROGRAMS:
            (self.source / name).write_text("program")
        for name in mod.EXPERTS:
            (self.experts / name).write_text("expert")
        self.mod = mod

    def add(self, name="second", **over):
        args = dict(server="Other-Demo", symbol="GOLDx", login="87654777", offset=10800)
        args.update(over)
        if not (self.root / f"VSignal-MT5-{name}").exists():
            self.mod.terminal(name, self.source, self.experts, self.support)
        return self.mod.bind(name, args["server"], args["symbol"], args["login"], args["offset"],
                             self.support)

    def load(self, extra=""):
        return zsh(PRELUDE + function("load_profile") + function("default_profile_only")
                   + f'SUPPORT={self.support}; STATE={self.root}/state; VSIGNAL_MT5_FILES=monex\n'
                   + "VSIGNAL_EXECUTION_AUTHORIZATION=x; VSIGNAL_MT5_DEMO_LOGIN=1\n"
                   + 'load_profile; print -r -- "P=$PROFILE F=$VSIGNAL_MT5_FILES A=$AGENT_DIR '
                   + 'X=[$VSIGNAL_EXECUTION_AUTHORIZATION] E=$PROFILE_ENV"\n' + extra)

    def test_a_new_terminal_carries_programs_only_and_private_files(self):
        self.add()
        root = self.root / "VSignal-MT5-second"
        names = {path.name for path in root.rglob("*") if path.is_file()}
        self.assertEqual(names, {"terminal64.exe", "MetaEditor64.exe", "VSigDemoBridge.ex5",
                                 "VSigGoldAutoSnapshot.ex5", "sandbox.sb",
                                 "launch-readonly.command", "VSigDemoBridge.readonly.set",
                                 "VSigGoldAutoSnapshot.set"})
        preset = (root / "terminal/MQL5/Presets/VSigDemoBridge.readonly.set").read_text()
        for line in ("ReadOnlyOnly=true", "EnableMobileSend=false", "ApprovedCommissionPerLot=-1"):
            self.assertIn(line, preset)
        self.assertEqual(stat.S_IMODE(os.stat(self.support / "profiles/second.env").st_mode), 0o600)
        for call in (lambda: self.add(), lambda: self.add("../x"), lambda: self.add("default"),
                     lambda: self.add("b", server='x"; rm'), lambda: self.add("c", login="abc")):
            self.assertRaises(self.mod.Refused, call)

    def test_the_default_profile_is_unchanged_and_a_profile_replaces_every_monex_value(self):
        out = self.load().stdout
        self.assertIn(f"P= F=monex A={self.root}/state X=[x]", out)
        self.add()
        (self.support / "active-profile").write_text("second\n")
        out = self.load('default_profile_only "Demo execution"; print ARMED').stdout
        self.assertIn("P=second", out)
        self.assertNotIn("monex", out)
        self.assertIn("X=[]", out)  # no execution authorization crosses over
        self.assertIn("VSIGNAL_MT5_DEMO_SERVER=Other-Demo", out)
        self.assertIn("FAIL: Demo execution", out)
        self.assertNotIn("ARMED", out)

    def test_an_unsafe_profile_is_refused(self):
        self.add()
        file = self.support / "profiles/second.env"
        (self.support / "active-profile").write_text("second\n")
        for change in (lambda: file.chmod(0o644),
                       lambda: (file.chmod(0o600), file.write_text(file.read_text() + "PATH=/x\n")),
                       lambda: (self.support / "active-profile").write_text("../second\n")):
            change()
            self.assertIn("FAIL:", self.load().stdout)

    def test_a_terminal_prompt_is_shown_and_only_the_answer_is_returned(self):
        import subprocess

        script = ("GUI=0\n" + function("ask") + 'answer=$(ask "Paste it:"); print -r -- "[$answer]"')
        out = subprocess.run(["zsh", "-c", script], input="CODE123\n", capture_output=True,
                             text=True, timeout=20)
        self.assertEqual(out.stdout, "[CODE123]\n")
        self.assertIn("Paste it:", out.stderr)

    def test_a_copy_outside_applications_refuses_to_act(self):
        for res, ok in ((f"{self.root}/Applications/VSignal.app/Contents/Resources", True),
                        (f"{self.root}/worktree/VSignal.app/Contents/Resources", False)):
            Path(res).mkdir(parents=True)
            out = zsh(PRELUDE + function("cmd_gui").split("  if running engine")[0] + "print PASSED\n}\n"
                      + f"HOME={self.root}; RES={res}; cmd_gui").stdout
            self.assertEqual("PASSED" in out, ok, out)

    def test_the_session_environment_and_switch_guard_are_wired(self):
        self.assertIn("$PROFILE_ENV", function("session_py"))
        self.assertIn("$PROFILE_ENV", function("start_agent"))
        for name in ("cmd_demo_start", "cmd_mobile_authorize"):
            self.assertIn("default_profile_only", function(name))
        body = function("cmd_session_start")
        self.assertLess(body.index("enroll_agent"), body.index("session_py start"))
        body = function("cmd_profile")
        self.assertLess(body.index("session_active"), body.index("active-profile"))


if __name__ == "__main__":
    unittest.main()
