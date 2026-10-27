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
import shutil
import subprocess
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
    "APPROVED_IMAGE_PREFIXES",
    "DISPOSABLE_LABEL",
    "INSTANCE_TOKEN_GUC",
    "ContainerProvenance",
    "classify_database_target",
    "inspect_container",
    "probe_instance",
    "token_fingerprint",
    "require_local_docker_context",
    "require_loopback_endpoint",
    "require_provisioned_container",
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

#: A custom configuration parameter the operator may pass at provisioning
#: time, e.g. `docker run ... postgres:16-alpine -c a11e.instance_token=X`.
#:
#: **This is a correlation field only. It is NOT an identity proof, and
#: D190 was wrong to treat it as one.** PostgreSQL accepts two-part custom
#: configuration placeholders, and a *client* can supply them with `SET`,
#: `set_config()` or libpq connection options including `PGOPTIONS` -- so
#: `current_setting()` returning the expected value proves only that
#: somebody, possibly the connecting client itself, set it. Reproduced
#: against a token-less PostgreSQL 16 container in D191: the D190 gate
#: accepted a server that had never been launched with the parameter.
#:
#: It is retained because, when both sides present a value, a mismatch is
#: still a cheap signal that the run is pointed somewhere unexpected. The
#: identity proof is `verify_container_provenance()`.
INSTANCE_TOKEN_GUC = "a11e.instance_token"

#: The label the operator's ephemeral container must carry. Checked
#: through the Docker Engine, out of band from the database connection, so
#: no amount of client-controlled SQL can forge it.
DISPOSABLE_LABEL = "com.vsignal.a11e.disposable"

#: Images an A11E smoke instance may run. A proxy or tunnel container --
#: `socat`, `pgbouncer`, `cloud-sql-proxy`, an SSH image -- is refused
#: here, so "a container publishing 5432" is not enough to pass.
APPROVED_IMAGE_PREFIXES = ("postgres:",)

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


#: The **only** endpoint an A11E smoke URL may name.
#:
#: Deliberately one literal address rather than a family of local-looking
#: names. A name resolves, and what it resolves to is not what the Docker
#: daemon published: `other.test:55010` and `db.localhost:55010` both
#: looked local and both passed the earlier host check, while the
#: connection went wherever the resolver sent it -- and the container gate
#: compared only the *port*, so an approved container publishing
#: `127.0.0.1:55010` authorized a connection that never reached it.
#: Matching a literal address against Docker's published host IP closes
#: that, and `::1` is excluded too so there is no address-family
#: ambiguity to reason about.
LOOPBACK_HOST = "127.0.0.1"

#: Hosts the general classifier still treats as local. Used only for
#: reporting; the operator's gate is `require_loopback_endpoint`.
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


def require_loopback_endpoint(url: str) -> tuple[str, int]:
    """First gate: the URL must name `127.0.0.1` and an explicit port.

    Returns `(host, port)` for the container gate to match against
    Docker's published binding. A hostname -- even a local-looking one
    like `db.localhost` or `other.test` -- is refused, because the gate
    that follows compares a **literal address**, and a name would let the
    resolver choose a different destination than the one Docker published.

    This is **not** sufficient on its own: `127.0.0.1:5432` is exactly
    what an SSH tunnel, a `pgbouncer` or a cloud SQL proxy forwarding to a
    managed production database looks like from inside the process, which
    is why `require_provisioned_container()` must follow.
    """
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").strip().lower()
        port = parts.port
    except ValueError:
        raise DatabaseTargetRefused(
            "the smoke database URL could not be parsed; refusing to "
            "proceed. No provider request and no write was made."
        ) from None
    if host != LOOPBACK_HOST:
        raise DatabaseTargetRefused(
            f"the A11E smoke URL must name the literal address "
            f"{LOOPBACK_HOST}, not {host or '<none>'!r}. A hostname resolves, "
            "and what it resolves to need not be the container Docker "
            "published -- a matching port is not a matching destination. No "
            "provider request and no write was made."
        )
    if port is None:
        raise DatabaseTargetRefused(
            "the A11E smoke URL must name an explicit port, so it can be "
            "matched against the container's published binding. No provider "
            "request and no write was made."
        )
    test_url = (os.environ.get("VSIGNAL_TEST_DATABASE_URL") or "").strip()
    if test_url:
        test_parts = urlsplit(test_url)
        if (test_parts.hostname or "").strip().lower() == host and (
            test_parts.port == port
        ):
            raise DatabaseTargetRefused(
                "this endpoint is also VSIGNAL_TEST_DATABASE_URL. The "
                "forward-tracking test fixtures truncate the forward stores "
                "between tests, so running the suite against the live smoke "
                "instance destroys the very evidence the run exists to "
                "produce -- which is exactly what happened once. Point the "
                "smoke at its own container. No provider request and no "
                "write was made."
            )
    return host, port


