from __future__ import annotations

import json
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from app.platform import windows_session
from app.platform.cutoff_lease import expires_at

from launcher.windows import authorized_build
from launcher.windows.review_broker import observe
from mt5.demo_terminal import session_permits


def test_cutoff_lease_expires_without_renewal(tmp_path, monkeypatch):
    heartbeat = tmp_path / "cutoff.heartbeat"
    moment = datetime.now(UTC).replace(microsecond=0)
    heartbeat.write_text(str(int(moment.timestamp())))
    monkeypatch.setenv("VSIGNAL_WINDOWS_CUTOFF_HEARTBEAT", str(heartbeat))
    assert expires_at(moment) == int(moment.timestamp()) + 5
    assert expires_at(moment + timedelta(seconds=3)) is None
    heartbeat.write_text("corrupt")
    assert expires_at(moment) is None


def test_host_permit_needs_current_independent_cutoff(tmp_path, monkeypatch):
    heartbeat = tmp_path / "cutoff.heartbeat"
    moment = datetime.now(UTC).replace(microsecond=0)
    heartbeat.write_text(str(int(moment.timestamp())))
    monkeypatch.setenv("VSIGNAL_WINDOWS_CUTOFF_HEARTBEAT", str(heartbeat))
    grant = SimpleNamespace(session_id="session-1", account_binding="a" * 32,
                            symbol="XAUUSD", max_lot=1,
                            valid_from_utc=moment - timedelta(minutes=1),
                            valid_until_utc=moment + timedelta(minutes=1),
                            entries_paused=False)
    command = {"session_id": "session-1", "request": {"symbol": "XAUUSD", "volume": "0.01"}}
    assert session_permits(grant, command, "a" * 32, moment)
    assert not session_permits(grant, command, "a" * 32, moment + timedelta(seconds=3))


def test_host_worker_lifecycle_preserves_notifier_and_checks_release(tmp_path, monkeypatch):
    files = tmp_path / "terminal" / "MQL5" / "Files"
    experts = files.parent / "Experts"
    files.mkdir(parents=True)
    experts.mkdir()
    (files / "VSignalHostOnly.marker").touch()
    binding = "a" * 32
    monkeypatch.setenv("VSIGNAL_WINDOWS_HOST_FILES", str(files))
    monkeypatch.setenv("VSIGNAL_MT5_DEMO_BINDING", binding)
    monkeypatch.setenv("VSIGNAL_MT5_DEMO_LOGIN", "123456")
    monkeypatch.setenv("VSIGNAL_MT5_DEMO_SERVER", "Demo-Server")
    monkeypatch.setenv("VSIGNAL_MT5_DEMO_SYMBOL", "XAUUSD")
    (files / "VSignalConfig.txt").write_text(
        f"schema=1\naccount_binding={binding}\naccount_login=123456\nserver=Demo-Server\nsymbol=XAUUSD\n"
    )
    (files / "VSignalWorkers.txt").write_text(f"account_binding={binding}\nnotifier=1\n")
    source = Path(windows_session.__file__).resolve().parents[4] / "mt5" / "VSignalTrader.ex5"
    shutil.copyfile(source, experts / source.name)
    notifier = source.with_name("VSignalNotifier.ex5")
    shutil.copyfile(notifier, experts / notifier.name)
    windows_session._workers(True)
    assert "trader=1" in (files / "VSignalWorkers.txt").read_text()
    assert "notifier=1" in (files / "VSignalWorkers.txt").read_text()
    windows_session._workers(False)
    assert "trader=0" in (files / "VSignalWorkers.txt").read_text()
    (experts / notifier.name).write_bytes(b"wrong notifier")
    with pytest.raises(windows_session.Refused, match="VSignalNotifier"):
        windows_session._workers(False, notifier=True)
    (experts / source.name).write_bytes(b"wrong release")
    with pytest.raises(windows_session.Refused, match="verified release"):
        windows_session._workers(True)


def test_installer_revokes_before_stop_and_disables_logon_restart():
    script = (Path(__file__).with_name("vsignal.ps1")).read_text()
    gates = script.split("function Assert-Gates", 1)[1].split("function Get-Runtime", 1)[0]
    assert "if ($Release -eq (Join-Path $State 'authorized-demo')) { Get-Release } else { $Release }" in gates
    stop = script.split("function Stop-Workers", 1)[1].split("switch ($Action)", 1)[0]
    assert stop.index("Revoke-WindowsSessions $Release") < stop.index("Disable-ScheduledTask")
    assert stop.index("Assert-TasksStopped") < stop.rindex("Disable-ScheduledTask")
    start = script.split("    'Start' {", 1)[1].split("    'Stop' {", 1)[0]
    assert start.index("Revoke-WindowsSessions $release") < start.index("Start-ScheduledTask -TaskName $CutoffTask")
    assert start.index("Remove-Item -LiteralPath (Join-Path $State 'cutoff.heartbeat')") < start.index("Start-ScheduledTask -TaskName $CutoffTask")
    assert start.index("Get-Runtime $release") < start.index("Start-ScheduledTask -TaskName $CutoffTask")
    manual_stop = script.split("    'Stop' {", 1)[1].split("    'Status' {", 1)[0]
    assert manual_stop.index("Stop-Workers $release") < manual_stop.index("Clear-AuthorizedDemo $release")
    for action in ("Recover", "Backup", "Rollback"):
        block = script.split(f"    '{action}' {{", 1)[1].split("    '", 1)[0]
        assert block.index("Assert-TasksStopped") < block.index("Revoke-WindowsSessions $release")
    rollback = script.split("    'Rollback' {", 1)[1].split("    'RunEngine' {", 1)[0]
    assert rollback.index("Revoke-WindowsSessions $release") < rollback.index("Expand-Archive")
    assert rollback.index("Get-FileHash") < rollback.index("Move-Item -LiteralPath $State")
    assert rollback.index("Set-PrivateAcl $State -Recursive") < rollback.index("Save-Pointer $Current")


