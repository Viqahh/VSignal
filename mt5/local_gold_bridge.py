"""One-shot, read-only local snapshot relay. No terminal or provider calls.

The existing MT5-2A file has raw broker time only. This relay records local
UTC file-read provenance, not terminal capture UTC. The backend cannot verify
this snapshot or produce an alert without a separate trusted capture path.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import stat
import time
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
        raw_bytes = os.read(fd, 32769)
        if len(raw_bytes) > 32768:
            raise ValueError("oversized snapshot")
        raw = raw_bytes.decode("utf-8-sig")
        modified = datetime.fromtimestamp(info.st_mtime, UTC)
    finally:
        os.close(fd)
    after = after or datetime.now(UTC)
    # The chart series skips non-trading periods, so a capture straddling a broker
    # session gap is valid evidence. The backend decides whether the snapshot's own
    # raw session schedule accounts for the missing candles, and never verifies a gap.
    parsed = parse_snapshot(raw, require_adjacent=False)
    fields = dict(line.split("=", 1) for line in raw.splitlines()[1:])
    if path.name != f"VSignal_MT5_2A_XAUUSD_m_{fields['tick_time_msc_raw']}.txt":
        raise ValueError("snapshot filename does not match tick identity")
    sessions: dict[str, list[list[int]]] = {}
    for key, value in fields.items():
        if key.startswith("session."):
            start, end = (int(part) for part in value.split(","))
            sessions.setdefault(key.split(".")[1], []).append([start, end])
    candle = parsed["M15"]
    return {
        "source": "VSigMonexSnapshot",
        "account_mode": "DEMO",
        "server": "Monex-Demo",
        "symbol": "XAUUSD.m",
        "timeframe": "M15",
        "chart_price_basis": fields["chart_price_basis"],
        "nonce": secrets.token_hex(16),
        "tick_time_msc_raw": int(fields["tick_time_msc_raw"]),
        "snapshot_sha256": hashlib.sha256(raw_bytes).hexdigest(),
        "bridge_read_before_utc": before.isoformat(),
        "bridge_read_after_utc": after.isoformat(),
        "file_modified_utc": modified.isoformat(),
        "terminal_capture_utc": None,
        "tick_time_server": datetime.strptime(  # noqa: DTZ007 - raw broker time
            fields["tick_time_server"], "%Y.%m.%d %H:%M:%S"
        ).isoformat(),
        "closed_open_server": candle["closed"].isoformat(),
        "running_open_server": candle["running"].isoformat(),
        "sessions": sessions,
        **({"capture_challenge": fields["capture_challenge"]}
           if "capture_challenge" in fields else {}),
        "bid": fields["bid"],
        "ask": fields["ask"],
        **{key: str(candle["ohlc"][key]) for key in ("open", "high", "low", "close")},
    }


def observe(directory: Path, timeout_seconds: int = 120) -> dict:
    """Watch one new terminal-local file during a manual run; never infer tick UTC."""
    started_mono = time.monotonic_ns()
    started_utc = datetime.now(UTC)
    existing = {path.name for path in directory.glob("VSignal_MT5_2A_XAUUSD_m_*.txt")}
    deadline = started_mono + timeout_seconds * 1_000_000_000
    saw_new = False
    while time.monotonic_ns() < deadline:
        new = [path for path in directory.glob("VSignal_MT5_2A_XAUUSD_m_*.txt")
               if path.name not in existing]
        if len(new) > 1:
            raise ValueError("ambiguous new snapshots")
        if new:
            saw_new = True
            try:
                evidence = collect(new[0])
            except (OSError, UnicodeError, ValueError):
                time.sleep(0.1)  # The terminal may still be writing the new file.
                continue
            finished_utc = datetime.now(UTC)
            elapsed = time.monotonic_ns() - started_mono
            if finished_utc <= started_utc:
                raise ValueError("host clock moved backwards")
            return {
                **evidence,
                "host_observed_before_utc": started_utc.isoformat(),
                "host_observed_after_utc": finished_utc.isoformat(),
                "host_monotonic_elapsed_ns": elapsed,
            }
        time.sleep(0.1)
    if saw_new:
        # A file did appear and never parsed: that is a malformed snapshot.
        raise ValueError("new snapshot never became readable")
    # Nothing was written at all. The terminal, not the snapshot, is the problem.
    raise TimeoutError("no new snapshot observed")


CHALLENGE_FILE = "VSignal_MT5_2A_challenge.txt"


def write_challenge(directory: Path, challenge: str) -> Path:
    """Place one single-use nonce for the next manual script run.

    This is the only write this tool makes into the terminal-local folder, and
    it needs separate owner approval. It refuses to replace an existing
    challenge, so a stale one must be removed deliberately.
    """
    if len(challenge) != 32 or any(c not in "0123456789abcdef" for c in challenge):
        raise ValueError("invalid challenge")
    path = directory / CHALLENGE_FILE
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        os.write(fd, challenge.encode("ascii"))
        os.fsync(fd)
    finally:
        os.close(fd)
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, nargs="?")
    parser.add_argument("--watch", type=Path, help="watch terminal-local MQL5/Files for one new file")
    parser.add_argument("--post", action="store_true", help="submit witnessed evidence to loopback")
    parser.add_argument(
        "--challenge",
        action="store_true",
        help="owner-approved only: request a single-use nonce and write it into the"
             " terminal-local folder so the next run proves it ran afterwards",
    )
    parser.add_argument("--backend", default="http://127.0.0.1:8000/api/local/gold/evidence")
    args = parser.parse_args()
    if (args.snapshot is None) == (args.watch is None) or (args.post and args.watch is None):
        parser.error("choose one snapshot or --watch; only witnessed evidence may be posted")
    if args.challenge and not args.post:
        parser.error("a challenge is only meaningful for evidence this backend will receive")
    if args.backend != "http://127.0.0.1:8000/api/local/gold/evidence":
        parser.error("only the fixed loopback backend is supported")
    token = os.environ.get("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "")
    if args.post and len(token) < 32:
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

    if args.challenge:
        request = Request(
            args.backend.removesuffix("/evidence") + "/challenge",
            data=b"",
            method="POST",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        )
        try:
            with urlopen(request, timeout=5) as response:
                issued = json.loads(response.read(4096))
            written = write_challenge(args.watch, issued["challenge"])
        except Exception:  # noqa: BLE001 - no challenge means no witnessed run
            print(json.dumps({"result": "unavailable", "stage": "challenge"}))
            return 2
        print(json.dumps({"result": "challenge_written", "path": written.name}))

    try:
        payload = json.dumps(observe(args.watch) if args.watch else collect(args.snapshot)).encode()
    except Exception as cause:  # noqa: BLE001 - reject any malformed snapshot
        # No snapshot at all is a source outage; anything else is a bad snapshot.
        reason = "SOURCE_UNAVAILABLE" if isinstance(cause, TimeoutError) else "INVALID_SNAPSHOT"
        if args.post:
            try:
                post(args.backend.removesuffix("/evidence") + "/failure",
                     json.dumps({"reason": reason}).encode())
            except Exception:  # noqa: BLE001, S110 - failure report is best effort
                pass
        print(json.dumps({"result": "unavailable", "reason": reason}))
        return 2
    if not args.post:
        print(payload.decode())
        return 0
    try:
        status = post(args.backend, payload)
        print(json.dumps({"http_status": status, "result": "submitted"}))
        return 0
    except Exception:  # noqa: BLE001 - bridge failure must fail closed
        print(json.dumps({"result": "unavailable"}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
