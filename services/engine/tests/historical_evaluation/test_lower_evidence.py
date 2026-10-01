"""A10B5 production lower-timeframe evidence cursor.

Three things are under test and nothing else: that the cursor supplies
*genuine* sealed candles for one decision's window, that it does so with one
monotonic bounded scan per series, and that every semantic judgement stays
with the accepted resolver. The resolver itself is tested in
``test_outcomes.py`` and is not re-tested here -- what is proved here is
that supplying evidence through the cursor reaches the accepted answers.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from app.historical_evaluation.aggregation import ShardAggregate
from app.historical_evaluation.cross_asset_dataset import (
    CROSS_ASSET_REPLAY_KEYS,
    CROSS_ASSET_SERIES_KEYS,
    CrossAssetSeriesKey,
)
from app.historical_evaluation.crypto_replay import (
    CRYPTO_ASSET_FAMILY,
    CRYPTO_CELLS,
    CryptoExecutionUnit,
    crypto_observation_directory,
    replay_crypto_unit,
)
from app.historical_evaluation.dataset import DatasetSeriesKey
from app.historical_evaluation.domain import (
    HISTORICAL_OUTCOME_POLICY_VERSION,
    HistoricalResolution,
    TargetState,
)
from app.historical_evaluation.errors import PersistedDatasetError
from app.historical_evaluation.full_replay import (
    CROSS_ASSET_FAMILY,
    CRYPTO_ROOT_BLOCKER,
    CRYPTO_VERIFICATION_BLOCKER,
    LOWER_EVIDENCE_AUDIT_BLOCKER,
    LOWER_EVIDENCE_BLOCKER,
    REPLAY_YEARS,
    CellReplayability,
    FullReplayError,
    FullReplayPreflight,
    VerifiedCryptoDataset,
    accepted_selections,
    aggregate_unit_path,
    observation_shard_directory,
    replay_shard_unit,
    run_full_replay,
    verified_crypto_dataset,
)
from app.historical_evaluation.lower_evidence import (
    LOWER_EVIDENCE_CURSOR_VERSION,
    FamilySource,
    LowerEvidenceAudit,
    LowerEvidenceAvailability,
    LowerEvidenceCursor,
    LowerEvidenceError,
    LowerEvidenceProvider,
    audit_lower_evidence,
    cross_asset_opener,
    crypto_opener,
    production_lower_evidence,
    sealed_lower_timeframes,
    unit_lower_evidence,
)
from app.historical_evaluation.observations import (
    iter_sealed_observations,
    read_sealed_shard,
)
from app.historical_evaluation.outcomes import (
    LOWER_TIMEFRAME_PREFERENCE,
    resolve_target_historical,
)
from app.historical_evaluation.replay import (
    ReplaySelection,
    fixture_dataset_identity,
)
from app.multi_strategy.domain import StrategyFamily
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2, TradingStyle

from .crypto_replay_helpers import persist as persist_crypto
from .crypto_replay_helpers import summary_for, volatile
from .replay_helpers import EURUSD_H1, bar, fx_hourly, persist

_IDENTITY = fixture_dataset_identity("a10b5-lower-evidence")
_YEAR = 2022
_SELECTION = ReplaySelection(
    style=TradingStyle.SWING, requested_strategy=StrategyFamily.AUTO
)
_H1_START = datetime(2022, 1, 3, tzinfo=UTC)


# -- synthetic candles for the resolver proofs -----------------------------


@dataclass(frozen=True)
class Bar:
    """The resolver's input protocol and nothing more."""

    symbol: str
    timeframe: str
    open_time: datetime
    close_time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal


def _bar(
    timeframe: str,
    open_time: datetime,
    *,
    open_: str = "100",
    high: str = "100",
    low: str = "100",
    close: str = "100",
    symbol: str = "EURUSD",
) -> Bar:
    return Bar(
        symbol=symbol,
        timeframe=timeframe,
        open_time=open_time,
        close_time=open_time + timedelta(seconds=TIMEFRAME_SECONDS_V2[timeframe]),
        open=Decimal(open_),
        high=Decimal(high),
        low=Decimal(low),
        close=Decimal(close),
    )


def _tiling(timeframe: str, start: datetime, count: int, **marks: tuple[str, str]) -> (
    list[Bar]
):
    """``count`` flat candles tiling forwards, with marked extremes.

    ``marks`` maps a stringified index to ``(high, low)``, which is how an
    exact reconstruction of a both-barrier base candle is built without
    disturbing its open or its close.
    """
    step = timedelta(seconds=TIMEFRAME_SECONDS_V2[timeframe])
    out = []
    for index in range(count):
        high, low = marks.get(f"i{index}", ("100", "100"))
        out.append(_bar(timeframe, start + index * step, high=high, low=low))
    return out


class _Opener:
    """An instrumented opener: counts opens and candles actually read."""

    def __init__(self, series: dict[tuple[str, str], list[Bar]]) -> None:
        self.series = series
        self.opens: list[tuple[str, str]] = []
        self.reads: dict[tuple[str, str], int] = {}

    def __call__(self, instrument: str, timeframe: str) -> Iterator[Bar]:
        self.opens.append((instrument, timeframe))

        def stream() -> Iterator[Bar]:
            for candle in self.series[(instrument, timeframe)]:
                self.reads[(instrument, timeframe)] = (
                    self.reads.get((instrument, timeframe), 0) + 1
                )
                yield candle

        return stream()


def _counted(opener):
    """Wrap a *real* reader so the same mechanics can be proved on it."""
    stats = {"opens": 0, "reads": 0}

    def wrapped(instrument: str, timeframe: str):
        stats["opens"] += 1

        def stream():
            for candle in opener(instrument, timeframe):
                stats["reads"] += 1
                yield candle

        return stream()

    return wrapped, stats


# -- availability ----------------------------------------------------------


def test_the_policy_order_is_filtered_never_reordered() -> None:
    assert sealed_lower_timeframes("H1", {"M5", "M1", "M30"}) == ("M1", "M5", "M30")
    assert sealed_lower_timeframes("M1", {"M1", "M5"}) == ()


def _cross_audit() -> LowerEvidenceAudit:
    """The real 31-cell universe, audited with an always-openable reader."""
    cells = tuple((key.instrument, key.timeframe) for key in CROSS_ASSET_SERIES_KEYS)
    return audit_lower_evidence(
        {CROSS_ASSET_FAMILY: FamilySource(lambda i, t: iter(()), cells)}
    )


def test_cross_asset_lower_availability_is_exactly_the_sealed_subset() -> None:
    audit = _cross_audit()
    fx = audit.availability_for(CROSS_ASSET_FAMILY, "EURUSD", "D1")
    # H4 is accepted by policy but deliberately excluded from the dataset.
    assert fx.accepted == ("M1", "M5", "M15", "M30", "H1", "H4")
    assert fx.sealed == ("M1", "M5", "M15", "M30", "H1")
    assert fx.unsealed == ("H4",)
    assert audit.availability_for(CROSS_ASSET_FAMILY, "EURUSD", "H1").sealed == (
        "M1",
        "M5",
        "M15",
        "M30",
    )
    # XAUUSD has no sealed D1, so H1 is its coarsest base.
    assert audit.availability_for(CROSS_ASSET_FAMILY, "XAUUSD", "H1").sealed == (
        "M1",
        "M5",
        "M15",
        "M30",
    )


def test_no_lower_timeframe_by_policy_is_not_the_same_as_not_sealed() -> None:
    audit = _cross_audit()
    base_m1 = audit.availability_for(CROSS_ASSET_FAMILY, "EURUSD", "M1")
    assert base_m1.accepted == () and base_m1.sealed == () and base_m1.unsealed == ()
    for index in ("SPX", "DJI"):
        cell = audit.availability_for(CROSS_ASSET_FAMILY, index, "D1")
        assert cell.accepted  # the policy would accept finer evidence
        assert cell.sealed == ()  # the sealed universe provides none
        assert cell.unsealed == cell.accepted
    assert audit.passes  # neither case is a blocker


