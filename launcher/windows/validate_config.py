"""Validate one Windows installation's data source and host settings without sends."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from app.cross_asset.errors import CrossAssetError
from app.cross_asset.mt5_reference import (
    Mt5ReferenceProvider,
    configured_reference_symbols,
)
from app.local_gold import ApprovedPolicy


class InvalidConfig(ValueError):
    pass


ALLOWED_ENV = {
    "VSIGNAL_CROSS_ASSET_SOURCE", "VSIGNAL_PLATFORM_ENABLED",
    "VSIGNAL_PLATFORM_SYNTHETIC", "VSIGNAL_PLATFORM_DB",
    "VSIGNAL_PLATFORM_WORKSPACES", "VSIGNAL_ENGINE_BASE_URL",
    "VSIGNAL_MT5_REFERENCE_TERMINAL", "VSIGNAL_MT5_REFERENCE_FILES",
    "VSIGNAL_MT5_REFERENCE_CACHE",
    "VSIGNAL_MT5_REFERENCE_SERVER", "VSIGNAL_MT5_REFERENCE_LOGIN",
    "VSIGNAL_MT5_REFERENCE_SYMBOLS", "VSIGNAL_MT5_REFERENCE_PRODUCT_PROOF",
    "VSIGNAL_MT5_REFERENCE_CLOCK_PROOF", "VSIGNAL_MT5_REFERENCE_SESSION_PROOF",
    "VSIGNAL_MT5_DEMO_SERVER", "VSIGNAL_MT5_DEMO_SYMBOL",
    "VSIGNAL_MT5_DEMO_BINDING", "VSIGNAL_MT5_DEMO_LOGIN",
    "VSIGNAL_WINDOWS_SESSIONS", "VSIGNAL_WINDOWS_POLICY_TEMPLATE",
    "VSIGNAL_WINDOWS_NTP_SERVER", "AI_PROVIDER", "BINANCE_BASE_URL",
}
#: Engine secrets. Never in settings.json: `Configure -ProviderSecrets` stores each
#: one with DPAPI and `RunEngine` exports it to the engine process only.
SECRET_ENV = (
    "TWELVE_DATA_API_KEY", "FMP_API_KEY", "ALPHA_VANTAGE_API_KEY", "MASSIVE_API_KEY",
    "CTRADER_CLIENT_ID", "CTRADER_CLIENT_SECRET", "CTRADER_ACCESS_TOKEN",
    "CTRADER_REFRESH_TOKEN", "GEMINI_API_KEY", "OPENAI_API_KEY",
    "VSIGNAL_HISTORY_SIGNING_KEY", "DATABASE_URL",
)
AI_PROVIDERS = ("GEMINI", "OPENAI")
BINANCE_BASE_URLS = ("https://api.binance.com", "https://data-api.binance.vision")
JSON_ENV = {name for name in ALLOWED_ENV if name.endswith((
    "_SYMBOLS", "_PROOF",
))}


def _absolute(value: object, name: str) -> Path:
    if not isinstance(value, str) or not value or not Path(value).is_absolute():
        raise InvalidConfig(f"{name} must be an absolute path")
    return Path(value)


def check_secret(name: str, value: str) -> None:
    """Shape checks only; the value is never echoed."""
    if name not in SECRET_ENV:
        raise InvalidConfig("unknown secret")
    if not value or value != value.strip() or len(value) > 2048 or any(c.isspace() for c in value):
        raise InvalidConfig(f"{name} must be one non-blank token without whitespace")
    if name == "VSIGNAL_HISTORY_SIGNING_KEY" and len(value.encode()) < 32:
        raise InvalidConfig(f"{name} must be at least 32 bytes")
    if name == "DATABASE_URL":
        database_target(value)


#: libpq query parameters that cannot redirect the connection or weaken TLS.
_DB_PARAMS = {"sslmode", "channel_binding", "connect_timeout", "application_name"}
_REMOTE_SSLMODES = {"require", "verify-full"}
_LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def database_target(value: str) -> str:
    """Validate a History DATABASE_URL strictly; return `host:port/database`.

    Errors are fixed messages: no part of the value (credentials included) is
    ever echoed or chained.
    """
    problem = "DATABASE_URL is not a valid PostgreSQL URL"
    try:
        url = urlsplit(value)
        params = parse_qsl(url.query, keep_blank_values=True, strict_parsing=bool(url.query))
        host, port, database = url.hostname, url.port or 5432, url.path.removeprefix("/")
        username, password = url.username, url.password
    except Exception:  # noqa: BLE001 - any parse failure is one refusal
        raise InvalidConfig(problem) from None
    keys = [key for key, _ in params]
    query = dict(params)
    if (url.scheme not in ("postgresql", "postgres") or not host or "," in url.netloc
            or not (host == "::1" or re.fullmatch(r"[a-z0-9.-]{1,253}", host))
            or not re.fullmatch(r"[A-Za-z0-9_.-]{1,63}", database)
            or not username or not password
            or url.fragment or len(keys) != len(set(keys))):
        raise InvalidConfig(problem)
    if set(keys) - _DB_PARAMS:
        raise InvalidConfig("DATABASE_URL has a parameter that is not allowed")
    if query.get("sslmode", "require") not in _REMOTE_SSLMODES | {"disable", "prefer"}:
        raise InvalidConfig("DATABASE_URL has an unsupported sslmode")
    if host not in _LOOPBACK and query.get("sslmode") not in _REMOTE_SSLMODES:
        raise InvalidConfig("DATABASE_URL needs sslmode=require or verify-full for a remote host")
    return f"{host}:{port}/{database}"


def validate(document: object, *, live_reference: bool = False) -> dict:
    if not isinstance(document, dict) or set(document) != {"environment", "agent"}:
        raise InvalidConfig("expected environment and agent objects")
    values = document["environment"]
    agent = document["agent"]
    if isinstance(values, dict) and set(values) & set(SECRET_ENV):
        raise InvalidConfig("secrets are refused in settings.json; use Configure -ProviderSecrets")
    if (not isinstance(values, dict) or not isinstance(agent, dict)
        or set(values) - ALLOWED_ENV
        or any(not isinstance(key, str) or not isinstance(value, (str, dict, list))
               for key, value in values.items())):
        raise InvalidConfig("unknown or invalid environment setting")
    if any(not isinstance(values.get(name), (dict, list)) for name in JSON_ENV if name in values):
        raise InvalidConfig("broker evidence must be JSON objects or arrays")
    if values.get("VSIGNAL_PLATFORM_SYNTHETIC", "false") != "false":
        raise InvalidConfig("company runtime must not be synthetic")
    if values.get("VSIGNAL_PLATFORM_ENABLED") not in ("true", "false"):
        raise InvalidConfig("platform enabled must be explicit")
    if values.get("VSIGNAL_WINDOWS_SESSIONS", "false") not in ("true", "false"):
        raise InvalidConfig("Windows sessions must be explicit")
    for name in ("VSIGNAL_PLATFORM_DB", "VSIGNAL_PLATFORM_WORKSPACES"):
        _absolute(values.get(name), name)
    if values.get("AI_PROVIDER", "GEMINI") not in AI_PROVIDERS:
        raise InvalidConfig("AI_PROVIDER must be GEMINI or OPENAI")
    if values.get("BINANCE_BASE_URL", BINANCE_BASE_URLS[0]) not in BINANCE_BASE_URLS:
        raise InvalidConfig("BINANCE_BASE_URL must be an official Binance market-data host")
    source = values.get("VSIGNAL_CROSS_ASSET_SOURCE", "VENDOR")
    if source not in ("VENDOR", "MT5_REFERENCE"):
        raise InvalidConfig("unknown cross-asset source")
    if set(agent) != {"enabled", "state", "mt5_files", "backend", "bounds"}:
        raise InvalidConfig("agent settings are incomplete")
    if type(agent["enabled"]) is not bool:
        raise InvalidConfig("agent enabled must be a boolean")
    _absolute(agent["state"], "agent state")
    agent_files = _absolute(agent["mt5_files"], "agent MT5 files")
    if agent["enabled"] and (not agent_files.is_dir()
                              or not (agent_files / "VSignalHostOnly.marker").is_file()
                              or agent_files == Path(values.get("VSIGNAL_MT5_REFERENCE_FILES", ""))):
        raise InvalidConfig("agent requires its own approved terminal, separate from reference data")
    if agent["enabled"] and (
        not re.fullmatch(r"[A-Za-z0-9._#-]{1,64}", values.get("VSIGNAL_MT5_DEMO_SERVER", ""))
        or not re.fullmatch(r"[A-Za-z0-9._#-]{1,32}", values.get("VSIGNAL_MT5_DEMO_SYMBOL", ""))
        or not re.fullmatch(r"[0-9a-f]{32}", values.get("VSIGNAL_MT5_DEMO_BINDING", ""))
        or not re.fullmatch(r"[0-9]{4,16}", values.get("VSIGNAL_MT5_DEMO_LOGIN", ""))
    ):
        raise InvalidConfig("agent account binding is incomplete")
    if values.get("VSIGNAL_WINDOWS_SESSIONS") == "true":
        if not agent["enabled"] or values.get("VSIGNAL_PLATFORM_ENABLED") != "true":
            raise InvalidConfig("Windows sessions require the enabled platform and bound agent")
        template_path = _absolute(values.get("VSIGNAL_WINDOWS_POLICY_TEMPLATE"), "Windows broker policy template")
        try:
            template = json.loads(template_path.read_text())
            valid_until = datetime.fromisoformat(template.pop("template_valid_until_utc"))
            now = datetime.now(UTC)
            if valid_until.utcoffset() != timedelta(0) or valid_until <= now:
                raise ValueError("broker template expired")
            ApprovedPolicy.model_validate({**template, "approval_id": "windows-config-check",
                "host_clock_proof_id": "windows-config-check", "timeframe": "M15",
                "valid_from_utc": now, "valid_until_utc": now + timedelta(minutes=1)})
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise InvalidConfig("Windows broker policy template is missing, expired or invalid") from exc
        if (not template.get("source_rights_id") or not template.get("utc_dst_proof_id")
            or not template.get("quote_policy_id") or template.get("max_spread") is None):
            raise InvalidConfig("Windows broker policy evidence is missing")
        if not re.fullmatch(r"[A-Za-z0-9.-]{1,100}", values.get("VSIGNAL_WINDOWS_NTP_SERVER", "")):
            raise InvalidConfig("Windows NTP source is missing or unsafe")
    url = urlsplit(agent["backend"] if isinstance(agent["backend"], str) else "")
    if (url.scheme != "https" and not (
        url.scheme == "http" and url.hostname in ("127.0.0.1", "localhost", "::1")
    )) or not url.hostname or url.username or url.password:
        raise InvalidConfig("agent backend must use HTTPS or loopback")
    bounds = agent["bounds"]
    if (not isinstance(bounds, dict) or set(bounds) != {
        "max_consecutive_mismatches", "max_missed_bars", "max_provider_calls_per_day"
    } or any(type(value) is not int or value <= 0 for value in bounds.values())):
        raise InvalidConfig("agent bounds must be positive integers")
    if source == "MT5_REFERENCE" or live_reference:
        _absolute(values.get("VSIGNAL_MT5_REFERENCE_CACHE"), "reference cache")
        old = {name: os.environ.get(name) for name in values}
        try:
            for name, value in values.items():
                os.environ[name] = json.dumps(value) if name in JSON_ENV else value
            configured_reference_symbols()
        finally:
            for name, value in old.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value
    return {"source": source, "agent_enabled": agent["enabled"]}


def main() -> int:
    if sys.argv[1:] == ["--secret-names"]:
        print("\n".join(SECRET_ENV))
        return 0
    if len(sys.argv) == 3 and sys.argv[1] == "--check-secret":
        try:  # the value arrives on stdin, never as an argument
            check_secret(sys.argv[2], sys.stdin.read().rstrip("\r\n"))
        except InvalidConfig as exc:
            print(json.dumps({"result": "REFUSED", "reason": str(exc)}))
            return 2
        print(json.dumps({"result": "VALID"}))
        return 0
    parser = argparse.ArgumentParser()
    parser.add_argument("settings", type=Path)
    parser.add_argument("--live-reference", action="store_true")
    parser.add_argument("--market", action="append")
    parser.add_argument("--timeframe", action="append")
    parser.add_argument("--min-bars", type=int, default=120)
    args = parser.parse_args()
    try:
        document = json.loads(args.settings.read_text())
        result = validate(document, live_reference=args.live_reference)
        if not 1 <= args.min_bars <= 120:
            raise InvalidConfig("minimum bars must be between 1 and 120")
        if bool(args.market) != bool(args.timeframe):
            raise InvalidConfig("market and timeframe must be requested together")
        if args.market:
            values = document["environment"]
            for name, value in values.items():
                os.environ[name] = json.dumps(value) if name in JSON_ENV else value
            provider = Mt5ReferenceProvider()
            outcomes = {}
            for market in args.market:
                for timeframe in args.timeframe:
                    try:
                        bars = provider.fetch_candles(
                            instrument=market, timeframe=timeframe, limit=120,
                        )
                        outcomes[f"{market}/{timeframe}"] = (
                            {"status": "PASS", "bars": len(bars)}
                            if len(bars) >= args.min_bars else
                            {"status": "UNAVAILABLE", "bars": len(bars),
                             "reason": f"insufficient history: {len(bars)} of "
                                       f"{args.min_bars} required bars"}
                        )
                    except (CrossAssetError, RuntimeError, ValueError) as exc:
                        outcomes[f"{market}/{timeframe}"] = {
                            "status": "UNAVAILABLE", "reason": str(exc),
                        }
            result["history"] = outcomes
    except (CrossAssetError, OSError, ValueError, RuntimeError) as exc:
        print(json.dumps({"result": "REFUSED", "reason": str(exc)}))
        return 2
    print(json.dumps({"result": "VALID", **result}))
    return 3 if any(value["status"] != "PASS" for value in result.get("history", {}).values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
