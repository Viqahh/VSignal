"""Bootstrapping broker history removes the cold start without weakening it.

A live capture is challenge-bound and witnessed. An exported chart file is
attested by the owner and nothing more, so a bootstrapped bar may only ever
sit *behind* the decision bar, and a live capture always wins over one.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from app.local_gold import Journal
from app.local_gold_broker_data import (
    MINIMUM_BROKER_CANDLES,
    NEWEST_BAR_NOT_LIVE,
    InsufficientBrokerHistory,
)
from app.local_gold_history import MAX_IMPORT_ROWS, HistoryRefused, bootstrap, parse
from tests.local_gold.test_broker_only import LAST_BAR, STEP, bar_price, decide, seed
from tests.local_gold.test_local_gold import NOW, alert_policy

ATTESTED = "OWNER-2026-11-16"


def export(bars: int, *, last: datetime = LAST_BAR, base: Decimal = Decimal("2500"),
           header: bool = True, step: timedelta = STEP) -> str:
    """A MetaTrader chart export: date, time, open, high, low, close, volume."""
    lines = ["<DATE>\t<TIME>\t<OPEN>\t<HIGH>\t<LOW>\t<CLOSE>\t<TICKVOL>"] if header else []
    for index in range(bars):
        moment = last - step * (bars - 1 - index)
        price = bar_price(moment, base)
        lines.append(
            f"{moment.strftime('%Y.%m.%d')}\t{moment.strftime('%H:%M:%S')}\t"
            f"{price}\t{price + 3}\t{price - 1}\t{price + 2}\t100"
        )
    return "\n".join(lines) + "\n"


def imported(journal: Journal, text: str, **kw):
    return bootstrap(journal, text, policy=alert_policy(), attestation_id=ATTESTED,
                     now=NOW, **kw)


# --- the cold start is gone -------------------------------------------------


def test_one_live_capture_plus_bootstrap_decides_immediately(tmp_path: Path):
    """The whole point: no 15 hour wait, and still a live decision bar."""
    journal = Journal(tmp_path / "gold.db")
    policy = alert_policy()
    seed(journal, 1)  # one real capture, as a fresh deployment would have
    with pytest.raises(InsufficientBrokerHistory):
        decide(journal, policy, at=NOW)
    # The owner's export covers the bars behind it, up to the one just captured.
    result = imported(journal, export(MINIMUM_BROKER_CANDLES))
    assert result.bars_written == MINIMUM_BROKER_CANDLES - 1  # the live one is kept
    build, newest = decide(journal, policy, at=NOW)
    assert build.analysis.provider == "MT5_BROKER"
    assert newest.open_time == LAST_BAR


def test_the_live_capture_is_never_replaced_by_the_export(tmp_path: Path):
    journal = Journal(tmp_path / "gold.db")
    capture = seed(journal, 1)
    imported(journal, export(MINIMUM_BROKER_CANDLES))
    live = next(
        row for row in journal.closed_candles()
        if row["bar_open_server"] == capture.closed_open_server
    )
    assert live["origin"] == "CAPTURE"
    assert live["close"] == capture.close


def test_a_later_capture_upgrades_a_bootstrapped_bar(tmp_path: Path):
    """Bootstrapped now, captured later: provenance improves, never degrades."""
    journal = Journal(tmp_path / "gold.db")
    imported(journal, export(MINIMUM_BROKER_CANDLES))
    assert all(row["origin"] == "BOOTSTRAP" for row in journal.closed_candles())
    capture = seed(journal, 1)
    upgraded = next(
        row for row in journal.closed_candles()
        if row["bar_open_server"] == capture.closed_open_server
    )
    assert upgraded["origin"] == "CAPTURE"
    assert upgraded["close"] == capture.close


def test_bootstrapped_history_alone_never_decides(tmp_path: Path):
    """Attested history is not evidence: the decision bar must be captured."""
    journal = Journal(tmp_path / "gold.db")
    imported(journal, export(MINIMUM_BROKER_CANDLES))
    with pytest.raises(InsufficientBrokerHistory) as refused:
        decide(journal, alert_policy(), at=NOW)
    assert str(refused.value) == NEWEST_BAR_NOT_LIVE


def test_importing_the_same_export_twice_changes_nothing(tmp_path: Path):
    journal = Journal(tmp_path / "gold.db")
    first = imported(journal, export(MINIMUM_BROKER_CANDLES))
    second = imported(journal, export(MINIMUM_BROKER_CANDLES))
    assert first.bars_written == MINIMUM_BROKER_CANDLES
    assert second.bars_written == 0
    assert len(journal.closed_candles()) == MINIMUM_BROKER_CANDLES


# --- what the import refuses ------------------------------------------------


def test_an_export_contradicting_a_live_capture_is_refused_whole(tmp_path: Path):
    """The one that matters most: this file is not this terminal's history."""
    journal = Journal(tmp_path / "gold.db")
    seed(journal, 1)
    held = len(journal.closed_candles())
    with pytest.raises(HistoryRefused, match="contradicts"):
        imported(journal, export(MINIMUM_BROKER_CANDLES, base=Decimal("1999")))
    assert len(journal.closed_candles()) == held  # nothing written


