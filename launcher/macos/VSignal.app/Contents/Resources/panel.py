"""The control panel's one status document and its account selector.

    panel.py status | activate <account id>

`status` is the page's own dashboard for the account shown there, plus what only this Mac
knows (processes, native sessions, installed release). Reads only. `activate` applies the
page's own switching rules.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import continuous  # noqa: E402
import guide  # noqa: E402
import readonly_session as rs  # noqa: E402


def reachable(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=3) as answer:  # noqa: S310 - loopback
            return answer.status < 500
    except (OSError, ValueError):
        return False


def terminal_running() -> bool | None:
    launcher = os.environ.get("VSIGNAL_MT5_LAUNCHER", "")
    files = os.environ.get("VSIGNAL_MT5_FILES", "")
    root = Path(launcher).parent if launcher else (Path(files).parents[2] if files else None)
    if root is None:
        return None
    return subprocess.run(["pgrep", "-f", f"{root.name}/terminal/terminal64.exe"],
                          capture_output=True).returncode == 0


def principal():
    from app.platform.identity import Principal, Store

    found = guide.owner_and_active()
    if found is None:
        return None, None
    owner, active, _ = found
    return Store(rs.state_dir() / "platform.db"), Principal(
        user_id=active, kind="SESSION", email="", owner_id=owner)


def demo(who) -> dict:
    """Readiness for a Demo session, in the order each can be acted on. Places nothing."""
    import demo_session

    answer = {"session": demo_session.status(), "summary": None, "refusal": None}
    try:
        if os.environ.get("VSIGNAL_AGENT_DIR") or rs.bound_user()[0] != who.user_id:
            raise rs.Refused("akun ini tidak memiliki izin eksekusi Demo")
        answer["summary"] = demo_session.summary()
    except Exception as failure:  # noqa: BLE001 - a refusal is the answer
        answer["refusal"] = (str(failure) if isinstance(failure, rs.Refused)
                             else type(failure).__name__)
    return answer


def mobile() -> dict:
    import mobile_uat

    try:
        return {**mobile_uat.status(), "preflight": mobile_uat.preflight()}
    except Exception as failure:  # noqa: BLE001
        return {"active": (rs.support() / "mobile-test.json").exists(), "open": None,
                "line": type(failure).__name__, "preflight": ["UNREADABLE"]}


def gates() -> dict:
    """The installed build's own static send capabilities."""
    import mt5.demo_terminal as host
    from app.platform import alerts, demo_bridge

    return {"demo_orders_engine": bool(demo_bridge.DEMO_SEND_AUTHORIZED),
            "demo_orders_host": bool(host.HOST_DEMO_COMMAND_AUTHORIZED),
            "mobile_engine": bool(alerts.MOBILE_SEND_AUTHORIZED),
            "mobile_host": bool(host.HOST_MOBILE_SEND_AUTHORIZED)}


