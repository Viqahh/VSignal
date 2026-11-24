"""Fail-closed check that a configured execution authorization is a real,
current, Demo-only, account-bound approval the owner installed.

It validates nothing itself: the approval is parsed with the canonical
runtime's own `DemoApproval` model, from the owner's own workspace file. Exit 0
only when one workspace holds an approval whose review id and account binding
match the configuration and whose window is still open. Anything else - no
file, a malformed file, a different review id, a different account, an expired
window, an unreadable directory - exits non-zero, and the launcher refuses to
start.

Usage: verify_demo_authorization.py <workspaces-dir> <review-id> <binding>
       verify_demo_authorization.py --policy <workspaces-dir> <binding>

`--policy` (4B-2 cold start of a reviewed Demo-capable build): exit 0 only when a
workspace holds the owner's current `demo-execution-policy.json` for this account,
owner-only (0600, same uid, regular file), parsed with the runtime's own model. It
grants nothing; it only lets the launcher start with the kill switch engaged.
"""

from __future__ import annotations

import os
import stat
import sys
from datetime import UTC, datetime
from pathlib import Path

from app.platform.demo_bridge import DemoApproval, DemoExecutionPolicy

APPROVAL = "demo-execution-approval.json"
MAX_BYTES = 8192


def policy_main(root: Path, binding: str) -> int:
    now = datetime.now(UTC)
    reasons: list[str] = []
    for entry in sorted(p for p in root.iterdir() if p.is_dir()) if root.is_dir() else ():
        path = entry / "demo-execution-policy.json"
        try:
            info = os.lstat(path)
        except FileNotFoundError:
            continue
        try:
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > MAX_BYTES):
                reasons.append(f"{entry.name}: policy file is not owner-only")
                continue
            policy = DemoExecutionPolicy.model_validate_json(path.read_bytes())
        except Exception as failure:
            reasons.append(f"{entry.name}: unreadable policy ({type(failure).__name__})")
            continue
        if policy.account_binding != binding:
            reasons.append(f"{entry.name}: policy is bound to another account")
        elif not policy.current(now):
            reasons.append(f"{entry.name}: policy is not current")
        else:
            print(f"POLICY: workspace {entry.name}, review {policy.review_id}, "
                  f"account {policy.account_masked}, until {policy.valid_until_utc.isoformat()}")
            return 0
    print("REFUSED: no current owner Demo execution policy for this account.")
    for reason in reasons:
        print(f"  {reason}")
    return 1


def main(argv: list[str]) -> int:
    if len(argv) == 4 and argv[1] == "--policy":
        return policy_main(Path(argv[2]), argv[3])
    if len(argv) != 4:
        print("usage: verify_demo_authorization.py <workspaces-dir> <review-id> <binding>")
        return 2
    root, review_id, binding = Path(argv[1]), argv[2], argv[3]
    now = datetime.now(UTC)

    if not root.is_dir():
        print(f"REFUSED: no workspaces directory at {root}")
        return 1

    reasons: list[str] = []
    for entry in sorted(p for p in root.iterdir() if p.is_dir()):
        path = entry / APPROVAL
        if not path.is_file() or path.is_symlink():
            continue
        try:
            if path.stat().st_size > MAX_BYTES:
                reasons.append(f"{entry.name}: approval file is oversized")
                continue
            approval = DemoApproval.model_validate_json(path.read_bytes())
        except Exception as failure:
            reasons.append(f"{entry.name}: unreadable approval ({type(failure).__name__})")
            continue
        if approval.review_id != review_id:
            reasons.append(f"{entry.name}: review id is not the configured one")
            continue
        if approval.account_binding != binding:
            reasons.append(f"{entry.name}: approval is bound to another account")
            continue
        if not approval.current(now):
            reasons.append(f"{entry.name}: approval expired at {approval.valid_until_utc}")
            continue
        print(
            f"AUTHORIZED: workspace {entry.name}, review {approval.review_id}, "
            f"server {approval.server}, symbol {approval.symbol}, "
            f"account {approval.account_binding[:8]}…, device {approval.device_id[:8]}…, "
            f"max lot {approval.max_lot}, valid until {approval.valid_until_utc.isoformat()}"
        )
        return 0

    print("REFUSED: no current approval matching this authorization and account.")
    for reason in reasons:
        print(f"  {reason}")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
