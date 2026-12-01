"""Run the loopback engine with an owner-bound, graceful stop request."""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

import uvicorn
from app.platform.host_fs import lock, open_private, unlock


def _write(path: Path, value: str) -> None:
    fd = open_private(path, os.O_CREAT | os.O_WRONLY | os.O_TRUNC)
    try:
        os.write(fd, value.encode("ascii"))
    finally:
        os.close(fd)


def request_stop(state: Path) -> None:
    fd = open_private(state / "engine.lock", os.O_RDONLY)
    try:
        pid = os.read(fd, 32).decode("ascii").strip()
    finally:
        os.close(fd)
    if not pid.isdecimal():
        raise RuntimeError("engine identity is missing")
    _write(state / "engine.stop", pid)


async def serve(state: Path) -> None:
    fd = open_private(state / "engine.lock", os.O_CREAT | os.O_RDWR)
    try:
        lock(fd, nonblocking=True)
        os.ftruncate(fd, 0)
        os.write(fd, f"{os.getpid()}\n".encode("ascii"))
        (state / "engine.stop").unlink(missing_ok=True)
        server = uvicorn.Server(uvicorn.Config("app.main:app", host="127.0.0.1", port=8018))

        async def watch() -> None:
            while not server.should_exit:
                await asyncio.sleep(0.5)
                try:
                    request = (state / "engine.stop").read_text().strip()
                except FileNotFoundError:
                    continue
                if request == str(os.getpid()):
                    server.should_exit = True

        watcher = asyncio.create_task(watch())
        try:
            await server.serve()
        finally:
            watcher.cancel()
            await asyncio.gather(watcher, return_exceptions=True)
            (state / "engine.stop").unlink(missing_ok=True)
            os.ftruncate(fd, 0)
            unlock(fd)
    finally:
        os.close(fd)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in {"run", "stop"}:
        raise SystemExit("usage: engine_runner.py run|stop STATE")
    root = Path(sys.argv[2])
    if sys.argv[1] == "stop":
        request_stop(root)
    else:
        import process_guard

        process_guard.isolate()  # before app.main (and its settings) is imported
        asyncio.run(serve(root))
