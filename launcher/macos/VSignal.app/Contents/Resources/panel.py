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
from decimal import Decimal, InvalidOperation
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capability  # noqa: E402
import continuous  # noqa: E402
import guide  # noqa: E402
import onboarding  # noqa: E402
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
    return subprocess.run(["pgrep", "-f", f"{root.name}.terminal.terminal64.exe"],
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

    answer = {"session": demo_session.status(), "summary": None, "refusal": None,
              "readiness": [], "transition": []}
    try:
        if rs.bound_user()[0] != who.user_id:
            raise rs.Refused("active terminal does not belong to this account")
        answer["readiness"] = demo_session.readiness()
        answer["transition"] = demo_session.transition()
        answer["summary"] = demo_session.summary()
    except Exception as failure:  # noqa: BLE001 - a refusal is the answer
        answer["refusal"] = (rs.explain(str(failure)) if isinstance(failure, rs.Refused)
                             else f"status cannot be read ({type(failure).__name__})")
    return answer


def mobile() -> dict:
    import mobile_uat

    try:
        # The owner's own start turns execution off first, so that is not something to fix.
        def left(beside):
            return [rs.explain(code) for code in mobile_uat.preflight(beside_demo=beside)
                    if code != "KILL_OR_MODE_CHANGED"]

        return {**mobile_uat.status(), "preflight": left(False), "preflight_beside": left(True)}
    except Exception as failure:  # noqa: BLE001
        return {"active": (rs.support() / "mobile-test.json").exists(), "open": None,
                "line": type(failure).__name__, "preflight": ["UNREADABLE"],
                "preflight_beside": ["UNREADABLE"]}


def hub() -> dict:
    """The one EA of the selected terminal, in its own words."""
    import workers

    try:
        problem = workers.hub_problem()
        seen = workers.report("hub")
    except KeyError:
        return {"problem": "", "text": "", "workers": []}
    if not problem and workers.outdated():
        problem = "HUB_OUTDATED"
    return {"problem": problem, "text": rs.explain(problem),
            "algo_allowed": (seen.get("ea") or {}).get("algo_allowed"),
            "workers": [name for name in str(seen.get("workers", "")).split(",") if name]}


def policy_until() -> str | None:
    try:
        return json.loads(rs.template_path().read_text()).get("template_valid_until_utc")
    except (OSError, ValueError):
        return None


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
                   "guide": guide.check()["lines"], "build": capability.standing(),
                   "build_pending": capability.needed(),
                   "halted": (continuous.scheduler().get("supervision") or {}).get("halted")},
        "continuous": {**continuous.status(),
                       "session": rs.status() if rs.session_path().exists() else None},
        "evidence": None, "hub": hub(), "onboarding": onboarding.status(),
        "monitoring_policy_until": policy_until(),
    }
    answer["terminal_data_fresh"] = any(
        item["name"] == answer["profile"] and item.get("data_fresh", False)
        for item in answer["onboarding"]["terminals"])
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
                     "held": [{key: row[key] for key in ("direction", "lot", "entry", "sl", "tp",
                                                         "magic")} for row in book["positions"]],
                     "ea": book.get("ea"), "spec": book["symbol_spec"],
                     "spread": str(Decimal(book["ask"]) - Decimal(book["bid"])),
                     "margin_mode": book.get("margin_mode"), "leverage": book.get("leverage"),
                     "fresh": max(age, tick) <= timedelta(seconds=30),
                     "read_at_utc": book["read_at_utc"]}
        except (KeyError, ValueError, TypeError, InvalidOperation):
            local = None
    execution = page["execution"]
    answer |= {
        "account": {"id": who.user_id, "label": shown["label"] or "First account",
                    "connection": shown["connection"], "terminal": shown["terminal"],
                    "local": local, "observation_only": page["observation_only"],
                    "broker": execution["connection"].get("kind")},
        "accounts": [{"id": item["id"], "label": item["label"] or "First account",
                      "server": (item["terminal"] or {}).get("server"),
                      "login_masked": (item["terminal"] or {}).get("login_masked"),
                      "active": item["active"], "first": item["id"] == who.owner,
                      "connection": item["connection"]} for item in page["broker_accounts"]],
        "switch_blockers": page["switch_blockers"],
        "journey": page["journey"], "operation": page["operation"],
        "monitoring": {frame: {name: page["monitoring"][frame].get(name)
                               for name in ("enabled", "state", "detail")}
                       for frame in page["monitoring"]},
        "trading": {
            "kill_switch": execution["kill_switch"], "status": execution["status"],
            "session": execution["session"], "owner_policy": execution["owner_policy"],
            "settings": execution["settings"],
            "limits": execution["limits"], "latest": execution["latest"],
            "day": execution["day"],
            # What the terminal itself holds now, session or not; the page's copy otherwise.
            "positions": (local["held"] if local is not None and local["fresh"] else
                          execution["positions"] or execution["connected_positions"]),
            "managed_open": sum(row["status"] == "OPEN" and row["account_mode"] == "MT5_DEMO"
                                for row in execution["orders"]),
            "uncertain": [{"intent_id": row["intent_id"], "created": row["created"],
                           "direction": row["direction"], "lot": row["lot"],
                           "timeframe": row["timeframe"]}
                          for row in execution["orders"] if row["status"] == "UNCERTAIN"
                          and row["account_mode"] == "MT5_DEMO"],
            "open_positions": len(execution["connected_positions"] or execution["positions"]),
            "unresolved": [row for row in page["switch_blockers"] if row.startswith("UNRESOLVED")],
            "demo": demo(who)},
        "alerts": {"readiness": page["alerts"]["readiness"], "summary": page["alerts"]["summary"],
                   "authorization": page["alerts"]["authorization"],
                   "last_test": page["alerts"]["last_test"],
                   "opted_in": page["alerts"]["opted_in"],
                   "id_suffix": page["alerts"]["mobile"]["id_suffix"],
                   "paired": page["alerts"]["mobile"]["enabled"], "native": mobile()},
    }
    try:
        answer["evidence"] = continuous.report()
    except Exception as failure:  # noqa: BLE001 - evidence never hides the status
        answer["evidence"] = {"state": "UNREADABLE", "reason": type(failure).__name__}
    return answer


