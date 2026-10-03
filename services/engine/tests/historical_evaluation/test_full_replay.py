"""A10B5 full replay + aggregation: Stage C, counts, determinism, resume.

Every test runs against a tiny fixture in ``tmp_path`` under a fixture
dataset identity. No provider, network or LLM call is made, and no metric
outside the frozen A10 set is computed.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from app.historical_evaluation.aggregation import (
    AGGREGATION_CONTRACT_VERSION,
    BREAKDOWN_DIMENSIONS,
    CROSS_ASSET_TARGET_POLICY,
    CRYPTO_TARGET_LEVELS,
    CRYPTO_TARGET_POLICY,
    DECISION_FIELDS,
    DIRECTIONAL_BREAKDOWN_DIMENSIONS,
    MULTI_MARKET_EVALUATION_VERSION,
    PRIMARY_TARGET_LEVEL,
    TARGET_FIELDS,
    AggregationError,
    DecisionClass,
    Observation,
    ShardAggregate,
    classify,
    fold,
    is_outcome_eligible,
    metrics_for,
    new_counts,
    opportunity_id,
    outcome_bar,
    reconcile,
    report_metrics_payload,
    require_reconciled,
    stage_c,
    target_key,
    target_metrics_for,
    target_payload,
)
from app.historical_evaluation.cross_asset_dataset import (
    CROSS_ASSET_SERIES_KEYS,
    CrossAssetSeriesKey,
)
from app.historical_evaluation.domain import (
    HISTORICAL_EVALUATION_VERSION,
    TargetState,
)
from app.historical_evaluation.full_replay import (
    LOWER_EVIDENCE_BLOCKER,
    REHEARSAL_STATUS,
    REPLAY_YEARS,
    FullReplayError,
    FullReplayPreflight,
    accepted_selections,
    aggregate_unit_path,
    observation_shard_directory,
    preflight_full_replay,
    replay_shard_unit,
    run_full_replay,
    selection_namespace,
    selection_root,
    unresolvable_entry_references,
    verify_full_replay_report,
)
from app.historical_evaluation.lower_evidence import (
    LOWER_EVIDENCE_CURSOR_VERSION,
)
from app.historical_evaluation.observations import (
    iter_sealed_observations,
    observation_data_path,
    observation_header_path,
    read_sealed_shard,
)
from app.historical_evaluation.replay import (
    REFERENCE_AVAILABLE,
    REFERENCE_ENTRY_UNAVAILABLE,
    REPLAY_WINDOW_BARS,
    ReplayDecision,
    ReplaySelection,
    ReplayShard,
    default_selection,
    fixture_dataset_identity,
    replay_year_shard,
    shard_checkpoint_path,
)
from app.multi_strategy.domain import StrategyFamily
from app.trading_modes.domain import TradingStyle

from .replay_helpers import (
    EURUSD_D1,
    EURUSD_H1,
    SPX_D1,
    bar,
    fx_daily,
    index_daily,
    persist,
    segmented_daily,
)

_IDENTITY = fixture_dataset_identity("a10b5-core")
_SELECTION = default_selection(EURUSD_D1)
#: A second accepted selection over the same cell, for the collision proofs.
_OTHER_SELECTION = ReplaySelection(
    style=TradingStyle.POSITION, requested_strategy=StrategyFamily.TREND_FOLLOWING
)
_YEAR = 2022

#: Long enough that the warm-up window closes and several decisions follow,
#: and (starting in October) short enough that the series ends inside 2022 --
#: which is the only situation that produces the accepted
#: `REFERENCE_ENTRY_UNAVAILABLE` bucket.
_TERMINAL_START = date(2022, 10, 1)
_CONTINUING_START = date(2022, 11, 1)
_COUNT = REPLAY_WINDOW_BARS + 10


def _root(tmp_path: Path, *, start: date = _TERMINAL_START, count: int = _COUNT) -> Path:
    root = tmp_path / "dataset"
    persist(root, EURUSD_D1, fx_daily(count, start=start))
    return root


def _plan(
    key: CrossAssetSeriesKey = EURUSD_D1,
    year: int = _YEAR,
    *,
    selection: ReplaySelection | None = None,
) -> FullReplayPreflight:
    chosen = selection or default_selection(key)
    return FullReplayPreflight(
        identity=_IDENTITY, executions=((key, chosen, year),), years=(year,)
    )


def _shard_of(run) -> ReplayShard:
    from app.historical_evaluation.replay import ReplayShard

    return ReplayShard(
        composite_hash=run.units[0].unit.dataset_identity,
        instrument=run.units[0].unit.instrument,
        timeframe=run.units[0].unit.timeframe,
        year=run.units[0].unit.year,
    )


def _promote(report: Path, **overrides) -> None:
    """Rewrite a sealed rehearsal into a structurally COMPLETE report.

    The runner cannot seal COMPLETE while the production lower-evidence
    cursor is missing -- that is the point of the safety gate -- so the
    verifier's COMPLETE path is exercised against a hand-promoted report.
    This tests the verifier, never the runner.
    """
    stored = json.loads(report.read_text())
    core = dict(stored["core"])
    core["structurally_full_universe"] = True
    core["production_evaluation_window"] = True
    core["production_run_ready"] = True
    core["blockers"] = []
    # Lower evidence is part of what COMPLETE means, so a hand-promoted
    # report must claim it too -- on the units as well as in the core.
    core["lower_evidence"] = {
        **core.get("lower_evidence", {}),
        "lower_evidence_cursor_version": LOWER_EVIDENCE_CURSOR_VERSION,
        "audited": True,
        "unopenable": [],
    }
    core["source_units"] = [
        {
            **unit,
            "source": {
                **unit["source"],
                "lower_evidence": {
                    **unit["source"].get("lower_evidence", {}),
                    "lower_evidence_cursor_version": LOWER_EVIDENCE_CURSOR_VERSION,
                },
            },
        }
        for unit in core["source_units"]
    ]
    core.update(overrides)
    stored["core"] = core
    stored["status"] = "COMPLETE"
    stored["report_hash"] = hashlib.sha256(
        json.dumps(core, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()
    report.write_text(json.dumps(stored))


def _run(tmp_path: Path, root: Path, *, plan: FullReplayPreflight | None = None, **kwargs):
    return run_full_replay(
        root,
        checkpoint_root=tmp_path / "checkpoints",
        report_path=tmp_path / "report.json",
        observation_root=tmp_path / "observations",
        preflight=plan or _plan(),
        **kwargs,
    )


# -- Stage C outcome semantics ---------------------------------------------
#
# Driven through `stage_c` with an explicit geometry, because asserting
# "SELL at this price" against a synthetic feature series would be asserting
# what Stage A decided rather than what Stage C resolved.


#: The cross-asset target population's key in the aggregate's target tier.
_PRIMARY = target_key(CROSS_ASSET_TARGET_POLICY, PRIMARY_TARGET_LEVEL)


def _observation(
    *,
    decision_class: DecisionClass,
    direction: str = "BUY",
    target_state: TargetState | None = None,
    instrument: str = "EURUSD",
    key: str = "2022-10-01",
    target_policy: str = CROSS_ASSET_TARGET_POLICY,
    target_states: dict[str, str] | None = None,
) -> Observation:
    eligible = decision_class is DecisionClass.OUTCOME_ELIGIBLE
    states = target_states
    if states is None:
        states = (
            {} if target_state is None else {PRIMARY_TARGET_LEVEL: target_state.value}
        )
    return Observation(
        observation_id=f"{instrument}-{key}-{decision_class.value}",
        asset_class="FOREX",
        instrument=instrument,
        timeframe="D1",
        trading_style="SWING",
        requested_strategy="AUTO",
        selected_strategy="TREND_FOLLOWING",
        year=2022,
        analysis_candle_key=key,
        analysis_reference_time=f"{key}T00:00:00.000000Z",
        decision_class=decision_class,
        direction=direction,
        outcome_ineligible_reason=None if eligible else decision_class.value,
        target_states=states,
        target_policy=target_policy,
    )


def _decision(
    *, side: str = "BUY", entry: str = "100", stop: str = "95", target: str = "110"
) -> ReplayDecision:
    return ReplayDecision(
        decision_key="2022-10-01",
        decision_at="2022-10-02T00:00:00.000000Z",
        direction=side,
        signal_strength=50,
        strategy_used="TREND_FOLLOWING",
        market_state="TRENDING",
        reference_status=REFERENCE_AVAILABLE,
        entry_reference_key="2022-10-02",
        entry_reference_open=entry,
        sessions_skipped=0,
        entry=entry,
        stop_loss=stop,
        take_profit=target,
        resolved_direction=side,
        resolved_signal_strength=50,
    )


def _daily_series(
    rows: list[tuple[str, str, str, str]], *, start: date = date(2022, 10, 2)
) -> list:
    return [
        outcome_bar(
            EURUSD_D1,
            bar(
                EURUSD_D1,
                start + timedelta(days=index),
                open_=row[0],
                high=row[1],
                low=row[2],
                close=row[3],
            ),
        )
        for index, row in enumerate(rows)
    ]


def _expiry(days: int, *, start: date = date(2022, 10, 2)) -> datetime:
    return datetime(start.year, start.month, start.day, tzinfo=UTC) + timedelta(days=days)


def test_stage_c_resolves_target_first() -> None:
    series = _daily_series([("100", "104", "99", "103"), ("103", "112", "102", "111")])
    outcome = stage_c(
        EURUSD_D1, _decision(), series=series, expires_at=_expiry(2)
    )
    assert outcome.state is TargetState.TP_HIT
    assert outcome.exit_reference == Decimal("110")


def test_stage_c_resolves_stop_first() -> None:
    series = _daily_series([("100", "104", "99", "103"), ("103", "104", "94", "96")])
    outcome = stage_c(EURUSD_D1, _decision(), series=series, expires_at=_expiry(2))
    assert outcome.state is TargetState.SL_HIT


def test_stage_c_reports_ambiguity_rather_than_coercing_a_loss() -> None:
    # One bar spans both barriers and nothing establishes the order.
    series = _daily_series([("100", "111", "94", "100")])
    outcome = stage_c(EURUSD_D1, _decision(), series=series, expires_at=_expiry(1))
    assert outcome.state is TargetState.AMBIGUOUS
    assert outcome.exit_reference is None


def test_stage_c_expires_when_the_horizon_is_fully_observed() -> None:
    series = _daily_series([("100", "104", "99", "103"), ("103", "105", "101", "104")])
    outcome = stage_c(EURUSD_D1, _decision(), series=series, expires_at=_expiry(2))
    assert outcome.state is TargetState.EXPIRED


def test_stage_c_reports_insufficient_data_for_a_truncated_horizon() -> None:
    series = _daily_series([("100", "104", "99", "103")])
    outcome = stage_c(EURUSD_D1, _decision(), series=series, expires_at=_expiry(5))
    assert outcome.state is TargetState.INSUFFICIENT_DATA


def test_stage_c_uses_genuine_finer_timeframe_evidence() -> None:
    """The accepted resolver's own channel, wired through and exercised.

    The ambiguous D1 candle is fully reconstructed by 24 genuine H1 bars,
    and the H1 ordering shows the target first.
    """
    base = _daily_series([("100", "111", "94", "100")])
    hourly = []
    for index in range(24):
        if index == 3:
            row = ("100", "111", "100", "105")  # target touched first
        elif index == 10:
            row = ("105", "105", "94", "100")  # stop touched later
        else:
            row = ("100", "100", "100", "100")
        hourly.append(
            outcome_bar(
                EURUSD_H1,
                bar(
                    EURUSD_H1,
                    datetime(2022, 10, 2, tzinfo=UTC) + timedelta(hours=index),
                    open_=row[0],
                    high=row[1],
                    low=row[2],
                    close=row[3],
                ),
            )
        )
    outcome = stage_c(
        EURUSD_D1,
        _decision(),
        series=base,
        expires_at=_expiry(1),
        lower_series={"H1": hourly},
    )
    assert outcome.state is TargetState.TP_HIT
    assert outcome.evidence_timeframe == "H1"


def test_stage_c_refuses_a_decision_without_geometry() -> None:
    decision = _decision()
    bare = ReplayDecision(**{**decision.__dict__, "stop_loss": None})
    with pytest.raises(AggregationError):
        stage_c(EURUSD_D1, bare, series=_daily_series([("100", "101", "99", "100")]),
                expires_at=_expiry(1))


def test_cross_assets_carry_exactly_one_genuine_target(tmp_path: Path) -> None:
    """No TP2/TP3 is fabricated anywhere in the contract or the report."""
    assert [PRIMARY_TARGET_LEVEL] == ["PRIMARY"]
    assert not any(
        name in ReplayDecision.__dataclass_fields__
        for name in ("take_profit_2", "take_profit_3", "tp2", "tp3")
    )
    run = _run(tmp_path, _root(tmp_path))
    policies = run.core["target_policies"]
    assert policies["CROSS_ASSET"] == {
        "target_policy": CROSS_ASSET_TARGET_POLICY,
        "target_levels": [PRIMARY_TARGET_LEVEL],
    }
    assert policies["CRYPTO"]["target_levels"] == list(CRYPTO_TARGET_LEVELS)
    # No singular global target policy survives in a multi-market report.
    assert "target_policy" not in run.core
    assert "target_levels" not in run.core


# -- causality -------------------------------------------------------------


def test_b5_does_not_alter_stage_a_or_stage_b(tmp_path: Path) -> None:
    """The sealed A10B4 shard identity is byte-identical with and without B5."""
    root = _root(tmp_path)
    accepted = replay_year_shard(
        root, EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=_YEAR
    )
    result, _, _ = replay_shard_unit(
        root, EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=_YEAR
    )
    assert result.content_identity() == accepted.content_identity()
    assert result.checkpoint_digest() == accepted.checkpoint_digest()


def test_future_bars_move_stage_c_but_never_stage_a_or_stage_b(tmp_path: Path) -> None:
    """Changing bars that are only ever future evidence.

    The shard is 2022; the 2023 tail exists solely so 2022's last decisions
    have a horizon. The *first* 2023 bar is still Stage B's genuine
    `NEXT_BAR_OPEN` reference, so it is left alone -- everything after it is
    nothing but future evidence, and rewriting it must move Stage C only.
    """
    bars = fx_daily(REPLAY_WINDOW_BARS + 12, start=_CONTINUING_START)
    assert bars[-1].key.year == 2023
    first_2023 = next(index for index, item in enumerate(bars) if item.key.year == 2023)

    def build(label: str, tail_close: str) -> tuple:
        root = tmp_path / label
        rewritten = [
            item
            if index <= first_2023
            else bar(EURUSD_D1, item.key, close=tail_close, open_=tail_close)
            for index, item in enumerate(bars)
        ]
        persist(root, EURUSD_D1, rewritten)
        return replay_shard_unit(
            root, EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=_YEAR
        )

    calm, calm_aggregate, _ = build("calm", "130")
    spike, spike_aggregate, _ = build("spike", "400")

    # Every Stage-A/Stage-B result is identical. The series hashes differ,
    # because the bytes genuinely differ -- that is dataset identity, not a
    # stage result, and it is exactly why the run identity changes too.
    assert calm.decisions_hash == spike.decisions_hash
    assert calm.decision_count == spike.decision_count
    assert calm.first_decision_key == spike.first_decision_key
    assert calm.last_decision_key == spike.last_decision_key
    assert calm.series_hash != spike.series_hash
    # The decision tier is identical: only Stage C moved.
    assert calm_aggregate.totals == spike_aggregate.totals
    assert calm_aggregate.targets != spike_aggregate.targets
    differing = {
        name
        for name in TARGET_FIELDS
        if calm_aggregate.targets[_PRIMARY][name]
        != spike_aggregate.targets[_PRIMARY][name]
    }
    assert differing and differing <= set(TARGET_FIELDS)


# -- aggregation -----------------------------------------------------------


def test_exact_global_counts_and_every_accepted_class(tmp_path: Path) -> None:
    _, aggregate, _ = replay_shard_unit(
        _root(tmp_path), EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=_YEAR
    )
    slots = aggregate.slots
    assert slots["total_evaluation_slots"] == _COUNT
    assert slots["warmup_excluded"] == REPLAY_WINDOW_BARS - 1
    assert slots["warmup_excluded_gap"] == 0
    assert slots["total_candidate_opportunities"] == _COUNT - REPLAY_WINDOW_BARS + 1
    # The series ends inside the shard year, so exactly one candidate has no
    # NEXT_BAR_OPEN and is classified rather than dropped.
    assert aggregate.totals["reference_entry_unavailable"] == 1
    assert aggregate.totals["outcome_eligible"] == slots[
        "total_candidate_opportunities"
    ] - 1
    assert set(aggregate.totals) == set(DECISION_FIELDS)


def test_grouped_counts_reconcile_back_to_global_totals(tmp_path: Path) -> None:
    _, aggregate, _ = replay_shard_unit(
        _root(tmp_path), EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=_YEAR
    )
    for dimension in BREAKDOWN_DIMENSIONS:
        summed = new_counts()
        for counts in aggregate.breakdowns[dimension].values():
            for name, value in counts.items():
                summed[name] += value
        assert summed == aggregate.totals, dimension
    assert all(reconcile(aggregate).values())


def test_only_observed_groups_exist(tmp_path: Path) -> None:
    _, aggregate, _ = replay_shard_unit(
        _root(tmp_path), EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=_YEAR
    )
    assert set(aggregate.breakdowns["instrument"]) == {"EURUSD"}
    assert set(aggregate.breakdowns["timeframe"]) == {"D1"}
    assert set(aggregate.breakdowns["year"]) == {str(_YEAR)}
    assert set(aggregate.breakdowns["direction"]) <= {"BUY", "SELL"}


def test_a_zero_denominator_is_null_and_never_a_number() -> None:
    for rates in (
        metrics_for(new_counts()),
        target_metrics_for(new_counts(TARGET_FIELDS)),
    ):
        for name, rate in rates.items():
            assert rate.value is None, name
            assert rate.denominator == 0
    payload = target_metrics_for(new_counts(TARGET_FIELDS))["tp_vs_sl"].payload()
    assert payload["value"] is None
    assert payload["sample_size"] == 0


def test_tp_vs_sl_always_carries_its_sample_size() -> None:
    counts = new_counts(TARGET_FIELDS)
    counts.update(tp_hit=3, sl_hit=1)
    rate = target_metrics_for(counts)["tp_vs_sl"]
    assert rate.value == Decimal("0.75")
    assert rate.sample_size == 4
    assert rate.payload()["sample_size"] == 4


def test_signal_coverage_uses_the_candidate_denominator() -> None:
    counts = new_counts()
    counts.update(total_candidate_opportunities=8, outcome_eligible=2)
    coverage = metrics_for(counts)["signal_coverage"]
    assert coverage.numerator == 2
    assert coverage.denominator == 8
    assert coverage.value == Decimal("0.25")


def test_only_frozen_metrics_are_produced() -> None:
    # Signal Coverage is candidate-based and lives on the candidate tier.
    assert set(metrics_for(new_counts())) == {"signal_coverage"}
    # Every target rate lives per target population, so two policies can
    # never be averaged into one win rate.
    assert set(target_metrics_for(new_counts(TARGET_FIELDS))) == {
        "tp_vs_sl",
        "resolution_rate",
        "expired_rate",
        "ambiguous_rate",
    }


def test_an_ineligible_observation_contributes_no_target_state() -> None:
    with pytest.raises(AggregationError):
        _observation(
            decision_class=DecisionClass.RISK_REJECTED,
            target_state=TargetState.TP_HIT,
        )


def test_strategy_no_trade_is_never_reported_as_risk_rejected() -> None:
    flat = ReplayDecision(
        **{
            **_decision().__dict__,
            "direction": "NO_TRADE",
            "resolved_direction": "NO_TRADE",
            "entry": None,
            "stop_loss": None,
            "take_profit": None,
        }
    )
    assert not is_outcome_eligible(flat)
    assert classify(flat) is DecisionClass.STRATEGY_NO_TRADE


def test_unusable_geometry_is_risk_rejected_not_reference_unavailable() -> None:
    declined = ReplayDecision(
        **{
            **_decision().__dict__,
            "resolved_direction": "NO_TRADE",
            "entry": None,
            "stop_loss": None,
            "take_profit": None,
        }
    )
    assert classify(declined) is DecisionClass.RISK_REJECTED
    # And a missing reference is a different state, not this one.
    stranded = ReplayDecision(
        **{
            **_decision().__dict__,
            "reference_status": REFERENCE_ENTRY_UNAVAILABLE,
            "entry_reference_key": None,
            "entry_reference_open": None,
            "sessions_skipped": None,
            "entry": None,
            "stop_loss": None,
            "take_profit": None,
            "resolved_direction": None,
            "resolved_signal_strength": None,
        }
    )
    assert classify(stranded) is DecisionClass.REFERENCE_ENTRY_UNAVAILABLE


def test_reconciliation_fails_closed_on_a_doctored_aggregate() -> None:
    aggregate = fold(
        [
            _observation(
                decision_class=DecisionClass.OUTCOME_ELIGIBLE,
                target_state=TargetState.TP_HIT,
            )
        ]
    )
    require_reconciled(aggregate)
    aggregate.targets[_PRIMARY]["tp_hit"] += 1
    with pytest.raises(AggregationError):
        require_reconciled(aggregate)


def test_an_unclassified_observation_cannot_be_silently_dropped(tmp_path: Path) -> None:
    """A candidate that reaches no bucket breaks the tier join, loudly."""
    _, aggregate, _ = replay_shard_unit(
        _root(tmp_path), EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=_YEAR
    )
    aggregate.slots["total_candidate_opportunities"] += 1
    with pytest.raises(AggregationError):
        require_reconciled(aggregate)


# -- determinism -----------------------------------------------------------


def test_a_clean_run_and_a_resumed_run_produce_one_report(tmp_path: Path) -> None:
    root = _root(tmp_path)
    first = _run(tmp_path, root)
    second = _run(tmp_path, root)
    assert first.resumed_shards == 0
    assert second.resumed_shards == 1
    assert first.report_hash == second.report_hash
    assert first.run_identity == second.run_identity
    assert first.aggregate.payload() == second.aggregate.payload()


def test_shard_execution_order_does_not_change_the_aggregate(tmp_path: Path) -> None:
    root = tmp_path / "dataset"
    persist(root, EURUSD_D1, fx_daily(REPLAY_WINDOW_BARS + 40, start=date(2022, 10, 1)))
    units = []
    for year in (2022, 2023):
        _, aggregate, _ = replay_shard_unit(
            root, EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=year
        )
        units.append(aggregate)

    forward, backward = ShardAggregate(), ShardAggregate()
    for aggregate in units:
        forward.merge(aggregate)
    for aggregate in reversed(units):
        backward.merge(aggregate)
    assert forward.payload() == backward.payload()


def test_the_same_source_identities_give_the_same_report_hash(tmp_path: Path) -> None:
    bars = fx_daily(_COUNT, start=_TERMINAL_START)
    hashes = set()
    for label in ("a", "b"):
        root = tmp_path / label
        persist(root, EURUSD_D1, bars)
        run = run_full_replay(
            root,
            checkpoint_root=tmp_path / f"cp-{label}",
            report_path=tmp_path / f"report-{label}.json",
            observation_root=tmp_path / f"obs-{label}",
            preflight=_plan(),
        )
        hashes.add(run.report_hash)
    assert len(hashes) == 1


def test_a_changed_selection_changes_the_run_identity(tmp_path: Path) -> None:
    root = _root(tmp_path)
    base = _run(tmp_path, root)
    other = _plan(selection=_OTHER_SELECTION)
    changed = run_full_replay(
        root,
        checkpoint_root=tmp_path / "cp2",
        report_path=tmp_path / "report2.json",
        observation_root=tmp_path / "obs2",
        preflight=other,
    )
    assert changed.run_identity != base.run_identity


def test_a_changed_source_shard_changes_the_run_identity(tmp_path: Path) -> None:
    base = _run(tmp_path, _root(tmp_path))
    altered_root = tmp_path / "altered"
    bars = fx_daily(_COUNT, start=_TERMINAL_START)
    persist(
        altered_root,
        EURUSD_D1,
        [*bars[:-1], bar(EURUSD_D1, bars[-1].key, close="999", open_="998")],
    )
    altered = run_full_replay(
        altered_root,
        checkpoint_root=tmp_path / "cp3",
        report_path=tmp_path / "report3.json",
        observation_root=tmp_path / "obs3",
        preflight=_plan(),
    )
    assert altered.run_identity != base.run_identity


def test_a_doctored_breakdown_group_fails_reconciliation(tmp_path: Path) -> None:
    """A group total that no longer sums to the global total must raise."""
    _, aggregate, _ = replay_shard_unit(
        _root(tmp_path), EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=_YEAR
    )
    require_reconciled(aggregate)
    # An internally consistent group that the global totals never saw: every
    # per-group equation still holds, so only the sum-to-global check can
    # catch it.
    phantom = new_counts()
    phantom.update(
        total_candidate_opportunities=1,
        analysis_available=1,
        strategy_no_trade=1,
    )
    aggregate.breakdowns["instrument"]["GBPUSD"] = phantom
    with pytest.raises(AggregationError) as raised:
        require_reconciled(aggregate)
    assert "instrument.sums_to_global" in str(raised.value)


def test_the_run_identity_is_the_hash_of_its_own_recorded_inputs(
    tmp_path: Path,
) -> None:
    """Nothing bound into the identity is left out of what the report records.

    Without this, a reviewer could not re-derive the run identity from the
    report, and a silently dropped input would be invisible.
    """
    run = _run(tmp_path, _root(tmp_path))
    recorded = run.core["run_identity_inputs"]
    assert (
        hashlib.sha256(
            json.dumps(recorded, separators=(",", ":"), sort_keys=True).encode()
        ).hexdigest()
        == run.run_identity
    )
    unit = recorded["units"][0]
    assert set(unit) == {
        "asset_family",
        "unit_id",
        "selection",
        "source",
        "unit_digest",
        "observation_digest",
    }
    assert unit["asset_family"] == "CROSS_ASSET"
    assert unit["unit_id"] == run.units[0].unit_id
    assert unit["unit_digest"] == run.units[0].digest()
    assert unit["source"] == dict(run.units[0].source)
    # A cross-asset-only run binds no crypto version block.
    assert "crypto" not in recorded
    assert "cross_asset" in recorded
    assert unit["observation_digest"] == run.units[0].observation_digest


# -- resume and integrity --------------------------------------------------


def _stage_a_spy(monkeypatch) -> list[int]:
    calls: list[int] = []
    import app.historical_evaluation.full_replay as module

    original = module.iter_shard_decisions

    def counted(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(module, "iter_shard_decisions", counted)
    return calls


def test_a_completed_exact_shard_is_skipped_without_replaying(
    tmp_path: Path, monkeypatch
) -> None:
    root = _root(tmp_path)
    _run(tmp_path, root)
    calls = _stage_a_spy(monkeypatch)
    again = _run(tmp_path, root)
    assert again.resumed_shards == 1
    assert calls == []


def test_an_aggregate_unit_without_its_sealed_shard_is_not_trusted(
    tmp_path: Path,
) -> None:
    root = _root(tmp_path)
    first = _run(tmp_path, root)
    shard = _shard_of(first)
    shard_checkpoint_path(selection_root(tmp_path / "checkpoints", _SELECTION), shard).unlink()
    again = _run(tmp_path, root)
    assert again.resumed_shards == 0
    assert again.report_hash == first.report_hash


def test_a_tampered_shard_checkpoint_fails_closed(tmp_path: Path) -> None:
    root = _root(tmp_path)
    first = _run(tmp_path, root)
    path = shard_checkpoint_path(
        selection_root(tmp_path / "checkpoints", _SELECTION), _shard_of(first)
    )
    stored = json.loads(path.read_text())
    stored["content_identity"]["decision_count"] += 1
    path.write_text(json.dumps(stored))
    again = _run(tmp_path, root)
    # The edited checkpoint no longer matches its own digest, so the unit is
    # rejected and the shard is genuinely replayed.
    assert again.resumed_shards == 0
    assert again.report_hash == first.report_hash


def test_a_tampered_aggregate_unit_is_not_accepted(tmp_path: Path) -> None:
    root = _root(tmp_path)
    first = _run(tmp_path, root)
    path = aggregate_unit_path(tmp_path / "checkpoints", _shard_of(first), _SELECTION)
    stored = json.loads(path.read_text())
    stored["content"]["aggregate"]["targets"][_PRIMARY]["tp_hit"] += 5
    path.write_text(json.dumps(stored))
    again = _run(tmp_path, root)
    assert again.resumed_shards == 0
    assert (
        again.aggregate.targets[_PRIMARY]["tp_hit"]
        == first.aggregate.targets[_PRIMARY]["tp_hit"]
    )


def test_an_incomplete_aggregate_unit_is_not_accepted(tmp_path: Path) -> None:
    root = _root(tmp_path)
    first = _run(tmp_path, root)
    path = aggregate_unit_path(tmp_path / "checkpoints", _shard_of(first), _SELECTION)
    stored = json.loads(path.read_text())
    del stored["content"]["source"]
    path.write_text(json.dumps(stored))
    assert _run(tmp_path, root).resumed_shards == 0

    stored = json.loads(path.read_text())
    stored["status"] = "IN_PROGRESS"
    path.write_text(json.dumps(stored))
    assert _run(tmp_path, root).resumed_shards == 0



def test_an_unrecognized_field_disqualifies_an_aggregate_unit(tmp_path: Path) -> None:
    """An extra field means the unit was not written by this contract."""
    root = _root(tmp_path)
    first = _run(tmp_path, root)
    assert _run(tmp_path, root).resumed_shards == 1
    path = aggregate_unit_path(tmp_path / "checkpoints", _shard_of(first), _SELECTION)
    stored = json.loads(path.read_text())
    stored["content"]["note"] = "hand edited"
    # The digest is recomputed, so the unit is internally self-consistent:
    # only the field-set check can reject it.
    stored["unit_digest"] = hashlib.sha256(
        json.dumps(stored["content"], separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()
    path.write_text(json.dumps(stored))
    assert _run(tmp_path, root).resumed_shards == 0


def test_a_phantom_direction_group_fails_reconciliation(tmp_path: Path) -> None:
    """The BUY/SELL table reconciles to the directional sub-population.

    It cannot be compared to the candidate total, so it needs its own check
    -- and that check has to bite.
    """
    _, aggregate, _ = replay_shard_unit(
        _root(tmp_path), EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=_YEAR
    )
    require_reconciled(aggregate)
    phantom = new_counts()
    phantom.update(
        total_candidate_opportunities=1,
        analysis_available=1,
        strategy_directional=1,
        sell=1,
        outcome_eligible=1,
    )
    aggregate.breakdowns["direction"]["SELL"] = phantom
    with pytest.raises(AggregationError) as raised:
        require_reconciled(aggregate)
    assert "direction.sums_to_directional" in str(raised.value)


def test_an_aggregate_unit_from_another_selection_is_not_reused(tmp_path: Path) -> None:
    root = _root(tmp_path)
    _run(tmp_path, root)
    other = _plan(selection=_OTHER_SELECTION)
    assert (
        run_full_replay(
            root,
            checkpoint_root=tmp_path / "checkpoints",
            report_path=tmp_path / "report.json",
            observation_root=tmp_path / "observations",
            preflight=other,
        ).resumed_shards
        == 0
    )


def test_an_interrupted_run_leaves_no_valid_report(tmp_path: Path) -> None:
    report = tmp_path / "report.json"
    assert not report.exists()
    with pytest.raises(FullReplayError):
        verify_full_replay_report(report)


def test_a_tampered_report_is_not_accepted(tmp_path: Path) -> None:
    run = _run(tmp_path, _root(tmp_path))
    _promote(run.report_path)
    verify_full_replay_report(run.report_path)

    stored = json.loads(run.report_path.read_text())
    stored["core"]["counts"]["outcome_eligible"] += 1
    run.report_path.write_text(json.dumps(stored))
    with pytest.raises(FullReplayError):
        verify_full_replay_report(run.report_path)

    _promote(run.report_path)
    stored = json.loads(run.report_path.read_text())
    stored["status"] = "PARTIAL"
    run.report_path.write_text(json.dumps(stored))
    with pytest.raises(FullReplayError):
        verify_full_replay_report(run.report_path)


def test_a_report_that_did_not_reconcile_is_refused(tmp_path: Path) -> None:
    run = _run(tmp_path, _root(tmp_path))
    stored = json.loads(run.report_path.read_text())
    stored["core"]["reconciliation"]["all_hold"] = False
    stored["report_hash"] = hashlib.sha256(
        json.dumps(stored["core"], separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()
    run.report_path.write_text(json.dumps(stored))
    with pytest.raises(FullReplayError):
        verify_full_replay_report(run.report_path)


# -- memory ----------------------------------------------------------------


def test_aggregation_retains_no_decision_or_observation_history(
    tmp_path: Path,
) -> None:
    _, aggregate, _ = replay_shard_unit(
        _root(tmp_path), EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=_YEAR
    )
    # The whole aggregate is name-keyed integers. Anything else here would be
    # a place for a growing history to hide.
    assert all(isinstance(value, int) for value in aggregate.slots.values())
    assert all(isinstance(value, int) for value in aggregate.totals.values())
    for groups in aggregate.breakdowns.values():
        for counts in groups.values():
            assert all(isinstance(value, int) for value in counts.values())


def test_stage_c_only_ever_sees_a_bounded_horizon(tmp_path: Path, monkeypatch) -> None:
    """Evidence per decision is bounded by the horizon, not by series length."""
    import app.historical_evaluation.full_replay as module

    seen: list[int] = []
    original = module.stage_c

    def spy(key, decision, *, series, **kwargs):
        seen.append(len(series))
        return original(key, decision, series=series, **kwargs)

    monkeypatch.setattr(module, "stage_c", spy)
    root = tmp_path / "dataset"
    persist(root, EURUSD_D1, fx_daily(REPLAY_WINDOW_BARS + 120, start=date(2022, 7, 1)))
    replay_shard_unit(
        root, EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=_YEAR
    )
    # SWING holds for five days, so a D1 horizon spans five bars plus the one
    # that proves coverage.
    assert seen and max(seen) <= 6


# -- boundaries ------------------------------------------------------------


_B5_MODULES = (
    Path(__file__).resolve().parents[2] / "app/historical_evaluation/aggregation.py",
    Path(__file__).resolve().parents[2] / "app/historical_evaluation/full_replay.py",
)


def test_b5_makes_no_provider_network_or_llm_call() -> None:
    forbidden = (
        "httpx",
        "requests",
        "websockets",
        "urllib",
        "socket",
        "google.genai",
        "genai",
        "app.market_data.provider",
        "app.cross_asset.providers",
        "app.cross_asset.ctrader",
        "app.cross_asset.quotes",
        "app.explanations",
    )
    for path in _B5_MODULES:
        source = path.read_text()
        for name in forbidden:
            assert f"import {name}" not in source, f"{path.name} imports {name}"
            assert f"from {name}" not in source, f"{path.name} imports from {name}"


def test_b5_references_no_protected_research_or_holdout_path() -> None:
    for path in _B5_MODULES:
        source = path.read_text()
        for name in ("research", "holdout", "2026", "model_card", "r2c", "phase_12"):
            assert name not in source.lower(), f"{path.name} mentions {name}"


def test_unsupported_historical_cells_stay_excluded() -> None:
    for instrument, timeframe in (
        ("XAGUSD", "M15"),
        ("US100", "M15"),
        ("NDX", "D1"),
        ("EURUSD", "H4"),
        ("XAUUSD", "D1"),
    ):
        with pytest.raises(ValueError):
            CrossAssetSeriesKey(instrument, timeframe)


def test_the_plan_covers_exactly_the_sealed_universe_and_window() -> None:
    assert REPLAY_YEARS == (2022, 2023, 2024)
    assert len(CROSS_ASSET_SERIES_KEYS) == 31
    plan = FullReplayPreflight(
        identity=_IDENTITY,
        executions=tuple(
            (key, selection, year)
            for key in CROSS_ASSET_SERIES_KEYS
            for selection in accepted_selections(key)
            for year in REPLAY_YEARS
        ),
        years=REPLAY_YEARS,
    )
    assert len(plan.cells()) == 31
    # 31 cells x 10 accepted selections x 3 years.
    assert len(plan.executions) == 31 * 10 * 3


def test_an_unresolvable_entry_reference_is_found_before_the_replay_starts(
    tmp_path: Path,
) -> None:
    """A gap the session policy expects blocks the run at preflight, not hours in.

    A10B4 fails closed on such a bar by accepted design. Discovering that
    mid-replay would waste the run; worse, narrowing the universe to dodge it
    would be A10B5 changing historical eligibility, which it does not own.
    """
    root = tmp_path / "dataset"
    bars = fx_daily(REPLAY_WINDOW_BARS + 10, start=_TERMINAL_START)
    # FX D1 expects every calendar date, so dropping one is an expected
    # absence rather than a closure.
    persist(root, EURUSD_D1, [*bars[:30], *bars[31:]])
    blocked = unresolvable_entry_references(root, years=(2022,), cells=(EURUSD_D1,))
    assert blocked == {"EURUSD/D1": {2022: 1}}

    gapless = tmp_path / "gapless"
    persist(gapless, EURUSD_D1, bars)
    assert unresolvable_entry_references(gapless, years=(2022,), cells=(EURUSD_D1,)) == {}


def test_preflight_fails_closed_without_a_verified_dataset(tmp_path: Path) -> None:
    from app.historical_evaluation.errors import PersistedDatasetError

    with pytest.raises((FullReplayError, PersistedDatasetError)):
        preflight_full_replay(tmp_path / "absent")


def test_the_report_states_its_limitations_and_claims_nothing_more(
    tmp_path: Path,
) -> None:
    core = _run(tmp_path, _root(tmp_path)).core
    assert core["evidence_class"] == "HISTORICAL_SIMULATED"
    assert core["aggregation_contract_version"] == AGGREGATION_CONTRACT_VERSION
    assert core["entry_policy"] == "NEXT_BAR_OPEN"
    assert len(core["limitations"]) >= 5
    assert "HISTORICAL_NEWS_UNSUPPORTED" in core["news_historical_support_disposition"]
    # The limitations prose names the metrics A10 refuses to produce, so the
    # check is on what the report actually reports.
    reported = json.dumps(
        {"metrics": core["metrics"], "breakdowns": core["breakdowns"]}
    ).lower()
    for forbidden in ("sharpe", "pnl", "profit_factor", "expectancy", "accuracy"):
        assert forbidden not in reported


def test_the_report_references_shards_by_hash_rather_than_by_decision(
    tmp_path: Path,
) -> None:
    core = _run(tmp_path, _root(tmp_path)).core
    shards = core["source_units"]
    assert len(shards) == 1
    assert set(shards[0]) == {
        "asset_family",
        "unit_id",
        "selection",
        "observation_digest",
        "observation_count",
        "unit_digest",
        "source",
    }
    # Family-specific provenance is nested, not flattened into common fields.
    assert {"series_hash", "decisions_hash", "checkpoint_digest"} <= set(
        shards[0]["source"]
    )
    # Per-decision records would blow this up by orders of magnitude; a
    # shard contributes one reference, not its decisions.
    assert len(json.dumps(core)) < 100_000


def test_breakdowns_declare_what_they_reconcile_to(tmp_path: Path) -> None:
    core = _run(tmp_path, _root(tmp_path)).core
    for dimension, groups in core["breakdowns"].items():
        expected = (
            "strategy_directional"
            if dimension in DIRECTIONAL_BREAKDOWN_DIMENSIONS
            else "total_candidate_opportunities"
        )
        for group in groups.values():
            assert group["reconciles_to"] == expected


# -- segment-aware population accounting -----------------------------------


def _segmented_root(tmp_path: Path, *lengths: int) -> tuple[Path, list]:
    root = tmp_path / "segmented"
    bars, missing = segmented_daily(*lengths)
    persist(root, EURUSD_D1, bars)
    return root, missing


def test_the_first_segment_warm_up_is_not_gap_warm_up(tmp_path: Path) -> None:
    root = _root(tmp_path)
    _, aggregate, _ = replay_shard_unit(
        root, EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=_YEAR
    )
    assert aggregate.slots["warmup_excluded"] == REPLAY_WINDOW_BARS - 1
    assert aggregate.slots["warmup_excluded_gap"] == 0


def test_a_post_gap_rewarm_is_counted_as_warmup_excluded_gap(tmp_path: Path) -> None:
    """The accepted bucket for an opportunity whose window would span a gap."""
    segment = REPLAY_WINDOW_BARS + 5
    root, _ = _segmented_root(tmp_path, REPLAY_WINDOW_BARS, segment)
    _, aggregate, _ = replay_shard_unit(
        root, EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=_YEAR
    )
    slots = aggregate.slots
    assert slots["warmup_excluded"] == REPLAY_WINDOW_BARS - 1
    assert slots["warmup_excluded_gap"] == REPLAY_WINDOW_BARS - 1
    assert slots["total_candidate_opportunities"] == 1 + (
        segment - REPLAY_WINDOW_BARS + 1
    )
    assert slots["total_evaluation_slots"] == REPLAY_WINDOW_BARS + segment


def test_two_gaps_reconcile(tmp_path: Path) -> None:
    segment = REPLAY_WINDOW_BARS + 1
    root, missing = _segmented_root(
        tmp_path, REPLAY_WINDOW_BARS, segment, segment
    )
    assert len(missing) == 2
    _, aggregate, _ = replay_shard_unit(
        root, EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=_YEAR
    )
    slots = aggregate.slots
    assert slots["warmup_excluded"] == REPLAY_WINDOW_BARS - 1
    assert slots["warmup_excluded_gap"] == 2 * (REPLAY_WINDOW_BARS - 1)
    assert slots["total_candidate_opportunities"] == 1 + 2 + 2
    assert all(reconcile(aggregate).values())


def test_equation_one_holds_exactly_for_every_segmentation(tmp_path: Path) -> None:
    for index, lengths in enumerate(
        (
            (REPLAY_WINDOW_BARS + 10,),
            (REPLAY_WINDOW_BARS, REPLAY_WINDOW_BARS + 5),
            (REPLAY_WINDOW_BARS // 2, REPLAY_WINDOW_BARS + 5),
            (REPLAY_WINDOW_BARS, REPLAY_WINDOW_BARS + 1, REPLAY_WINDOW_BARS + 1),
        )
    ):
        root = tmp_path / f"case{index}"
        bars, _ = segmented_daily(*lengths)
        persist(root, EURUSD_D1, bars)
        _, aggregate, _ = replay_shard_unit(
            root, EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=_YEAR
        )
        slots = aggregate.slots
        assert slots["total_evaluation_slots"] == (
            slots["warmup_excluded"]
            + slots["warmup_excluded_gap"]
            + slots["total_candidate_opportunities"]
        ), lengths
        assert all(reconcile(aggregate).values()), lengths


def test_a_market_closure_adds_no_gap_warm_up(tmp_path: Path) -> None:
    """The index calendar's weekends are closures, so one segment only."""
    root = tmp_path / "index"
    bars = index_daily(REPLAY_WINDOW_BARS + 10)
    persist(root, SPX_D1, bars)
    selection = default_selection(SPX_D1)
    _, aggregate, _ = replay_shard_unit(
        root, SPX_D1, identity=_IDENTITY, selection=selection, year=_YEAR
    )
    assert aggregate.slots["warmup_excluded_gap"] == 0
    assert aggregate.slots["warmup_excluded"] == REPLAY_WINDOW_BARS - 1
    assert aggregate.slots["total_candidate_opportunities"] == len(bars) - (
        REPLAY_WINDOW_BARS - 1
    )


