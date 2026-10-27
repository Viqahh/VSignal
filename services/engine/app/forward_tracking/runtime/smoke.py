"""A11E controlled-forward-smoke primitives: request budget and DB guard.

These safety mechanisms live here rather than in the operator script so
they can be regression-tested directly. **No A11A/A11B/A11C/A11D behaviour
is changed**: nothing here is imported by the accepted capture, acquisition,
ingestion, resolver or route code, which is asserted by a boundary test.

Two things must be true before a single real provider request leaves the
process:

1. the request is **reserved durably, under an exclusive lock, before the
   transport runs**, so a crash cannot lose the record and two concurrent
   operator processes cannot both spend the same remaining budget;
2. the database target is **verified to be a genuinely disposable
   instance**, not merely to have a local-looking hostname, because
   `127.0.0.1` can be a tunnel to a managed production database.

Both fail closed.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import secrets
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

__all__ = [
    "MAX_SMOKE_REQUESTS",
    "BudgetExhausted",
    "CountingTransport",
    "DatabaseTargetRefused",
    "InstanceProbe",
    "RequestBudget",
    "TargetClass",
    "INSTANCE_TOKEN_GUC",
    "classify_database_target",
    "probe_instance",
    "token_fingerprint",
    "require_disposable_database",
    "stamp_disposable_marker",
    "verify_disposable_instance",
]

#: The frozen A11E ceiling: actual outbound provider requests for the whole
#: run, across the analysis/seal path and forward ingestion, including
#: failures and retries. An operator may pass a *smaller* cap; nothing may
#: raise it.
MAX_SMOKE_REQUESTS = 12

#: The table an operator must stamp onto an instance to declare it
#: disposable. Deliberately A11E-specific and outside the accepted schema,
#: so no migration creates it and a production database cannot acquire it
#: merely by being migrated.
MARKER_TABLE = "a11e_disposable_marker"

#: A **server start parameter** carrying the operator's one-time
#: provisioning token, e.g.
#:
#:     docker run ... postgres:16-alpine -c a11e.instance_token=<token>
#:
#: This is the independently verifiable disposable-instance identity. It
#: cannot be set by connecting, by writing a row, or by running a
#: migration: only whoever **launched the server process** can set it. An
#: arbitrary local database -- including an empty, non-Neon production
#: instance reached through a port forward or an SSH tunnel -- therefore
#: cannot present it, which is precisely the hole that emptiness and
#: managed-provider checks left open. The expected value is supplied out
#: of band through `VSIGNAL_SMOKE_INSTANCE_TOKEN` and must match exactly.
INSTANCE_TOKEN_GUC = "a11e.instance_token"

#: Short enough to type, long enough that it cannot be guessed by a
#: database that happens to be local.
MIN_TOKEN_LENGTH = 16


def token_fingerprint(token: str | None) -> str:
    """A short, safe identifier for a token, for reports and ledgers.

    The token itself is provisioning material and is never printed,
    returned or compared in a log line; the fingerprint lets two runs be
    tied to the same instance without disclosing it.
    """
    if not token:
        return "<none>"
    return hashlib.sha256(token.encode()).hexdigest()[:12]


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
    """The target is not a verified disposable local instance."""


# =====================================================================
# request budget: durable reservation under an exclusive lock
# =====================================================================


@contextmanager
def _locked(path: Path):
    """Hold an exclusive OS lock for one read-modify-write of the ledger.

    Two operator processes started a second apart would otherwise each read
    the same spent count and each believe the same remaining budget was
    theirs, so the pair could spend up to twice the ceiling. `flock` makes
    the check-and-append one atomic step across processes.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_suffix(path.suffix + ".lock")
    with open(lock_path, "a+") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return json.loads(path.read_text() or "[]")


def _write(path: Path, rows: list[dict]) -> None:
    """Write, `fsync` and rename, so a reservation survives abrupt death.

    Written through a temporary file in the same directory and renamed, so
    a crash mid-write cannot leave a truncated ledger that would read back
    as *less* spend than was really made.
    """
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w") as handle:
        json.dump(rows, handle, indent=2)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


