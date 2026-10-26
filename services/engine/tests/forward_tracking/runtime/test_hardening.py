"""A11D hardening regressions for the external-review findings.

Real disposable Postgres; every provider transport is a fake.
"""

from __future__ import annotations

import subprocess
import sys
import threading
from datetime import timedelta
from pathlib import Path

import pytest

from app.forward_tracking import (
    ForwardEventType,
    ForwardTrackingError,
    rebuild,
)
from app.forward_tracking import repository as repo
from app.forward_tracking.models import ForwardOutcomeEvent
from app.forward_tracking.runtime.acquisition import CryptoForwardAcquisition
from app.forward_tracking.runtime.capture import crypto_capture
from app.forward_tracking.runtime.ingestion import advance_forward_signal
from app.forward_tracking.runtime.tracking import capture_forward_decision

from ..conftest import requires_db
from . import _artifacts as art
from . import _fakes as fk
from .test_capture import SEAL

H1 = timedelta(hours=1)


# =====================================================================
# P1-4 -- the write switch reads the process environment only
# =====================================================================


def test_a_dotenv_cannot_enable_forward_writes(tmp_path: Path) -> None:
    """The original incident class, eliminated rather than deferred.

    A developer `.env` already carries `DATABASE_URL`, sometimes pointing at
    production. If this flag were readable from there, an unrelated test run
    could activate real tracking writes. It is read from the process
    environment only.
    """
    (tmp_path / ".env").write_text(
        "VSIGNAL_FORWARD_TRACKING_ENABLED=true\n"
        "DATABASE_URL=postgresql://sentinel:sentinel@sentinel/sentinel\n"
    )
    engine_root = Path(__file__).resolve().parents[3]
    probe = (
        "import sys;"
        f"sys.path.insert(0, {str(engine_root)!r});"
        "from app.forward_tracking.runtime.hook import tracking_enabled;"
        "print(tracking_enabled())"
    )
    env = {"PATH": "/usr/bin:/bin"}
    out = subprocess.run(
        [sys.executable, "-c", probe],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    assert out.stdout.strip() == "False", out.stderr

    # The explicit process environment is the only thing that enables it.
    on = subprocess.run(
        [sys.executable, "-c", probe],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        env={**env, "VSIGNAL_FORWARD_TRACKING_ENABLED": "true"},
        check=True,
    )
    assert on.stdout.strip() == "True", on.stderr

    off = subprocess.run(
        [sys.executable, "-c", probe],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        env={**env, "VSIGNAL_FORWARD_TRACKING_ENABLED": "false"},
        check=True,
    )
    assert off.stdout.strip() == "False", off.stderr


def test_the_switch_declares_no_env_file() -> None:
    from app.forward_tracking.runtime.settings import ForwardTrackingSettings

    assert ForwardTrackingSettings.model_config.get("env_file") is None
    assert ForwardTrackingSettings().enabled is False


def test_permission_is_never_inferred_from_the_database_url() -> None:
    from app.forward_tracking.runtime import hook, settings

    for module in (hook, settings):
        text = Path(module.__file__).read_text()
        assert "database_url" not in text, module.__name__


# =====================================================================
# the remaining proofs need the real stores
# =====================================================================

pytestmark_db = requires_db


@pytest.fixture()
def begin():
    from app.persistence.db import get_engine

    return get_engine().begin


@pytest.fixture()
def signal(begin):
    capture = crypto_capture(art.actionable_crypto_analysis(), sealed_at=SEAL)
    assert capture.signal is not None
    with begin() as conn:
        capture_forward_decision(conn, capture)
    return capture.signal


def _stream(begin, signal):
    with begin() as conn:
        return [
            ForwardOutcomeEvent(**{k: v for k, v in row.items() if k != "recorded_at"})
            for row in repo.list_events(
                conn, forward_signal_id=signal.forward_signal_id
            )
        ]


def _types(events):
    return [e.event_type for e in events]


# =====================================================================
# P1-3 -- one ACQUISITION_COVERAGE row per real acquisition
# =====================================================================


@requires_db
def test_three_identical_acquisitions_record_three_coverage_rows(
    begin, signal
) -> None:
    """§7.2b is "one row per acquisition", not per distinct result.

    Keying on provider/window/watermark collapsed two genuinely separate
    successful calls into one row, losing the audit fact that a second
    acquisition happened.
    """
    key = signal.first_admissible_market_key
    bars = [fk.binance_candle(key, timeframe=signal.timeframe)]
    # The reference time leaves a *due* key owed after the first cycle
    # ingests `key`. With only one bar's worth of clock, cycles two and
    # three would correctly short-circuit on `WAITING / NOT_DUE` and make
    # no provider call -- which is the new contract, not what this test
    # is about.
    # Three genuine provider calls against the same signal state, each
    # returning identical bars, window and watermark.
    outcomes = [
        CryptoForwardAcquisition(fk.FakeBoundedBinance(list(bars))).acquire(
            signal, next_market_key=key, reference_time=key + 3 * H1
        )
        for _ in range(3)
    ]
    assert len({o.acquisition_request_id for o in outcomes}) == 3
    assert len({o.coverage_watermark for o in outcomes}) == 1

    class _Prefetched:
        def __init__(self, outcome):
            self._outcome = outcome

        def acquire(self, *_a, **_kw):
            return self._outcome

    for outcome in outcomes:
        advance_forward_signal(
            forward_signal_id=signal.forward_signal_id,
            begin=begin,
            acquisition=_Prefetched(outcome),
            reference_time=key + 3 * H1,
        )
    stored = _stream(begin, signal)
    coverage = [
        e for e in stored if e.event_type is ForwardEventType.ACQUISITION_COVERAGE
    ]
    assert len(coverage) == 3
    ids = {e.acquisition_request_id for e in coverage}
    assert len(ids) == 3
    assert all(value for value in ids)
    # Identical windows and watermarks across all three.
    assert len({e.coverage_watermark for e in coverage}) == 1
    # Still one piece of evidence, and the stream still replays.
    assert len([e for e in stored if e.event_type is ForwardEventType.EVIDENCE_INGESTED]) == 1
    assert [e.sequence for e in stored] == list(range(1, len(stored) + 1))
    snapshot = rebuild(signal, stored, reference_time=key + 3 * H1)
    assert snapshot.coverage_watermarks == (key, key, key)


@requires_db
def test_retrying_the_persistence_of_one_acquisition_records_one_row(
    begin, signal
) -> None:
    """The same outcome reused keeps its acquisition identity."""
    key = signal.first_admissible_market_key
    acquisition = CryptoForwardAcquisition(
        fk.FakeBoundedBinance([fk.binance_candle(key, timeframe=signal.timeframe)])
    )
    outcome = acquisition.acquire(
        signal, next_market_key=key, reference_time=key + H1
    )

    class _Replay:
        def acquire(self, *_a, **_kw):
            return outcome

    for _ in range(3):
        advance_forward_signal(
            forward_signal_id=signal.forward_signal_id,
            begin=begin,
            acquisition=_Replay(),
            reference_time=key + H1,
        )
    coverage = [
        e
        for e in _stream(begin, signal)
        if e.event_type is ForwardEventType.ACQUISITION_COVERAGE
    ]
    assert len(coverage) == 1
    assert coverage[0].acquisition_request_id == outcome.acquisition_request_id


@requires_db
def test_a_failed_acquisition_records_no_coverage_row(begin, signal) -> None:
    key = signal.first_admissible_market_key
    for _ in range(3):
        advance_forward_signal(
            forward_signal_id=signal.forward_signal_id,
            begin=begin,
            acquisition=CryptoForwardAcquisition(
                fk.FakeBoundedBinance(error=TimeoutError("down"))
            ),
            reference_time=key + 2 * H1,
        )
    stored = _stream(begin, signal)
    assert ForwardEventType.ACQUISITION_COVERAGE not in _types(stored)


# =====================================================================
# P1-2 -- the write transaction locks before it reads
# =====================================================================


@requires_db
def test_concurrent_contradictory_ingestion_cannot_split_the_stream(
    begin, signal
) -> None:
    """The exact P1-2 race.

    Both provider calls complete before either durable phase starts, and
    they disagree about the same owed key. Without locking before reading,
    both writers resolved against the same old stream and each stored its
    own bar as fresh evidence -- a gapless sequence over a semantically
    wrong stream with two unconflicted competing facts for one key.
    """
    key = signal.first_admissible_market_key
    reference = key + H1

    # Both acquisitions finish up front; only persistence is concurrent.
    outcomes = [
        CryptoForwardAcquisition(
            fk.FakeBoundedBinance(
                [fk.binance_candle(key, timeframe=signal.timeframe, high=high)]
            )
        ).acquire(signal, next_market_key=key, reference_time=reference)
        for high in ("101", "500")
    ]

    class _Prefetched:
        def __init__(self, outcome):
            self._outcome = outcome

        def acquire(self, *_a, **_kw):
            return self._outcome

    barrier = threading.Barrier(2)
    errors: list[BaseException] = []

    def run(outcome) -> None:
        try:
            barrier.wait(timeout=15)
            advance_forward_signal(
                forward_signal_id=signal.forward_signal_id,
                begin=begin,
                acquisition=_Prefetched(outcome),
                reference_time=reference,
            )
        except BaseException as exc:  # noqa: BLE001 - collected and asserted
            errors.append(exc)

    threads = [threading.Thread(target=run, args=(o,)) for o in outcomes]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    stored = _stream(begin, signal)
    ingested = [
        e for e in stored if e.event_type is ForwardEventType.EVIDENCE_INGESTED
    ]
    conflicts = [
        e for e in stored if e.event_type is ForwardEventType.EVIDENCE_CONFLICT
    ]

    # Gapless, and exactly one original fact for the key.
    assert [e.sequence for e in stored] == list(range(1, len(stored) + 1))
    assert len(ingested) == 1, [e.model_dump() for e in ingested]
    # The differing copy is either a durable conflict, or the second writer
    # failed closed under an accepted invariant -- never two unconflicted
    # competing facts.
    assert len(conflicts) == 1 or errors, errors
    # Deterministic rebuild, and no contradictory terminal verdict.
    snapshot = rebuild(signal, stored, reference_time=reference)
    assert rebuild(signal, stored, reference_time=reference) == snapshot


@requires_db
def test_identical_concurrent_acquisitions_stay_idempotent(begin, signal) -> None:
    key = signal.first_admissible_market_key
    reference = key + H1
    outcome = CryptoForwardAcquisition(
        fk.FakeBoundedBinance([fk.binance_candle(key, timeframe=signal.timeframe)])
    ).acquire(signal, next_market_key=key, reference_time=reference)

    class _Replay:
        def acquire(self, *_a, **_kw):
            return outcome

    barrier = threading.Barrier(3)
    errors: list[BaseException] = []

    def run() -> None:
        try:
            barrier.wait(timeout=15)
            advance_forward_signal(
                forward_signal_id=signal.forward_signal_id,
                begin=begin,
                acquisition=_Replay(),
                reference_time=reference,
            )
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=run) for _ in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    stored = _stream(begin, signal)
    assert [e.sequence for e in stored] == list(range(1, len(stored) + 1))
    assert len([e for e in stored if e.event_type is ForwardEventType.EVIDENCE_INGESTED]) == 1
    assert len([e for e in stored if e.event_type is ForwardEventType.ACQUISITION_COVERAGE]) == 1


