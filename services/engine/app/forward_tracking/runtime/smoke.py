"""A11E controlled-forward-smoke primitives: request budget and DB guard.

These two safety mechanisms live here rather than in the operator script so
they can be regression-tested directly. **No A11A/A11B/A11C/A11D behaviour
is changed**: nothing here is imported by the accepted capture, acquisition,
ingestion, resolver or route code, which is asserted by a boundary test.

Two things must be true before a single real provider request leaves the
process:

1. the request is **counted at the transport**, so a failure, a redirect and
   an internal pagination page each cost budget -- counting resolved events
   or "planned probes" would undercount exactly the cases that burn quota;
2. the database target is **classified and refused** unless it is a
   disposable local instance, decided from the host alone, with the
   connection string never logged, echoed or returned.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx

__all__ = [
    "BudgetExhausted",
    "CountingTransport",
    "DatabaseTargetRefused",
    "RequestBudget",
    "TargetClass",
    "classify_database_target",
    "require_disposable_database",
]

#: The frozen A11E ceiling: actual outbound provider requests for the whole
#: run, across the analysis/seal path and forward ingestion, including
#: failures and retries. An operator may pass a *smaller* cap; nothing may
#: raise it.
MAX_SMOKE_REQUESTS = 12


class BudgetExhausted(BaseException):
    """The outbound request budget is spent. Fails closed, never waits.

    **Deliberately a `BaseException`, not an `Exception`.** The accepted
    A11D acquisition wraps its provider call in `except Exception` so that a
    timeout, a rate limit or a malformed payload becomes an honest
    "no coverage, no watermark" outcome rather than an exception. Budget
    exhaustion is not that: it is an operator control decision, and being
    caught there recorded a durable `EVIDENCE_UNAVAILABLE` event claiming
    the market could not be observed, when in truth the operator's own
    ceiling stopped the request. It must therefore pass straight through
    the accepted handler, unwind the ingestion attempt and leave no event
    behind. This is the same reason `KeyboardInterrupt` and `SystemExit`
    sit outside `Exception`.
    """


class DatabaseTargetRefused(RuntimeError):
    """The configured database is not a disposable local instance."""


# =====================================================================
# request budget, enforced at the transport
# =====================================================================


@dataclass
class RequestBudget:
    """A hard ceiling on real outbound requests, persisted across steps.

    The A11E run is several operator invocations -- observe, then advance,
    then advance again -- so an in-memory counter would reset the ceiling
    on every command and the "12 for the entire run" rule would be
    unenforceable. The ledger file is therefore the budget's source of
    truth: each invocation reloads what has already been spent and appends
    what it spends.

    The ledger is deliberately poor in detail: method, host, path, outcome
    and a timestamp. **No query string** (an Alpha Vantage or Twelve Data
    key travels there), no header, no body, no response payload.
    """

    cap: int = MAX_SMOKE_REQUESTS
    ledger_path: Path | None = None
    entries: list[dict] = field(default_factory=list)
    #: Spent before this process started, read back from the ledger.
    carried: int = 0

    def __post_init__(self) -> None:
        if self.cap < 0:
            raise ValueError("cap must not be negative")
        if self.cap > MAX_SMOKE_REQUESTS:
            raise ValueError(
                f"cap {self.cap} exceeds the frozen A11E ceiling of "
                f"{MAX_SMOKE_REQUESTS}"
            )
        if self.ledger_path is not None and self.ledger_path.exists():
            prior = json.loads(self.ledger_path.read_text() or "[]")
            self.carried = len(prior)

    @property
    def spent(self) -> int:
        return self.carried + len(self.entries)

    @property
    def remaining(self) -> int:
        return self.cap - self.spent

    def charge(self, *, method: str, host: str, path: str) -> dict:
        """Reserve one request **before** it is sent.

        Charged up front on purpose: a timeout or a 429 consumed provider
        quota just as surely as a 200, and charging on success would let a
        retry loop spend without bound.
        """
        if self.remaining <= 0:
            raise BudgetExhausted(
                f"outbound request budget exhausted: {self.spent}/{self.cap} "
                "spent; no further provider request is permitted"
            )
        entry = {
            "seq": self.spent + 1,
            "at": datetime.now(tz=UTC).isoformat(),
            "method": method,
            "host": host,
            "path": path,
            "outcome": "PENDING",
        }
        self.entries.append(entry)
        return entry

    def flush(self) -> None:
        """Append this process's entries to the durable ledger."""
        if self.ledger_path is None:
            return
        prior = []
        if self.ledger_path.exists():
            prior = json.loads(self.ledger_path.read_text() or "[]")
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        self.ledger_path.write_text(json.dumps(prior + self.entries, indent=2))


