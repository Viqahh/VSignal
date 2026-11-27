"""One user's own monitoring and execution state, on disk, isolated by path.

A workspace is a directory named by the user id, holding that user's journals,
approvals and nothing else. `Journal` and `ExecStore` already take a path and a
connection factory, so every accepted monitoring, comparison, cycle, risk and
order rule is reused here unchanged — the only new thing is *whose* state it is.

The directory is derived from a `Principal` the identity layer resolved. It is
never built from a request field, and the id is re-validated against its
alphabet before it is joined to a path, so a traversal has no component to
travel in.
"""

from __future__ import annotations

import json
import os
import stat
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from pydantic import ValidationError

from app.local_gold import ApprovedPolicy, Journal
from app.local_gold_exec import ExecStore
from app.platform import config
from app.platform.identity import USER_ID, Principal

TIMEFRAMES = ("M15", "H1")
MAX_POLICY_BYTES = 4096
# Monitoring is off until the user turns it on from the website, per timeframe.
MONITORING_KEY = "monitoring"
# The journal that carries the account-wide ledger and position book.
LEDGER_TIMEFRAME = "M15"


class WorkspaceError(RuntimeError):
    """The workspace cannot be opened, and nothing was read or written."""


@dataclass(frozen=True)
class Workspace:
    """Paths for one user. Holding one is already proof of authorization."""

    user_id: str
    root: Path

    @classmethod
    def of(cls, principal: Principal) -> Workspace:
        if not USER_ID.match(principal.user_id):
            raise WorkspaceError("unsafe user id")
        root = config.workspaces() / principal.user_id
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = root.stat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
            raise WorkspaceError("unsafe workspace directory")
        os.chmod(root, 0o700)
        return cls(user_id=principal.user_id, root=root)

    # --- monitoring state ---------------------------------------------------

    def journal_path(self, timeframe: str) -> Path:
        if timeframe not in TIMEFRAMES:
            raise WorkspaceError("unsupported timeframe")
        return self.root / f"journal-{timeframe}.db"

    def journal(self, timeframe: str) -> Journal:
        try:
            return Journal(self.journal_path(timeframe), timeframe)
        except ValueError as exc:
            raise WorkspaceError("journal unavailable") from exc

    def journals(self) -> dict[str, Journal | None]:
        found: dict[str, Journal | None] = {}
        for timeframe in TIMEFRAMES:
            try:
                found[timeframe] = self.journal(timeframe)
            except WorkspaceError:
                found[timeframe] = None
        return found

    def ledger_journal(self) -> Journal:
        """The journal that holds this account's account-wide state.

        The execution ledger and the simulated broker's position book are the
        account's, not a timeframe's: an entry opened on an H1 candle and one
        opened on an M15 candle are the same account's exposure, and must be
        counted, reconciled and settled together. Both therefore live on one
        journal connection, and this names it.
        """
        return self.journal(LEDGER_TIMEFRAME)

    def store(self) -> ExecStore:
        """One execution ledger per user, account-wide across timeframes."""
        return ExecStore(self.ledger_journal().open)

    # --- approvals ----------------------------------------------------------

    def policy_path(self, timeframe: str) -> Path:
        if timeframe not in TIMEFRAMES:
            raise WorkspaceError("unsupported timeframe")
        return self.root / f"approval-{timeframe}.json"

    def policy(self, timeframe: str) -> ApprovedPolicy | None:
        """This user's approval for one timeframe, or nothing.

        Read the same way the owner-local boundary reads its own: no symlink,
        a regular file, a bounded size, and an approval naming another
        timeframe is no approval for this one.
        """
        path = self.policy_path(timeframe)
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_POLICY_BYTES:
                    return None
                raw = os.read(fd, MAX_POLICY_BYTES + 1)
            finally:
                os.close(fd)
            policy = ApprovedPolicy.model_validate_json(raw)
        except (OSError, ValidationError, ValueError):
            return None
        return policy if policy.timeframe == timeframe else None

    def policies(self) -> dict[str, ApprovedPolicy | None]:
        return {timeframe: self.policy(timeframe) for timeframe in TIMEFRAMES}

    def install_policy(self, policy: ApprovedPolicy) -> None:
        """Write an approval into this workspace.

        An approval is an owner/broker gate, not a user preference, so this is
        refused unless the deployment declares itself synthetic in its own
        environment. On a real deployment the operator places the file.
        """
        if not config.synthetic():
            raise WorkspaceError(
                "an approval may only be installed through this route on a synthetic deployment"
            )
        path = self.policy_path(policy.timeframe)
        temporary = path.with_suffix(".json.tmp")
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        try:
            os.write(fd, policy.model_dump_json().encode())
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(temporary, path)

    # --- the agent's own view of this workspace -----------------------------

    def mt5_account_path(self) -> Path:
        """Where this user's agent writes its read-only MT5 account export."""
        return self.root / "mt5-account.json"

    def demo_approval_path(self) -> Path:
        return self.root / "demo-execution-approval.json"

    def read_only_full_book_path(self) -> Path:
        return self.root / "read-only-full-book-approval.json"

    def read_only_full_book_approval(self):
        from app.platform.demo_bridge import ReadOnlyFullBookApproval

        try:
            fd = os.open(self.read_only_full_book_path(), os.O_RDONLY | os.O_NOFOLLOW)
            try:
                info = os.fstat(fd)
                if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > 2048):
                    return None
                approval = ReadOnlyFullBookApproval.model_validate_json(os.read(fd, 2049))
            finally:
                os.close(fd)
        except (OSError, ValidationError, ValueError):
            return None
        return approval if approval.user_id == self.user_id else None

    def broker_first_execution_path(self) -> Path:
        return self.root / "broker-first-execution-approval.json"

    def broker_first_execution_approval(self):
        """Read an operator-installed approval, never a user preference."""
        from app.platform.demo_bridge import BrokerFirstExecutionApproval

        try:
            fd = os.open(self.broker_first_execution_path(), os.O_RDONLY | os.O_NOFOLLOW)
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_size > 2048:
                    return None
                approval = BrokerFirstExecutionApproval.model_validate_json(os.read(fd, 2049))
            finally:
                os.close(fd)
        except (OSError, ValidationError, ValueError):
            return None
        return approval if approval.user_id == self.user_id else None

    def demo_uat_approval_path(self) -> Path:
        return self.root / "demo-one-order-approval.json"

    def demo_smoke_approval_path(self) -> Path:
        return self.root / "demo-transport-smoke-approval.json"

    def demo_smoke_approval(self):
        from app.platform.demo_bridge import DemoSmokeApproval

        try:
            fd = os.open(self.demo_smoke_approval_path(), os.O_RDONLY | os.O_NOFOLLOW)
            try:
                info = os.fstat(fd)
                if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > 4096):
                    return None
                approval = DemoSmokeApproval.model_validate_json(os.read(fd, 4097))
            finally:
                os.close(fd)
        except (OSError, ValidationError, ValueError):
            return None
        return approval if approval.user_id == self.user_id else None

    def demo_uat_approval(self):
        """A revocable owner file, bound to this user's private workspace."""
        from app.platform.demo_bridge import DemoUatApproval

        try:
            fd = os.open(self.demo_uat_approval_path(), os.O_RDONLY | os.O_NOFOLLOW)
            try:
                info = os.fstat(fd)
                if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > 4096):
                    return None
                approval = DemoUatApproval.model_validate_json(os.read(fd, 4097))
            finally:
                os.close(fd)
        except (OSError, ValidationError, ValueError):
            return None
        return approval if approval.user_id == self.user_id else None

    def demo_approval(self):
        """Read the operator's bounded Demo authorization; never create it here."""
        from app.platform.demo_bridge import DemoApproval

        try:
            fd = os.open(self.demo_approval_path(), os.O_RDONLY | os.O_NOFOLLOW)
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_size > 2048:
                    return None
                approval = DemoApproval.model_validate_json(os.read(fd, 2049))
            finally:
                os.close(fd)
        except (OSError, ValidationError, ValueError):
            return None
        return approval if approval.user_id == self.user_id else None

    # --- 4B-2 native Demo execution session (read here, never written here) ----

    def owner_daily_loss(self) -> Decimal | None:
        """The owner's daily loss limit now, or None when no current policy is readable."""
        policy = self.demo_execution_policy()
        return (policy.max_daily_loss
                if policy is not None and policy.current(datetime.now(UTC)) else None)

    def demo_unprotected(self) -> bool:
        """Entries without SL/TP: only while a current session and its policy both allow it."""
        grant, policy = self.demo_session_grant(), self.demo_execution_policy()
        now = datetime.now(UTC)
        return bool(grant and policy and grant.allow_unprotected and policy.allow_unprotected
                    and policy.current(now) and grant.within(policy)
                    and grant.valid_from_utc <= now <= grant.valid_until_utc)

    def demo_execution_policy_path(self) -> Path:
        return self.root / "demo-execution-policy.json"

    def demo_session_grant_path(self) -> Path:
        return self.root / "demo-execution-session.json"

    def _owner_only_model(self, path: Path, model):
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
            try:
                info = os.fstat(fd)
                if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                        or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > 4096):
                    return None
                value = model.model_validate_json(os.read(fd, 4097))
            finally:
                os.close(fd)
        except (OSError, ValidationError, ValueError):
            return None
        return value if value.user_id == self.user_id else None

    def demo_execution_policy(self):
        from app.platform.demo_bridge import DemoExecutionPolicy

        return self._owner_only_model(self.demo_execution_policy_path(), DemoExecutionPolicy)

    def demo_session_grant(self):
        from app.platform.demo_bridge import DemoSessionGrant

        return self._owner_only_model(self.demo_session_grant_path(), DemoSessionGrant)

    def demo_state_path(self) -> Path:
        return self.root / "mt5-demo-state.json"

    def write_demo_state(self, document: dict) -> None:
        """One device-bound terminal book, atomically replaced for this user."""
        path = self.demo_state_path()
        temporary = path.with_suffix(".json.tmp")
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        try:
            os.fchmod(fd, 0o600)
            os.write(fd, json.dumps(document, separators=(",", ":")).encode())
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(temporary, path)

    def write_mt5_account_snapshot(self, document: dict) -> None:
        """Publish one validated read-only account view within this user's workspace."""
        path = self.mt5_account_path()
        temporary = path.with_suffix(".json.tmp")
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        try:
            os.fchmod(fd, 0o600)
            os.write(fd, json.dumps(document, separators=(",", ":")).encode())
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(temporary, path)

    def scheduler_state_path(self) -> Path:
        """Where this user's agent reports its scheduler state, for the UI."""
        return self.root / "scheduler.json"

    def write_scheduler_state(self, document: dict) -> None:
        path = self.scheduler_state_path()
        temporary = path.with_suffix(".json.tmp")
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        try:
            os.write(fd, json.dumps(document, separators=(",", ":")).encode())
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(temporary, path)


def monitoring_enabled(settings: dict[str, str], timeframe: str) -> bool:
    """Has the user switched automatic monitoring on for this timeframe?

    Absent means off. A stored value that is not exactly the enabled marker
    means off, so a corrupted setting never widens what runs by itself.
    """
    return settings.get(f"{MONITORING_KEY}:{timeframe}") == "ON"


def now_utc() -> datetime:
    return datetime.now(UTC)
