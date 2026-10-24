"""A11C acceptance-hardening regressions (P1-36..P1-38)."""

from __future__ import annotations

import pathlib
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.forward_tracking import (
    CROSS_ASSET_INSTRUMENT_FAMILIES,
    ForwardEventType,
    ForwardLifecycleState,
    ForwardTargetState,
    ForwardTrackingError,
    SessionFamily,
    rebuild,
    resolve,
    session_family_for_signal,
)

from . import _a11c as a
from . import _factories as f

K0 = a.FIRST_ADMISSIBLE
K1 = K0 + a.M5
K2 = K0 + 2 * a.M5
DUE = K0 + timedelta(minutes=6)


def _types(events):
    return [e.event_type for e in events]


# =====================================================================
# P1-36 -- a persisted row must agree with its own evidence
# =====================================================================


def _mutate(events, event_type, **update):
    """Rewrite one persisted row's payload, keeping its idempotency key.

    The frozen preimage binds identity, not payload, so the key survives
    every change here -- which is exactly why the key alone is not proof.
    """
    out = []
    for event in events:
        if event.event_type is event_type:
            out.append(event.model_copy(update=update))
        else:
            out.append(event)
    return out


def test_a_persisted_verdict_contradicting_its_ohlc_is_rejected() -> None:
    """Quiet OHLC with a persisted `TARGET_RESOLVED(TP_HIT)`."""
    signal = f.signal()
    live = resolve(signal, [a.quiet(K0)], reference_time=K0 + a.M5)
    forged = [
        *live.events,
        live.events[0].model_copy(
            update={
                "id": __import__("uuid").uuid4(),
                "sequence": 99,
                "event_type": ForwardEventType.TARGET_RESOLVED,
                "target_level": "1",
                "target_state": ForwardTargetState.TP_HIT,
                "idempotency_key": "f" * 64,
            }
        ),
    ]
    with pytest.raises(ForwardTrackingError, match="does not produce"):
        rebuild(signal, forged, reference_time=K0 + a.M5)


def test_a_persisted_tp_hit_over_sl_evidence_is_rejected() -> None:
    """Same four-tuple key, opposite verdict.

    The OHLC implies `SL_HIT`; the row claims `TP_HIT`. Matching the key
    used to be enough, and replay then mutated the snapshot to `SL_HIT`
    while claiming to reproduce the stream.
    """
    signal = f.signal()
    live = resolve(signal, [a.sl(K0)], reference_time=K0 + a.M5)
    resolved = [
        e for e in live.events if e.event_type is ForwardEventType.TARGET_RESOLVED
    ]
    assert resolved and resolved[0].target_state is ForwardTargetState.SL_HIT
    forged = _mutate(
        live.events,
        ForwardEventType.TARGET_RESOLVED,
        target_state=ForwardTargetState.TP_HIT,
    )
    # The idempotency keys are untouched.
    assert [e.idempotency_key for e in forged] == [
        e.idempotency_key for e in live.events
    ]
    with pytest.raises(ForwardTrackingError, match="disagrees with its own"):
        rebuild(signal, forged, reference_time=K0 + a.M5)


def test_a_persisted_expired_over_insufficient_evidence_is_rejected() -> None:
    """Expiry evidence implies `INSUFFICIENT_DATA`; the row says `EXPIRED`."""
    signal = a.grid_aligned_signal()
    past = signal.expires_at + timedelta(minutes=1)
    live = resolve(signal, (), reference_time=past)
    assert set(live.snapshot.target_states.values()) == {
        ForwardTargetState.INSUFFICIENT_DATA
    }
    forged = _mutate(
        live.events,
        ForwardEventType.TARGET_RESOLVED,
        target_state=ForwardTargetState.EXPIRED,
    )
    with pytest.raises(ForwardTrackingError, match="disagrees with its own"):
        rebuild(signal, forged, reference_time=past)


def test_a_persisted_lifecycle_state_contradicting_the_graph_is_rejected() -> None:
    signal = f.signal()
    live = resolve(signal, [a.quiet(K0)], reference_time=K0 + a.M5)
    forged = _mutate(
        live.events,
        ForwardEventType.STATE_CHANGED,
        lifecycle_state=ForwardLifecycleState.RESOLVED,
    )
    with pytest.raises(ForwardTrackingError, match="disagrees with its own"):
        rebuild(signal, forged, reference_time=K0 + a.M5)


