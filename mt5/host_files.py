"""Owner-bound file access for the stdlib-only scheduler and bridge.

On macOS/POSIX these are the accepted calls, so the scheduler stays importable
with the repository root alone (as its launchd plist and documentation run it).
Windows uses the engine's ACL- and reparse-aware implementation.
"""

from __future__ import annotations

import os

if os.name == "nt":
    from app.platform.host_fs import (
        lock,
        open_private,
        read_at,
        restrict,
        unlock,
        write_at,
    )
else:
    import fcntl

    def open_private(path, flags: int, mode: int = 0o600) -> int:
        return os.open(path, flags | os.O_NOFOLLOW, mode)

    def lock(fd: int, *, nonblocking: bool = False) -> None:
        fcntl.flock(fd, fcntl.LOCK_EX | (fcntl.LOCK_NB if nonblocking else 0))

    def unlock(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_UN)

    def restrict(fd: int) -> None:
        os.fchmod(fd, 0o600)

    read_at, write_at = os.pread, os.pwrite

__all__ = ["lock", "open_private", "read_at", "restrict", "unlock", "write_at"]
