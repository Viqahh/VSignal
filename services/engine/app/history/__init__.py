"""A5 — Analysis History / Journal.

A sibling product package, structurally independent of the frozen Phase 6/7
`app/persistence/` package (legacy trading-signal lifecycle storage — see
`errors.py` for why that schema cannot represent A5 history). This package
owns its own tables (`history_entries`/`history_note_revisions`, migration
`0003_a5_history_journal`), its own signing/isolation trust boundary, and
its own service/repository layer over the shared
`app.persistence.db.get_engine()` connection factory (imported, never
duplicated).

Nothing here recomputes market data or calls an AI provider — A5 only
ever persists and replays an exact, already-produced public artifact
(`DecisionSupportAnalysis`/`ExplanationHttpResponse`/`ChartReviewResult`).
"""

from __future__ import annotations

HISTORY_SCHEMA_VERSION = "history-entry-v0.1"
