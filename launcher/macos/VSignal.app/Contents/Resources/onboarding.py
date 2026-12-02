"""Connect one more broker from VSignal.app, step by step. Places no order, opens no network.

    onboarding.py status | add NAME LABEL | experts NAME | bind NAME SYMBOL
                  | approve --spread S --days D | finish | rename ID LABEL
                  | disconnect | remove ID

Each account keeps its own isolated terminal, login, host enrolment, approvals and history;
nothing is copied from another. The owner logs in inside the terminal, so no password ever
reaches VSignal. One EA, `VSignal`, is attached once: it reports the account, and serves it after `bind`. What
is missing is named, and a configuration that cannot be supported is refused.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import broker_profile as bp  # noqa: E402
import guide  # noqa: E402
import readonly_session as rs  # noqa: E402
import workers  # noqa: E402
from readonly_session import Refused  # noqa: E402

FRESH = timedelta(seconds=30)
DISCOVERED_FOR = timedelta(minutes=10)
POLICY_DAYS = 7
# The observation bounds VSignal was accepted with. Only the spread is a broker's own, and
# the owner states it; every other field is a limit, not a fact about a broker.
TEMPLATE = {
    "instrument": "XAUUSD", "chart_price_basis": "BID", "max_host_observation_seconds": 120,
    "max_host_clock_drift_seconds": "2", "max_bridge_lag_seconds": 1, "max_quote_age_seconds": 5,
    "max_bar_age_seconds": 120, "max_reference_age_seconds": 120, "max_price_delta": "0.50",
    "max_quote_entry_delta": "0.50", "alert_expiry_seconds": 60, "cooldown_seconds": 3600,
    "max_monitor_gap_seconds": 1200, "reference_price_basis": None,
    "reference_basis_proof_id": None, "monitoring_session_id": None,
    "max_session_provider_requests": None,
}


CODES = {
    "EXECUTION_NOT_OFF": "execution is not off", "OPEN_POSITION": "open position exists",
    "UNRESOLVED_COMMAND": "uncertain command exists", "MONITORING_ON": "monitoring is still active",
    "SESSION_OPEN": "session is still active", "FIRST_ACCOUNT": "the first account cannot be removed",
    "ACCOUNT_SELECTED": "account is selected; select another account first",
    "DEMO_POLICY_PRESENT": "Demo authorization still exists; revoke it first",
    "UNKNOWN_ACCOUNT": "unknown account", "NOT_LOGGED_IN": "terminal is not signed in",
    "REAL_ACCOUNT": "account is not Demo", "CURRENCY_NOT_USD": "account currency must be USD",
    "NO_GOLD_SYMBOL": "gold symbol not found", "TICK_VALUE_MISMATCH": "tick value mismatch",
    "CLOCK_UNKNOWN": "server time uncertain; wait for moving gold quotes",
    "FILLING_OR_EXECUTION_MODE": "unsupported order filling mode",
    "SYMBOL_NAME": "unsupported symbol name",
}


def root(name: str) -> Path:
    return rs.support().parent / f"VSignal-MT5-{name}"


def files(name: str) -> Path:
    return root(name) / "terminal/MQL5/Files"


def names() -> list[str]:
    found = [path.name.removeprefix("VSignal-MT5-")
             for path in rs.support().parent.glob("VSignal-MT5-*")
             if (path / "terminal/terminal64.exe").is_file()
             and (path / "launch-readonly.command").is_file()]
    return sorted(n for n in found if re.fullmatch(r"[a-z0-9][a-z0-9-]{0,31}", n))


def note_path(name: str) -> Path:
    return rs.support() / "onboarding" / f"{name}.json"


def note(name: str) -> dict:
    try:
        return json.loads(note_path(name).read_text())
    except (OSError, ValueError):
        return {}


def terminal_open(name: str) -> bool:
    return subprocess.run(["pgrep", "-f", f"VSignal-MT5-{name}.terminal.terminal64.exe"],
                          capture_output=True).returncode == 0


def discovery(name: str, now: datetime) -> dict | None:
    """What the terminal's own discovery EA last reported, while it is recent."""
    path = files(name) / "VSignalDiscovery.json"
    try:
        if path.is_symlink() or path.stat().st_size > 65536:
            return None
        data = json.loads(path.read_text())
        at = datetime.fromtimestamp(int(data["read_epoch"]), UTC)
        if not timedelta(seconds=-5) <= now - at <= DISCOVERED_FOR or data.get("schema") != 1:
            return None
        return data
    except (OSError, ValueError, KeyError, TypeError):
        return None


