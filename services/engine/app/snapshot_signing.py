"""Short-lived, purpose-bound signatures for deferred AI explanations."""

from __future__ import annotations

import hashlib
import hmac
import time
from typing import Literal

from pydantic import BaseModel

from app.history._strict_b64url import b64url_encode, strict_b64url_decode
from app.history.config import get_history_signing_key
from app.history.signing import canonicalize_artifact, payload_digest_hex

EXPLANATION_SNAPSHOT_HEADER = "X-VSignal-Explanation-Snapshot"
TOKEN_VERSION = "es1"
TOKEN_TTL_SECONDS = 300
MAX_TOKEN_LENGTH = 512
SnapshotType = Literal["ANALYSIS", "ANALYSIS_V3", "CROSS_ASSET_ANALYSIS"]
_ALLOWED_TYPES = frozenset({"ANALYSIS", "ANALYSIS_V3", "CROSS_ASSET_ANALYSIS"})
_DOMAIN_PREFIX = b"VSignal AI explanation snapshot"


def _message(snapshot_type: str, expires_at: int, digest_hex: str) -> bytes:
    return b"\x00".join(
        (
            _DOMAIN_PREFIX,
            TOKEN_VERSION.encode("ascii"),
            snapshot_type.encode("ascii"),
            str(expires_at).encode("ascii"),
            digest_hex.encode("ascii"),
        )
    )


def sign_explanation_snapshot(
    snapshot_type: SnapshotType,
    artifact: BaseModel,
    *,
    now: int | None = None,
) -> str | None:
    key = get_history_signing_key()
    if key is None:
        return None
    expires_at = (int(time.time()) if now is None else now) + TOKEN_TTL_SECONDS
    digest = payload_digest_hex(canonicalize_artifact(artifact))
    mac = hmac.new(key, _message(snapshot_type, expires_at, digest), hashlib.sha256).digest()
    return f"{TOKEN_VERSION}.{snapshot_type}.{expires_at}.{digest}.{b64url_encode(mac)}"


def verify_explanation_snapshot(
    token: str,
    *,
    expected_snapshot_type: SnapshotType,
    artifact: BaseModel,
    now: int | None = None,
) -> bool:
    key = get_history_signing_key()
    if key is None or not token or len(token) > MAX_TOKEN_LENGTH:
        return False
    parts = token.split(".")
    if len(parts) != 5:
        return False
    version, snapshot_type, expires_raw, digest, mac_raw = parts
    if version != TOKEN_VERSION or snapshot_type not in _ALLOWED_TYPES:
        return False
    if snapshot_type != expected_snapshot_type:
        return False
    if not expires_raw.isascii() or not expires_raw.isdigit():
        return False
    expires_at = int(expires_raw)
    current_time = int(time.time()) if now is None else now
    if expires_at < current_time:
        return False
    if len(digest) != 64 or any(character not in "0123456789abcdef" for character in digest):
        return False
    actual_digest = payload_digest_hex(canonicalize_artifact(artifact))
    if not hmac.compare_digest(digest, actual_digest):
        return False
    mac = strict_b64url_decode(mac_raw)
    if mac is None or len(mac) != hashlib.sha256().digest_size:
        return False
    expected_mac = hmac.new(
        key,
        _message(snapshot_type, expires_at, digest),
        hashlib.sha256,
    ).digest()
    return hmac.compare_digest(mac, expected_mac)
