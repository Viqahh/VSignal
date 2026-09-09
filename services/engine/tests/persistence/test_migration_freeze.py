"""Content-integrity guard for the frozen Phase 6 baseline migration.

Independent of git history: it hashes the file bytes and compares against a
literal digest captured once from the accepted Phase 6 baseline. It runs in a
shallow CI checkout and with no ``.git`` directory, and it catches a change made
*by the current commit* (a `git diff HEAD` check would not).
"""

from __future__ import annotations

import hashlib
import os

# SHA-256 of services/engine/alembic/versions/0001_phase6_initial.py as accepted
# in the Phase 6 baseline. NOT recomputed from the current file in this test.
MIGRATION_0001_SHA256 = "03ca82ea3542762fa53110ec6fcabca2c8eb39c849069223d7242adf20d84484"

_PATH = os.path.join(
    os.path.dirname(__file__),
    "..",
    "..",
    "alembic",
    "versions",
    "0001_phase6_initial.py",
)


def test_migration_0001_content_hash_is_frozen():
    with open(_PATH, "rb") as fh:
        digest = hashlib.sha256(fh.read()).hexdigest()
    assert digest == MIGRATION_0001_SHA256, (
        "alembic/versions/0001_phase6_initial.py content changed; it is a frozen "
        f"Phase 6 baseline (expected {MIGRATION_0001_SHA256}, got {digest})."
    )
