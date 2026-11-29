"""The owner's native authorizations for MT5 Mobile: one test message, or bounded alerts.

Written only by the VSignal.app launcher (`mobile_uat.py`), never by a route.
It is independent of every order authorization. The test is refused beside any. Ongoing
alerts may run beside an ordinary native Demo session only when the owner said so in this
very grant (`beside_demo`); it is never implied, adds no order capability, and the message
leaves through a separate notification-only EA. It narrows the static mobile constants,
which stay False in the default build.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app import local_gold_mt5_exec
from app.platform import demo_bridge
from app.platform.host_fs import open_private, owned, private_mode

MAX_WINDOW = timedelta(minutes=30)
MAX_ALERT_WINDOW = timedelta(hours=24)
MAX_ALERT_MESSAGES = 50
NAME = "mobile-test-grant.json"
ORDER_CONSTANTS = ("DEMO_SEND_AUTHORIZED", "DEMO_SMOKE_SEND_REVIEW_ID", "DEMO_UAT_SEND_REVIEW_ID")


class MobileTestGrant(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    scope: Literal["MOBILE_TEST_ONLY"]
    grant_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    review_id: str = Field(pattern=r"^[A-Za-z0-9._-]{8,64}$")
    user_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    device_id: str = Field(min_length=12, max_length=128)
    account_binding: str = Field(pattern=r"^[0-9a-f]{32}$")
    account_masked: str = Field(pattern=r"^\*+[0-9]{3}$")
    valid_from_utc: datetime
    valid_until_utc: datetime
    max_messages: Literal[1]

    @model_validator(mode="after")
    def bounded(self):
        if (self.valid_from_utc.utcoffset() != timedelta(0)
            or self.valid_until_utc.utcoffset() != timedelta(0)
            or not timedelta(0) < self.valid_until_utc - self.valid_from_utc <= MAX_WINDOW):
            raise ValueError("a mobile test window is UTC and at most 30 minutes")
        return self

    def current(self, now: datetime) -> bool:
        return self.valid_from_utc <= now < self.valid_until_utc


class MobileAlertsGrant(BaseModel):
    """Ongoing delivery of chosen alert kinds: its own authorization, never the test's.

    It starts with one test on its own pairing; nothing else leaves before the owner
    confirms that test on the handset (`MobileOutbox.lease`).
    """

    model_config = ConfigDict(extra="forbid", frozen=True)
    scope: Literal["MOBILE_ALERTS_BOUNDED"]
    grant_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    review_id: str = Field(pattern=r"^[A-Za-z0-9._-]{8,64}$")
    user_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    device_id: str = Field(min_length=12, max_length=128)
    account_binding: str = Field(pattern=r"^[0-9a-f]{32}$")
    account_masked: str = Field(pattern=r"^\*+[0-9]{3}$")
    valid_from_utc: datetime
    valid_until_utc: datetime
    max_messages: int = Field(ge=1, le=MAX_ALERT_MESSAGES)
    kinds: tuple[str, ...] = Field(min_length=1, max_length=40)
    beside_demo: bool = False

    @model_validator(mode="after")
    def bounded(self):
        from app.platform.alerts import IN_APP_ONLY, OPTABLE

        if (self.valid_from_utc.utcoffset() != timedelta(0)
            or self.valid_until_utc.utcoffset() != timedelta(0)
            or not timedelta(0) < self.valid_until_utc - self.valid_from_utc <= MAX_ALERT_WINDOW):
            raise ValueError("an alert delivery window is UTC and at most 24 hours")
        if any(kind not in OPTABLE or kind in IN_APP_ONLY for kind in self.kinds):
            raise ValueError("unknown alert kind")
        return self

    def current(self, now: datetime) -> bool:
        return self.valid_from_utc <= now < self.valid_until_utc


def load(path: Path) -> MobileTestGrant | MobileAlertsGrant | None:
    """An owner-only regular file, or nothing. Never created here."""
    try:
        fd = open_private(path, os.O_RDONLY)
        try:
            info = os.fstat(fd)
            if (not owned(fd, info) or not private_mode(info) or info.st_size > 2048):
                return None
            raw = os.read(fd, 2049)
            model = (MobileAlertsGrant if json.loads(raw).get("scope") == "MOBILE_ALERTS_BOUNDED"
                     else MobileTestGrant)
            return model.model_validate_json(raw)
        finally:
            os.close(fd)
    except (OSError, ValidationError, ValueError, AttributeError):
        return None


def foreign_orders(workspace) -> bool:
    """Order capability other than an ordinary native Demo session: never beside a message."""
    return bool(local_gold_mt5_exec.DEMO_SEND_AUTHORIZED or any(
        getattr(demo_bridge, name) for name in ORDER_CONSTANTS if name != "DEMO_SEND_AUTHORIZED"
    ) or workspace.demo_uat_approval_path().exists()
        or workspace.demo_smoke_approval_path().exists())


def orders_possible(workspace) -> bool:
    """Any order constant, approval or grant: a mobile test never runs beside one."""
    if local_gold_mt5_exec.DEMO_SEND_AUTHORIZED:
        return True
    return any(getattr(demo_bridge, name) for name in ORDER_CONSTANTS) or any(
        path.exists() for path in (
            workspace.demo_approval_path(), workspace.broker_first_execution_path(),
            workspace.demo_uat_approval_path(), workspace.demo_smoke_approval_path(),
            workspace.demo_session_grant_path()))


def permitted(workspace, now: datetime) -> tuple[MobileTestGrant | MobileAlertsGrant | None, str]:
    """The current grant, or why no test may leave. Reads only, decided every time."""
    if os.environ.get("VSIGNAL_WINDOWS_CUTOFF_HEARTBEAT"):
        from app.platform.cutoff_lease import current

        if not current(now):
            return None, "CUTOFF_UNAVAILABLE"
    grant = load(workspace.root / NAME)
    if grant is None:
        return None, "NO_GRANT"
    if not grant.current(now):
        return None, "NOT_CURRENT"
    if grant.user_id != workspace.user_id:
        return None, "BINDING_MISMATCH"
    beside = getattr(grant, "beside_demo", False)
    if foreign_orders(workspace) or (not beside and orders_possible(workspace)):
        return None, "ORDER_CAPABILITY_PRESENT"
    if beside:
        session = workspace.demo_session_grant()
        if session is not None and session.valid_from_utc <= now < session.valid_until_utc:
            same = (session.account_binding, session.device_id) == (
                grant.account_binding, grant.device_id)
            return (grant, "") if same else (None, "BINDING_MISMATCH")
    ledger = workspace.store()
    settings = ledger.settings()
    if not ledger.killed() or settings.mode != "DISABLED" or settings.auto_execute:
        return None, "EXECUTION_NOT_OFF"
    if beside:  # "Auto Trading stopped" must still leave once the session is over
        return grant, ""
    # The same account and host the native read-only session is observing now.
    session = workspace.read_only_full_book_approval()
    if (session is None or not session.current(now)
        or session.account_binding != grant.account_binding
        or session.device_id != grant.device_id):
        return None, "NO_READ_ONLY_SESSION"
    return grant, ""
