"""One VSignal EA per terminal, and the internal workers it opens and closes by itself.

The owner attaches `VSignal` once. It reads; it holds no order and no notification code. It opens
the candle observers always, `VSignalTrader` only while a Demo session stands and
`VSignalNotifier` only while a notification grant stands, because this module names them in
`VSignalWorkers.txt` and takes the name away when the authorization ends; the hub then closes it
within seconds. The files lie in the terminal unloaded: MetaTrader only opens an EA it found when
it started. A name or a file is not permission: session file, command and grant still decide.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import readonly_session as rs  # noqa: E402
from readonly_session import Refused  # noqa: E402

HUB = "VSignal.ex5"
EXPERTS = {"m15": "VSignalCandles.ex5", "h1": "VSignalCandles.ex5",
           "trader": "VSignalTrader.ex5", "notifier": "VSignalNotifier.ex5"}
PERIODS = {"m15": (0, 15), "h1": (1, 1), "trader": (0, 1), "notifier": (0, 1)}
ALWAYS = ("m15", "h1")
FRESH = timedelta(seconds=15)
LEGACY = ("VSigDemoBridge", "VSigDemoTrader", "VSigNotifier", "VSigGoldAutoSnapshot",
          "VSigDiscover")


def files() -> Path:
    return Path(os.environ["VSIGNAL_MT5_FILES"])


def experts() -> Path:
    return files().parent / "Experts"


def write(path: Path, text: str, encoding: str = "ascii") -> None:
    """Whole or not at all: the EA never reads half a file."""
    part = path.with_name(path.name + ".part")
    part.unlink(missing_ok=True)
    fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        os.write(fd, text.encode(encoding))
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(part, path)


def fields(path: Path) -> dict[str, str]:
    try:
        return dict(line.split("=", 1) for line in path.read_text().split("\n") if "=" in line)
    except OSError:
        return {}


def read(path: Path) -> dict[str, str]:
    return {key: value.strip() for key, value in fields(path).items()}


def template(name: str, symbol: str) -> str:
    kind, size = PERIODS[name]
    expert = EXPERTS[name].removesuffix(".ex5")
    trade = 1 if name == "trader" else 0  # never more than the hub itself was given
    return "\r\n".join([
        "<chart>", f"symbol={symbol}", f"period_type={kind}", f"period_size={size}", "<expert>",
        f"name={expert}", f"path=Experts\\{expert}.ex5", f"expertmode={trade}", "<inputs>",
        "</inputs>", "</expert>", "<window>", "height=100.000000", "objects=0", "<indicator>",
        "name=Main", "path=", "apply=1", "show_data=1", "scale_inherit=0", "</indicator>",
        "</window>", "</chart>", ""])


def configure(*, binding: str, login: str, server: str, symbol: str, offset: int,
              commission: str = "") -> None:
    """This account's identity for its own terminal. The terminal still has to agree."""
    import capability

    target = files()
    for expert in sorted({HUB, *EXPERTS.values()}):
        shutil.copyfile(capability.expert(expert), experts() / expert)
        os.chmod(experts() / expert, 0o600)
    for name in EXPERTS:
        write(target / f"VSignalWorker_{name}.tpl", template(name, symbol), "utf-16")
    current = read(target / "VSignalConfig.txt")
    if commission == "" and current.get("account_binding") == binding:
        commission = current.get("commission_per_lot", "")  # the owner's reviewed figure stays
    write(target / "VSignalConfig.txt", "".join(f"{key}={value}\r\n" for key, value in (
        ("schema", 1), ("account_binding", binding), ("account_login", login),
        ("server", server), ("symbol", symbol), ("utc_offset_seconds", offset),
        ("commission_per_lot", commission))))
    if not (target / "VSignalWorkers.txt").exists() or read(
            target / "VSignalWorkers.txt").get("account_binding") != binding:
        wanted(binding, set(ALWAYS))


def wanted(binding: str, names: set[str]) -> None:
    write(files() / "VSignalWorkers.txt", f"account_binding={binding}\r\n" + "".join(
        f"{name}={int(name in names)}\r\n" for name in EXPERTS))


def current() -> set[str]:
    found = read(files() / "VSignalWorkers.txt")
    return {name for name in EXPERTS if found.get(name) == "1"}


def configured() -> dict[str, str]:
    found = read(files() / "VSignalConfig.txt")
    if found.get("schema") != "1" or (
            found.get("account_binding") != os.environ.get("VSIGNAL_MT5_DEMO_BINDING")):
        return {}
    return found


def enable(name: str) -> None:
    import capability

    binding = configured().get("account_binding")
    if not binding:
        raise Refused("HUB_NOT_READY")
    path = experts() / EXPERTS[name]
    if not path.is_file() or (
            capability.digest(path) != capability.digest(capability.expert(EXPERTS[name]))):
        raise Refused("HUB_OUTDATED")  # only the release's own worker is ever opened
    wanted(binding, current() | {name} | set(ALWAYS))


def disable(name: str) -> None:
    """Never fails: an authorization is already gone when this runs."""
    try:
        found = read(files() / "VSignalWorkers.txt")
        if found.get("account_binding"):
            wanted(found["account_binding"], (current() - {name}) | set(ALWAYS))
        (files() / f"VSignal{name.capitalize()}State.json").unlink(missing_ok=True)
    except (OSError, KeyError):
        pass


def report(name: str, now: datetime | None = None) -> dict:
    """A fresh report of the hub or a worker for this very account, or nothing."""
    try:
        path = files() / f"VSignal{name.capitalize()}{'' if name == 'hub' else 'State'}.json"
        document = json.loads(path.read_text())
        age = (now or datetime.now(UTC)) - datetime.fromisoformat(document["read_at_utc"])
        if not timedelta(seconds=-5) <= age <= FRESH:
            return {}
        if name != "hub" and document["account_binding"] != os.environ.get(
                "VSIGNAL_MT5_DEMO_BINDING"):
            return {}
        return document
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def hub_problem() -> str:
    """Why the one EA is not serving this account, or nothing."""
    hub = report("hub")
    if not hub:
        return "HUB_MISSING"
    if not hub.get("bound"):
        return "HUB_NOT_READY"
    if not hub.get("connected"):
        return "TERMINAL_OFFLINE"
    if not hub.get("identity") or hub.get("account_binding") != os.environ.get(
            "VSIGNAL_MT5_DEMO_BINDING"):
        return "HUB_WRONG_ACCOUNT"
    return ""


def outdated() -> bool:
    """The terminal holds an earlier release's EA. It still works; an update is offered."""
    import capability

    try:
        return any(capability.digest(experts() / name) != capability.digest(
            capability.expert(name)) for name in {HUB, *EXPERTS.values()})
    except (OSError, Refused):
        return True


def offset() -> int | None:
    """The server clock the hub measures now, as a whole quarter hour."""
    raw = report("hub").get("measured_offset")
    if not isinstance(raw, int) or isinstance(raw, bool):
        return None
    rounded = round(raw / 900) * 900
    return rounded if abs(raw - rounded) <= 60 and abs(rounded) <= 50400 else None
