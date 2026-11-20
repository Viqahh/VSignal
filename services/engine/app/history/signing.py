"""Engine-signed History Capture Tokens (frozen design, D99).

A capture token is proof that a specific accepted public response model
(exactly `DecisionSupportAnalysis` / `ExplanationHttpResponse` /
`ChartReviewResult`) was produced by this engine — never authentication,
never a substitute for recomputation-on-save (recomputing at save time
would destroy historical fidelity: see the package docstring). A History
save request without a valid token for the artifact it claims to save is
rejected before any database write.

Only Python standard-library primitives are used: `hashlib`/`hmac` for
the MAC, `base64` for encoding. No new crypto dependency.

Token format::

    v1.<ARTIFACT_TYPE>.<payload_digest_hex>.<mac_base64url>

- ``payload_digest_hex``: lowercase hex SHA-256 of the canonical payload
  bytes (64 characters).
- ``mac_base64url``: unpadded base64url HMAC-SHA256 over a
  domain-separated message binding the token version, artifact type, and
  payload digest together — so the digest embedded in the token cannot be
  swapped for a different artifact's digest without invalidating the MAC,
  and a token minted for one artifact type can never authorize a
  different artifact type (cross-type replay).

The signing key, any raw market/AI payload, any raw image, and any user/
browser session token are never embedded in a capture token.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Literal

from pydantic import BaseModel

from app.chart_review.history_compat import project_chart_review_payload
from app.chart_review.models import ChartReviewResult

from ._strict_b64url import b64url_encode, strict_b64url_decode
from .config import get_history_signing_key

TOKEN_VERSION = "v1"
ArtifactType = Literal[
    "ANALYSIS", "ANALYSIS_V3", "EXPLANATION", "CHART_REVIEW", "CROSS_ASSET_ANALYSIS"
]
_ALLOWED_ARTIFACT_TYPES: frozenset[str] = frozenset(
    {"ANALYSIS", "ANALYSIS_V3", "EXPLANATION", "CHART_REVIEW", "CROSS_ASSET_ANALYSIS"}
)

#: Generous but strict upper bound on the whole token string. The real
#: token is always short (version + type + 64-hex digest + a 43-char
#: base64url MAC); this exists only to reject obviously-malformed input
#: cheaply, before any parsing/decoding work.
MAX_CAPTURE_TOKEN_LENGTH = 512

_DOMAIN_PREFIX = b"VSignal history capture"


def canonicalize_artifact(model: BaseModel) -> bytes:
    """Canonical JSON bytes for a validated public response model:
    `model_dump(mode="json")` (Decimal/datetime fields become their exact
    accepted string/ISO representations, matching what the frontend Zod
    contracts already validate), then `json.dumps` with sorted keys and a
    compact separator so the exact same logical artifact always produces
    byte-identical output regardless of field insertion order."""
    data = model.model_dump(mode="json")
    if isinstance(model, ChartReviewResult):
        # Canonicalize a Chart Review artifact at the schema version it
        # declares, so a capture token minted before A2C added four
        # optional fields still verifies. See
        # `app.chart_review.history_compat` -- the MAC and every other
        # part of verification are untouched, and a v0.1-labelled payload
        # that actually carries v0.2 content is left intact so it fails
        # closed.
        data = project_chart_review_payload(data)
    return json.dumps(
        data,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def payload_digest_hex(canonical_payload: bytes) -> str:
    return hashlib.sha256(canonical_payload).hexdigest()


def _mac_message(artifact_type: str, digest_hex: str) -> bytes:
    return b"\x00".join(
        (
            _DOMAIN_PREFIX,
            TOKEN_VERSION.encode("ascii"),
            artifact_type.encode("ascii"),
            digest_hex.encode("ascii"),
        )
    )


def sign_artifact(artifact_type: ArtifactType, model: BaseModel) -> str | None:
    """Build a capture token for `model` under `artifact_type`. Returns
    `None` (never raises, never fabricates a token) when signing is
    unavailable — callers must treat that as "omit the header", not as an
    application error."""
    key = get_history_signing_key()
    if key is None:
        return None
    canonical = canonicalize_artifact(model)
    digest_hex = payload_digest_hex(canonical)
    mac = hmac.new(key, _mac_message(artifact_type, digest_hex), hashlib.sha256).digest()
    return f"{TOKEN_VERSION}.{artifact_type}.{digest_hex}.{b64url_encode(mac)}"


class ParsedCaptureToken:
    __slots__ = ("artifact_type", "digest_hex", "mac")

    def __init__(self, artifact_type: str, digest_hex: str, mac: bytes) -> None:
        self.artifact_type = artifact_type
        self.digest_hex = digest_hex
        self.mac = mac


def parse_capture_token(token: str) -> ParsedCaptureToken | None:
    """Strict structural parse only — does not verify the MAC. Returns
    `None` for anything that does not exactly match the frozen shape
    (wrong length, wrong part count, unknown version/artifact type,
    non-hex digest, unparseable base64url MAC)."""
    if not isinstance(token, str) or not token or len(token) > MAX_CAPTURE_TOKEN_LENGTH:
        return None
    parts = token.split(".")
    if len(parts) != 4:
        return None
    version, artifact_type, digest_hex, mac_b64 = parts
    if version != TOKEN_VERSION:
        return None
    if artifact_type not in _ALLOWED_ARTIFACT_TYPES:
        return None
    if len(digest_hex) != 64 or any(c not in "0123456789abcdef" for c in digest_hex):
        return None
    mac = strict_b64url_decode(mac_b64)
    if mac is None or len(mac) != hashlib.sha256().digest_size:
        return None
    return ParsedCaptureToken(artifact_type=artifact_type, digest_hex=digest_hex, mac=mac)


def verify_capture_token(
    token: str,
    *,
    expected_artifact_type: ArtifactType,
    canonical_payload: bytes,
) -> bool:
    """Verify that `token` authorizes exactly `canonical_payload` for
    exactly `expected_artifact_type`. Returns `False` (never raises) for
    every failure mode: signing unavailable, malformed token, artifact
    type mismatch (cross-type replay), or any payload byte mutated —
    including when the token's own embedded digest was swapped, since the
    MAC is recomputed over the token's embedded digest and compared to a
    freshly-derived expectation built from the *actual* payload, not
    trusted from the token alone. Uses `hmac.compare_digest` throughout
    for constant-time comparison."""
    key = get_history_signing_key()
    if key is None:
        return False
    parsed = parse_capture_token(token)
    if parsed is None:
        return False
    if parsed.artifact_type != expected_artifact_type:
        return False
    actual_digest_hex = payload_digest_hex(canonical_payload)
    if not hmac.compare_digest(parsed.digest_hex, actual_digest_hex):
        return False
    expected_mac = hmac.new(
        key, _mac_message(parsed.artifact_type, parsed.digest_hex), hashlib.sha256
    ).digest()
    return hmac.compare_digest(parsed.mac, expected_mac)
