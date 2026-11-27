"""The launcher's guide: which terminal serves the selected account, and what is wrong."""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.platform.identity import Store

RES = Path(__file__).resolve().parents[4] / "launcher/macos/VSignal.app/Contents/Resources"
BINDING = "ab" * 16
DEVICE = "vsignal-test-device-0123456789"


@pytest.fixture
def guide(deployment, monkeypatch, tmp_path: Path):
    for name in ("readonly_session", "guide"):
        spec = importlib.util.spec_from_file_location(name, RES / f"{name}.py")
        module = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, name, module)
        spec.loader.exec_module(module)
    mod = sys.modules["guide"]
    support, files = tmp_path / "support", tmp_path / "files"
    (support / "profiles").mkdir(parents=True)
    files.mkdir()
    for key, value in {"VSIGNAL_SUPPORT": support, "VSIGNAL_STATE_DIR": tmp_path,
                       "VSIGNAL_MT5_FILES": files, "VSIGNAL_MT5_DEMO_BINDING": BINDING,
                       "VSIGNAL_BROKER_PROFILE": "default"}.items():
        monkeypatch.setenv(key, str(value))
    now = datetime.now(UTC)
    store = Store(tmp_path / "platform.db")
    user = store.create_user("owner@example.test", "correct-horse-battery", now)
    mod.t = dict(store=store, user=user, tmp=tmp_path, support=support, files=files)
    return mod


def enrol(guide, account, folder: Path) -> None:
    now = datetime.now(UTC)
    store = guide.t["store"]
    issued = store.redeem_enrollment(store.create_enrollment(account, "mac", now), DEVICE, now)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "agent-auth.json").write_text(json.dumps(
        {"token": issued["agent_token"], "device": DEVICE}))


def test_the_page_decides_the_terminal_and_enrolment_goes_to_that_account(guide):
    store, user, tmp = guide.t["store"], guide.t["user"], guide.t["tmp"]
    assert guide.profile() == {"profile": "default", "enrolled": False, "account": ""}
    with pytest.raises(sys.modules["readonly_session"].Refused):
        guide.enrol_code()  # no one to issue it for
    enrol(guide, user, tmp)
    assert guide.profile()["profile"] == "default" and guide.profile()["enrolled"]
    second = store.add_broker_account(user, "Second", datetime.now(UTC))
    store.set_setting(user, "broker:active", second)
    assert guide.profile() == {"profile": None, "enrolled": False, "account": "Second",
                               "choices": []}
    (guide.t["support"] / "profiles/other.env").write_text("")
    assert guide.profile()["profile"] == "other" and not guide.profile()["enrolled"]
    # The code the guide issues belongs to the selected account and no other.
    issued = store.redeem_enrollment(guide.enrol_code(), DEVICE, datetime.now(UTC))
    folder = tmp / "profiles/other"
    folder.mkdir(parents=True)
    (folder / "agent-auth.json").write_text(json.dumps(
        {"token": issued["agent_token"], "device": DEVICE}))
    assert guide.account_of(folder) == second and guide.account_of(tmp) == user
    assert guide.profile() == {"profile": "other", "enrolled": True, "account": "Second"}
    store.set_setting(user, "broker:active", user)
    assert guide.profile()["profile"] == "default"


def test_each_ordinary_failure_is_named_with_what_to_do(guide, monkeypatch):
    enrol(guide, guide.t["user"], guide.t["tmp"])
    template = guide.t["support"] / "readonly-policy-template.json"
    path = guide.t["files"] / "VSignalDemoState.json"

    def book(age=0, tick=0, **over):
        now = datetime.now(UTC)
        path.write_text(json.dumps({
            "account_binding": BINDING, "server": "Monex-Demo",
            "symbol_spec": {"symbol": "XAUUSD.m"}, "positions_total": 0,
            "pending_orders_total": 0, "read_at_utc": (now - timedelta(seconds=age)).isoformat(),
            "tick_at_utc": (now - timedelta(seconds=tick)).isoformat(),
            "ea": {"order_code": False}, **over}))

    def said() -> str:
        return " ".join(guide.check()["lines"])

    assert "has not reported data" in said() and "not ready" in said()
    template.write_text(json.dumps({"server": "Monex-Demo", "symbol": "XAUUSD.m"}))
    template.chmod(0o600)
    book()
    assert guide.check() == {"lines": ["Ready to start read-only monitoring."],
                             "action": "Start read-only monitoring"}
    for change, text in (({"account_binding": "cd" * 16}, "not the registered account"),
                         ({"server": "Other"}, "not the registered account"), ({"age": 90}, "stopped"),
                         ({"tick": 90}, "is not moving"), ({"ea": None}, "outdated"),
                         ({"ea": {"order_code": True}}, "A legacy EA capable of sending orders"),
                         ({"positions_total": 1}, "position")):
        book(**change)
        assert text in said(), change
    book()
    past = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    template.write_text(json.dumps({"server": "Monex-Demo", "symbol": "XAUUSD.m",
                                    "template_valid_until_utc": past}))
    assert "expired" in said()
    app = guide.t["tmp"] / "runtime/launcher/macos/VSignal-bundle/Contents/Resources"
    app.mkdir(parents=True)
    (app / "guide.py").write_text("another version")
    monkeypatch.setenv("VSIGNAL_RUNTIME", str(guide.t["tmp"] / "runtime"))
    assert "differs from the installed runtime" in said()