def test_crypto_lower_availability_covers_all_seven_timeframes() -> None:
    cells = tuple((key.symbol, key.timeframe) for key in CRYPTO_CELLS)
    audit = audit_lower_evidence(
        {CRYPTO_ASSET_FAMILY: FamilySource(lambda i, t: iter(()), cells)}
    )
    assert audit.availability_for(CRYPTO_ASSET_FAMILY, "BTCUSDT", "D1").sealed == (
        "M1",
        "M5",
        "M15",
        "M30",
        "H1",
        "H4",
    )
    assert audit.availability_for(CRYPTO_ASSET_FAMILY, "BTCUSDT", "H4").sealed == (
        "M1",
        "M5",
        "M15",
        "M30",
        "H1",
    )
    assert audit.availability_for(CRYPTO_ASSET_FAMILY, "SOLUSDT", "M1").sealed == ()
    assert audit.passes
    assert len(audit.cells) == 28


def test_an_unopenable_sealed_lower_series_fails_the_audit() -> None:
    def broken(instrument: str, timeframe: str):
        if timeframe == "M5":
            raise OSError("unreadable")
        return iter(())

    audit = audit_lower_evidence(
        {
            CROSS_ASSET_FAMILY: FamilySource(
                broken, (("EURUSD", "M1"), ("EURUSD", "M5"), ("EURUSD", "M15"))
            )
        }
    )
    assert not audit.passes
    assert audit.unopenable == (f"{CROSS_ASSET_FAMILY}/EURUSD/M5",)


def test_the_availability_digest_binds_the_map_not_the_paths(tmp_path: Path) -> None:
    first = _cross_audit()
    second = _cross_audit()
    assert first.digest() == second.digest()
    narrowed = audit_lower_evidence(
        {
            CROSS_ASSET_FAMILY: FamilySource(
                lambda i, t: iter(()), (("EURUSD", "M1"), ("EURUSD", "M5"))
            )
        }
    )
    assert narrowed.digest() != first.digest()
    assert str(tmp_path) not in json.dumps(first.summary())


def test_the_binding_names_the_policy_rather_than_copying_the_map() -> None:
    binding = unit_lower_evidence("H1", None)
    assert binding["lower_evidence_cursor_version"] is None
    assert binding["preference_policy_version"] == HISTORICAL_OUTCOME_POLICY_VERSION
    assert binding["accepted_lower_timeframes"] == ["M1", "M5", "M15", "M30"]
    assert binding["supplied_lower_timeframes"] == []
    cursor = LowerEvidenceCursor(_Opener({}), "EURUSD", "H1", ("M1", "M5"))
    bound = unit_lower_evidence("H1", cursor)
    assert bound["lower_evidence_cursor_version"] == LOWER_EVIDENCE_CURSOR_VERSION
    assert bound["supplied_lower_timeframes"] == ["M1", "M5"]


# -- cursor mechanics ------------------------------------------------------


def _long_m1(count: int) -> list[Bar]:
    return _tiling("M1", _H1_START, count)


def test_one_monotonic_scan_per_series_for_the_whole_execution_unit() -> None:
    opener = _Opener(
        {
            ("EURUSD", "M1"): _long_m1(700),
            ("EURUSD", "M5"): _tiling("M5", _H1_START, 140),
        }
    )
    cursor = LowerEvidenceCursor(opener, "EURUSD", "H1", ("M1", "M5"))
    # Ten chronological decisions, each with a one-hour horizon.
    for index in range(10):
        entry = _H1_START + timedelta(hours=index)
        evidence = cursor(entry, entry + timedelta(hours=1))
        assert evidence is not None
        assert len(evidence["M1"]) == 60
        assert len(evidence["M5"]) == 12
    assert opener.opens == [("EURUSD", "M1"), ("EURUSD", "M5")]
    # Every candle was read exactly once: no restart, no re-read.
    assert opener.reads[("EURUSD", "M1")] == 601
    assert opener.reads[("EURUSD", "M5")] == 121


def test_the_retained_buffer_is_bounded_by_the_request_window() -> None:
    opener = _Opener({("EURUSD", "M1"): _long_m1(5000)})
    cursor = LowerEvidenceCursor(opener, "EURUSD", "H1", ("M1",))
    for index in range(60):
        entry = _H1_START + timedelta(hours=index)
        cursor(entry, entry + timedelta(hours=1))
        # One hour of M1 plus the single lookahead candle, whatever the
        # series length -- no full series, and no M1 year, is retained.
        assert cursor.buffered <= 61
    assert opener.reads[("EURUSD", "M1")] < 5000


def test_stale_candles_are_evicted_rather_than_accumulated() -> None:
    opener = _Opener({("EURUSD", "M1"): _long_m1(600)})
    cursor = LowerEvidenceCursor(opener, "EURUSD", "H1", ("M1",))
    cursor(_H1_START, _H1_START + timedelta(hours=1))
    assert cursor.buffered == 61
    far = _H1_START + timedelta(hours=9)
    window = cursor(far, far + timedelta(minutes=10))
    assert window is not None
    assert all(candle.open_time >= far for candle in window["M1"])
    assert cursor.buffered <= 11


def test_the_window_is_exactly_the_requested_interval() -> None:
    opener = _Opener({("EURUSD", "M1"): _long_m1(600)})
    cursor = LowerEvidenceCursor(opener, "EURUSD", "H1", ("M1",))
    start = _H1_START + timedelta(hours=2)
    window = cursor(start, start + timedelta(minutes=30))
    assert window is not None
    assert [candle.open_time for candle in window["M1"]] == [
        start + timedelta(minutes=offset) for offset in range(30)
    ]


def test_a_gap_in_the_lower_series_stays_a_gap() -> None:
    """No fill, no interpolation, no invented session bar."""
    candles = _long_m1(600)
    holed = candles[:20] + candles[25:]
    opener = _Opener({("EURUSD", "M1"): holed})
    cursor = LowerEvidenceCursor(opener, "EURUSD", "H1", ("M1",))
    window = cursor(_H1_START, _H1_START + timedelta(hours=1))
    assert window is not None
    assert len(window["M1"]) == 55
    stamps = [candle.open_time for candle in window["M1"]]
    assert _H1_START + timedelta(minutes=20) not in stamps


def test_a_cell_with_no_sealed_lower_series_supplies_nothing() -> None:
    cursor = LowerEvidenceCursor(_Opener({}), "SPX", "D1", ())
    assert cursor.supplied == ()
    assert cursor(_H1_START, _H1_START + timedelta(days=1)) is None


def test_a_miswired_cursor_is_an_error_not_a_lost_resolution() -> None:
    cursor = LowerEvidenceCursor(_Opener({}), "EURUSD", "H1", ())
    cursor.require_for("EURUSD", "H1")
    with pytest.raises(LowerEvidenceError, match="was given to"):
        cursor.require_for("GBPUSD", "H1")


# -- the same mechanics on both real readers -------------------------------


def test_the_real_cross_asset_reader_opens_once_and_stays_bounded(
    tmp_path: Path,
) -> None:
    key = CrossAssetSeriesKey("EURUSD", "M1")
    persist(
        tmp_path,
        key,
        [
            bar(key, _H1_START + timedelta(minutes=index), close=str(100 + index % 5))
            for index in range(600)
        ],
    )
    opener, stats = _counted(cross_asset_opener(tmp_path))
    cursor = LowerEvidenceCursor(opener, "EURUSD", "H1", ("M1",))
    for index in range(8):
        entry = _H1_START + timedelta(hours=index)
        window = cursor(entry, entry + timedelta(hours=1))
        assert window is not None and len(window["M1"]) == 60
        assert cursor.buffered <= 61
    assert stats["opens"] == 1
    assert stats["reads"] == 481


