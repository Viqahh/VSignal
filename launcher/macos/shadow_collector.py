#!/usr/bin/env python3
"""Prepare, install, inspect or remove the read-only shadow collector. Owner-run.

  prepare <full merged SHA>   build an isolated release and write (not install) its job
  install                     owner step: register the prepared job with launchd
  status | run-once | uninstall

The collector shares nothing with the VSignal runtime: own release, own venv (numpy only),
own data directory, no credentials, no account state. Its sandbox denies the network, process
launch, all writes outside its data directory, and reads of VSignal state and the EA's files.
"""

from __future__ import annotations

import io
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tarfile
from datetime import UTC, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HOME = Path.home()
BASE = HOME / "Library/Application Support/VSignal-shadow"
DATA = HOME / "VSignal-data/shadow"
LABEL = "com.vsignal.shadow-collector"
AGENT = HOME / f"Library/LaunchAgents/{LABEL}.plist"
NUMPY = "numpy==2.5.3"
PATHS = [f"services/engine/research/{p}" for p in (
    "__init__.py", "adaptive_mvp/__init__.py", "adaptive_mvp/data.py", "adaptive_mvp/sim.py",
    "adaptive_mvp/preregistration.json", "shadow")]
TIMES = ((0, 30), (6, 30), (12, 30), (18, 30))  # local time; a missed run fires on wake


def sandbox() -> str:
    app = HOME / "Library/Application Support"
    return f"""(version 1)
(allow default)
(deny network*)
(deny process-fork)
(deny file-write*)
(allow file-write* (subpath "{DATA}") (literal "/dev/null"))
(deny file-read* (subpath "{app}/VSignal") (subpath "{app}/VSignal-MT5-Demo-Offline")
  (subpath "{HOME}/Library/Keychains") (regex #"/MQL5/Files/") (regex #"/Config/accounts"))
"""


def job(release: Path) -> dict:
    return {
        "Label": LABEL,
        "ProgramArguments": [
            "/usr/bin/sandbox-exec", "-f", str(release / "collector.sb"),
            str(release / "venv/bin/python"), "-I", str(release / "entry.py")],
        "StartCalendarInterval": [{"Hour": h, "Minute": m} for h, m in TIMES],
        "RunAtLoad": True, "ProcessType": "Background", "LowPriorityIO": True, "Nice": 15,
        "Umask": 0o077, "ThrottleInterval": 300, "WorkingDirectory": str(release),
        "EnvironmentVariables": {"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1",
                                 "OMP_NUM_THREADS": "1", "VECLIB_MAXIMUM_THREADS": "1"},
        "StandardOutPath": str(DATA / "collector.log"),
        "StandardErrorPath": str(DATA / "collector.log"),
    }


ENTRY = '''import sys
sys.path.insert(0, {root!r})
from research.shadow import collect
sys.exit(collect.main())
'''


def build(sha: str, base: Path) -> Path:
    release = base / "releases" / f"{sha[:12]}-{datetime.now(UTC):%Y%m%dT%H%M%S}"
    release.mkdir(mode=0o700, parents=True)
    blob = subprocess.run(["git", "-C", str(REPO), "archive", sha, *PATHS],
                          capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(blob)) as tar:
        tar.extractall(release, filter="data")
    python = shutil.which("python3.13")
    if not python:
        raise RuntimeError("Python 3.13 is required")
    subprocess.run([python, "-m", "venv", str(release / "venv")], check=True)
    py = release / "venv/bin/python"
    subprocess.run([py, "-m", "pip", "install", "-q", "--only-binary", ":all:", NUMPY], check=True)
    root = release / "services/engine"
    # Refuses a release whose code differs from what the candidates were frozen against.
    subprocess.run([py, "-I", "-c",
                    f"import sys; sys.path.insert(0, {str(root)!r}); "
                    "from research.shadow import freeze; "
                    "[freeze.load(p.stem) for p in freeze.DIR.glob('*.json')]"], check=True)
    (release / "entry.py").write_text(ENTRY.format(root=str(root)))
    (release / "collector.sb").write_text(sandbox())
    (release / f"{LABEL}.plist").write_bytes(plistlib.dumps(job(release)))
    (release / "APPROVED_COMMIT").write_text(sha + "\n")
    return release


def prepare(sha: str) -> None:
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise RuntimeError("pass one full merged SHA")
    subprocess.run(["git", "-C", str(REPO), "merge-base", "--is-ancestor", sha, "origin/main"],
                   check=True)
    BASE.mkdir(mode=0o700, exist_ok=True)
    release = build(sha, BASE)
    link = BASE / "prepared"
    if link.is_symlink():
        link.unlink()
    link.symlink_to(release, target_is_directory=True)
    print(f"PREPARED (not installed): {release}")


def prepared() -> Path:
    link = BASE / "prepared"
    if not link.is_symlink():
        raise RuntimeError("nothing is prepared")
    return link.resolve()


def launchctl(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["launchctl", *args], capture_output=True, text=True)


def install() -> None:
    release = prepared()
    if sys.stdin.isatty():
        if input(f"Install {LABEL} from {release.name}? Type INSTALL: ").strip() != "INSTALL":
            raise RuntimeError("not confirmed")
    else:
        raise RuntimeError("install is an interactive owner step")
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    launchctl("bootout", f"gui/{os.getuid()}/{LABEL}")
    AGENT.parent.mkdir(exist_ok=True)
    shutil.copyfile(release / f"{LABEL}.plist", AGENT)
    AGENT.chmod(0o600)
    done = launchctl("bootstrap", f"gui/{os.getuid()}", str(AGENT))
    if done.returncode:
        AGENT.unlink()
        raise RuntimeError(f"launchd refused the job: {done.stderr.strip()}")
    print(f"INSTALLED: {LABEL}")


def uninstall() -> None:
    """Stops and removes the job. Ledgers, verdicts and backups are never touched."""
    launchctl("bootout", f"gui/{os.getuid()}/{LABEL}")
    AGENT.unlink(missing_ok=True)
    print("REMOVED; ledgers kept in", DATA)


def status() -> None:
    loaded = launchctl("print", f"gui/{os.getuid()}/{LABEL}").returncode == 0
    path = DATA / "status.json"
    print(json.dumps({
        "job_installed": AGENT.exists(), "job_loaded": loaded,
        "prepared": prepared().name if (BASE / "prepared").is_symlink() else None,
        "last": json.loads(path.read_text()) if path.exists() else None}, indent=1))


def run_once() -> int:
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    spec = job(prepared())
    return subprocess.run(spec["ProgramArguments"], cwd=spec["WorkingDirectory"],
                          env={**spec["EnvironmentVariables"], "HOME": str(HOME)}).returncode


if __name__ == "__main__":
    try:
        command = sys.argv[1:] or ["status"]
        if command[0] == "prepare" and len(command) == 2:
            prepare(command[1])
        elif command == ["install"]:
            install()
        elif command == ["uninstall"]:
            uninstall()
        elif command == ["run-once"]:
            raise SystemExit(run_once())
        elif command == ["status"]:
            status()
        else:
            raise RuntimeError("usage: prepare <sha> | install | status | run-once | uninstall")
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
