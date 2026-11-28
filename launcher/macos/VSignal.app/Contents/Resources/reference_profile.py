"""Prepare an isolated MT5/Wine reference terminal without an account or session."""

from __future__ import annotations

import argparse
import json
import os
import plistlib
import shutil
from pathlib import Path

from broker_profile import PROGRAMS, WINE, Refused, private


def create_app(root: Path) -> Path:
    """Give the isolated profile its own GUI entry, without using Terminal.app."""
    app = root / "ReferenceTerminal.app"
    macos = app / "Contents/MacOS"
    macos.mkdir(mode=0o700, parents=True, exist_ok=False)
    info = {
        "CFBundleIdentifier": "com.vsignal.reference-mt5",
        "CFBundleName": "Victory AI Reference MT5",
        "CFBundleExecutable": "ReferenceTerminal",
        "CFBundlePackageType": "APPL",
    }
    private(app / "Contents/Info.plist", plistlib.dumps(info).decode())
    private(macos / "ReferenceTerminal", '''#!/bin/zsh
set -euo pipefail
root="${0:A:h:h:h:h}"
exec "$root/launch-reference.command"
''', 0o700)
    return app


def prepare(source: Path, expert: Path, root: Path, support: Path,
            wine_template: Path) -> Path:
    if root.exists() or root.is_symlink():
        raise Refused("reference terminal already exists")
    if not root.is_absolute() or root.parent != support.parent:
        raise Refused("reference terminal must be a separate support sibling")
    if any(not (source / name).is_file() for name in PROGRAMS) or not expert.is_file():
        raise Refused("MT5 program files or compiled reference EA are missing")
    if (not (wine_template / "vsignal-compiler-only.marker").is_file()
        or not (wine_template / "prefix/drive_c/windows").is_dir()
        or (wine_template / "terminal64.exe").exists()
        or any((wine_template / "prefix").rglob("accounts.dat"))):
        raise Refused("a compiler-only Wine prefix is required")
    folders = (root, root / "terminal", root / "home", root / "tmp",
               root / "terminal/MQL5/Experts", root / "terminal/MQL5/Files")
    for folder in folders:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    shutil.copytree(wine_template / "prefix", root / "wine-prefix", symlinks=True)
    for name in PROGRAMS:
        shutil.copy2(source / name, root / "terminal" / name)
    shutil.copy2(expert, root / "terminal/MQL5/Experts/VSignalReference.ex5")
    others = [path for path in support.parent.glob("VSignal-MT5-*") if path != root]
    others.append(support.parent / "net.metaquotes.wine.metatrader5")
    private(root / "sandbox.sb", "\n".join([
        "(version 1)", "(allow default)", "(deny file-write*)",
        f'(allow file-write* (subpath "{root}"))',
        f'(allow file-write* (subpath "/private/tmp/.wine-{os.getuid()}"))',
        '(allow file-write* (literal "/dev/null"))',
        *(f'(deny file-read* (subpath "{path}"))' for path in others),
        f'(deny file-read* (subpath "{support}"))', "",
    ]))
    private(root / "wine-prefix/drive_c/vsignal-reference.ini",
            "[Experts]\r\nEnabled=1\r\nAllowLiveTrading=0\r\nAllowDllImport=0\r\n"
            "[StartUp]\r\nExpert=VSignalReference\r\nPeriod=M15\r\n")
    private(root / "launch-reference.command", f'''#!/bin/zsh
set -euo pipefail
root="${{0:A:h}}"
umask 077
chart_symbol=""
config="$root/terminal/MQL5/Files/VSignalReference.txt"
if [[ -f "$config" ]]; then
  chart_symbol=$(awk -F'|' '/^market=/{'{'}print $2; exit{'}'}' "$config")
  [[ "$chart_symbol" =~ '^[A-Za-z0-9._#-]{{1,32}}$' ]] || exit 2
fi
printf '[Experts]\\r\\nEnabled=1\\r\\nAllowLiveTrading=0\\r\\nAllowDllImport=0\\r\\n[StartUp]\\r\\nExpert=VSignalReference\\r\\nPeriod=M15\\r\\n' > "$root/wine-prefix/drive_c/vsignal-reference.ini"
if [[ -n "$chart_symbol" ]]; then
  printf 'Symbol=%s\\r\\n' "$chart_symbol" >> "$root/wine-prefix/drive_c/vsignal-reference.ini"
fi
cd "$root/terminal"
exec env -i HOME="$root/home" TMPDIR="$root/tmp" WINEPREFIX="$root/wine-prefix" WINEARCH=win64 \\
  WINEDEBUG=-all LANG=C PATH=/usr/bin:/bin sandbox-exec -f "$root/sandbox.sb" \\
  "{WINE}" "$root/terminal/terminal64.exe" /portable '/config:C:\\vsignal-reference.ini'
''', 0o700)
    create_app(root)
    return root


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--from", dest="source", type=Path, required=True)
    parser.add_argument("--expert", type=Path, required=True)
    parser.add_argument("--support", type=Path, required=True)
    parser.add_argument("--wine-template", type=Path, required=True)
    args = parser.parse_args()
    root = args.support.parent / "VSignal-Reference-MT5"
    try:
        prepare(args.source, args.expert, root, args.support, args.wine_template)
    except (OSError, Refused) as exc:
        print(json.dumps({"refused": str(exc)}))
        return 2
    print(json.dumps({"terminal": str(root / "terminal"), "account_bound": False}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