def clock_offset(data: dict) -> int | None:
    """The server's own clock minus UTC, only when it is a plausible whole quarter hour and a
    moving gold quote agrees with it."""
    try:
        raw = int(data["server_epoch"]) - int(data["read_epoch"])
        offset = round(raw / 900) * 900
        ticks = [int(item["tick_server_epoch"]) for item in data["symbols"] if item["quoted"]]
        near = any(abs(tick - offset - int(data["read_epoch"])) <= 60 for tick in ticks)
    except (KeyError, ValueError, TypeError):
        return None
    return offset if near and abs(raw - offset) <= 60 and abs(offset) <= 50400 else None


def refusals(data: dict, symbol: dict | None = None) -> list[str]:
    """Why this account cannot be supported, in codes the panel explains."""
    found = []
    if not data.get("connected"):
        found.append("NOT_LOGGED_IN")
    if data.get("trade_mode") != "DEMO":
        found.append("REAL_ACCOUNT")
    if data.get("currency") != "USD":
        found.append("CURRENCY_NOT_USD")
    if not data.get("symbols"):
        found.append("NO_GOLD_SYMBOL")
    if not re.fullmatch(r"[0-9]{4,16}", str(data.get("login", ""))):
        found.append("NOT_LOGGED_IN")
    if clock_offset(data) is None:
        found.append("CLOCK_UNKNOWN")
    if symbol is not None:
        try:
            expected = Decimal(symbol["contract_size"]) * Decimal(symbol["tick_size"])
            if symbol["profit_currency"] != "USD" or abs(
                    Decimal(symbol["tick_value"]) - expected) > expected / 100:
                found.append("TICK_VALUE_MISMATCH")
        except (InvalidOperation, KeyError):
            found.append("TICK_VALUE_MISMATCH")
        if int(symbol.get("filling_flags", 0)) & 3 == 0 or int(
                symbol.get("execution_mode", 3)) > 2:
            found.append("FILLING_OR_EXECUTION_MODE")
        if int(symbol.get("trade_mode", 0)) != 4:
            found.append("SYMBOL_NOT_TRADABLE")
        if not re.fullmatch(r"[A-Za-z0-9._#-]{1,32}", symbol["symbol"]):
            found.append("SYMBOL_NAME")
    return list(dict.fromkeys(found))


def env_of(name: str) -> dict[str, str]:
    path = rs.support() / "profiles" / f"{name}.env"
    try:
        return dict(line.split("=", 1) for line in path.read_text().splitlines() if "=" in line)
    except OSError:
        return {}


def restore_startup(name: str) -> dict:
    """Recreate the normal EA startup entry if MT5 removed it from a saved chart."""
    bp.checked(name)
    symbol = env_of(name).get("VSIGNAL_MT5_DEMO_SYMBOL")
    if not symbol:
        raise Refused("broker profile is not bound")
    bp.startup(root(name), symbol)
    return {"startup": name}


def template_of(name: str) -> Path:
    return rs.support() / "profiles" / f"{name}.policy-template.json"


