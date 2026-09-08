"""VSignal Phase 6 — PostgreSQL persistence & signal lifecycle.

Stores generated results durably and auditably: an accepted directional signal
plus its atomic ``SIGNAL_CREATED`` event, append-oriented lifecycle events, and
attempt-level ``generation_runs``. It stores lifecycle *facts* supplied by a
caller — it never reads market data after generation or decides which barrier
was hit (that is Phase 7).
"""

from .enums import GenerationResult, SignalEventType, SignalSide, SignalStatus
from .errors import (
    InvalidLifecycleTransition,
    PersistenceConfigurationError,
    PersistenceConflict,
    PersistenceError,
    PersistenceInputError,
    PersistenceNotFound,
)
from .models import (
    GenerationRunRecord,
    PersistedGenerationResult,
    SignalEventRecord,
    SignalRecord,
)
from .service import (
    get_signal,
    get_signal_events,
    list_signals,
    persist_generation_result,
    record_generation_error,
    record_lifecycle_event,
)

__all__ = [
    "GenerationResult",
    "GenerationRunRecord",
    "InvalidLifecycleTransition",
    "PersistedGenerationResult",
    "PersistenceConfigurationError",
    "PersistenceConflict",
    "PersistenceError",
    "PersistenceInputError",
    "PersistenceNotFound",
    "SignalEventRecord",
    "SignalEventType",
    "SignalRecord",
    "SignalSide",
    "SignalStatus",
    "get_signal",
    "get_signal_events",
    "list_signals",
    "persist_generation_result",
    "record_generation_error",
    "record_lifecycle_event",
]