class CountingTransport(httpx.BaseTransport):
    """Wraps the real transport so every attempt is charged and recorded.

    Sits under the accepted provider clients -- `BinanceSpotProvider`,
    `BinanceReferenceQuoteProvider`, the cross-asset providers -- all of
    which already accept an injected `httpx.Client`. **No provider adapter
    is added or modified**; the accepted client is given a counted
    transport, which is the same injection the existing tests use.
    """

    def __init__(self, budget: RequestBudget, inner: httpx.BaseTransport | None = None):
        self._budget = budget
        self._inner = inner or httpx.HTTPTransport()

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        entry = self._budget.charge(
            method=request.method,
            host=request.url.host,
            # Path only: the query string carries provider API keys.
            path=request.url.path,
        )
        try:
            response = self._inner.handle_request(request)
        except Exception as exc:
            # The class name only. A provider exception message can quote
            # the full request URL, and therefore the key.
            entry["outcome"] = f"EXCEPTION {type(exc).__name__}"
            raise
        entry["outcome"] = f"HTTP {response.status_code}"
        return response

    def close(self) -> None:
        self._inner.close()


# =====================================================================
# database target classification
# =====================================================================


class TargetClass:
    DISPOSABLE_LOCAL = "DISPOSABLE_LOCAL"
    PROTECTED_REMOTE = "PROTECTED_REMOTE"
    UNKNOWN = "UNKNOWN"


#: Hosts a disposable smoke instance may live on. Everything else is
#: refused, so a new managed provider is protected by default rather than
#: needing to be added to a blocklist first.
_LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "[::1]"})
_LOCAL_SUFFIXES = (".localhost", ".test")


def classify_database_target(url: str) -> tuple[str, str]:
    """Classify a database URL by **host only**.

    Returns `(classification, host)`. The URL is never logged, echoed or
    returned, and the host is returned without userinfo, so a caller can
    print the classification and the host without disclosing the password.
    An unparseable URL is `UNKNOWN`, which is refused like anything else:
    failing open on a string we could not read would be the whole point of
    the guard, inverted.
    """
    try:
        host = (urlsplit(url).hostname or "").strip().lower()
    except ValueError:
        return TargetClass.UNKNOWN, "<unparseable>"
    if not host:
        return TargetClass.UNKNOWN, "<none>"
    if host in _LOCAL_HOSTS or host.endswith(_LOCAL_SUFFIXES):
        return TargetClass.DISPOSABLE_LOCAL, host
    return TargetClass.PROTECTED_REMOTE, host


def require_disposable_database(url: str) -> str:
    """Refuse anything but a disposable local target. Returns the host.

    Called before any durable write **and** before any outbound provider
    request, so an operator pointed at a managed database cannot even spend
    quota, let alone write.
    """
    classification, host = classify_database_target(url)
    if classification != TargetClass.DISPOSABLE_LOCAL:
        raise DatabaseTargetRefused(
            f"refusing to run the A11E smoke against a {classification} "
            f"database host ({host}): only a disposable local instance is "
            "permitted. No provider request and no write was made."
        )
    return host
