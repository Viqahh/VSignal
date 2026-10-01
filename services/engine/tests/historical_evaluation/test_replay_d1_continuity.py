"""A10B4 v0.3 -- the production-discovered FX D1 continuity correction.

The authorized production run stopped on its very first unit with
``AUDUSD/D1: no replayable decision in 2022``. The cause was a conflation:
the replay asked the *dataset completeness* question ("could Twelve Data
have labelled a bar on this calendar date?", which for FX D1 is every date
including Saturdays) when it needed the *replay continuity* question ("does
absence here break causal feature continuity?", for which an absent weekend
is a closure). Every absent FX D1 weekend therefore reset the 60-bar feature
window, leaving segments of five or six bars that can never warm up.

These tests are the regression, written against the real semantics. The
sealed dataset, its session-policy version and its hashes are deliberately
untouched -- `test_cross_asset_dataset_v02.py` guards those and must keep
passing unchanged.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest

from app.historical_evaluation.cross_asset_dataset import (
    SESSION_POLICY_VERSION,
    CrossAssetSeriesKey,
    is_expected_session_key,
)
from app.historical_evaluation.replay import (
    REPLAY_CONTRACT_VERSION,
    REPLAY_WINDOW_BARS,
    ReplaySelection,
    fixture_dataset_identity,
    is_replay_expected_key,
    is_segment_boundary,
    iter_shard_decisions,
    replay_continuity,
)
from app.historical_evaluation.sessions import (
    HISTORICAL_SESSION_POLICY_VERSION,
    SessionExpectation,
    SessionFamily,
    historical_session_expectation,
)
from app.multi_strategy.domain import StrategyFamily
from app.trading_modes.domain import TradingStyle

from .replay_helpers import EURUSD_D1, SPX_D1, bar, persist

_IDENTITY = fixture_dataset_identity("a10b4-d1-continuity")
_SELECTION = ReplaySelection(
    style=TradingStyle.SWING, requested_strategy=StrategyFamily.AUTO
)
_YEAR = 2022
#: 2022-01-07 is a Friday, the 8th a Saturday, the 9th a Sunday, the 10th a
#: Monday. Spelled out so a reader never has to compute a weekday.
_FRIDAY = date(2022, 1, 7)
_SATURDAY = date(2022, 1, 8)
_SUNDAY = date(2022, 1, 9)
_MONDAY = date(2022, 1, 10)
_TUESDAY = date(2022, 1, 11)
_WEDNESDAY = date(2022, 1, 12)


def _bars(key: CrossAssetSeriesKey, days: list[date]):
    return [bar(key, day, close=str(100 + index)) for index, day in enumerate(days)]


def _weekdays(count: int, *, start: date = date(2022, 1, 3)) -> list[date]:
    """``count`` consecutive Monday-to-Friday dates, weekends absent.

    Exactly the shape of the sealed FX D1 series: weekend dates are simply
    not there, which under the dataset contract is a recorded completeness
    gap and under replay continuity is a market closure.
    """
    out: list[date] = []
    current = start
    while len(out) < count:
        if current.weekday() < 5:
            out.append(current)
        current += timedelta(days=1)
    return out


# -- the two questions are now distinct ------------------------------------


def test_the_dataset_predicate_is_unchanged_for_fx_d1() -> None:
    """The B3C completeness contract stays calendar-day conservative."""
    key = CrossAssetSeriesKey("EURUSD", "D1")
    for day in (_FRIDAY, _SATURDAY, _SUNDAY, _MONDAY):
        assert is_expected_session_key(key, day) is True


def test_replay_continuity_treats_an_absent_fx_weekend_as_a_closure() -> None:
    key = CrossAssetSeriesKey("EURUSD", "D1")
    assert is_replay_expected_key(key, _FRIDAY) is True
    assert is_replay_expected_key(key, _SATURDAY) is False
    assert is_replay_expected_key(key, _SUNDAY) is False
    assert is_replay_expected_key(key, _MONDAY) is True


def test_the_weekend_answer_comes_from_the_accepted_session_authority() -> None:
    """No second weekend table: the generic OTC D1 authority decides."""
    key = CrossAssetSeriesKey("EURUSD", "D1")
    for day in (_FRIDAY, _SATURDAY, _SUNDAY, _MONDAY, _TUESDAY):
        expected = (
            historical_session_expectation(
                family=SessionFamily.OTC_WEEKDAY, timeframe="D1", key=day
            )
            is SessionExpectation.EXPECTED_BAR
        )
        assert is_replay_expected_key(key, day) is expected


def test_index_d1_continuity_is_identical_to_its_dataset_predicate() -> None:
    key = CrossAssetSeriesKey("SPX", "D1")
    for day in (_FRIDAY, _SATURDAY, _SUNDAY, _MONDAY, date(2022, 1, 17)):
        assert is_replay_expected_key(key, day) == is_expected_session_key(key, day)


@pytest.mark.parametrize("timeframe", ["M1", "M5", "M15", "M30", "H1"])
def test_intraday_continuity_is_unchanged(timeframe: str) -> None:
    from datetime import UTC, datetime

    key = CrossAssetSeriesKey("EURUSD", timeframe)
    start = datetime(2022, 1, 7, 12, tzinfo=UTC)
    for step in range(0, 96):
        candidate = start + step * key.interval
        assert is_replay_expected_key(key, candidate) == is_expected_session_key(
            key, candidate
        )


# -- continuity across a weekend -------------------------------------------


def test_friday_to_monday_skips_the_weekend_without_a_boundary() -> None:
    bars = _bars(EURUSD_D1, [_FRIDAY, _MONDAY])
    assert replay_continuity(EURUSD_D1, _FRIDAY, bars[1]) == 2
    assert is_segment_boundary(EURUSD_D1, _FRIDAY, bars[1]) is False


def test_a_genuine_observed_saturday_bar_is_kept_as_the_next_reference() -> None:
    """Load-bearing: an absent weekend is a closure, an observed one is data.

    Twelve Data FX D1 really does emit Saturday-labelled bars. One that is
    present in the sealed series is observed market evidence and must be
    used as the next bar, never rejected for being weekend-labelled.
    """
    bars = _bars(EURUSD_D1, [_FRIDAY, _SATURDAY])
    assert replay_continuity(EURUSD_D1, _FRIDAY, bars[1]) == 0
    assert is_segment_boundary(EURUSD_D1, _FRIDAY, bars[1]) is False
    # And a Saturday followed by Monday still skips only the Sunday.
    onward = _bars(EURUSD_D1, [_SATURDAY, _MONDAY])
    assert replay_continuity(EURUSD_D1, _SATURDAY, onward[1]) == 1


def test_a_missing_weekday_is_still_a_genuine_replay_gap() -> None:
    bars = _bars(EURUSD_D1, [_MONDAY, _WEDNESDAY])
    assert replay_continuity(EURUSD_D1, _MONDAY, bars[1]) is None
    assert is_segment_boundary(EURUSD_D1, _MONDAY, bars[1]) is True


def test_a_missing_weekday_is_never_bridged_to_the_next_observed_bar(
    tmp_path: Path,
) -> None:
    """The pre-gap candidate is REFERENCE_ENTRY_UNAVAILABLE, not re-pointed."""
    days = _weekdays(REPLAY_WINDOW_BARS + 2)
    missing = days.pop(REPLAY_WINDOW_BARS)  # a weekday, genuinely absent
    assert missing.weekday() < 5
    persist(tmp_path, EURUSD_D1, _bars(EURUSD_D1, days))
    decisions = list(
        iter_shard_decisions(
            EURUSD_D1,
            _series(tmp_path, EURUSD_D1),
            selection=_SELECTION,
            year=_YEAR,
        )
    )
    assert decisions, "the fixture must warm up before the gap"
    pre_gap = decisions[0]
    assert pre_gap.decision_key == days[REPLAY_WINDOW_BARS - 1].isoformat()
    assert pre_gap.has_reference is False
    assert pre_gap.entry_reference_key is None


def _series(root: Path, key: CrossAssetSeriesKey):
    from app.historical_evaluation.cross_asset_dataset import iter_cross_asset_series

    return iter_cross_asset_series(root, key)


# -- the production regression itself --------------------------------------


def test_weekday_only_fx_d1_warms_up_across_many_weekends(tmp_path: Path) -> None:
    """The exact shape that produced zero candidates under v0.2.

    Sixty-five weekday observations span thirteen weekends. Under the old
    contract each absent Saturday and Sunday reset the window, so the
    longest segment was five bars and no candidate ever existed. Under v0.3
    the weekends are closures, history is continuous, and the first
    candidate appears exactly when the accepted 60-observation window is
    genuinely satisfied.
    """
    days = _weekdays(REPLAY_WINDOW_BARS + 5)
    weekends = sum(
        1
        for offset in range((days[-1] - days[0]).days + 1)
        if (days[0] + timedelta(days=offset)).weekday() == 5
    )
    assert weekends >= 12, "the fixture must genuinely span many weekends"
    persist(tmp_path, EURUSD_D1, _bars(EURUSD_D1, days))

    boundaries = 0
    previous = None
    for item in _series(tmp_path, EURUSD_D1):
        if previous is not None and is_segment_boundary(EURUSD_D1, previous, item):
            boundaries += 1
        previous = item.key
    assert boundaries == 0, "an absent weekend must not break a segment"

    decisions = list(
        iter_shard_decisions(
            EURUSD_D1, _series(tmp_path, EURUSD_D1), selection=_SELECTION, year=_YEAR
        )
    )
    assert len(decisions) == len(days) - REPLAY_WINDOW_BARS + 1
    # The first decision is the Nth observation, not the Nth calendar day.
    assert decisions[0].decision_key == days[REPLAY_WINDOW_BARS - 1].isoformat()


def test_index_d1_still_warms_up_unchanged(tmp_path: Path) -> None:
    """The control: SPX/DJI never had the defect and must not change."""
    days: list[date] = []
    current = date(2022, 1, 3)
    while len(days) < REPLAY_WINDOW_BARS + 3:
        if is_expected_session_key(SPX_D1, current):
            days.append(current)
        current += timedelta(days=1)
    persist(tmp_path, SPX_D1, _bars(SPX_D1, days))
    decisions = list(
        iter_shard_decisions(
            SPX_D1, _series(tmp_path, SPX_D1), selection=_SELECTION, year=_YEAR
        )
    )
    assert len(decisions) == len(days) - REPLAY_WINDOW_BARS + 1


# -- versioning ------------------------------------------------------------


def test_the_correction_bumped_the_replay_contract_and_nothing_else() -> None:
    assert REPLAY_CONTRACT_VERSION == "a10b4-multi-market-replay-core-v0.3"
    # Dataset semantics are untouched: same sealed session policy version.
    assert SESSION_POLICY_VERSION == "a10-cross-asset-session-policy-v0.2"
    assert HISTORICAL_SESSION_POLICY_VERSION == "a10-cross-asset-session-policy-v0.2"


def test_an_old_contract_checkpoint_cannot_resume() -> None:
    """The version binding does the invalidation; nothing migrates."""
    from app.historical_evaluation.replay import ReplayShard, reproducibility_inputs

    shard = ReplayShard(
        composite_hash=_IDENTITY.composite_hash,
        instrument="EURUSD",
        timeframe="D1",
        year=_YEAR,
    )
    inputs = reproducibility_inputs(shard, _IDENTITY, _SELECTION, "series-hash")
    assert inputs["replay_contract_version"] == REPLAY_CONTRACT_VERSION
    assert "v0.2" not in inputs["replay_contract_version"]


# -- the structural preflight gate -----------------------------------------


def test_the_gate_reports_a_cell_year_that_can_never_decide(tmp_path: Path) -> None:
    """What the production run discovered the expensive way, measured cheaply.

    Deliberately built the pre-v0.3 way -- every calendar date present as a
    bar is NOT the failing shape, so this fixture instead omits weekdays to
    chop the series into segments shorter than the window.
    """
    from app.historical_evaluation.full_replay import cross_asset_replay_capability

    days: list[date] = []
    current = date(2022, 1, 3)
    while current.year == 2022:
        # Five weekdays on, one weekday off: every segment is at most 5 bars.
        for _ in range(5):
            if current.weekday() < 5:
                days.append(current)
            current += timedelta(days=1)
        while current.weekday() >= 5:
            days.append(current)
            current += timedelta(days=1)
        current += timedelta(days=1)  # the omitted weekday
    persist(tmp_path, EURUSD_D1, _bars(EURUSD_D1, days))
    capability = cross_asset_replay_capability(
        tmp_path, years=(2022,), cells=(EURUSD_D1,)
    )["EURUSD/D1"][2022]
    assert capability.observed_bars == sum(1 for day in days if day.year == 2022)
    assert capability.longest_segment < REPLAY_WINDOW_BARS
    assert capability.replay_gaps > 40
    assert capability.possible_decisions == 0
    assert capability.candidate_capable is False


def test_the_gate_counts_skipped_closures_separately_from_gaps(
    tmp_path: Path,
) -> None:
    from app.historical_evaluation.full_replay import cross_asset_replay_capability

    days = _weekdays(REPLAY_WINDOW_BARS + 5)
    persist(tmp_path, EURUSD_D1, _bars(EURUSD_D1, days))
    capability = cross_asset_replay_capability(
        tmp_path, years=(2022,), cells=(EURUSD_D1,)
    )["EURUSD/D1"][2022]
    assert capability.replay_gaps == 0
    assert capability.skipped_closures > 20  # the weekends, counted not ignored
    assert capability.longest_segment == len(days)
    assert capability.possible_decisions == len(days) - REPLAY_WINDOW_BARS + 1
    assert capability.candidate_capable is True


def test_a_production_plan_is_blocked_when_a_declared_cell_cannot_decide() -> None:
    from app.historical_evaluation.full_replay import (
        NOT_REPLAYABLE_BLOCKER,
        REPLAYABILITY_BLOCKER,
        CellReplayability,
        FullReplayPreflight,
    )

    dead = CellReplayability(
        observed_bars=260,
        segments=157,
        longest_segment=5,
        replay_gaps=156,
        skipped_closures=0,
        possible_decisions=0,
    )
    plan = FullReplayPreflight(
        identity=_IDENTITY,
        executions=((EURUSD_D1, _SELECTION, _YEAR),),
        years=(_YEAR,),
        replayability={"EURUSD/D1": {_YEAR: dead}},
    )
    assert NOT_REPLAYABLE_BLOCKER in plan.blockers()
    assert plan.not_replayable() == ("EURUSD/D1/2022",)
    assert plan.production_run_ready is False
    # And an unmeasured plan cannot assert the opposite.
    unmeasured = FullReplayPreflight(
        identity=_IDENTITY,
        executions=((EURUSD_D1, _SELECTION, _YEAR),),
        years=(_YEAR,),
    )
    assert REPLAYABILITY_BLOCKER in unmeasured.blockers()


def test_the_gate_needs_no_stage_a(tmp_path: Path, monkeypatch) -> None:
    """It is a decode-speed structural measurement, not a replay."""
    import app.historical_evaluation.replay as replay_module
    from app.historical_evaluation.full_replay import cross_asset_replay_capability

    def forbidden(*args, **kwargs):  # pragma: no cover - must never run
        raise AssertionError("the replayability gate must not compute Stage A")

    monkeypatch.setattr(replay_module, "stage_a", forbidden)
    persist(
        tmp_path, EURUSD_D1, _bars(EURUSD_D1, _weekdays(REPLAY_WINDOW_BARS + 5))
    )
    assert cross_asset_replay_capability(
        tmp_path, years=(2022,), cells=(EURUSD_D1,)
    )["EURUSD/D1"][2022].candidate_capable
