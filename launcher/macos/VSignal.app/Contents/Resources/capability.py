"""The one derived build a standing owner authorization may run, and nothing else.

The default release holds every send constant False. A native Demo session or a mobile
authorization derives a copy of it with exactly its own lines changed, records the copy's
digest, and points the runtime at it. With no authorization standing, the default release is
put back. A build is a capability, never a permission: every send still needs its grant.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

import readonly_session as rs
from readonly_session import Refused

FLIPS = {
    "mobile": {
        "services/engine/app/platform/alerts.py": "MOBILE_SEND_AUTHORIZED",
        "mt5/demo_terminal.py": "HOST_MOBILE_SEND_AUTHORIZED",
    },
    "demo": {
        "services/engine/app/platform/demo_bridge.py": "DEMO_SEND_AUTHORIZED",
        "mt5/demo_terminal.py": "HOST_DEMO_COMMAND_AUTHORIZED",
    },
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def link() -> Path:
    return rs.support() / "runtime"


def derived() -> Path:
    return rs.support() / "runtime-releases" / "authorized-build"


def record_path() -> Path:
    return rs.support() / "authorized-build.json"


def record() -> dict:
    try:
        return json.loads(record_path().read_text())
    except (OSError, ValueError):
        return {}


def standing() -> list[str]:
    """Which authorizations are in force now, from the owner's own native records."""
    found = []
    for name, file in (("demo", "demo-session.json"), ("mobile", "mobile-test.json")):
        try:
            entry = json.loads((rs.support() / file).read_text())
            if rs.now_utc() < datetime.fromisoformat(entry["deadline_utc"]) and (
                    entry.get("phase") in ("ACTIVE", "GRANTED")):
                found.append(name)
        except (OSError, ValueError, KeyError):
            continue
    return sorted(found)


def build_digest(root: Path) -> str:
    """Every source file the engine and host run, by path and content."""
    h = hashlib.sha256()
    for base in ("services/engine/app", "mt5"):
        for path in sorted((root / base).rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
                h.update(f"{path.relative_to(root)}\0{digest(path)}\n".encode())
    return h.hexdigest()


def relink(target: Path) -> None:
    temporary = link().with_name("runtime.next")
    temporary.unlink(missing_ok=True)
    temporary.symlink_to(target, target_is_directory=True)
    os.replace(temporary, link())


def default_release() -> Path:
    if link().resolve() != derived().resolve():
        return link().resolve()
    known = record().get("default_runtime")
    if known and Path(known).is_dir():
        return Path(known)
    wanted = (derived() / "APPROVED_COMMIT").read_text()
    for path in sorted(derived().parent.iterdir(), reverse=True):
        if path != derived() and (path / "APPROVED_COMMIT").is_file() and (
                path / "APPROVED_COMMIT").read_text() == wanted:
            return path
    raise Refused("the default release was not found")


def flip(root: Path, names: list[str]) -> None:
    for name in names:
        for file, constant in FLIPS[name].items():
            path = root / file
            text = path.read_text()
            found = re.findall(rf"^{constant} = False$", text, re.M)
            if len(found) != 1:
                raise Refused(f"{file} does not hold {constant} exactly once")
            path.write_text(re.sub(rf"^{constant} = False$", f"{constant} = True", text,
                                   flags=re.M))


def apply() -> dict:
    """Make the runtime match what is authorized now. Services are stopped by the caller."""
    names = standing()
    default = default_release()
    current = link().resolve()
    if not names:
        if current != default:
            relink(default)
        return {"changed": current != default, "runtime": str(default), "capabilities": []}
    target = derived()
    if current == target.resolve() and record().get("capabilities") == names and (
            record().get("digest") == build_digest(target)):
        return {"changed": False, "runtime": str(target), "capabilities": names}
    if current == target.resolve():
        relink(default)
    if target.exists():
        shutil.rmtree(target)  # this module's own derived copy, never a release
    # A copy-on-write clone where the volume supports it, an ordinary copy otherwise.
    if subprocess.run(["cp", "-cR", f"{default}", f"{target}"],
                      capture_output=True).returncode != 0:
        shutil.rmtree(target, ignore_errors=True)
        shutil.copytree(default, target, symlinks=True)
    flip(target, names)
    rs.write_private(record_path(), json.dumps({
        "default_runtime": str(default), "capabilities": names,
        "digest": build_digest(target), "at_utc": rs.now_utc().isoformat()}))
    relink(target)
    return {"changed": True, "runtime": str(target), "capabilities": names}


def needed() -> bool:
    """Does the running runtime differ from what is authorized?"""
    names = standing()
    on = link().resolve() == derived().resolve()
    return on != bool(names) or (on and record().get("capabilities") != names)


def verify(armed: list[str]) -> dict:
    """May this derived build start? Exactly the standing authorizations' own lines, unaltered."""
    names = standing()
    wanted = sorted({constant for name in names for constant in FLIPS[name].values()})
    if not names or sorted(armed) != wanted:
        raise Refused("the armed gates are not the ones an authorization names")
    if link().resolve() != derived().resolve() or (
            build_digest(derived()) != record().get("digest")):
        raise Refused("this build is not the one that was derived")
    return {"capabilities": names}


def expert(name: str) -> Path:
    """An EA shipped with the installed release, matched to the release's own manifest."""
    root = default_release() / "mt5"
    path = root / name
    lines = (root / "ea-manifest.sha256").read_text().splitlines()
    wanted = {parts[1]: parts[0] for parts in (line.split() for line in lines) if len(parts) == 2}
    if not path.is_file() or digest(path) != wanted.get(name):
        raise Refused(f"{name} is not the one this release was built with")
    return path
