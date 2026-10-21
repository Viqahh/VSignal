"""A11B identity: determinism, geometry binding, and what must NOT bind."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from app.forward_tracking import (
    ABSENT_VERSION,
    FORWARD_OPPORTUNITY_IDENTITY_VERSION,
    FORWARD_SIGNAL_IDENTITY_VERSION,
    AnchorKind,
    ForwardSurface,
    ForwardTrackingError,
    canonical_decimal,
    cross_asset_versions,
    crypto_versions,
    first_admissible_market_key,
    forward_opportunity_id,
    forward_signal_id,
    target_geometry,
    tracking_slot_key,
)

_OPEN = datetime(2026, 10, 21, 10, 0, tzinfo=UTC)
_CLOSE = datetime(2026, 10, 21, 10, 5, tzinfo=UTC)

_SIGNAL = dict(
    asset_family="CRYPTO",
    instrument="BTCUSDT",
    timeframe="M5",
    trading_style="DAY_TRADE",
    requested_strategy_family="AUTO",
    selected_strategy_family="TREND_FOLLOWING",
    direction="BUY",
    analysis_bar_open_time=_OPEN,
    analysis_bar_close_time=_CLOSE,
    entry=Decimal("100"),
    stop=Decimal("95"),
    target_policy_version="risk-v0.3",
    targets=(("1", Decimal("105")), ("2", Decimal("110")), ("3", Decimal("115"))),
    analysis_contract_version="decision-support-analysis-v0.3",
    feature_version="features-v0.2",
    strategy_version="trend-following-v0.1",
    router_version="auto-router-v0.1",
    risk_version="risk-v0.3",
)


def test_same_input_gives_the_same_signal_identity() -> None:
    assert forward_signal_id(**_SIGNAL) == forward_signal_id(**_SIGNAL)
    assert len(forward_signal_id(**_SIGNAL)) == 64


def test_identity_is_version_prefixed_and_carries_no_dataset_hash() -> None:
    """Forward and historical identity spaces cannot collide.

    A historical identity always binds a `dataset_hash`; a forward one never
    does, and the two use different version prefixes.
    """
    assert FORWARD_SIGNAL_IDENTITY_VERSION == "forward-signal-v0.1"
    assert FORWARD_OPPORTUNITY_IDENTITY_VERSION == "forward-opportunity-v0.1"
    from app.historical_evaluation.aggregation import (
        OPPORTUNITY_IDENTITY_VERSION,
        opportunity_id,
    )

    historical = opportunity_id(
        dataset_hash="f" * 64,
        symbol="BTCUSDT",
        timeframe="M5",
        trading_style="DAY_TRADE",
        requested_strategy_family="AUTO",
        analysis_candle_open_time=_OPEN,
    )
    assert OPPORTUNITY_IDENTITY_VERSION != FORWARD_SIGNAL_IDENTITY_VERSION
    assert historical != forward_signal_id(**_SIGNAL)
    assert historical != tracking_slot_key(
        asset_family="CRYPTO",
        instrument="BTCUSDT",
        timeframe="M5",
        trading_style="DAY_TRADE",
        requested_strategy_family="AUTO",
        analysis_bar_open_time=_OPEN,
    )


def test_wall_clock_never_enters_identity() -> None:
    """A retry seconds later must not mint a new signal.

    `generated_at`/`sealed_at` are not parameters at all, which is the
    mechanism: they cannot leak in by accident.
    """
    assert "sealed_at" not in _SIGNAL
    assert "generated_at" not in _SIGNAL
    assert forward_signal_id(**_SIGNAL) == forward_signal_id(**_SIGNAL)


@pytest.mark.parametrize(
    "field,value",
    [
        ("entry", Decimal("100.5")),
        ("stop", Decimal("94")),
        ("direction", "SELL"),
        ("selected_strategy_family", "BREAKOUT"),
        ("trading_style", "SWING"),
        ("analysis_contract_version", "decision-support-analysis-v0.2"),
        ("feature_version", "features-v0.1"),
        ("strategy_version", "mean-reversion-v0.1"),
        ("router_version", ABSENT_VERSION),
        ("risk_version", "risk-v0.2"),
        ("target_policy_version", "other-policy-v0.1"),
    ],
)
def test_changing_any_bound_field_changes_the_identity(field, value) -> None:
    assert forward_signal_id(**{**_SIGNAL, field: value}) != forward_signal_id(**_SIGNAL)


def test_changing_a_target_price_changes_the_identity() -> None:
    """Geometry, not just labels, is bound.

    Two plans over one slot with the same entry and stop but different
    targets are materially different and must not share an identity.
    """
    moved = (("1", Decimal("106")), ("2", Decimal("110")), ("3", Decimal("115")))
    assert forward_signal_id(**{**_SIGNAL, "targets": moved}) != forward_signal_id(
        **_SIGNAL
    )


def test_changing_the_target_level_set_changes_the_identity() -> None:
    single = (("PRIMARY", Decimal("105")),)
    assert forward_signal_id(**{**_SIGNAL, "targets": single}) != forward_signal_id(
        **_SIGNAL
    )


def test_tracking_slot_is_stable_across_different_geometry() -> None:
    """The slot identifies the decision, not the plan.

    This is what lets storage refuse a second, different seal for one slot
    rather than tracking it twice.
    """
    slot = dict(
        asset_family="CRYPTO",
        instrument="BTCUSDT",
        timeframe="M5",
        trading_style="DAY_TRADE",
        requested_strategy_family="AUTO",
        analysis_bar_open_time=_OPEN,
    )
    assert tracking_slot_key(**slot) == tracking_slot_key(**slot)
    assert tracking_slot_key(**{**slot, "analysis_bar_open_time": _CLOSE}) != (
        tracking_slot_key(**slot)
    )


def test_target_geometry_is_canonical_and_rejects_duplicates() -> None:
    assert (
        target_geometry(
            (("1", Decimal("1.50")), ("2", Decimal("2")), ("3", Decimal("3")))
        )
        == "1=1.5;2=2;3=3"
    )
    with pytest.raises(ForwardTrackingError):
        target_geometry((("1", Decimal("1")), ("1", Decimal("2"))))
    with pytest.raises(ForwardTrackingError):
        target_geometry(())
    # A partial crypto set is not an accepted family shape (P1-19A).
    with pytest.raises(ForwardTrackingError):
        target_geometry((("1", Decimal("1")), ("2", Decimal("2"))))


def test_a_tracked_signal_must_be_directional() -> None:
    with pytest.raises(ForwardTrackingError):
        forward_signal_id(**{**_SIGNAL, "direction": "NO_TRADE"})


def test_naive_or_non_utc_timestamps_are_refused() -> None:
    naive = _OPEN.replace(tzinfo=None)
    with pytest.raises(ForwardTrackingError):
        forward_signal_id(**{**_SIGNAL, "analysis_bar_open_time": naive})
    offset = _OPEN.astimezone(tz=timezone_plus_one())
    with pytest.raises(ForwardTrackingError):
        forward_signal_id(**{**_SIGNAL, "analysis_bar_open_time": offset})


def timezone_plus_one():
    from datetime import timezone

    return timezone(timedelta(hours=1))


# -- decimal canonicalisation ---------------------------------------------


@pytest.mark.parametrize("raw", ["1", "1.0", "1.00", "1.000000"])
def test_scale_equivalent_decimals_canonicalise_identically(raw) -> None:
    assert canonical_decimal(Decimal(raw)) == "1"


def test_scale_equivalent_prices_give_one_identity() -> None:
    a = {**_SIGNAL, "entry": Decimal("100"), "stop": Decimal("95.0")}
    b = {**_SIGNAL, "entry": Decimal("100.00"), "stop": Decimal("95.000")}
    assert forward_signal_id(**a) == forward_signal_id(**b)


def test_exponent_representation_is_suppressed() -> None:
    assert canonical_decimal(Decimal("1E+2")) == "100"
    assert canonical_decimal(Decimal("1e-3")) == "0.001"
    assert "E" not in canonical_decimal(Decimal("1E+10"))


def test_exact_value_is_preserved_without_rounding() -> None:
    assert canonical_decimal(Decimal("0.123456789012345678")) == "0.123456789012345678"
    assert canonical_decimal(Decimal("12345678901234567890")) == "12345678901234567890"


def test_zero_forms_collapse_to_one_canonical_zero() -> None:
    assert canonical_decimal(Decimal("0")) == "0"
    assert canonical_decimal(Decimal("-0.00")) == "0"
    assert canonical_decimal(Decimal("0E-8")) == "0"


@pytest.mark.parametrize("bad", ["NaN", "-NaN", "Infinity", "-Infinity"])
def test_non_finite_values_are_rejected(bad) -> None:
    with pytest.raises(ForwardTrackingError):
        canonical_decimal(Decimal(bad))


def test_str_decimal_is_not_relied_on() -> None:
    """`str(Decimal)` carries the constructing scale; canonicalisation must not."""
    assert str(Decimal("1.00")) != str(Decimal("1"))
    assert canonical_decimal(Decimal("1.00")) == canonical_decimal(Decimal("1"))


# -- version adapter ------------------------------------------------------


def test_crypto_adapter_uses_real_runtime_versions() -> None:
    from app.multi_strategy.analysis import DECISION_SUPPORT_ANALYSIS_VERSION_V3

    out = crypto_versions(
        feature_version="features-v0.2",
        strategy_version="trend-following-v0.1",
        risk_version="risk-v0.3",
        router_version="auto-router-v0.1",
    )
    assert out["analysis_contract_version"] == DECISION_SUPPORT_ANALYSIS_VERSION_V3
    assert out["strategy_version"] == "trend-following-v0.1"
    assert out["router_version"] == "auto-router-v0.1"


def test_crypto_manual_request_has_no_router_version() -> None:
    out = crypto_versions(
        feature_version="features-v0.2",
        strategy_version="trend-following-v0.1",
        risk_version="risk-v0.3",
        router_version=None,
    )
    assert out["router_version"] == ABSENT_VERSION


def test_cross_asset_adapter_emits_literal_none_for_absent_fields() -> None:
    """The runtime exposes no strategy/router version, so nothing is invented."""
    import app.cross_asset.runtime as runtime

    source = (runtime.__file__,)
    out = cross_asset_versions(
        feature_version="cross-asset-features-v0.1",
        risk_version="cross-asset-risk-v0.1",
    )
    assert out["strategy_version"] == ABSENT_VERSION == "NONE"
    assert out["router_version"] == ABSENT_VERSION
    assert out["analysis_contract_version"] == runtime.ANALYSIS_VERSION
    # The adapter's premise: those attributes genuinely do not exist.
    assert not hasattr(runtime.CrossAssetAnalysis, "strategy_version")
    text = open(source[0], encoding="utf-8").read()
    assert "strategy_version" not in text
    assert "router_version" not in text


# -- opportunity identity -------------------------------------------------

_OPP = dict(
    surface=ForwardSurface.CROSS_ASSET,
    analysis_contract_version="cross-asset-analysis-v0.1",
    asset_family="FOREX",
    instrument="EURUSD",
    timeframe="M15",
    data_shape="OHLC",
    trading_style="DAY_TRADE",
    requested_strategy_family="AUTO",
)


def test_identical_anchor_gives_the_same_opportunity_identity() -> None:
    a = forward_opportunity_id(
        **_OPP, anchor_kind=AnchorKind.BAR_OPEN_UTC, anchor=_OPEN
    )
    b = forward_opportunity_id(
        **_OPP, anchor_kind=AnchorKind.BAR_OPEN_UTC, anchor=_OPEN
    )
    assert a == b and len(a) == 64


def test_changed_anchor_gives_a_different_opportunity_identity() -> None:
    a = forward_opportunity_id(
        **_OPP, anchor_kind=AnchorKind.BAR_OPEN_UTC, anchor=_OPEN
    )
    b = forward_opportunity_id(
        **_OPP, anchor_kind=AnchorKind.BAR_OPEN_UTC, anchor=_CLOSE
    )
    assert a != b


def test_anchor_kind_is_part_of_identity() -> None:
    """A date and a bar-open anchor must never be conflated."""
    daily = {**_OPP, "timeframe": None, "data_shape": "DAILY_REFERENCE"}
    a = forward_opportunity_id(
        **daily, anchor_kind=AnchorKind.OBSERVED_DATE, anchor=date(2026, 10, 21)
    )
    b = forward_opportunity_id(
        **daily, anchor_kind=AnchorKind.SESSION_DATE, anchor=date(2026, 10, 21)
    )
    assert a != b


def test_date_anchors_stay_dates_and_no_midnight_is_fabricated() -> None:
    """Promoting a date to midnight would invent an observation instant."""
    d1 = {**_OPP, "timeframe": "D1", "data_shape": "OHLC"}
    with pytest.raises(ForwardTrackingError):
        forward_opportunity_id(
            **d1,
            anchor_kind=AnchorKind.SESSION_DATE,
            anchor=datetime(2026, 10, 21, tzinfo=UTC),
        )
    ok = forward_opportunity_id(
        **d1, anchor_kind=AnchorKind.SESSION_DATE, anchor=date(2026, 10, 21)
    )
    assert len(ok) == 64


def test_bar_open_anchor_requires_an_exact_aware_utc_instant() -> None:
    with pytest.raises(ForwardTrackingError):
        forward_opportunity_id(
            **_OPP, anchor_kind=AnchorKind.BAR_OPEN_UTC, anchor=date(2026, 10, 21)
        )
    with pytest.raises(ForwardTrackingError):
        forward_opportunity_id(
            **_OPP,
            anchor_kind=AnchorKind.BAR_OPEN_UTC,
            anchor=_OPEN.replace(tzinfo=None),
        )


def test_only_the_two_observed_surfaces_exist() -> None:
    """Legacy v1/v2 is outside A11 v0.1, so it is not nameable."""
    assert {s.value for s in ForwardSurface} == {"CRYPTO_V3", "CROSS_ASSET"}


# -- causal cut -----------------------------------------------------------

_M5 = 300


def test_seal_exactly_on_a_bar_boundary_admits_that_boundary() -> None:
    key = first_admissible_market_key(
        sealed_at=datetime(2026, 10, 21, 10, 5, tzinfo=UTC),
        analysis_bar_close_time=datetime(2026, 10, 21, 10, 0, tzinfo=UTC),
        timeframe_seconds=_M5,
    )
    assert key == datetime(2026, 10, 21, 10, 5, tzinfo=UTC)


def test_seal_mid_bar_rejects_the_straddling_bar() -> None:
    """P1-9: the 10:00-10:05 bar aggregates pre-seal activity.

    Sealed at 10:02, the first admissible bar OPEN is 10:05 -- so the
    10:00-10:05 bar is excluded, and an SL touch at 10:01 can never decide
    this signal.
    """
    key = first_admissible_market_key(
        sealed_at=datetime(2026, 10, 21, 10, 2, tzinfo=UTC),
        analysis_bar_close_time=datetime(2026, 10, 21, 10, 0, tzinfo=UTC),
        timeframe_seconds=_M5,
    )
    assert key == datetime(2026, 10, 21, 10, 5, tzinfo=UTC)
    assert key > datetime(2026, 10, 21, 10, 0, tzinfo=UTC)


def test_seal_just_after_a_boundary_moves_to_the_next_bar() -> None:
    key = first_admissible_market_key(
        sealed_at=datetime(2026, 10, 21, 10, 5, 0, 1000, tzinfo=UTC),
        analysis_bar_close_time=datetime(2026, 10, 21, 10, 0, tzinfo=UTC),
        timeframe_seconds=_M5,
    )
    assert key == datetime(2026, 10, 21, 10, 10, tzinfo=UTC)


def test_the_cut_is_the_later_of_seal_and_analysis_bar_close() -> None:
    key = first_admissible_market_key(
        sealed_at=datetime(2026, 10, 21, 9, 0, tzinfo=UTC),
        analysis_bar_close_time=datetime(2026, 10, 21, 10, 0, tzinfo=UTC),
        timeframe_seconds=_M5,
    )
    assert key == datetime(2026, 10, 21, 10, 0, tzinfo=UTC)


def test_no_deprecated_close_time_threshold_exists() -> None:
    """`first_admissible_close_time` admitted a straddling bar; it is gone."""
    import app.forward_tracking as pkg
    from app.forward_tracking import identity, models, schema

    for module in (pkg, identity, models, schema):
        assert not hasattr(module, "first_admissible_close_time")
    for module in (identity, models, schema):
        text = open(module.__file__, encoding="utf-8").read()
        assert "first_admissible_close_time" not in text or "deprecated" in text
