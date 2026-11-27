"""Prepare one more isolated MT5 terminal for observation. Places no order, opens no network.

    broker_profile.py terminal NAME --from DIR --experts DIR   # before the owner logs in
    broker_profile.py bind NAME --server S --symbol SYM --offset SECONDS   # login on stdin

Copies only program files from an existing isolated terminal: no account, password,
broker database, log, chart or MQL5 file crosses over, so nothing of one broker reaches
another. The terminal gets its own folder, wine prefix and write sandbox. The owner logs
in inside it. The account binding is minted here and kept in owner-only files.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import shutil
import sys
from pathlib import Path

PROGRAMS = ("terminal64.exe", "MetaEditor64.exe")
EXPERTS = ("VSignal.ex5",)
WINE = "/Applications/MetaTrader 5.app/Contents/SharedSupport/wine/bin/wine"


class Refused(RuntimeError):
    pass


def private(path: Path, text: str, mode: int = 0o600) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
    try:
        os.write(fd, text.encode())
    finally:
        os.close(fd)


def checked(name: str) -> str:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,31}", name) or name == "default":
        raise Refused("the name needs lowercase letters, digits or dashes")
    return name


def terminal(name: str, source: Path, experts: Path, support: Path) -> dict:
    checked(name)
    for program in PROGRAMS:
        if not (source / program).is_file():
            raise Refused(f"{program} is missing from the source terminal")
    for expert in EXPERTS:
        if not (experts / expert).is_file():
            raise Refused(f"{expert} (no-send build) is missing")
    root = support.parent / f"VSignal-MT5-{name}"
    if root.exists():
        raise Refused("this terminal already exists")
    terminal = root / "terminal"
    for folder in (root, terminal, root / "home", root / "tmp", root / "wine-prefix",
                   terminal / "MQL5", terminal / "MQL5/Experts", terminal / "MQL5/Files"):
        folder.mkdir(mode=0o700)
    for program in PROGRAMS:
        shutil.copy2(source / program, terminal / program)
    for expert in EXPERTS:
        shutil.copy2(experts / expert, terminal / "MQL5/Experts" / expert)
    others = [path for path in support.parent.glob("VSignal-MT5-*") if path != root]
    others.append(support.parent / "net.metaquotes.wine.metatrader5")
    private(root / "sandbox.sb", "\n".join([
        "(version 1)", "(allow default)", "(deny file-write*)",
        f'(allow file-write* (subpath "{root}"))',
        f'(allow file-write* (subpath "/private/tmp/.wine-{os.getuid()}"))',
        '(allow file-write* (literal "/dev/null"))',
        *(f'(deny file-read* (subpath "{path}"))' for path in others),
        f'(deny file-read* (subpath "{support}"))', ""]))
    private(root / "launch-readonly.command", f"""#!/bin/zsh
# Isolated read-only terminal for broker profile {name}. Log in inside it yourself.
set -euo pipefail
root="${{0:A:h}}"
cd "$root/terminal"
exec env -i HOME="$root/home" TMPDIR="$root/tmp" WINEPREFIX="$root/wine-prefix" WINEARCH=win64 \\
  WINEDEBUG=-all LANG=C PATH='/usr/bin:/bin' sandbox-exec -f "$root/sandbox.sb" \\
  '{WINE}' "$root/terminal/terminal64.exe" /portable '/config:C:\\vsignal-start.ini'
""", 0o700)
    startup(root, "")
    return {"profile": name, "terminal": str(root / "launch-readonly.command")}


def startup(root: Path, symbol: str) -> None:
    """The documented MT5 start configuration: the terminal attaches the one EA by itself.
    Its trading permission is the terminal's own setting; without a Demo session the EA and
    every worker it may open are readers."""
    drive = root / "wine-prefix/drive_c"
    drive.mkdir(parents=True, exist_ok=True)
    charts = root / "terminal/MQL5/Profiles/Charts/Default"
    attached = any("path=Experts\\VSignal.ex5".encode("utf-16le") in chart.read_bytes()
                   for chart in charts.glob("chart*.chr"))
    (drive / "vsignal-start.ini").write_text("\r\n".join([
        "[Experts]", "Enabled=1", "AllowLiveTrading=1", "AllowDllImport=0", "",
        *([] if attached else ["[StartUp]", "Expert=VSignal",
                              *([f"Symbol={symbol}"] if symbol else []), "Period=M15"]), ""]))


def bind(name: str, server: str, symbol: str, login: str, offset: int, support: Path) -> dict:
    """The owner's own facts, read from the terminal they logged in to."""
    checked(name)
    if not re.fullmatch(r"[A-Za-z0-9._ -]{1,64}", server) or server != server.strip():
        raise Refused("invalid server name")
    if not re.fullmatch(r"[A-Za-z0-9._#-]{1,32}", symbol):
        raise Refused("invalid symbol")
    if not re.fullmatch(r"[0-9]{4,16}", login) or not -50400 <= offset <= 50400:
        raise Refused("invalid login or offset")
    root = support.parent / f"VSignal-MT5-{name}"
    terminal = root / "terminal"
    profile = support / "profiles" / f"{name}.env"
    if not (terminal / "MQL5/Files").is_dir():
        raise Refused("prepare this terminal first")
    if profile.exists():
        raise Refused("this profile is already bound")
    profile.parent.mkdir(mode=0o700, exist_ok=True)
    binding = secrets.token_hex(16)
    private(profile, "\n".join([
        f"VSIGNAL_MT5_FILES={terminal / 'MQL5/Files'}",
        f"VSIGNAL_MT5_LAUNCHER={root / 'launch-readonly.command'}",
        f"VSIGNAL_MT5_DEMO_BINDING={binding}", f"VSIGNAL_MT5_DEMO_LOGIN={login}",
        f"VSIGNAL_MT5_DEMO_SERVER={server}", f"VSIGNAL_MT5_DEMO_SYMBOL={symbol}", ""]))
    return {"profile": name, "terminal": str(root / "launch-readonly.command")}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="broker_profile")
    sub = parser.add_subparsers(dest="command", required=True)
    new = sub.add_parser("terminal")
    new.add_argument("name")
    new.add_argument("--from", dest="source", type=Path, required=True)
    new.add_argument("--experts", type=Path, required=True)
    facts = sub.add_parser("bind")
    facts.add_argument("name")
    facts.add_argument("--server", required=True)
    facts.add_argument("--symbol", required=True)
    facts.add_argument("--offset", type=int, required=True)
    args = parser.parse_args(argv)
    support = Path(os.environ.get("VSIGNAL_SUPPORT")
                   or Path.home() / "Library/Application Support/VSignal")
    try:
        if args.command == "terminal":
            result = terminal(args.name, args.source, args.experts, support)
        else:
            result = bind(args.name, args.server, args.symbol, sys.stdin.readline(32).strip(),
                          args.offset, support)
        print(json.dumps(result))
    except (Refused, OSError) as refusal:
        print(json.dumps({"refused": str(refusal)}))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