def test_a_persisted_evaluation_naming_the_wrong_key_is_rejected() -> None:
    signal = f.signal()
    live = resolve(signal, [a.quiet(K0)], reference_time=K0 + a.M5)
    forged = _mutate(
        live.events,
        ForwardEventType.EVIDENCE_EVALUATED,
        evidence_market_key=K1,
    )
    with pytest.raises(ForwardTrackingError, match="disagrees with its own"):
        rebuild(signal, forged, reference_time=K0 + a.M5)


def test_the_target_state_was_not_added_to_the_identity_preimage() -> None:
    """The fix validates payload; it does not widen identity.

    Widening the preimage would make the two rows different events and hide
    the contradiction instead of surfacing it.
    """
    signal = f.signal()
    live = resolve(signal, [a.sl(K0)], reference_time=K0 + a.M5)
    original = [
        e for e in live.events if e.event_type is ForwardEventType.TARGET_RESOLVED
    ][0]
    flipped = original.model_copy(
        update={"target_state": ForwardTargetState.TP_HIT}
    )
    assert flipped.idempotency_key == original.idempotency_key


@pytest.mark.parametrize(
    ("bars", "expected"),
    [
        pytest.param([a.tp1(K0)], ForwardTargetState.TP_HIT, id="tp"),
        pytest.param([a.sl(K0)], ForwardTargetState.SL_HIT, id="sl"),
        pytest.param([a.both(K0)], ForwardTargetState.AMBIGUOUS, id="ambiguous"),
    ],
)
def test_a_valid_stream_still_rebuilds_exactly(bars, expected) -> None:
    signal = f.signal()
    reference = K0 + a.M5
    live = resolve(signal, bars, reference_time=reference)
    replayed = rebuild(signal, live.events, reference_time=reference)
    assert replayed == live.snapshot
    assert replayed.target_states["1"] is expected


@pytest.mark.parametrize("terminal", ["EXPIRED", "INSUFFICIENT_DATA"])
def test_a_valid_terminal_stream_still_rebuilds_exactly(terminal) -> None:
    signal = a.grid_aligned_signal()
    past = signal.expires_at + timedelta(minutes=1)
    keys = [K0 + i * a.M5 for i in range(6)]
    bars = [a.quiet(k) for k in keys] if terminal == "EXPIRED" else []
    live = resolve(signal, bars, reference_time=past)
    assert set(live.snapshot.target_states.values()) == {
        ForwardTargetState[terminal]
    }
    assert rebuild(signal, live.events, reference_time=past) == live.snapshot


# =====================================================================
# P1-37 -- proof must come earlier in the stream
# =====================================================================


def test_a_gap_before_its_coverage_proof_is_rejected() -> None:
    """Backwards causality: a later acquisition cannot justify an earlier gap."""
    signal = f.signal()
    coverage = a.coverage(signal, window_start=K0, watermark=K1)
    live = resolve(signal, (), reference_time=DUE, prior_events=[coverage])
    gap = [e for e in live.events if e.event_type is ForwardEventType.GAP_RECORDED]
    assert len(gap) == 1

    inverted = [
        gap[0].model_copy(update={"sequence": 1}),
        coverage.model_copy(update={"sequence": 2}),
    ]
    with pytest.raises(ForwardTrackingError, match="no prior qualifying"):
        rebuild(signal, inverted, reference_time=DUE)


def test_coverage_before_its_gap_is_accepted() -> None:
    signal = f.signal()
    coverage = a.coverage(signal, window_start=K0, watermark=K1)
    live = resolve(signal, (), reference_time=DUE, prior_events=[coverage])
    stream = [coverage, *live.events]
    assert [e.sequence for e in stream] == sorted(e.sequence for e in stream)
    replayed = rebuild(signal, stream, reference_time=DUE)
    assert replayed.certified_gap_keys == (K0,)


