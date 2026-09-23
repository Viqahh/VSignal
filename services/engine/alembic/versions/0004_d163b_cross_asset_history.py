"""D163B cross-asset analysis artifacts in append-only History.

Revision ID: 0004_d163b_cross_asset_history
Revises: 0003_a5_history_journal
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004_d163b_cross_asset_history"
down_revision: str | None = "0003_a5_history_journal"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ARTIFACT_TYPES = "('ANALYSIS','EXPLANATION','CHART_REVIEW','CROSS_ASSET_ANALYSIS')"
_OLD_ARTIFACT_TYPES = "('ANALYSIS','EXPLANATION','CHART_REVIEW')"
_TIMEFRAMES = "('M1','M5','M15','M30','H1','H4','D1')"
_OLD_TIMEFRAMES = "('M15','H1','H4')"
_SYMBOLS = (
    "('BTCUSDT','ETHUSDT','BNBUSDT','SOLUSDT','EURUSD','GBPUSD','USDJPY',"
    "'AUDUSD','XAUUSD','XAGUSD','WTIUSD','BRENTUSD','SPX','NDX','DJI','DAX40')"
)
_OLD_SYMBOLS = "('BTCUSDT','ETHUSDT','BNBUSDT','SOLUSDT')"


def _replace_check(name: str, expression: str) -> None:
    op.drop_constraint(name, "history_entries", type_="check")
    op.create_check_constraint(name, "history_entries", expression)


def upgrade() -> None:
    op.add_column("history_entries", sa.Column("data_observation", sa.String(), nullable=True))
    _replace_check("ck_history_entries_artifact_type", f"artifact_type IN {_ARTIFACT_TYPES}")
    _replace_check("ck_history_entries_timeframe", f"timeframe IN {_TIMEFRAMES}")
    _replace_check("ck_history_entries_symbol", f"symbol IN {_SYMBOLS}")


def downgrade() -> None:
    _replace_check("ck_history_entries_symbol", f"symbol IN {_OLD_SYMBOLS}")
    _replace_check("ck_history_entries_timeframe", f"timeframe IN {_OLD_TIMEFRAMES}")
    _replace_check("ck_history_entries_artifact_type", f"artifact_type IN {_OLD_ARTIFACT_TYPES}")
    op.drop_column("history_entries", "data_observation")