def test_the_real_crypto_reader_opens_once_and_stays_bounded(tmp_path: Path) -> None:
    key = DatasetSeriesKey("BTCUSDT", "M1")
    persist_crypto(tmp_path, key, volatile(600, timeframe="M1"))
    opener, stats = _counted(crypto_opener(tmp_path))
    cursor = LowerEvidenceCursor(opener, "BTCUSDT", "H1", ("M1",))
    start = datetime.fromisoformat("2022-01-01T00:00:00+00:00")
    for index in range(8):
        entry = start + timedelta(hours=index)
        window = cursor(entry, entry + timedelta(hours=1))
        assert window is not None and len(window["M1"]) == 60
        assert cursor.buffered <= 61
    assert stats["opens"] == 1
    assert stats["reads"] == 481


# -- outcome proofs: the resolver decides, the cursor only supplies --------


_BASE_OPEN = datetime(2022, 3, 1, tzinfo=UTC)


def _ambiguous_base() -> list[Bar]:
    """One H1 candle that spans both barriers, plus a later one."""
    return [
        _bar("H1", _BASE_OPEN, open_="100", high="101.5", low="98.5", close="100"),
        _bar("H1", _BASE_OPEN + timedelta(hours=1)),
    ]


def _resolve(cursor: LowerEvidenceCursor | None, series: list[Bar], expires: datetime):
    return resolve_target_historical(
        side="BUY",
        stop=Decimal("99"),
        target=Decimal("101"),
        series=series,
        entry_index=0,
        expires_at=expires,
        base_timeframe="H1",
        lower_series=None if cursor is None else cursor(series[0].open_time, expires),
    )


def _exact_m1() -> list[Bar]:
    """60 M1 candles that exactly reconstruct the ambiguous H1 candle."""
    return _tiling("M1", _BASE_OPEN, 60, i10=("101.5", "100"), i20=("100", "98.5"))


def _exact_m5() -> list[Bar]:
    return _tiling("M5", _BASE_OPEN, 12, i2=("101.5", "100"), i5=("100", "98.5"))


def test_finest_first_m1_resolves_an_ambiguous_base_candle() -> None:
    cursor = LowerEvidenceCursor(
        _Opener({("EURUSD", "M1"): _exact_m1(), ("EURUSD", "M5"): _exact_m5()}),
        "EURUSD",
        "H1",
        ("M1", "M5"),
    )
    outcome = _resolve(cursor, _ambiguous_base(), _BASE_OPEN + timedelta(hours=2))
    assert outcome.state is TargetState.TP_HIT
    assert outcome.resolution is HistoricalResolution.LOWER_TIMEFRAME_TARGET
    assert outcome.evidence_timeframe == "M1"


def test_an_unusable_m1_candidate_falls_back_to_an_exact_m5() -> None:
    incomplete = _exact_m1()
    del incomplete[30]  # a real hole: no longer an exact reconstruction
    cursor = LowerEvidenceCursor(
        _Opener({("EURUSD", "M1"): incomplete, ("EURUSD", "M5"): _exact_m5()}),
        "EURUSD",
        "H1",
        ("M1", "M5"),
    )
    outcome = _resolve(cursor, _ambiguous_base(), _BASE_OPEN + timedelta(hours=2))
    assert outcome.state is TargetState.TP_HIT
    assert outcome.evidence_timeframe == "M5"


def test_nothing_is_fabricated_when_no_candidate_exactly_covers() -> None:
    short_m1 = _exact_m1()[:50]
    short_m5 = _exact_m5()[:9]
    cursor = LowerEvidenceCursor(
        _Opener({("EURUSD", "M1"): short_m1, ("EURUSD", "M5"): short_m5}),
        "EURUSD",
        "H1",
        ("M1", "M5"),
    )
    outcome = _resolve(cursor, _ambiguous_base(), _BASE_OPEN + timedelta(hours=2))
    assert outcome.state is TargetState.AMBIGUOUS
    assert outcome.resolution is HistoricalResolution.AMBIGUOUS_UNRESOLVED
    assert outcome.evidence_timeframe is None
    # And identical to the answer with no cursor at all: supplying evidence
    # the resolver rejects never changes the outcome.
    assert outcome == _resolve(None, _ambiguous_base(), _BASE_OPEN + timedelta(hours=2))


def test_a_lower_series_gap_makes_reconstruction_fail_naturally() -> None:
    holed = [candle for candle in _exact_m1() if candle.open_time.minute != 42]
    cursor = LowerEvidenceCursor(
        _Opener({("EURUSD", "M1"): holed}), "EURUSD", "H1", ("M1",)
    )
    outcome = _resolve(cursor, _ambiguous_base(), _BASE_OPEN + timedelta(hours=2))
    assert outcome.state is TargetState.AMBIGUOUS


def test_partial_horizon_resolves_from_exact_lower_coverage() -> None:
    expires = _BASE_OPEN + timedelta(minutes=30)
    lower = _tiling("M1", _BASE_OPEN, 30, i10=("101.5", "100"))
    cursor = LowerEvidenceCursor(
        _Opener({("EURUSD", "M1"): lower}), "EURUSD", "H1", ("M1",)
    )
    outcome = _resolve(cursor, _ambiguous_base(), expires)
    assert outcome.state is TargetState.TP_HIT
    assert outcome.resolution is HistoricalResolution.PARTIAL_HORIZON_TARGET
    assert outcome.evidence_timeframe == "M1"


def test_partial_horizon_without_exact_coverage_is_insufficient_data() -> None:
    expires = _BASE_OPEN + timedelta(minutes=30)
    cursor = LowerEvidenceCursor(
        _Opener({("EURUSD", "M1"): _tiling("M1", _BASE_OPEN, 29)}),
        "EURUSD",
        "H1",
        ("M1",),
    )
    outcome = _resolve(cursor, _ambiguous_base(), expires)
    assert outcome.state is TargetState.INSUFFICIENT_DATA
    assert outcome.resolution is HistoricalResolution.INSUFFICIENT_DATA


def test_a_base_m1_cell_resolves_with_no_lower_evidence_at_all() -> None:
    cursor = LowerEvidenceCursor(_Opener({}), "EURUSD", "M1", ())
    series = [
        _bar("M1", _BASE_OPEN, open_="100", high="101.5", low="100", close="101"),
        _bar("M1", _BASE_OPEN + timedelta(minutes=1)),
    ]
    outcome = resolve_target_historical(
        side="BUY",
        stop=Decimal("99"),
        target=Decimal("101"),
        series=series,
        entry_index=0,
        expires_at=_BASE_OPEN + timedelta(minutes=2),
        base_timeframe="M1",
        lower_series=cursor(_BASE_OPEN, _BASE_OPEN + timedelta(minutes=2)),
    )
    assert outcome.state is TargetState.TP_HIT
    assert outcome.resolution is HistoricalResolution.TARGET_INTRABAR


# -- Stage C only ----------------------------------------------------------


def _cross_root(tmp_path: Path) -> Path:
    root = tmp_path / "cross"
    if not root.exists():
        persist(root, EURUSD_H1, fx_hourly(70, start=_H1_START))
        key = CrossAssetSeriesKey("EURUSD", "M1")
        persist(
            root,
            key,
            [
                bar(key, _H1_START + timedelta(minutes=index), close=str(100 + index % 5))
                for index in range(70 * 60)
            ],
        )
    return root


def _cross_cursor(root: Path) -> LowerEvidenceCursor:
    return LowerEvidenceCursor(cross_asset_opener(root), "EURUSD", "H1", ("M1",))


def test_a_cursor_cannot_move_a_cross_asset_decision(tmp_path: Path) -> None:
    """Features, strategy, direction, strength, entry, stop and targets are
    all fixed before Stage C reads a single lower candle."""
    root = _cross_root(tmp_path)
    rows = {}
    for label, cursor in (("off", None), ("on", _cross_cursor(root))):
        _, _, sealed = replay_shard_unit(
            root,
            EURUSD_H1,
            identity=_IDENTITY,
            selection=_SELECTION,
            year=_YEAR,
            lower_evidence=cursor,
            observation_root=tmp_path / f"obs-{label}",
        )
        assert sealed is not None
        rows[label] = list(iter_sealed_observations(sealed))
    assert len(rows["off"]) == len(rows["on"]) > 0
    for before, after in zip(rows["off"], rows["on"], strict=True):
        # Everything except the Stage-C target states must be identical.
        assert before.payload() | {"target_states": {}} == after.payload() | {
            "target_states": {}
        }


