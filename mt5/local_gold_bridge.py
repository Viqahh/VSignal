"""One-shot, read-only local snapshot relay. No terminal or provider calls.

The existing MT5-2A file has raw broker time only. This relay records local
UTC file-read provenance, not terminal capture UTC. The backend cannot verify
this snapshot or produce an alert without a separate trusted capture path.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import stat
from datetime import UTC, datetime
from pathlib import Path
from urllib.request import Request, urlopen

from mt5.offline_compare import parse_snapshot


def collect(path: Path, *, before: datetime | None = None, after: datetime | None = None) -> dict:
    before = before or datetime.now(UTC)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > 32768:
            raise ValueError("unsafe snapshot")
        raw = os.read(fd, 32769).decode("utf-8-sig")
        if len(raw.encode()) > 32768:
            raise ValueError("oversized snapshot")
        modified = datetime.fromtimestamp(info.st_mtime, UTC)
    finally:
        os.close(fd)
    after = after or datetime.now(UTC)
    parsed = parse_snapshot(raw)
    fields = dict(line.split("=", 1) for line in raw.splitlines()[1:])
    candle = parsed["M15"]
    return {
        "source": "VSigMonexSnapshot",
        "account_mode": "DEMO",
        "server": "Monex-Demo",
        "symbol": "XAUUSD.m",
        "timeframe": "M15",
        "nonce": secrets.token_hex(16),
        "bridge_read_before_utc": before.isoformat(),
        "bridge_read_after_utc": after.isoformat(),
        "file_modified_utc": modified.isoformat(),
        "terminal_capture_utc": None,
        "tick_time_server": datetime.strptime(
            fields["tick_time_server"], "%Y.%m.%d %H:%M:%S"
        ).isoformat(),
        "closed_open_server": candle["closed"].isoformat(),
        "running_open_server": candle["running"].isoformat(),
        "bid": fields["bid"],
        "ask": fields["ask"],
        **{key: str(candle["ohlc"][key]) for key in ("open", "high", "low", "close")},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--backend", default="http://127.0.0.1:8000/api/local/gold/evidence")
    args = parser.parse_args()
    if args.backend != "http://127.0.0.1:8000/api/local/gold/evidence":
        parser.error("only the fixed loopback backend is supported")
    token = os.environ.get("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "")
    if len(token) < 32:
        parser.error("bridge token missing")

    def post(url: str, payload: bytes) -> int:
        request = Request(
            url,
            data=payload,
            method="POST",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        )
        with urlopen(request, timeout=5) as response:
            return response.status

    try:
        payload = json.dumps(collect(args.snapshot)).encode()
    except Exception:
        try:
            post(
                args.backend.removesuffix("/evidence") + "/failure",
                b'{"reason":"INVALID_SNAPSHOT"}',
            )
        except Exception:
            pass
        print(json.dumps({"result": "unavailable"}))
        return 2
    try:
        status = post(args.backend, payload)
        print(json.dumps({"http_status": status, "result": "submitted"}))
        return 0
    except Exception:
        print(json.dumps({"result": "unavailable"}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
