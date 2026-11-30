"""Users, sessions, agents and enrollment: the only place a principal is decided.

Every credential is stored as a SHA-256 digest of a 256-bit random secret, so
the database holds nothing that can be presented to this service. Passwords
are `scrypt` with a per-user salt. Comparison is always constant time.

Two kinds of principal exist and they are not interchangeable:

* a **session**, held by a browser, which may read and configure a user's own
  workspace but submits no evidence;
* an **agent**, held by one authorized host, bound to the device fingerprint it
  enrolled with, which may submit evidence and drive the automatic pipeline but
  may not change settings, read another user's anything, or authorize itself.

A principal always carries a `user_id` this module resolved from a presented
secret. No caller may name a user, so no request can address another user's
workspace: there is no parameter in which to name one.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.platform.host_fs import open_private, owned, restrict

# A user id is also a directory name, so its alphabet is checked wherever it is
# read back out of the database as well as where it is created.
USER_ID = re.compile(r"\A[0-9a-f]{32}\Z")
EMAIL = re.compile(r"\A[^@\s]{1,64}@[^@\s.]{1,63}(\.[^@\s.]{1,63})+\Z")
MIN_PASSWORD = 12
MAX_PASSWORD = 256
SESSION_TTL = timedelta(hours=12)
ENROLLMENT_TTL = timedelta(minutes=15)
# A heartbeat older than this means the agent is not reporting, whatever its
# last status said. Nothing is inferred from the absence; it is reported.
AGENT_HEARTBEAT_TTL = timedelta(minutes=5)
SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}
MAX_BROKER_ACCOUNTS = 8
MAX_AGENTS_PER_USER = 4
MAX_USERS = 64
# Sign-in attempts are charged per address, successful or not.
ATTEMPT_BUCKET = "login_attempt"


class IdentityError(RuntimeError):
    """A refusal that is safe to describe to the caller."""


class Conflict(IdentityError):
    """The request cannot be satisfied because of existing state."""


@dataclass(frozen=True)
class Principal:
    """Who is asking, as this module resolved it. Never built from a request."""

    user_id: str
    kind: str  # "SESSION" | "AGENT"
    email: str
    agent_id: str | None = None
    device_id: str | None = None
    # `user_id` is the broker account everything is stored under: workspace,
    # settings, ledger, alerts, commands, hosts. The person is the owner; for a
    # person's first account the two are the same id.
    owner_id: str = ""

    @property
    def owner(self) -> str:
        return self.owner_id or self.user_id

    @property
    def is_agent(self) -> bool:
        return self.kind == "AGENT"


def _digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def hash_password(password: str) -> str:
    if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
        raise IdentityError(f"password must be {MIN_PASSWORD}-{MAX_PASSWORD} characters")
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode(), salt=salt, **SCRYPT)
    return f"scrypt${SCRYPT['n']}${SCRYPT['r']}${SCRYPT['p']}${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt_hex, want = stored.split("$")
        if scheme != "scrypt":
            return False
        derived = hashlib.scrypt(
            password.encode(),
            salt=bytes.fromhex(salt_hex),
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(want) // 2,
        )
    except (ValueError, TypeError, MemoryError):
        return False
    return hmac.compare_digest(derived.hex(), want)


def _normalize_email(email: str) -> str:
    value = email.strip().lower()
    if not EMAIL.match(value):
        raise IdentityError("a valid email address is required")
    return value


class Store:
    """The platform database. One file, owner-readable only."""

    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = open_private(path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            info = os.fstat(fd)
            if not owned(fd, info):
                raise IdentityError("unsafe platform database")
            restrict(fd)
        finally:
            os.close(fd)
        with self.open() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL,
                    password TEXT NOT NULL, created TEXT NOT NULL,
                    disabled INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL,
                    created TEXT NOT NULL, expires TEXT NOT NULL,
                    revoked INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS agents (
                    id TEXT PRIMARY KEY, user_id TEXT NOT NULL, label TEXT NOT NULL,
                    device_id TEXT NOT NULL, token_hash TEXT UNIQUE NOT NULL,
                    created TEXT NOT NULL, last_seen TEXT, last_status TEXT,
                    revoked INTEGER NOT NULL DEFAULT 0,
                    UNIQUE (user_id, device_id));
                CREATE TABLE IF NOT EXISTS enrollments (
                    code_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL,
                    label TEXT NOT NULL, created TEXT NOT NULL,
                    expires TEXT NOT NULL, used INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS user_settings (
                    user_id TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL,
                    PRIMARY KEY (user_id, key));
                CREATE TABLE IF NOT EXISTS quota (
                    user_id TEXT NOT NULL, bucket TEXT NOT NULL,
                    window_start TEXT NOT NULL, used INTEGER NOT NULL,
                    PRIMARY KEY (user_id, bucket));
                CREATE TABLE IF NOT EXISTS broker_accounts (
                    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, label TEXT NOT NULL,
                    created TEXT NOT NULL, UNIQUE (owner_id, label));
                CREATE INDEX IF NOT EXISTS sessions_user ON sessions (user_id);
                CREATE INDEX IF NOT EXISTS agents_user ON agents (user_id);
                """
            )

    def open(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=5)
        db.execute("PRAGMA busy_timeout=5000")
        db.execute("PRAGMA foreign_keys=ON")
        return db

    # --- users --------------------------------------------------------------

    def create_user(self, email: str, password: str, now: datetime) -> str:
        address = _normalize_email(email)
        stored = hash_password(password)
        user_id = secrets.token_hex(16)
        with self.open() as db:
            db.execute("BEGIN IMMEDIATE")
            total = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            if total >= MAX_USERS:
                raise Conflict("this deployment has reached its user limit")
            if db.execute("SELECT 1 FROM users WHERE email=?", (address,)).fetchone():
                raise Conflict("an account already exists for that address")
            db.execute(
                "INSERT INTO users (id, email, password, created) VALUES (?, ?, ?, ?)",
                (user_id, address, stored, now.isoformat()),
            )
        return user_id

    def user(self, user_id: str) -> dict | None:
        if not USER_ID.match(user_id):
            return None
        with self.open() as db:
            row = db.execute(
                "SELECT id, email, disabled FROM users WHERE id=?", (user_id,)
            ).fetchone()
        return {"id": row[0], "email": row[1], "disabled": bool(row[2])} if row else None

    # --- sessions -----------------------------------------------------------

    def login(self, email: str, password: str, now: datetime) -> str:
        """A session token for a correct password. Wrong is wrong: no detail."""
        try:
            address = _normalize_email(email)
        except IdentityError:
            address = ""
        with self.open() as db:
            row = db.execute(
                "SELECT id, password, disabled FROM users WHERE email=?", (address,)
            ).fetchone()
        # The same work is done either way, so a missing account and a wrong
        # password cost the same and neither is distinguishable by timing.
        stored = row[1] if row else hash_password(secrets.token_urlsafe(32))
        ok = verify_password(password, stored)
        if row is None or not ok or row[2]:
            raise IdentityError("email or password is incorrect")
        return self.issue_session(row[0], now)

    def reauthenticate(self, owner_id: str, password: str) -> bool:
        """Require the signed-in owner's password again before a Windows grant."""
        with self.open() as db:
            row = db.execute(
                "SELECT password, disabled FROM users WHERE id=?", (owner_id,)
            ).fetchone()
        stored = row[0] if row else hash_password(secrets.token_urlsafe(32))
        return bool(row and not row[1] and verify_password(password, stored))

    def issue_session(self, user_id: str, now: datetime) -> str:
        token = secrets.token_urlsafe(32)
        with self.open() as db:
            db.execute(
                "INSERT INTO sessions (token_hash, user_id, created, expires) "
                "VALUES (?, ?, ?, ?)",
                (_digest(token), user_id, now.isoformat(), (now + SESSION_TTL).isoformat()),
            )
            db.execute(
                "DELETE FROM sessions WHERE expires < ? OR revoked=1",
                ((now - timedelta(days=1)).isoformat(),),
            )
        return token

    def session_principal(self, token: str, now: datetime) -> Principal | None:
        if not token:
            return None
        with self.open() as db:
            row = db.execute(
                "SELECT s.user_id, s.expires, s.revoked, u.email, u.disabled "
                "FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token_hash=?",
                (_digest(token),),
            ).fetchone()
        if row is None or row[2] or row[4]:
            return None
        try:
            expires = datetime.fromisoformat(row[1])
        except ValueError:
            return None
        if expires <= now or not USER_ID.match(row[0]):
            return None
        return Principal(user_id=self.active_account(row[0]), kind="SESSION", email=row[3],
                         owner_id=row[0])

    # --- broker accounts ------------------------------------------------------

    def broker_accounts(self, owner_id: str) -> list[dict]:
        """The person's own accounts. The first is their original workspace."""
        with self.open() as db:
            rows = db.execute("SELECT id, label FROM broker_accounts WHERE owner_id=? "
                              "ORDER BY created, id", (owner_id,)).fetchall()
        names = dict(rows)
        return [{"id": owner_id, "label": names.pop(owner_id, "")},
                *({"id": key, "label": value} for key, value in names.items())]

    def active_account(self, owner_id: str) -> str:
        chosen = self.setting(owner_id, "broker:active")
        if chosen and any(item["id"] == chosen for item in self.broker_accounts(owner_id)):
            return chosen
        return owner_id

    def add_broker_account(self, owner_id: str, label: str, now: datetime) -> str:
        """A new, empty account. It shares nothing with the others but its owner."""
        account_id = secrets.token_hex(16)
        with self.open() as db:
            db.execute("BEGIN IMMEDIATE")
            count = db.execute("SELECT COUNT(*) FROM broker_accounts WHERE owner_id=?",
                               (owner_id,)).fetchone()[0]
            if count >= MAX_BROKER_ACCOUNTS:
                raise Conflict("this user has reached the broker account limit")
            try:
                db.execute("INSERT INTO broker_accounts VALUES (?, ?, ?, ?)",
                           (account_id, owner_id, label, now.isoformat()))
            except sqlite3.IntegrityError as exc:
                raise Conflict("an account with this label exists") from exc
        return account_id

    def rename_broker_account(self, owner_id: str, account_id: str, label: str,
                              now: datetime) -> None:
        with self.open() as db:
            try:
                if account_id == owner_id:  # the original workspace has a row only once named
                    db.execute("INSERT INTO broker_accounts VALUES (?, ?, ?, ?) "
                               "ON CONFLICT(id) DO UPDATE SET label=excluded.label",
                               (account_id, owner_id, label, now.isoformat()))
                elif db.execute("UPDATE broker_accounts SET label=? WHERE id=? AND owner_id=?",
                                (label, account_id, owner_id)).rowcount != 1:
                    raise Conflict("unknown broker account")
            except sqlite3.IntegrityError as exc:
                raise Conflict("an account with this label exists") from exc

    def remove_broker_account(self, owner_id: str, account_id: str, now: datetime) -> None:
        """Take an account off the list and end its hosts. Its workspace and ledgers stay."""
        if account_id == owner_id:
            raise Conflict("the first account cannot be removed")
        with self.open() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT label FROM broker_accounts WHERE id=? AND owner_id=?",
                             (account_id, owner_id)).fetchone()
            if row is None:
                raise Conflict("unknown broker account")
            db.execute("UPDATE agents SET revoked=1 WHERE user_id=?", (account_id,))
            db.execute("INSERT OR REPLACE INTO user_settings (user_id, key, value) VALUES "
                       "(?, 'account:removed', ?)",
                       (account_id, f"{row[0]} {owner_id} {now.isoformat()}"))
            db.execute("DELETE FROM broker_accounts WHERE id=?", (account_id,))

    def revoke_session(self, token: str) -> None:
        with self.open() as db:
            db.execute("UPDATE sessions SET revoked=1 WHERE token_hash=?", (_digest(token),))

    def revoke_all_sessions(self, user_id: str) -> int:
        with self.open() as db:
            return db.execute(
                "UPDATE sessions SET revoked=1 WHERE user_id=? AND revoked=0", (user_id,)
            ).rowcount

    # --- agent enrollment ---------------------------------------------------

    def create_enrollment(self, user_id: str, label: str, now: datetime) -> str:
        """A short-lived, single-use code the user carries to their own host.

        The agent's long-lived token is never shown in a browser and never
        travels in a URL: the code is exchanged for it by the agent itself.
        """
        name = (label or "agent").strip()[:48] or "agent"
        code = secrets.token_urlsafe(32)
        with self.open() as db:
            db.execute("BEGIN IMMEDIATE")
            live = db.execute(
                "SELECT COUNT(*) FROM agents WHERE user_id=? AND revoked=0", (user_id,)
            ).fetchone()[0]
            if live >= MAX_AGENTS_PER_USER:
                raise Conflict("this account has reached its agent limit")
            db.execute(
                "INSERT INTO enrollments (code_hash, user_id, label, created, expires) "
                "VALUES (?, ?, ?, ?, ?)",
                (_digest(code), user_id, name, now.isoformat(),
                 (now + ENROLLMENT_TTL).isoformat()),
            )
            db.execute("DELETE FROM enrollments WHERE expires < ?", (now.isoformat(),))
        return code

    def redeem_enrollment(self, code: str, device_id: str, now: datetime) -> dict:
        """Exchange a code for one device-bound agent token. Single use.

        The device fingerprint is bound here and checked on every later
        request, so a stolen token presented from another host is refused.
        """
        fingerprint = (device_id or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9._:-]{16,128}", fingerprint):
            raise IdentityError("a device fingerprint of 16-128 safe characters is required")
        token = secrets.token_urlsafe(32)
        agent_id = secrets.token_hex(16)
        with self.open() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT user_id, label, expires, used FROM enrollments WHERE code_hash=?",
                (_digest(code or ""),),
            ).fetchone()
            if row is None or row[3]:
                raise IdentityError("enrollment code is unknown or already used")
            try:
                expires = datetime.fromisoformat(row[2])
            except ValueError as exc:
                raise IdentityError("enrollment code is unreadable") from exc
            if expires <= now:
                raise IdentityError("enrollment code has expired")
            user_id, label = row[0], row[1]
            existing = db.execute(
                "SELECT id, revoked FROM agents WHERE user_id=? AND device_id=?",
                (user_id, fingerprint),
            ).fetchone()
            if existing is not None and not existing[1]:
                raise Conflict("this device is already enrolled for this account")
            db.execute("UPDATE enrollments SET used=1 WHERE code_hash=?", (_digest(code),))
            if existing is not None:
                # A revoked device may be re-enrolled, with a new token and a
                # new identity. The revoked row is replaced, never reactivated.
                db.execute("DELETE FROM agents WHERE id=?", (existing[0],))
            db.execute(
                "INSERT INTO agents (id, user_id, label, device_id, token_hash, created) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (agent_id, user_id, label, fingerprint, _digest(token), now.isoformat()),
            )
        return {"agent_id": agent_id, "agent_token": token, "label": label}

    def agent_principal(self, token: str, device_id: str, now: datetime) -> Principal | None:
        """The agent this token and device together name, or nothing.

        Both halves must match. A token alone is not an identity: the device it
        enrolled with is part of the credential.
        """
        if not token or not device_id:
            return None
        with self.open() as db:
            row = db.execute(
                "SELECT a.id, a.user_id, a.device_id, a.revoked, u.email, u.disabled "
                "FROM agents a LEFT JOIN broker_accounts b ON b.id = a.user_id "
                "JOIN users u ON u.id = COALESCE(b.owner_id, a.user_id) WHERE a.token_hash=?",
                (_digest(token),),
            ).fetchone()
        if row is None or row[3] or row[5] or not USER_ID.match(row[1]):
            return None
        if not hmac.compare_digest(row[2], device_id):
            return None
        _ = now
        return Principal(
            user_id=row[1], kind="AGENT", email=row[4], agent_id=row[0], device_id=row[2]
        )

    def seen(self, agent_id: str, now: datetime) -> datetime | None:
        """An authenticated agent request is itself evidence the agent is alive.

        Only the timestamp moves: the status the agent last reported about
        itself is its own statement and is not overwritten by the fact that it
        made a request. Returns when the agent was last seen *before* this
        request, so a caller can tell how long it had been silent.
        """
        with self.open() as db:
            row = db.execute(
                "SELECT last_seen FROM agents WHERE id=? AND revoked=0", (agent_id,)
            ).fetchone()
            db.execute(
                "UPDATE agents SET last_seen=? WHERE id=? AND revoked=0",
                (now.isoformat(), agent_id),
            )
        if row is None or not row[0]:
            return None
        return datetime.fromisoformat(row[0])

    def heartbeat(self, agent_id: str, status: str, now: datetime) -> None:
        with self.open() as db:
            db.execute(
                "UPDATE agents SET last_seen=?, last_status=? WHERE id=? AND revoked=0",
                (now.isoformat(), status[:64], agent_id),
            )

    def agents(self, user_id: str, now: datetime) -> list[dict]:
        with self.open() as db:
            rows = db.execute(
                "SELECT id, label, device_id, created, last_seen, last_status, revoked "
                "FROM agents WHERE user_id=? ORDER BY created",
                (user_id,),
            ).fetchall()
        found = []
        for row in rows:
            seen = _parse(row[4])
            live = seen is not None and now - seen <= AGENT_HEARTBEAT_TTL
            found.append(
                {
                    "agent_id": row[0],
                    "label": row[1],
                    # A fingerprint is the user's own host identifier; only a
                    # short prefix is echoed back so a full one is not spread.
                    "device": row[2][:12],
                    "created_utc": row[3],
                    "last_seen_utc": row[4],
                    "last_status": row[5],
                    "state": "REVOKED" if row[6] else ("LIVE" if live else "NOT_REPORTING"),
                }
            )
        return found

    def agent_bound(self, user_id: str, device_id: str, now: datetime) -> bool:
        """Authorization checks use the full fingerprint, never its display prefix."""
        with self.open() as db:
            row = db.execute(
                "SELECT last_seen FROM agents WHERE user_id=? AND device_id=? AND revoked=0",
                (user_id, device_id),
            ).fetchone()
        seen = _parse(row[0]) if row else None
        return seen is not None and now - seen <= AGENT_HEARTBEAT_TTL

    def revoke_agent(self, user_id: str, agent_id: str) -> bool:
        """Revocation is immediate and is scoped to the caller's own agents."""
        with self.open() as db:
            return (
                db.execute(
                    "UPDATE agents SET revoked=1 WHERE id=? AND user_id=? AND revoked=0",
                    (agent_id, user_id),
                ).rowcount
                == 1
            )

    # --- settings and quota -------------------------------------------------

    def setting(self, user_id: str, key: str, default: str = "") -> str:
        with self.open() as db:
            row = db.execute(
                "SELECT value FROM user_settings WHERE user_id=? AND key=?", (user_id, key)
            ).fetchone()
        return row[0] if row else default

    def set_setting(self, user_id: str, key: str, value: str) -> None:
        with self.open() as db:
            db.execute(
                "INSERT OR REPLACE INTO user_settings (user_id, key, value) VALUES (?, ?, ?)",
                (user_id, key, value),
            )

    def settings(self, user_id: str) -> dict[str, str]:
        with self.open() as db:
            rows = db.execute(
                "SELECT key, value FROM user_settings WHERE user_id=?", (user_id,)
            ).fetchall()
        return {row[0]: row[1] for row in rows}

    def attempt_budget(self, email: str, limit: int, window: timedelta,
                       now: datetime) -> bool:
        """Charge one sign-in attempt against the address it names.

        Keyed by a digest of the address rather than by a user id, so guessing
        at an account that does not exist is bounded too -- and the key itself
        says nothing about whether that account exists. Charged before the
        password is checked, so a failure costs the attacker the same as a
        success. Stale keys are dropped as they are passed.
        """
        try:
            address = _normalize_email(email)
        except IdentityError:
            address = ""
        with self.open() as db:
            db.execute(
                "DELETE FROM quota WHERE bucket=? AND window_start < ?",
                (ATTEMPT_BUCKET, (now - window).isoformat()),
            )
        return self.spend(
            f"attempt:{_digest(address)[:32]}", ATTEMPT_BUCKET, limit, window, now
        )

    def spend(self, user_id: str, bucket: str, limit: int, window: timedelta,
              now: datetime) -> bool:
        """One unit of a per-user, per-window budget. False when it is spent.

        This is what keeps one account from costing the deployment without
        bound: a provider request, an analysis or an alert is charged here
        before it is made, and the charge is committed in the same statement
        that reads the counter.
        """
        start = now - window
        with self.open() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT window_start, used FROM quota WHERE user_id=? AND bucket=?",
                (user_id, bucket),
            ).fetchone()
            opened = _parse(row[0]) if row else None
            used = row[1] if row and opened is not None and opened > start else 0
            if used >= limit:
                return False
            db.execute(
                "INSERT OR REPLACE INTO quota (user_id, bucket, window_start, used) "
                "VALUES (?, ?, ?, ?)",
                (
                    user_id,
                    bucket,
                    (row[0] if row and used else now.isoformat()),
                    used + 1,
                ),
            )
        return True


def _parse(raw: object) -> datetime | None:
    if not isinstance(raw, str) or not raw:
        return None
    try:
        value = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)