def test_a_cursor_cannot_move_a_crypto_decision(tmp_path: Path) -> None:
    key = DatasetSeriesKey("BTCUSDT", "H1")
    candles = volatile(220)
    persist_crypto(tmp_path / "crypto", key, candles)
    persist_crypto(
        tmp_path / "crypto",
        DatasetSeriesKey("BTCUSDT", "M1"),
        volatile(600, timeframe="M1"),
    )
    unit = CryptoExecutionUnit(
        dataset_hash="f" * 64,
        symbol="BTCUSDT",
        timeframe="H1",
        year=_YEAR,
        selection=ReplaySelection(
            style=TradingStyle.SCALPING, requested_strategy=StrategyFamily.AUTO
        ),
    )
    summary = summary_for(key, candles)
    rows = {}
    for label, cursor in (
        ("off", None),
        (
            "on",
            LowerEvidenceCursor(
                crypto_opener(tmp_path / "crypto"), "BTCUSDT", "H1", ("M1",)
            ),
        ),
    ):
        aggregate, sealed = replay_crypto_unit(
            tmp_path / "crypto",
            unit,
            summary=summary,
            observation_root=tmp_path / f"cobs-{label}",
            lower_evidence=cursor,
        )
        assert isinstance(aggregate, ShardAggregate)
        assert sealed is not None
        rows[label] = list(iter_sealed_observations(sealed))
    for before, after in zip(rows["off"], rows["on"], strict=True):
        assert before.payload() | {"target_states": {}} == after.payload() | {
            "target_states": {}
        }


# -- resume invalidation ---------------------------------------------------


def _plan() -> FullReplayPreflight:
    return FullReplayPreflight(
        identity=_IDENTITY,
        executions=((EURUSD_H1, _SELECTION, _YEAR),),
        years=(_YEAR,),
    )


def _provider(root: Path) -> LowerEvidenceProvider:
    audit = audit_lower_evidence(
        {
            CROSS_ASSET_FAMILY: FamilySource(
                cross_asset_opener(root), (("EURUSD", "H1"), ("EURUSD", "M1"))
            )
        }
    )
    return LowerEvidenceProvider(
        audit=audit, openers={CROSS_ASSET_FAMILY: cross_asset_opener(root)}
    )


def _run(tmp_path: Path, root: Path, *, label: str, lower: bool):
    return run_full_replay(
        root,
        checkpoint_root=tmp_path / "cp",
        report_path=tmp_path / f"report-{label}.json",
        observation_root=tmp_path / "obs",
        preflight=_plan(),
        lower_evidence=_provider(root) if lower else None,
    )


def test_a_unit_sealed_without_lower_evidence_does_not_resume_with_it(
    tmp_path: Path,
) -> None:
    root = _cross_root(tmp_path)
    first = _run(tmp_path, root, label="none", lower=False)
    assert first.resumed_shards == 0
    second = _run(tmp_path, root, label="cursor", lower=True)
    assert second.resumed_shards == 0  # replayed, never reused as equivalent
    assert second.units[0].source["lower_evidence"][
        "lower_evidence_cursor_version"
    ] == LOWER_EVIDENCE_CURSOR_VERSION


def test_the_exact_cursor_version_and_source_resumes(tmp_path: Path) -> None:
    root = _cross_root(tmp_path)
    _run(tmp_path, root, label="a", lower=True)
    again = _run(tmp_path, root, label="b", lower=True)
    assert again.resumed_shards == 1


def test_a_changed_cursor_version_replays(tmp_path: Path) -> None:
    root = _cross_root(tmp_path)
    run = _run(tmp_path, root, label="a", lower=True)
    path = aggregate_unit_path(
        tmp_path / "cp",
        _shard_of(run),
        _SELECTION,
    )
    stored = json.loads(path.read_text())
    stored["content"]["source"]["lower_evidence"][
        "lower_evidence_cursor_version"
    ] = "a10b5-lower-evidence-cursor-v9.9"
    path.write_text(json.dumps(stored))
    again = _run(tmp_path, root, label="b", lower=True)
    assert again.resumed_shards == 0


def test_a_changed_supplied_lower_set_replays(tmp_path: Path) -> None:
    root = _cross_root(tmp_path)
    run = _run(tmp_path, root, label="a", lower=True)
    path = aggregate_unit_path(tmp_path / "cp", _shard_of(run), _SELECTION)
    stored = json.loads(path.read_text())
    stored["content"]["source"]["lower_evidence"]["supplied_lower_timeframes"] = []
    path.write_text(json.dumps(stored))
    assert _run(tmp_path, root, label="b", lower=True).resumed_shards == 0


def _shard_of(run):
    from app.historical_evaluation.replay import ReplayShard

    unit = run.units[0].unit
    return ReplayShard(
        composite_hash=unit.dataset_identity,
        instrument=unit.instrument,
        timeframe=unit.timeframe,
        year=unit.year,
    )


def test_the_lower_source_bytes_are_bound_by_the_dataset_identity() -> None:
    """No separate mutable cache identity: the accepted dataset hashes
    already cover every lower candle byte."""
    audit = _cross_audit()
    sealed_cells = {f"{key.instrument}/{key.timeframe}" for key in CROSS_ASSET_SERIES_KEYS}
    for cell, availability in audit.cells.items():
        instrument = cell.split("/")[1]
        for lower in availability.sealed:
            assert f"{instrument}/{lower}" in sealed_cells
    # Crypto: every offered lower series is one the accepted dataset -- and
    # therefore the verified dataset hash -- already covers.
    crypto_cells = {f"{key.symbol}/{key.timeframe}" for key in CRYPTO_CELLS}
    crypto = audit_lower_evidence(
        {
            CRYPTO_ASSET_FAMILY: FamilySource(
                lambda i, t: iter(()),
                tuple((key.symbol, key.timeframe) for key in CRYPTO_CELLS),
            )
        }
    )
    for cell, availability in crypto.cells.items():
        symbol = cell.split("/")[1]
        for lower in availability.sealed:
            assert f"{symbol}/{lower}" in crypto_cells


# -- production readiness and resource safety ------------------------------


#: The sealed universe these provenance fixtures verify **for real**. A
#: genuine `VerifiedCryptoDataset` and a genuine production provider can only
#: come from actually hashing bytes, so the fixtures hash bytes: the crypto
#: root is the accepted 28-series minimal dataset the A10B2A verification
#: tests already build, and the cross root the two sealed EURUSD cells.
_SENTINEL = object()
_FIXTURE_CROSS_CELLS = (("EURUSD", "H1"), ("EURUSD", "M1"))
_FIXTURE_CRYPTO_CELLS = tuple(
    (key.symbol, key.timeframe) for key in CRYPTO_CELLS
)


def _crypto_root(tmp_path: Path, name: str = "crypto") -> Path:
    """A genuinely verifiable crypto root: all 28 canonical series.

    Reuses the accepted verification tests' own builder rather than a second
    copy, so a fixture dataset is written exactly the way a real one is and
    ``verify_persisted_dataset`` really runs over it. Its hash is of course
    not the accepted production hash -- that assertion lives in
    ``preflight_full_universe``, which is the gate for the production
    universe; this is the gate for "these bytes were genuinely hashed".
    """
    from .test_persisted_verification import build_dataset

    root = tmp_path / name
    if not root.exists():
        build_dataset(root)
    return root


