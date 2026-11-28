from __future__ import annotations

import os

import pytest

from app.platform.host_fs import lock, open_private, owned, owned_directory, unlock


def test_owner_bound_file_and_directory(tmp_path):
    assert owned_directory(tmp_path)
    fd = open_private(tmp_path / "state.json", os.O_RDWR | os.O_CREAT | os.O_EXCL)
    try:
        assert owned(fd, os.fstat(fd))
    finally:
        os.close(fd)


def test_independent_handles_cannot_hold_same_lock(tmp_path):
    path = tmp_path / "worker.lock"
    first = open_private(path, os.O_RDWR | os.O_CREAT)
    second = open_private(path, os.O_RDWR)
    try:
        lock(first, nonblocking=True)
        with pytest.raises(BlockingIOError):
            lock(second, nonblocking=True)
        unlock(first)
        lock(second, nonblocking=True)
        unlock(second)
    finally:
        os.close(first)
        os.close(second)
