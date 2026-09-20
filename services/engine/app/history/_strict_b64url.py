"""Shared strict, canonical, unpadded base64url encode/decode.

A single frozen implementation used by every A5 module that parses a
client-supplied base64url token (`signing.py`'s capture-token MAC,
`cursor.py`'s pagination cursor, `principal.py`'s session value) so the
same representation-malleability protections apply everywhere: the
standard alphabet characters (``+``/``/``) and padding (``=``) are
rejected outright, and a round-trip re-encode is required to exactly
match the input — rejecting any non-canonical alternate encoding of the
same bytes (e.g. a trailing-bit variant) even when it happens to decode
without error.

This is a representation/parser-contract concern, not a cryptographic
one: rejecting non-canonical input here does not by itself make anything
"more secure" against a forged MAC (the HMAC comparison already handles
that) — it closes the separate hole where a client could send a
non-canonical encoding of otherwise-valid bytes and have two different
token strings treated as equivalent.
"""

from __future__ import annotations

import base64

_DISALLOWED_CHARACTERS = frozenset("+/=")


def b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def strict_b64url_decode(text: str) -> bytes | None:
    """Decode `text` only if it is the exact canonical unpadded
    base64url encoding of some byte string. Returns `None` (never
    raises) for: empty input, any standard-alphabet character (`+`/`/`),
    any padding (`=`), an otherwise-unparseable string, or a
    non-canonical alternate encoding (a string that decodes but does not
    re-encode to itself)."""
    if not text or any(c in _DISALLOWED_CHARACTERS for c in text):
        return None
    padding = "=" * (-len(text) % 4)
    try:
        decoded = base64.urlsafe_b64decode(text + padding)
    except Exception:  # noqa: BLE001 - any decode failure is just "invalid"
        return None
    if b64url_encode(decoded) != text:
        return None
    return decoded