def test_a_recorded_gap_no_longer_blocks_the_run(tmp_path: Path) -> None:
    """Gaps are diagnostics now, not a veto on the whole universe."""
    root, _ = _segmented_root(tmp_path, REPLAY_WINDOW_BARS, REPLAY_WINDOW_BARS + 5)
    blocked = unresolvable_entry_references(root, years=(_YEAR,), cells=(EURUSD_D1,))
    assert blocked == {"EURUSD/D1": {_YEAR: 1}}
    run = _run(tmp_path, root)
    assert run.aggregate.totals["reference_entry_unavailable"] >= 1
    assert all(run.reconciliation.values())


# -- Stage C and gaps -------------------------------------------------------


def test_a_barrier_resolved_before_a_gap_stays_resolved() -> None:
    """The accepted scan returns at the first touch, so the gap is irrelevant."""
    series = _daily_series([("100", "112", "99", "111")])
    outcome = stage_c(EURUSD_D1, _decision(), series=series, expires_at=_expiry(5))
    assert outcome.state is TargetState.TP_HIT


def test_an_unresolved_horizon_crossing_a_gap_is_insufficient_data(
    tmp_path: Path,
) -> None:
    """Missing evidence is never read as "no barrier touch"."""
    series = _daily_series([("100", "104", "99", "103"), ("103", "105", "101", "104")])
    outcome = stage_c(EURUSD_D1, _decision(), series=series, expires_at=_expiry(5))
    assert outcome.state is TargetState.INSUFFICIENT_DATA


