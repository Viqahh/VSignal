"""What the owner should do next, in English. Reads only, except `enrol-code`.

    guide.py check | profile | enrol-code

`check` prints one line per finding and the recommended menu item. `profile` names the broker
terminal that serves the account shown on the page. `enrol-code` issues the same single-use code
the page would, for that account, to the owner sitting at this Mac.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import readonly_session as rs  # noqa: E402


def stored(folder: Path) -> tuple[str, str]:
    try:
        auth = json.loads((folder / "agent-auth.json").read_text())
        return hashlib.sha256(str(auth["token"]).encode()).hexdigest(), str(auth["device"])
    except (OSError, ValueError, KeyError):
        return "", ""


def account_of(folder: Path) -> str | None:
    token, device = stored(folder)
    with sqlite3.connect(rs.state_dir() / "platform.db") as db:
        row = db.execute("SELECT user_id FROM agents WHERE token_hash=? AND device_id=? AND "
                         "revoked=0", (token, device)).fetchone()
    return row[0] if row else None


def profiles() -> dict[str, Path]:
    names = sorted(path.stem for path in (rs.support() / "profiles").glob("*.env"))
    return {"default": rs.state_dir(), **{n: rs.state_dir() / "profiles" / n for n in names}}


def owner_and_active() -> tuple[str, str, str] | None:
    """The person this Mac is enrolled for, the account their page shows, and its name."""
    from app.platform.identity import Store

    store = Store(rs.state_dir() / "platform.db")
    for folder in profiles().values():
        account = account_of(folder)
        if account:
            with store.open() as db:
                row = db.execute("SELECT owner_id FROM broker_accounts WHERE id=?",
                                 (account,)).fetchone()
            owner = row[0] if row else account
            active = store.active_account(owner)
            name = next(item["label"] for item in store.broker_accounts(owner)
                        if item["id"] == active)
            return owner, active, name or "first account"
    return None


def prepared_for(name: str) -> str | None:
    try:
        return json.loads((rs.support() / "onboarding" / f"{name}.json").read_text())["account_id"]
    except (OSError, ValueError, KeyError):
        return None


def profile() -> dict:
    """The terminal already enrolled for the selected account, or the one free to be."""
    found = owner_and_active()
    if found is None:
        return {"profile": "default", "enrolled": False, "account": ""}
    _, active, name = found
    served = {key: account_of(folder) for key, folder in profiles().items()}
    for key, account in served.items():
        if account == active:
            return {"profile": key, "enrolled": True, "account": name}
    # A terminal prepared for another account is never offered to this one.
    meant = {key: prepared_for(key) for key in served}
    for key, account in meant.items():
        if account == active and served[key] is None:
            return {"profile": key, "enrolled": False, "account": name}
    free = [key for key, account in served.items() if account is None and meant[key] is None]
    return {"profile": free[0] if len(free) == 1 else None, "enrolled": False, "account": name,
            "choices": free}


def enrol_code() -> str:
    from app.platform.identity import Store

    found = owner_and_active()
    if found is None:
        raise rs.Refused("no earlier enrolment on this Mac; use a code from the page")
    return Store(rs.state_dir() / "platform.db").create_enrollment(
        found[1], "This Mac", datetime.now(UTC))


def differs() -> bool | None:
    """Is the installed app older or newer than the runtime it came with? None if unknown."""
    expected = Path(os.environ.get("VSIGNAL_RUNTIME", "")) / "launcher/macos/VSignal-bundle/Contents"
    here = Path(__file__).resolve().parents[1]
    if not expected.is_dir():
        return None
    return any(not (here / path.relative_to(expected)).is_file()
               or (here / path.relative_to(expected)).read_bytes() != path.read_bytes()
               for path in expected.rglob("*") if path.is_file())


def book() -> dict | None:
    try:
        return json.loads((Path(os.environ["VSIGNAL_MT5_FILES"]) / "VSignalDemoState.json")
                          .read_text())
    except (OSError, ValueError, KeyError):
        return None


def check() -> dict:
    lines, action = [], "Open Gold page"

    def found(text: str, todo: str | None = None) -> None:
        nonlocal action
        lines.append(text)
        if todo and action == "Open Gold page":
            action = todo

    if differs():
        found("Victory AI app differs from the installed runtime. Update it before starting a session.")
    wanted = profile()
    current = os.environ.get("VSIGNAL_BROKER_PROFILE") or "default"
    account = wanted["account"] or "first account"
    if wanted["profile"] is None:
        found(f"No broker terminal exists for {account}.", "Select broker terminal")
    elif not wanted["enrolled"]:
        found(f"This Mac is not connected to {account}; you will be asked when starting a session.",
              "Start read-only monitoring")
    elif wanted["profile"] != current:
        found(f"The page displays {account}; the terminal will be selected automatically when the session starts.",
              "Start read-only monitoring")
    server, symbol = rs.identity()
    data = book()
    now = datetime.now(UTC)
    if data is None:
        found(f"Terminal {server} has not reported data. Open the terminal and attach the Victory AI EA "
              f"on the {symbol}.")
    else:
        try:
            age = abs(now - datetime.fromisoformat(data["read_at_utc"]))
            tick = abs(now - datetime.fromisoformat(data["tick_at_utc"]))
        except (KeyError, ValueError):
            age = tick = timedelta(days=1)
        if data.get("account_binding") != os.environ.get("VSIGNAL_MT5_DEMO_BINDING") or (
                data.get("server") != server or data.get("symbol_spec", {}).get("symbol") != symbol):
            found(f"The active terminal is not the registered account {server} {symbol} .")
        elif age > timedelta(seconds=30):
            found(f"Terminal data for {server} stopped. Ensure the terminal is open and the EA remains attached.")
        elif tick > timedelta(seconds=30):
            found(f"Price for {symbol} is not moving: the market is closed or the broker connection is down.")
        ea = data.get("ea")
        if ea is None:
            found("The terminal EA is outdated and does not report its contents. Install the latest version.")
        elif ea.get("order_code"):
            found("A legacy EA capable of sending orders is still attached. Select Upgrade to one EA.")
        if data.get("positions_total") or data.get("pending_orders_total"):
            found("A position or pending order exists; monitoring cannot start.")
    try:
        rs.owner_template()
    except rs.Refused as refusal:
        found("Owner monitoring policy has expired." if "expired" in str(refusal)
              else "Owner monitoring policy is not ready for this terminal.")
    if rs.session_path().exists():
        action = "Open Gold page"
        lines.insert(0, "A monitoring session is active.")
    elif not lines:
        lines.append("Ready to start read-only monitoring.")
        action = "Start read-only monitoring"
    return {"lines": lines, "action": action}


def main(argv: list[str]) -> int:
    try:
        if argv == ["enrol-code"]:
            print(enrol_code())
        else:
            print(json.dumps({"check": check, "profile": profile}[argv[0]](), ensure_ascii=False))
    except Exception as failure:  # noqa: BLE001 - a guide never blocks; it says it cannot tell
        print(json.dumps({"refused": type(failure).__name__}))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
