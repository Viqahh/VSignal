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
from zoneinfo import ZoneInfo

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
    "SIGNAL_EXPIRED": "INFO",
    "NO_TRADE_SUMMARY": "INFO",
    "MONITORING_STARTED": "INFO",
    "MONITORING_RECOVERED": "INFO",
    "CANDLE_MISSED": "WARNING",
    "BROKER_DATA_STALE": "WARNING",
    "SESSION_EXPIRED": "WARNING",
    "EXECUTION_UNCERTAIN": "CRITICAL",
    "POSITION_CLOSED_OTHER": "INFO",
    "MAX_POSITIONS_REACHED": "WARNING",
    "DAILY_TRADES_REACHED": "WARNING",
    "TP_COOLDOWN": "INFO",
    "BROKER_SIGNAL_OBSERVED": "INFO",
    "AUTO_TRADING_STARTED": "INFO",
    "AUTO_TRADING_STOPPED": "WARNING",
    "TERMINAL_DISCONNECTED": "WARNING",
    "TERMINAL_RECOVERED": "INFO",
    "MOBILE_TEST": "INFO",
}
# Owner-approved additive contract, 25 Nov 2026
# (docs/BROKER_SIGNAL_ALERT_CONTRACT_PROPOSAL.md). It lets a user opt in to a
# monitoring-only alert and authorizes no execution and no external sending.
# False withdraws it: the kind cannot be opted into, recorded or handed over.
BROKER_SIGNAL_ALERT_APPROVED = True
# What the handset shows in place of the kind.
HANDSET_TITLE = {"BROKER_SIGNAL_OBSERVED": "MONITORING ONLY"}
SIGNAL_KINDS = ("SIGNAL_ELIGIBLE", "BROKER_SIGNAL_OBSERVED")
# A test notification is an explicit request, never a preference.
OPTABLE = tuple(kind for kind in KINDS if kind != "MOBILE_TEST")
# Kinds split out of an older one follow the choice already saved for it, until
# the user decides about the new one separately.
INHERITS = {
    "BROKER_DATA_STALE": "MONITORING_DEGRADED",
    "EXECUTION_UNCERTAIN": "EXECUTION_REJECTED",
    "POSITION_CLOSED_OTHER": "POSITION_CLOSED_STOP",
    "DAILY_TRADES_REACHED": "RISK_LIMIT_REACHED",
}
# Recorded in the app only: never prepared for a handset.
IN_APP_ONLY = ("NO_TRADE_SUMMARY",)
# Repeating conditions: one handset message per kind and timeframe in this time.
# Every event is still recorded in the app.
COOLDOWN = timedelta(minutes=15)
COOLDOWN_KINDS = ("MONITORING_DEGRADED", "MONITORING_RECOVERED", "BROKER_DATA_STALE",
                  "AGENT_NOT_REPORTING", "CANDLE_MISSED", "EXECUTION_REJECTED",
                  "TERMINAL_DISCONNECTED", "TERMINAL_RECOVERED")
# Alert kinds a user may opt a channel into. "OUTBOX" is not opt-in: it is the
# record itself, and it never leaves the host.
OUTBOX = "OUTBOX"
MOBILE_SEND_AUTHORIZED = False
MOBILE_ID = re.compile(r"[A-Za-z0-9]{6,64}\Z")
JAKARTA = ZoneInfo("Asia/Jakarta")
RETENTION = timedelta(days=30)
MAX_LIST = 100
MOBILE_HOURLY_LIMIT = 10
MOBILE_CRITICAL_HOURLY_LIMIT = 20
# SendNotification allows 2 calls per second and 10 per minute and may be
# disabled when that is exceeded, so dispatch stays well below it.
MOBILE_PER_MINUTE = 6
MOBILE_TTL = timedelta(minutes=30)
# A handed-over message is sendable for this long; after it, without a receipt,
# the outcome is unknown and is never sent again.
MOBILE_LEASE = timedelta(minutes=5)
MOBILE_MAX_ATTEMPTS = 3
TEST_COOLDOWN = timedelta(minutes=10)
# Receipt codes: the terminal's own, plus the EA refusing an expired file.
CODE_RETRYABLE = (4517, 4518)  # wrong settings, too frequent: definitely not sent
CODE_EXPIRED = 90001
CODE_WITHDRAWN = 90002  # the host withdrew it before the terminal could see it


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


