"""A10B5 crypto replay seam: causality, dynamic warm-up, NEWS, multi-target.

Every test runs against a tiny sealed fixture in ``tmp_path``. No provider,
network or news call is made, and no accepted A8/A9 formula is reimplemented.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from app.historical_evaluation.aggregation import (
    CRYPTO_TARGET_LEVELS,
    CRYPTO_TARGET_POLICY,
    MULTI_MARKET_EVALUATION_VERSION,
    DecisionClass,
    opportunity_id,
    reconcile,
    target_breakdown_payload,
    target_key,
)
from app.historical_evaluation.crypto_replay import (
    CRYPTO_CELLS,
    CRYPTO_SELECTIONS,
    HISTORICAL_NEWS_UNAVAILABLE,
    HISTORICAL_NEWS_UNSUPPORTED,
    HISTORICAL_NEXT_BAR_OPEN,
    CryptoExecutionUnit,
    crypto_observation_directory,
    crypto_selections,
    crypto_stage_ab,
    crypto_window_bars,
    historical_reference_quote,
    replay_crypto_unit,
)
from app.historical_evaluation.dataset import (
    DATASET_SYMBOLS,
    DATASET_TIMEFRAMES,
    DatasetSeriesKey,
)
from app.historical_evaluation.observations import (
    iter_sealed_observations,
    read_sealed_shard,
)
from app.historical_evaluation.replay import ReplaySelection
from app.multi_strategy.analysis import build_analysis_snapshot_v3
from app.multi_strategy.domain import AUTO_ROUTER_VERSION, StrategyFamily
from app.multi_strategy.models import NewsRoutingStatus
from app.trading_modes.domain import TradingStyle

from .crypto_replay_helpers import persist, segmented, summary_for, volatile

_KEY = DatasetSeriesKey("BTCUSDT", "H1")
_WINDOW = crypto_window_bars("H1")
_HASH = "f" * 64
_YEAR = 2022
_AUTO = ReplaySelection(
    style=TradingStyle.SCALPING, requested_strategy=StrategyFamily.AUTO
)
_MANUAL_NEWS = ReplaySelection(
    style=TradingStyle.SCALPING, requested_strategy=StrategyFamily.NEWS
)
_TREND = ReplaySelection(
    style=TradingStyle.SCALPING, requested_strategy=StrategyFamily.TREND_FOLLOWING
)


def _unit(selection: ReplaySelection = _AUTO, **kwargs) -> CryptoExecutionUnit:
    return CryptoExecutionUnit(
        dataset_hash=kwargs.pop("dataset_hash", _HASH),
        symbol=kwargs.pop("symbol", "BTCUSDT"),
        timeframe=kwargs.pop("timeframe", "H1"),
        year=kwargs.pop("year", _YEAR),
        selection=selection,
    )


def _root(tmp_path: Path, candles: list, label: str = "crypto") -> Path:
    root = tmp_path / label
    persist(root, _KEY, candles)
    return root


def _run(tmp_path: Path, candles: list, *, selection=_AUTO, observations=False, label="crypto"):
    root = _root(tmp_path, candles, label)
    return replay_crypto_unit(
        root,
        _unit(selection),
        summary=summary_for(_KEY, candles),
        observation_root=(tmp_path / f"obs-{label}") if observations else None,
    )


# -- Stage A causality ------------------------------------------------------


def _stage_a_fields(decision) -> tuple:
    return (
        decision.selected_strategy,
        decision.direction,
        decision.signal_strength,
        decision.analysis_status,
        decision.router_version,
    )


def test_crypto_stage_a_ignores_the_reference_quote() -> None:
    """The structural guarantee behind computing Stage A exactly once.

    The accepted composition reads ``reference_quote`` only in
    ``_resolve_risk``. If that stopped being true, one call could no longer
    stand in for a causal Stage-A/Stage-B split.
    """
    candles = volatile(_WINDOW + 1)
    window = tuple(candles[:_WINDOW])
    with_reference = crypto_stage_ab(
        window, selection=_TREND, next_candle=candles[_WINDOW]
    )
    without = crypto_stage_ab(window, selection=_TREND, next_candle=None)
    assert _stage_a_fields(with_reference) == _stage_a_fields(without)
    assert with_reference.has_reference
    assert not without.has_reference
    assert without.entry is None and without.stop is None and without.targets == ()


def test_a_future_candle_cannot_change_crypto_stage_a() -> None:
    candles = volatile(_WINDOW + 20)
    window = tuple(candles[:_WINDOW])
    short = crypto_stage_ab(window, selection=_TREND, next_candle=candles[_WINDOW])
    # Appending more future candles changes nothing: Stage A only ever sees
    # the window, and Stage B only the next candle's open.
    assert _stage_a_fields(short) == _stage_a_fields(
        crypto_stage_ab(window, selection=_TREND, next_candle=candles[_WINDOW])
    )


def test_only_the_next_candle_open_moves_stage_b(tmp_path: Path) -> None:
    """High/low/close/volume of ``k+1`` must not reach Stage A or geometry."""
    from .dataset_helpers import candle

    candles = volatile(_WINDOW + 1)
    window = tuple(candles[:_WINDOW])
    reference = candles[_WINDOW]
    baseline = crypto_stage_ab(window, selection=_TREND, next_candle=reference)

    noisy = candle(
        timeframe="H1",
        index=_WINDOW,
        open=str(reference.open),
        high=str(reference.open + Decimal("500")),
        low=str(reference.open - Decimal("500")),
        close=str(reference.open + Decimal("400")),
        volume="9999",
        quote_volume="9999",
    )
    same_open = crypto_stage_ab(window, selection=_TREND, next_candle=noisy)
    assert _stage_a_fields(same_open) == _stage_a_fields(baseline)
    assert same_open.entry == baseline.entry
    assert same_open.stop == baseline.stop
    assert same_open.targets == baseline.targets

    moved = candle(
        timeframe="H1",
        index=_WINDOW,
        open=str(reference.open + Decimal("5")),
        high=str(reference.open + Decimal("10")),
        low=str(reference.open - Decimal("5")),
        close=str(reference.open + Decimal("6")),
        volume="12",
        quote_volume="12",
    )
    different_open = crypto_stage_ab(window, selection=_TREND, next_candle=moved)
    # A different entry price legitimately moves the geometry, never Stage A.
    assert _stage_a_fields(different_open) == _stage_a_fields(baseline)
    assert different_open.entry != baseline.entry


def test_a_missing_next_candle_is_reference_entry_unavailable(
    tmp_path: Path,
) -> None:
    candles, missing = segmented(_WINDOW, _WINDOW + 8)
    aggregate, _ = _run(tmp_path, candles)
    assert aggregate.totals["reference_entry_unavailable"] == 2
    assert all(reconcile(aggregate).values())


def test_the_terminal_crypto_candidate_is_retained(tmp_path: Path) -> None:
    candles = volatile(_WINDOW + 6)
    aggregate, sealed = _run(tmp_path, candles, observations=True)
    assert aggregate.slots["total_candidate_opportunities"] == 7
    assert aggregate.totals["reference_entry_unavailable"] == 1
    assert sealed is not None
    rows = list(
        iter_sealed_observations(
            read_sealed_shard(
                crypto_observation_directory(tmp_path / "obs-crypto", _unit()), _YEAR
            )
        )
    )
    assert len(rows) == 7
    assert rows[-1].outcome_ineligible_reason == (
        DecisionClass.REFERENCE_ENTRY_UNAVAILABLE.value
    )
    assert not rows[-1].target_states


def test_the_historical_reference_quote_is_never_a_live_quote() -> None:
    candle = volatile(1)[0]
    quote = historical_reference_quote(candle)
    assert quote.source == HISTORICAL_NEXT_BAR_OPEN
    assert quote.price == candle.open
    assert quote.as_of == candle.open_time
    assert "live" not in quote.source.lower()
    assert "trade" not in quote.source.lower()


# -- accepted dynamic warm-up ----------------------------------------------


def test_the_history_window_is_the_accepted_dynamic_size() -> None:
    assert crypto_window_bars("M1") == 1441
    assert crypto_window_bars("M5") == 289
    for timeframe in ("M15", "M30", "H1", "H4", "D1"):
        assert crypto_window_bars(timeframe) == 140
    # Never the cross-asset constant.
    from app.historical_evaluation.replay import REPLAY_WINDOW_BARS

    assert crypto_window_bars("H1") != REPLAY_WINDOW_BARS


def test_the_first_candidate_arrives_exactly_after_a_full_window(
    tmp_path: Path,
) -> None:
    aggregate, _ = _run(tmp_path, volatile(_WINDOW + 5))
    assert aggregate.slots["total_evaluation_slots"] == _WINDOW + 5
    assert aggregate.slots["warmup_excluded"] == _WINDOW - 1
    assert aggregate.slots["warmup_excluded_gap"] == 0
    assert aggregate.slots["total_candidate_opportunities"] == 6
    assert all(reconcile(aggregate).values())


def test_a_gap_resets_the_dynamic_history(tmp_path: Path) -> None:
    candles, _ = segmented(_WINDOW, _WINDOW + 8)
    aggregate, _ = _run(tmp_path, candles)
    slots = aggregate.slots
    assert slots["warmup_excluded"] == _WINDOW - 1
    assert slots["warmup_excluded_gap"] == _WINDOW - 1
    assert slots["total_candidate_opportunities"] == 1 + 9
    assert slots["total_evaluation_slots"] == (
        slots["warmup_excluded"]
        + slots["warmup_excluded_gap"]
        + slots["total_candidate_opportunities"]
    )


def test_a_second_gap_resets_again(tmp_path: Path) -> None:
    candles, missing = segmented(_WINDOW, _WINDOW + 1, _WINDOW + 1)
    assert len(missing) == 2
    aggregate, _ = _run(tmp_path, candles)
    assert aggregate.slots["warmup_excluded_gap"] == 2 * (_WINDOW - 1)
    assert aggregate.slots["total_candidate_opportunities"] == 1 + 2 + 2
    assert all(reconcile(aggregate).values())


def test_a_closure_free_series_never_reports_gap_warm_up(tmp_path: Path) -> None:
    """Crypto trades continuously, so a contiguous series has one segment."""
    aggregate, _ = _run(tmp_path, volatile(_WINDOW + 12))
    assert aggregate.slots["warmup_excluded_gap"] == 0


# -- historical NEWS --------------------------------------------------------


def test_the_historical_news_context_is_deterministic_and_unavailable() -> None:
    assert HISTORICAL_NEWS_UNAVAILABLE.status is NewsRoutingStatus.UNAVAILABLE
    assert HISTORICAL_NEWS_UNAVAILABLE.events == ()
    assert HISTORICAL_NEWS_UNAVAILABLE.degradation_reason == (
        HISTORICAL_NEWS_UNSUPPORTED
    )


def test_manual_news_is_an_unsupported_candidate_not_a_no_trade(
    tmp_path: Path,
) -> None:
    """It is still an opportunity, and it is not silently a NO_TRADE."""
    candles = volatile(_WINDOW + 5)
    aggregate, sealed = _run(
        tmp_path, candles, selection=_MANUAL_NEWS, observations=True, label="news"
    )
    assert aggregate.totals["historical_news_unsupported"] == 6
    assert aggregate.totals["analysis_unavailable"] == 6
    assert aggregate.totals["strategy_no_trade"] == 0
    assert aggregate.totals["outcome_eligible"] == 0
    assert all(reconcile(aggregate).values())

    rows = list(
        iter_sealed_observations(
            read_sealed_shard(
                crypto_observation_directory(
                    tmp_path / "obs-news", _unit(_MANUAL_NEWS)
                ),
                _YEAR,
            )
        )
    )
    for row in rows:
        assert row.analysis_status == "UNAVAILABLE"
        assert row.selected_strategy == StrategyFamily.NEWS.value
        assert row.outcome_ineligible_reason == (
            DecisionClass.HISTORICAL_NEWS_UNSUPPORTED.value
        )
        assert not row.target_states
        assert row.direction == "NO_TRADE"


def test_auto_degrades_through_the_accepted_router_with_a_concrete_family(
    tmp_path: Path,
) -> None:
    candles = volatile(_WINDOW + 1)
    decision = crypto_stage_ab(
        tuple(candles[:_WINDOW]), selection=_AUTO, next_candle=candles[_WINDOW]
    )
    assert decision.requested_strategy is StrategyFamily.AUTO
    assert decision.selected_strategy is not StrategyFamily.AUTO
    assert decision.selected_strategy is not StrategyFamily.NEWS
    # The accepted router ran, and its version is recorded as provenance.
    assert decision.router_version == AUTO_ROUTER_VERSION


def test_the_crypto_seam_makes_no_news_or_provider_call() -> None:
    source = (
        Path(__file__).resolve().parents[2]
        / "app/historical_evaluation/crypto_replay.py"
    ).read_text()
    for name in (
        "httpx",
        "requests",
        "urllib",
        "socket",
        "alpha_vantage",
        "app.news",
        "NewsProvider",
        "fetch_news",
    ):
        assert f"import {name}" not in source
        assert f"from {name}" not in source
        assert f"{name}(" not in source


# -- risk mapping and multi-target -----------------------------------------


def test_risk_rejection_preserves_the_exact_accepted_reasons() -> None:
    """A narrow ramp is rejected as STOP_TOO_WIDE; the reason is carried."""
    from .crypto_replay_helpers import drifting

    candles = drifting(_WINDOW + 1)
    decision = crypto_stage_ab(
        tuple(candles[:_WINDOW]), selection=_TREND, next_candle=candles[_WINDOW]
    )
    assert decision.decision_class is DecisionClass.RISK_REJECTED
    assert decision.risk_reasons == ("STOP_TOO_WIDE",)
    assert decision.direction is not None and decision.direction.value == "BUY"


def test_an_eligible_crypto_candidate_carries_exactly_tp1_tp2_tp3(
    tmp_path: Path,
) -> None:
    aggregate, sealed = _run(
        tmp_path, volatile(_WINDOW + 25), observations=True, label="eligible"
    )
    assert aggregate.totals["outcome_eligible"] > 0
    assert set(aggregate.targets) == {
        target_key(CRYPTO_TARGET_POLICY, level) for level in CRYPTO_TARGET_LEVELS
    }
    assert aggregate.eligible_by_policy == {
        CRYPTO_TARGET_POLICY: aggregate.totals["outcome_eligible"]
    }
    # One candidate, three target outcomes -- never three candidates.
    for level in CRYPTO_TARGET_LEVELS:
        counts = aggregate.targets[target_key(CRYPTO_TARGET_POLICY, level)]
        assert sum(counts.values()) == aggregate.totals["outcome_eligible"]
    assert all(reconcile(aggregate).values())

    rows = list(
        iter_sealed_observations(
            read_sealed_shard(
                crypto_observation_directory(tmp_path / "obs-eligible", _unit()),
                _YEAR,
            )
        )
    )
    assert len(rows) == aggregate.totals["total_candidate_opportunities"]
    for row in rows:
        assert row.target_policy == CRYPTO_TARGET_POLICY
        if row.outcome_eligible:
            assert set(row.target_states) == set(CRYPTO_TARGET_LEVELS)
            assert "PRIMARY" not in row.target_states


def test_crypto_rows_follow_decision_order(tmp_path: Path) -> None:
    _run(tmp_path, volatile(_WINDOW + 25), observations=True, label="order")
    rows = list(
        iter_sealed_observations(
            read_sealed_shard(
                crypto_observation_directory(tmp_path / "obs-order", _unit()), _YEAR
            )
        )
    )
    keys = [row.analysis_candle_key for row in rows]
    assert keys == sorted(keys)


# -- provenance, identity and resume ---------------------------------------


def test_the_sealed_crypto_shard_binds_verified_crypto_provenance(
    tmp_path: Path,
) -> None:
    candles = volatile(_WINDOW + 5)
    _run(tmp_path, candles, observations=True, label="prov")
    sealed = read_sealed_shard(
        crypto_observation_directory(tmp_path / "obs-prov", _unit()), _YEAR
    )
    assert sealed is not None
    identity = sealed.identity
    assert identity["asset_family"] == "CRYPTO"
    assert identity["dataset_version"] == "historical-dataset-v0.1"
    assert identity["dataset_hash"] == _HASH
    assert identity["target_policy"] == CRYPTO_TARGET_POLICY
    assert identity["risk_version"] == "risk-v0.3"
    assert identity["feature_version"] == "features-v0.2"
    assert identity["router_version"] == AUTO_ROUTER_VERSION
    assert identity["outcome_policy_version"] == "historical-outcome-policy-v0.2"
    assert identity["multi_market_evaluation_version"] == (
        MULTI_MARKET_EVALUATION_VERSION
    )
    assert identity["history_window_bars"] == _WINDOW
    assert identity["news_disposition"] == HISTORICAL_NEWS_UNSUPPORTED
    # The accepted crypto contract publishes no per-series hash, so none is
    # invented: the authoritative series identity is its summary.
    assert "series_hash" not in identity
    assert identity["series_identity"]["candle_count"] == len(candles)
    # No composite cross-asset claim and no filesystem path.
    assert "composite_hash" not in identity
    assert "/tmp" not in str(identity) and "root" not in identity


def test_a_manual_family_records_no_router_version(tmp_path: Path) -> None:
    _run(tmp_path, volatile(_WINDOW + 3), selection=_TREND, observations=True, label="manual")
    sealed = read_sealed_shard(
        crypto_observation_directory(tmp_path / "obs-manual", _unit(_TREND)), _YEAR
    )
    assert sealed is not None
    assert sealed.identity["router_version"] is None


def test_crypto_execution_units_never_collide_across_selections() -> None:
    identifiers = {
        _unit(selection).canonical_id() for selection in CRYPTO_SELECTIONS
    }
    assert len(identifiers) == len(CRYPTO_SELECTIONS)
    # And the unit identity is family-neutral: no composite hash is asserted.
    one = _unit(_AUTO).canonical_id()
    assert one.startswith("CRYPTO/")
    assert _unit(_AUTO, symbol="ETHUSDT").canonical_id() != one
    assert _unit(_AUTO, timeframe="M5").canonical_id() != one
    assert _unit(_AUTO, year=2023).canonical_id() != one
    assert _unit(_AUTO, dataset_hash="0" * 64).canonical_id() != one


def test_the_crypto_opportunity_identity_is_the_accepted_one(
    tmp_path: Path,
) -> None:
    candles = volatile(_WINDOW + 3)
    _run(tmp_path, candles, observations=True, label="ident")
    rows = list(
        iter_sealed_observations(
            read_sealed_shard(
                crypto_observation_directory(tmp_path / "obs-ident", _unit()), _YEAR
            )
        )
    )
    for row in rows:
        candle = next(
            item
            for item in candles
            if item.open_time.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
            == row.analysis_candle_key
        )
        assert row.observation_id == opportunity_id(
            dataset_hash=_HASH,
            symbol="BTCUSDT",
            timeframe="H1",
            trading_style=_AUTO.style.value,
            requested_strategy_family="AUTO",
            analysis_candle_open_time=candle.open_time,
        )
        # Nothing the evaluation produced is in the identity.
        assert len(row.observation_id) == 64


# -- universe --------------------------------------------------------------


def test_the_crypto_universe_is_exactly_the_accepted_one() -> None:
    assert len(DATASET_SYMBOLS) == 4
    assert len(DATASET_TIMEFRAMES) == 7
    assert len(CRYPTO_CELLS) == 28
    assert {key.symbol for key in CRYPTO_CELLS} == {
        "BTCUSDT",
        "ETHUSDT",
        "BNBUSDT",
        "SOLUSDT",
    }
    assert {key.timeframe for key in CRYPTO_CELLS} == set(DATASET_TIMEFRAMES)


def test_every_crypto_cell_takes_every_accepted_selection() -> None:
    """A8 keeps style and timeframe independent, so there is no matrix."""
    assert len(CRYPTO_SELECTIONS) == 24
    assert {item.style for item in CRYPTO_SELECTIONS} == set(TradingStyle)
    assert {item.requested_strategy for item in CRYPTO_SELECTIONS} == set(
        StrategyFamily
    )
    for key in CRYPTO_CELLS:
        assert crypto_selections(key) == CRYPTO_SELECTIONS
    assert len(CRYPTO_CELLS) * len(CRYPTO_SELECTIONS) == 672
    assert len(CRYPTO_CELLS) * len(CRYPTO_SELECTIONS) * 3 == 2016


def test_the_selection_order_is_deterministic_by_value() -> None:
    assert list(CRYPTO_SELECTIONS) == sorted(
        CRYPTO_SELECTIONS,
        key=lambda item: (item.style.value, item.requested_strategy.value),
    )


# -- parity with the accepted analyzer -------------------------------------


def test_the_seam_matches_the_accepted_analyzer_field_for_field() -> None:
    """No extraction was needed, so parity is with one accepted call.

    The seam adds only the historical reference quote and the deterministic
    news context; everything else is `build_analysis_snapshot_v3` verbatim.
    """
    candles = volatile(_WINDOW + 1)
    window = tuple(candles[:_WINDOW])
    reference = candles[_WINDOW]
    accepted = build_analysis_snapshot_v3(
        window,
        trading_style=_TREND.style,
        requested_strategy_family=_TREND.requested_strategy,
        reference_time=window[-1].close_time,
        reference_quote=historical_reference_quote(reference),
        news_fetch_result=HISTORICAL_NEWS_UNAVAILABLE,
    )
    seam = crypto_stage_ab(window, selection=_TREND, next_candle=reference)
    assert seam.selected_strategy is accepted.analysis.selected_strategy_family
    assert seam.analysis_status == accepted.analysis.strategy_analysis.status.value
    assert seam.router_version == accepted.analysis.versions.router_version
    assert accepted.risk_decision is not None
    assert seam.entry == accepted.risk_decision.entry
    assert seam.stop == accepted.risk_decision.stop
    assert seam.expires_at == accepted.risk_decision.expires_at
    assert seam.risk_reasons == tuple(accepted.risk_decision.risk_reasons)
    assert [price for _, price in seam.targets] == [
        target.price for target in accepted.risk_decision.targets
    ]


def test_target_outcomes_are_queryable_by_the_accepted_dimensions(
    tmp_path: Path,
) -> None:
    """The §16 query: one population, one level, one dimension at a time.

    Candidate counts must not be duplicated by this slicing, and each
    subgroup reconciles to its own eligible target population rather than to
    the global candidate count.
    """
    aggregate, _ = _run(tmp_path, volatile(_WINDOW + 25), label="dims")
    assert aggregate.totals["outcome_eligible"] > 0
    eligible = aggregate.totals["outcome_eligible"]
    breakdowns = target_breakdown_payload(aggregate)

    for dimension, group in (
        ("asset_class", "CRYPTO"),
        ("instrument", "BTCUSDT"),
        ("timeframe", "H1"),
        ("trading_style", "SCALPING"),
        ("requested_strategy", "AUTO"),
        ("direction", "BUY"),
        ("year", str(_YEAR)),
    ):
        slice_ = breakdowns[dimension][group]
        assert set(slice_) == {
            target_key(CRYPTO_TARGET_POLICY, level) for level in CRYPTO_TARGET_LEVELS
        }, dimension
        for level in CRYPTO_TARGET_LEVELS:
            population = slice_[target_key(CRYPTO_TARGET_POLICY, level)]
            assert population["target_level"] == level
            assert population["outcome_eligible"] == eligible
            assert sum(population["counts"].values()) == eligible
            # Each level carries its own sample size; no combined rate exists.
            assert "tp_vs_sl" in population["metrics"]

    # The selected family is visible, and it is concrete.
    selected = breakdowns["selected_strategy"]
    assert set(selected) and "AUTO" not in selected
    # Candidate counts were not duplicated by any of this slicing.
    assert aggregate.totals["total_candidate_opportunities"] == eligible + (
        aggregate.totals["reference_entry_unavailable"]
    )
    assert all(reconcile(aggregate).values())


def test_a_cross_asset_population_stays_separate_from_crypto_levels() -> None:
    """A mixed aggregate keeps PRIMARY and TP1/TP2/TP3 apart per dimension."""
    from app.historical_evaluation.aggregation import (
        CROSS_ASSET_TARGET_POLICY,
        PRIMARY_TARGET_LEVEL,
        Observation,
        TargetState,
        fold,
    )

    def built(policy: str, states: dict[str, str], instrument: str) -> Observation:
        return Observation(
            observation_id=f"{instrument}-{policy}",
            asset_class="CRYPTO" if policy == CRYPTO_TARGET_POLICY else "FOREX",
            instrument=instrument,
            timeframe="H1",
            trading_style="SWING",
            requested_strategy="AUTO",
            selected_strategy="TREND_FOLLOWING",
            year=_YEAR,
            analysis_candle_key="2022-01-01T00:00:00.000000Z",
            analysis_reference_time="2022-01-01T01:00:00.000000Z",
            decision_class=DecisionClass.OUTCOME_ELIGIBLE,
            direction="BUY",
            entry_time="2022-01-01T01:00:00.000000Z",
            expires_at="2022-01-01T04:00:00.000000Z",
            target_states=states,
            target_policy=policy,
        )

    aggregate = fold(
        [
            built(
                CRYPTO_TARGET_POLICY,
                {level: TargetState.TP_HIT.value for level in CRYPTO_TARGET_LEVELS},
                "BTCUSDT",
            ),
            built(
                CROSS_ASSET_TARGET_POLICY,
                {PRIMARY_TARGET_LEVEL: TargetState.SL_HIT.value},
                "EURUSD",
            ),
        ]
    )
    by_asset = target_breakdown_payload(aggregate)["asset_class"]
    assert set(by_asset["CRYPTO"]) == {
        target_key(CRYPTO_TARGET_POLICY, level) for level in CRYPTO_TARGET_LEVELS
    }
    assert set(by_asset["FOREX"]) == {
        target_key(CROSS_ASSET_TARGET_POLICY, PRIMARY_TARGET_LEVEL)
    }
    assert by_asset["CRYPTO"][target_key(CRYPTO_TARGET_POLICY, "TP1")]["metrics"][
        "tp_vs_sl"
    ]["value"] == "1"
    assert by_asset["FOREX"][
        target_key(CROSS_ASSET_TARGET_POLICY, PRIMARY_TARGET_LEVEL)
    ]["metrics"]["tp_vs_sl"]["value"] == "0"
    assert aggregate.totals["total_candidate_opportunities"] == 2
    assert all(reconcile(aggregate).values())