def stage(name: str, now: datetime) -> dict:
    """The first thing still missing for this terminal. Reads only."""
    env = env_of(name)
    item = {"name": name, "label": note(name).get("label"), "running": terminal_open(name),
            "account_id": note(name).get("account_id") or guide.account_of(
                rs.state_dir() / "profiles" / name)}
    data = discovery(name, now)
    if data is not None:
        item["found"] = {
            "server": data["server"], "login_masked": f"****{str(data['login'])[-3:]}",
            "company": data.get("company"), "kind": data["trade_mode"],
            "currency": data["currency"], "refusals": refusals(data),
            "leverage": data.get("leverage"),
            "hedging": data.get("margin_mode") == 2, "expert_allowed": data.get("expert_allowed"),
            "symbols": [{"symbol": s["symbol"], "description": s.get("description"),
                         "spread": s.get("spread"), "quoted": s.get("quoted"),
                         "refusals": refusals(data, s)} for s in data["symbols"]]}
    if not env:
        step = ("OPEN_TERMINAL" if not item["running"] else
                "LOGIN_AND_DISCOVER" if data is None else "CHOOSE_SYMBOL")
        return {**item, "step": step}
    item |= {"server": env.get("VSIGNAL_MT5_DEMO_SERVER"),
             "symbol": env.get("VSIGNAL_MT5_DEMO_SYMBOL")}
    try:
        book = json.loads((files(name) / "VSignalDemoState.json").read_text())
        fresh = (abs(now - datetime.fromisoformat(book["read_at_utc"])) <= FRESH
                 and book["account_binding"] == env.get("VSIGNAL_MT5_DEMO_BINDING")
                 and book["is_demo"] is True)
    except (OSError, ValueError, KeyError, TypeError):
        fresh = False
    hub = files(name) / "VSignalHub.json"
    try:
        seen = json.loads(hub.read_text())
        one = abs(now - datetime.fromisoformat(seen["read_at_utc"])) <= FRESH
    except (OSError, ValueError, KeyError, TypeError):
        one = False
    try:
        item["data_fresh"] = (fresh and one and
                              abs(now - datetime.fromisoformat(book["tick_at_utc"])) <= FRESH)
    except (KeyError, ValueError, TypeError):
        item["data_fresh"] = False
    if not item["running"] and not fresh:
        return {**item, "step": "OPEN_TERMINAL"}
    if not one:
        return {**item, "step": "UPGRADE" if fresh or not workers.read(
            files(name) / "VSignalConfig.txt") else "ATTACH_EA"}
    if not fresh:
        return {**item, "step": "WAIT_DATA"}
    try:
        template = json.loads(template_of(name).read_text())
        until = template.get("template_valid_until_utc")
        if until is not None and now >= datetime.fromisoformat(until):
            return {**item, "step": "APPROVE_MONITORING"}
    except (OSError, ValueError):
        return {**item, "step": "APPROVE_MONITORING"}
    if guide.account_of(rs.state_dir() / "profiles" / name) is None:
        return {**item, "step": "FINISH"}
    return {**item, "step": "READY", "policy_until_utc": until}


def status() -> dict:
    now = rs.now_utc()
    return {"terminals": [stage(name, now) for name in names()]}


def default_terminal() -> Path:
    """Program files only, from the isolated terminal this Mac already has."""
    for name in ("Demo-Offline", *names()):
        folder = rs.support().parent / f"VSignal-MT5-{name}" / "terminal"
        if all((folder / program).is_file() for program in bp.PROGRAMS):
            return folder
    raise Refused("isolated MT5 program not found on this Mac")


def add(name: str, label: str) -> dict:
    """A new empty account and its own empty terminal. Inactive and unauthorized."""
    from app.platform.identity import Principal, Store
    from app.platform.workspace import Workspace

    found = guide.owner_and_active()
    if found is None:
        raise Refused("connect this Mac to the Victory AI account first")
    label = " ".join(label.split())
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]{1,39}", label):
        raise Refused("account name must have 2–40 letters, numbers, periods, hyphens, or spaces")
    if note(name) or env_of(name):
        raise Refused("this terminal name is already used")
    store = Store(rs.state_dir() / "platform.db")
    # An account added on the website and never connected is continued here, not duplicated.
    account = next((item["id"] for item in store.broker_accounts(found[0])
                    if item["label"] == label), None)
    if account is not None and (account == found[0] or store.agents(account, rs.now_utc())
                                or any(note(n).get("account_id") == account for n in names())):
        raise Refused("this account name is already used")
    experts = Path(os.environ["VSIGNAL_RUNTIME"]) / "mt5"
    if name in names():
        refresh_experts(name)  # an isolated terminal prepared earlier and never bound
    else:
        try:
            bp.terminal(name, default_terminal(), experts, rs.support())
        except bp.Refused as refusal:
            raise Refused(str(refusal)) from None
    account = account or store.add_broker_account(found[0], label, rs.now_utc())
    ws = Workspace.of(Principal(user_id=account, kind="SESSION", email="", owner_id=found[0]))
    ws.journal("H1")
    ws.store().set_killed(True)
    note_path(name).parent.mkdir(mode=0o700, exist_ok=True)
    rs.write_private(note_path(name), json.dumps({
        "account_id": account, "label": label, "created_utc": rs.now_utc().isoformat()}),
        exclusive=True)
    return {"name": name, "account_id": account}