def require_local_docker_context(env: dict | None = None) -> str:
    """Refuse a remote Docker daemon. Returns the endpoint scheme.

    Container metadata only identifies a container **on this machine** if
    the daemon answering is on this machine. A remote endpoint would
    happily describe a container, with a published port, that has nothing
    to do with the `127.0.0.1` socket this process then connects to.

    **The effective endpoint is resolved by Docker itself**, not by this
    function reasoning about precedence. The previous version returned
    early and trusted a `DOCKER_HOST` that looked like a unix socket,
    which `DOCKER_CONTEXT` can override -- so a remote context alongside
    a local `DOCKER_HOST` passed the check while `docker inspect` talked
    to the remote daemon. Asking `docker context inspect` with the same
    environment makes the value checked here the value `docker inspect`
    will use, whatever the precedence rules are.

    And when both variables are set, this **refuses outright** rather than
    resolving the conflict: Docker documents `DOCKER_CONTEXT` as
    overriding `DOCKER_HOST`, yet the CLI observed here reported
    `DOCKER_HOST` winning. That disagreement is version-dependent, and a
    gate whose correctness depends on guessing which one wins is not a
    gate. An unreadable context fails closed too.
    """
    environ = dict(os.environ if env is None else env)
    docker_host = (environ.get("DOCKER_HOST") or "").strip()
    docker_context = (environ.get("DOCKER_CONTEXT") or "").strip()
    if docker_host and docker_context:
        raise DatabaseTargetRefused(
            "DOCKER_HOST and DOCKER_CONTEXT are both set, and their "
            "precedence is documented one way and observed another, so the "
            "effective daemon is ambiguous. Unset one. No database "
            "connection, no write and no provider request was made."
        )
    binary = shutil.which("docker")
    if binary is None:
        raise DatabaseTargetRefused(
            "Docker is not available, so container provenance cannot be "
            "verified. No database connection, no write and no provider "
            "request was made."
        )
    try:
        result = subprocess.run(
            [binary, "context", "inspect", "--format",
             "{{.Endpoints.docker.Host}}"],
            capture_output=True, text=True, timeout=10.0,
            # The same environment `docker inspect` will run under, so the
            # endpoint validated here is the endpoint actually used.
            env={**os.environ, **environ} if env is not None else None,
        )
    except subprocess.SubprocessError as exc:
        raise DatabaseTargetRefused(
            f"could not read the Docker context ({type(exc).__name__}); "
            "refusing to proceed. No database connection, no write and no "
            "provider request was made."
        ) from None
    endpoint = (result.stdout or "").strip()
    if result.returncode != 0 or not endpoint:
        raise DatabaseTargetRefused(
            "could not read the Docker context endpoint; refusing to "
            "proceed. No database connection, no write and no provider "
            "request was made."
        )
    if not endpoint.startswith("unix://"):
        raise DatabaseTargetRefused(
            "the active Docker context is not a local unix socket, so "
            "container metadata cannot identify a container on this "
            "machine. No database connection, no write and no provider "
            "request was made."
        )
    return "unix"


