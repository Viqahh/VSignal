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
    DECISION_FIELDS,
    DIRECTIONAL_BREAKDOWN_DIMENSIONS,
    PRIMARY_TARGET_LEVEL,
    AggregationError,
    DecisionClass,
    Observation,
    ShardAggregate,
    classify,
    fold,
    is_outcome_eligible,
    metrics_for,
    new_counts,
    outcome_bar,
    reconcile,
    require_reconciled,
    stage_c,
)
from app.historical_evaluation.cross_asset_dataset import (
    CROSS_ASSET_SERIES_KEYS,
    CrossAssetSeriesKey,
)
from app.historical_evaluation.domain import TargetState
from app.historical_evaluation.full_replay import (
    REPLAY_YEARS,
    FullReplayError,
    FullReplayPreflight,
    aggregate_unit_path,
    preflight_full_replay,
    replay_shard_unit,
    run_full_replay,
    unresolvable_entry_references,
    verify_full_replay_report,
)
from app.historical_evaluation.replay import (
    REPLAY_WINDOW_BARS,
    ReplayDecision,
    default_selection,
    fixture_dataset_identity,
    replay_year_shard,
    shard_checkpoint_path,
)
from app.multi_strategy.domain import StrategyFamily
from app.trading_modes.domain import TradingStyle

from .replay_helpers import EURUSD_D1, EURUSD_H1, bar, fx_daily, persist

_IDENTITY = fixture_dataset_identity("a10b5-core")
_SELECTION = default_selection(EURUSD_D1)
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


def _plan(key: CrossAssetSeriesKey = EURUSD_D1, year: int = _YEAR) -> FullReplayPreflight:
    selection = default_selection(key)
    return FullReplayPreflight(
        identity=_IDENTITY, shards=((key, year),), selections={key: selection}
    )


def _run(tmp_path: Path, root: Path, *, plan: FullReplayPreflight | None = None, **kwargs):
    return run_full_replay(
        root,
        checkpoint_root=tmp_path / "checkpoints",
        report_path=tmp_path / "report.json",
        preflight=plan or _plan(),
        **kwargs,
    )


# -- Stage C outcome semantics ---------------------------------------------
#
# Driven through `stage_c` with an explicit geometry, because asserting
# "SELL at this price" against a synthetic feature series would be asserting
# what Stage A decided rather than what Stage C resolved.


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
    assert run.core["target_levels"] == [PRIMARY_TARGET_LEVEL]
    assert run.core["target_policy"] == CROSS_ASSET_TARGET_POLICY


# -- causality -------------------------------------------------------------