def refresh_experts(name: str) -> dict:
    """This release's own reader EA in that terminal. Never a worker."""
    import capability

    target = root(name) / "terminal/MQL5/Experts"
    for expert in bp.EXPERTS:
        shutil.copyfile(capability.expert(expert), target / expert)
        os.chmod(target / expert, 0o600)
    return {"name": name, "experts": list(bp.EXPERTS)}


def bind(name: str, symbol: str) -> dict:
    """The owner's choice among what the terminal reported becomes this profile."""
    data = discovery(name, rs.now_utc())
    if data is None:
        raise Refused("terminal data is absent or stale; check the terminal is open, signed in, and the Victory AI EA is attached")
    chosen = next((s for s in data["symbols"] if s["symbol"] == symbol), None)
    if chosen is None:
        raise Refused("that symbol is absent from the terminal")
    found = refusals(data, chosen)
    if found:
        raise Refused("this account is unsupported: " + ", ".join(found))
    for other in (rs.support() / "profiles").glob("*.env"):
        env = env_of(other.stem)
        if (env.get("VSIGNAL_MT5_DEMO_LOGIN"), env.get("VSIGNAL_MT5_DEMO_SERVER")) == (
                data["login"], data["server"]):
            raise Refused(f"this broker account is already registered as terminal {other.stem}")
    if (os.environ.get("VSIGNAL_DEFAULT_LOGIN"), "Monex-Demo") == (data["login"], data["server"]):
        raise Refused("this broker account is already registered as the default terminal")
    offset = clock_offset(data)
    try:
        answer = bp.bind(name, data["server"], symbol, data["login"], offset, rs.support())
    except bp.Refused as refusal:
        raise Refused(str(refusal)) from None
    env = env_of(name)
    os.environ["VSIGNAL_MT5_FILES"] = env["VSIGNAL_MT5_FILES"]
    workers.configure(binding=env["VSIGNAL_MT5_DEMO_BINDING"], login=data["login"],
                      server=data["server"], symbol=symbol, offset=offset)
    bp.startup(root(name), symbol)
    return answer


def approve(spread: str, days: int) -> dict:
    """The owner's read-only monitoring approval for the selected terminal: bounds, no window.

    New, or renewed. The server clock is measured again from a moving quote; a renewal never
    widens anything else that the owner approved before.
    """
    from app.local_gold import ApprovedPolicy

    if not 1 <= days <= POLICY_DAYS:
        raise Refused(f"approval term 1–{POLICY_DAYS} days")
    now = rs.now_utc().replace(microsecond=0)
    book = rs.fresh_book(now, flat=False)
    server, symbol = rs.identity()
    try:
        limit = Decimal(spread)
    except InvalidOperation:
        raise Refused("invalid spread") from None
    if not (limit.is_finite() and 0 < limit <= 5):
        raise Refused("spread limit must be 0–5")
    path = rs.template_path()
    try:
        before = json.loads(path.read_text())
    except (OSError, ValueError):
        before = {}
    measured = workers.offset()
    if measured is None:
        raise Refused("HUB_MISSING")
    offset = measured
    if offset != book["broker_utc_offset_seconds"]:  # the broker's clock changed (DST)
        found = workers.configured()
        workers.configure(binding=found["account_binding"], login=found["account_login"],
                          server=server, symbol=symbol, offset=offset)
    day = f"{now:%Y%m%d}"
    template = {**TEMPLATE, **{k: v for k, v in before.items() if v is not None},
                "server": server, "symbol": symbol,
                "source_rights_id": before.get("source_rights_id")
                or f"owner-own-demo-readonly-{day}",
                "broker_utc_offset_seconds": offset,
                "utc_dst_proof_id": f"measured-{server.replace(' ', '_')[:24]}-{offset}-{day}",
                "quote_policy_id": f"owner-approved-readonly-{day}", "max_spread": str(limit),
                "template_valid_until_utc": (now + timedelta(days=days)).isoformat()}
    ApprovedPolicy.model_validate({  # what a session will mint from it must already be valid
        **{k: v for k, v in template.items() if k != "template_valid_until_utc"},
        "approval_id": "owner-session-check", "timeframe": "M15", "valid_from_utc": now,
        "valid_until_utc": now + timedelta(hours=1), "host_clock_proof_id": "check"})
    path.parent.mkdir(mode=0o700, exist_ok=True)
    rs.replace_private(path, json.dumps(template, indent=1))
    rs.ledger({"event": "MONITORING_APPROVED", "server": server, "symbol": symbol,
               "max_spread": str(limit), "valid_until_utc": template["template_valid_until_utc"],
               "at_utc": now.isoformat()})
    return {"server": server, "symbol": symbol,
            "valid_until_utc": template["template_valid_until_utc"]}