def _fixture_provider(cross: Path, crypto: Path) -> LowerEvidenceProvider:
    """The real production factory, over real (tiny) roots."""
    return production_lower_evidence(
        cross,
        crypto,
        cross_asset_family=CROSS_ASSET_FAMILY,
        crypto_family=CRYPTO_ASSET_FAMILY,
        cross_asset_cells=_FIXTURE_CROSS_CELLS,
        # The fixture root holds only these two series, so they are both the
        # base cells and the sealed sources. Production passes all 31 sealed
        # series as sources and only the 29 replay-eligible ones as bases.
        cross_asset_sources=_FIXTURE_CROSS_CELLS,
        crypto_cells=_FIXTURE_CRYPTO_CELLS,
    )


def _replayable_everywhere() -> dict[str, dict[int, CellReplayability]]:
    """A measured-replayability stand-in for a hand-built full plan.

    Structural, like the plan it accompanies: every declared cell-year is
    recorded as able to produce decisions. The real values come from
    ``cross_asset_replay_capability`` over the sealed root.
    """
    capable = CellReplayability(
        observed_bars=260,
        segments=1,
        longest_segment=260,
        replay_gaps=0,
        skipped_closures=104,
        possible_decisions=201,
    )
    return {
        f"{key.instrument}/{key.timeframe}": dict.fromkeys(REPLAY_YEARS, capable)
        for key in CROSS_ASSET_REPLAY_KEYS
    }


def _full_plan(
    *,
    audited: bool,
    passes: bool = True,
    verified: object | None = None,
    audit: LowerEvidenceAudit | None = None,
    replayability: object | None = _SENTINEL,
) -> FullReplayPreflight:
    """The declared production universe, with provenance supplied explicitly.

    The execution universe is hand-built (no test can hold 7.2M candles),
    but the *provenance* is never faked: ``verified`` is a real
    ``VerifiedCryptoDataset`` and ``audit`` a real production audit.
    """
    from .test_multi_market_run import _full_plan as build

    plan = build()
    if replayability is not None:
        plan = replace(
            plan,
            replayability=(
                _replayable_everywhere()
                if replayability is _SENTINEL
                else replayability
            ),
        )
    if verified is not None:
        plan = replace(
            plan,
            verified_crypto=verified,
            crypto_dataset_hash=verified.dataset_hash,
            crypto_summaries=dict(verified.series_summaries),
        )
    if not audited:
        return plan
    if audit is None:
        audit = audit_lower_evidence(
            {
                CROSS_ASSET_FAMILY: FamilySource(
                    (lambda i, t: iter(())) if passes else _raises,
                    tuple(
                        (key.instrument, key.timeframe)
                        for key in CROSS_ASSET_SERIES_KEYS
                    ),
                ),
                CRYPTO_ASSET_FAMILY: FamilySource(
                    lambda i, t: iter(()),
                    tuple((key.symbol, key.timeframe) for key in CRYPTO_CELLS),
                ),
            }
        )
    return replace(plan, lower_evidence=audit)


def _raises(instrument: str, timeframe: str):
    raise OSError("unreadable")


def test_readiness_is_derived_and_true_only_when_everything_holds(
    tmp_path: Path,
) -> None:
    verified = verified_crypto_dataset(_crypto_root(tmp_path))

    unaudited = _full_plan(audited=False, verified=verified)
    assert unaudited.blockers() == (LOWER_EVIDENCE_BLOCKER,)
    assert unaudited.production_run_ready is False

    failing = _full_plan(audited=True, passes=False, verified=verified)
    assert LOWER_EVIDENCE_AUDIT_BLOCKER in failing.blockers()
    assert failing.production_run_ready is False

    ready = _full_plan(audited=True, verified=verified)
    assert ready.blockers() == ()
    assert ready.production_run_ready is True
    assert ready.summary()["lower_evidence_audit_passes"] is True
    assert ready.summary()["lower_evidence_availability_digest"]


def test_readiness_does_not_require_finer_data_for_every_cell(
    tmp_path: Path,
) -> None:
    ready = _full_plan(
        audited=True, verified=verified_crypto_dataset(_crypto_root(tmp_path))
    )
    assert ready.production_run_ready
    audit = ready.lower_evidence
    assert audit is not None
    assert audit.availability_for(CROSS_ASSET_FAMILY, "SPX", "D1").sealed == ()
    assert audit.availability_for(CRYPTO_ASSET_FAMILY, "BTCUSDT", "M1").accepted == ()


def test_the_full_production_plan_refuses_to_run_unbounded_when_not_ready(
    tmp_path: Path,
) -> None:
    """The guard that stops an accidental 272M-decision rehearsal."""
    with pytest.raises(FullReplayError, match="unbounded"):
        run_full_replay(
            _cross_root(tmp_path),
            checkpoint_root=tmp_path / "cp",
            report_path=tmp_path / "report.json",
            observation_root=tmp_path / "obs",
            preflight=_full_plan(audited=False),
        )


def test_a_bounded_rehearsal_of_the_full_plan_is_still_allowed(
    tmp_path: Path,
) -> None:
    # The guard is about `unit_limit is None`, so a bounded rehearsal must
    # get past it and into execution. The fixture root holds EURUSD only, so
    # reaching the first declared cell's reader *is* the proof.
    with pytest.raises(PersistedDatasetError, match="AUDUSD/D1"):
        run_full_replay(
            _cross_root(tmp_path),
            checkpoint_root=tmp_path / "cp",
            report_path=tmp_path / "report.json",
            observation_root=tmp_path / "obs",
            preflight=_full_plan(audited=False),
            unit_limit=1,
        )


def test_the_report_and_run_identity_carry_lower_evidence_provenance(
    tmp_path: Path,
) -> None:
    root = _cross_root(tmp_path)
    run = _run(tmp_path, root, label="prov", lower=True)
    evidence = run.core["lower_evidence"]
    assert evidence["lower_evidence_cursor_version"] == LOWER_EVIDENCE_CURSOR_VERSION
    assert evidence["preference_policy_version"] == HISTORICAL_OUTCOME_POLICY_VERSION
    # No root path anywhere in the identity.
    assert str(root) not in json.dumps(run.core["run_identity_inputs"])
    inputs = run.core["run_identity_inputs"]["lower_evidence"]
    assert inputs["lower_evidence_cursor_version"] == LOWER_EVIDENCE_CURSOR_VERSION
    bare = _run(tmp_path / "bare", root, label="bare", lower=False)
    assert bare.run_identity != run.run_identity


def test_a_report_without_the_production_cursor_cannot_verify_as_complete(
    tmp_path: Path,
) -> None:
    from app.historical_evaluation.full_replay import _require_complete

    with pytest.raises(FullReplayError, match="audited lower-evidence"):
        _require_complete(
            {
                "execution_units_declared": 0,
                "execution_units_completed": 0,
                "source_units": [],
                "declared_units_digest": _digest_of_empty(),
                "execution_units_declared_by_family": {},
                "execution_units_completed_by_family": {},
                "structurally_full_universe": True,
                "production_evaluation_window": True,
                "production_run_ready": True,
                "lower_evidence": {"audited": False},
            }
        )


def _digest_of_empty() -> str:
    import hashlib

    return hashlib.sha256(b"[]").hexdigest()


def test_the_outcome_policy_version_is_untouched() -> None:
    """The cursor names the supplier, never the semantics."""
    assert HISTORICAL_OUTCOME_POLICY_VERSION == "historical-outcome-policy-v0.2"
    assert LOWER_EVIDENCE_CURSOR_VERSION == "a10b5-lower-evidence-cursor-v0.1"
    assert LOWER_TIMEFRAME_PREFERENCE["M1"] == ()
    assert date(2022, 1, 1).year == _YEAR  # the frozen window's first year


# -- the sealed observation shard identity binds the channel too -----------


