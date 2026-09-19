"""A3B2's frozen v0.1 freshness/clock-skew contract (`check_freshness`),
exercised against a fixed injected UTC clock. Fully offline.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.reference_quotes.errors import ReferenceQuoteInvalid, ReferenceQuoteStale
from app.reference_quotes.models import (
    BINANCE_SPOT_LAST_TRADE,
    REFERENCE_QUOTE_MAX_AGE_SECONDS,
    REFERENCE_QUOTE_MAX_FUTURE_SKEW_SECONDS,
    QuoteObservation,
)
from app.reference_quotes.service import check_freshness

REFERENCE_TIME = datetime(2024, 6, 1, 12, 0, 0, tzinfo=UTC)


def _observation(as_of: datetime, price: str = "100") -> QuoteObservation:
    return QuoteObservation(
        symbol="BTCUSDT", price=Decimal(price), source=BINANCE_SPOT_LAST_TRADE, as_of=as_of
    )


def test_frozen_constants_are_exact():
    assert REFERENCE_QUOTE_MAX_AGE_SECONDS == 30
    assert REFERENCE_QUOTE_MAX_FUTURE_SKEW_SECONDS == 5


def test_quote_age_zero_seconds_accepted():
    check_freshness(_observation(REFERENCE_TIME), REFERENCE_TIME)  # no raise


def test_quote_age_exactly_30_seconds_accepted():
    as_of = REFERENCE_TIME - timedelta(seconds=30)
    check_freshness(_observation(as_of), REFERENCE_TIME)  # no raise


def test_quote_age_30_seconds_plus_one_microsecond_rejected_stale():
    as_of = REFERENCE_TIME - timedelta(seconds=30, microseconds=1)
    with pytest.raises(ReferenceQuoteStale) as excinfo:
        check_freshness(_observation(as_of), REFERENCE_TIME)
    assert excinfo.value.code == "REFERENCE_QUOTE_STALE"


def test_quote_5_seconds_in_future_accepted():
    as_of = REFERENCE_TIME + timedelta(seconds=5)
    check_freshness(_observation(as_of), REFERENCE_TIME)  # no raise


def test_quote_more_than_5_seconds_future_rejected():
    as_of = REFERENCE_TIME + timedelta(seconds=5, microseconds=1)
    with pytest.raises(ReferenceQuoteStale):
        check_freshness(_observation(as_of), REFERENCE_TIME)


def test_exact_quote_timestamp_preserved_never_replaced_with_receipt_time():
    as_of = REFERENCE_TIME - timedelta(seconds=10)
    observation = _observation(as_of)
    check_freshness(observation, REFERENCE_TIME)
    # check_freshness never mutates the observation.
    assert observation.as_of == as_of


def test_naive_observation_timestamp_rejected_as_invalid():
    naive = datetime(2024, 6, 1, 12, 0, 0)  # no tzinfo
    with pytest.raises(ReferenceQuoteInvalid):
        check_freshness(_observation(naive), REFERENCE_TIME)


def test_non_utc_offset_observation_timestamp_rejected_as_invalid():
    from datetime import timezone

    offset_time = datetime(2024, 6, 1, 12, 0, 0, tzinfo=timezone(timedelta(hours=7)))
    with pytest.raises(ReferenceQuoteInvalid):
        check_freshness(_observation(offset_time), REFERENCE_TIME)


def test_naive_reference_time_rejected_as_invalid():
    naive_reference = datetime(2024, 6, 1, 12, 0, 0)
    with pytest.raises(ReferenceQuoteInvalid):
        check_freshness(_observation(REFERENCE_TIME), naive_reference)