def finish() -> dict:
    """The enrolled account reads its own terminal. Still inactive and unauthorized."""
    from app.platform.identity import Principal
    from app.platform.workspace import Workspace

    user, _ = rs.bound_user()
    ledger = Workspace.of(Principal(user_id=user, kind="SESSION", email="")).store()
    if ledger.connection().get("kind") != "MT5_LOCAL":
        ledger.set_connection({"kind": "MT5_LOCAL", "connected_utc": rs.now_utc().isoformat()})
    return {"connected": True}


def upgrade() -> dict:
    """Move the selected account's terminal to the one EA. Everything replaced is kept first.

    Identity comes from this account's own profile and its own current book; nothing of another
    account is read. The launcher restarts the terminal afterwards."""
    no_session()
    book = rs.fresh_book(rs.now_utc(), flat=True)
    server, symbol = rs.identity()
    home = workers.files().parents[2]
    kept = rs.support() / "terminal-backup" / f"{home.name}-{rs.now_utc():%Y%m%dT%H%M%S%f}"
    kept.mkdir(mode=0o700, parents=True)
    mql = workers.files().parent
    for source in (*mql.glob("Experts/VSig*.ex5"), *mql.glob("Presets/VSig*.set"),
                   *home.glob("wine-prefix/drive_c/vsignal-*.ini"),
                   home / "launch-readonly.command"):
        if source.is_file():
            shutil.copy2(source, kept / source.name)
    if (mql / "Profiles/Charts/Default").is_dir():
        shutil.copytree(mql / "Profiles/Charts/Default", kept / "charts")
    reviewed = book["symbol_spec"].get("commission_reviewed") is True
    fee = str(book["symbol_spec"]["commission_per_lot"]) if reviewed else ""
    if not fee:  # two earlier EAs may take turns in that file; the owner's own answer is durable
        path = rs.support() / "demo-policies.jsonl"
        for line in path.read_text().splitlines() if path.exists() else ():
            entry = json.loads(line)
            if entry.get("event") == "AUTHORIZED" and (
                    entry.get("account_binding") == book["account_binding"]):
                fee = entry["commission_per_lot"]
    workers.configure(binding=book["account_binding"], login=os.environ["VSIGNAL_MT5_DEMO_LOGIN"],
                      server=server, symbol=symbol, offset=book["broker_utc_offset_seconds"],
                      commission=fee)
    bp.startup(home, symbol)
    script = home / "launch-readonly.command"
    text = script.read_text()
    line = re.sub(r"terminal64\.exe\" /portable.*", "terminal64.exe\" /portable "
                  "'/config:C:\\\\vsignal-start.ini'", text)
    if line.count("vsignal-start.ini") != 1:
        raise Refused("terminal launcher script is unrecognized")
    script.write_text(line)
    return {"upgraded": home.name, "backup": kept.name}


def owner_store():
    from app.platform.identity import Principal, Store

    found = guide.owner_and_active()
    if found is None:
        raise Refused("no Victory AI account exists on this Mac")
    return Store(rs.state_dir() / "platform.db"), Principal(
        user_id=found[1], kind="SESSION", email="", owner_id=found[0])


def rename(account: str, label: str) -> dict:
    from app.platform.identity import Conflict

    store, who = owner_store()
    label = " ".join(label.split())
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]{1,39}", label):
        raise Refused("account name must have 2–40 letters, numbers, periods, hyphens, or spaces")
    try:
        store.rename_broker_account(who.owner, account, label, rs.now_utc())
    except Conflict as refusal:
        raise Refused(str(refusal)) from None
    return {"renamed": account, "label": label}


