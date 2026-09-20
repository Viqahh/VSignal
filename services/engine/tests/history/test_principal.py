"""Anonymous browser-scoped capability principal — fully offline (§43
structural subset; DB-backed cross-owner proof lives in
test_owner_isolation.py)."""

from __future__ import annotations

import base64
import secrets

from app.history.principal import derive_owner_key, validate_session_token_syntax


def _session(n_bytes: int = 32) -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(n_bytes)).rstrip(b"=").decode("ascii")


def test_valid_session_syntax_accepted():
    token = _session()
    decoded = validate_session_token_syntax(token)
    assert decoded is not None
    assert len(decoded) == 32


def test_owner_key_is_deterministic_for_the_same_session():
    token = _session()
    decoded = validate_session_token_syntax(token)
    assert derive_owner_key(decoded) == derive_owner_key(decoded)


def test_owner_key_differs_across_sessions():
    a = validate_session_token_syntax(_session())
    b = validate_session_token_syntax(_session())
    assert derive_owner_key(a) != derive_owner_key(b)


def test_owner_key_is_64_lowercase_hex():
    decoded = validate_session_token_syntax(_session())
    owner_key = derive_owner_key(decoded)
    assert len(owner_key) == 64
    assert all(c in "0123456789abcdef" for c in owner_key)


def test_raw_session_bytes_are_not_recoverable_from_owner_key():
    decoded = validate_session_token_syntax(_session())
    owner_key = derive_owner_key(decoded)
    assert decoded.hex() not in owner_key
    assert owner_key != decoded.hex()


def test_missing_session_rejected():
    assert validate_session_token_syntax(None) is None


def test_empty_session_rejected():
    assert validate_session_token_syntax("") is None


def test_too_short_session_rejected():
    assert validate_session_token_syntax(_session(8)) is None


def test_too_long_session_rejected():
    assert validate_session_token_syntax(_session(256)) is None


def test_padded_base64_rejected():
    # A well-formed unpadded base64url string never contains '='.
    padded = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii")
    assert validate_session_token_syntax(padded) is None


def test_standard_alphabet_characters_rejected():
    # '+' and '/' are standard-alphabet, not urlsafe -- a real BFF-issued
    # token never contains them.
    fake = "+" + "a" * 42
    assert validate_session_token_syntax(fake) is None


def test_garbage_input_rejected():
    assert validate_session_token_syntax("not-a-real-token-at-all!!") is None


def test_oversized_header_rejected_before_decoding():
    huge = "a" * 10_000
    assert validate_session_token_syntax(huge) is None