def test_a_gap_with_no_coverage_at_all_is_rejected() -> None:
    signal = f.signal()
    coverage = a.coverage(signal, window_start=K0, watermark=K1)
    live = resolve(signal, (), reference_time=DUE, prior_events=[coverage])
    orphan = [
        e for e in live.events if e.event_type is ForwardEventType.GAP_RECORDED
    ]
    with pytest.raises(ForwardTrackingError, match="no prior qualifying"):
        rebuild(signal, orphan, reference_time=DUE)


def test_a_conflict_with_no_prior_ingestion_is_rejected() -> None:
    signal = f.signal()
    live = resolve(
        signal, [a.quiet(K0), a.bar(K0, high="500")], reference_time=K0 + a.M5
    )
    orphan = [
        e for e in live.events if e.event_type is ForwardEventType.EVIDENCE_CONFLICT
    ]
    assert len(orphan) == 1
    with pytest.raises(ForwardTrackingError, match="no prior EVIDENCE_INGESTED"):
        rebuild(signal, orphan, reference_time=K0 + a.M5)


def test_a_conflict_before_the_original_ingestion_is_rejected() -> None:
    signal = f.signal()
    live = resolve(
        signal, [a.quiet(K0), a.bar(K0, high="500")], reference_time=K0 + a.M5
    )
    ingested = next(
        e for e in live.events if e.event_type is ForwardEventType.EVIDENCE_INGESTED
    )
    conflict = next(
        e for e in live.events if e.event_type is ForwardEventType.EVIDENCE_CONFLICT
    )
    inverted = [
        conflict.model_copy(update={"sequence": 1}),
        ingested.model_copy(update={"sequence": 2}),
    ]
    with pytest.raises(ForwardTrackingError, match="no prior EVIDENCE_INGESTED"):
        rebuild(signal, inverted, reference_time=K0 + a.M5)


def test_ingestion_then_a_differing_digest_is_accepted() -> None:
    signal = f.signal()
    live = resolve(
        signal, [a.quiet(K0), a.bar(K0, high="500")], reference_time=K0 + a.M5
    )
    replayed = rebuild(signal, live.events, reference_time=K0 + a.M5)
    assert replayed.conflict_keys == (K0,)
    assert replayed == live.snapshot


# =====================================================================
# P1-38 -- the instrument must belong to its declared asset family
# =====================================================================


@pytest.mark.parametrize(
    ("instrument", "family", "expected"),
    [
        ("EURUSD", "FOREX", SessionFamily.OTC_WEEKDAY),
        ("XAUUSD", "METAL", SessionFamily.OTC_WEEKDAY),
        ("WTIUSD", "ENERGY", SessionFamily.OTC_WEEKDAY),
        ("SPX", "INDEX", SessionFamily.CASH_INDEX_EXCHANGE),
    ],
)
def test_a_registry_pair_derives_exactly_one_family(
    instrument, family, expected
) -> None:
    signal = f.cross_signal(instrument=instrument, asset_family=family)
    assert session_family_for_signal(signal) is expected


@pytest.mark.parametrize(
    ("instrument", "family"),
    [
        ("EURUSD", "METAL"),
        ("XAUUSD", "FOREX"),
        # The dangerous one: an index deriving OTC_WEEKDAY instead of
        # CASH_INDEX_EXCHANGE puts session semantics back under caller
        # control through an invalid seal.
        ("SPX", "FOREX"),
        ("WTIUSD", "INDEX"),
    ],
)
def test_a_mismatched_pair_cannot_be_sealed(instrument, family) -> None:
    with pytest.raises(ValidationError, match="instrument, not"):
        f.cross_signal(instrument=instrument, asset_family=family)


def test_an_unknown_cross_instrument_cannot_be_sealed() -> None:
    with pytest.raises(ValidationError, match="not a canonical cross-asset"):
        f.cross_signal(instrument="EURGBP", asset_family="FOREX")


def test_the_local_mapping_matches_the_canonical_registry() -> None:
    """Test-only parity pin (the accepted A11B pattern).

    Production forward code may import the registry's *values* but not the
    module: `app.cross_asset.domain` cannot be imported without executing
    `app/cross_asset/__init__.py`, which pulls in
    `app.cross_asset.providers`. This test may import it freely.
    """
    from app.cross_asset.domain import CANONICAL_INSTRUMENTS

    assert dict(CROSS_ASSET_INSTRUMENT_FAMILIES) == {
        name: spec.asset_class.value
        for name, spec in CANONICAL_INSTRUMENTS.items()
    }