def no_session() -> None:
    for file in ("readonly-session.json", "demo-session.json", "mobile-test.json"):
        if (rs.support() / file).exists():
            raise Refused("end active sessions and permissions first")


def disconnect() -> dict:
    """The selected account stops reading its terminal; its host enrolment ends."""
    from app.platform.identity import Principal, Store
    from app.platform.workspace import Workspace

    no_session()
    user, device = rs.bound_user()
    ws = Workspace.of(Principal(user_id=user, kind="SESSION", email=""))
    if ws.demo_execution_policy_path().exists():
        raise Refused("revoke this account’s Demo authorization first")
    ws.store().set_connection(None)
    store = Store(rs.state_dir() / "platform.db")
    with store.open() as db:
        db.execute("UPDATE agents SET revoked=1 WHERE user_id=? AND device_id=?", (user, device))
    (rs.agent_dir() / "agent-auth.json").unlink(missing_ok=True)
    return {"disconnected": True}


def remove(account: str) -> dict:
    """Off the list. The terminal folder, its login, and every ledger stay on this Mac."""
    from app.api import platform as api
    from app.platform.identity import Conflict

    no_session()
    store, who = owner_store()
    found = api.remove_blockers(store, who, account, datetime.now(UTC))
    if found:
        raise Refused("account cannot be removed: " + ", ".join(found))
    candidates = {*guide.profiles(), *names()} - {"default"}
    profile = next((key for key in sorted(candidates)
                    if account in (guide.account_of(rs.state_dir() / "profiles" / key),
                                   note(key).get("account_id"))), None)
    try:
        store.remove_broker_account(who.owner, account, datetime.now(UTC))
    except Conflict as refusal:
        raise Refused(str(refusal)) from None
    kept = []
    if profile:
        target = rs.support() / "profiles-removed" / f"{profile}-{rs.now_utc():%Y%m%dT%H%M%S}"
        target.mkdir(mode=0o700, parents=True)
        auth = rs.state_dir() / "profiles" / profile / "agent-auth.json"
        for path in (rs.support() / "profiles" / f"{profile}.env", template_of(profile),
                     note_path(profile), auth):
            if path.exists():
                shutil.move(path, target / path.name)
                kept.append(path.name)
    return {"removed": account, "kept": kept}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="onboarding")
    sub = parser.add_subparsers(dest="command", required=True)
    new = sub.add_parser("add")
    new.add_argument("name")
    new.add_argument("label")
    sub.add_parser("experts").add_argument("name")
    sub.add_parser("startup").add_argument("name")
    facts = sub.add_parser("bind")
    facts.add_argument("name")
    facts.add_argument("symbol")
    ok = sub.add_parser("approve")
    ok.add_argument("--spread", required=True)
    ok.add_argument("--days", type=int, required=True)
    other = sub.add_parser("rename")
    other.add_argument("account")
    other.add_argument("label")
    sub.add_parser("remove").add_argument("account")
    for command in ("status", "finish", "disconnect", "upgrade"):
        sub.add_parser(command)
    args = parser.parse_args(argv)
    try:
        if args.command in ("add", "experts", "bind", "startup"):
            bp.checked(args.name)
        answer = {
            "status": status, "finish": finish, "disconnect": disconnect,
            "upgrade": upgrade,
            "add": lambda: add(args.name, args.label),
            "experts": lambda: refresh_experts(args.name),
            "startup": lambda: restore_startup(args.name),
            "bind": lambda: bind(args.name, args.symbol),
            "approve": lambda: approve(args.spread, args.days),
            "rename": lambda: rename(args.account, args.label),
            "remove": lambda: remove(args.account),
        }[args.command]()
        print(json.dumps(answer, ensure_ascii=False))
    except (Refused, bp.Refused, OSError, ValueError) as refusal:
        text = str(refusal) if isinstance(refusal, Refused | bp.Refused) else (
            f"data cannot be read ({type(refusal).__name__})")
        for code, words in CODES.items():
            text = text.replace(code, words)
        print(json.dumps({"refused": rs.explain(text)}, ensure_ascii=False))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
