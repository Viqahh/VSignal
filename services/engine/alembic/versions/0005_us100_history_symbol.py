"""Allow US100 as a History symbol.

US100 is FP Markets' Nasdaq-100 cash-index CFD, served over cTrader, and
it is the live Nasdaq-100 product. Saving one of its signed analysis
artifacts needs the symbol CHECK constraint to admit it.

``NDX`` is deliberately **kept** in the constraint. It no longer has a
live provider, but History is append-only: rows saved while NDX had
verified Massive daily capability are real history, and narrowing a
CHECK constraint under existing rows would fail the migration and
rewrite the past if it succeeded.

Revision ID: 0005_us100_history_symbol
Revises: 0004_d163b_cross_asset_history
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0005_us100_history_symbol"
down_revision: str | None = "0004_d163b_cross_asset_history"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SYMBOLS = (
    "('BTCUSDT','ETHUSDT','BNBUSDT','SOLUSDT','EURUSD','GBPUSD','USDJPY',"
    "'AUDUSD','XAUUSD','XAGUSD','WTIUSD','BRENTUSD','SPX','NDX','US100','DJI',"
    "'DAX40')"
)
_OLD_SYMBOLS = (
    "('BTCUSDT','ETHUSDT','BNBUSDT','SOLUSDT','EURUSD','GBPUSD','USDJPY',"
    "'AUDUSD','XAUUSD','XAGUSD','WTIUSD','BRENTUSD','SPX','NDX','DJI','DAX40')"
)


def _replace_check(expression: str) -> None:
    op.drop_constraint("ck_history_entries_symbol", "history_entries", type_="check")
    op.create_check_constraint(
        "ck_history_entries_symbol", "history_entries", expression
    )


def upgrade() -> None:
    _replace_check(f"symbol IN {_SYMBOLS}")


def downgrade() -> None:
    # Fails by design if any US100 row exists: dropping the value while a
    # saved artifact references it would make the constraint a lie.
    _replace_check(f"symbol IN {_OLD_SYMBOLS}")