def test_stage_c_evidence_never_bridges_a_gap(tmp_path: Path, monkeypatch) -> None:
    """Truncation happens in the shard path, not only in a hand-built series."""
    import app.historical_evaluation.full_replay as module

    spans: list[tuple[str, str]] = []
    original = module.stage_c

    def spy(key, decision, *, series, **kwargs):
        spans.append((str(series[0].open_time.date()), str(series[-1].close_time.date())))
        return original(key, decision, series=series, **kwargs)

    monkeypatch.setattr(module, "stage_c", spy)
    root, missing = _segmented_root(
        tmp_path, REPLAY_WINDOW_BARS + 8, REPLAY_WINDOW_BARS + 8
    )
    replay_shard_unit(
        root, EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=_YEAR
    )
    for first, last in spans:
        # No evidence window may start before the gap and end after it.
        assert not (first < missing[0].isoformat() < last)


# -- sealed observation shards ---------------------------------------------


def _shard_dir(tmp_path: Path, selection: ReplaySelection = _SELECTION) -> Path:
    return observation_shard_directory(tmp_path / "observations", selection, EURUSD_D1)


def test_the_observation_shard_is_sealed_deterministically(tmp_path: Path) -> None:
    hashes = set()
    for label in ("a", "b"):
        root = tmp_path / label
        persist(root, EURUSD_D1, fx_daily(_COUNT, start=_TERMINAL_START))
        run = run_full_replay(
            root,
            checkpoint_root=tmp_path / f"cp-{label}",
            report_path=tmp_path / f"report-{label}.json",
            observation_root=tmp_path / f"obs-{label}",
            preflight=_plan(),
        )
        sealed = read_sealed_shard(
            observation_shard_directory(
                tmp_path / f"obs-{label}", _SELECTION, EURUSD_D1
            ),
            _YEAR,
        )
        assert sealed is not None
        assert sealed.observation_count == run.aggregate.totals[
            "total_candidate_opportunities"
        ]
        hashes.add(sealed.content_hash)
    assert len(hashes) == 1


