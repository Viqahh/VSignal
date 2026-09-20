"""Anonymous browser-scoped capability principal (D99).

**This is explicitly NOT full account authentication** (see the package
docstring and `docs/A5_HISTORY_JOURNAL.md` §"Owner-isolation non-claim").
It provides browser-scoped History isolation only — not real identity,
tenant security, cross-device sync, account recovery, or session
revocation. A7 must introduce real authenticated identity and an
anonymous-history claim/migration strategy.

The Next.js BFF owns the `vsignal_history_session` cookie and generates
its random bytes; this module only ever sees the resulting base64url
string forwarded server-to-server as `X-VSignal-History-Session`, never
the browser cookie itself. The raw session value is **never stored** —
only a one-way `owner_key` derived from it, so a database compromise
cannot recover a usable session token from stored history rows.
"""

from __future__ import annotations

import base64
import hashlib

#: The BFF always generates 32 raw bytes; a wider band is still accepted
#: here (defense in depth against a future BFF change) but a session
#: outside this range is rejected before any database work.
MIN_SESSION_RAW_BYTES = 32
MAX_SESSION_RAW_BYTES = 128
MAX_SESSION_HEADER_LENGTH = 256

_OWNER_KEY_DOMAIN_SEPARATOR = b"VSignal history owner key\x00v1\x00"


def _b64url_decode_strict(text: str) -> bytes | None:
    if not text or any(c in "+/=" for c in text):
        # Reject padding and standard (non-urlsafe) alphabet characters
        # outright -- a well-formed unpadded base64url string never
        # contains them.
        return None
    padding = "=" * (-len(text) % 4)
    try:
        decoded = base64.urlsafe_b64decode(text + padding)
    except Exception:  # noqa: BLE001 - any decode failure is just "invalid"
        return None
    # Round-trip check: reject any input that decodes but does not
    # re-encode to the same unpadded string (e.g. trailing garbage bits).
    if _b64url_encode(decoded) != text:
        return None
    return decoded


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def validate_session_token_syntax(raw_header_value: str | None) -> bytes | None:
    """Validate `X-VSignal-History-Session` syntax and length before any
    database work. Returns the decoded raw session bytes on success, or
    `None` for anything malformed (missing, wrong alphabet, wrong
    padding, too short, too long) — callers must map `None` to
    `InvalidHistorySession`."""
    if raw_header_value is None:
        return None
    if len(raw_header_value) > MAX_SESSION_HEADER_LENGTH:
        return None
    decoded = _b64url_decode_strict(raw_header_value)
    if decoded is None:
        return None
    if not (MIN_SESSION_RAW_BYTES <= len(decoded) <= MAX_SESSION_RAW_BYTES):
        return None
    return decoded


def derive_owner_key(raw_session_bytes: bytes) -> str:
    """Deterministic, one-way `owner_key` for a session's raw bytes: the
    same session always derives the same 64-lowercase-hex owner_key, and
    two different sessions derive different owner_keys with overwhelming
    probability (SHA-256), while the raw session bytes cannot be
    recovered from the stored owner_key."""
    return hashlib.sha256(_OWNER_KEY_DOMAIN_SEPARATOR + raw_session_bytes).hexdigest()
