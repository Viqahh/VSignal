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
    VerifiedCalendarState,
    rebuild,
)
from app.forward_tracking import (
    repository as repo,
)
from app.forward_tracking.models import ForwardOutcomeEvent
from app.forward_tracking.policy import expected_close_time
from app.forward_tracking.runtime.acquisition import (
    CrossAssetForwardAcquisition,
    CryptoForwardAcquisition,
)
from app.forward_tracking.runtime.capture import cross_asset_capture, crypto_capture
from app.forward_tracking.runtime.ingestion import advance_forward_signal
from app.forward_tracking.runtime.tracking import capture_forward_decision

from ..conftest import requires_db
from . import _artifacts as art
from . import _fakes as fk
from .test_capture import SEAL

pytestmark = requires_db

H1 = timedelta(hours=1)
M5 = timedelta(minutes=5)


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


@pytest.fixture()
def cross_signal(begin):
    """A sealed, tracked cross-asset signal in the real stores."""
    # A Monday inside the FX week: the accepted session policy treats a
    # weekend key as not due, so a Saturday fixture would never owe one.
    bar_open = datetime(2024, 6, 3, 10, 0, tzinfo=UTC)
    capture = cross_asset_capture(
        art.cross_asset_analysis(
            timeframe="M5", latest_observation=bar_open.isoformat()
        ),
        sealed_at=bar_open,
    )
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