def test_aggregation_from_the_sealed_rows_reproduces_the_report_totals(
    tmp_path: Path,
) -> None:
    """The stream is the source of truth, not a by-product of the aggregate."""
    run = _run(tmp_path, _root(tmp_path))
    sealed = read_sealed_shard(_shard_dir(tmp_path), _YEAR)
    assert sealed is not None
    rebuilt = fold(iter_sealed_observations(sealed))
    assert rebuilt.totals == run.aggregate.totals
    assert rebuilt.breakdowns == run.aggregate.breakdowns


def test_an_arbitrary_utc_sub_window_is_recoverable_from_the_rows(
    tmp_path: Path,
) -> None:
    """No signal, strategy or risk logic is re-run to re-aggregate a window."""
    run = _run(tmp_path, _root(tmp_path))
    sealed = read_sealed_shard(_shard_dir(tmp_path), _YEAR)
    assert sealed is not None
    rows = list(iter_sealed_observations(sealed))
    assert rows
    cut = sorted(row.analysis_reference_time for row in rows)[len(rows) // 2]
    window = fold(row for row in rows if row.analysis_reference_time >= cut)
    assert 0 < window.totals["total_candidate_opportunities"] < len(rows)
    assert all(reconcile(window).values())
    # And the two halves sum back to the whole.
    other = fold(row for row in rows if row.analysis_reference_time < cut)
    assert (
        window.totals["total_candidate_opportunities"]
        + other.totals["total_candidate_opportunities"]
        == run.aggregate.totals["total_candidate_opportunities"]
    )


def test_every_row_carries_the_accepted_observation_fields(tmp_path: Path) -> None:
    _run(tmp_path, _root(tmp_path))
    sealed = read_sealed_shard(_shard_dir(tmp_path), _YEAR)
    assert sealed is not None
    rows = list(iter_sealed_observations(sealed))
    assert rows
    identifiers = {row.observation_id for row in rows}
    assert len(identifiers) == len(rows)
    for row in rows:
        assert row.evidence_class == "HISTORICAL_SIMULATED"
        assert row.analysis_status == "AVAILABLE"
        assert row.target_policy == CROSS_ASSET_TARGET_POLICY
        assert row.selected_strategy != "AUTO"
        assert row.analysis_candle_key and row.analysis_reference_time
        assert row.outcome_eligible == (row.outcome_ineligible_reason is None)
        if row.outcome_eligible:
            assert row.entry_time and row.expires_at
            assert set(row.target_states) == {PRIMARY_TARGET_LEVEL}
        else:
            assert not row.target_states
    # Versions and provenance live once in the sealed header, not per row.
    for name in ("composite_hash", "series_hash", "replay_contract_version",
                 "outcome_policy_version", "target_policy", "selection"):
        assert name in sealed.identity


def test_an_incomplete_observation_shard_is_not_accepted(tmp_path: Path) -> None:
    """The header lands last, so data without a header reads as absent."""
    _run(tmp_path, _root(tmp_path))
    directory = _shard_dir(tmp_path)
    observation_header_path(directory, _YEAR).unlink()
    assert read_sealed_shard(directory, _YEAR) is None


def test_a_tampered_observation_shard_is_not_accepted(tmp_path: Path) -> None:
    _run(tmp_path, _root(tmp_path))
    directory = _shard_dir(tmp_path)
    data = observation_data_path(directory, _YEAR)
    rows = data.read_text().splitlines()
    data.write_text("\n".join(rows[:-1]) + "\n")
    assert read_sealed_shard(directory, _YEAR) is None

    # An edited row keeps the count but breaks the content hash.
    rows[0] = rows[0].replace('"BUY"', '"SELL"')
    data.write_text("\n".join(rows) + "\n")
    assert read_sealed_shard(directory, _YEAR) is None


def test_a_unit_whose_observation_shard_vanished_is_replayed(tmp_path: Path) -> None:
    root = _root(tmp_path)
    first = _run(tmp_path, root)
    assert _run(tmp_path, root).resumed_shards == 1
    observation_header_path(_shard_dir(tmp_path), _YEAR).unlink()
    again = _run(tmp_path, root)
    assert again.resumed_shards == 0
    assert again.report_hash == first.report_hash


# -- selection universe and checkpoint isolation ---------------------------


def test_the_accepted_selection_universe_is_enumerated_not_hardcoded() -> None:
    for key in CROSS_ASSET_SERIES_KEYS:
        selections = accepted_selections(key)
        assert selections
        # Every one is accepted by the existing authority, and nothing is
        # widened: an incompatible combination is simply absent.
        for selection in selections:
            selection.validate_for(key)
        assert len({(s.style, s.requested_strategy) for s in selections}) == len(
            selections
        )
        assert all(
            s.requested_strategy is not StrategyFamily.NEWS for s in selections
        ), "NEWS is not an accepted cross-asset OHLC family"
    # Deterministic order, independent of enum declaration or set iteration.
    ordered = accepted_selections(EURUSD_D1)
    assert list(ordered) == sorted(
        ordered, key=lambda s: (s.style.value, s.requested_strategy.value)
    )


def test_two_selections_over_one_shard_do_not_collide(tmp_path: Path) -> None:
    """The frozen A10B4 shard key carries no selection, so storage must."""
    root = _root(tmp_path)
    checkpoints = tmp_path / "checkpoints"
    observations = tmp_path / "observations"
    runs = {}
    for name, selection in (("a", _SELECTION), ("b", _OTHER_SELECTION)):
        runs[name] = run_full_replay(
            root,
            checkpoint_root=checkpoints,
            report_path=tmp_path / f"report-{name}.json",
            observation_root=observations,
            preflight=_plan(selection=selection),
        )
        assert runs[name].resumed_shards == 0

    assert selection_namespace(_SELECTION) != selection_namespace(_OTHER_SELECTION)
    # Both units survived: neither overwrote the other.
    for selection in (_SELECTION, _OTHER_SELECTION):
        assert read_sealed_shard(
            observation_shard_directory(observations, selection, EURUSD_D1), _YEAR
        ) is not None
    # And each resumes its own.
    for name, selection in (("a", _SELECTION), ("b", _OTHER_SELECTION)):
        again = run_full_replay(
            root,
            checkpoint_root=checkpoints,
            report_path=tmp_path / f"report-{name}.json",
            observation_root=observations,
            preflight=_plan(selection=selection),
        )
        assert again.resumed_shards == 1
        assert again.report_hash == runs[name].report_hash


def test_a_changed_selection_universe_changes_the_run_identity(
    tmp_path: Path,
) -> None:
    root = _root(tmp_path)
    one = _run(tmp_path, root)
    both = run_full_replay(
        root,
        checkpoint_root=tmp_path / "cp-both",
        report_path=tmp_path / "report-both.json",
        observation_root=tmp_path / "obs-both",
        preflight=FullReplayPreflight(
            identity=_IDENTITY,
            executions=(
                (EURUSD_D1, _SELECTION, _YEAR),
                (EURUSD_D1, _OTHER_SELECTION, _YEAR),
            ),
            years=(_YEAR,),
        ),
    )
    assert both.run_identity != one.run_identity
    assert both.core["execution_units_declared"] == 2


def test_reversed_execution_order_gives_the_same_canonical_report(
    tmp_path: Path,
) -> None:
    root = _root(tmp_path)
    forward = (
        (EURUSD_D1, _SELECTION, _YEAR),
        (EURUSD_D1, _OTHER_SELECTION, _YEAR),
    )
    hashes = set()
    for label, executions in (("fwd", forward), ("rev", tuple(reversed(forward)))):
        run = run_full_replay(
            root,
            checkpoint_root=tmp_path / f"cp-{label}",
            report_path=tmp_path / f"report-{label}.json",
            observation_root=tmp_path / f"obs-{label}",
            preflight=FullReplayPreflight(
                identity=_IDENTITY, executions=executions, years=(_YEAR,)
            ),
        )
        hashes.add((run.run_identity, run.report_hash))
    assert len(hashes) == 1


def test_b5_never_reruns_stage_a_for_the_terminal_candidate(
    tmp_path: Path, monkeypatch
) -> None:
    """A10B4 emits it now, so B5 has no special case left to call Stage A."""
    import app.historical_evaluation.full_replay as module

    assert not hasattr(module, "_classify_unreferenced_candidate")
    assert "stage_a" not in dir(module)
    root = _root(tmp_path)
    _, aggregate, _ = replay_shard_unit(
        root, EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=_YEAR
    )
    # The terminal candidate is present, and it came from A10B4.
    assert aggregate.totals["reference_entry_unavailable"] == 1


def test_target_policy_populations_stay_separable(tmp_path: Path) -> None:
    """Crypto TP1/TP2/TP3 and cross-asset PRIMARY must never merge.

    Keeping `target_policy` a first-class breakdown dimension is what makes
    that structural rather than a convention: a consumer can always read the
    cross-asset population on its own, and a future crypto population
    appears as its own group instead of being averaged in.
    """
    assert "target_policy" in BREAKDOWN_DIMENSIONS
    core = _run(tmp_path, _root(tmp_path)).core
    groups = core["breakdowns"]["target_policy"]
    assert set(groups) == {CROSS_ASSET_TARGET_POLICY}
    assert groups[CROSS_ASSET_TARGET_POLICY]["counts"] == core["counts"]
    # The rate that must never be collapsed across policies is reported only
    # per target population, with its own sample size.
    assert set(core["targets"]) == {_PRIMARY}
    population = core["targets"][_PRIMARY]
    assert population["target_policy"] == CROSS_ASSET_TARGET_POLICY
    assert population["target_level"] == PRIMARY_TARGET_LEVEL
    assert "tp_vs_sl" not in core["metrics"]
    assert population["metrics"]["tp_vs_sl"]["sample_size"] == (
        population["counts"]["tp_hit"] + population["counts"]["sl_hit"]
    )
    assert core["outcome_eligible_by_target_policy"] == {
        CROSS_ASSET_TARGET_POLICY: core["counts"]["outcome_eligible"]
    }


# -- multi-market identity -------------------------------------------------


def test_the_legacy_crypto_only_evaluation_version_is_untouched() -> None:
    """v0.2 stays the accepted crypto-only identity, whatever B5's moves to.

    v0.4 is B5's current multi-market identity: v0.3 recorded crypto Stage-A
    failure by aborting the shard, and v0.4 records it as a genuine
    ANALYSIS_UNAVAILABLE candidate instead.
    """
    assert HISTORICAL_EVALUATION_VERSION == "historical-evaluation-v0.2"
    assert MULTI_MARKET_EVALUATION_VERSION == "historical-evaluation-v0.4"
    assert MULTI_MARKET_EVALUATION_VERSION != HISTORICAL_EVALUATION_VERSION


def test_b5_artifacts_carry_the_multi_market_version(tmp_path: Path) -> None:
    run = _run(tmp_path, _root(tmp_path))
    assert run.core["multi_market_evaluation_version"] == MULTI_MARKET_EVALUATION_VERSION
    assert (
        run.core["run_identity_inputs"]["multi_market_evaluation_version"]
        == MULTI_MARKET_EVALUATION_VERSION
    )
    sealed = read_sealed_shard(_shard_dir(tmp_path), _YEAR)
    assert sealed is not None
    assert sealed.identity["multi_market_evaluation_version"] == (
        MULTI_MARKET_EVALUATION_VERSION
    )
    # The accepted outcome policy is unchanged: no resolver semantics moved.
    assert sealed.identity["outcome_policy_version"] == "historical-outcome-policy-v0.2"


# -- accepted opportunity identity -----------------------------------------


_OPPORTUNITY = {
    "dataset_hash": "c08bee77",
    "symbol": "EURUSD",
    "timeframe": "D1",
    "trading_style": "SWING",
    "requested_strategy_family": "AUTO",
    "analysis_candle_open_time": datetime(2022, 10, 1, tzinfo=UTC),
}


def test_the_opportunity_identity_is_the_accepted_canonical_sha256() -> None:
    expected = hashlib.sha256(
        "\n".join(
            (
                "historical-opportunity-v0.1",
                "c08bee77",
                "EURUSD",
                "D1",
                "SWING",
                "AUTO",
                "2022-10-01T00:00:00+00:00",
            )
        ).encode()
    ).hexdigest()
    assert opportunity_id(**_OPPORTUNITY) == expected
    assert len(opportunity_id(**_OPPORTUNITY)) == 64


def test_the_opportunity_identity_ignores_what_the_evaluation_produced(
    tmp_path: Path,
) -> None:
    """Same logical opportunity, whatever the result or versions were.

    If the selected family or a version entered the identity, re-running
    under a new risk version would mint a brand-new opportunity and the
    stream could never be compared across runs.
    """
    run = _run(tmp_path, _root(tmp_path))
    sealed = read_sealed_shard(_shard_dir(tmp_path), _YEAR)
    assert sealed is not None
    rows = list(iter_sealed_observations(sealed))
    assert rows
    for row in rows:
        assert row.observation_id == opportunity_id(
            dataset_hash=str(run.core["composite_hash"]),
            symbol=row.instrument,
            timeframe=row.timeframe,
            trading_style=row.trading_style,
            requested_strategy_family=row.requested_strategy,
            analysis_candle_open_time=datetime.strptime(
                row.analysis_reference_time, "%Y-%m-%dT%H:%M:%S.%fZ"
            ).replace(tzinfo=UTC)
            - EURUSD_D1.interval,
        )
    # Rows differ in selected strategy / outcome, yet none of that is in the ID.
    assert len({row.observation_id for row in rows}) == len(rows)


@pytest.mark.parametrize(
    "field,value",
    [
        ("requested_strategy_family", "BREAKOUT"),
        ("trading_style", "POSITION"),
        ("timeframe", "H1"),
        ("symbol", "GBPUSD"),
        ("dataset_hash", "deadbeef"),
        ("analysis_candle_open_time", datetime(2022, 10, 2, tzinfo=UTC)),
    ],
)
def test_each_identity_field_changes_the_opportunity_id(field, value) -> None:
    assert opportunity_id(**{**_OPPORTUNITY, field: value}) != opportunity_id(
        **_OPPORTUNITY
    )


# -- accepted observation ordering -----------------------------------------


def test_rows_follow_decision_time_not_resolution_time(tmp_path: Path) -> None:
    """An earlier long-horizon candidate still serializes before later ones.

    Stage C resolves out of order by nature -- a five-day horizon finishes
    after later candidates do -- so the queue must flush from the head.
    """
    _run(tmp_path, _root(tmp_path))
    sealed = read_sealed_shard(_shard_dir(tmp_path), _YEAR)
    assert sealed is not None
    rows = list(iter_sealed_observations(sealed))
    assert len(rows) > 2
    keys = [row.analysis_candle_key for row in rows]
    assert keys == sorted(keys)
    # And the mix is genuinely out of resolution order: the last row is the
    # terminal candidate, which resolved first (it never pends at all).
    assert not rows[-1].outcome_eligible


def test_the_observation_bytes_repeat_exactly(tmp_path: Path) -> None:
    payloads = set()
    for label in ("a", "b"):
        root = tmp_path / label
        persist(root, EURUSD_D1, fx_daily(_COUNT, start=_TERMINAL_START))
        run_full_replay(
            root,
            checkpoint_root=tmp_path / f"cp-{label}",
            report_path=tmp_path / f"report-{label}.json",
            observation_root=tmp_path / f"obs-{label}",
            preflight=_plan(),
        )
        payloads.add(
            observation_data_path(
                observation_shard_directory(
                    tmp_path / f"obs-{label}", _SELECTION, EURUSD_D1
                ),
                _YEAR,
            ).read_bytes()
        )
    assert len(payloads) == 1


# -- report safety ---------------------------------------------------------


def test_no_run_can_seal_complete_while_the_lower_cursor_is_missing(
    tmp_path: Path,
) -> None:
    """The safety gate that stops 2,946 units being launched by accident."""
    run = _run(tmp_path, _root(tmp_path))
    assert run.status == REHEARSAL_STATUS
    assert LOWER_EVIDENCE_BLOCKER in run.core["blockers"]
    assert run.core["production_run_ready"] is False
    with pytest.raises(FullReplayError, match="REHEARSAL"):
        verify_full_replay_report(run.report_path)


def test_a_rehearsal_cannot_verify_as_a_complete_report(tmp_path: Path) -> None:
    root = _root(tmp_path)
    plan = FullReplayPreflight(
        identity=_IDENTITY,
        executions=(
            (EURUSD_D1, _SELECTION, _YEAR),
            (EURUSD_D1, _OTHER_SELECTION, _YEAR),
        ),
        years=(_YEAR,),
    )
    run = run_full_replay(
        root,
        checkpoint_root=tmp_path / "cp",
        report_path=tmp_path / "rehearsal.json",
        observation_root=tmp_path / "obs",
        preflight=plan,
        unit_limit=1,
    )
    assert run.status == REHEARSAL_STATUS
    assert run.core["execution_units_completed"] == 1
    assert run.core["execution_units_declared"] == 2
    with pytest.raises(FullReplayError, match="REHEARSAL"):
        verify_full_replay_report(run.report_path)


def test_a_run_without_an_observation_root_can_never_be_complete(
    tmp_path: Path,
) -> None:
    """It still runs -- as a rehearsal -- but can never seal COMPLETE."""
    run = run_full_replay(
        _root(tmp_path),
        checkpoint_root=tmp_path / "cp",
        report_path=tmp_path / "report.json",
        preflight=_plan(),
    )
    assert run.status == REHEARSAL_STATUS
    assert all(unit.observation_digest is None for unit in run.units)
    with pytest.raises(FullReplayError):
        verify_full_replay_report(run.report_path)


def test_a_complete_report_requires_completed_equals_declared(
    tmp_path: Path,
) -> None:
    run = _run(tmp_path, _root(tmp_path))
    _promote(run.report_path)
    verify_full_replay_report(run.report_path)
    stored = json.loads(run.report_path.read_text())
    _promote(
        run.report_path,
        execution_units_declared=stored["core"]["execution_units_declared"] + 1,
    )
    with pytest.raises(FullReplayError, match="every declared execution unit"):
        verify_full_replay_report(run.report_path)


def test_a_duplicated_source_unit_is_rejected(tmp_path: Path) -> None:
    run = _run(tmp_path, _root(tmp_path))
    stored = json.loads(run.report_path.read_text())
    units = [*stored["core"]["source_units"], dict(stored["core"]["source_units"][0])]
    _promote(
        run.report_path,
        source_units=units,
        execution_units_declared=2,
        execution_units_completed=2,
    )
    with pytest.raises(FullReplayError, match="more than once"):
        verify_full_replay_report(run.report_path)


def test_a_complete_report_cannot_lack_observation_evidence(tmp_path: Path) -> None:
    run = _run(tmp_path, _root(tmp_path))
    stored = json.loads(run.report_path.read_text())
    units = [dict(stored["core"]["source_units"][0], observation_digest=None)]
    _promote(run.report_path, source_units=units)
    with pytest.raises(FullReplayError, match="no sealed observation shard"):
        verify_full_replay_report(run.report_path)


def test_operator_verification_fails_when_the_source_rows_are_gone(
    tmp_path: Path,
) -> None:
    """A report whose authoritative rows were deleted is not evidence."""
    run = _run(tmp_path, _root(tmp_path))
    _promote(run.report_path)
    observations = tmp_path / "observations"
    checkpoints = tmp_path / "checkpoints"
    verify_full_replay_report(
        run.report_path, observation_root=observations, checkpoint_root=checkpoints
    )

    observation_header_path(_shard_dir(tmp_path), _YEAR).unlink()
    with pytest.raises(FullReplayError, match="observation shard is missing"):
        verify_full_replay_report(
            run.report_path, observation_root=observations, checkpoint_root=checkpoints
        )


def test_operator_verification_fails_on_a_tampered_source_checkpoint(
    tmp_path: Path,
) -> None:
    run = _run(tmp_path, _root(tmp_path))
    _promote(run.report_path)
    path = shard_checkpoint_path(
        selection_root(tmp_path / "checkpoints", _SELECTION), _shard_of(run)
    )
    stored = json.loads(path.read_text())
    stored["content_identity"]["decision_count"] += 1
    stored["checkpoint_digest"] = hashlib.sha256(
        json.dumps(
            stored["content_identity"], separators=(",", ":"), sort_keys=True
        ).encode()
    ).hexdigest()
    path.write_text(json.dumps(stored))
    with pytest.raises(FullReplayError, match="source checkpoint"):
        verify_full_replay_report(
            run.report_path, checkpoint_root=tmp_path / "checkpoints"
        )


def test_an_earlier_pending_candidate_serializes_before_a_later_resolved_one(
    tmp_path: Path,
) -> None:
    """The case that exposes a resolution-order flush.

    The first segment runs a few candles past warm-up and then hits a gap,
    so its last candidate is ineligible and resolves the instant it arrives
    -- while the three eligible candidates just before it are still waiting
    for their five-day horizons. Flushing anything but the queue head would
    emit that later row first.
    """
    root, missing = _segmented_root(
        tmp_path, REPLAY_WINDOW_BARS + 3, REPLAY_WINDOW_BARS + 8
    )
    run_full_replay(
        root,
        checkpoint_root=tmp_path / "cp",
        report_path=tmp_path / "report.json",
        observation_root=tmp_path / "obs",
        preflight=_plan(),
    )
    sealed = read_sealed_shard(
        observation_shard_directory(tmp_path / "obs", _SELECTION, EURUSD_D1), _YEAR
    )
    assert sealed is not None
    rows = list(iter_sealed_observations(sealed))
    keys = [row.analysis_candle_key for row in rows]
    assert keys == sorted(keys)
    # Genuinely out of resolution order: the last row resolved first.
    assert not rows[-1].outcome_eligible
    # The pre-gap unavailable candidate resolved immediately, yet it sits
    # after the three eligible candidates that were queued before it.
    pre_gap = (missing[0] - timedelta(days=1)).isoformat()
    index = keys.index(pre_gap)
    assert index >= 3
    assert not rows[index].outcome_eligible
    assert all(row.outcome_eligible for row in rows[index - 3 : index])


def test_one_crypto_candidate_is_one_candidate_with_three_target_outcomes() -> None:
    """Three target levels must never become three candidate opportunities."""
    observation = _observation(
        decision_class=DecisionClass.OUTCOME_ELIGIBLE,
        target_policy=CRYPTO_TARGET_POLICY,
        target_states={
            "TP1": TargetState.TP_HIT.value,
            "TP2": TargetState.SL_HIT.value,
            "TP3": TargetState.EXPIRED.value,
        },
    )
    aggregate = fold([observation])
    assert aggregate.totals["total_candidate_opportunities"] == 1
    assert aggregate.totals["outcome_eligible"] == 1
    assert aggregate.eligible_by_policy == {CRYPTO_TARGET_POLICY: 1}
    assert set(aggregate.targets) == {
        target_key(CRYPTO_TARGET_POLICY, level) for level in CRYPTO_TARGET_LEVELS
    }
    assert aggregate.targets[target_key(CRYPTO_TARGET_POLICY, "TP1")]["tp_hit"] == 1
    assert aggregate.targets[target_key(CRYPTO_TARGET_POLICY, "TP2")]["sl_hit"] == 1
    assert aggregate.targets[target_key(CRYPTO_TARGET_POLICY, "TP3")]["expired"] == 1
    # Each level reconciles to its own policy's eligible count.
    assert all(reconcile(aggregate).values())
    # And the cross-asset population is simply absent, not zero-filled.
    assert target_key(CROSS_ASSET_TARGET_POLICY, PRIMARY_TARGET_LEVEL) not in (
        aggregate.targets
    )


def test_a_cross_asset_candidate_cannot_claim_crypto_levels() -> None:
    with pytest.raises(AggregationError, match="requires exactly"):
        _observation(
            decision_class=DecisionClass.OUTCOME_ELIGIBLE,
            target_states={"TP1": TargetState.TP_HIT.value},
        )
    with pytest.raises(AggregationError, match="requires exactly"):
        _observation(
            decision_class=DecisionClass.OUTCOME_ELIGIBLE,
            target_policy=CRYPTO_TARGET_POLICY,
            target_states={PRIMARY_TARGET_LEVEL: TargetState.TP_HIT.value},
        )


def test_two_target_policies_never_share_a_rate() -> None:
    """A mixed population keeps each policy's win rate separate."""
    aggregate = fold(
        [
            _observation(
                decision_class=DecisionClass.OUTCOME_ELIGIBLE,
                key="2022-10-01",
                target_state=TargetState.TP_HIT,
            ),
            _observation(
                decision_class=DecisionClass.OUTCOME_ELIGIBLE,
                key="2022-10-02",
                instrument="BTCUSDT",
                target_policy=CRYPTO_TARGET_POLICY,
                target_states={
                    "TP1": TargetState.SL_HIT.value,
                    "TP2": TargetState.SL_HIT.value,
                    "TP3": TargetState.SL_HIT.value,
                },
            ),
        ]
    )
    assert aggregate.totals["total_candidate_opportunities"] == 2
    assert aggregate.eligible_by_policy == {
        CROSS_ASSET_TARGET_POLICY: 1,
        CRYPTO_TARGET_POLICY: 1,
    }
    populations = target_payload(aggregate)
    cross = populations[target_key(CROSS_ASSET_TARGET_POLICY, PRIMARY_TARGET_LEVEL)]
    crypto = populations[target_key(CRYPTO_TARGET_POLICY, "TP1")]
    assert cross["metrics"]["tp_vs_sl"]["value"] == "1"
    assert crypto["metrics"]["tp_vs_sl"]["value"] == "0"
    # No combined rate exists anywhere.
    assert "tp_vs_sl" not in report_metrics_payload(aggregate.totals)
    assert all(reconcile(aggregate).values())
