"""Sealed cross-asset **evidence** (31 cells) vs production **replay** cells (29).

The authorized production run's replayability gate found XAUUSD M30 and H1
structurally unable to warm up: a highly regular absent interval around
22:00-23:00 UTC chops them into 46- and 23-bar segments. Twelve Data's
published Commodity Aggregate contract describes XAU/USD as 24/7, so
regularity alone cannot be asserted as a scheduled closure over
``a10-cross-asset-session-policy-v0.2``'s conservatism.

The resolution is a replay-eligibility downgrade, not a dataset change. These
tests hold that line from both sides: the sealed series stay sealed,
readable, verifiable and usable as lower evidence, and the production replay
universe is 29 cells.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest

from app.cross_asset.domain import CANONICAL_INSTRUMENTS
from app.historical_evaluation.cross_asset_dataset import (
    CROSS_ASSET_REPLAY_KEYS,
    CROSS_ASSET_SERIES_KEYS,
    SESSION_POLICY_VERSION,
    CrossAssetSeriesKey,
    iter_cross_asset_series,
    verify_cross_asset_series,
)
from app.historical_evaluation.crypto_replay import CRYPTO_CELLS
from app.historical_evaluation.full_replay import (
    REPLAY_YEARS,
    FullReplayPreflight,
    accepted_selections,
    cross_asset_replay_capability,
    preflight_full_replay,
)
from app.historical_evaluation.lower_evidence import (
    FamilySource,
    audit_lower_evidence,
    sealed_lower_timeframes,
)
from app.historical_evaluation.multimarket import (
    PROPOSED_MULTI_MARKET_DATASET_VERSION,
    REPLAY_ELIGIBLE_CROSS_ASSET_CELLS,
    REPLAY_INELIGIBLE_CROSS_ASSET_CELLS,
    REPLAY_SESSION_CONTINUITY_UNVERIFIED,
    SEALED_COMPOSITE_DATASET_HASH,
    SEALED_CROSS_ASSET_CELLS,
    HistoricalEligibility,
    historical_contract_for,
    historical_replay_disposition,
)
from app.historical_evaluation.replay import (
    REPLAY_CONTRACT_VERSION,
    REPLAY_WINDOW_BARS,
    fixture_dataset_identity,
)

from .replay_helpers import bar, persist

_DOWNGRADED = (("XAUUSD", "M30"), ("XAUUSD", "H1"))


# -- the sealed evidence registry is untouched -----------------------------


def test_the_sealed_dataset_still_has_exactly_31_cross_cells() -> None:
    assert sum(len(v) for v in SEALED_CROSS_ASSET_CELLS.values()) == 31
    assert len(CROSS_ASSET_SERIES_KEYS) == 31
    assert SEALED_CROSS_ASSET_CELLS["XAUUSD"] == ("M1", "M5", "M15", "M30", "H1")


def test_the_sealed_dataset_identity_is_unchanged() -> None:
    assert SESSION_POLICY_VERSION == "a10-cross-asset-session-policy-v0.2"
    assert PROPOSED_MULTI_MARKET_DATASET_VERSION == "historical-dataset-v0.2"
    assert SEALED_COMPOSITE_DATASET_HASH == (
        "c08bee77d211b750f915cfe833af66f97cf641f0ac7ebc6012f04f2c9817562c"
    )


@pytest.mark.parametrize(("instrument", "timeframe"), _DOWNGRADED)
def test_a_downgraded_cell_still_constructs_reads_and_verifies(
    tmp_path: Path, instrument: str, timeframe: str
) -> None:
    """Not corrupt, not invalid: still a real sealed series."""
    key = CrossAssetSeriesKey(instrument, timeframe)
    assert key in CROSS_ASSET_SERIES_KEYS
    bars = [
        bar(key, _instant(key, index), close=str(1800 + index)) for index in range(12)
    ]
    persist(tmp_path, key, bars)
    assert len(list(iter_cross_asset_series(tmp_path, key))) == 12
    summary = verify_cross_asset_series(tmp_path, key)
    assert summary.candle_count == 12
    assert summary.series_hash


def _instant(key: CrossAssetSeriesKey, index: int):
    from datetime import UTC, datetime

    return datetime(2022, 1, 3, tzinfo=UTC) + index * key.interval


# -- the replay-eligibility registry ---------------------------------------


def test_the_replay_registry_has_exactly_29_cells() -> None:
    assert sum(len(v) for v in REPLAY_ELIGIBLE_CROSS_ASSET_CELLS.values()) == 29
    assert len(CROSS_ASSET_REPLAY_KEYS) == 29
    assert REPLAY_ELIGIBLE_CROSS_ASSET_CELLS["XAUUSD"] == ("M1", "M5", "M15")
    for instrument in ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD"):
        assert REPLAY_ELIGIBLE_CROSS_ASSET_CELLS[instrument] == (
            "M1",
            "M5",
            "M15",
            "M30",
            "H1",
            "D1",
        )
    assert REPLAY_ELIGIBLE_CROSS_ASSET_CELLS["SPX"] == ("D1",)
    assert REPLAY_ELIGIBLE_CROSS_ASSET_CELLS["DJI"] == ("D1",)


def test_exactly_the_two_xau_cells_are_downgraded() -> None:
    downgraded = {
        (key.instrument, key.timeframe)
        for key in CROSS_ASSET_SERIES_KEYS
        if key not in CROSS_ASSET_REPLAY_KEYS
    }
    assert downgraded == set(_DOWNGRADED)


def test_the_downgrade_reason_is_explicit_and_stable() -> None:
    assert REPLAY_SESSION_CONTINUITY_UNVERIFIED == (
        "REPLAY_SESSION_CONTINUITY_UNVERIFIED"
    )
    for instrument, timeframe in _DOWNGRADED:
        assert (
            historical_replay_disposition(instrument, timeframe)
            == REPLAY_SESSION_CONTINUITY_UNVERIFIED
        )
    assert dict(REPLAY_INELIGIBLE_CROSS_ASSET_CELLS["XAUUSD"]) == {
        "M30": REPLAY_SESSION_CONTINUITY_UNVERIFIED,
        "H1": REPLAY_SESSION_CONTINUITY_UNVERIFIED,
    }


def test_a_replay_eligible_cell_has_no_disposition() -> None:
    for key in CROSS_ASSET_REPLAY_KEYS:
        assert historical_replay_disposition(key.instrument, key.timeframe) is None


def test_the_xau_contract_keeps_sealed_eligibility_and_live_capability() -> None:
    contract = historical_contract_for("XAUUSD")
    # Sealed historical evidence: unchanged, all five intraday timeframes.
    assert contract.eligibility is HistoricalEligibility.ELIGIBLE
    assert contract.eligible_timeframes == ("M1", "M5", "M15", "M30", "H1")
    assert contract.historical_dataset_hash == SEALED_COMPOSITE_DATASET_HASH
    # Production replay base cells: only the three that can warm up.
    assert contract.replay_timeframes == ("M1", "M5", "M15")
    # Live capability is a different catalog entirely and is not touched.
    assert "XAUUSD" in CANONICAL_INSTRUMENTS
    assert contract.runtime_verified_timeframes == ()


def test_a_contract_cannot_downgrade_without_a_reason() -> None:
    from app.historical_evaluation.multimarket import HistoricalInstrumentContract
    from app.historical_evaluation.sessions import SessionFamily

    with pytest.raises(ValueError, match="needs a reason"):
        HistoricalInstrumentContract(
            instrument="XAUUSD",
            asset_class=historical_contract_for("XAUUSD").asset_class,
            eligibility=HistoricalEligibility.ELIGIBLE,
            eligible_timeframes=("M1", "M5", "M15", "M30"),
            runtime_verified_timeframes=(),
            session_family=SessionFamily.OTC_WEEKDAY,
            historical_provider_identity="p",
            historical_dataset_version="v",
            historical_dataset_hash="h",
            replay_eligible_timeframes=("M1", "M5"),
        )


def test_a_contract_cannot_promote_an_unsealed_timeframe_to_replay() -> None:
    from app.historical_evaluation.multimarket import HistoricalInstrumentContract
    from app.historical_evaluation.sessions import SessionFamily

    with pytest.raises(ValueError, match="sealed evidence first"):
        HistoricalInstrumentContract(
            instrument="XAUUSD",
            asset_class=historical_contract_for("XAUUSD").asset_class,
            eligibility=HistoricalEligibility.ELIGIBLE,
            eligible_timeframes=("M1", "M5"),
            runtime_verified_timeframes=(),
            session_family=SessionFamily.OTC_WEEKDAY,
            historical_provider_identity="p",
            historical_dataset_version="v",
            historical_dataset_hash="h",
            replay_eligible_timeframes=("M1", "M5", "D1"),
        )


# -- the rebaselined production universe -----------------------------------


def _full_plan() -> FullReplayPreflight:
    from app.historical_evaluation.crypto_replay import crypto_selections

    return FullReplayPreflight(
        identity=fixture_dataset_identity("rebaselined-universe"),
        executions=tuple(
            (key, selection, year)
            for key in CROSS_ASSET_REPLAY_KEYS
            for selection in accepted_selections(key)
            for year in REPLAY_YEARS
        ),
        years=REPLAY_YEARS,
        crypto_dataset_hash="a" * 64,
        crypto_executions=tuple(
            (key, selection, year)
            for key in CRYPTO_CELLS
            for selection in crypto_selections(key)
            for year in REPLAY_YEARS
        ),
    )


def test_the_rebaselined_universe_counts_are_exact() -> None:
    plan = _full_plan()
    cross_selections = sum(len(v) for v in plan.selections().values())
    crypto_selections = sum(len(v) for v in plan.crypto_selections_by_cell().values())
    assert len(CROSS_ASSET_REPLAY_KEYS) == 29
    assert len(CRYPTO_CELLS) == 28
    assert len(CROSS_ASSET_REPLAY_KEYS) + len(CRYPTO_CELLS) == 57
    assert cross_selections == 290
    assert crypto_selections == 672
    assert cross_selections + crypto_selections == 962
    assert len(plan.executions) == 870
    assert len(plan.crypto_executions) == 2016
    assert len(plan.canonical_units()) == 2886
    assert plan.is_structurally_full


def test_no_xau_m30_or_h1_unit_is_ever_planned() -> None:
    plan = _full_plan()
    planned = {
        (unit.instrument, unit.timeframe) for unit in plan.canonical_units()
    }
    for cell in _DOWNGRADED:
        assert cell not in planned
    # And the three that remain are genuinely still planned.
    for timeframe in ("M1", "M5", "M15"):
        assert ("XAUUSD", timeframe) in planned


def test_the_summary_names_the_downgrade_rather_than_hiding_it() -> None:
    summary = _full_plan().summary()
    assert summary["sealed_cross_asset_cells"] == 31
    assert summary["replay_eligible_cross_asset_cells"] == 29
    assert summary["cross_asset_cells"] == 29
    assert summary["sealed_but_replay_ineligible"] == {
        "XAUUSD/H1": REPLAY_SESSION_CONTINUITY_UNVERIFIED,
        "XAUUSD/M30": REPLAY_SESSION_CONTINUITY_UNVERIFIED,
    }


def test_a_plan_that_declares_a_downgraded_cell_is_not_structurally_full() -> None:
    plan = _full_plan()
    extra = CrossAssetSeriesKey("XAUUSD", "H1")
    widened = FullReplayPreflight(
        identity=plan.identity,
        executions=plan.executions
        + tuple(
            (extra, selection, year)
            for selection in accepted_selections(extra)
            for year in REPLAY_YEARS
        ),
        years=plan.years,
        crypto_dataset_hash=plan.crypto_dataset_hash,
        crypto_executions=plan.crypto_executions,
    )
    assert "CROSS_ASSET_CELLS_INCOMPLETE" in widened.structural_shortfalls()


def test_there_is_one_replay_eligibility_authority() -> None:
    """Planning asks the registry; B5 never slices the universe by hand."""
    import inspect

    import app.historical_evaluation.full_replay as module

    # The replay keys really are the registry's answer, not a second list.
    assert CROSS_ASSET_REPLAY_KEYS == tuple(
        key
        for key in CROSS_ASSET_SERIES_KEYS
        if key.timeframe in REPLAY_ELIGIBLE_CROSS_ASSET_CELLS[key.instrument]
    )
    # And B5 does not filter the sealed tuple anywhere of its own accord.
    source = inspect.getsource(module)
    for pattern in (
        "CROSS_ASSET_SERIES_KEYS\n        if",
        "for key in CROSS_ASSET_SERIES_KEYS\n        if",
        '"XAUUSD"',
        "'XAUUSD'",
    ):
        assert pattern not in source, f"B5 is slicing the universe: {pattern}"
    # The planner guards the invariant it relies on.
    assert "not replay-eligible" in source


# -- replayability over the declared universe only -------------------------


def test_the_capability_gate_defaults_to_the_replay_universe() -> None:
    import inspect

    signature = inspect.signature(cross_asset_replay_capability)
    assert signature.parameters["cells"].default == CROSS_ASSET_REPLAY_KEYS
    assert len(signature.parameters["cells"].default) == 29


def test_a_downgraded_cell_produces_no_blocker(tmp_path: Path) -> None:
    """It is absent from the declared plan, so it cannot block it."""
    plan = _full_plan()
    assert all("XAUUSD/M30" not in label for label in plan.not_replayable())
    assert all("XAUUSD/H1" not in label for label in plan.not_replayable())


# -- lower evidence: sealed sources are wider than replay bases ------------


def test_a_replay_ineligible_sealed_series_may_still_be_lower_evidence() -> None:
    """The distinction the rebaseline must not blur.

    A sealed series that cannot be a *base* cell is still real sealed OHLC.
    `sealed_lower_timeframes` offers it wherever the accepted outcome policy
    asks for it, and the resolver remains the authority on exact coverage.
    """
    sealed = {timeframe for _, timeframe in
              ((k.instrument, k.timeframe) for k in CROSS_ASSET_SERIES_KEYS
               if k.instrument == "XAUUSD")}
    assert sealed == {"M1", "M5", "M15", "M30", "H1"}
    # A hypothetical XAUUSD H4 base would be offered the sealed M30 and H1.
    assert sealed_lower_timeframes("H4", sealed) == ("M1", "M5", "M15", "M30", "H1")
    # And the audit's source map is the sealed universe, not the base one.
    audit = audit_lower_evidence(
        {
            "CROSS_ASSET": FamilySource(
                lambda i, t: iter(()),
                tuple((k.instrument, k.timeframe) for k in CROSS_ASSET_REPLAY_KEYS),
                tuple((k.instrument, k.timeframe) for k in CROSS_ASSET_SERIES_KEYS),
            )
        }
    )
    assert len(audit.cells) == 29  # base rows: the replay universe
    assert audit.passes
    # FX D1 keeps every sealed finer candidate; the XAU downgrade is local.
    assert audit.availability_for("CROSS_ASSET", "EURUSD", "D1").sealed == (
        "M1",
        "M5",
        "M15",
        "M30",
        "H1",
    )
    assert audit.availability_for("CROSS_ASSET", "XAUUSD", "M15").sealed == ("M1", "M5")


def test_no_unsealed_timeframe_is_ever_promoted() -> None:
    sealed_by_instrument: dict[str, set[str]] = {}
    for key in CROSS_ASSET_SERIES_KEYS:
        sealed_by_instrument.setdefault(key.instrument, set()).add(key.timeframe)
    audit = audit_lower_evidence(
        {
            "CROSS_ASSET": FamilySource(
                lambda i, t: iter(()),
                tuple((k.instrument, k.timeframe) for k in CROSS_ASSET_REPLAY_KEYS),
                tuple((k.instrument, k.timeframe) for k in CROSS_ASSET_SERIES_KEYS),
            )
        }
    )
    for cell, availability in audit.cells.items():
        instrument = cell.split("/")[1]
        for lower in availability.sealed:
            assert lower in sealed_by_instrument[instrument]


# -- B4 v0.3 is preserved --------------------------------------------------


def test_the_b4_v03_fx_d1_correction_is_intact(tmp_path: Path) -> None:
    from app.historical_evaluation.replay import (
        is_replay_expected_key,
        is_segment_boundary,
        replay_continuity,
    )

    assert REPLAY_CONTRACT_VERSION == "a10b4-multi-market-replay-core-v0.3"
    key = CrossAssetSeriesKey("EURUSD", "D1")
    friday, saturday, monday = date(2022, 1, 7), date(2022, 1, 8), date(2022, 1, 10)
    assert is_replay_expected_key(key, saturday) is False
    bars = [bar(key, day, close="100") for day in (friday, monday)]
    assert replay_continuity(key, friday, bars[1]) == 2
    assert is_segment_boundary(key, friday, bars[1]) is False
    # An observed Saturday is still retained as the next reference.
    observed = [bar(key, day, close="100") for day in (friday, saturday)]
    assert replay_continuity(key, friday, observed[1]) == 0
    # And an absent weekday is still a genuine gap.
    gapped = [bar(key, day, close="100") for day in (monday, date(2022, 1, 12))]
    assert replay_continuity(key, monday, gapped[1]) is None


def test_fx_d1_remains_replayable_under_the_rebaselined_universe(
    tmp_path: Path,
) -> None:
    key = CrossAssetSeriesKey("AUDUSD", "D1")
    assert key in CROSS_ASSET_REPLAY_KEYS
    days: list[date] = []
    current = date(2022, 1, 3)
    while len(days) < REPLAY_WINDOW_BARS + 5:
        if current.weekday() < 5:
            days.append(current)
        current += timedelta(days=1)
    persist(tmp_path, key, [bar(key, day, close=str(1800 + i)) for i, day in enumerate(days)])
    capability = cross_asset_replay_capability(
        tmp_path, years=(2022,), cells=(key,)
    )["AUDUSD/D1"][2022]
    assert capability.replay_gaps == 0
    assert capability.candidate_capable


# -- each key is judged on its own contract --------------------------------


def _one_instrument_drifted(instrument: str):
    """A universe where exactly one instrument's contract names another hash.

    The point of the fixture: ``instrument`` is deliberately **not** the last
    sealed key, so a check that reuses a ``contract`` left over from an
    earlier loop would judge the wrong instrument and pass.
    """
    from dataclasses import replace

    from app.historical_evaluation.multimarket import HISTORICAL_UNIVERSE

    drifted = replace(
        HISTORICAL_UNIVERSE[instrument],
        historical_dataset_hash="f" * 64,
    )
    return {**HISTORICAL_UNIVERSE, instrument: drifted}


def test_the_last_sealed_key_is_not_the_drift_fixture_instrument() -> None:
    """Guards the guard: the fixture only bites if these really differ."""
    assert CROSS_ASSET_SERIES_KEYS[-1].instrument == "XAUUSD"
    assert "AUDUSD" != CROSS_ASSET_SERIES_KEYS[-1].instrument


@pytest.mark.parametrize("instrument", ["AUDUSD", "EURUSD", "SPX", "XAUUSD"])
def test_a_single_drifted_contract_hash_is_detected(
    monkeypatch, tmp_path: Path, instrument: str
) -> None:
    """Thirty contracts agreeing must not excuse the thirty-first.

    Fails if the dataset-hash gate reads a ``contract`` bound by another
    iteration -- that version only ever checks one instrument, so a drift in
    any other is invisible to it.
    """
    import app.historical_evaluation.full_replay as module

    universe = _one_instrument_drifted(instrument)
    monkeypatch.setattr(
        module, "historical_contract_for", lambda name: universe[name.strip().upper()]
    )
    monkeypatch.setattr(
        module, "sealed_dataset_identity", lambda root: _sealed_identity_stub()
    )
    with pytest.raises(
        module.FullReplayError, match=f"{instrument} eligibility is bound"
    ):
        preflight_full_replay(tmp_path, gap_diagnostics=False)


def _sealed_identity_stub():
    """A dataset identity carrying the real composite hash and series map.

    Fixture-versioned, so it makes no production claim and needs no root --
    this test is about the contract gate, not about verification.
    """
    from app.historical_evaluation.replay import ReplayDatasetIdentity

    return ReplayDatasetIdentity(
        dataset_version="historical-replay-fixture/contract-binding",
        composite_hash=SEALED_COMPOSITE_DATASET_HASH,
        session_policy_version=SESSION_POLICY_VERSION,
        series_hashes={
            f"{key.instrument}/{key.timeframe}": "0" * 64
            for key in CROSS_ASSET_SERIES_KEYS
        },
    )


def test_a_replay_key_outside_its_own_replay_timeframes_is_rejected(
    monkeypatch, tmp_path: Path
) -> None:
    """The replay loop also asks each key's own contract."""
    import app.historical_evaluation.full_replay as module

    monkeypatch.setattr(
        module, "sealed_dataset_identity", lambda root: _sealed_identity_stub()
    )
    monkeypatch.setattr(
        module,
        "CROSS_ASSET_REPLAY_KEYS",
        (*CROSS_ASSET_REPLAY_KEYS, CrossAssetSeriesKey("XAUUSD", "H1")),
    )
    with pytest.raises(module.FullReplayError, match="XAUUSD/H1"):
        preflight_full_replay(tmp_path, gap_diagnostics=False)


def test_the_corrected_gates_still_accept_the_real_universe(
    monkeypatch, tmp_path: Path
) -> None:
    """Both loops pass over the genuine registry, and the plan is the 29-cell one."""
    import app.historical_evaluation.full_replay as module

    monkeypatch.setattr(
        module, "sealed_dataset_identity", lambda root: _sealed_identity_stub()
    )
    plan = preflight_full_replay(tmp_path, gap_diagnostics=False)
    assert len(CROSS_ASSET_SERIES_KEYS) == 31
    assert len(CROSS_ASSET_REPLAY_KEYS) == 29
    assert len(plan.cells()) == 29
    assert {(key.instrument, key.timeframe) for key in plan.cells()} & set(
        _DOWNGRADED
    ) == set()
    for instrument, timeframe in _DOWNGRADED:
        assert timeframe in SEALED_CROSS_ASSET_CELLS[instrument]
        assert (
            historical_replay_disposition(instrument, timeframe)
            == REPLAY_SESSION_CONTINUITY_UNVERIFIED
        )
    assert len(plan.executions) == 870
    assert sum(len(v) for v in plan.selections().values()) == 290
    # 29 cells x 3 years is the production replay cell-year set.
    assert len(plan.cells()) * len(REPLAY_YEARS) == 87