def clean_mobile_id(typed: str) -> str:
    """What MetaTrader shows is eight hex digits in capitals; a paste may add spaces or case."""
    bare = "".join(typed.split())
    return bare.upper() if re.fullmatch(r"[0-9A-Fa-f]{8}", bare) else bare


def mobile_id_record(metaquotes_id: str) -> tuple[str, str]:
    """Store a salted fingerprint and a display suffix, never the handset ID."""
    metaquotes_id = clean_mobile_id(metaquotes_id)
    if not MOBILE_ID.fullmatch(metaquotes_id):
        raise ValueError("invalid MetaQuotes ID")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(metaquotes_id.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}:{digest.hex()}", metaquotes_id[-4:]


def mobile_id_matches(stored: str, presented: str) -> bool:
    bare = "".join(presented.split())
    if not MOBILE_ID.fullmatch(bare):
        return False
    try:
        salt, digest = stored.split(":", 1)
        # As typed too: a fingerprint saved before the spelling was settled stays valid.
        return any(hmac.compare_digest(hashlib.scrypt(
            form.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex(), digest)
            for form in dict.fromkeys((clean_mobile_id(bare), bare)))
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


def mobile_message(kind: str, subject: str, *, evidence: str | None = None,
                   occurred: datetime | None = None, account: str = "") -> str:
    """An alert summary for a handset, without account or order credentials.

    The evidence class and the event time travel with the text, so a simulated
    or late message cannot read as a current broker fact.
    """
    if kind not in KINDS:
        raise ValueError("unknown mobile alert kind")
    cleaned = " ".join(subject.split())
    if not cleaned or any(ord(char) < 32 for char in cleaned + account):
        raise ValueError("invalid mobile alert subject")
    # Which account this is about: broker, masked login and symbol, never a full login.
    tag = f"{account} · " if account else ""
    head = f"Victory AI · {tag}{HANDSET_TITLE.get(kind, kind.replace('_', ' '))}"
    if evidence and kind not in HANDSET_TITLE:
        head += f" · {evidence.replace('_', ' ')}"
    tail = f" · {occurred.astimezone(JAKARTA):%d/%m %H:%M} WIB" if occurred else ""
    return f"{head} · {cleaned}"[:160 - len(tail)] + tail


class MobileOutbox:
    """Durable handset queue. This class prepares and leases; it never sends.

    HELD -> DISPATCHED -> TERMINAL_ACCEPTED_UNVERIFIED | FAILED_NO_RETRY |
    UNKNOWN_NO_RETRY, with EXPIRED, REVOKED, COOLDOWN and RATE_LIMITED as
    terminal states that never left the host. OWNER_CONFIRMED is the owner's
    own statement that a test reached the handset.
    """

    COLUMNS = {"severity": "TEXT NOT NULL DEFAULT 'INFO'", "kind": "TEXT NOT NULL DEFAULT ''",
               "timeframe": "TEXT NOT NULL DEFAULT ''", "expires_utc": "TEXT NOT NULL DEFAULT ''",
               "attempts": "INTEGER NOT NULL DEFAULT 0", "dispatched_utc": "TEXT",
               "next_utc": "TEXT NOT NULL DEFAULT ''", "agent_id": "TEXT", "code": "INTEGER",
               "pairing_id": "TEXT NOT NULL DEFAULT ''"}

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
            _add_columns(db, "mobile_prepared", self.COLUMNS)
            db.execute("CREATE TABLE IF NOT EXISTS mobile_grant_use (grant_id TEXT PRIMARY KEY,"
                       " user_id TEXT NOT NULL, alert_id INTEGER NOT NULL)")

    def prepare(self, user_id: str, alert_id: int, kind: str, subject: str, now: datetime, *,
                evidence: str | None = None, timeframe: str | None = None,
                occurred: datetime | None = None, expires: datetime | None = None,
                pairing_id: str = "", account: str = "") -> str:
        message = mobile_message(kind, subject, evidence=evidence, occurred=occurred,
                                 account=account)
        severity = KINDS[kind]
        deadline = min(expires or now + MOBILE_TTL, (occurred or now) + MOBILE_TTL)
        hour = (now - timedelta(hours=1)).isoformat()
        # Only a hand-over spends the hourly budget; a held row may never get a grant.
        spent = "attempts>0"
        cooling = "state NOT IN ('RATE_LIMITED','COOLDOWN','EXPIRED','REVOKED')"
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute(
                "SELECT 1 FROM mobile_prepared WHERE user_id=? AND alert_id=?",
                (user_id, alert_id),
            ).fetchone():
                return "ALREADY_PREPARED"
            count = db.execute(
                f"SELECT COUNT(*) FROM mobile_prepared WHERE user_id=? AND dispatched_utc>=? "  # noqa: S608
                f"AND {spent}", (user_id, hour),
            ).fetchone()[0]
            limit = MOBILE_CRITICAL_HOURLY_LIMIT if severity == "CRITICAL" else MOBILE_HOURLY_LIMIT
            if deadline <= now:
                state = "EXPIRED"
            elif kind in COOLDOWN_KINDS and db.execute(
                f"SELECT 1 FROM mobile_prepared WHERE user_id=? AND kind=? AND timeframe=? "  # noqa: S608
                f"AND created_utc>? AND {cooling}",
                (user_id, kind, timeframe or "", (now - COOLDOWN).isoformat()),
            ).fetchone():
                state = "COOLDOWN"
            else:
                state = "HELD" if count < limit else "RATE_LIMITED"
            db.execute(
                "INSERT INTO mobile_prepared (user_id, alert_id, created_utc, message, state,"
                " severity, kind, timeframe, expires_utc, pairing_id)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (user_id, alert_id, now.isoformat(), message, state, severity, kind,
                 timeframe or "", deadline.isoformat(), pairing_id))
        return state

    def expire(self, user_id: str, now: datetime) -> None:
        """Drop what is no longer current. A row with no expiry predates it: expired."""
        with self.connect() as db:
            db.execute("UPDATE mobile_prepared SET state='EXPIRED' WHERE user_id=? AND "
                       "state='HELD' AND expires_utc<=?", (user_id, now.isoformat()))
            db.execute("UPDATE mobile_prepared SET state='UNKNOWN_NO_RETRY' WHERE user_id=? "
                       "AND state='DISPATCHED' AND dispatched_utc<=?",
                       (user_id, (now - MOBILE_LEASE).isoformat()))

    @staticmethod
    def _settings(db, user_id: str) -> dict[str, str]:
        return dict(db.execute("SELECT key, value FROM user_settings WHERE user_id=?",
                               (user_id,)).fetchall())

    @staticmethod
    def _refusal(settings: dict[str, str], kind: str, timeframe: str, pairing_id: str) -> bool:
        """Is this message no longer wanted, or meant for an earlier pairing?"""
        return (settings.get("mobile:opted_in") != "ON" or not pairing_id
                or pairing_id != settings.get("mobile:pairing_id")
                or (kind != "MOBILE_TEST" and not opted_in(settings, kind))
                or not timeframe_on(settings, timeframe or None))

    def _withdraw(self, db, user_id: str, settings: dict[str, str]) -> None:
        for alert_id, kind, timeframe, pairing_id in db.execute(
            "SELECT alert_id, kind, timeframe, pairing_id FROM mobile_prepared WHERE user_id=? "
            "AND state='HELD'", (user_id,)).fetchall():
            if self._refusal(settings, kind, timeframe, pairing_id):
                db.execute("UPDATE mobile_prepared SET state='REVOKED' WHERE user_id=? AND "
                           "alert_id=? AND state='HELD'", (user_id, alert_id))

    def enforce(self, user_id: str) -> None:
        """Withdraw whatever the user's present choices no longer allow."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._withdraw(db, user_id, self._settings(db, user_id))

    @staticmethod
    def _host_allowed(db, settings: dict[str, str], user_id: str, agent_id: str) -> bool:
        return (MOBILE_SEND_AUTHORIZED and settings.get("mobile:opted_in") == "ON"
                and bool(settings.get("mobile:id_hash"))
                and settings.get("mobile:agent_id") == agent_id
                and db.execute("SELECT 1 FROM agents WHERE id=? AND user_id=? AND revoked=0",
                               (agent_id, user_id)).fetchone() is not None)

    def lease(self, user_id: str, agent_id: str, pairing_id: str, now: datetime,
              grant) -> list[dict]:
        """Hand at most one current message to the paired host, most severe first.

        `grant` is the owner's native authorization, checked by the caller. A
        test-only grant releases one test, once, ever: the claim is committed
        with the hand-over and survives a restart. A bounded alert grant releases
        only its own kinds, up to its own count, after a confirmed test.

        Authorization, pairing and preferences are read in the transaction that
        commits the hand-over, so a host that dies leaves an unknown outcome,
        not a second send, and a changed choice wins over a queued message.
        """
        self.expire(user_id, now)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            settings = self._settings(db, user_id)
            self._withdraw(db, user_id, settings)
            if (pairing_id != settings.get("mobile:pairing_id")
                or not self._host_allowed(db, settings, user_id, agent_id)):
                return []
            if db.execute("SELECT 1 FROM mobile_prepared WHERE user_id=? AND state='DISPATCHED'",
                          (user_id,)).fetchone():
                return []
            recent = db.execute(
                "SELECT COUNT(*) FROM mobile_prepared WHERE user_id=? AND dispatched_utc>?",
                (user_id, (now - timedelta(minutes=1)).isoformat())).fetchone()[0]
            if recent >= MOBILE_PER_MINUTE:
                return []
            kinds = ["MOBILE_TEST"]
            if grant.scope != "MOBILE_TEST_ONLY":
                # Every hand-over under this authorization counts, retries included.
                if db.execute("SELECT COALESCE(SUM(attempts), 0) FROM mobile_prepared WHERE "
                              "user_id=? AND created_utc>=?",
                              (user_id, grant.valid_from_utc.isoformat())
                              ).fetchone()[0] >= grant.max_messages:
                    return []
                if handset_verified(settings):
                    kinds += grant.kinds
            row = db.execute(
                "SELECT alert_id, message, attempts, expires_utc FROM mobile_prepared "  # noqa: S608
                "WHERE user_id=? AND state='HELD' AND next_utc<=? AND created_utc>=? "
                f"AND kind IN ({','.join('?' * len(kinds))}) "
                "ORDER BY CASE severity WHEN 'CRITICAL' THEN 0 WHEN 'WARNING' THEN 1 ELSE 2 END,"
                " alert_id LIMIT 1",
                (user_id, now.isoformat(), grant.valid_from_utc.isoformat(), *kinds),
            ).fetchone()
            if row is None:
                return []
            if grant.scope == "MOBILE_TEST_ONLY":
                db.execute("INSERT OR IGNORE INTO mobile_grant_use VALUES (?, ?, ?)",
                           (grant.grant_id, user_id, row[0]))
                if db.execute("SELECT alert_id FROM mobile_grant_use WHERE grant_id=?",
                              (grant.grant_id,)).fetchone()[0] != row[0]:
                    return []
            db.execute("UPDATE mobile_prepared SET state='DISPATCHED', attempts=attempts+1, "
                       "dispatched_utc=?, agent_id=? WHERE user_id=? AND alert_id=?",
                       (now.isoformat(), agent_id, user_id, row[0]))
        until = min(datetime.fromisoformat(row[3]), now + MOBILE_LEASE, grant.valid_until_utc)
        return [{"alert_id": row[0], "message": row[1], "attempt": row[2] + 1,
                 "pairing_id": pairing_id, "expires_epoch": int(until.timestamp())}]

    def valid(self, user_id: str, agent_id: str, pairing_id: str, alert_id: int, attempt: int,
              now: datetime) -> bool:
        """May the host still offer this exact message to the terminal? Reads only."""
        with self.connect() as db:
            settings = self._settings(db, user_id)
            row = db.execute(
                "SELECT kind, timeframe, pairing_id, expires_utc, dispatched_utc "
                "FROM mobile_prepared WHERE user_id=? AND alert_id=? AND attempts=? AND "
                "agent_id=? AND state='DISPATCHED'",
                (user_id, alert_id, attempt, agent_id)).fetchone()
            return (row is not None and row[2] == pairing_id
                    and self._host_allowed(db, settings, user_id, agent_id)
                    and not self._refusal(settings, row[0], row[1], row[2])
                    and (row[0] == "MOBILE_TEST" or handset_verified(settings))
                    and now.isoformat() < row[3]
                    and now < datetime.fromisoformat(row[4]) + MOBILE_LEASE)

    def receipt(self, user_id: str, agent_id: str, alert_id: int, accepted: bool, now: datetime,
                *, pairing_id: str, attempt: int = 1, code: int = 0) -> str:
        """The terminal's answer. Accepted is not a handset receipt.

        Only an answer that proves nothing was sent may be tried again, a
        bounded number of times and only while the message is current. An
        answer for an earlier pairing settles that message and nothing else.
        """
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT state, attempts, expires_utc, agent_id, code, pairing_id, kind, timeframe "
                "FROM mobile_prepared "
                "WHERE user_id=? AND alert_id=?", (user_id, alert_id)).fetchone()
            if (row is None or row[3] != agent_id or row[1] < attempt
                or not pairing_id or row[5] != pairing_id):
                raise ValueError("unknown mobile receipt")
            state, attempts, expires, _, stored, _, kind, timeframe = row
            if attempt < attempts or state == "HELD":
                return state  # a repeat of an answer already applied
            outcome = ("TERMINAL_ACCEPTED_UNVERIFIED" if accepted else
                       "EXPIRED" if code == CODE_EXPIRED else
                       "REVOKED" if code == CODE_WITHDRAWN else "FAILED_NO_RETRY")
            later = now + timedelta(minutes=attempts)
            if (not accepted and code in CODE_RETRYABLE and attempts < MOBILE_MAX_ATTEMPTS
                and later.isoformat() < expires):
                outcome = "REVOKED" if self._refusal(
                    self._settings(db, user_id), kind, timeframe, pairing_id) else "HELD"
            if state in ("DISPATCHED", "UNKNOWN_NO_RETRY"):
                # A late answer settles an unknown outcome; it never re-queues it.
                if state == "UNKNOWN_NO_RETRY" and outcome == "HELD":
                    outcome = "FAILED_NO_RETRY"
                db.execute("UPDATE mobile_prepared SET state=?, code=?, next_utc=? "
                           "WHERE user_id=? AND alert_id=?",
                           (outcome, code, later.isoformat(), user_id, alert_id))
                return outcome
            if state == "OWNER_CONFIRMED" and accepted:
                return state
            if state != outcome or stored != code:
                raise ValueError("conflicting mobile receipt")
        return outcome

    def confirm_test(self, user_id: str, alert_id: int, now: datetime) -> bool:
        """The owner states that this accepted test arrived on the paired handset.

        The proof names the pairing it was given for, so it ends with it.
        """
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            settings = self._settings(db, user_id)
            pairing_id = settings.get("mobile:pairing_id")
            if not pairing_id or settings.get("mobile:opted_in") != "ON" or db.execute(
                "UPDATE mobile_prepared SET state='OWNER_CONFIRMED' WHERE user_id=? AND "
                "alert_id=? AND pairing_id=? AND kind='MOBILE_TEST' AND "
                "state='TERMINAL_ACCEPTED_UNVERIFIED'",
                (user_id, alert_id, pairing_id)).rowcount != 1:
                return False
            _put(db, user_id, {"verified_at": now.isoformat(), "verified_pairing": pairing_id})
        return True

    def pair(self, user_id: str, values: dict[str, str] | None, now: datetime) -> int:
        """Start a new pairing, or end the present one, in one transaction.

        Returns how many messages were already with the terminal: those cannot
        be recalled, and their outcome is still recorded when it arrives.
        """
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            _put(db, user_id, {
                "id_hash": "", "id_suffix": "", "agent_id": "", "verified_at": "",
                "verified_pairing": "", **(values or {}),
                "pairing_id": secrets.token_hex(16) if values else "",
                "paired_at": now.isoformat() if values else "",
                "opted_in": "ON" if values else "OFF"})
            db.execute("UPDATE mobile_prepared SET state='REVOKED' WHERE user_id=? AND "
                       "state='HELD'", (user_id,))
            return db.execute("SELECT COUNT(*) FROM mobile_prepared WHERE user_id=? AND "
                              "state='DISPATCHED'", (user_id,)).fetchone()[0]

    def release(self, user_id: str) -> int:
        """A sending authorization ended. What waits is withdrawn; the owner's ID, the terminal
        pairing and the handset evidence are theirs and stay, and allow nothing by themselves.

        Returns how many messages were already with the terminal and cannot be recalled."""
        with self.connect() as db:
            db.execute("UPDATE mobile_prepared SET state='REVOKED' WHERE user_id=? AND "
                       "state='HELD'", (user_id,))
            return db.execute("SELECT COUNT(*) FROM mobile_prepared WHERE user_id=? AND "
                              "state='DISPATCHED'", (user_id,)).fetchone()[0]

    def withdraw(self, user_id: str, kind: str, timeframe: str, before: datetime) -> None:
        """A message that is no longer true is never handed over."""
        with self.connect() as db:
            db.execute("UPDATE mobile_prepared SET state='EXPIRED' WHERE user_id=? AND kind=? "
                       "AND timeframe=? AND state='HELD' AND created_utc<?",
                       (user_id, kind, timeframe, before.isoformat()))

    def test_spent(self, user_id: str, since: datetime) -> bool:
        """Is a test of this authorization waiting, or has one ever been handed over?

        A request withdrawn before any hand-over spent nothing. The grant's own
        claim, not this, is what keeps it to one message."""
        with self.connect() as db:
            return db.execute(
                "SELECT 1 FROM mobile_prepared WHERE user_id=? AND kind='MOBILE_TEST' AND "
                "created_utc>=? AND (state='HELD' OR attempts>0) LIMIT 1",
                (user_id, since.isoformat())).fetchone() is not None

    def last_test(self, user_id: str) -> dict | None:
        with self.connect() as db:
            row = db.execute("SELECT alert_id, state, created_utc, pairing_id FROM "
                             "mobile_prepared WHERE user_id=? AND kind='MOBILE_TEST' "
                             "ORDER BY alert_id DESC LIMIT 1", (user_id,)).fetchone()
            pairing_id = self._settings(db, user_id).get("mobile:pairing_id")
        return {"alert_id": row[0], "state": row[1], "created_utc": row[2],
                "current_pairing": bool(pairing_id) and row[3] == pairing_id} if row else None


def _put(db, user_id: str, values: dict[str, str]) -> None:
    db.executemany("INSERT OR REPLACE INTO user_settings (user_id, key, value) VALUES (?, ?, ?)",
                   [(user_id, f"mobile:{name}", value) for name, value in values.items()])


def handset_verified(settings: dict[str, str]) -> bool:
    pairing_id = settings.get("mobile:pairing_id")
    return bool(pairing_id) and settings.get("mobile:verified_pairing") == pairing_id


REPORT_TTL = timedelta(seconds=150)


def host_report(settings: dict[str, str], agent_id: str | None, now: datetime) -> dict:
    """The bound host's own latest report, or nothing once it is old or another host's."""
    try:
        report = json.loads(settings.get("host:report") or "{}")
        at = datetime.fromisoformat(report["at"])
    except (ValueError, KeyError, TypeError):
        return {}
    return report if report.get("agent_id") == agent_id and now - at <= REPORT_TTL else {}


def mobile_readiness(settings: dict[str, str], agents: list[dict],
                     grant_refusal: str = "NO_GRANT", ea: dict | None = None,
                     now: datetime | None = None) -> dict:
    """Every condition between an alert and a handset. A label, never a permission.

    `host_ready` is what the paired host needs to be served. `can_test` adds what
    makes a request worth spending: the host holds the ID for this very pairing,
    and the attached terminal build can notify and holds no order code.
    """
    paired = settings.get("mobile:opted_in") == "ON" and bool(
        settings.get("mobile:id_hash") and settings.get("mobile:pairing_id"))
    host = next((a for a in agents if a["agent_id"] == settings.get("mobile:agent_id")), None)
    gates = [
        ("ENGINE_AUTHORIZED", MOBILE_SEND_AUTHORIZED),
        ("NATIVE_GRANT", grant_refusal == ""),
        ("DEVICE_PAIRED", paired),
        ("HOST_BOUND", paired and host is not None and host["state"] != "REVOKED"),
        ("HOST_REPORTING", paired and host is not None and host["state"] == "LIVE"),
    ]
    host_ready = all(ok for _, ok in gates)
    report = host_report(settings, settings.get("mobile:agent_id"), now or now_utc())
    # The notification-only EA, when the host sees one; else the bridge's own report.
    ea = report.get("notifier") or ea
    ea_ready = bool(ea) and all(ea.get(name) for name in (
        "notify_code", "notify_enabled", "terminal_push", "read_only")) and not ea["order_code"]
    last = [
        ("HOST_AUTHORIZED", report.get("mobile_gate") is True),
        ("HOST_ID_HELD", paired and bool(report.get("mobile_pairing"))
         and report["mobile_pairing"] == settings.get("mobile:pairing_id")),
        ("EA_READY", ea_ready),
    ]
    can_test = host_ready and all(ok for _, ok in last)
    verified = paired and handset_verified(settings)
    return {
        "state": ("READY" if can_test and verified else
                  "DISABLED" if not MOBILE_SEND_AUTHORIZED else
                  "NOT_READY"),
        "can_test": can_test,
        "host_ready": host_ready,
        "handset_verified_at": settings.get("mobile:verified_at") if verified else None,
        "host": host["label"] if host else None,
        "grant_refusal": grant_refusal or None,
        "gates": [{"code": code, "state": "PASS" if ok else "BLOCK"} for code, ok in gates] + [
            {"code": "HANDSET_VERIFIED", "state": "PASS" if verified else "BLOCK"},
            *({"code": code, "state": "PASS" if ok else
               # Nothing has been reported: not known to be missing, and not ready either.
               "UNKNOWN" if not (ea if code == "EA_READY" else report) else "BLOCK"}
              for code, ok in last),
        ],
    }


def _add_columns(db, table: str, columns: dict[str, str]) -> None:
    present = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
    for name, kind in columns.items():
        if name not in present:
            try:
                db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
            except sqlite3.OperationalError as exc:  # another process added it first
                if "duplicate column" not in str(exc):
                    raise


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
                CREATE TABLE IF NOT EXISTS alert_state (
                    user_id TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL,
                    PRIMARY KEY (user_id, key));
                """
            )
            _add_columns(db, "alert_outbox", {"read_utc": "TEXT"})
        MobileOutbox(connect)  # the history reads its states

    def state(self, user_id: str, key: str) -> str | None:
        """What the last pass saw, so a transition is one event across restarts."""
        with self._connect() as db:
            row = db.execute("SELECT value FROM alert_state WHERE user_id=? AND key=?",
                             (user_id, key)).fetchone()
        return row[0] if row else None

    def set_state(self, user_id: str, key: str, value: str) -> None:
        with self._connect() as db:
            db.execute("INSERT OR REPLACE INTO alert_state VALUES (?, ?, ?)",
                       (user_id, key, value))

    def mark_read(self, user_id: str, ids: list[int] | None, read: bool, now: datetime) -> int:
        """Read or unread, for the caller's own rows only. None means all of them."""
        value = now.isoformat() if read else None
        with self._connect() as db:
            if ids is None:
                return db.execute("UPDATE alert_outbox SET read_utc=? WHERE user_id=? AND "
                                  "(read_utc IS NULL)=?", (value, user_id, int(read))).rowcount
            marks = ",".join("?" * len(ids))
            return db.execute(
                f"UPDATE alert_outbox SET read_utc=? WHERE user_id=? AND id IN ({marks})",  # noqa: S608
                (value, user_id, *ids)).rowcount

    def interrupted(self, user_id: str, now: datetime) -> list[tuple[int, str, str, dict, str]]:
        """Rows a stopped process recorded and never finished."""
        with self._connect() as db:
            rows = db.execute(
                "SELECT id, kind, subject, context, created FROM alert_outbox WHERE user_id=? AND "
                "delivery='PENDING' AND created<?",
                (user_id, (now - timedelta(minutes=1)).isoformat())).fetchall()
        return [(row[0], row[1], row[2], json.loads(row[3]), row[4]) for row in rows]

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
                        json.dumps(context or {}, separators=(",", ":")),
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
                "SELECT a.id, a.created, a.kind, a.severity, a.subject, a.detail, a.context,"
                " a.channel, a.delivery, a.attempts, a.last_error, a.read_utc, m.state"
                " FROM alert_outbox a LEFT JOIN mobile_prepared m"
                " ON m.user_id=a.user_id AND m.alert_id=a.id WHERE a.user_id=?"
                " ORDER BY a.id DESC LIMIT ?",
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
                "read_utc": row[11],
                "mobile_state": row[12],
            }
            for row in rows
        ]

    def summary(self, user_id: str) -> dict:
        with self._connect() as db:
            rows = db.execute(
                "SELECT delivery, COUNT(*) FROM alert_outbox WHERE user_id=? GROUP BY delivery",
                (user_id,),
            ).fetchall()
            unread = db.execute("SELECT COUNT(*) FROM alert_outbox WHERE user_id=? AND "
                                "read_utc IS NULL", (user_id,)).fetchone()[0]
        counts = {row[0]: row[1] for row in rows}
        return {
            "total": sum(counts.values()),
            "unread": unread,
            "pending": counts.get("PENDING", 0),
            "recorded": counts.get("RECORDED", 0),
            "delivered": counts.get("DELIVERED", 0),
            "failed": counts.get("FAILED", 0),
        }

    def prune(self, now: datetime) -> int:
        with self._connect() as db:
            db.execute("DELETE FROM mobile_prepared WHERE created_utc < ?",
                       ((now - RETENTION).isoformat(),))
            return db.execute(
                "DELETE FROM alert_outbox WHERE created < ?",
                ((now - RETENTION).isoformat(),),
            ).rowcount


def opted_in(settings: dict[str, str], kind: str) -> bool:
    """Has the user opted this kind of alert in? Absent means no."""
    if kind == "BROKER_SIGNAL_OBSERVED" and not BROKER_SIGNAL_ALERT_APPROVED:
        return False
    value = settings.get(f"alert:{kind}")
    if value is None and kind in INHERITS:
        value = settings.get(f"alert:{INHERITS[kind]}")
    return value == "ON"


def timeframe_on(settings: dict[str, str], timeframe: str | None) -> bool:
    """Timeframe-scoped alerts follow this switch; on until the user turns it off."""
    return timeframe is None or settings.get(f"alert_tf:{timeframe}") != "OFF"


def now_utc() -> datetime:
    return datetime.now(UTC)
