"""Keep provider credentials out of the engine's logs.

Three market-data providers authenticate with a query parameter because
that is the scheme their vendor documents (Twelve Data, Financial
Modeling Prep, Alpha Vantage). The adapters never log or echo a request
URL themselves -- but ``httpx`` does: its client logs every request at
``INFO`` as ``HTTP Request: GET <full url> "HTTP/1.1 429 ..."``, query
string included. Wherever the deployment's root logger admits ``INFO``,
that line puts a live API key into the platform's log stream, and a
rate-limited provider produces a lot of those lines.

Two independent measures, because either alone can be undone by a
logging configuration this module does not control:

1. ``httpx``/``httpcore`` request logging is raised to ``WARNING``, so
   the per-request line is not emitted at all.
2. A filter redacts any secret-bearing query parameter still present in
   a record's message, so re-enabling ``INFO`` for debugging does not
   silently re-open the leak.

The filter is attached to the loggers that carry request URLs and to the
root logger's existing handlers. A handler installed *after* this runs
is not covered, which is why measure 1 exists; and nothing here replaces
not putting a secret in a URL in the first place, where a vendor offers a
header scheme.
"""

from __future__ import annotations

import logging
import re

__all__ = [
    "SECRET_QUERY_PARAMS",
    "REDACTED",
    "redact_secrets",
    "SecretRedactingFilter",
    "install_provider_log_redaction",
]

REDACTED = "REDACTED"

#: Query parameter names that carry a credential in this codebase's
#: provider adapters, plus the common aliases a future adapter might use.
#: Matching is case-insensitive.
SECRET_QUERY_PARAMS: tuple[str, ...] = (
    "apikey",
    "api_key",
    "access_token",
    "accesstoken",
    "token",
    "key",
    "secret",
    "client_secret",
    "password",
)

_SECRET_QUERY_PATTERN = re.compile(
    r"(?i)(?<![A-Za-z0-9_])(" + "|".join(SECRET_QUERY_PARAMS) + r")=([^&\s\"'<>]+)"
)

#: Loggers known to emit request URLs. Children are covered too, since a
#: logger's own filters run before the record reaches any handler.
_URL_EMITTING_LOGGERS: tuple[str, ...] = ("httpx", "httpcore", "urllib3", "google_genai")


def redact_secrets(text: str) -> str:
    """Replace every secret-bearing query parameter value in ``text``.

    The parameter name is kept so a redacted log line still says *which*
    credential was involved; only the value is destroyed.
    """
    return _SECRET_QUERY_PATTERN.sub(rf"\1={REDACTED}", text)


class SecretRedactingFilter(logging.Filter):
    """Rewrites a record's message in place rather than dropping it --
    an unredactable line is still diagnostically useful, a dropped one
    is not. Never raises: a record that cannot be formatted is passed
    through untouched, because losing a log line is not worth a crash
    inside the logging machinery."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # noqa: BLE001 - logging must never raise
            return True
        redacted = redact_secrets(message)
        if redacted != message:
            record.msg = redacted
            # The arguments are already interpolated into `redacted`;
            # keeping them would interpolate a second time.
            record.args = ()
        return True


def install_provider_log_redaction() -> None:
    """Idempotent. Safe to call more than once and from any thread."""
    filter_instance = SecretRedactingFilter()

    for name in _URL_EMITTING_LOGGERS:
        logger = logging.getLogger(name)
        if not any(isinstance(existing, SecretRedactingFilter) for existing in logger.filters):
            logger.addFilter(filter_instance)

    root = logging.getLogger()
    for handler in root.handlers:
        if not any(isinstance(existing, SecretRedactingFilter) for existing in handler.filters):
            handler.addFilter(filter_instance)

    # The per-request line itself. `httpx` logs it at INFO; nothing in
    # this service needs it, and a rate-limited provider makes it noisy
    # as well as sensitive.
    for name in ("httpx", "httpcore"):
        logger = logging.getLogger(name)
        if logger.level < logging.WARNING:
            logger.setLevel(logging.WARNING)