@requires_db
def test_the_row_lock_is_taken_before_the_stream_is_read() -> None:
    """Structural, so the ordering cannot silently regress."""
    import inspect

    from app.forward_tracking.runtime import ingestion

    source = inspect.getsource(ingestion.advance_forward_signal)
    write_phase = source[source.rindex("with begin() as conn:") :]
    assert write_phase.index("lock_signal_for_update") < write_phase.index("_load(")


@requires_db
def test_an_unknown_signal_cannot_be_locked(begin) -> None:
    with pytest.raises(ForwardTrackingError, match="to lock"):
        with begin() as conn:
            repo.lock_signal_for_update(conn, forward_signal_id="f" * 64)


# =====================================================================
# P2 -- genuine mixed provider provenance
# =====================================================================


@requires_db
def test_two_providers_can_legitimately_stamp_one_signals_stream(
    begin, signal
) -> None:
    """A11C permits mixed provenance; this proves it, rather than proving
    that a single provider's stamp is present."""
    key = signal.first_admissible_market_key
    # Cycle 1, provider A.
    advance_forward_signal(
        forward_signal_id=signal.forward_signal_id,
        begin=begin,
        acquisition=CryptoForwardAcquisition(
            fk.FakeBoundedBinance([fk.binance_candle(key, timeframe=signal.timeframe)])
        ),
        reference_time=key + H1,
    )
    first = _stream(begin, signal)
    assert {
        e.provider for e in first if e.event_type is ForwardEventType.EVIDENCE_INGESTED
    } == {"BINANCE"}

    # Cycle 2, the same accepted stack but a different provider stamp on
    # the normalized evidence -- what a failover would produce.
    class _OtherProvider:
        def acquire(self, sig, *, next_market_key, reference_time):
            from decimal import Decimal
            from uuid import uuid4

            from app.forward_tracking.policy import expected_close_time
            from app.forward_tracking.resolver import ForwardEvidenceBar
            from app.forward_tracking.runtime.acquisition import AcquisitionOutcome

            bar = ForwardEvidenceBar(
                market_key=next_market_key,
                close_time=expected_close_time(next_market_key, sig.timeframe),
                open=Decimal("100"),
                high=Decimal("101"),
                low=Decimal("99"),
                close=Decimal("100"),
                provider="TWELVE_DATA",
                data_semantics="OHLC",
                provider_as_of=reference_time,
            )
            return AcquisitionOutcome(
                provider="TWELVE_DATA",
                requested_timeframe=sig.timeframe,
                requested_window_start=next_market_key,
                requested_window_end=next_market_key,
                coverage_watermark=next_market_key,
                provider_as_of=reference_time,
                data_semantics="OHLC",
                bars=(bar,),
                acquisition_request_id=uuid4().hex,
                desired_window_start=next_market_key,
                desired_window_end=next_market_key,
            )

    advance_forward_signal(
        forward_signal_id=signal.forward_signal_id,
        begin=begin,
        acquisition=_OtherProvider(),
        reference_time=key + 2 * H1,
    )
    stored = _stream(begin, signal)
    providers = {
        e.provider
        for e in stored
        if e.event_type
        in (ForwardEventType.EVIDENCE_INGESTED, ForwardEventType.ACQUISITION_COVERAGE)
    }
    # Both provenance values remain visible on one signal's stream.
    assert providers == {"BINANCE", "TWELVE_DATA"}
    # Nothing was overwritten and no digest was bypassed.
    ingested = [
        e for e in stored if e.event_type is ForwardEventType.EVIDENCE_INGESTED
    ]
    assert len(ingested) == 2
    assert len({e.evidence_market_key for e in ingested}) == 2
    assert ForwardEventType.EVIDENCE_CONFLICT not in _types(stored)
    snapshot = rebuild(signal, stored, reference_time=key + 2 * H1)
    assert snapshot.evaluated_market_keys == (key, key + H1)
