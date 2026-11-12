"""Per-user smart alerts: a durable outbox, explicit opt-in, no silent sending.

An alert is a **record of something that happened**, written in the same pass
that observed it. Nothing here invents an event, and nothing is sent anywhere
unless the user has opted a channel in and the deployment has enabled outbound
delivery. The default channel records and does not send, so turning the feature
on costs nothing and leaks nothing.

Deduplication is a unique key per user: the same event observed twice — by a
retry, a restart or two timeframes — produces one row. A delivery that fails is
recorded as failed with its attempt count and its last error, and is never
retried silently inside a request.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol

# Every kind an alert may be, and the default severity each carries. A kind
# that is not listed here cannot be written: an unknown event is a bug, not a
# notification.
KINDS: dict[str, str] = {
    "SIGNAL_ELIGIBLE": "INFO",
    "MONITORING_DEGRADED": "WARNING",
    "MONITORING_STOPPED": "WARNING",
    "AGENT_NOT_REPORTING": "WARNING",
    "EXECUTION_FILLED": "INFO",
    "EXECUTION_REJECTED": "WARNING",
    "POSITION_CLOSED_TARGET": "INFO",
    "POSITION_CLOSED_STOP": "WARNING",
    "RISK_LIMIT_REACHED": "WARNING",
    "KILL_SWITCH_ENGAGED": "CRITICAL",
}
# Alert kinds a user may opt a channel into. "OUTBOX" is not opt-in: it is the
# record itself, and it never leaves the host.
OUTBOX = "OUTBOX"
MOBILE_SEND_AUTHORIZED = False
MOBILE_ID = re.compile(r"[A-Za-z0-9]{6,64}\Z")
RETENTION = timedelta(days=30)
MAX_LIST = 100
MOBILE_HOURLY_LIMIT = 10


class DeliveryFailed(RuntimeError):
    """A channel could not deliver. Recorded against the alert, never raised on."""


class Channel(Protocol):
    """How an opted-in alert reaches a user. Implementations may fail."""

    name: str

    def send(self, alert: dict) -> None:  # pragma: no cover - protocol
        ...


@dataclass(frozen=True)
class RecordOnlyChannel:
    """The default: the alert is already durable, and nothing is sent.

    This is what keeps push delivery disabled. Replacing it is a separate,
    explicit decision — not a side effect of enabling alerts.
    """

    name: str = OUTBOX

    def send(self, alert: dict) -> None:
        return None


def mobile_id_record(metaquotes_id: str) -> tuple[str, str]:
    """Store a salted fingerprint and a display suffix, never the handset ID."""
    if not MOBILE_ID.fullmatch(metaquotes_id):
        raise ValueError("invalid MetaQuotes ID")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(metaquotes_id.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}:{digest.hex()}", metaquotes_id[-4:]


def mobile_id_matches(stored: str, presented: str) -> bool:
    if not MOBILE_ID.fullmatch(presented):
        return False
    try:
        salt, digest = stored.split(":", 1)
        candidate = hashlib.scrypt(presented.encode(), salt=bytes.fromhex(salt),
                                   n=2**14, r=8, p=1)
        return hmac.compare_digest(candidate.hex(), digest)
    except (ValueError, TypeError, MemoryError):
        return False


@dataclass(frozen=True)
class Mt5MobileChannel:
    """The user's terminal owns SendNotification; this channel is disabled."""

    id_hash: str
    host_metaquotes_id: str
    name: str = "MT5_MOBILE"

    def send(self, alert: dict) -> None:
        if not mobile_id_matches(self.id_hash, self.host_metaquotes_id):
            raise DeliveryFailed("MT5 Mobile ID does not match this account")
        if not MOBILE_SEND_AUTHORIZED:
            raise DeliveryFailed("MT5 Mobile delivery requires separate approval")
        raise DeliveryFailed("no terminal delivery transport is authorized")


