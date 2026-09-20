"""Server-only A5 signing configuration.

Deliberately **not** added to `app/config.py` — that module is part of the
historical frozen production surface (see
`tests/test_historical_guard_scope.py`). `VSIGNAL_HISTORY_SIGNING_KEY` is
read directly from the process environment here, lazily, so:

- application import/startup never fails when the key is absent;
- existing Analysis/Explanation/Chart Review routes are completely
  unaffected by its presence or absence (see `app/history/signing.py`);
- there is no `NEXT_PUBLIC_*`-equivalent and no browser exposure — this
  value is read only inside the FastAPI process, never returned in any
  response.

An empty, whitespace-only, or too-short (< 32 bytes UTF-8) key is treated
identically to an absent key: "signing unavailable", never a startup
failure and never a silently-weakened key.
"""

from __future__ import annotations

import os

#: Frozen: the shortest key this module will ever treat as usable.
MIN_HISTORY_SIGNING_KEY_BYTES = 32

_ENV_VAR = "VSIGNAL_HISTORY_SIGNING_KEY"


def get_history_signing_key() -> bytes | None:
    """Return the configured signing key as bytes, or `None` if signing is
    unavailable (unset, blank, or shorter than
    `MIN_HISTORY_SIGNING_KEY_BYTES` after UTF-8 encoding). Read fresh from
    the environment on every call (no module-level caching) so tests can
    freely set/unset the variable without needing to reload this module."""
    raw = os.environ.get(_ENV_VAR)
    if raw is None:
        return None
    stripped = raw.strip()
    if not stripped:
        return None
    encoded = stripped.encode("utf-8")
    if len(encoded) < MIN_HISTORY_SIGNING_KEY_BYTES:
        return None
    return encoded


def history_signing_available() -> bool:
    return get_history_signing_key() is not None