def test_broker_template_requires_current_review_and_exact_identity(tmp_path, monkeypatch):
    template = json.loads(Path(__file__).with_name("broker-policy.example.json").read_text())
    template.update({"server": "Demo-Server", "symbol": "XAUUSD",
                     "source_rights_id": "rights-reviewed-001",
                     "utc_dst_proof_id": "clock-reviewed-001",
                     "quote_policy_id": "quote-reviewed-001"})
    path = tmp_path / "policy.json"
    monkeypatch.setenv("VSIGNAL_WINDOWS_POLICY_TEMPLATE", str(path))
    monkeypatch.setattr(windows_session, "_clock_drift", lambda maximum: None)
    book = SimpleNamespace(server="Demo-Server", symbol_spec=SimpleNamespace(symbol="XAUUSD"),
                           broker_utc_offset_seconds=0)
    path.write_text(json.dumps(template))
    with pytest.raises(windows_session.Refused, match="expired"):
        windows_session._template(book)
    template["template_valid_until_utc"] = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    path.write_text(json.dumps(template))
    approved = windows_session._template(book)
    assert "template_valid_until_utc" not in approved
    now = datetime.now(UTC).replace(microsecond=0)
    policies = windows_session._monitoring_policies(
        approved, "20261129T000000Z-abcdef12", now, now + timedelta(minutes=30), ("M15",)
    )
    assert policies["M15"].server == "Demo-Server"
    book.server = "Other-Demo"
    with pytest.raises(windows_session.Refused, match="mismatched"):
        windows_session._template(book)


def test_broker_review_only_reports_exported_facts(tmp_path):
    (tmp_path / "VSignalReference_EURUSD_M15.json").write_text(json.dumps({
        "schema": 1, "instrument": "EURUSD", "timeframe": "M15",
        "login": "123456", "server": "Demo-Server", "symbol": "EURUSD.a",
        "read_utc_epoch": 1000, "broker_epoch": 4600,
        "description": "Euro / US Dollar", "currency_base": "EUR", "currency_profit": "USD",
        "sessions": "1:0-86400;", "quote_sessions": "1:0-86400;",
        "bars": [{"time": 100}, {"time": 200}],
    }))
    result = observe(tmp_path, "EURUSD", "M15")
    assert result["approved"] is False
    assert result["observed_utc_offset_seconds"] == 3600
    assert result["product"]["currency_base"] == "EUR"


def test_reviewed_demo_build_is_exact_and_reverts(tmp_path, monkeypatch):
    base, state = tmp_path / ("a" * 40), tmp_path / "state"
    state.mkdir()
    for name, constant in authorized_build.FLIPS["demo"].items():
        path = base / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{constant} = False\n")
    extra = base / "services/engine/app/unchanged.py"
    extra.write_text("VALUE = 1\n")
    monkeypatch.setattr(authorized_build, "_policy", lambda review: ("a" * 32, object()))
    runtime = authorized_build.prepare(base, state, "owner-review-001")
    assert runtime == state / "authorized-demo"
    assert authorized_build.verify(base, state) == runtime
    (runtime / "services/engine/app/unchanged.py").write_text("VALUE = 2\n")
    with pytest.raises(ValueError, match="changed"):
        authorized_build.verify(base, state)
    authorized_build.clear(state)
    assert not runtime.exists() and not (state / "authorized-demo.json").exists()


def test_notification_build_is_separate_and_combines_only_reviewed_gates(tmp_path, monkeypatch):
    base, state = tmp_path / ("a" * 40), tmp_path / "state"
    state.mkdir()
    constants = {}
    for capability in authorized_build.FLIPS.values():
        for name, constant in capability.items():
            constants.setdefault(name, []).append(constant)
    for name, values in constants.items():
        path = base / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(f"{value} = False\n" for value in values))
    monkeypatch.setattr(authorized_build, "_policy", lambda review: ("a" * 32, object()))
    monkeypatch.setattr(authorized_build, "_mobile_policy", lambda review: "a" * 32)
    runtime = authorized_build.prepare(base, state, "mobile-review-001", "mobile")
    assert "MOBILE_SEND_AUTHORIZED = True" in (
        runtime / "services/engine/app/platform/alerts.py").read_text()
    assert "DEMO_SEND_AUTHORIZED = False" in (
        runtime / "services/engine/app/platform/demo_bridge.py").read_text()
    with pytest.raises(ValueError, match="already prepared"):
        authorized_build.prepare(base, state, "mobile-review-002", "mobile")
    runtime = authorized_build.prepare(base, state, "demo-review-001", "demo")
    host = (runtime / "mt5/demo_terminal.py").read_text()
    assert "HOST_MOBILE_SEND_AUTHORIZED = True" in host
    assert "HOST_DEMO_COMMAND_AUTHORIZED = True" in host
    assert authorized_build.verify(base, state) == runtime
    (runtime / "mt5/demo_terminal.py").write_text(host.replace(
        "HOST_MOBILE_SEND_AUTHORIZED = True", "HOST_MOBILE_SEND_AUTHORIZED = False"))
    with pytest.raises(ValueError, match="changed"):
        authorized_build.verify(base, state)