def test_the_cross_asset_shard_identity_binds_the_lower_evidence_channel(
    tmp_path: Path,
) -> None:
    """Not only the unit seal: the authoritative rows carry it as well, so a
    shard produced with no finer evidence can never read as one that had it."""
    root = _cross_root(tmp_path)
    sealed = {}
    for label, cursor in (("off", None), ("on", _cross_cursor(root))):
        _, _, shard = replay_shard_unit(
            root,
            EURUSD_H1,
            identity=_IDENTITY,
            selection=_SELECTION,
            year=_YEAR,
            lower_evidence=cursor,
            observation_root=tmp_path / f"ident-{label}",
        )
        assert shard is not None
        sealed[label] = shard
    assert sealed["off"].identity["lower_evidence"][
        "lower_evidence_cursor_version"
    ] is None
    assert (
        sealed["on"].identity["lower_evidence"]["lower_evidence_cursor_version"]
        == LOWER_EVIDENCE_CURSOR_VERSION
    )
    assert sealed["off"].digest() != sealed["on"].digest()
    # And the cursor-sealed shard does not read back under the bare identity.
    assert (
        read_sealed_shard(
            observation_shard_directory(
                tmp_path / "ident-on", _SELECTION, EURUSD_H1
            ),
            _YEAR,
            expected_identity=sealed["off"].identity,
        )
        is None
    )


def test_the_crypto_shard_identity_binds_the_lower_evidence_channel(
    tmp_path: Path,
) -> None:
    key = DatasetSeriesKey("BTCUSDT", "H1")
    candles = volatile(220)
    root = tmp_path / "crypto"
    persist_crypto(root, key, candles)
    persist_crypto(root, DatasetSeriesKey("BTCUSDT", "M1"), volatile(600, timeframe="M1"))
    unit = CryptoExecutionUnit(
        dataset_hash="f" * 64,
        symbol="BTCUSDT",
        timeframe="H1",
        year=_YEAR,
        selection=ReplaySelection(
            style=TradingStyle.SCALPING, requested_strategy=StrategyFamily.AUTO
        ),
    )
    summary = summary_for(key, candles)
    sealed = {}
    for label, cursor in (
        ("off", None),
        ("on", LowerEvidenceCursor(crypto_opener(root), "BTCUSDT", "H1", ("M1",))),
    ):
        _, shard = replay_crypto_unit(
            root,
            unit,
            summary=summary,
            observation_root=tmp_path / f"cident-{label}",
            lower_evidence=cursor,
        )
        assert shard is not None
        sealed[label] = shard
    assert sealed["off"].identity["lower_evidence"][
        "lower_evidence_cursor_version"
    ] is None
    assert (
        sealed["on"].identity["lower_evidence"]["lower_evidence_cursor_version"]
        == LOWER_EVIDENCE_CURSOR_VERSION
    )
    assert sealed["off"].digest() != sealed["on"].digest()
    assert (
        read_sealed_shard(
            crypto_observation_directory(tmp_path / "cident-on", unit),
            _YEAR,
            expected_identity=sealed["off"].identity,
        )
        is None
    )


def test_the_report_says_how_many_units_actually_had_finer_evidence(
    tmp_path: Path,
) -> None:
    root = _cross_root(tmp_path)
    bare = _run(tmp_path / "bare", root, label="bare", lower=False)
    assert bare.core["lower_evidence"]["units_with_lower_evidence"] == 0
    assert bare.core["lower_evidence"]["audited"] is False
    with_cursor = _run(tmp_path / "with", root, label="with", lower=True)
    assert with_cursor.core["lower_evidence"]["units_with_lower_evidence"] == 1


# -- the provider must be the audited one ----------------------------------


def _audit_over(cells: tuple[tuple[str, str], ...], **extra) -> LowerEvidenceAudit:
    families = {
        CROSS_ASSET_FAMILY: FamilySource(
            lambda i, t: iter(()), cells, _SEALED_CROSS_SOURCES
        ),
        CRYPTO_ASSET_FAMILY: FamilySource(
            lambda i, t: iter(()),
            tuple((key.symbol, key.timeframe) for key in CRYPTO_CELLS),
        ),
    }
    families.update(extra)
    return audit_lower_evidence(families)


#: Base cells are the 29 replay-eligible ones; the sealed *sources* stay all
#: 31, so XAUUSD M30/H1 are still available as lower evidence.
_CROSS_CELLS = tuple((key.instrument, key.timeframe) for key in CROSS_ASSET_REPLAY_KEYS)
_SEALED_CROSS_SOURCES = tuple(
    (key.instrument, key.timeframe) for key in CROSS_ASSET_SERIES_KEYS
)


def _ready(tmp_path: Path) -> tuple[FullReplayPreflight, LowerEvidenceProvider]:
    """A production-ready plan and the production provider it was built with.

    Both provenances are genuine: the crypto verification really hashed the
    fixture root, and the provider really came from
    ``production_lower_evidence`` over the same roots.
    """
    cross = _cross_root(tmp_path)
    crypto = _crypto_root(tmp_path)
    provider = _fixture_provider(cross, crypto)
    plan = _full_plan(
        audited=True,
        verified=verified_crypto_dataset(crypto),
        audit=provider.audit,
    )
    return plan, provider


def _forged_provider(
    audit: LowerEvidenceAudit, **roots: Path
) -> LowerEvidenceProvider:
    """A caller-built provider: real-looking audit, no production origin."""
    return LowerEvidenceProvider(
        audit=audit,
        openers={
            CROSS_ASSET_FAMILY: lambda i, t: iter(()),
            CRYPTO_ASSET_FAMILY: lambda i, t: iter(()),
        },
        roots={family: path.resolve() for family, path in roots.items()},
    )


def _attempt(tmp_path: Path, plan: FullReplayPreflight, provider, crypto_root: Path):
    """Start a full-plan run and report what stopped it, before Stage A.

    A bound, ready plan gets all the way into the execution loop, where the
    tiny fixture root has no AUDUSD/D1 -- so reaching the reader *is* the
    proof the operational gates passed.
    """
    return run_full_replay(
        _cross_root(tmp_path),
        checkpoint_root=tmp_path / "cp",
        report_path=tmp_path / "report.json",
        observation_root=tmp_path / "obs",
        crypto_root=crypto_root,
        preflight=plan,
        lower_evidence=provider,
    )


def test_the_production_factory_provider_passes_the_binding(tmp_path: Path) -> None:
    plan, provider = _ready(tmp_path)
    assert plan.production_run_ready
    assert provider.is_production
    # Past every operational gate and into execution.
    with pytest.raises(PersistedDatasetError, match="AUDUSD/D1"):
        _attempt(tmp_path, plan, provider, _crypto_root(tmp_path))


def test_a_provider_missing_one_supplied_lower_timeframe_fails_before_stage_a(
    tmp_path: Path,
) -> None:
    plan, provider = _ready(tmp_path)
    cell = f"{CROSS_ASSET_FAMILY}/EURUSD/H1"
    full = provider.audit.cells[cell]
    assert full.sealed == ("M1",)
    # Same cells, same cursor version -- one finer series short.
    narrowed = LowerEvidenceAudit(
        cells={
            **provider.audit.cells,
            cell: LowerEvidenceAvailability(accepted=full.accepted, sealed=()),
        },
        unopenable=(),
    )
    with pytest.raises(LowerEvidenceError, match="availability for"):
        _attempt(
            tmp_path,
            plan,
            _forged_provider(narrowed),
            _crypto_root(tmp_path),
        )


def test_a_provider_with_an_extra_availability_entry_fails_before_stage_a(
    tmp_path: Path,
) -> None:
    plan, provider = _ready(tmp_path)
    extra = LowerEvidenceAudit(
        cells={
            **provider.audit.cells,
            "EXTRA/EURUSD/H1": provider.audit.cells[
                f"{CROSS_ASSET_FAMILY}/EURUSD/H1"
            ],
        },
        unopenable=(),
    )
    with pytest.raises(LowerEvidenceError, match="different cells"):
        _attempt(tmp_path, plan, _forged_provider(extra), _crypto_root(tmp_path))