def test_an_incomplete_candle_is_refused(tmp_path: Path):
    journal = Journal(tmp_path / "gold.db")
    with pytest.raises(HistoryRefused, match="not a completed candle"):
        imported(journal, export(3, last=LAST_BAR + STEP))


@pytest.mark.parametrize(
    "text,expected",
    [
        ("", "no bars"),
        ("2026.09.23\t11:45:00\t2500\t2503\t2499\n", "too few price columns"),
        ("2026.09.23\t11:47:00\t2500\t2503\t2499\t2502\t1\n", "boundary"),
        ("2026.09.23\t11:45:00\t2500\t2499\t2499\t2502\t1\n", "do not contain"),
        ("2026.09.23\t11:45:00\t2500\tnope\t2499\t2502\t1\n", "unreadable high"),
        ("2026.09.23\t11:45:00\t2500\t2503\t2499\t-1\t1\n", "implausible close"),
        ("nonsense\t11:45:00\t2500\t2503\t2499\t2502\t1\n", "unreadable bar timestamp"),
    ],
)
def test_a_malformed_export_is_refused(tmp_path: Path, text: str, expected: str):
    journal = Journal(tmp_path / "gold.db")
    with pytest.raises(HistoryRefused, match=expected):
        imported(journal, text)


def test_bars_out_of_order_or_repeated_are_refused(tmp_path: Path):
    journal = Journal(tmp_path / "gold.db")
    rows = export(3, header=False).splitlines()
    for broken in ("\n".join(reversed(rows)), "\n".join([rows[0], rows[0], rows[1]])):
        with pytest.raises(HistoryRefused, match="strictly increasing"):
            imported(journal, broken + "\n")


def test_an_export_of_another_timeframe_is_refused(tmp_path: Path):
    """M15 bars an hour apart are not an M15 chart, whatever the file is called."""
    journal = Journal(tmp_path / "gold.db")
    hourly = export(3, step=timedelta(hours=1))
    assert imported(journal, hourly).bars_written == 3  # whole periods: a gap, not an error
    off = export(3, step=timedelta(minutes=20))
    with pytest.raises(HistoryRefused, match="boundary|whole number"):
        imported(journal, off)


def test_an_export_for_another_broker_is_refused(tmp_path: Path):
    journal = Journal(tmp_path / "gold.db")
    seed(journal, 1)  # the journal now belongs to Monex-Demo / XAUUSD.m
    with pytest.raises(HistoryRefused, match="outside this journal"):
        bootstrap(journal, export(3), policy=alert_policy(server="Other-Demo"),
                  attestation_id=ATTESTED, now=NOW)


def test_an_approval_for_another_timeframe_is_refused(tmp_path: Path):
    journal = Journal(tmp_path / "gold.db", "H1")
    with pytest.raises(HistoryRefused, match="another timeframe"):
        bootstrap(journal, export(3), policy=alert_policy(), attestation_id=ATTESTED, now=NOW)