def positions() -> str:
    """One line on what stays open after an emergency stop. Closes nothing."""
    store, who = principal()
    if who is None:
        return ""
    from app.platform.workspace import Workspace

    rows = [row for item in store.broker_accounts(who.owner)
            for row in Workspace.of(type(who)(user_id=item["id"], kind="SESSION", email="",
                                              owner_id=who.owner)).store().orders(500)
            if row["account_mode"] == "MT5_DEMO" and row["status"] in (
                "OPEN", "RESERVED", "UNCERTAIN")]
    opened = [row for row in rows if row["status"] == "OPEN"]
    bare = sum(row["risk"] is not None for row in opened)
    if not rows:
        return "No Victory AI Demo positions exist."
    return (f"{len(opened)} Demo positions remain open and are NOT closed"
            + (f" ({bare} WITHOUT SL/TP; close them yourself in MetaTrader if needed)" if bare else
               "; SL/TP remains with the broker" if opened else "")
            + (f"; {len(rows) - len(opened)} outcomes remain uncertain." if len(rows) > len(opened) else "."))


def activate(account: str) -> dict:
    from app.api import platform as api
    from app.platform.workspace import Workspace

    if rs.session_path().exists() or (rs.support() / "demo-session.json").exists():
        raise rs.Refused("end the active session before changing accounts")
    store, who = principal()
    accounts = {item["id"]: item for item in store.broker_accounts(who.owner)} if who else {}
    if account not in accounts:
        raise rs.Refused("unknown account")
    if account != who.user_id:
        now = datetime.now(UTC)
        blockers = api._switch_blockers(
            store, Workspace.of(who), api._account_view(who, accounts[who.user_id], now), now)
        if blockers:
            raise rs.Refused("account cannot be changed: " + ", ".join(blockers))
        store.set_setting(who.owner, "broker:active", account)
    return {"active": account, "label": accounts[account]["label"] or "First account"}


def main(argv: list[str]) -> int:
    try:
        if argv[:1] == ["hub"]:
            print(hub()["problem"] or "ok")
            return 0
        if argv[:1] == ["positions"]:
            print(positions())
            return 0
        print(json.dumps(activate(argv[1]) if argv[:1] == ["activate"] else status(),
                         ensure_ascii=False, default=str))
    except rs.Refused as refusal:
        print(json.dumps({"refused": rs.explain(str(refusal))}, ensure_ascii=False))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
