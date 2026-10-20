"""A10B5 crypto: a candidate whose Stage A genuinely cannot be computed.

The authorized production run stopped 1,087 units in, on
`CRYPTO/BNBUSDT/M1/2023/DAY_TRADE/AUTO`:

    InsufficientFeatureHistoryError: latest FeatureRow is not ready for
    deterministic analysis (insufficient warm-up history at
    2023-03-24T11:29:00+00:00)

Measured on the sealed dataset, the 11:29 window is 1,441 **contiguous**
bars spanning exactly 1,441 minutes, the next on-grid candle (11:30) is
observed, and the only absent readiness field is `volume_change_1`. Binance
really returned zero-volume (no-trade) candles -- 72 consecutive from
2023-03-24T11:28:00Z on BTC/ETH/BNB, 267 on SOL -- and
``volume_change_series`` is ``volume_t / volume_(t-1) - 1``, documented to
return ``None`` when the previous volume is 0.

So this is not a gap, not missing evidence, and not a warm-up shortfall: it
is a real candidate whose analysis could not be computed. The accepted
bucket for that is ANALYSIS_UNAVAILABLE, and
``total_candidate_opportunities = analysis_unavailable + analysis_available``
already counts it. These tests hold that disposition, and hold that nothing
downstream of Stage A is fabricated for it.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from app.features.models import READINESS_FIELDS
from app.historical_evaluation.aggregation import DecisionClass
from app.historical_evaluation.crypto_replay import (
    HISTORICAL_FEATURE_ROW_NOT_READY,
    HISTORICAL_NEWS_UNSUPPORTED,
    NO_STRATEGY_SELECTED,
    CryptoExecutionUnit,
    crypto_observation_directory,
    crypto_stage_ab,
    crypto_window_bars,
    replay_crypto_unit,
)
from app.historical_evaluation.dataset import DatasetSeriesKey
from app.historical_evaluation.observations import (
    iter_sealed_observations,
    read_sealed_shard,
)
from app.historical_evaluation.replay import ReplaySelection
from app.multi_strategy.analysis import StrategyAnalysisStatus
from app.multi_strategy.domain import STRATEGY_VERSIONS, StrategyFamily
from app.signals.models import Direction
from app.trading_modes.domain import TradingStyle
from app.trading_modes.features import calculate_features_v2

from .crypto_replay_helpers import persist, summary_for, volatile

_YEAR = 2022
_KEY = DatasetSeriesKey("BTCUSDT", "H1")
_W = crypto_window_bars("H1")
_SELECTION = ReplaySelection(
    style=TradingStyle.SCALPING, requested_strategy=StrategyFamily.AUTO
)


def _unit(**overrides) -> CryptoExecutionUnit:
    return CryptoExecutionUnit(
        **{
            "dataset_hash": "f" * 64,
            "symbol": _KEY.symbol,
            "timeframe": _KEY.timeframe,
            "year": _YEAR,
            "selection": _SELECTION,
            **overrides,
        }
    )


def _zeroed(candles: list, index: int) -> list:
    """Replace one candle's volume with a genuine exchange zero.

    Everything else about the candle is left exactly as observed: this is
    what a no-trade minute looks like, not corruption.
    """
    out = list(candles)
    out[index] = out[index].model_copy(
        update={"volume": Decimal("0"), "quote_volume": Decimal("0")}
    )
    return out


# -- the mechanism, on the exact field production reported -----------------


def test_a_zero_volume_predecessor_makes_only_volume_change_1_undefined() -> None:
    """The proven cause, isolated: nothing else about the row is missing."""
    candles = _zeroed(volatile(_W + 2), _W - 2)
    rows = calculate_features_v2(candles[:_W])
    latest = rows[-1]
    # The decision row's *predecessor* is the no-trade candle, which is what
    # leaves `volume_t / volume_(t-1) - 1` undefined.
    assert candles[_W - 2].volume == Decimal("0")
    assert candles[_W - 1].volume != Decimal("0")
    assert latest.open_time == candles[_W - 1].open_time
    assert latest.is_ready is False
    assert [f for f in READINESS_FIELDS if getattr(latest, f) is None] == [
        "volume_change_1"
    ]


def test_an_ordinary_window_is_still_ready() -> None:
    rows = calculate_features_v2(volatile(_W + 2)[:_W])
    assert rows[-1].is_ready is True
    assert [f for f in READINESS_FIELDS if getattr(rows[-1], f) is None] == []


# -- the contract disposition ----------------------------------------------


def test_stage_a_records_analysis_unavailable_rather_than_raising() -> None:
    candles = _zeroed(volatile(_W + 2), _W - 2)
    decision = crypto_stage_ab(
        candles[:_W], selection=_SELECTION, next_candle=candles[_W]
    )
    assert decision.analysis_status == StrategyAnalysisStatus.UNAVAILABLE.value
    assert decision.unavailable_reason == HISTORICAL_FEATURE_ROW_NOT_READY
    assert decision.decision_class is DecisionClass.ANALYSIS_UNAVAILABLE


def test_nothing_downstream_of_stage_a_is_fabricated() -> None:
    candles = _zeroed(volatile(_W + 2), _W - 2)
    decision = crypto_stage_ab(
        candles[:_W], selection=_SELECTION, next_candle=candles[_W]
    )
    # No selected family: AUTO never routed, so nothing claims it did.
    assert decision.selected_strategy is None
    assert decision.router_version is None
    # No direction, no strength, no risk geometry, no target, no expiry.
    assert decision.direction is None
    assert decision.signal_strength is None
    assert decision.entry is None and decision.stop is None
    assert decision.targets == ()
    assert decision.expires_at is None
    assert decision.risk_reasons == ()
    assert decision.is_actionable is False


def test_the_next_bar_reference_is_reported_honestly_either_way() -> None:
    """Whether the next candle existed is a separate question from Stage A."""
    candles = _zeroed(volatile(_W + 2), _W - 2)
    with_next = crypto_stage_ab(
        candles[:_W], selection=_SELECTION, next_candle=candles[_W]
    )
    assert with_next.has_reference is True
    assert with_next.entry_time == candles[_W].open_time
    # And at a genuine gap or series end there is still no substitute.
    without = crypto_stage_ab(candles[:_W], selection=_SELECTION, next_candle=None)
    assert without.has_reference is False
    assert without.entry_time is None
    assert without.decision_class is DecisionClass.ANALYSIS_UNAVAILABLE


def test_the_sentinel_is_not_a_strategy_family() -> None:
    assert NO_STRATEGY_SELECTED not in {family.value for family in StrategyFamily}
    assert NO_STRATEGY_SELECTED not in {
        family.value for family in STRATEGY_VERSIONS
    }


# -- the production shape, end to end --------------------------------------


def test_the_replay_does_not_abort_and_accounting_reconciles(
    tmp_path: Path,
) -> None:
    """`require_reconciled` runs inside `replay_crypto_unit`, so completing
    at all proves every accepted equation held."""
    candles = _zeroed(volatile(_W + 8), _W + 1)
    persist(tmp_path, _KEY, candles)
    aggregate, sealed = replay_crypto_unit(
        tmp_path,
        _unit(),
        summary=summary_for(_KEY, candles),
        observation_root=tmp_path / "obs",
    )
    assert sealed is not None
    totals = aggregate.totals
    assert totals["analysis_unavailable"] >= 1
    assert (
        totals["analysis_unavailable"] + totals["analysis_available"]
        == aggregate.slots["total_candidate_opportunities"]
    )
    assert (
        totals["strategy_no_trade"] + totals["strategy_directional"]
        == totals["analysis_available"]
    )


def test_the_unavailable_candidate_is_recorded_in_the_sealed_stream(
    tmp_path: Path,
) -> None:
    candles = _zeroed(volatile(_W + 8), _W + 1)
    persist(tmp_path, _KEY, candles)
    _, sealed = replay_crypto_unit(
        tmp_path,
        _unit(),
        summary=summary_for(_KEY, candles),
        observation_root=tmp_path / "obs",
    )
    assert sealed is not None
    rows = list(iter_sealed_observations(sealed))
    unavailable = [
        row for row in rows if row.decision_class is DecisionClass.ANALYSIS_UNAVAILABLE
    ]
    assert unavailable, "the zero-volume candidate must appear in the stream"
    row = unavailable[0]
    assert row.analysis_status == StrategyAnalysisStatus.UNAVAILABLE.value
    assert row.outcome_ineligible_reason == DecisionClass.ANALYSIS_UNAVAILABLE.value
    assert row.selected_strategy == NO_STRATEGY_SELECTED
    assert row.direction == Direction.NO_TRADE.value
    assert row.target_states == {}
    assert row.expires_at is None
    # It is a candidate, not a warm-up exclusion.
    assert row.analysis_candle_key
    # And the row round-trips through the canonical payload unchanged.
    from app.historical_evaluation.aggregation import Observation

    assert Observation.from_payload(row.payload()) == row


def test_an_ordinary_candidate_is_unchanged_by_the_fix(tmp_path: Path) -> None:
    """The ready path must be byte-identical to before."""
    candles = volatile(_W + 8)
    persist(tmp_path, _KEY, candles)
    _, sealed = replay_crypto_unit(
        tmp_path,
        _unit(),
        summary=summary_for(_KEY, candles),
        observation_root=tmp_path / "obs",
    )
    assert sealed is not None
    rows = list(iter_sealed_observations(sealed))
    assert rows
    for row in rows:
        assert row.analysis_status == StrategyAnalysisStatus.AVAILABLE.value
        assert row.decision_class is not DecisionClass.ANALYSIS_UNAVAILABLE
        assert row.selected_strategy != NO_STRATEGY_SELECTED
        assert row.selected_strategy in {f.value for f in StrategyFamily}
        assert row.selected_strategy != StrategyFamily.AUTO.value


def test_a_candidate_before_a_genuine_gap_still_has_no_substitute_reference(
    tmp_path: Path,
) -> None:
    """The zero-volume disposition must not disturb gap semantics.

    The pre-gap candidate's volume is zeroed *and* the next on-grid candle
    is absent: it must be ANALYSIS_UNAVAILABLE with no reference, no later
    candle promoted, and the post-gap segment must re-warm from scratch.
    """
    from .crypto_replay_helpers import step

    first = volatile(_W + 3)
    # One absent on-grid candle, then a fresh contiguous segment.
    second = volatile(_W + 3, first_index=_W + 4, base=1400)
    # The pre-gap candidate's predecessor is the no-trade candle, so that
    # candidate is ANALYSIS_UNAVAILABLE *and* has no next on-grid candle.
    candles = _zeroed(first, _W + 1) + second
    missing = first[-1].open_time + step("H1")
    assert all(c.open_time != missing for c in candles)
    persist(tmp_path, _KEY, candles)

    aggregate, sealed = replay_crypto_unit(
        tmp_path,
        _unit(),
        summary=summary_for(_KEY, candles, segments=2),
        observation_root=tmp_path / "obs",
    )
    assert sealed is not None
    rows = list(iter_sealed_observations(sealed))
    pre_gap = [row for row in rows if row.analysis_candle_key.startswith(
        first[-1].open_time.strftime("%Y-%m-%dT%H:%M:%S")
    )]
    assert len(pre_gap) == 1
    assert pre_gap[0].entry_time is None, "no later candle may be substituted"
    # The second segment re-warms: its first candidates are warm-up excluded.
    assert aggregate.slots["warmup_excluded_gap"] > 0
    assert (
        aggregate.totals["analysis_unavailable"]
        + aggregate.totals["analysis_available"]
        == aggregate.slots["total_candidate_opportunities"]
    )


def test_a_whole_zero_volume_run_does_not_abort_the_unit(tmp_path: Path) -> None:
    """The real shape: a run of consecutive no-trade candles, not just one."""
    candles = volatile(_W + 20)
    for index in range(_W - 1, _W + 9):
        candles = _zeroed(candles, index)
    persist(tmp_path, _KEY, candles)
    aggregate, sealed = replay_crypto_unit(
        tmp_path,
        _unit(),
        summary=summary_for(_KEY, candles),
        observation_root=tmp_path / "obs",
    )
    assert sealed is not None
    assert aggregate.totals["analysis_unavailable"] >= 9
    assert read_sealed_shard(
        crypto_observation_directory(tmp_path / "obs", _unit()), _YEAR
    ) is not None


def test_the_unit_still_refuses_when_nothing_is_replayable(tmp_path: Path) -> None:
    """The fix must not turn a genuinely empty unit into a silent success."""
    from app.historical_evaluation.crypto_replay import CryptoReplayError

    candles = volatile(_W - 5)
    persist(tmp_path, _KEY, candles)
    with pytest.raises(CryptoReplayError, match="no replayable candidate"):
        replay_crypto_unit(
            tmp_path, _unit(), summary=summary_for(_KEY, candles)
        )


def test_the_evaluation_version_moved_so_old_units_cannot_resume() -> None:
    """v0.3 aborted the shard; v0.4 records the candidate. Different contract."""
    from app.historical_evaluation.aggregation import MULTI_MARKET_EVALUATION_VERSION
    from app.historical_evaluation.crypto_replay import crypto_observation_identity

    assert MULTI_MARKET_EVALUATION_VERSION == "historical-evaluation-v0.4"
    identity = crypto_observation_identity(
        _unit(), summary_for(_KEY, volatile(_W + 2))
    )
    assert identity["multi_market_evaluation_version"] == (
        MULTI_MARKET_EVALUATION_VERSION
    )
    assert "v0.3" not in identity["multi_market_evaluation_version"]


# -- manual NEWS keeps precedence over the unready-row disposition ---------

_MANUAL_NEWS = ReplaySelection(
    style=TradingStyle.SCALPING, requested_strategy=StrategyFamily.NEWS
)
_MANUAL_TECHNICAL = ReplaySelection(
    style=TradingStyle.SCALPING, requested_strategy=StrategyFamily.TREND_FOLLOWING
)


def test_manual_news_on_an_unready_row_stays_news_unsupported() -> None:
    """The accepted NEWS disposition does not depend on features at all.

    A historical NEWS request is unsupported whatever the feature engine
    would have said, and that answer was accepted long before this error was
    caught here. Reporting it as a generic unready row would regress it and
    lose the one honest fact about the candidate -- that NEWS was the family
    under evaluation.
    """
    candles = _zeroed(volatile(_W + 2), _W - 2)
    decision = crypto_stage_ab(
        candles[:_W], selection=_MANUAL_NEWS, next_candle=candles[_W]
    )
    assert decision.analysis_status == StrategyAnalysisStatus.UNAVAILABLE.value
    assert decision.unavailable_reason == HISTORICAL_NEWS_UNSUPPORTED
    assert decision.selected_strategy is StrategyFamily.NEWS
    assert decision.decision_class is DecisionClass.HISTORICAL_NEWS_UNSUPPORTED
    # Still nothing downstream of Stage A, and no router ran.
    assert decision.router_version is None
    assert decision.direction is None
    assert decision.signal_strength is None
    assert decision.entry is None and decision.stop is None
    assert decision.targets == ()
    assert decision.expires_at is None
    assert decision.risk_reasons == ()
    assert decision.is_actionable is False
    # The NEXT_BAR_OPEN fact is reported exactly as the generic path does.
    assert decision.has_reference is True
    assert decision.entry_time == candles[_W].open_time


def test_manual_news_on_an_unready_row_with_no_next_candle() -> None:
    candles = _zeroed(volatile(_W + 2), _W - 2)
    decision = crypto_stage_ab(
        candles[:_W], selection=_MANUAL_NEWS, next_candle=None
    )
    assert decision.decision_class is DecisionClass.HISTORICAL_NEWS_UNSUPPORTED
    assert decision.selected_strategy is StrategyFamily.NEWS
    assert decision.has_reference is False
    assert decision.entry_time is None


def test_auto_on_the_same_shape_is_still_generic_unavailable() -> None:
    candles = _zeroed(volatile(_W + 2), _W - 2)
    decision = crypto_stage_ab(
        candles[:_W], selection=_SELECTION, next_candle=candles[_W]
    )
    assert _SELECTION.requested_strategy is StrategyFamily.AUTO
    assert decision.unavailable_reason == HISTORICAL_FEATURE_ROW_NOT_READY
    assert decision.selected_strategy is None
    assert decision.decision_class is DecisionClass.ANALYSIS_UNAVAILABLE


def test_a_manual_technical_family_on_the_same_shape_fabricates_nothing() -> None:
    candles = _zeroed(volatile(_W + 2), _W - 2)
    decision = crypto_stage_ab(
        candles[:_W], selection=_MANUAL_TECHNICAL, next_candle=candles[_W]
    )
    assert decision.unavailable_reason == HISTORICAL_FEATURE_ROW_NOT_READY
    # The requested family is recorded, but nothing claims it was selected.
    assert decision.requested_strategy is StrategyFamily.TREND_FOLLOWING
    assert decision.selected_strategy is None
    assert decision.decision_class is DecisionClass.ANALYSIS_UNAVAILABLE


def _news_unit() -> CryptoExecutionUnit:
    return _unit(selection=_MANUAL_NEWS)


def test_the_news_intersection_replays_and_reconciles(tmp_path: Path) -> None:
    """The real production intersection: NEWS over zero-volume candles.

    Every requested family runs over the same candles, so this combination
    genuinely exists in the production universe.
    """
    candles = _zeroed(volatile(_W + 8), _W + 1)
    persist(tmp_path, _KEY, candles)
    aggregate, sealed = replay_crypto_unit(
        tmp_path,
        _news_unit(),
        summary=summary_for(_KEY, candles),
        observation_root=tmp_path / "obs-news",
    )
    assert sealed is not None
    totals = aggregate.totals
    # Every NEWS candidate is unsupported, and the unready one is too --
    # counted once, under the NEWS disposition.
    assert totals["historical_news_unsupported"] >= 1
    assert totals["analysis_unavailable"] == totals["historical_news_unsupported"]
    assert totals["strategy_no_trade"] == 0
    assert totals["outcome_eligible"] == 0
    # The candidate stays in the denominator.
    assert (
        totals["analysis_unavailable"] + totals["analysis_available"]
        == aggregate.slots["total_candidate_opportunities"]
    )
    assert (
        totals["strategy_no_trade"] + totals["strategy_directional"]
        == totals["analysis_available"]
    )

    rows = list(iter_sealed_observations(sealed))
    assert rows
    for row in rows:
        assert row.decision_class is DecisionClass.HISTORICAL_NEWS_UNSUPPORTED
        assert row.selected_strategy == StrategyFamily.NEWS.value
        assert row.selected_strategy != NO_STRATEGY_SELECTED
        assert row.requested_strategy == StrategyFamily.NEWS.value
        assert row.analysis_status == StrategyAnalysisStatus.UNAVAILABLE.value
        assert row.direction == Direction.NO_TRADE.value
        assert row.target_states == {}
        assert row.expires_at is None


def test_ordinary_manual_news_on_ready_rows_is_unchanged(tmp_path: Path) -> None:
    """The accepted disposition with no zero-volume candle anywhere."""
    candles = volatile(_W + 8)
    persist(tmp_path, _KEY, candles)
    aggregate, sealed = replay_crypto_unit(
        tmp_path,
        _news_unit(),
        summary=summary_for(_KEY, candles),
        observation_root=tmp_path / "obs-ready-news",
    )
    assert sealed is not None
    assert aggregate.totals["historical_news_unsupported"] == 9
    assert aggregate.totals["analysis_unavailable"] == 9
    assert aggregate.totals["strategy_no_trade"] == 0
    rows = list(iter_sealed_observations(sealed))
    assert len(rows) == 9
    for row in rows:
        assert row.selected_strategy == StrategyFamily.NEWS.value
        assert row.decision_class is DecisionClass.HISTORICAL_NEWS_UNSUPPORTED
