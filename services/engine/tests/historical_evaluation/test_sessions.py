from __future__ import annotations

from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from app.historical_evaluation.sessions import (
    HISTORICAL_SESSION_POLICY_VERSION,
    NYSE_EARLY_CLOSES_2022_2024,
    SessionExpectation,
    SessionFamily,
    VerifiedCalendarState,
    classify_session_time,
    historical_session_expectation,
)


def test_crypto_is_continuous_across_weekends_and_missing_bars_are_gaps() -> None:
    for key in (
        datetime(2024, 1, 5, 23, 59, tzinfo=UTC),
        datetime(2024, 1, 6, 0, 0, tzinfo=UTC),
        datetime(2024, 1, 7, 0, 0, tzinfo=UTC),
    ):
        assert classify_session_time(
            family=SessionFamily.CRYPTO_24_7, timeframe="M1", key=key
        ) is SessionExpectation.EXPECTED_BAR
    assert classify_session_time(
        family=SessionFamily.CRYPTO_24_7, timeframe="D1", key=date(2024, 1, 6)
    ) is SessionExpectation.EXPECTED_BAR


def test_crypto_rejects_noncanonical_grid_or_time_representation() -> None:
    with pytest.raises(ValueError, match="off the H1 UTC grid"):
        classify_session_time(
            family=SessionFamily.CRYPTO_24_7,
            timeframe="H1",
            key=datetime(2024, 1, 1, 0, 30, tzinfo=UTC),
        )
    with pytest.raises(ValueError, match="timezone-aware UTC"):
        classify_session_time(
            family=SessionFamily.CRYPTO_24_7,
            timeframe="M1",
            key=datetime(2024, 1, 1),
        )
    with pytest.raises(ValueError, match="timezone-aware UTC"):
        classify_session_time(
            family=SessionFamily.CRYPTO_24_7,
            timeframe="M1",
            key=datetime(2024, 1, 1, tzinfo=timezone(timedelta(hours=1))),
        )


def test_d1_uses_a_date_key_not_an_invented_datetime() -> None:
    with pytest.raises(TypeError, match="D1 session keys must be dates"):
        classify_session_time(
            family=SessionFamily.CRYPTO_24_7,
            timeframe="D1",
            key=datetime(2024, 1, 1, tzinfo=UTC),
        )


def test_a10b3c_otc_policy_is_versioned_and_conservative_about_sunday() -> None:
    assert HISTORICAL_SESSION_POLICY_VERSION == "a10-cross-asset-session-policy-v0.1"
    assert historical_session_expectation(
        family=SessionFamily.OTC_WEEKDAY,
        timeframe="H1",
        key=datetime(2024, 1, 7, 0, tzinfo=UTC),
    ) is SessionExpectation.EXPECTED_BAR
    assert historical_session_expectation(
        family=SessionFamily.OTC_WEEKDAY,
        timeframe="H1",
        key=datetime(2024, 1, 6, 0, tzinfo=UTC),
    ) is SessionExpectation.EXPECTED_MARKET_CLOSURE


def test_a10b3c_nyse_calendar_counts_early_close_as_a_d1_session() -> None:
    early_close = date(2024, 11, 29)
    assert early_close in NYSE_EARLY_CLOSES_2022_2024
    assert historical_session_expectation(
        family=SessionFamily.CASH_INDEX_EXCHANGE,
        timeframe="D1",
        key=early_close,
    ) is SessionExpectation.EXPECTED_BAR
    assert historical_session_expectation(
        family=SessionFamily.CASH_INDEX_EXCHANGE,
        timeframe="D1",
        key=date(2024, 11, 28),
    ) is SessionExpectation.EXPECTED_MARKET_CLOSURE
    assert historical_session_expectation(
        family=SessionFamily.CASH_INDEX_EXCHANGE,
        timeframe="H1",
        key=datetime(2024, 11, 29, 15, tzinfo=UTC),
    ) is SessionExpectation.UNVERIFIED_SESSION_POLICY


def test_otc_weekend_is_closure_but_unverified_weekday_fails_closed() -> None:
    saturday = datetime(2024, 1, 6, 12, tzinfo=UTC)
    wednesday = datetime(2024, 1, 3, 12, tzinfo=UTC)
    assert classify_session_time(
        family=SessionFamily.OTC_WEEKDAY, timeframe="H1", key=saturday
    ) is SessionExpectation.EXPECTED_MARKET_CLOSURE
    assert classify_session_time(
        family=SessionFamily.OTC_WEEKDAY, timeframe="H1", key=wednesday
    ) is SessionExpectation.UNVERIFIED_SESSION_POLICY
    assert classify_session_time(
        family=SessionFamily.OTC_WEEKDAY,
        timeframe="H1",
        key=wednesday,
        verified_calendar_state=VerifiedCalendarState.OPEN,
    ) is SessionExpectation.EXPECTED_BAR


def test_otc_sunday_rollover_and_d1_remain_unverified_without_calendar() -> None:
    assert classify_session_time(
        family=SessionFamily.OTC_WEEKDAY,
        timeframe="M15",
        key=datetime(2024, 1, 7, 22, tzinfo=UTC),
    ) is SessionExpectation.UNVERIFIED_SESSION_POLICY
    assert classify_session_time(
        family=SessionFamily.OTC_WEEKDAY,
        timeframe="D1",
        key=date(2024, 1, 3),
    ) is SessionExpectation.UNVERIFIED_SESSION_POLICY


def test_cash_index_overnight_or_holiday_is_never_guessed() -> None:
    weekday = datetime(2024, 7, 4, 14, tzinfo=UTC)
    assert classify_session_time(
        family=SessionFamily.CASH_INDEX_EXCHANGE, timeframe="H1", key=weekday
    ) is SessionExpectation.UNVERIFIED_SESSION_POLICY
    assert classify_session_time(
        family=SessionFamily.CASH_INDEX_EXCHANGE,
        timeframe="H1",
        key=weekday,
        verified_calendar_state=VerifiedCalendarState.CLOSED,
    ) is SessionExpectation.EXPECTED_MARKET_CLOSURE
    assert classify_session_time(
        family=SessionFamily.CASH_INDEX_EXCHANGE,
        timeframe="H1",
        key=weekday,
        verified_calendar_state=VerifiedCalendarState.OPEN,
    ) is SessionExpectation.EXPECTED_BAR


def test_cash_index_weekend_is_known_closure_for_intraday_and_d1() -> None:
    assert classify_session_time(
        family=SessionFamily.CASH_INDEX_EXCHANGE,
        timeframe="M30",
        key=datetime(2024, 1, 6, 14, tzinfo=UTC),
    ) is SessionExpectation.EXPECTED_MARKET_CLOSURE
    assert classify_session_time(
        family=SessionFamily.CASH_INDEX_EXCHANGE,
        timeframe="D1",
        key=date(2024, 1, 7),
    ) is SessionExpectation.EXPECTED_MARKET_CLOSURE
