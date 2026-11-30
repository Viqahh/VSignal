"""A short independent Windows cutoff lease shared by engine, host and EA mirror."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path

from app.platform.host_fs import open_private

ENV = "VSIGNAL_WINDOWS_CUTOFF_HEARTBEAT"
LEASE_SECONDS = 5


def expires_at(now: datetime | None = None) -> int | None:
    path = os.environ.get(ENV)
    if not path:
        return None
    moment = (now or datetime.now(UTC)).timestamp()
    try:
        fd = open_private(Path(path), os.O_RDONLY)
        try:
            info = os.fstat(fd)
            raw = os.read(fd, 32).decode("ascii").strip()
        finally:
            os.close(fd)
        written = int(raw)
    except (OSError, UnicodeError, ValueError):
        return None
    if abs(info.st_mtime - written) > 2 or not 0 <= moment - written <= 2:
        return None
    return written + LEASE_SECONDS


def current(now: datetime | None = None) -> bool:
    return expires_at(now) is not None