def test_the_same_cursor_version_with_a_different_digest_still_fails(
    tmp_path: Path,
) -> None:
    """Availability equal cell by cell is not enough: the digest decides."""
    plan, provider = _ready(tmp_path)
    audit = provider.audit
    crypto = _crypto_root(tmp_path)
    tampered = LowerEvidenceAudit(
        cells=dict(audit.cells), unopenable=(f"{CROSS_ASSET_FAMILY}/EURUSD/M1",)
    )
    assert tampered.cursor_version == audit.cursor_version
    assert tampered.digest() == audit.digest()  # unopenable is not hashed
    with pytest.raises(LowerEvidenceError, match="does not pass"):
        _attempt(tmp_path, plan, _forged_provider(tampered), crypto)
    shifted = LowerEvidenceAudit(
        cells={
            cell: (
                LowerEvidenceAvailability(accepted=value.accepted, sealed=())
                if cell == f"{CROSS_ASSET_FAMILY}/EURUSD/H1"
                else value
            )
            for cell, value in audit.cells.items()
        },
        unopenable=(),
    )
    assert shifted.digest() != audit.digest()
    with pytest.raises(LowerEvidenceError, match="availability for"):
        _attempt(tmp_path, plan, _forged_provider(shifted), crypto)


def test_a_production_provider_built_over_another_root_fails_before_stage_a(
    tmp_path: Path,
) -> None:
    """A genuine production provider, genuinely reading the wrong dataset."""
    plan, _ = _ready(tmp_path)
    crypto = _crypto_root(tmp_path)
    impostor = _crypto_root(tmp_path, "impostor-crypto")
    elsewhere = _fixture_provider(_cross_root(tmp_path), impostor)
    assert elsewhere.is_production
    # Identical availability -- the audit depends on the declared cells, not
    # on which root they were read from. Only the root binding catches this.
    assert elsewhere.audit.digest() == plan.lower_evidence.digest()
    with pytest.raises(FullReplayError, match="a different root"):
        _attempt(tmp_path, plan, elsewhere, crypto)


def test_a_production_provider_with_a_missing_root_fails_before_stage_a(
    tmp_path: Path,
) -> None:
    """An absent root is a failure, never a pass."""
    from dataclasses import replace

    plan, provider = _ready(tmp_path)
    rootless = replace(
        provider, roots={CROSS_ASSET_FAMILY: provider.roots[CROSS_ASSET_FAMILY]}
    )
    assert rootless.is_production
    with pytest.raises(FullReplayError, match="has no root for"):
        _attempt(tmp_path, plan, rootless, _crypto_root(tmp_path))


def test_a_forged_provider_cannot_complete_even_copying_the_audit(
    tmp_path: Path,
) -> None:
    """The audit, the roots and the readers all look right. The origin does
    not, so the run cannot be sealed as production evidence."""
    plan, provider = _ready(tmp_path)
    forged = _forged_provider(
        provider.audit,
        **{
            CROSS_ASSET_FAMILY: provider.roots[CROSS_ASSET_FAMILY],
            CRYPTO_ASSET_FAMILY: provider.roots[CRYPTO_ASSET_FAMILY],
        },
    )
    assert forged.is_production is False
    assert forged.audit.digest() == plan.lower_evidence.digest()
    with pytest.raises(FullReplayError, match="production_provider=False"):
        _attempt(tmp_path, plan, forged, _crypto_root(tmp_path))


def test_an_unaudited_plan_can_never_seal_complete_even_with_a_provider(
    tmp_path: Path,
) -> None:
    root = _cross_root(tmp_path)
    run = run_full_replay(
        root,
        checkpoint_root=tmp_path / "cp",
        report_path=tmp_path / "report.json",
        observation_root=tmp_path / "obs",
        preflight=_plan(),
        lower_evidence=_provider(root),
    )
    assert run.status == "REHEARSAL"
    assert LOWER_EVIDENCE_BLOCKER in run.core["blockers"]


def test_a_bounded_rehearsal_remains_available(tmp_path: Path) -> None:
    """Hardening the production binding must not take the rehearsal away."""
    root = _cross_root(tmp_path)
    run = run_full_replay(
        root,
        checkpoint_root=tmp_path / "cp",
        report_path=tmp_path / "report.json",
        observation_root=tmp_path / "obs",
        preflight=_plan(),
        unit_limit=1,
    )
    assert run.status == "REHEARSAL"
    assert len(run.units) == 1


def test_the_report_digest_describes_the_provider_that_actually_ran(
    tmp_path: Path,
) -> None:
    root = _cross_root(tmp_path)
    provider = _provider(root)
    run = _run(tmp_path, root, label="digest", lower=True)
    assert (
        run.core["lower_evidence"]["availability_digest"]
        == provider.audit.digest()
    )
    assert (
        run.core["run_identity_inputs"]["lower_evidence"]["availability_digest"]
        == provider.audit.digest()
    )


# -- the verified crypto root ----------------------------------------------


def test_readiness_requires_a_verified_crypto_root() -> None:
    from dataclasses import replace

    from .test_multi_market_run import _full_plan as build

    plan = replace(build(), lower_evidence=_audit_over(_CROSS_CELLS))
    assert plan.verified_crypto_root is None
    assert CRYPTO_ROOT_BLOCKER in plan.blockers()
    assert plan.production_run_ready is False


def test_another_crypto_root_with_the_same_metadata_fails_before_stage_a(
    tmp_path: Path,
) -> None:
    plan, provider = _ready(tmp_path)
    impostor = _crypto_root(tmp_path, "impostor-crypto")
    with pytest.raises(FullReplayError, match="verified against"):
        _attempt(tmp_path, plan, provider, impostor)


def test_the_verified_crypto_root_is_never_canonical_identity(
    tmp_path: Path,
) -> None:
    from dataclasses import replace

    crypto = _crypto_root(tmp_path, "crypto-secret-path")
    plan = _full_plan(
        audited=True, verified=verified_crypto_dataset(crypto)
    )
    bare = replace(plan, verified_crypto=None)
    # An operational root cannot move a canonical identity.
    assert plan.plan_identity() == bare.plan_identity()
    assert plan.declared_units_digest() == bare.declared_units_digest()
    assert "crypto-secret-path" not in json.dumps(plan.summary())
    assert "crypto-secret-path" not in json.dumps(
        {unit.canonical_id(): 1 for unit in plan.canonical_units()}
    )
    run = _run(tmp_path, _cross_root(tmp_path), label="noroot", lower=True)
    assert str(tmp_path) not in json.dumps(run.core)


# -- the permanent report contract stays timeless --------------------------


def test_the_limitations_make_no_pre_run_status_claim() -> None:
    """A status assertion about whether the replay has happened would be
    false inside the very report that proves it did."""
    from app.historical_evaluation.full_replay import _LIMITATIONS

    text = " ".join(_LIMITATIONS).lower()
    for stale in (
        "has not been run",
        "no full production historical result exists",
        "is not implemented",
    ):
        assert stale not in text
    assert "rehearsal report is never production evidence" in text
    assert "complete report over the full verified universe" in text


# -- the verified production plan is locked --------------------------------

#: The two accepted dataset identities, as the real two-root preflight
#: verified them. Quoted here so the canonical plan identity and the
#: lower-evidence availability digest become *regression locks*: an
#: operational hardening pass must not move either, and a change that does
#: is a deliberate decision, not a surprise found after a 40-minute run.
_VERIFIED_CROSS_HASH = (
    "c08bee77d211b750f915cfe833af66f97cf641f0ac7ebc6012f04f2c9817562c"
)
_VERIFIED_CRYPTO_HASH = (
    "ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7"
)
#: The REBASELINED production plan: 29 replay-eligible cross cells over the
#: same 31 sealed series. The pre-rebaseline locks
#: (79638473...e08087e / c89be0b1...109b53d0 / d369009a...c607ac5a) are
#: superseded and must not be preserved.
_VERIFIED_PLAN_IDENTITY = (
    "4778230ca14c24f080d1dc5f0b1873e63814b4997397e905eda417dfdf20a88d"
)
_VERIFIED_DECLARED_UNITS_DIGEST = (
    "688bd11b129f80e35b41e4ed3b038f9b15f8300b4d2b4f14d3212fb02e043013"
)
_VERIFIED_AVAILABILITY_DIGEST = (
    "46fa6ad886827f92919ef7f0d2e9108033f0147989b1dda7ad59076db12d0e09"
)
_SUPERSEDED_PLAN_IDENTITY = (
    "79638473fc88f8f3eb3a8add47cb4968d102cfa786b9f0b761ffffc28e08087e"
)
_SUPERSEDED_DECLARED_UNITS_DIGEST = (
    "c89be0b14960c2f100d35cebc7f046f048cd7d0374c2e53239532f74109b53d0"
)


