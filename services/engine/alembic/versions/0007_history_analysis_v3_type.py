"""Allow ANALYSIS_V3 as a History artifact type.

Signal AI saves crypto analyses as ``ANALYSIS_V3`` (the application enum and
capture tokens admit it), but no migration widened the artifact-type CHECK
constraint, so every such save failed with HISTORY_UNAVAILABLE.

Revision ID: 0007_history_analysis_v3_type
Revises: 0006_a11b_forward_tracking
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0007_history_analysis_v3_type"
down_revision: str | None = "0006_a11b_forward_tracking"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TYPES = "('ANALYSIS','EXPLANATION','CHART_REVIEW','CROSS_ASSET_ANALYSIS','ANALYSIS_V3')"
_OLD_TYPES = "('ANALYSIS','EXPLANATION','CHART_REVIEW','CROSS_ASSET_ANALYSIS')"


def _replace_check(expression: str) -> None:
    op.drop_constraint("ck_history_entries_artifact_type", "history_entries", type_="check")
    op.create_check_constraint("ck_history_entries_artifact_type", "history_entries", expression)


def upgrade() -> None:
    _replace_check(f"artifact_type IN {_TYPES}")


def downgrade() -> None:
    # Fails by design if any ANALYSIS_V3 row exists: History is append-only.
    _replace_check(f"artifact_type IN {_OLD_TYPES}")
