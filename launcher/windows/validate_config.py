"""Validate one Windows installation's data source and host settings without sends."""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from app.cross_asset.mt5_reference import (
    Mt5ReferenceProvider,
    configured_reference_symbols,
)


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
}
JSON_ENV = {name for name in ALLOWED_ENV if name.endswith((
    "_SYMBOLS", "_PROOF",
))}


def _absolute(value: object, name: str) -> Path:
    if not isinstance(value, str) or not value or not Path(value).is_absolute():
        raise InvalidConfig(f"{name} must be an absolute path")
    return Path(value)


def validate(document: object, *, live_reference: bool = False) -> dict:
    if not isinstance(document, dict) or set(document) != {"environment", "agent"}:
        raise InvalidConfig("expected environment and agent objects")
    values = document["environment"]
    agent = document["agent"]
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
    for name in ("VSIGNAL_PLATFORM_DB", "VSIGNAL_PLATFORM_WORKSPACES"):
        _absolute(values.get(name), name)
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
    parser = argparse.ArgumentParser()
    parser.add_argument("settings", type=Path)
    parser.add_argument("--live-reference", action="store_true")
    parser.add_argument("--market", action="append")
    parser.add_argument("--timeframe", action="append")
    args = parser.parse_args()
    try:
        document = json.loads(args.settings.read_text())
        result = validate(document, live_reference=args.live_reference)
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
                        outcomes[f"{market}/{timeframe}"] = {"status": "PASS", "bars": len(bars)}
                    except (RuntimeError, ValueError) as exc:
                        outcomes[f"{market}/{timeframe}"] = {
                            "status": "UNAVAILABLE", "reason": str(exc),
                        }
            result["history"] = outcomes
    except (OSError, ValueError, RuntimeError) as exc:
        print(json.dumps({"result": "REFUSED", "reason": str(exc)}))
        return 2
    print(json.dumps({"result": "VALID", **result}))
    return 3 if any(value["status"] != "PASS" for value in result.get("history", {}).values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
