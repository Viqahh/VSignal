"""Derive a private Demo-only runtime after an owner's bound policy exists."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

from app.platform.demo_bridge import DemoExecutionPolicy
from app.platform.host_fs import open_private
from app.platform.identity import USER_ID

from mt5.vsignal_agent import device_fingerprint

FLIPS = {
    "demo": {
        "services/engine/app/platform/demo_bridge.py": "DEMO_SEND_AUTHORIZED",
        "mt5/demo_terminal.py": "HOST_DEMO_COMMAND_AUTHORIZED",
    },
    "mobile": {
        "services/engine/app/platform/alerts.py": "MOBILE_SEND_AUTHORIZED",
        "mt5/demo_terminal.py": "HOST_MOBILE_SEND_AUTHORIZED",
    },
}


def _read(path: Path, limit: int = 8192) -> bytes:
    fd = open_private(path, os.O_RDONLY)
    try:
        if os.fstat(fd).st_size > limit:
            raise ValueError("oversized authorization record")
        return os.read(fd, limit + 1)
    finally:
        os.close(fd)


def _policy(review: str) -> tuple[str, DemoExecutionPolicy]:
    root = Path(os.environ["VSIGNAL_PLATFORM_WORKSPACES"])
    binding = os.environ["VSIGNAL_MT5_DEMO_BINDING"]
    server = os.environ["VSIGNAL_MT5_DEMO_SERVER"]
    symbol = os.environ["VSIGNAL_MT5_DEMO_SYMBOL"]
    login = os.environ["VSIGNAL_MT5_DEMO_LOGIN"]
    found = []
    for child in root.iterdir():
        if not USER_ID.fullmatch(child.name):
            continue
        path = child / "demo-execution-policy.json"
        if not path.is_file():
            continue
        value = DemoExecutionPolicy.model_validate_json(_read(path))
        if value.review_id == review:
            if (value.user_id != child.name or not value.current(datetime.now(UTC))
                or value.device_id != device_fingerprint() or
                (value.account_binding, value.server, value.symbol) !=
                (binding, server, symbol) or not value.account_masked.endswith(login[-3:])):
                raise ValueError("owner policy differs from the bound host or is expired")
            found.append((child.name, value))
    if len(found) != 1:
        raise ValueError("exactly one current owner Demo policy must match the review ID")
    return found[0]


def _mobile_policy(review: str) -> str:
    from app.platform.windows_mobile import policy_for_review

    return policy_for_review(review)


def _flips(capabilities: list[str]) -> list[tuple[str, str]]:
    if not capabilities or len(set(capabilities)) != len(capabilities) or set(capabilities) - FLIPS.keys():
        raise ValueError("unknown reviewed capability")
    return [(file, constant) for capability in capabilities
            for file, constant in FLIPS[capability].items()]


def _digest(root: Path) -> str:
    digest = hashlib.sha256()
    for section in ("services/engine/app", "mt5"):
        for path in sorted((root / section).rglob("*")):
            if path.is_symlink() or getattr(path.lstat(), "st_file_attributes", 0) & 0x400:
                raise ValueError("reparse point in authorized Demo build")
            if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
                digest.update(path.relative_to(root).as_posix().encode() + b"\0")
                digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def _expected_digest(base: Path, capabilities: list[str]) -> str:
    digest = hashlib.sha256()
    flips = _flips(capabilities)
    for section in ("services/engine/app", "mt5"):
        for path in sorted((base / section).rglob("*")):
            if path.is_symlink() or getattr(path.lstat(), "st_file_attributes", 0) & 0x400:
                raise ValueError("reparse point in default release")
            if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
                relative = path.relative_to(base).as_posix()
                body = path.read_bytes()
                for file, constant in flips:
                    if relative != file:
                        continue
                    decoded = body.decode()
                    if len(re.findall(rf"^{constant} = False$", decoded, re.MULTILINE)) != 1:
                        raise ValueError("default release Demo gate is not disabled")
                    body = re.sub(rf"^{constant} = False$", f"{constant} = True",
                                  decoded, count=1, flags=re.MULTILINE).encode()
                digest.update(relative.encode() + b"\0")
                digest.update(hashlib.sha256(body).digest())
    return digest.hexdigest()


def _record(state: Path) -> dict:
    value = json.loads(_read(state / "authorized-demo.json"))
    if not isinstance(value, dict):
        raise TypeError("invalid authorized build record")
    return value


def verify(base: Path, state: Path) -> Path:
    record = _record(state)
    root = state / "authorized-demo"
    capabilities = record.get("capabilities", ["demo"])
    reviews = record.get("reviews", {"demo": record.get("review_id")})
    if (not isinstance(capabilities, list) or not isinstance(reviews, dict)
        or set(capabilities) != set(reviews)):
        raise ValueError("authorized build capabilities are invalid")
    if any((_policy(reviews[name])[0] if name == "demo" else _mobile_policy(reviews[name]))
           != record.get("user_id") for name in capabilities):
        raise ValueError("authorized build belongs to another account")
    if (record.get("base") != base.name or root.is_symlink() or not root.is_dir()
        or record.get("digest") != _digest(root)
        or record.get("digest") != _expected_digest(base, capabilities)):
        raise ValueError("authorized build or owner policy changed")
    for name in {file for file, _ in _flips(capabilities)}:
        source = (base / name).read_text()
        derived = (root / name).read_text()
        for file, constant in _flips(capabilities):
            if file == name:
                if len(re.findall(rf"^{constant} = False$", source, re.MULTILINE)) != 1:
                    raise ValueError("default send capability differs from reviewed source")
                source = re.sub(rf"^{constant} = False$", f"{constant} = True", source,
                                count=1, flags=re.MULTILINE)
        if derived != source:
            raise ValueError("Demo send capability differs from reviewed source")
    return root


def prepare(base: Path, state: Path, review: str, capability: str = "demo") -> Path:
    if (not re.fullmatch(r"[A-Za-z0-9._-]{8,64}", review) or
        capability not in FLIPS or (state / "windows-session.json").exists() or
        (state / "windows-mobile.json").exists()):
        raise ValueError("owner review and stopped sessions are required")
    user_id = _policy(review)[0] if capability == "demo" else _mobile_policy(review)
    existing = _record(state) if (state / "authorized-demo.json").exists() else None
    if existing:
        verify(base, state)
        capabilities = existing.get("capabilities", ["demo"])
        reviews = existing.get("reviews", {"demo": existing.get("review_id")})
        if capability in capabilities or existing["user_id"] != user_id:
            raise ValueError("capability already prepared or belongs to another account")
        capabilities = sorted([*capabilities, capability])
        reviews = {**reviews, capability: review}
    else:
        if (state / "authorized-demo").exists():
            raise ValueError("unrecorded authorized build exists")
        capabilities, reviews = [capability], {capability: review}
    stage = state / f"authorized-demo.{os.getpid()}.part"
    replacing = False
    try:
        for section in ("services/engine/app", "mt5"):
            shutil.copytree(base / section, stage / section,
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        for name, constant in _flips(capabilities):
            path = stage / name
            body = path.read_text()
            if len(re.findall(rf"^{constant} = False$", body, re.MULTILINE)) != 1:
                raise ValueError("default release does not have one disabled Demo gate")
            path.write_text(re.sub(rf"^{constant} = False$", f"{constant} = True",
                                   body, count=1, flags=re.MULTILINE))
        record = {"base": base.name, "user_id": user_id,
                  "capabilities": capabilities, "reviews": reviews, "digest": _digest(stage)}
        if existing:
            replacing = True
            clear(state)
        os.replace(stage, state / "authorized-demo")
        fd = open_private(state / "authorized-demo.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL)
        try:
            os.write(fd, json.dumps(record).encode())
            os.fsync(fd)
        finally:
            os.close(fd)
        return verify(base, state)
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        if not existing or replacing:
            clear(state)
        raise


def clear(state: Path) -> None:
    (state / "authorized-demo.json").unlink(missing_ok=True)
    if (state / "authorized-demo").exists():
        shutil.rmtree(state / "authorized-demo")


if __name__ == "__main__":
    if len(sys.argv) not in (4, 5) or sys.argv[1] not in {"prepare", "prepare-mobile", "verify", "clear"}:
        raise SystemExit("usage: authorized_build.py prepare|prepare-mobile|verify|clear BASE STATE [REVIEW_ID]")
    command, base, state = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    if command in ("prepare", "prepare-mobile"):
        if len(sys.argv) != 5:
            raise SystemExit("review ID required")
        print(prepare(base, state, sys.argv[4], "mobile" if command == "prepare-mobile" else "demo"))
    elif command == "verify":
        print(verify(base, state))
    else:
        clear(state)
