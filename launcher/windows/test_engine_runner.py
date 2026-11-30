from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import pytest
from app.platform.host_fs import lock, open_private, unlock

MODULE = Path(__file__).with_name("engine_runner.py")
spec = importlib.util.spec_from_file_location("windows_engine_runner", MODULE)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def test_stop_request_uses_current_lock_identity(tmp_path):
    lock_file = tmp_path / "engine.lock"
    lock_file.write_text("12345\n")
    lock_file.chmod(0o600)
    fd = open_private(lock_file, os.O_RDWR)
    try:
        lock(fd, nonblocking=True)
        runner.request_stop(tmp_path)
        assert (tmp_path / "engine.stop").read_text() == "12345"
        with pytest.raises(BlockingIOError):
            contender = open_private(lock_file, os.O_RDWR)
            try:
                lock(contender, nonblocking=True)
            finally:
                os.close(contender)
    finally:
        unlock(fd)
        os.close(fd)


def test_stop_refuses_missing_identity(tmp_path):
    lock_file = tmp_path / "engine.lock"
    lock_file.write_text("not-a-pid")
    lock_file.chmod(0o600)
    with pytest.raises(RuntimeError):
        runner.request_stop(tmp_path)
    assert not (tmp_path / "engine.stop").exists()