def status() -> dict:
    now = datetime.now(UTC)
    runtime = Path(os.environ.get("VSIGNAL_RUNTIME", ""))
    try:
        sha = (runtime / "APPROVED_COMMIT").read_text().strip()
    except OSError:
        sha = None
    services = {
        "engine": reachable(os.environ["VSIGNAL_ENGINE_URL"] + "/health"),
        "web": reachable(os.environ["VSIGNAL_WEB_URL"]),
        "host": continuous.agent_pid() is not None,
        "terminal": terminal_running(),
    }
    answer = {
        "at_utc": now.isoformat(), "services": services, "account": None, "accounts": [],
        "profile": os.environ.get("VSIGNAL_BROKER_PROFILE") or "default",
        "url": os.environ["VSIGNAL_WEB_URL"] + os.environ.get("VSIGNAL_WEB_PATH", ""),
        "system": {"runtime_sha": sha, "app_differs": guide.differs(), "gates": gates(),
                   "guide": guide.check()["lines"],
                   "halted": (continuous.scheduler().get("supervision") or {}).get("halted")},
        "continuous": {**continuous.status(),
                       "session": rs.status() if rs.session_path().exists() else None},
        "evidence": None,
    }
    store, who = principal()
    if who is None:
        return answer
    from app.api import platform as api
    from app.platform.workspace import Workspace

    page = api._dashboard(store, who, Workspace.of(who))
    shown = next(item for item in page["broker_accounts"] if item["active"])
    # The terminal's own book, when it is newer than what the host has forwarded.
    book = guide.book() or {}
    local = None
    served = guide.profiles().get(answer["profile"])
    if served is not None and guide.account_of(served) == who.user_id and (
            book.get("account_binding") == os.environ.get("VSIGNAL_MT5_DEMO_BINDING")):
        try:
            age = abs(now - datetime.fromisoformat(book["read_at_utc"]))
            tick = abs(now - datetime.fromisoformat(book["tick_at_utc"]))
            local = {"server": book["server"], "login_masked": book["login_masked"],
                     "balance": book["balance"], "equity": book["equity"],
                     "currency": book["currency"], "symbol": book["symbol_spec"]["symbol"],
                     "is_demo": book["is_demo"], "positions": book["positions_total"],
                     "ea": book.get("ea"), "fresh": max(age, tick) <= timedelta(seconds=30),
                     "read_at_utc": book["read_at_utc"]}
        except (KeyError, ValueError, TypeError):
            local = None
    execution = page["execution"]
    answer |= {
        "account": {"id": who.user_id, "label": shown["label"] or "Akun pertama",
                    "connection": shown["connection"], "terminal": shown["terminal"],
                    "local": local, "observation_only": page["observation_only"],
                    "broker": execution["connection"].get("kind")},
        "accounts": [{"id": item["id"], "label": item["label"] or "Akun pertama",
                      "server": (item["terminal"] or {}).get("server"),
                      "login_masked": (item["terminal"] or {}).get("login_masked"),
                      "active": item["active"]} for item in page["broker_accounts"]],
        "switch_blockers": page["switch_blockers"],
        "journey": page["journey"], "operation": page["operation"],
        "monitoring": {frame: {name: page["monitoring"][frame].get(name)
                               for name in ("enabled", "state", "detail")}
                       for frame in page["monitoring"]},
        "trading": {
            "kill_switch": execution["kill_switch"], "status": execution["status"],
            "session": execution["session"], "owner_policy": execution["owner_policy"],
            "settings": execution["settings"],
            "open_positions": len(execution["connected_positions"] or execution["positions"]),
            "unresolved": [row for row in page["switch_blockers"] if row.startswith("UNRESOLVED")],
            "demo": demo(who)},
        "alerts": {"readiness": page["alerts"]["readiness"], "summary": page["alerts"]["summary"],
                   "authorization": page["alerts"]["authorization"],
                   "last_test": page["alerts"]["last_test"],
                   "opted_in": page["alerts"]["opted_in"],
                   "paired": page["alerts"]["mobile"]["enabled"], "native": mobile()},
    }
    try:
        answer["evidence"] = continuous.report()
    except Exception as failure:  # noqa: BLE001 - evidence never hides the status
        answer["evidence"] = {"state": "UNREADABLE", "reason": type(failure).__name__}
    return answer


def activate(account: str) -> dict:
    from app.api import platform as api
    from app.platform.workspace import Workspace

    if rs.session_path().exists() or (rs.support() / "demo-session.json").exists():
        raise rs.Refused("akhiri sesi yang berjalan sebelum mengganti akun")
    store, who = principal()
    accounts = {item["id"]: item for item in store.broker_accounts(who.owner)} if who else {}
    if account not in accounts:
        raise rs.Refused("akun tidak dikenal")
    if account != who.user_id:
        now = datetime.now(UTC)
        blockers = api._switch_blockers(
            store, Workspace.of(who), api._account_view(who, accounts[who.user_id], now), now)
        if blockers:
            raise rs.Refused("akun tidak dapat diganti: " + ", ".join(blockers))
        store.set_setting(who.owner, "broker:active", account)
    return {"active": account, "label": accounts[account]["label"] or "Akun pertama"}


def main(argv: list[str]) -> int:
    try:
        print(json.dumps(activate(argv[1]) if argv[:1] == ["activate"] else status(),
                         ensure_ascii=False, default=str))
    except rs.Refused as refusal:
        print(json.dumps({"refused": str(refusal)}, ensure_ascii=False))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
