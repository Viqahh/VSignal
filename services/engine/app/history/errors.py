"""Stable, sanitized A5 error hierarchy.

Every message is a fixed, safe string. None of these ever carry a raw
SQL statement, psycopg exception text, stack trace, `DATABASE_URL`,
signing key, raw session token, `owner_key`, or raw client-supplied
artifact body.

Distinct from `app.persistence.errors` — history is a different product
surface with its own failure vocabulary; there is no reuse or subclassing
across the two hierarchies (see the package-level docstring for why the
frozen `signals`/`signal_events` tables are not reused for A5).
"""

from __future__ import annotations


class HistoryError(Exception):
    """Base class. Never raised directly. `code` is the stable
    machine-readable identifier every mapped HTTP response echoes."""

    code = "HISTORY_ERROR"
    http_status = 500


class HistoryUnavailable(HistoryError):
    """The database and/or signing configuration required for the
    requested operation is not available. Never distinguishes *which*
    piece of configuration is missing in the response body."""

    code = "HISTORY_UNAVAILABLE"
    http_status = 503


class InvalidHistorySession(HistoryError):
    code = "INVALID_HISTORY_SESSION"
    http_status = 400


class InvalidHistoryCapture(HistoryError):
    code = "INVALID_HISTORY_CAPTURE"
    http_status = 400


class InvalidHistoryArtifact(HistoryError):
    code = "INVALID_HISTORY_ARTIFACT"
    http_status = 400


class HistoryArtifactTooLarge(HistoryError):
    code = "HISTORY_ARTIFACT_TOO_LARGE"
    http_status = 413


class HistoryNotFound(HistoryError):
    """Cross-owner and truly-nonexistent lookups are indistinguishable by
    design — never reveals whether another owner's id exists."""

    code = "HISTORY_NOT_FOUND"
    http_status = 404


class HistoryIdempotencyConflict(HistoryError):
    code = "HISTORY_IDEMPOTENCY_CONFLICT"
    http_status = 409


class HistoryNoteConflict(HistoryError):
    code = "HISTORY_NOTE_CONFLICT"
    http_status = 409


class InvalidHistoryCursor(HistoryError):
    code = "INVALID_HISTORY_CURSOR"
    http_status = 400


class HistoryDataIntegrityError(HistoryError):
    """A persisted `payload_json` failed to validate against its own
    `artifact_type`'s current accepted schema on read-back. This should
    never happen for a row this service wrote; it exists so a detail read
    fails safely and loudly rather than returning partially-parsed data."""

    code = "HISTORY_DATA_INTEGRITY_ERROR"
    http_status = 500