def test_a_genuinely_bounded_request_certifies_its_own_proven_gap(
    begin, signal
) -> None:
    """The restored contract, end to end on crypto.

    The crypto boundary really does send `[K_start, K_end]`, so when the
    answer contains a later bar and nothing for the owed key, the key was
    genuinely requested and genuinely absent. That is a proven market gap,
    and certifying it is correct -- it is the only shape A11C ever allowed
    to certify one.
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
    coverage = [
        e for e in stored if e.event_type is ForwardEventType.ACQUISITION_COVERAGE
    ]
    assert len(coverage) == 1
    # The frozen fields hold the ACTUAL requested canonical keys, both
    # inclusive -- not the returned span, whose oldest key is `key + H1`.
    assert coverage[0].requested_window_start == key
    assert coverage[0].requested_window_end == key + 2 * H1
    assert coverage[0].requested_window_start == fetch.calls[0]["start_key"]
    assert coverage[0].requested_window_end == fetch.calls[0]["end_key"]
    assert coverage[0].coverage_watermark == key + H1
    snapshot = rebuild(signal, stored, reference_time=key + 3 * H1)
    assert snapshot.certified_gap_keys == (key,)
    assert key + H1 in snapshot.ingested_market_keys


def test_an_answer_with_no_bar_at_all_certifies_nothing(begin, signal) -> None:
    """A real bounded request, answered with nothing, proves no watermark.

    Without a proven watermark there is no coverage event for a
    certification to lean on, so the owed key stays uncertainty.
    """
    key = signal.first_admissible_market_key
    result = advance_forward_signal(
        forward_signal_id=signal.forward_signal_id,
        begin=begin,
        acquisition=CryptoForwardAcquisition(fk.FakeBoundedBinance([])),
        reference_time=key + 3 * H1,
    )
    assert not result.coverage_recorded
    stored = _stream(begin, signal)
    assert ForwardEventType.ACQUISITION_COVERAGE not in _types(stored)
    assert ForwardEventType.GAP_RECORDED not in _types(stored)
    assert ForwardEventType.EVIDENCE_UNAVAILABLE in _types(stored)
    snapshot = rebuild(signal, stored, reference_time=key + 3 * H1)
    assert snapshot.certified_gap_keys == ()
    assert snapshot.evidence_unavailable_keys == (key,)


# =====================================================================
# cross-asset: count-only providers ingest bars but prove no scope
# =====================================================================


def test_cross_asset_bars_are_ingested_without_any_coverage(
    begin, cross_signal
) -> None:
    """Required cross proof: evidence yes, `ACQUISITION_COVERAGE` no."""
    key = cross_signal.first_admissible_market_key
    gateway = fk.FakeCrossAssetGateway(
        [fk.cross_candle(key, timeframe=cross_signal.timeframe)]
    )
    result = advance_forward_signal(
        forward_signal_id=cross_signal.forward_signal_id,
        begin=begin,
        acquisition=CrossAssetForwardAcquisition(gateway),
        reference_time=key + 3 * M5,
    )
    assert not result.coverage_recorded
    stored = _stream(begin, cross_signal)
    assert ForwardEventType.ACQUISITION_COVERAGE not in _types(stored)
    assert ForwardEventType.EVIDENCE_INGESTED in _types(stored)
    snapshot = rebuild(cross_signal, stored, reference_time=key + 3 * M5)
    assert key in snapshot.ingested_market_keys
    assert snapshot.coverage_watermarks == ()


def test_a_cross_hole_between_returned_bars_records_no_gap(
    begin, cross_signal
) -> None:
    """K0 and K2 returned, K1 absent: K1 is uncertainty, not a gap.

    The count-only gateway cannot prove K1 was inside a successfully
    covered bounded request, so the returned span must not be allowed to
    certify it.
    """
    k0 = cross_signal.first_admissible_market_key
    gateway = fk.FakeCrossAssetGateway(
        [
            fk.cross_candle(k0, timeframe=cross_signal.timeframe),
            fk.cross_candle(k0 + 2 * M5, timeframe=cross_signal.timeframe),
        ]
    )
    # An OPEN calendar isolates the question to coverage: without one the
    # owed key would be `SESSION_UNVERIFIED`, which is a different kind of
    # uncertainty and would not prove anything about absence.
    calendar = {k0 + i * M5: VerifiedCalendarState.OPEN for i in range(5)}
    advance_forward_signal(
        forward_signal_id=cross_signal.forward_signal_id,
        begin=begin,
        acquisition=CrossAssetForwardAcquisition(gateway),
        reference_time=k0 + 4 * M5,
        verified_calendar=calendar,
    )
    stored = _stream(begin, cross_signal)
    assert ForwardEventType.GAP_RECORDED not in _types(stored)
    assert ForwardEventType.ACQUISITION_COVERAGE not in _types(stored)
    assert ForwardEventType.EVIDENCE_UNAVAILABLE in _types(stored)
    snapshot = rebuild(
        cross_signal,
        stored,
        reference_time=k0 + 4 * M5,
        verified_calendar=calendar,
    )
    assert snapshot.certified_gap_keys == ()
    # K1 stays owed and unresolved rather than being written off.
    assert k0 + M5 not in snapshot.ingested_market_keys
    assert k0 + M5 in snapshot.evidence_unavailable_keys


def test_a_capped_cross_provider_leaves_older_owed_keys_unavailable(
    begin, cross_signal
) -> None:
    """The count cap produces uncertainty, never false completeness."""
    first = cross_signal.first_admissible_market_key
    rows = [
        fk.cross_candle(first + i * M5, timeframe=cross_signal.timeframe)
        for i in range(8)
    ]
    gateway = fk.CappedCrossAssetGateway(rows, cap=2)
    calendar = {first + i * M5: VerifiedCalendarState.OPEN for i in range(10)}
    advance_forward_signal(
        forward_signal_id=cross_signal.forward_signal_id,
        begin=begin,
        acquisition=CrossAssetForwardAcquisition(gateway),
        reference_time=first + 9 * M5,
        verified_calendar=calendar,
    )
    stored = _stream(begin, cross_signal)
    assert ForwardEventType.ACQUISITION_COVERAGE not in _types(stored)
    assert ForwardEventType.GAP_RECORDED not in _types(stored)
    snapshot = rebuild(
        cross_signal,
        stored,
        reference_time=first + 9 * M5,
        verified_calendar=calendar,
    )
    assert snapshot.certified_gap_keys == ()
    # The cap served only the newest two bars; the earliest owed key is
    # uncertainty, not a proven absence.
    assert first in snapshot.evidence_unavailable_keys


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


# =====================================================================
# WAITING / NOT_DUE: polling early makes no provider call and no event
# =====================================================================

#: The crypto fixture's first admissible key is 01:00 on an H1 grid, so its
#: canonical close is exactly 02:00. These are the two exact UTC instants
#: either side of that boundary.
NOT_DUE_YET = datetime(2024, 6, 1, 1, 59, 59, 999_000, tzinfo=UTC)
EXACTLY_DUE = datetime(2024, 6, 1, 2, 0, 0, tzinfo=UTC)


def test_polling_before_the_key_is_due_calls_no_provider(begin, signal) -> None:
    """Proofs 1 and 5: zero provider call, zero events, ephemeral WAITING.

    One millisecond before the owed bar closes there is nothing a provider
    could return. Asking anyway would contradict `WAITING / NOT_DUE`, spend
    quota before evidence could exist, and let an A11E poll just before bar
    close make a request that cannot advance state.
    """
    key = signal.first_admissible_market_key
    assert key == datetime(2024, 6, 1, 1, 0, tzinfo=UTC)
    before = _stream(begin, signal)

    fetch = fk.FakeBoundedBinance(
        [fk.binance_candle(key, timeframe=signal.timeframe)]
    )
    result = advance_forward_signal(
        forward_signal_id=signal.forward_signal_id,
        begin=begin,
        acquisition=CryptoForwardAcquisition(fetch),
        reference_time=NOT_DUE_YET,
    )
    # No provider call at all -- and not modelled as a failed one.
    assert fetch.calls == []
    assert result.acquisition is None
    assert not result.provider_called
    assert not result.coverage_recorded
    assert result.events_appended == 0

    stored = _stream(begin, signal)
    assert len(stored) == len(before)
    for absent in (
        ForwardEventType.ACQUISITION_COVERAGE,
        ForwardEventType.EVIDENCE_UNAVAILABLE,
        ForwardEventType.EVIDENCE_INGESTED,
        ForwardEventType.STATE_CHANGED,
        ForwardEventType.GAP_RECORDED,
    ):
        assert absent not in _types(stored)
    # The WAITING answer stays ephemeral: recomputed, never persisted.
    assert result.resolution.events == ()
    assert result.resolution.snapshot.waiting_for_market_key == key
    assert rebuild(signal, stored, reference_time=NOT_DUE_YET).waiting_for_market_key == key


def test_polling_exactly_at_the_close_instant_acquires(begin, signal) -> None:
    """Proofs 2 and 6: the exact close instant **is** due.

    `classify_absence()` treats `expected_close_time(key) > reference_time`
    as not due, so equality is due and the normal acquisition path runs.
    """
    key = signal.first_admissible_market_key
    fetch = fk.FakeBoundedBinance(
        [fk.binance_candle(key, timeframe=signal.timeframe)]
    )
    result = advance_forward_signal(
        forward_signal_id=signal.forward_signal_id,
        begin=begin,
        acquisition=CryptoForwardAcquisition(fetch),
        reference_time=EXACTLY_DUE,
    )
    assert len(fetch.calls) == 1
    # Exactly the one due canonical key, inclusive on both ends.
    assert fetch.calls[0]["start_key"] == key
    assert fetch.calls[0]["end_key"] == key
    assert result.acquisition is not None
    assert result.acquisition.acquisition_request_id
    assert result.coverage_recorded
    stored = _stream(begin, signal)
    assert ForwardEventType.ACQUISITION_COVERAGE in _types(stored)
    assert ForwardEventType.EVIDENCE_INGESTED in _types(stored)


def test_an_early_poll_then_a_due_poll_behaves_as_one_acquisition(
    begin, signal
) -> None:
    """The A11E sequence: a wasted early poll leaves no trace behind it."""
    key = signal.first_admissible_market_key
    fetch = fk.FakeBoundedBinance(
        [fk.binance_candle(key, timeframe=signal.timeframe)]
    )
    acquisition = CryptoForwardAcquisition(fetch)
    for reference in (NOT_DUE_YET, EXACTLY_DUE):
        advance_forward_signal(
            forward_signal_id=signal.forward_signal_id,
            begin=begin,
            acquisition=acquisition,
            reference_time=reference,
        )
    assert len(fetch.calls) == 1  # the early poll asked nothing
    stored = _stream(begin, signal)
    coverage = [
        e for e in stored if e.event_type is ForwardEventType.ACQUISITION_COVERAGE
    ]
    assert len(coverage) == 1
    assert [e.sequence for e in stored] == list(range(1, len(stored) + 1))


def test_a_cross_asset_early_poll_calls_no_gateway(begin, cross_signal) -> None:
    """Proof 3: the count-only gateway is not called either."""
    key = cross_signal.first_admissible_market_key
    not_due = expected_close_time(key, cross_signal.timeframe) - timedelta(
        milliseconds=1
    )
    before = _stream(begin, cross_signal)
    gateway = fk.FakeCrossAssetGateway(
        [fk.cross_candle(key, timeframe=cross_signal.timeframe)]
    )
    result = advance_forward_signal(
        forward_signal_id=cross_signal.forward_signal_id,
        begin=begin,
        acquisition=CrossAssetForwardAcquisition(gateway),
        reference_time=not_due,
    )
    assert gateway.calls == []
    assert result.acquisition is None
    assert not result.coverage_recorded
    stored = _stream(begin, cross_signal)
    assert len(stored) == len(before)
    assert ForwardEventType.ACQUISITION_COVERAGE not in _types(stored)
    assert ForwardEventType.EVIDENCE_UNAVAILABLE not in _types(stored)
    assert result.resolution.snapshot.waiting_for_market_key == key


def test_a_cross_asset_due_poll_keeps_bars_without_coverage(
    begin, cross_signal
) -> None:
    """Proof 4: at the exact close instant the gateway may be called once,
    and the conservative bars-without-coverage semantics are unchanged."""
    key = cross_signal.first_admissible_market_key
    due = expected_close_time(key, cross_signal.timeframe)
    gateway = fk.FakeCrossAssetGateway(
        [fk.cross_candle(key, timeframe=cross_signal.timeframe)]
    )
    result = advance_forward_signal(
        forward_signal_id=cross_signal.forward_signal_id,
        begin=begin,
        acquisition=CrossAssetForwardAcquisition(gateway),
        reference_time=due,
        verified_calendar={key: VerifiedCalendarState.OPEN},
    )
    assert len(gateway.calls) == 1
    assert result.acquisition is not None
    assert not result.coverage_recorded  # count-only: bars yes, coverage no
    stored = _stream(begin, cross_signal)
    assert ForwardEventType.EVIDENCE_INGESTED in _types(stored)
    assert ForwardEventType.ACQUISITION_COVERAGE not in _types(stored)


# =====================================================================
# a terminal signal re-polled at the same instant is a no-op
# =====================================================================


def test_retrying_a_terminal_signal_at_the_same_instant_is_a_no_op(
    begin, signal
) -> None:
    """A resolved signal re-polled at the resolving instant must not raise.

    The resolver stops at a terminal state before it can classify the next
    key, so it reports **no** `waiting_for_market_key` -- yet
    `expected_next_market_key` has already advanced to K1, whose bar has
    not closed at this reference time. Short-circuiting only on
    `waiting_for_market_key` therefore let this reach `_window()` and raise
    `ForwardTrackingError` where nothing was wrong: the owed key simply
    is not due.
    """
    key = signal.first_admissible_market_key
    resolving = key + H1  # K0's canonical close
    advance_forward_signal(
        forward_signal_id=signal.forward_signal_id,
        begin=begin,
        acquisition=CryptoForwardAcquisition(
            fk.FakeBoundedBinance(
                [fk.binance_candle(key, timeframe=signal.timeframe, low="94", close="95")]
            )
        ),
        reference_time=resolving,
    )
    resolved = _stream(begin, signal)
    snapshot = rebuild(signal, resolved, reference_time=resolving)
    assert snapshot.lifecycle_state is ForwardLifecycleState.RESOLVED
    assert snapshot.waiting_for_market_key is None
    assert snapshot.expected_next_market_key == key + H1

    fetch = fk.FakeBoundedBinance(
        [fk.binance_candle(key, timeframe=signal.timeframe, low="94", close="95")]
    )
    result = advance_forward_signal(
        forward_signal_id=signal.forward_signal_id,
        begin=begin,
        acquisition=CryptoForwardAcquisition(fetch),
        reference_time=resolving,
    )
    # A no-op: no provider call, no identity, no event, no transaction.
    assert fetch.calls == []
    assert result.acquisition is None
    assert not result.provider_called
    assert not result.coverage_recorded
    assert result.events_appended == 0
    after = _stream(begin, signal)
    assert len(after) == len(resolved)
    assert [e.sequence for e in after] == list(range(1, len(after) + 1))
    assert rebuild(signal, after, reference_time=resolving).lifecycle_state is (
        ForwardLifecycleState.RESOLVED
    )


def test_a_terminal_signal_still_accepts_a_due_late_bar(begin, signal) -> None:
    """The no-op must not swallow a genuinely due acquisition.

    Once K1 has closed it is due, so the normal path runs and A11C's own
    terminal rule -- late evidence never reopens a terminal state -- is
    what ignores it, exactly as before.
    """
    key = signal.first_admissible_market_key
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
    fetch = fk.FakeBoundedBinance(
        [fk.binance_candle(key + H1, timeframe=signal.timeframe, high="999")]
    )
    result = advance_forward_signal(
        forward_signal_id=signal.forward_signal_id,
        begin=begin,
        acquisition=CryptoForwardAcquisition(fetch),
        reference_time=key + 2 * H1,
    )
    assert len(fetch.calls) == 1  # K1 is due: the provider was asked
    assert result.provider_called
    snapshot = rebuild(signal, _stream(begin, signal), reference_time=key + 2 * H1)
    assert snapshot.lifecycle_state is ForwardLifecycleState.RESOLVED