def test_an_unattested_import_is_refused(tmp_path: Path):
    journal = Journal(tmp_path / "gold.db")
    with pytest.raises(HistoryRefused, match="attestation"):
        bootstrap(journal, export(3), policy=alert_policy(), attestation_id="   ", now=NOW)


def test_an_oversized_export_is_refused(tmp_path: Path):
    journal = Journal(tmp_path / "gold.db")
    rows = [
        f"{(LAST_BAR - STEP * index).strftime('%Y.%m.%d\t%H:%M:%S')}\t2500\t2503\t2499\t2502"
        for index in reversed(range(MAX_IMPORT_ROWS + 2))
    ]
    with pytest.raises(HistoryRefused, match="exceeds"):
        imported(journal, "\n".join(rows) + "\n")


def test_a_headerless_comma_export_is_read(tmp_path: Path):
    """Older MetaTrader exports carry no header and one combined stamp."""
    journal = Journal(tmp_path / "gold.db")
    rows = [
        f"{(LAST_BAR - STEP * index).strftime('%Y-%m-%dT%H:%M:%S')},2500,2503,2499,2502"
        for index in reversed(range(3))
    ]
    assert imported(journal, "\n".join(rows) + "\n").bars_written == 3


def test_the_import_records_what_it_imported(tmp_path: Path):
    journal = Journal(tmp_path / "gold.db")
    result = imported(journal, export(5))
    assert result.attestation_id == ATTESTED
    assert len(result.source_sha256) == 64
    assert result.first_bar_server == (LAST_BAR - STEP * 4).replace(tzinfo=None)
    assert result.last_bar_server == LAST_BAR.replace(tzinfo=None)
    assert (result.server, result.symbol, result.timeframe) == (
        "Monex-Demo", "XAUUSD.m", "M15"
    )


def test_parse_never_writes(tmp_path: Path):
    journal = Journal(tmp_path / "gold.db")
    assert len(parse(export(5), policy=alert_policy())) == 5
    assert journal.closed_candles() == []


# --- end to end, offline ----------------------------------------------------


def test_a_bootstrapped_deployment_decides_and_updates_gold(monkeypatch, tmp_path: Path):
    """One export plus one live capture: a decision and a /gold view, no provider."""
    from datetime import UTC

    from app.api import local_gold as gold_api

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW

    class NoProvider:
        def __init__(self):
            raise AssertionError("broker-only monitoring must not reach a provider")

    journal = Journal(tmp_path / "gold.db")
    policy = alert_policy()
    capture = seed(journal, 1)
    imported(journal, export(MINIMUM_BROKER_CANDLES))
    journal.set_running(True, NOW, 1200)
    journal.set_consent(True)
    journal.record_owner_attested_binding("a" * 64, NOW)
    monkeypatch.setattr(gold_api, "datetime", Clock)
    monkeypatch.setattr(gold_api, "LiveCrossAssetMarketDataGateway", NoProvider)
    monkeypatch.setenv(gold_api.MARKET_DATA_ENV, gold_api.BROKER_FIRST)

    view = gold_api.check(journal, new_candle_event=True, policy_source=lambda: policy)
    assert view["verification"] == "BROKER_VERIFIED"
    assert view["market_data_provenance"] == "MT5_BROKER"
    assert view["reference_status"] == "NOT_COMPARED"
    # The owner is told the series is mostly attested history, not witnessed.
    assert view["candle_history"] == {
        "CAPTURE": 1, "BOOTSTRAP": MINIMUM_BROKER_CANDLES - 1
    }
    assert view["decision"]["latest_observation"] == (
        capture.closed_open_server.replace(tzinfo=UTC).isoformat().replace("+00:00", "Z")
    )
    # Monitoring runs and the view is stored; nothing alerts and nothing executes.
    assert view["running"] is True and view["alert"] == "SUPPRESSED"
    assert view["delivery"] == "DISABLED"
    assert journal.last_view()["verification"] == "BROKER_VERIFIED"
    from app.local_gold_auto import candidate
    assert candidate(journal, "M15", NOW, policy)[0] is None