def _production_shaped_plan() -> FullReplayPreflight:
    """The declared production plan, built offline from the verified hashes.

    `plan_identity` reads the composite *hash*, never the dataset version,
    so a fixture-versioned identity carrying the real hash reproduces the
    real plan's identity exactly -- without reading 7.2M candles.
    """
    from app.historical_evaluation.crypto_replay import crypto_selections
    from app.historical_evaluation.replay import (
        SESSION_POLICY_VERSION,
        ReplayDatasetIdentity,
    )

    return FullReplayPreflight(
        identity=ReplayDatasetIdentity(
            dataset_version="historical-replay-fixture/plan-identity-lock",
            composite_hash=_VERIFIED_CROSS_HASH,
            session_policy_version=SESSION_POLICY_VERSION,
        ),
        executions=tuple(
            (key, selection, year)
            for key in CROSS_ASSET_REPLAY_KEYS
            for selection in accepted_selections(key)
            for year in REPLAY_YEARS
        ),
        years=REPLAY_YEARS,
        crypto_dataset_hash=_VERIFIED_CRYPTO_HASH,
        crypto_executions=tuple(
            (key, selection, year)
            for key in CRYPTO_CELLS
            for selection in crypto_selections(key)
            for year in REPLAY_YEARS
        ),
    )


def test_the_rebaselined_plan_identity_is_locked() -> None:
    plan = _production_shaped_plan()
    assert len(plan.executions) == 870
    assert len(plan.crypto_executions) == 2016
    assert len(plan.canonical_units()) == 2886
    assert plan.is_structurally_full and plan.is_production_window
    assert plan.plan_identity() == _VERIFIED_PLAN_IDENTITY
    assert plan.declared_units_digest() == _VERIFIED_DECLARED_UNITS_DIGEST


def test_the_superseded_plan_cannot_be_mistaken_for_the_new_one() -> None:
    """An output claiming the old 2,946-unit universe must not resume."""
    plan = _production_shaped_plan()
    assert plan.plan_identity() != _SUPERSEDED_PLAN_IDENTITY
    assert plan.declared_units_digest() != _SUPERSEDED_DECLARED_UNITS_DIGEST
    # And a COMPLETE report quoting the old digest is refused outright.
    from app.historical_evaluation.full_replay import _require_complete

    with pytest.raises(FullReplayError, match="not the declared ones"):
        _require_complete(
            {
                "execution_units_declared": 0,
                "execution_units_completed": 0,
                "source_units": [],
                "declared_units_digest": _SUPERSEDED_DECLARED_UNITS_DIGEST,
            }
        )


def test_the_rebaselined_lower_availability_digest_is_locked() -> None:
    audit = _audit_over(_CROSS_CELLS)
    # 29 replay-eligible cross cells + 28 crypto cells, not 59.
    assert len(audit.cells) == 57
    assert audit.digest() == _VERIFIED_AVAILABILITY_DIGEST
    assert audit.digest() != (
        "d369009abda492b5d51a27ee8a47e4e39ada30027639cdc29e98e3a6c607ac5a"
    )


# -- sealed provenance: a claim is not evidence ----------------------------


def test_a_verified_crypto_dataset_cannot_be_constructed_directly(
    tmp_path: Path,
) -> None:
    """An accepted hash, a plausible summary set and a path are things
    anyone can type. They are not evidence that anything was verified."""
    real = verified_crypto_dataset(_crypto_root(tmp_path))
    with pytest.raises(FullReplayError, match="not evidence"):
        VerifiedCryptoDataset(
            dataset_hash=_VERIFIED_CRYPTO_HASH,
            series_summaries=dict(real.series_summaries),
            verified_root=tmp_path / "anywhere",
        )


def test_a_caller_built_accepted_hash_and_root_cannot_become_production_ready(
    tmp_path: Path,
) -> None:
    from dataclasses import replace

    from .test_multi_market_run import _full_plan as build

    plan = replace(
        build(),
        lower_evidence=_audit_over(_CROSS_CELLS),
        crypto_dataset_hash=_VERIFIED_CRYPTO_HASH,
    )
    assert plan.verified_crypto is None
    assert plan.verified_crypto_root is None
    assert CRYPTO_ROOT_BLOCKER in plan.blockers()
    assert plan.production_run_ready is False


def test_replace_cannot_promote_an_unverified_crypto_plan(tmp_path: Path) -> None:
    """`dataclasses.replace()` can copy fields; it cannot mint provenance."""
    from dataclasses import replace

    from .test_multi_market_run import _full_plan as build

    unverified = replace(build(), lower_evidence=_audit_over(_CROSS_CELLS))
    assert unverified.production_run_ready is False
    # There is nothing to put in the field: the only constructor refuses.
    with pytest.raises(FullReplayError, match="not evidence"):
        replace(
            unverified,
            verified_crypto=VerifiedCryptoDataset(
                dataset_hash=unverified.crypto_dataset_hash or "",
                series_summaries={},
                verified_root=tmp_path,
            ),
        )


def test_a_real_verification_of_another_dataset_does_not_cover_this_plan(
    tmp_path: Path,
) -> None:
    """Genuine provenance, genuinely of something else."""
    from dataclasses import replace

    plan, _ = _ready(tmp_path)
    assert plan.production_run_ready
    # Keep the sealed evidence, point the plan at a different hash.
    moved = replace(plan, crypto_dataset_hash=_VERIFIED_CRYPTO_HASH)
    assert CRYPTO_VERIFICATION_BLOCKER in moved.blockers()
    assert moved.production_run_ready is False
    # Or at a different summary set.
    thinned = replace(plan, crypto_summaries={})
    assert CRYPTO_VERIFICATION_BLOCKER in thinned.blockers()


def test_only_the_production_factory_mints_a_production_provider(
    tmp_path: Path,
) -> None:
    cross = _cross_root(tmp_path)
    crypto = _crypto_root(tmp_path)
    assert _fixture_provider(cross, crypto).is_production is True
    assert _forged_provider(_audit_over(_CROSS_CELLS)).is_production is False
    # Copying every visible field still does not make it production.
    real = _fixture_provider(cross, crypto)
    copied = LowerEvidenceProvider(
        audit=real.audit, openers=dict(real.openers), roots=dict(real.roots)
    )
    assert copied.is_production is False


def test_a_fixture_provider_can_still_run_a_bounded_rehearsal(
    tmp_path: Path,
) -> None:
    """Sealing the production origin must not take the rehearsal away."""
    root = _cross_root(tmp_path)
    run = run_full_replay(
        root,
        checkpoint_root=tmp_path / "cp",
        report_path=tmp_path / "report.json",
        observation_root=tmp_path / "obs",
        preflight=_plan(),
        lower_evidence=_provider(root),
        unit_limit=1,
    )
    assert run.status == "REHEARSAL"
    assert run.core["lower_evidence"]["units_with_lower_evidence"] == 1


def test_the_sealed_provenance_never_reaches_a_canonical_identity(
    tmp_path: Path,
) -> None:
    plan, provider = _ready(tmp_path)
    serialized = json.dumps(
        {
            "plan_identity": plan.plan_identity(),
            "declared_units_digest": plan.declared_units_digest(),
            "summary": plan.summary(),
            "units": [unit.canonical_id() for unit in plan.canonical_units()[:50]],
            "availability": plan.lower_evidence.summary(),
        }
    )
    for secret in (str(tmp_path), "verified_crypto", "origin", "openers"):
        assert secret not in serialized
    assert plan.verified_crypto_root == provider.roots[CRYPTO_ASSET_FAMILY]