@dataclass
class RequestBudget:
    """A hard ceiling on real outbound requests, enforced durably.

    The ledger file is the budget's **only** source of truth, and it is
    required rather than optional: an in-memory counter would reset the
    ceiling on every operator invocation, and the A11E run is several
    invocations.

    Each reservation is appended to the ledger, `fsync`ed and committed
    **before** the transport is allowed to run, so an interrupted process
    still leaves its attempt counted. The outcome is filled in afterwards;
    an entry left `PENDING` means the process died mid-flight, and it still
    costs budget -- the conservative reading, since the request may well
    have reached the provider.

    The ledger is deliberately poor in detail: method, host, path, outcome
    and a timestamp. **No query string** (an Alpha Vantage or Twelve Data
    key travels there), no header, no body, no response payload.
    """

    cap: int
    ledger_path: Path
    #: Only the reservations this process made, for its own reporting. The
    #: authoritative count is always re-read from the ledger.
    entries: list[dict] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.cap < 0:
            raise ValueError("cap must not be negative")
        if self.cap > MAX_SMOKE_REQUESTS:
            raise ValueError(
                f"cap {self.cap} exceeds the frozen A11E ceiling of "
                f"{MAX_SMOKE_REQUESTS}"
            )
        self.ledger_path = Path(self.ledger_path)

    @property
    def spent(self) -> int:
        """Read from the ledger, never from memory."""
        with _locked(self.ledger_path):
            return len(_read(self.ledger_path))

    @property
    def remaining(self) -> int:
        return self.cap - self.spent

    def charge(self, *, method: str, host: str, path: str) -> dict:
        """Durably reserve one request **before** it is sent.

        Charged up front on purpose: a timeout or a 429 consumed provider
        quota just as surely as a 200, and charging on success would let a
        retry loop spend without bound. The whole check-and-append runs
        under the exclusive lock, so the cap holds across processes.
        """
        entry = {
            "id": uuid4().hex,
            "seq": 0,
            "at": datetime.now(tz=UTC).isoformat(),
            "method": method,
            "host": host,
            "path": path,
            "outcome": "PENDING",
        }
        with _locked(self.ledger_path):
            rows = _read(self.ledger_path)
            if len(rows) >= self.cap:
                raise BudgetExhausted(
                    f"outbound request budget exhausted: {len(rows)}/{self.cap} "
                    "spent; no further provider request is permitted"
                )
            entry["seq"] = len(rows) + 1
            rows.append(dict(entry))
            _write(self.ledger_path, rows)
        self.entries.append(entry)
        return entry

    def settle(self, entry: dict, outcome: str) -> None:
        """Record how a reserved request ended. Never changes the count."""
        entry["outcome"] = outcome
        with _locked(self.ledger_path):
            rows = _read(self.ledger_path)
            for row in rows:
                if row.get("id") == entry["id"]:
                    row["outcome"] = outcome
                    break
            _write(self.ledger_path, rows)


