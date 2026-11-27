"""A broker profile is a separate, isolated terminal that starts empty and unauthorized."""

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
        return zsh(PRELUDE + function("load_profile")
                   + f'SUPPORT={self.support}; STATE={self.root}/state; VSIGNAL_MT5_FILES=monex\n'
                   + "VSIGNAL_EXECUTION_AUTHORIZATION=x; VSIGNAL_MT5_DEMO_LOGIN=1\n"
                   + 'load_profile; print -r -- "P=$PROFILE F=$VSIGNAL_MT5_FILES A=$AGENT_DIR '
                   + 'X=[$VSIGNAL_EXECUTION_AUTHORIZATION] E=$PROFILE_ENV"\n' + extra)

    def test_a_new_terminal_carries_programs_only_and_private_files(self):
        self.add()
        root = self.root / "VSignal-MT5-second"
        names = {path.name for path in root.rglob("*") if path.is_file()}
        self.assertEqual(names, {"terminal64.exe", "MetaEditor64.exe", "VSignal.ex5",
                                 "sandbox.sb", "launch-readonly.command", "vsignal-start.ini"})
        self.assertEqual(stat.S_IMODE(os.stat(self.support / "profiles/second.env").st_mode), 0o600)
        for call in (lambda: self.add(), lambda: self.add("../x"), lambda: self.add("default"),
                     lambda: self.add("b", server='x"; rm'), lambda: self.add("c", login="abc")):
            self.assertRaises(self.mod.Refused, call)

    def test_startup_does_not_attach_a_second_hub_to_a_saved_profile(self):
        self.add()
        root = self.root / "VSignal-MT5-second"
        startup = root / "wine-prefix/drive_c/vsignal-start.ini"
        self.assertIn("Expert=VSignal", startup.read_text())
        charts = root / "terminal/MQL5/Profiles/Charts/Default"
        charts.mkdir(parents=True)
        (charts / "chart01.chr").write_text("path=Experts\\VSignal.ex5", encoding="utf-16")
        self.mod.startup(root, "GOLDx")
        self.assertNotIn("Expert=VSignal", startup.read_text())
        self.assertNotIn("[StartUp]", startup.read_text())

    def test_startup_restores_hub_after_mt5_removes_failed_chart_expert(self):
        self.add()
        root = self.root / "VSignal-MT5-second"
        startup = root / "wine-prefix/drive_c/vsignal-start.ini"
        charts = root / "terminal/MQL5/Profiles/Charts/Default"
        charts.mkdir(parents=True)
        chart = charts / "chart01.chr"
        chart.write_text("path=Experts\\VSignal.ex5", encoding="utf-16")
        self.mod.startup(root, "GOLDx")
        self.assertNotIn("Expert=VSignal", startup.read_text())
        chart.write_text("", encoding="utf-16")  # MT5 removes an expert after init timeout.
        self.mod.startup(root, "GOLDx")
        self.assertIn("Expert=VSignal", startup.read_text())
        self.assertIn("Symbol=GOLDx", startup.read_text())

    def test_the_default_profile_is_unchanged_and_a_profile_replaces_every_monex_value(self):
        out = self.load().stdout
        self.assertIn(f"P= F=monex A={self.root}/state X=[x]", out)
        self.add()
        (self.support / "active-profile").write_text("second\n")
        out = self.load().stdout
        self.assertIn("P=second", out)
        self.assertNotIn("monex", out)
        self.assertIn("X=[]", out)  # no execution authorization crosses over
        self.assertIn("VSIGNAL_MT5_DEMO_SERVER=Other-Demo", out)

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
        for name in ("demo_py", "mobile_py", "onboarding_py"):
            self.assertIn("$PROFILE_ENV", function(name))  # each account's own identity
        body = function("cmd_demo_start")
        order = [body.index(text) for text in (
            "use_selected_account", "owner_ok", "OWNER_SWITCHED_TO_DEMO", "make-safe",
            "demo_py start", "apply_in_process || { demo_failed", "demo_py arm")]
        self.assertEqual(order, sorted(order))  # the owner's yes comes before any grant
        for reason in ("BUILD_FAILED", "AGENT_START_FAILED", "ARM_REFUSED"):
            self.assertIn(f"demo_failed {reason}", body)  # every failure takes it all back
        body = function("cmd_session_start")
        self.assertLess(body.index("prepare_start"), body.index("session_py start"))
        self.assertIn("enroll_agent", function("prepare_start"))
        body = function("cmd_profile")
        self.assertLess(body.index("session_active"), body.index("active-profile"))


