#!/usr/bin/env python3
"""Install one explicitly chosen VSignal commit into the owner-local runtime."""

from __future__ import annotations

import io
import json
import os
import re
import shlex
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tomllib
from datetime import UTC, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SUPPORT = Path.home() / "Library/Application Support/VSignal"
RUNTIME = SUPPORT / "runtime"
STATE = SUPPORT / "state"
# The app shipped inside a release, under a name macOS does not list as an application.
BUNDLE = "launcher/macos/VSignal-bundle"
LAUNCHER = Path(__file__).parent / "VSignal.app/Contents/Resources/vsignal-launcher"
PORTS = {"engine": 8018, "web": 3017}


def config_value(name: str) -> str:
    text = (SUPPORT / "config.env").read_text()
    values = re.findall(rf"^{re.escape(name)}=(.*)$", text, re.MULTILINE)
    if len(values) != 1:
        raise RuntimeError(f"config.env needs exactly one {name}")
    raw = values[0].strip()
    parts = shlex.split(raw)
    if len(parts) != 1 and not (raw in ('""', "''") and not parts):
        raise RuntimeError(f"invalid {name} in config.env")
    return (parts[0] if parts else "").replace("$HOME", str(Path.home()))


def safe_state() -> None:
    if RUNTIME.resolve().name == "authorized-build" or any(
        (SUPPORT / name).exists()
        for name in ("demo-session.json", "mobile-test.json", "readonly-session.json")
    ):
        raise RuntimeError("a native session or authorization is in force; end it in VSignal first")
    if (SUPPORT / "config.env").stat().st_mode & 0o077:
        raise RuntimeError("config.env must be owner-only (chmod 600)")
    expected = {
        "VSIGNAL_RUNTIME_DIR": str(RUNTIME),
        "VSIGNAL_STATE_DIR": str(STATE),
        "VSIGNAL_ENGINE_PORT": "8018",
        "VSIGNAL_WEB_PORT": "3017",
        "VSIGNAL_MT5_MODE": "off",
        "VSIGNAL_AGENT_ENABLED": "false",
        "VSIGNAL_MT5_STOP_ON_QUIT": "false",
        "VSIGNAL_EXECUTION_AUTHORIZATION": "",
    }
    for name, want in expected.items():
        if config_value(name) != want:
            raise RuntimeError(f"unsafe {name}; refresh refused")
    # A Demo-capable build only starts with the bridge readonly; with the agent off
    # (checked above) neither value runs anything during a refresh.
    if config_value("VSIGNAL_MT5_DEMO_BRIDGE") not in ("off", "readonly"):
        raise RuntimeError("unsafe VSIGNAL_MT5_DEMO_BRIDGE; refresh refused")
    if any(os.environ.get(name) for name in (
        "VSIGNAL_DEMO_ORDER_SEND", "VSIGNAL_LIVE_SEND", "HOST_DEMO_COMMAND_AUTHORIZED",
        "DEMO_SEND_AUTHORIZED", "DEMO_SMOKE_SEND_REVIEW_ID", "HOST_DEMO_SMOKE_REVIEW_ID",
    )):
        raise RuntimeError("an execution gate is present in the environment")
    root = STATE / "workspaces"
    if not root.exists():
        return
    platform = sqlite3.connect(f"file:{STATE / 'platform.db'}?mode=ro", uri=True)
    if platform.execute(
        "SELECT 1 FROM user_settings WHERE key IN ('monitoring:M15','monitoring:H1') "
        "AND value='ON' LIMIT 1"
    ).fetchone():
        raise RuntimeError("monitoring is enabled")
    for workspace in root.iterdir():
        if not workspace.is_dir() or workspace.is_symlink():
            raise RuntimeError("unexpected workspace entry")
        journal = sqlite3.connect(f"file:{workspace / 'journal-M15.db'}?mode=ro", uri=True)
        state = dict(journal.execute("SELECT key,value FROM exec_state"))
        settings = json.loads(state.get("settings") or "{}")
        if (state.get("kill_switch", "1") != "1" or settings.get("mode", "DISABLED") != "DISABLED"
            or settings.get("auto_execute", False) is not False):
            raise RuntimeError("execution is not safely disabled")
    tables = {row[0] for row in platform.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "demo_commands" in tables and platform.execute(
        "SELECT 1 FROM demo_commands WHERE receipt_json IS NULL AND expires_utc>=? LIMIT 1",
        (datetime.now(UTC).isoformat(),),
    ).fetchone():
        raise RuntimeError("a broker command is still active")


def process(pid: int) -> tuple[str, str]:
    command = subprocess.run(["ps", "-p", str(pid), "-o", "command="],
                             capture_output=True, text=True).stdout.strip()
    cwd = subprocess.run(["lsof", "-a", "-p", str(pid), "-d", "cwd", "-Fn"],
                         capture_output=True, text=True).stdout
    return command, cwd


def listeners(port: int) -> set[int]:
    result = subprocess.run(["lsof", "-nP", "-t", f"-iTCP:{port}", "-sTCP:LISTEN"],
                            capture_output=True, text=True)
    return {int(line) for line in result.stdout.splitlines() if line.isdigit()}


def owned_ports() -> bool:
    seen = False
    agent_file = STATE / "run/agent.pid"
    if agent_file.exists() and process(int(agent_file.read_text().strip()))[0]:
        raise RuntimeError("an agent process is active; refresh refused")
    for service, port in PORTS.items():
        path = STATE / "run" / f"{service}.pid"
        found = listeners(port)
        if not path.exists():
            if found:
                raise RuntimeError(f"port {port} belongs to another process")
            continue
        pid = int(path.read_text().strip())
        command, cwd = process(pid)
        if not command:
            if found:
                raise RuntimeError(f"port {port} has an unowned listener")
            continue
        runtime_paths = {RUNTIME, RUNTIME.resolve()}
        if service == "engine":
            valid = "uvicorn app.main:app" in command and any(
                f"--app-dir {root}/services/engine" in command for root in runtime_paths
            )
            valid = valid and found == {pid}
        else:
            valid = "next dev" in command and any(
                f"n{root}/apps/web" in cwd for root in runtime_paths
            )
            parents = {int(subprocess.run(["ps", "-p", str(child), "-o", "ppid="],
                                          capture_output=True, text=True).stdout.strip() or 0)
                       for child in found}
            valid = valid and bool(found) and parents <= {pid} and bool(parents)
        if not valid:
            raise RuntimeError(f"{service} PID or port ownership is uncertain")
        seen = True
    return seen


def health() -> None:
    import urllib.request
    with urllib.request.urlopen("http://127.0.0.1:8018/health", timeout=5) as response:
        if response.status != 200 or b'"ok"' not in response.read():
            raise RuntimeError("engine health failed")
    with urllib.request.urlopen("http://127.0.0.1:3017/gold", timeout=10) as response:
        if response.status != 200:
            raise RuntimeError("website health failed")


def activate(candidate: Path, sha: str) -> None:
    safe_state()
    was_running = owned_ports()
    subprocess.run([LAUNCHER, "stop"], check=True)
    if any(listeners(port) for port in PORTS.values()):
        raise RuntimeError("a configured port remained occupied after owned shutdown")
    releases = SUPPORT / "runtime-releases"
    old_link = RUNTIME.is_symlink()
    previous = RUNTIME.resolve() if old_link else releases / f"previous-{datetime.now(UTC):%Y%m%dT%H%M%S}"
    switched = False
    try:
        if old_link:
            RUNTIME.unlink()
        else:
            RUNTIME.rename(previous)
        RUNTIME.symlink_to(candidate, target_is_directory=True)
        switched = True
        subprocess.run([LAUNCHER, "check"], check=True, stdout=subprocess.DEVNULL)
        subprocess.run([LAUNCHER, "start"], check=True)
        health()
        if not was_running:
            subprocess.run([LAUNCHER, "stop"], check=True)
    except BaseException:
        subprocess.run([LAUNCHER, "stop"], check=False, stdout=subprocess.DEVNULL)
        if switched:
            RUNTIME.unlink()
        if old_link:
            RUNTIME.symlink_to(previous, target_is_directory=True)
        elif previous.exists():
            previous.rename(RUNTIME)
        if was_running:
            subprocess.run([LAUNCHER, "start"], check=False, stdout=subprocess.DEVNULL)
        raise
    print(f"PASS: runtime now uses {sha}; previous runtime retained at {previous}")


def build_panel(candidate: Path) -> None:
    """The control panel, compiled from this commit's own source into its own bundle."""
    source = candidate / "launcher/macos/panel/VSignalPanel.swift"
    if source.is_file():
        subprocess.run(["/usr/bin/swiftc", "-O", "-parse-as-library", "-target",
                        "arm64-apple-macos14.0", source, "-o",
                        candidate / BUNDLE / "Contents/MacOS/VSignalPanel"], check=True)


def install_app(candidate: Path) -> None:
    """The app that belongs to this runtime, so the two can never drift apart.

    The installed one is kept under a name macOS does not open as an application.
    """
    source, app = candidate / BUNDLE, Path.home() / "Applications/VSignal.app"
    if not source.is_dir():
        return
    if app.exists():
        kept = SUPPORT / "app-previous" / f"{datetime.now(UTC):%Y%m%dT%H%M%S}"
        kept.parent.mkdir(mode=0o700, exist_ok=True)
        shutil.copytree(app, kept, symlinks=True)
    app.parent.mkdir(exist_ok=True)
    # A running executable is replaced, never written into.
    (app / "Contents/MacOS/VSignalPanel").unlink(missing_ok=True)
    shutil.copytree(source, app, symlinks=True, dirs_exist_ok=True)
    for extra in (path for path in app.rglob("*") if path.is_file()
                  and "__pycache__" not in path.parts
                  and not (source / path.relative_to(app)).exists()):
        extra.unlink()  # a file an older app had; the kept copy still has it


def main(sha: str) -> None:
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise RuntimeError("pass one full approved commit SHA")
    if subprocess.run(["git", "-C", str(REPO), "cat-file", "-t", sha],
                      capture_output=True, text=True, check=True).stdout.strip() != "commit":
        raise RuntimeError("SHA does not identify a commit")
    safe_state()
    if not RUNTIME.is_dir():
        raise RuntimeError("existing runtime missing; account data was not touched")
    releases = SUPPORT / "runtime-releases"
    releases.mkdir(mode=0o700, exist_ok=True)
    candidate = releases / f"{sha[:12]}-{datetime.now(UTC):%Y%m%dT%H%M%S}"
    candidate.mkdir(mode=0o700)
    paths = ["apps/web", "services/engine/app", "services/engine/pyproject.toml",
             "services/engine/research/__init__.py", "services/engine/research/adaptive_mvp",
             "services/engine/research/shadow",
             "mt5", "launcher/macos/python-pins.txt", "launcher/macos/VSignal.app",
             "launcher/macos/panel"]
    archive = subprocess.run(["git", "-C", str(REPO), "archive", sha, *paths],
                             capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(candidate, filter="data")
    (candidate / "launcher/macos/VSignal.app").rename(candidate / BUNDLE)
    build_panel(candidate)
    (candidate / "APPROVED_COMMIT").write_text(sha + "\n")
    print(f"Preparing approved commit {sha[:12]} in {candidate}", flush=True)
    python = shutil.which("python3.13")
    pnpm = shutil.which("pnpm")
    node = next((str(p) for p in (Path("/opt/homebrew/bin/node"), Path("/usr/local/bin/node")) if p.is_file()), None)
    if not python or not pnpm or not node:
        raise RuntimeError("Python 3.13, pnpm, and Node.js are required")
    package = json.loads((candidate / "apps/web/package.json").read_text())
    version = subprocess.run([pnpm, "--version"], capture_output=True, text=True, check=True).stdout.strip()
    if package["packageManager"] != f"pnpm@{version}":
        raise RuntimeError("pnpm version does not match package.json")
    subprocess.run([python, "-m", "venv", str(candidate / "services/engine/.venv")], check=True)
    venvpy = candidate / "services/engine/.venv/bin/python"
    subprocess.run([venvpy, "-m", "pip", "install", "-q", "-r",
                    candidate / "launcher/macos/python-pins.txt"], check=True)
    subprocess.run([venvpy, "-m", "pip", "check"], check=True)
    declared = tomllib.loads((candidate / "services/engine/pyproject.toml").read_text())["project"]["dependencies"]
    verify = ("from importlib.metadata import version; from packaging.requirements import Requirement; "
              "import sys; requirements=[Requirement(x) for x in sys.argv[1:]]; "
              "assert all(version(r.name) in r.specifier for r in requirements)")
    subprocess.run([venvpy, "-c", verify, *declared], check=True)
    subprocess.run([venvpy, "-c", "import app.main, mt5.vsignal_agent, research.shadow.summary"], check=True,
                   env={**os.environ, "PYTHONPATH": f"{candidate / 'services/engine'}:{candidate}"})
    subprocess.run([pnpm, "install", "--frozen-lockfile", "--silent"],
                   cwd=candidate / "apps/web", check=True)
    subprocess.run([node, "node_modules/next/dist/bin/next", "--version"],
                   cwd=candidate / "apps/web", check=True)
    for link in (candidate / "apps/web/node_modules").rglob("*"):
        if link.is_symlink() and not link.resolve().is_relative_to(candidate):
            raise RuntimeError("web dependency link leaves the candidate runtime")

    activate(candidate, sha)
    install_app(candidate)


if __name__ == "__main__":
    try:
        if len(sys.argv) != 2:
            raise RuntimeError("usage: refresh_runtime.py <full-approved-commit-sha>")
        main(sys.argv[1])
    except (OSError, ValueError, KeyError, sqlite3.Error, subprocess.CalledProcessError, RuntimeError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        raise SystemExit(1)