def test_a_broker_only_policy_needs_neither_a_reference_basis_nor_a_quote_policy(
    monkeypatch, tmp_path: Path
):
    """Exactly what a broker-only run must be approved for, and nothing more.

    Nothing is compared, so G3's reference basis is not required. Nothing is
    alerted, so G4's quote/spread policy is not required. The host-clock proof
    *is* required, because the bridge never lets a capture state its own
    terminal time.
    """
    from app.api import local_gold as gold_api
    from tests.local_gold.test_local_gold import policy as plain_policy

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW

    broker_only = plain_policy(
        reference_price_basis=None,
        reference_basis_proof_id=None,
        host_clock_proof_id="owner-host-clock-proof",
        max_host_observation_seconds=600,
        max_host_clock_drift_seconds=Decimal("2"),
    )
    assert broker_only.reference_price_basis is None
    assert broker_only.quote_policy_id is None

    journal = Journal(tmp_path / "gold.db")
    seed(journal, 1)
    bootstrap(journal, export(MINIMUM_BROKER_CANDLES), policy=broker_only,
              attestation_id=ATTESTED, now=NOW)
    journal.set_running(True, NOW, 1200)
    monkeypatch.setattr(gold_api, "datetime", Clock)
    monkeypatch.setenv(gold_api.MARKET_DATA_ENV, gold_api.BROKER_FIRST)
    view = gold_api.check(journal, policy_source=lambda: broker_only)
    assert view["verification"] == "BROKER_VERIFIED"
    # Reported, not required: with no quote policy there is nothing to approve
    # a tradable quote against, and nothing asks for one.
    assert view["quote_eligibility"] == "UNAPPROVED"
    assert view["alert"] == "SUPPRESSED" and view["delivery"] == "DISABLED"


# --- native MetaTrader export formats ---------------------------------------


NATIVE_MT5 = (
    "<DATE>\t<TIME>\t<OPEN>\t<HIGH>\t<LOW>\t<CLOSE>\t<TICKVOL>\t<VOL>\t<SPREAD>\n"
    "2026.09.23\t11:15:00\t2560.00\t2562.00\t2558.00\t2561.00\t123\t0\t25\n"
    "2026.09.23\t11:30:00\t2561.00\t2563.00\t2559.00\t2562.00\t145\t0\t24\n"
    "2026.09.23\t11:45:00\t2562.00\t2564.00\t2560.00\t2563.00\t131\t0\t26\n"
)

#: MetaTrader's History Center export: comma separated, no header, and the
#: time without seconds.
NATIVE_HISTORY_CENTER = (
    "2026.09.23,11:15,2560.00,2562.00,2558.00,2561.00,123\n"
    "2026.09.23,11:30,2561.00,2563.00,2559.00,2562.00,145\n"
    "2026.09.23,11:45,2562.00,2564.00,2560.00,2563.00,131\n"
)


@pytest.mark.parametrize("text", [NATIVE_MT5, NATIVE_HISTORY_CENTER])
def test_a_native_metatrader_export_is_read_as_written(tmp_path: Path, text: str):
    """Both shapes MetaTrader actually writes, unedited."""
    journal = Journal(tmp_path / "gold.db")
    result = imported(journal, text)
    assert result.bars_written == 3
    assert result.last_bar_server == LAST_BAR.replace(tzinfo=None)
    newest = journal.closed_candles()[-1]
    assert newest["open"] == Decimal("2562.00")
    assert newest["high"] == Decimal("2564.00")
    assert newest["low"] == Decimal("2560.00")
    assert newest["close"] == Decimal("2563.00")
    assert newest["origin"] == "BOOTSTRAP"


def test_a_windows_line_ending_export_is_read(tmp_path: Path):
    """MetaTrader writes CRLF; splitlines handles it, and nothing else should."""
    journal = Journal(tmp_path / "gold.db")
    assert imported(journal, NATIVE_MT5.replace("\n", "\r\n")).bars_written == 3