class OwnerApproval(unittest.TestCase):
    """Whatever can order or send is asked by the launcher in a window, and only its button is a yes."""

    def asked(self, osascript, text="Boleh?", setup="GUI=0 PANEL=1"):
        return zsh(PRELUDE + function("owner_ok") + "log() { : }\nsay() { : }\n"
                   + f"osascript() {{ {osascript} }}\n{setup}\n"
                   + f"print y | owner_ok '{text}' 'Izinkan sesi Demo' && print YES || print NO").stdout.strip()

    def test_only_the_exact_button_is_a_yes(self):
        self.assertEqual(self.asked("print 'PRESSED Izinkan sesi Demo'"), "YES")
        for refused in ("return 1", "print TIMEOUT", "print", "return 0", "print 'PRESSED Batal'",
                        "print 'PRESSED Izinkan'", "print 'PRESSED Izinkan sesi Demo'; return 143"):
            self.assertEqual(self.asked(refused), "NO", refused)
        self.assertEqual(self.asked("print 'PRESSED Izinkan sesi Demo'", text=""), "NO")
        for setup in ("GUI=1 PANEL=0", "GUI=0 PANEL=0"):
            self.assertEqual(self.asked("return 1", setup=setup), "NO")

    def test_a_cancel_or_a_changed_plan_grants_nothing(self):
        stubs = ("running() { true }\ndemo_session_active() { false }\nsession_active() { false }\n"
                 "use_selected_account() { true }\nenroll_agent() { true }\nreason() { print x }\n"
                 "say() { : }\nlog() { : }\nfail() { print FAIL; exit 1 }\n"
                 "session_py() { print -u3 SAFE }\n"
                 f"PY={__import__('sys').executable}\nSUPPORT=/nonexistent\nCOUNT=$(mktemp)\n")
        def run(answer, second):
            return zsh("exec 3>&1\n" + PRELUDE + function("json_field") + function("cmd_demo_start") + stubs
                       + f"owner_ok() {{ print -u3 ASKED; return {answer} }}\n"
                       + "demo_py() { if [[ $1 == summary ]]; then print x >> $COUNT; "
                       + "(( $(wc -l < $COUNT) > 1 )) && print '{\"confirmation\": \"" + second
                       + "\"}' || print '{\"confirmation\": \"A\"}'; else print -u3 \"CALL $1\"; return 1; fi }\n"
                       + "apply_in_process() { true }\nload_config() { : }\ncmd_demo_start 60 anyhash").stdout
        self.assertEqual(run(1, "A").split(), ["ASKED"])
        self.assertEqual(run(0, "B").split(), ["ASKED"])
        self.assertIn("CALL start", run(0, "A"))

    def test_every_order_or_send_permission_is_asked_first(self):
        for name, act in (("cmd_demo_start", "demo_py start"), ("cmd_demo_authorize", "demo_py authorize"),
                          ("cmd_notify_start", "mobile_py authorize"), ("cmd_mobile_guide", "mobile_py authorize")):
            body = function(name)
            self.assertLess(body.index("owner_ok"), body.index(act), name)