def test_a_crypto_instrument_is_not_a_cross_asset_one() -> None:
    assert "BTCUSDT" not in CROSS_ASSET_INSTRUMENT_FAMILIES
    # And the crypto path still derives its own family.
    assert session_family_for_signal(f.signal()) is SessionFamily.CRYPTO_24_7


def test_an_index_plan_derives_the_exchange_family_end_to_end() -> None:
    signal = f.cross_signal(instrument="SPX", asset_family="INDEX")
    key = signal.first_admissible_market_key
    result = resolve(signal, (), reference_time=key + timedelta(minutes=6))
    # A cash index on a weekday needs a verified calendar; it fails closed
    # rather than being read as an OTC trading bar.
    assert _types(result.events) == [ForwardEventType.SESSION_UNVERIFIED]


def test_a_decimal_rescale_is_not_a_payload_disagreement() -> None:
    """Scale-equivalent stored values must not look like contradictions."""
    signal = f.signal()
    live = resolve(signal, [a.quiet(K0)], reference_time=K0 + a.M5)
    rescaled = _mutate(
        live.events,
        ForwardEventType.EVIDENCE_INGESTED,
        evidence_open=Decimal("100.00"),
        evidence_close=Decimal("100.000"),
    )
    assert rebuild(signal, rescaled, reference_time=K0 + a.M5) == live.snapshot


def test_the_frozen_utc_clock_is_unchanged_by_this_pass() -> None:
    assert a.FIRST_ADMISSIBLE == datetime(2026, 10, 21, 10, 10, tzinfo=UTC)


# =====================================================================
# P1-41 -- the crypto instrument must be in the accepted universe
# =====================================================================


@pytest.mark.parametrize(
    "instrument", ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"]
)
def test_every_accepted_crypto_symbol_derives_24_7(instrument) -> None:
    signal = f.signal(instrument=instrument)
    assert signal.asset_family == "CRYPTO"
    assert session_family_for_signal(signal) is SessionFamily.CRYPTO_24_7


@pytest.mark.parametrize(
    "instrument",
    [
        # The symmetric hole P1-38 closed on the cross-asset side: an index
        # or an FX pair sealed as crypto would be granted 24/7 semantics.
        pytest.param("SPX", id="index"),
        pytest.param("EURUSD", id="forex"),
        pytest.param("DOGEUSDT", id="unlisted-crypto"),
        pytest.param("", id="empty"),
    ],
)
def test_an_off_universe_crypto_instrument_cannot_be_sealed(instrument) -> None:
    with pytest.raises(ValidationError):
        f.signal(instrument=instrument)


def test_the_policy_also_refuses_an_off_universe_instrument() -> None:
    """Defence in depth: a malformed object reaching policy gets nothing.

    The model constructor already refuses such a plan, so the check is
    bypassed here to prove the second line exists independently.
    """
    good = f.signal()
    forged = good.model_construct(**{**dict(good), "instrument": "SPX"})
    with pytest.raises(ForwardTrackingError, match="not an accepted crypto symbol"):
        session_family_for_signal(forged)


def test_the_accepted_crypto_universe_is_reused_not_redeclared() -> None:
    from app.market_data.symbols import SUPPORTED_SYMBOLS

    assert sorted(SUPPORTED_SYMBOLS) == [
        "BNBUSDT",
        "BTCUSDT",
        "ETHUSDT",
        "SOLUSDT",
    ]
    # No second copy lives in the forward package.
    for module in ("domain", "identity", "policy"):
        source = (
            __import__(f"app.forward_tracking.{module}", fromlist=["x"]).__file__
        )
        text = pathlib.Path(source).read_text()
        assert "BTCUSDT" not in text, module


def test_a_cross_asset_instrument_is_not_a_crypto_one() -> None:
    """The two universes stay disjoint, so neither check can be satisfied
    by the other's instrument."""
    from app.market_data.symbols import SUPPORTED_SYMBOLS

    assert set(SUPPORTED_SYMBOLS).isdisjoint(CROSS_ASSET_INSTRUMENT_FAMILIES)
