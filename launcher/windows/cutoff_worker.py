"""Independent Windows session cutoff; a restart revokes before renewing its lease."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from app.platform.host_fs import lock, open_private, unlock
from app.platform.windows_mobile import stop_all as stop_mobile, tick as mobile_tick
from app.platform.windows_session import cutoff_tick, stop_all


def _write(path: Path, value: str) -> None:
    fd = open_private(path, os.O_CREAT | os.O_WRONLY | os.O_TRUNC)
    try:
        os.write(fd, value.encode("ascii"))
        os.fsync(fd)
    finally:
        os.close(fd)


def request_stop(state: Path) -> None:
    fd = open_private(state / "cutoff.lock", os.O_RDONLY)
    try:
        pid = os.read(fd, 32).decode("ascii").strip()
    finally:
        os.close(fd)
    if not pid.isdecimal():
        raise RuntimeError("cutoff identity is missing")
    _write(state / "cutoff.stop", pid)


def run(state: Path) -> None:
    fd = open_private(state / "cutoff.lock", os.O_CREAT | os.O_RDWR)
    try:
        lock(fd, nonblocking=True)
        os.ftruncate(fd, 0)
        os.write(fd, f"{os.getpid()}\n".encode("ascii"))
        (state / "cutoff.stop").unlink(missing_ok=True)
        heartbeat = state / "cutoff.heartbeat"
        try:
            try:
                stop_mobile("CUTOFF_RESTART")
            finally:
                stop_all("CUTOFF_RESTART")
            while True:
                try:
                    if (state / "cutoff.stop").read_text().strip() == str(os.getpid()):
                        break
                except FileNotFoundError:
                    pass
                cutoff_tick()
                mobile_tick()
                _write(heartbeat, str(int(time.time())))
                time.sleep(1)
        finally:
            try:
                try:
                    stop_mobile("CUTOFF_STOPPED")
                finally:
                    stop_all("CUTOFF_STOPPED")
            finally:
                heartbeat.unlink(missing_ok=True)
                (state / "cutoff.stop").unlink(missing_ok=True)
                os.ftruncate(fd, 0)
                unlock(fd)
    finally:
        os.close(fd)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in {"run", "stop", "revoke"}:
        raise SystemExit("usage: cutoff_worker.py run|stop|revoke STATE")
    root = Path(sys.argv[2])
    if sys.argv[1] == "run":
        run(root)
    elif sys.argv[1] == "stop":
        request_stop(root)
    else:
        try:
            stop_mobile("RUNTIME_STOPPED")
        finally:
            stop_all("RUNTIME_STOPPED")