@dataclass(frozen=True)
class ContainerProvenance:
    """What the Docker Engine says about the operator's own container.

    Gathered **out of band from the database connection**, which is the
    whole point: every fact here comes from the local Docker daemon, not
    from SQL, so nothing a client can `SET` and nothing a tunnelled server
    can answer has any influence on it.
    """

    reference: str
    container_id: str = ""
    name: str = ""
    image: str = ""
    running: bool = False
    disposable_label: str | None = None
    #: Host ports published for the container's PostgreSQL port, as
    #: `(host_ip, host_port)` pairs.
    published: tuple[tuple[str, str], ...] = ()
    #: Set when Docker could not be consulted at all. Fatal.
    error: str | None = None


def inspect_container(reference: str, *, timeout: float = 10.0) -> ContainerProvenance:
    """Ask the local Docker daemon about one container. Fails closed.

    Any failure -- no `docker` binary, no daemon, no such container,
    unparseable output, a timeout -- yields an `error`, and
    `verify_container_provenance()` refuses on it. Unverifiable provenance
    is never treated as acceptable provenance.
    """
    if not reference:
        return ContainerProvenance(reference="", error="NoContainerReference")
    binary = shutil.which("docker")
    if binary is None:
        return ContainerProvenance(reference=reference, error="DockerNotAvailable")
    try:
        result = subprocess.run(
            [binary, "inspect", reference],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.SubprocessError as exc:
        return ContainerProvenance(reference=reference, error=type(exc).__name__)
    if result.returncode != 0:
        # The daemon's message can name unrelated containers; only the
        # fact of failure is recorded.
        return ContainerProvenance(reference=reference, error="InspectFailed")
    try:
        payload = json.loads(result.stdout)
        if not isinstance(payload, list) or not payload:
            return ContainerProvenance(reference=reference, error="EmptyInspect")
        spec = payload[0]
        config = spec.get("Config") or {}
        labels = config.get("Labels") or {}
        ports = ((spec.get("NetworkSettings") or {}).get("Ports") or {})
        bindings = ports.get("5432/tcp") or []
        published = tuple(
            (str(b.get("HostIp", "")), str(b.get("HostPort", "")))
            for b in bindings
            if isinstance(b, dict)
        )
        return ContainerProvenance(
            reference=reference,
            container_id=str(spec.get("Id", "")),
            name=str(spec.get("Name", "")).lstrip("/"),
            image=str(config.get("Image", "")),
            running=bool((spec.get("State") or {}).get("Running")),
            disposable_label=labels.get(DISPOSABLE_LABEL),
            published=published,
        )
    except (ValueError, AttributeError, TypeError) as exc:
        return ContainerProvenance(reference=reference, error=type(exc).__name__)


def verify_container_provenance(
    provenance: ContainerProvenance,
    *,
    expected_host: str = LOOPBACK_HOST,
    expected_port: int | None,
) -> None:
    """The identity proof: this database is the container we provisioned.

    Five facts, all from the Docker daemon and none of them influenced by
    anything the database says:

    * Docker was reachable and the named container exists;
    * it is **running**, so a stopped container cannot lend its identity to
      whatever now holds its old port;
    * it carries the A11E **disposable label**, which an unrelated
      container will not have;
    * it runs an **approved PostgreSQL image**, so a `socat`, `pgbouncer`
      or SSH tunnel container publishing 5432 is refused;
    * it **publishes the exact `host:port` endpoint** the smoke URL
      targets. Matching the port alone was not enough: an approved
      container publishing `127.0.0.1:55010` authorized a URL naming
      `other.test:55010`, which the resolver could send anywhere. The host
      IP must match literally, so a wildcard bind (`0.0.0.0`, `::`) is
      refused as well -- it is reachable from other interfaces and does
      not pin the destination.
    """
    if provenance.error is not None:
        raise DatabaseTargetRefused(
            f"could not verify container provenance through Docker "
            f"({provenance.error}); refusing to proceed. Unverifiable "
            "provenance is not acceptable provenance. No database "
            "connection, no write and no provider request was made."
        )
    if not provenance.running:
        raise DatabaseTargetRefused(
            f"container {provenance.reference!r} is not running, so it is not "
            "serving this port; whatever answers there is something else. No "
            "database connection, no write and no provider request was made."
        )
    if (provenance.disposable_label or "").strip().lower() != "true":
        raise DatabaseTargetRefused(
            f"container {provenance.reference!r} does not carry "
            f"{DISPOSABLE_LABEL}=true, so it was not provisioned as an A11E "
            "disposable instance. No database connection, no write and no "
            "provider request was made."
        )
    if not provenance.image.startswith(APPROVED_IMAGE_PREFIXES):
        raise DatabaseTargetRefused(
            f"container {provenance.reference!r} runs image "
            f"{provenance.image!r}, which is not an approved PostgreSQL "
            "image -- a proxy or tunnel container publishing 5432 is not a "
            "disposable database. No database connection, no write and no "
            "provider request was made."
        )
    if expected_port is None:
        raise DatabaseTargetRefused(
            "the smoke database URL names no port, so it cannot be matched "
            "against the container's published binding. No database "
            "connection, no write and no provider request was made."
        )
    wanted = (expected_host, str(expected_port))
    if wanted not in provenance.published:
        published = sorted(f"{host}:{port}" for host, port in provenance.published)
        raise DatabaseTargetRefused(
            f"container {provenance.reference!r} does not publish "
            f"{expected_host}:{expected_port} (published: "
            f"{published or 'nothing'}), so the smoke URL does not reach "
            "this container. A wildcard bind is refused too: it is "
            "reachable from other interfaces and does not pin the "
            "destination. Publish with "
            f"`-p {expected_host}:{expected_port}:5432`. No database "
            "connection, no write and no provider request was made."
        )


def require_provisioned_container(url: str, reference: str) -> ContainerProvenance:
    """Run the full identity gate for `url`. Returns verified provenance.

    Called **before the first database connection**, so a refusal costs no
    connection, no write and no provider request. Three steps, each
    failing closed: the URL must be a literal loopback endpoint, the
    Docker daemon must be local, and the container must publish exactly
    that endpoint.
    """
    host, port = require_loopback_endpoint(url)
    require_local_docker_context()
    provenance = inspect_container(reference)
    verify_container_provenance(
        provenance, expected_host=host, expected_port=port
    )
    return provenance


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


def _correlate_instance_token(
    probe: InstanceProbe, expected_token: str | None
) -> None:
    """A supplementary correlation check. **Not** the identity proof.

    D190 treated a matching `current_setting()` as proof that the server
    had been launched by this run. That was wrong: a client can supply a
    two-part custom parameter itself through `SET`, `set_config()` or
    `PGOPTIONS`, so the value proves only that *somebody* set it. The
    identity proof is `verify_container_provenance()`, which consults the
    Docker daemon instead of asking the database about itself.

    What remains useful is the negative case: when the operator supplies a
    token **and** the server reports one, a mismatch means the run is
    pointed somewhere unexpected and is worth refusing. Absence on either
    side is not fatal, and presence is never sufficient.
    """
    if not expected_token or probe.instance_token is None:
        return
    if not secrets.compare_digest(probe.instance_token, expected_token):
        raise DatabaseTargetRefused(
            "the instance correlation token does not match the one this run "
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

    **The identity proof is not here.** It is
    `verify_container_provenance()`, which must already have passed: these
    are in-database defences layered behind it, and D190's mistake was
    asking the database to vouch for itself. The checks are:

    * the probe must have succeeded at all;
    * any correlation token present on both sides must match;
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
    _correlate_instance_token(probe, expected_token)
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
    provisioned. The caller must already have passed
    `require_provisioned_container()`, which is what actually establishes
    that this database *is* that container; the checks here are the
    in-database defences layered behind it.
    """
    probe = probe_instance(conn)
    if probe.error is not None:
        raise DatabaseTargetRefused(f"cannot stamp: probe failed ({probe.error})")
    _correlate_instance_token(probe, expected_token)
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
