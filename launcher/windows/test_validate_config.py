from __future__ import annotations

import importlib.util
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

MODULE = Path(__file__).with_name("validate_config.py")
spec = importlib.util.spec_from_file_location("windows_config", MODULE)
validator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validator)


def settings(tmp_path):
    return {
        "environment": {
            "VSIGNAL_PLATFORM_ENABLED": "true",
            "VSIGNAL_PLATFORM_SYNTHETIC": "false",
            "VSIGNAL_PLATFORM_DB": str(tmp_path / "platform.db"),
            "VSIGNAL_PLATFORM_WORKSPACES": str(tmp_path / "workspaces"),
            "VSIGNAL_CROSS_ASSET_SOURCE": "VENDOR",
        },
        "agent": {
            "enabled": False,
            "state": str(tmp_path / "scheduler.json"),
            "mt5_files": str(tmp_path / "terminal/MQL5/Files"),
            "backend": "http://127.0.0.1:8018",
            "bounds": {"max_consecutive_mismatches": 3,
                       "max_missed_bars": 3, "max_provider_calls_per_day": 100},
        },
    }


def test_vendor_configuration_keeps_agent_and_source_off(tmp_path):
    assert validator.validate(settings(tmp_path)) == {
        "source": "VENDOR", "agent_enabled": False,
    }


def test_send_flags_and_non_loopback_http_are_refused(tmp_path):
    document = settings(tmp_path)
    document["environment"]["DEMO_SEND_AUTHORIZED"] = "true"
    with pytest.raises(validator.InvalidConfig):
        validator.validate(document)
    del document["environment"]["DEMO_SEND_AUTHORIZED"]
    document["agent"]["backend"] = "http://example.com"
    with pytest.raises(validator.InvalidConfig):
        validator.validate(document)


def test_agent_requires_its_own_terminal_marker_and_account_binding(tmp_path):
    document = settings(tmp_path)
    document["agent"]["enabled"] = True
    files = Path(document["agent"]["mt5_files"])
    files.mkdir(parents=True)
    with pytest.raises(validator.InvalidConfig, match="approved terminal"):
        validator.validate(document)
    (files / "VSignalHostOnly.marker").touch()
    with pytest.raises(validator.InvalidConfig, match="account binding"):
        validator.validate(document)


def test_reference_cache_must_be_configured_absolutely(tmp_path):
    document = settings(tmp_path)
    document["environment"]["VSIGNAL_CROSS_ASSET_SOURCE"] = "MT5_REFERENCE"
    with pytest.raises(validator.InvalidConfig, match="reference cache"):
        validator.validate(document)


def test_windows_sessions_require_bound_host_and_reviewed_template(tmp_path):
    document = settings(tmp_path)
    document["environment"]["VSIGNAL_WINDOWS_SESSIONS"] = "true"
    document["environment"]["VSIGNAL_WINDOWS_POLICY_TEMPLATE"] = str(tmp_path / "policy.json")
    document["environment"]["VSIGNAL_WINDOWS_NTP_SERVER"] = "time.windows.com"
    with pytest.raises(validator.InvalidConfig, match="bound agent"):
        validator.validate(document)
    document["agent"]["enabled"] = True
    files = Path(document["agent"]["mt5_files"])
    files.mkdir(parents=True)
    (files / "VSignalHostOnly.marker").touch()
    document["environment"].update({
        "VSIGNAL_MT5_DEMO_SERVER": "Demo-Server", "VSIGNAL_MT5_DEMO_SYMBOL": "XAUUSD",
        "VSIGNAL_MT5_DEMO_BINDING": "a" * 32, "VSIGNAL_MT5_DEMO_LOGIN": "123456",
    })
    with pytest.raises(validator.InvalidConfig, match="template"):
        validator.validate(document)
    template = json.loads(Path(__file__).with_name("broker-policy.example.json").read_text())
    template.update({
        "server": "Demo-Server", "symbol": "XAUUSD", "source_rights_id": "rights-reviewed-001",
        "utc_dst_proof_id": "clock-reviewed-001", "quote_policy_id": "quote-reviewed-001",
        "template_valid_until_utc": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
    })
    Path(document["environment"]["VSIGNAL_WINDOWS_POLICY_TEMPLATE"]).write_text(json.dumps(template))
    assert validator.validate(document)["agent_enabled"] is True


def test_cli_reports_unconfigured_reference_as_refused(tmp_path, monkeypatch, capsys):
    document = settings(tmp_path)
    document["environment"]["VSIGNAL_MT5_REFERENCE_CACHE"] = str(tmp_path / "cache.sqlite3")
    path = tmp_path / "settings.json"
    path.write_text(json.dumps(document))
    monkeypatch.setattr("sys.argv", ["validate_config.py", str(path), "--live-reference"])
    assert validator.main() == 2
    assert json.loads(capsys.readouterr().out)["result"] == "REFUSED"


@pytest.mark.parametrize(("count", "code", "status"), [(45, 3, "UNAVAILABLE"), (120, 0, "PASS")])
def test_cli_requires_minimum_history(tmp_path, monkeypatch, capsys, count, code, status):
    class Provider:
        def fetch_candles(self, *, instrument, timeframe, limit):
            return tuple(range(count))
    monkeypatch.setattr(validator, "Mt5ReferenceProvider", Provider)
    path = tmp_path / "settings.json"
    path.write_text(json.dumps(settings(tmp_path)))
    monkeypatch.setattr("sys.argv", ["validate_config.py", str(path),
                                     "--market", "EURUSD", "--timeframe", "M5"])
    assert validator.main() == code
    outcome = json.loads(capsys.readouterr().out)["history"]["EURUSD/M5"]
    assert outcome["status"] == status and outcome["bars"] == count
