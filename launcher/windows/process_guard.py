"""Close the engine's configuration boundary before any app module is imported.

Stdlib only, so it runs before pydantic settings read the environment or `.env`.
- libpq honours `PG*` variables (PGHOSTADDR, PGSERVICE, PGSSLMODE, PGPASSFILE, ...)
  for anything a URL leaves unset; an inherited one could redirect or weaken the
  validated company connection, so all are removed (only our own PGOPTIONS may
  be set afterwards).
- Engine settings also read `.env` from the working directory; an unmanaged file
  would stand in for a missing or removed DPAPI secret, so its presence refuses
  the start.
"""

from __future__ import annotations

import os
from pathlib import Path


class GuardRefused(RuntimeError):
    pass


def isolate(cwd: Path | None = None) -> None:
    for name in [n for n in os.environ if n.upper().startswith("PG")]:
        del os.environ[name]
    if ((cwd or Path.cwd()) / ".env").exists():
        raise GuardRefused("an unmanaged .env file is present; remove it (secrets come from DPAPI)")
