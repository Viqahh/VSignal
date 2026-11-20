"""Engage the kill switch in every existing workspace, before the engine starts.

This reimplements no execution rule: it uses the canonical runtime's own
`Workspace` and `ExecStore`, imported from the runtime directory the launcher
resolved. It only ever sets the switch ON, never releases it, and writes
nothing else. Releasing it stays an owner action in the website.

Run with the engine stopped. Exit 0 means every workspace found reports
kill=True; any other exit means the launcher must not start the stack.
"""

from __future__ import annotations

import sys

from app.platform import config
from app.platform.identity import Principal
from app.platform.workspace import Workspace


def main() -> int:
    root = config.workspaces()
    if not root.exists():
        print("no workspaces yet; nothing to engage (new accounts start DISABLED)")
        return 0

    failures = 0
    found = 0
    for entry in sorted(p for p in root.iterdir() if p.is_dir()):
        found += 1
        try:
            store = Workspace.of(
                Principal(user_id=entry.name, kind="SESSION", email="")
            ).store()
            if not store.killed():
                store.set_killed(True)
            settings = store.settings()
            print(
                f"{entry.name}: kill={store.killed()} mode={settings.mode} "
                f"auto_execute={settings.auto_execute}"
            )
            if not store.killed():
                failures += 1
        except Exception as failure:  # a workspace we cannot confirm is a refusal
            print(f"{entry.name}: UNCONFIRMED {type(failure).__name__}: {failure}")
            failures += 1

    if not found:
        print("no workspaces yet; nothing to engage")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
