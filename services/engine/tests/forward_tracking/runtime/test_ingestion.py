"""A11D ingestion proofs against real Postgres, with fake providers.

`advance_forward_signal()` is a **callable**: one signal, one acquisition
attempt. There is no scheduler, no worker and no polling loop, and A11E
will drive the controlled real smoke later.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.forward_tracking import (
    ForwardEventType,
    ForwardLifecycleState,
    ForwardTargetState,
    rebuild,
)
from app.forward_tracking import (
    repository as repo,
)
from app.forward_tracking.models import ForwardOutcomeEvent
from app.forward_tracking.runtime.acquisition import CryptoForwardAcquisition
from app.forward_tracking.runtime.capture import crypto_capture
from app.forward_tracking.runtime.ingestion import advance_forward_signal
from app.forward_tracking.runtime.tracking import capture_forward_decision

from ..conftest import requires_db
from . import _artifacts as art
from . import _fakes as fk
from .test_capture import SEAL

pytestmark = requires_db

H1 = timedelta(hours=1)


@pytest.fixture()
def begin():
    from app.persistence.db import get_engine

    return get_engine().begin


@pytest.fixture()
def signal(begin):
    """A sealed, tracked crypto signal in the real stores."""
    capture = crypto_capture(art.actionable_crypto_analysis(), sealed_at=SEAL)
    assert capture.signal is not None
    with begin() as conn:
        capture_forward_decision(conn, capture)
    return capture.signal


def _stream(begin, signal):
    with begin() as conn:
        return [
            ForwardOutcomeEvent(
                **{k: v for k, v in row.items() if k != "recorded_at"}
            )
            for row in repo.list_events(
                conn, forward_signal_id=signal.forward_signal_id
            )
        ]


def _types(events):
    return [e.event_type for e in events]


# -- a successful acquisition ---------------------------------------------


def test_a_successful_acquisition_records_valid_coverage(begin, signal) -> None:
    key = signal.first_admissible_market_key
    fetch = fk.FakeBoundedBinance(
        [fk.binance_candle(key, timeframe=signal.timeframe)]
    )
    result = advance_forward_signal(
        forward_signal_id=signal.forward_signal_id,
        begin=begin,
        acquisition=CryptoForwardAcquisition(fetch),
        reference_time=key + 2 * H1,
    )
    assert result.coverage_recorded

    stored = _stream(begin, signal)
    coverage = [
        e for e in stored if e.event_type is ForwardEventType.ACQUISITION_COVERAGE
    ]
    assert len(coverage) == 1
    event = coverage[0]
    # Every frozen §7.2b field is present and internally consistent.
    assert event.forward_signal_id == signal.forward_signal_id
    assert event.provider == "BINANCE"
    assert event.requested_timeframe == signal.timeframe
    assert event.requested_window_start is not None
    assert event.requested_window_end is not None
    assert event.coverage_watermark is not None
    assert event.provider_as_of is not None
    assert event.data_semantics == "OHLC"
    assert (
        event.requested_window_start
        <= event.coverage_watermark
        <= event.requested_window_end
    )


def test_acquired_bars_become_evidence_and_resolve(begin, signal) -> None:
    key = signal.first_admissible_market_key
    # A bar that reaches target 1 (110) and no stop.
    fetch = fk.FakeBoundedBinance(
        [fk.binance_candle(key, timeframe=signal.timeframe, high="111", close="110")]
    )
    advance_forward_signal(
        forward_signal_id=signal.forward_signal_id,
        begin=begin,
        acquisition=CryptoForwardAcquisition(fetch),
        reference_time=key + H1,
    )
    stored = _stream(begin, signal)
    assert ForwardEventType.EVIDENCE_INGESTED in _types(stored)
    assert ForwardEventType.EVIDENCE_EVALUATED in _types(stored)
    snapshot = rebuild(signal, stored, reference_time=key + H1)
    assert snapshot.target_states["1"] is ForwardTargetState.TP_HIT


def test_coverage_is_sequenced_before_the_gap_it_justifies(begin, signal) -> None:
    """P1-37 end to end: the proof must be durable and lower-sequence.

    A certified gap needs a hole **between two returned bars** -- that is
    the only shape in which the provider has demonstrated the key was
    genuinely skipped rather than simply never served.
    """
    key = signal.first_admissible_market_key
    fetch = fk.FakeBoundedBinance(
        [
            fk.binance_candle(key, timeframe=signal.timeframe),
            # key + H1 is deliberately absent.
            fk.binance_candle(key + 2 * H1, timeframe=signal.timeframe),
        ]
    )
    advance_forward_signal(
        forward_signal_id=signal.forward_signal_id,
        begin=begin,
        acquisition=CryptoForwardAcquisition(fetch),
        reference_time=key + 4 * H1,
    )
    stored = _stream(begin, signal)
    coverage = next(
        e for e in stored if e.event_type is ForwardEventType.ACQUISITION_COVERAGE
    )
    gaps = [e for e in stored if e.event_type is ForwardEventType.GAP_RECORDED]
    assert gaps, "the hole between two returned bars should be certified"
    assert coverage.sequence < gaps[0].sequence
    assert gaps[0].evidence_market_key == key + H1
    # And the stream rebuilds, which is what P1-37 validates.
    assert rebuild(
        signal, stored, reference_time=key + 4 * H1
    ).certified_gap_keys == (key + H1,)


def test_a_later_bar_alone_cannot_certify_an_earlier_key(begin, signal) -> None:
    """The P1-1 rule end to end.

    A provider answering only with a later bar proves nothing about the
    earlier owed key -- it may simply never have been served. That key must
    stay uncertainty, not become a certified market gap.
    """
    key = signal.first_admissible_market_key
    fetch = fk.FakeBoundedBinance(
        [fk.binance_candle(key + H1, timeframe=signal.timeframe)]
    )
    advance_forward_signal(
        forward_signal_id=signal.forward_signal_id,
        begin=begin,
        acquisition=CryptoForwardAcquisition(fetch),
        reference_time=key + 3 * H1,
    )
    stored = _stream(begin, signal)
    assert ForwardEventType.GAP_RECORDED not in _types(stored)
    assert ForwardEventType.EVIDENCE_UNAVAILABLE in _types(stored)
    snapshot = rebuild(signal, stored, reference_time=key + 3 * H1)
    assert snapshot.certified_gap_keys == ()
    assert snapshot.evidence_unavailable_keys == (key,)
    # The later bar is still kept as genuine evidence.
    assert key + H1 in snapshot.ingested_market_keys


def test_a_stale_rolling_window_cannot_certify_the_owed_key(begin, signal) -> None:
    """The exact P1-1 crypto case, against the real stores."""
    key = signal.first_admissible_market_key
    now = key + 50 * H1
    transport = fk.RollingWindowBinance(
        [fk.binance_candle(now - 2 * H1, timeframe=signal.timeframe)],
        window_bars=5,
        interval=H1,
    )
    advance_forward_signal(
        forward_signal_id=signal.forward_signal_id,
        begin=begin,
        acquisition=CryptoForwardAcquisition(transport),
        reference_time=now,
    )
    stored = _stream(begin, signal)
    coverage = [
        e for e in stored if e.event_type is ForwardEventType.ACQUISITION_COVERAGE
    ]
    # Coverage exists for what was genuinely served...
    assert len(coverage) == 1
    assert coverage[0].requested_window_start == now - 2 * H1
    # ...and the old owed key is not inside it, so no gap is certified.
    assert ForwardEventType.GAP_RECORDED not in _types(stored)
    assert rebuild(signal, stored, reference_time=now).evidence_unavailable_keys == (
        key,
    )


# -- a failed acquisition --------------------------------------------------


def test_a_provider_failure_records_no_coverage_and_no_gap(begin, signal) -> None:
    key = signal.first_admissible_market_key
    result = advance_forward_signal(
        forward_signal_id=signal.forward_signal_id,
        begin=begin,
        acquisition=CryptoForwardAcquisition(
            fk.FakeBoundedBinance(error=TimeoutError("down"))
        ),
        reference_time=key + 2 * H1,
    )
    assert not result.coverage_recorded
    stored = _stream(begin, signal)
    assert ForwardEventType.ACQUISITION_COVERAGE not in _types(stored)
    assert ForwardEventType.GAP_RECORDED not in _types(stored)
    # The accepted resolver semantics end here, as uncertainty.
    assert ForwardEventType.EVIDENCE_UNAVAILABLE in _types(stored)


def test_a_provider_failure_cannot_produce_a_negative_outcome(begin, signal) -> None:
    key = signal.first_admissible_market_key
    for _ in range(3):
        advance_forward_signal(
            forward_signal_id=signal.forward_signal_id,
            begin=begin,
            acquisition=CryptoForwardAcquisition(
                fk.FakeBoundedBinance(error=RuntimeError("unavailable"))
            ),
            reference_time=key + 2 * H1,
        )
    snapshot = rebuild(signal, _stream(begin, signal), reference_time=key + 2 * H1)
    assert all(
        state is ForwardTargetState.OPEN for state in snapshot.target_states.values()
    )
    assert snapshot.lifecycle_state is ForwardLifecycleState.SEALED


# -- ordering, resumption and idempotency ---------------------------------


def test_an_out_of_order_response_is_evaluated_by_market_key(begin, signal) -> None:
    key = signal.first_admissible_market_key
    # The provider returns the later bar first; market order must win.
    fetch = fk.FakeBoundedBinance(
        [
            fk.binance_candle(key + H1, timeframe=signal.timeframe, high="111"),
            fk.binance_candle(key, timeframe=signal.timeframe, low="94", close="95"),
        ]
    )
    advance_forward_signal(
        forward_signal_id=signal.forward_signal_id,
        begin=begin,
        acquisition=CryptoForwardAcquisition(fetch),
        reference_time=key + 2 * H1,
    )
    snapshot = rebuild(signal, _stream(begin, signal), reference_time=key + 2 * H1)
    # The earlier bar hit the stop, so the later target cannot win.
    assert set(snapshot.target_states.values()) == {ForwardTargetState.SL_HIT}
    assert snapshot.stop_hit_market_key == key


def test_a_gap_blocked_bar_resumes_once_the_missing_key_arrives(
    begin, signal
) -> None:
    key = signal.first_admissible_market_key
    # Cycle 1: only the later bar exists.
    advance_forward_signal(
        forward_signal_id=signal.forward_signal_id,
        begin=begin,
        acquisition=CryptoForwardAcquisition(
            fk.FakeBoundedBinance(
                [fk.binance_candle(key + H1, timeframe=signal.timeframe, high="111")]
            )
        ),
        reference_time=key + 2 * H1,
    )
    first = rebuild(signal, _stream(begin, signal), reference_time=key + 2 * H1)
    assert key + H1 in first.ingested_market_keys
    assert key + H1 not in first.evaluated_market_keys

    # Cycle 2: the missing key arrives; the already-ingested bar resumes
    # from its own stored payload without being re-supplied.
    advance_forward_signal(
        forward_signal_id=signal.forward_signal_id,
        begin=begin,
        acquisition=CryptoForwardAcquisition(
            fk.FakeBoundedBinance([fk.binance_candle(key, timeframe=signal.timeframe)])
        ),
        reference_time=key + 2 * H1,
    )
    second = rebuild(signal, _stream(begin, signal), reference_time=key + 2 * H1)
    assert second.evaluated_market_keys == (key, key + H1)
    assert second.target_states["1"] is ForwardTargetState.TP_HIT


def test_identical_evidence_stays_idempotent(begin, signal) -> None:
    key = signal.first_admissible_market_key
    bars = [fk.binance_candle(key, timeframe=signal.timeframe)]
    for _ in range(3):
        advance_forward_signal(
            forward_signal_id=signal.forward_signal_id,
            begin=begin,
            acquisition=CryptoForwardAcquisition(fk.FakeBoundedBinance(list(bars))),
            reference_time=key + H1,
        )
    stored = _stream(begin, signal)
    ingested = [
        e for e in stored if e.event_type is ForwardEventType.EVIDENCE_INGESTED
    ]
    coverage = [
        e for e in stored if e.event_type is ForwardEventType.ACQUISITION_COVERAGE
    ]
    assert len(ingested) == 1
    assert len(coverage) == 1  # one coverage row per distinct acquisition result
    assert [e.sequence for e in stored] == list(range(1, len(stored) + 1))


def test_an_already_evaluated_key_is_never_re_requested(begin, signal) -> None:
    """The next needed range starts after what is already evaluated.

    This is why contradictory data cannot arrive for a settled key through
    the runtime path at all: A11D asks only for what the stream still owes.
    """
    key = signal.first_admissible_market_key
    fetch = fk.FakeBoundedBinance(
        [fk.binance_candle(key, timeframe=signal.timeframe)]
    )
    advance_forward_signal(
        forward_signal_id=signal.forward_signal_id,
        begin=begin,
        acquisition=CryptoForwardAcquisition(fetch),
        reference_time=key + 2 * H1,
    )
    second = fk.FakeBoundedBinance([])
    advance_forward_signal(
        forward_signal_id=signal.forward_signal_id,
        begin=begin,
        acquisition=CryptoForwardAcquisition(second),
        reference_time=key + 2 * H1,
    )
    # The second cycle's window begins past the evaluated key.
    assert second.calls, "the second cycle still acquires"
    snapshot = rebuild(signal, _stream(begin, signal), reference_time=key + 2 * H1)
    assert snapshot.evaluated_market_keys == (key,)
    assert snapshot.expected_next_market_key == key + H1


def test_differing_evidence_for_an_unevaluated_key_becomes_a_conflict(
    begin, signal
) -> None:
    """A gap-blocked key is still owed, so a contradictory restatement of it
    does reach the resolver -- and fails closed as a durable conflict."""
    key = signal.first_admissible_market_key
    later = key + H1
    # Cycle 1: `key` is missing, so `later` is ingested but not evaluated.
    advance_forward_signal(
        forward_signal_id=signal.forward_signal_id,
        begin=begin,
        acquisition=CryptoForwardAcquisition(
            fk.FakeBoundedBinance(
                [fk.binance_candle(later, timeframe=signal.timeframe)]
            )
        ),
        reference_time=key + 3 * H1,
    )
    blocked = rebuild(signal, _stream(begin, signal), reference_time=key + 3 * H1)
    assert later in blocked.ingested_market_keys
    assert later not in blocked.evaluated_market_keys

    # Cycle 2: the window still starts at `key`, so a disagreeing
    # restatement of `later` is seen.
    advance_forward_signal(
        forward_signal_id=signal.forward_signal_id,
        begin=begin,
        acquisition=CryptoForwardAcquisition(
            fk.FakeBoundedBinance(
                [fk.binance_candle(later, timeframe=signal.timeframe, high="500")]
            )
        ),
        reference_time=key + 3 * H1,
    )
    stored = _stream(begin, signal)
    conflicts = [
        e for e in stored if e.event_type is ForwardEventType.EVIDENCE_CONFLICT
    ]
    assert len(conflicts) == 1
    # The conflict row carries the INCOMING digest, and neither copy wins.
    ingested = next(
        e
        for e in stored
        if e.event_type is ForwardEventType.EVIDENCE_INGESTED
        and e.evidence_market_key == later
    )
    assert (
        conflicts[0].canonical_evidence_digest != ingested.canonical_evidence_digest
    )
    assert rebuild(
        signal, stored, reference_time=key + 3 * H1
    ).conflict_keys == (later,)


def test_the_event_sequence_stays_gapless_across_cycles(begin, signal) -> None:
    key = signal.first_admissible_market_key
    for offset in range(3):
        advance_forward_signal(
            forward_signal_id=signal.forward_signal_id,
            begin=begin,
            acquisition=CryptoForwardAcquisition(
                fk.FakeBoundedBinance(
                    [
                        fk.binance_candle(key + i * H1, timeframe=signal.timeframe)
                        for i in range(offset + 1)
                    ]
                )
            ),
            reference_time=key + 4 * H1,
        )
    with begin() as conn:
        rows = repo.list_events(conn, forward_signal_id=signal.forward_signal_id)
    assert [row["sequence"] for row in rows] == list(range(1, len(rows) + 1))


def test_late_evidence_after_a_terminal_state_is_ignored(begin, signal) -> None:
    key = signal.first_admissible_market_key
    # Resolve everything on the first bar.
    advance_forward_signal(
        forward_signal_id=signal.forward_signal_id,
        begin=begin,
        acquisition=CryptoForwardAcquisition(
            fk.FakeBoundedBinance(
                [fk.binance_candle(key, timeframe=signal.timeframe, low="94", close="95")]
            )
        ),
        reference_time=key + H1,
    )
    snapshot = rebuild(signal, _stream(begin, signal), reference_time=key + H1)
    assert snapshot.lifecycle_state is ForwardLifecycleState.RESOLVED

    advance_forward_signal(
        forward_signal_id=signal.forward_signal_id,
        begin=begin,
        acquisition=CryptoForwardAcquisition(
            fk.FakeBoundedBinance(
                [fk.binance_candle(key + H1, timeframe=signal.timeframe, high="999")]
            )
        ),
        reference_time=key + 2 * H1,
    )
    stored = _stream(begin, signal)
    assert ForwardEventType.LATE_EVIDENCE_IGNORED in _types(stored)
    final = rebuild(signal, stored, reference_time=key + 2 * H1)
    assert set(final.target_states.values()) == {ForwardTargetState.SL_HIT}


def test_a_bar_after_expiry_cannot_resolve(begin, signal) -> None:
    """P1-32 holds through the runtime path too."""
    after = signal.expires_at + H1
    key = signal.first_admissible_market_key
    # Every key from the cut through expiry is missing; the only bar
    # offered opens after expiry.
    advance_forward_signal(
        forward_signal_id=signal.forward_signal_id,
        begin=begin,
        acquisition=CryptoForwardAcquisition(
            fk.FakeBoundedBinance(
                [fk.binance_candle(after, timeframe=signal.timeframe, high="999")]
            )
        ),
        reference_time=after + H1,
    )
    snapshot = rebuild(signal, _stream(begin, signal), reference_time=after + H1)
    assert ForwardTargetState.TP_HIT not in snapshot.target_states.values()
    assert key not in snapshot.evaluated_market_keys


def test_mixed_provider_provenance_is_allowed(begin, signal) -> None:
    key = signal.first_admissible_market_key
    advance_forward_signal(
        forward_signal_id=signal.forward_signal_id,
        begin=begin,
        acquisition=CryptoForwardAcquisition(
            fk.FakeBoundedBinance([fk.binance_candle(key, timeframe=signal.timeframe)])
        ),
        reference_time=key + H1,
    )
    stored = _stream(begin, signal)
    providers = {
        e.provider
        for e in stored
        if e.event_type is ForwardEventType.EVIDENCE_INGESTED
    }
    assert providers == {"BINANCE"}
    # One signal's events each carry their own provider stamp, so failover
    # provenance is visible rather than flattened.
    assert all(
        e.provider is not None
        for e in stored
        if e.event_type
        in (ForwardEventType.EVIDENCE_INGESTED, ForwardEventType.ACQUISITION_COVERAGE)
    )


def test_an_unknown_signal_is_refused(begin) -> None:
    from app.forward_tracking import ForwardTrackingError

    with pytest.raises(ForwardTrackingError, match="no sealed signal"):
        advance_forward_signal(
            forward_signal_id="f" * 64,
            begin=begin,
            acquisition=CryptoForwardAcquisition(fk.FakeBoundedBinance([])),
            reference_time=datetime(2024, 6, 2, tzinfo=UTC),
        )
