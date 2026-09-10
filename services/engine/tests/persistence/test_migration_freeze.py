"""Content-integrity guard for the frozen Phase 6 baseline migration.

Independent of git history: it hashes the file bytes and compares against a
literal digest captured once from the accepted Phase 6 baseline. It runs in a
shallow CI checkout and with no ``.git`` directory, and it catches a change made
*by the current commit* (a `git diff HEAD` check would not).
"""

from __future__ import annotations

import hashlib
import os

# SHA-256 of the accepted migration file bytes. NOT recomputed from the current
# file in this test. 0001 is the Phase 6 baseline; 0002 is frozen once Phase 7
# is under review.
MIGRATION_0001_SHA256 = "03ca82ea3542762fa53110ec6fcabca2c8eb39c849069223d7242adf20d84484"
MIGRATION_0002_SHA256 = "180e20224ed11764fad8427b465fc55293a97111ce8e2b0e9a87063248ec80a9"

_VERSIONS = os.path.join(os.path.dirname(__file__), "..", "..", "alembic", "versions")


def _digest(name: str) -> str:
    with open(os.path.join(_VERSIONS, name), "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def test_migration_0001_content_hash_is_frozen():
    digest = _digest("0001_phase6_initial.py")
    assert digest == MIGRATION_0001_SHA256, (
        "alembic/versions/0001_phase6_initial.py content changed; it is a frozen "
        f"Phase 6 baseline (expected {MIGRATION_0001_SHA256}, got {digest})."
    )


def test_migration_0002_content_hash_is_frozen():
    digest = _digest("0002_phase7_backtest_runs.py")
    assert digest == MIGRATION_0002_SHA256, (
        "alembic/versions/0002_phase7_backtest_runs.py content changed; it is frozen "
        f"while Phase 7 is under review (expected {MIGRATION_0002_SHA256}, got {digest})."
    )