def test_b5_does_not_alter_stage_a_or_stage_b(tmp_path: Path) -> None:
    """The sealed A10B4 shard identity is byte-identical with and without B5."""
    root = _root(tmp_path)
    accepted = replay_year_shard(
        root, EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=_YEAR
    )
    result, _ = replay_shard_unit(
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

    calm, calm_aggregate = build("calm", "130")
    spike, spike_aggregate = build("spike", "400")

    # Every Stage-A/Stage-B result is identical. The series hashes differ,
    # because the bytes genuinely differ -- that is dataset identity, not a
    # stage result, and it is exactly why the run identity changes too.
    assert calm.decisions_hash == spike.decisions_hash
    assert calm.decision_count == spike.decision_count
    assert calm.first_decision_key == spike.first_decision_key
    assert calm.last_decision_key == spike.last_decision_key
    assert calm.series_hash != spike.series_hash
    assert calm_aggregate.totals != spike_aggregate.totals
    # Only the terminal outcome classes may differ.
    differing = {
        name
        for name in DECISION_FIELDS
        if calm_aggregate.totals[name] != spike_aggregate.totals[name]
    }
    assert differing <= {"tp_hit", "sl_hit", "expired", "ambiguous", "insufficient_data"}


# -- aggregation -----------------------------------------------------------


def test_exact_global_counts_and_every_accepted_class(tmp_path: Path) -> None:
    _, aggregate = replay_shard_unit(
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
    _, aggregate = replay_shard_unit(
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
    _, aggregate = replay_shard_unit(
        _root(tmp_path), EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=_YEAR
    )
    assert set(aggregate.breakdowns["instrument"]) == {"EURUSD"}
    assert set(aggregate.breakdowns["timeframe"]) == {"D1"}
    assert set(aggregate.breakdowns["year"]) == {str(_YEAR)}
    assert set(aggregate.breakdowns["direction"]) <= {"BUY", "SELL"}


def test_a_zero_denominator_is_null_and_never_a_number() -> None:
    rates = metrics_for(new_counts())
    for name, rate in rates.items():
        assert rate.value is None, name
        assert rate.denominator == 0
    payload = rates["primary_vs_sl"].payload()
    assert payload["value"] is None
    assert payload["sample_size"] == 0


def test_tp_vs_sl_always_carries_its_sample_size() -> None:
    counts = new_counts()
    counts.update(tp_hit=3, sl_hit=1, outcome_eligible=4, total_candidate_opportunities=10)
    rate = metrics_for(counts)["primary_vs_sl"]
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
    assert set(metrics_for(new_counts())) == {
        "signal_coverage",
        "primary_vs_sl",
        "resolution_rate",
        "expired_rate",
        "ambiguous_rate",
    }


def test_an_ineligible_observation_contributes_no_target_state() -> None:
    with pytest.raises(AggregationError):
        Observation(
            asset_class="FOREX",
            instrument="EURUSD",
            timeframe="D1",
            trading_style="SWING",
            requested_strategy="AUTO",
            selected_strategy="TREND_FOLLOWING",
            year=2022,
            decision_class=DecisionClass.RISK_REJECTED,
            direction="BUY",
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
    observation = classify(
        EURUSD_D1, flat, selection=_SELECTION, year=_YEAR, target_state=None
    )
    assert observation.decision_class is DecisionClass.STRATEGY_NO_TRADE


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
    observation = classify(
        EURUSD_D1, declined, selection=_SELECTION, year=_YEAR, target_state=None
    )
    assert observation.decision_class is DecisionClass.RISK_REJECTED


def test_reconciliation_fails_closed_on_a_doctored_aggregate() -> None:
    aggregate = fold(
        [
            Observation(
                asset_class="FOREX",
                instrument="EURUSD",
                timeframe="D1",
                trading_style="SWING",
                requested_strategy="AUTO",
                selected_strategy="TREND_FOLLOWING",
                year=2022,
                decision_class=DecisionClass.OUTCOME_ELIGIBLE,
                direction="BUY",
                target_state=TargetState.TP_HIT,
            )
        ]
    )
    require_reconciled(aggregate)
    aggregate.totals["tp_hit"] += 1
    with pytest.raises(AggregationError):
        require_reconciled(aggregate)


def test_an_unclassified_observation_cannot_be_silently_dropped(tmp_path: Path) -> None:
    """A candidate that reaches no bucket breaks the tier join, loudly."""
    _, aggregate = replay_shard_unit(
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
        _, aggregate = replay_shard_unit(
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
            preflight=_plan(),
        )
        hashes.add(run.report_hash)
    assert len(hashes) == 1


def test_a_changed_selection_changes_the_run_identity(tmp_path: Path) -> None:
    root = _root(tmp_path)
    base = _run(tmp_path, root)
    other = FullReplayPreflight(
        identity=_IDENTITY,
        shards=((EURUSD_D1, _YEAR),),
        selections={
            EURUSD_D1: type(_SELECTION)(
                style=TradingStyle.POSITION,
                requested_strategy=StrategyFamily.TREND_FOLLOWING,
            )
        },
    )
    changed = run_full_replay(
        root,
        checkpoint_root=tmp_path / "cp2",
        report_path=tmp_path / "report2.json",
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
        preflight=_plan(),
    )
    assert altered.run_identity != base.run_identity


def test_a_doctored_breakdown_group_fails_reconciliation(tmp_path: Path) -> None:
    """A group total that no longer sums to the global total must raise."""
    _, aggregate = replay_shard_unit(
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
    shard = recorded["shards"][0]
    assert set(shard) == {"shard_id", "source", "unit_digest"}
    assert shard["unit_digest"] == run.units[0].digest()
    assert shard["source"] == dict(run.units[0].source)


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
    shard = first.units[0].shard
    shard_checkpoint_path(tmp_path / "checkpoints", shard).unlink()
    again = _run(tmp_path, root)
    assert again.resumed_shards == 0
    assert again.report_hash == first.report_hash


def test_a_tampered_shard_checkpoint_fails_closed(tmp_path: Path) -> None:
    root = _root(tmp_path)
    first = _run(tmp_path, root)
    path = shard_checkpoint_path(tmp_path / "checkpoints", first.units[0].shard)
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
    path = aggregate_unit_path(tmp_path / "checkpoints", first.units[0].shard)
    stored = json.loads(path.read_text())
    stored["content"]["aggregate"]["totals"]["tp_hit"] += 5
    path.write_text(json.dumps(stored))
    again = _run(tmp_path, root)
    assert again.resumed_shards == 0
    assert again.aggregate.totals["tp_hit"] == first.aggregate.totals["tp_hit"]


def test_an_incomplete_aggregate_unit_is_not_accepted(tmp_path: Path) -> None:
    root = _root(tmp_path)
    first = _run(tmp_path, root)
    path = aggregate_unit_path(tmp_path / "checkpoints", first.units[0].shard)
    stored = json.loads(path.read_text())
    del stored["content"]["source_checkpoint_digest"]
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
    path = aggregate_unit_path(tmp_path / "checkpoints", first.units[0].shard)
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
    _, aggregate = replay_shard_unit(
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
        tp_hit=1,
    )
    aggregate.breakdowns["direction"]["SELL"] = phantom
    with pytest.raises(AggregationError) as raised:
        require_reconciled(aggregate)
    assert "direction.sums_to_directional" in str(raised.value)


def test_an_aggregate_unit_from_another_selection_is_not_reused(tmp_path: Path) -> None:
    root = _root(tmp_path)
    _run(tmp_path, root)
    other = FullReplayPreflight(
        identity=_IDENTITY,
        shards=((EURUSD_D1, _YEAR),),
        selections={
            EURUSD_D1: type(_SELECTION)(
                style=TradingStyle.POSITION,
                requested_strategy=StrategyFamily.TREND_FOLLOWING,
            )
        },
    )
    assert (
        run_full_replay(
            root,
            checkpoint_root=tmp_path / "checkpoints",
            report_path=tmp_path / "report.json",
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
    verify_full_replay_report(run.report_path)

    stored = json.loads(run.report_path.read_text())
    stored["core"]["counts"]["tp_hit"] += 1
    run.report_path.write_text(json.dumps(stored))
    with pytest.raises(FullReplayError):
        verify_full_replay_report(run.report_path)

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
    _, aggregate = replay_shard_unit(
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
        shards=tuple((key, year) for key in CROSS_ASSET_SERIES_KEYS for year in REPLAY_YEARS),
        selections={key: default_selection(key) for key in CROSS_ASSET_SERIES_KEYS},
    )
    assert len(plan.shards) == 93
    assert len(plan.cells()) == 31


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
    shards = core["source_shards"]
    assert len(shards) == 1
    assert set(shards[0]) == {
        "shard_id",
        "series_hash",
        "decision_count",
        "decisions_hash",
        "checkpoint_digest",
        "unit_digest",
    }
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
