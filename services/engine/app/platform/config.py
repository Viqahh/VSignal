"""Where the platform keeps its state, and whether it is switched on at all."""

from __future__ import annotations

import os
from pathlib import Path

ENABLED_ENV = "VSIGNAL_PLATFORM_ENABLED"
DB_ENV = "VSIGNAL_PLATFORM_DB"
WORKSPACES_ENV = "VSIGNAL_PLATFORM_WORKSPACES"
# A synthetic deployment says so about itself, in its own environment. It is
# never inferred from a request, a header or a hostname.
SYNTHETIC_ENV = "VSIGNAL_PLATFORM_SYNTHETIC"


class Unavailable(RuntimeError):
    """The platform is on but something it needs is not configured."""


def enabled() -> bool:
    return os.environ.get(ENABLED_ENV) == "true"


def synthetic() -> bool:
    return os.environ.get(SYNTHETIC_ENV) == "true"


def _absolute(env: str) -> Path:
    raw = os.environ.get(env, "")
    path = Path(raw)
    if not raw or not path.is_absolute():
        raise Unavailable(f"{env} must be an absolute path")
    return path


def database() -> Path:
    return _absolute(DB_ENV)


def workspaces() -> Path:
    return _absolute(WORKSPACES_ENV)
