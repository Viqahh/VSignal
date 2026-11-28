from __future__ import annotations

import importlib.util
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