def mobile_message(kind: str, subject: str) -> str:
    """An alert summary for a handset, without account or order credentials."""
    if kind not in KINDS:
        raise ValueError("unknown mobile alert kind")
    cleaned = " ".join(subject.split())
    if not cleaned or any(ord(char) < 32 for char in cleaned):
        raise ValueError("invalid mobile alert subject")
    return f"VSignal · {kind.replace('_', ' ')} · {cleaned}"[:160]


class MobileOutbox:
    """Durable opt-in preparation. No terminal delivery is made by this class."""

    def __init__(self, connect) -> None:
        self.connect = connect
        with connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS mobile_prepared (
                    user_id TEXT NOT NULL, alert_id INTEGER NOT NULL,
                    created_utc TEXT NOT NULL, message TEXT NOT NULL,
                    state TEXT NOT NULL,
                    PRIMARY KEY(user_id, alert_id))
            """)

    def prepare(self, user_id: str, alert_id: int, kind: str, subject: str,
                now: datetime) -> str:
        message = mobile_message(kind, subject)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute(
                "SELECT 1 FROM mobile_prepared WHERE user_id=? AND alert_id=?",
                (user_id, alert_id),
            ).fetchone():
                return "ALREADY_PREPARED"
            count = db.execute(
                "SELECT COUNT(*) FROM mobile_prepared WHERE user_id=? AND created_utc>=? "
                "AND state='HELD'", (user_id, (now - timedelta(hours=1)).isoformat()),
            ).fetchone()[0]
            state = "HELD" if count < MOBILE_HOURLY_LIMIT else "RATE_LIMITED"
            db.execute("INSERT INTO mobile_prepared VALUES (?, ?, ?, ?, ?)",
                       (user_id, alert_id, now.isoformat(), message, state))
        return state

    def pending(self, user_id: str) -> list[dict]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT alert_id, message FROM mobile_prepared "
                "WHERE user_id=? AND state='HELD' ORDER BY alert_id LIMIT 10", (user_id,),
            ).fetchall()
        return [{"alert_id": row[0], "message": row[1]} for row in rows]

    def receipt(self, user_id: str, alert_id: int, accepted: bool) -> str:
        outcome = "TERMINAL_ACCEPTED_UNVERIFIED" if accepted else "FAILED_NO_RETRY"
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT state FROM mobile_prepared WHERE user_id=? AND alert_id=?",
                (user_id, alert_id),
            ).fetchone()
            if row is None or row[0] not in ("HELD", outcome):
                raise ValueError("unknown or conflicting mobile receipt")
            if row[0] == "HELD":
                db.execute(
                    "UPDATE mobile_prepared SET state=? WHERE user_id=? AND alert_id=?",
                    (outcome, user_id, alert_id),
                )
        return outcome


class Outbox:
    """One user's alerts, in the platform database."""

    def __init__(self, connect) -> None:
        self._connect = connect
        with self._connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS alert_outbox (
                    id INTEGER PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    created TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    dedupe_key TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    detail TEXT NOT NULL,
                    context TEXT NOT NULL DEFAULT '{}',
                    channel TEXT NOT NULL,
                    delivery TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    last_error TEXT,
                    UNIQUE (user_id, dedupe_key));
                CREATE INDEX IF NOT EXISTS alert_outbox_user
                    ON alert_outbox (user_id, id DESC);
                """
            )

    def record(
        self,
        *,
        user_id: str,
        kind: str,
        dedupe_key: str,
        subject: str,
        detail: str,
        now: datetime,
        context: dict | None = None,
        channel: str = OUTBOX,
    ) -> int | None:
        """Write one alert. Returns its id, or None when it is a duplicate."""
        if kind not in KINDS:
            raise ValueError(f"unknown alert kind: {kind}")
        with self._connect() as db:
            try:
                cursor = db.execute(
                    "INSERT INTO alert_outbox (user_id, created, kind, severity, dedupe_key,"
                    " subject, detail, context, channel, delivery)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING')",
                    (
                        user_id,
                        now.isoformat(),
                        kind,
                        KINDS[kind],
                        dedupe_key[:200],
                        subject[:200],
                        detail[:500],
                        json.dumps(context or {}, separators=(",", ":"))[:1000],
                        channel,
                    ),
                )
            except sqlite3.IntegrityError:
                # The same event, already recorded. One event, one alert.
                return None
            return int(cursor.lastrowid or 0)

    def deliver(self, alert_id: int, channel: Channel) -> str:
        """Attempt one delivery and record what happened, success or not.

        A failure is a recorded fact with its reason, not an exception thrown
        at whatever observed the event. The alert stays `FAILED` so the user
        and the dashboard can see that it did not reach them.
        """
        with self._connect() as db:
            row = db.execute(
                "SELECT user_id, kind, severity, subject, detail, context, attempts"
                " FROM alert_outbox WHERE id=? AND delivery IN ('PENDING','FAILED')",
                (alert_id,),
            ).fetchone()
        if row is None:
            return "NOT_PENDING"
        payload = {
            "id": alert_id,
            "kind": row[1],
            "severity": row[2],
            "subject": row[3],
            "detail": row[4],
            "context": json.loads(row[5] or "{}"),
        }
        attempts = int(row[6]) + 1
        try:
            channel.send(payload)
        except Exception as failure:  # noqa: BLE001 - recorded, never propagated
            # The type, not the message: a message can carry a URL, a token or
            # a provider's own echo of the request.
            with self._connect() as db:
                db.execute(
                    "UPDATE alert_outbox SET delivery='FAILED', attempts=?, last_error=?,"
                    " channel=? WHERE id=?",
                    (attempts, type(failure).__name__[:64], channel.name, alert_id),
                )
            return "FAILED"
        with self._connect() as db:
            db.execute(
                "UPDATE alert_outbox SET delivery=?, attempts=?, last_error=NULL, channel=?"
                " WHERE id=?",
                ("RECORDED" if channel.name == OUTBOX else "DELIVERED",
                 attempts, channel.name, alert_id),
            )
        return "RECORDED" if channel.name == OUTBOX else "DELIVERED"

    def list(self, user_id: str, limit: int = 50) -> list[dict]:
        bounded = max(1, min(int(limit), MAX_LIST))
        with self._connect() as db:
            rows = db.execute(
                "SELECT id, created, kind, severity, subject, detail, context, channel,"
                " delivery, attempts, last_error FROM alert_outbox WHERE user_id=?"
                " ORDER BY id DESC LIMIT ?",
                (user_id, bounded),
            ).fetchall()
        return [
            {
                "id": row[0],
                "created_utc": row[1],
                "kind": row[2],
                "severity": row[3],
                "subject": row[4],
                "detail": row[5],
                "context": json.loads(row[6] or "{}"),
                "channel": row[7],
                "delivery": row[8],
                "attempts": row[9],
                "last_error": row[10],
            }
            for row in rows
        ]

    def summary(self, user_id: str) -> dict:
        with self._connect() as db:
            rows = db.execute(
                "SELECT delivery, COUNT(*) FROM alert_outbox WHERE user_id=? GROUP BY delivery",
                (user_id,),
            ).fetchall()
        counts = {row[0]: row[1] for row in rows}
        return {
            "total": sum(counts.values()),
            "pending": counts.get("PENDING", 0),
            "recorded": counts.get("RECORDED", 0),
            "delivered": counts.get("DELIVERED", 0),
            "failed": counts.get("FAILED", 0),
        }

    def prune(self, now: datetime) -> int:
        with self._connect() as db:
            return db.execute(
                "DELETE FROM alert_outbox WHERE created < ?",
                ((now - RETENTION).isoformat(),),
            ).rowcount


def opted_in(settings: dict[str, str], kind: str) -> bool:
    """Has the user opted this kind of alert in? Absent means no."""
    return settings.get(f"alert:{kind}") == "ON"


def now_utc() -> datetime:
    return datetime.now(UTC)
