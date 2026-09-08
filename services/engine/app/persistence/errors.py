"""Typed persistence error hierarchy.

Raw psycopg / SQLAlchemy exceptions are never the normal domain API; they are
caught and re-raised as one of these (chaining preserved internally).
"""

from __future__ import annotations


class PersistenceError(Exception):
    """Base class. Never raised directly."""


class PersistenceConfigurationError(PersistenceError):
    """`DATABASE_URL` is missing or not a usable PostgreSQL URL for a DB op."""


class PersistenceInputError(PersistenceError):
    """Bad non-DB domain input (misaligned decisions, naive datetime, bad
    error_code, negative duration, non-canonical symbol/timeframe, …)."""


class PersistenceNotFound(PersistenceError):
    """The referenced signal id does not exist."""


class PersistenceConflict(PersistenceError):
    """Same deterministic identity (signal) or `(signal_id, event_type)` key,
    but a materially different payload. Never overwritten."""


class InvalidLifecycleTransition(PersistenceError):
    """The requested event is not allowed from the signal's current status."""