class GuidedFlows(unittest.TestCase):
    """The owner's routine path: no terminal, no code copying, and a visible next step."""

    def run_session(self, profile, yes=True, current="default"):
        return zsh(PRELUDE + function("json_field") + function("use_selected_account")
                   + f"PY={__import__('sys').executable}\nVSIGNAL_BROKER_PROFILE={current}\n"
                   + f"guide_py() {{ print -r -- '{profile}' }}\n"
                   + "say() { print -r -- \"SAY $1\" }\nload_config() { print LOADED }\n"
                   + f"choose_ok() {{ print ASKED; return {0 if yes else 1} }}\n"
                   + "cmd_profile() { print -r -- \"SWITCH $1\" }\n"
                   + "use_selected_account && print OK || print STOP").stdout

    def test_the_terminal_follows_the_account_on_the_page(self):
        same = self.run_session('{"profile": "default", "enrolled": true, "account": "A"}')
        self.assertEqual(same.strip(), "OK")
        known = self.run_session('{"profile": "second", "enrolled": true, "account": "B"}')
        self.assertIn("SWITCH second", known)
        self.assertNotIn("ASKED", known)
        free = self.run_session('{"profile": "second", "enrolled": false, "account": "B"}')
        self.assertIn("ASKED", free)
        self.assertIn("STOP", self.run_session(
            '{"profile": "second", "enrolled": false, "account": "B"}', yes=False))
        none = self.run_session('{"profile": null, "enrolled": false, "account": "C"}')
        self.assertIn("SAY No broker terminal is connected", none)
        self.assertIn("STOP", none)

    def test_the_guide_revokes_on_a_failed_build_and_never_loops_for_ever(self):
        body = function("cmd_mobile_guide")
        build = body[body.index("BUILD)"):body.index("SESSION)")]
        self.assertIn("apply_in_process", build)  # a failed start cannot skip the revocation
        self.assertIn("cmd_mobile_revoke", build)
        self.assertIn("tries++ < 40", body)
        self.assertLess(body.index("mobile_py preflight"), body.index("mobile_py authorize"))

    def test_a_preflight_code_is_said_in_words(self):
        out = zsh(function("mobile_reason")
                  + """mobile_reason '["PAGE_SHOWS_ANOTHER_ACCOUNT", "EA_NOT_PREPARED", "X"]'""").stdout
        self.assertIn("does not belong to the selected account", out)
        self.assertIn("Notification EA for this version", out)
        self.assertIn("X", out)

    def test_the_default_release_returns_when_no_authorization_stands(self):
        start = function("cmd_start")
        self.assertLess(start.index("restore_default_runtime"), start.index("refuse_foreign"))
        for needed, expected in (("true", "stop agent stop web stop engine apply loaded"),
                                 ("false", "")):
            out = zsh(PRELUDE + function("restore_default_runtime")
                      + f"capability_py() {{ [[ $1 == needed ]] && print {needed} || print -n 'apply ' >&3 }}\n"
                      + "stop_one() { print -n \"stop $1 \" >&3 }\nload_config() { print -n loaded >&3 }\n"
                      + "log() { : }\nexec 3>&1\nrestore_default_runtime").stdout
            self.assertEqual(out.strip(), expected)  # never replaced under a running service

    def test_the_agent_is_never_started_inside_the_build_subshell(self):
        # Seen in rehearsal: a zsh subshell that started services waited and never returned.
        text = LAUNCHER.read_text()
        self.assertIn('"$SELF" apply-capability', function("apply_in_process"))
        for bad in ("( mobile_restart", "( apply_capability", "( start_agent"):
            self.assertNotIn(bad, text)

    def test_the_awake_helper_never_holds_a_command_open(self):
        # Seen in rehearsal: a subshell waited for `caffeinate`, so the command never returned.
        self.assertIn("start_new_session=True", function("keep_awake"))
        self.assertNotIn("caffeinate", function("start_agent"))

    def test_only_an_isolated_terminal_without_starea_may_be_opened(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "VSignal-MT5-new"
            (root / "wine-prefix").mkdir(parents=True)
            (root / "launch-readonly.command").touch(mode=0o700)
            (Path(tmp) / "MetaTrader").mkdir()
            run = lambda name: zsh(PRELUDE + function("terminal_launcher")  # noqa: E731
                                   + f"SUPPORT={tmp}/VSignal; CONFIG=/dev/null\n"
                                   + f"terminal_launcher {name} || print NONE").stdout.strip()
            self.assertTrue(run("new").endswith("VSignal-MT5-new/launch-readonly.command"))
            for name in ("../MetaTrader", "missing", "default"):
                self.assertEqual(run(name), "NONE")
            (root / "terminal").mkdir()
            (root / "terminal/StarEA.ex5").touch()
            self.assertEqual(run("new"), "NONE")

    def test_an_authorized_build_with_any_other_gate_never_starts(self):
        stubs = ("capability_py() { print -r -- '{\"capabilities\": [\"demo\"]}' }\n"
                 "mobile_py() { true }\nlog() { : }\nSCRUB=(); RUNTIME=/x; PY=/usr/bin/true\n")
        for extra in ("DEMO_SMOKE_SEND_REVIEW_ID=\'abc\'", "HOST_DEMO_UAT_REVIEW_ID=\'x\'"):
            out = zsh(PRELUDE + function("check_authorized_build") + stubs
                      + f"check_authorized_build $'DEMO_SEND_AUTHORIZED=True\\n{extra}'; print WENT").stdout
            self.assertIn("FAIL:", out)
            self.assertNotIn("WENT", out)


if __name__ == "__main__":
    unittest.main()