class CountingTransport(httpx.BaseTransport):
    """Wraps the real transport so every attempt is reserved and recorded.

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
        except BaseException as exc:
            # The class name only. A provider exception message can quote
            # the full request URL, and therefore the key.
            self._budget.settle(entry, f"EXCEPTION {type(exc).__name__}")
            raise
        self._budget.settle(entry, f"HTTP {response.status_code}")
        return response

    def close(self) -> None:
        self._inner.close()


# =====================================================================
# database target: classify the host, then verify the instance
# =====================================================================


class TargetClass:
    DISPOSABLE_LOCAL = "DISPOSABLE_LOCAL"
    PROTECTED_REMOTE = "PROTECTED_REMOTE"
    UNKNOWN = "UNKNOWN"


#: Hosts a disposable smoke instance may live on. Everything else is
#: refused, so a new managed provider is protected by default rather than
#: needing to be added to a blocklist first. **A pass here is necessary and
#: not sufficient** -- see `verify_disposable_instance`.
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
    """First gate: refuse a non-local host. Returns the host.

    This is **not** sufficient on its own and must always be followed by
    `verify_disposable_instance()`: `127.0.0.1:5432` is exactly what an SSH
    tunnel, a `pgbouncer` or a cloud SQL proxy forwarding to a managed
    production database looks like from inside the process.
    """
    classification, host = classify_database_target(url)
    if classification != TargetClass.DISPOSABLE_LOCAL:
        raise DatabaseTargetRefused(
            f"refusing to run the A11E smoke against a {classification} "
            f"database host ({host}): only a disposable local instance is "
            "permitted. No provider request and no write was made."
        )
    return host


@dataclass(frozen=True)
class InstanceProbe:
    """The facts gathered about a candidate instance.

    Separated from the SQL so every verdict below is unit-testable without
    a server, including the ones a real instance cannot easily be made to
    exhibit.
    """

    #: Count of `neon.*` GUCs. A managed Neon endpoint exposes these; a
    #: plain PostgreSQL container has none. A positive identification of a
    #: managed provider on the other end of a local-looking socket.
    managed_settings: int
    #: Whether the operator has stamped this instance as disposable.
    marker_present: bool
    #: Rows found in accepted production stores. A freshly migrated
    #: disposable instance has none; a production database has many.
    production_rows: int
    #: `current_database()`, for the report. Never a connection string.
    database_name: str = ""
    #: The provisioning token this server was **started** with, or `None`
    #: when it was not started with one at all. The disposable-instance
    #: identity: see `INSTANCE_TOKEN_GUC`.
    instance_token: str | None = None
    #: The cluster's own `system_identifier`, which differs between any two
    #: separately initialised instances. Reported so two runs can be shown
    #: to have used the same ephemeral cluster, or not.
    system_identifier: str = ""
    #: Set when the probe itself failed. Any failure is fatal.
    error: str | None = None


#: Accepted production stores. Their *presence* is expected -- the smoke
#: instance is migrated -- but real rows in them mean this is not a
#: throwaway database.
_PRODUCTION_STORES = ("analysis_history", "signal_journal")


def _table_exists(conn, table: str) -> bool:
    return bool(
        conn.exec_driver_sql(
            "select count(*) from information_schema.tables "
            "where table_schema = 'public' and table_name = %(t)s",
            {"t": table},
        ).scalar()
    )


def probe_instance(conn) -> InstanceProbe:
    """Gather the verification facts. Any failure fails closed."""
    try:
        managed = conn.exec_driver_sql(
            "select count(*) from pg_settings where name like 'neon.%%'"
        ).scalar()
        name = conn.exec_driver_sql("select current_database()").scalar()
        marker = False
        if _table_exists(conn, MARKER_TABLE):
            marker = bool(
                conn.exec_driver_sql(f"select count(*) from {MARKER_TABLE}").scalar()
            )
        rows = 0
        for table in _PRODUCTION_STORES:
            if _table_exists(conn, table):
                rows += int(
                    conn.exec_driver_sql(f"select count(*) from {table}").scalar() or 0
                )
        token = conn.exec_driver_sql(
            f"select current_setting('{INSTANCE_TOKEN_GUC}', true)"
        ).scalar()
        system_id = conn.exec_driver_sql(
            "select system_identifier from pg_control_system()"
        ).scalar()
        return InstanceProbe(
            managed_settings=int(managed or 0),
            marker_present=marker,
            production_rows=rows,
            database_name=str(name or ""),
            instance_token=token or None,
            system_identifier=str(system_id or ""),
        )
    except Exception as exc:
        return InstanceProbe(
            managed_settings=0,
            marker_present=False,
            production_rows=0,
            error=type(exc).__name__,
        )


def _require_instance_identity(probe: InstanceProbe, expected_token: str | None) -> None:
    """The disposable-instance identity check, required by every gate.

    Emptiness and the absence of managed-provider settings are **not**
    sufficient: a freshly provisioned but otherwise ordinary production
    database, reached through a port forward or an SSH tunnel, satisfies
    both and would previously have been stamped and used. The only fact
    that distinguishes the operator's own ephemeral instance is one it
    must have been **launched** with, which nothing reachable over the
    connection can retrofit.
    """
    if not expected_token or len(expected_token) < MIN_TOKEN_LENGTH:
        raise DatabaseTargetRefused(
            "no usable disposable-instance token was supplied (expected at "
            f"least {MIN_TOKEN_LENGTH} characters in "
            "VSIGNAL_SMOKE_INSTANCE_TOKEN). Provision an ephemeral instance "
            f"with `-c {INSTANCE_TOKEN_GUC}=<token>` and supply the same "
            "token. No provider request and no write was made."
        )
    if probe.instance_token is None:
        raise DatabaseTargetRefused(
            f"this server was not started with {INSTANCE_TOKEN_GUC}, so it is "
            "not the ephemeral instance this run provisioned. An empty, "
            "non-managed database behind a local address is still not a "
            "disposable one. No provider request and no write was made."
        )
    if not secrets.compare_digest(probe.instance_token, expected_token):
        raise DatabaseTargetRefused(
            "the instance identity does not match the one this run "
            f"provisioned (expected fingerprint {token_fingerprint(expected_token)}, "
            f"found {token_fingerprint(probe.instance_token)}). No provider "
            "request and no write was made."
        )


def verify_disposable_instance(
    probe: InstanceProbe, *, expected_token: str | None
) -> None:
    """Second gate: the instance itself must prove it is disposable.

    A local hostname proves nothing about what answers on the socket, so
    several independent facts are required and every one fails closed:

    * the probe must have succeeded at all;
    * the server must present the **provisioning token it was started
      with**, matching the one supplied out of band -- the identity proof,
      and the only check an empty non-managed production database behind a
      tunnel cannot satisfy;
    * the server must expose **no** managed-provider settings, which
      positively identifies a tunnelled Neon endpoint;
    * the operator must have **stamped** the instance with a marker table
      that no migration creates;
    * the accepted production stores must be **empty**, so even a stamped
      database that holds real history is refused.
    """
    if probe.error is not None:
        raise DatabaseTargetRefused(
            f"could not verify the database instance ({probe.error}); "
            "refusing to proceed. No provider request and no write was made."
        )
    _require_instance_identity(probe, expected_token)
    if probe.managed_settings > 0:
        raise DatabaseTargetRefused(
            "the instance behind this local address exposes managed-provider "
            "settings, so it is not a disposable local database -- a local "
            "address can be a tunnel. No provider request and no write was "
            "made."
        )
    if not probe.marker_present:
        raise DatabaseTargetRefused(
            f"this instance is not stamped as disposable (no non-empty "
            f"{MARKER_TABLE!r}). Stamp a throwaway instance with the "
            "operator's `init-marker` step; a local address alone is not "
            "evidence. No provider request and no write was made."
        )
    if probe.production_rows > 0:
        raise DatabaseTargetRefused(
            f"this instance holds {probe.production_rows} rows in accepted "
            "production stores, so it is not a throwaway database. No "
            "provider request and no write was made."
        )


def stamp_disposable_marker(conn, *, expected_token: str | None) -> None:
    """Stamp an instance as disposable, refusing anything unverified.

    Run once by the operator against the ephemeral instance it just
    provisioned. **The identity proof is checked before anything is
    created**, so the marker can never be written onto a database that
    could not present the provisioning token -- previously an empty,
    non-managed production instance behind a local forward satisfied every
    predicate and would have been stamped.
    """
    probe = probe_instance(conn)
    if probe.error is not None:
        raise DatabaseTargetRefused(f"cannot stamp: probe failed ({probe.error})")
    _require_instance_identity(probe, expected_token)
    if probe.managed_settings > 0:
        raise DatabaseTargetRefused(
            "refusing to stamp: this instance exposes managed-provider settings"
        )
    if probe.production_rows > 0:
        raise DatabaseTargetRefused(
            "refusing to stamp: this instance holds accepted production rows"
        )
    conn.exec_driver_sql(
        f"create table if not exists {MARKER_TABLE} "
        "(stamped_at timestamptz not null default now())"
    )
    conn.exec_driver_sql(f"insert into {MARKER_TABLE} default values")
