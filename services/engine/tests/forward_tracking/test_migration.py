"""A11B migration: upgrade, downgrade, and additive-only.

Proves the chain moves both ways and that no accepted table is disturbed,
so the slice can be reverted without collateral damage.
"""

from __future__ import annotations

from sqlalchemy import inspect

from .conftest import requires_db

pytestmark = requires_db

_FORWARD = {
    "forward_decision_opportunities",
    "forward_signals",
    "forward_outcome_events",
}
_ACCEPTED = {"history_entries", "history_note_revisions", "alembic_version"}


def _tables() -> set[str]:
    from app.persistence.db import get_engine

    with get_engine().connect() as conn:
        return set(inspect(conn).get_table_names())


def test_revision_identifiers_extend_the_existing_chain() -> None:
    """0006 must follow 0005; a wrong down_revision forks the chain."""
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    cfg = Config()
    cfg.set_main_option("script_location", "alembic")
    script = ScriptDirectory.from_config(cfg)
    rev = script.get_revision("0006_a11b_forward_tracking")
    assert rev.down_revision == "0005_us100_history_symbol"
    assert script.get_current_head() == "0006_a11b_forward_tracking"


def test_upgrade_created_the_three_tables(_migrated_database) -> None:
    assert _FORWARD <= _tables()


def test_downgrade_then_upgrade_round_trips(_alembic_config, _migrated_database) -> None:
    """Both directions work, and only the forward tables move."""
    from alembic import command

    before = _tables()
    assert _FORWARD <= before

    command.downgrade(_alembic_config, "0005_us100_history_symbol")
    after_down = _tables()
    assert _FORWARD.isdisjoint(after_down), "downgrade must drop all three"
    # Everything else survives: the migration is additive only.
    assert (before - _FORWARD) == after_down

    command.upgrade(_alembic_config, "head")
    assert _tables() == before


def test_the_accepted_history_tables_survive_a_downgrade(
    _alembic_config, _migrated_database
) -> None:
    from alembic import command

    command.downgrade(_alembic_config, "0005_us100_history_symbol")
    try:
        assert {"history_entries", "history_note_revisions"} <= _tables()
    finally:
        command.upgrade(_alembic_config, "head")


def test_forward_signal_state_is_never_created(_migrated_database) -> None:
    assert "forward_signal_state" not in _tables()
