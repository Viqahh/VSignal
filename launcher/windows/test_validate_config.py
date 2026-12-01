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


@pytest.mark.parametrize("name", validator.SECRET_ENV)
def test_secrets_are_refused_in_settings_json(tmp_path, name):
    document = settings(tmp_path)
    document["environment"][name] = "x" * 40
    with pytest.raises(validator.InvalidConfig, match="Configure -ProviderSecrets"):
        validator.validate(document)


def test_provider_choices_are_allow_listed(tmp_path):
    document = settings(tmp_path)
    document["environment"].update(
        AI_PROVIDER="OPENAI", BINANCE_BASE_URL="https://data-api.binance.vision"
    )
    assert validator.validate(document)["source"] == "VENDOR"
    for name, value in (("AI_PROVIDER", "ANTHROPIC"),
                        ("BINANCE_BASE_URL", "https://binance.example.com")):
        bad = settings(tmp_path)
        bad["environment"][name] = value
        with pytest.raises(validator.InvalidConfig):
            validator.validate(bad)


@pytest.mark.parametrize(("name", "value"), [
    ("VSIGNAL_HISTORY_SIGNING_KEY", "short"),
    ("GEMINI_API_KEY", " padded "),
    ("FMP_API_KEY", ""),
    ("DATABASE_URL", "mysql://u:p@db.example.com/history"),
    ("DATABASE_URL", "postgresql://u:p@db.example.com/history"),
    ("DATABASE_URL", "postgresql://db.example.com/history?sslmode=require"),
    ("DATABASE_URL", "postgresql://u:p@db.example.com/?sslmode=require"),
    ("UNLISTED_SECRET", "x" * 40),
])
def test_secret_shapes_are_refused(name, value):
    with pytest.raises(validator.InvalidConfig):
        validator.check_secret(name, value)


@pytest.mark.parametrize(("name", "value"), [
    ("VSIGNAL_HISTORY_SIGNING_KEY", "a" * 64),
    ("DATABASE_URL", "postgresql://history:pw@db.company.example/history?sslmode=require"),
    ("DATABASE_URL", "postgresql://history:pw@127.0.0.1:5432/history"),
    ("TWELVE_DATA_API_KEY", "abc123"),
])
def test_secret_shapes_are_accepted(name, value):
    validator.check_secret(name, value)


def test_secret_cli_reads_stdin_and_never_echoes(monkeypatch, capsys):
    import io

    secret = "postgresql://history:do-not-echo@db.company.example/history"
    monkeypatch.setattr("sys.argv", ["validate_config.py", "--check-secret", "DATABASE_URL"])
    monkeypatch.setattr("sys.stdin", io.StringIO(secret + "\r\n"))
    assert validator.main() == 2
    out = capsys.readouterr().out
    assert "REFUSED" in out and "do-not-echo" not in out
    monkeypatch.setattr("sys.argv", ["validate_config.py", "--secret-names"])
    assert validator.main() == 0
    assert capsys.readouterr().out.split() == list(validator.SECRET_ENV)


REMOTE = "postgresql://history:S3cretPw@db.company.example:5432/history"


@pytest.mark.parametrize("url", [
    REMOTE + "?sslmode=require&sslmode=require",  # duplicate
    REMOTE + "?sslmode=require&sslmode=disable",  # conflicting
    REMOTE + "?sslmode=disable",
    REMOTE + "?sslmode=prefer",
    REMOTE + "?sslmode=REQUIRE",
    REMOTE + "?sslmode=require&host=evil.example",
    REMOTE + "?sslmode=require&hostaddr=203.0.113.9",
    REMOTE + "?sslmode=require&port=6543",
    REMOTE + "?sslmode=require&dbname=other",
    REMOTE + "?sslmode=require&user=other",
    REMOTE + "?sslmode=require&options=-c%20statement_timeout%3D0",
    REMOTE + "?sslmode=require&sslrootcert=C:/evil.pem",
    REMOTE + "?sslmode=require&service=prod",
    REMOTE + "?Sslmode=require",
    REMOTE + "?sslmode",
    REMOTE + "?sslmode=require#frag",
    "postgresql://history:S3cretPw@db1.example,db2.example/history?sslmode=require",
    "postgresql://history:S3cretPw@%2Fvar%2Frun%2Fpostgresql/history?sslmode=require",
    "postgresql://history:S3cretPw@db.company.example/hist%2Fory?sslmode=require",
    "postgresql://history:S3cretPw@db.company.example:notaport/history?sslmode=require",
    "postgresql://history:S3cretPw@[::1/history",
    "postgresql://history:S3cretPw@127.0.0.1/history?sslmode=allow",
])
def test_database_url_is_parsed_strictly_and_never_echoed(url):
    with pytest.raises(validator.InvalidConfig) as caught:
        validator.check_secret("DATABASE_URL", url)
    assert "S3cretPw" not in str(caught.value)
    assert caught.value.__cause__ is None  # nothing chained into a traceback
    assert "S3cretPw" not in repr(caught.value.__context__ or "")


@pytest.mark.parametrize(("url", "target"), [
    (REMOTE + "?sslmode=verify-full&channel_binding=require", "db.company.example:5432/history"),
    (REMOTE + "?sslmode=require&connect_timeout=10&application_name=victory",
     "db.company.example:5432/history"),
    ("postgresql://history:pw@127.0.0.1/history", "127.0.0.1:5432/history"),
    ("postgresql://history:pw@[::1]:5433/history?sslmode=disable", "::1:5433/history"),
])
def test_database_target_is_reported_without_credentials(url, target):
    assert validator.database_target(url) == target


def test_powershell_secret_loading_fails_closed():
    script = Path(__file__).with_name("vsignal.ps1").read_text()

    def block(name):
        start = script.index(f"    '{name}' {{")
        end = script.find("\n    '", start + 1)
        return script[start:end if end != -1 else len(script)]

    clear = script[script.index("function Clear-ManagedSecrets"):]
    assert "Remove-Item -Path ('Env:' + $name)" in clear.split("\n}\n")[0]
    load = script[script.index("function Set-EngineSecrets"):].split("\n}\n")[0]
    assert load.index("Clear-ManagedSecrets") < load.index("Read-Secret")
    for name in ("RunAgent", "RunCutoff"):
        body = block(name)
        assert body.index("Clear-ManagedSecrets") < body.index("Get-Config")
        assert "Set-EngineSecrets" not in body
        assert "provider-$" not in body and "'provider-" not in body
    assert "Set-EngineSecrets $release" in block("RunEngine")
    migrate = block("MigrateHistory")
    assert migrate.index("Clear-ManagedSecrets") < migrate.index("provider-DATABASE_URL")
    assert "migrate_history.py') --database $Database" in migrate
    assert "finally { Clear-ManagedSecrets" in migrate
