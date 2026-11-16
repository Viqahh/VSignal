import hashlib
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from mt5.local_gold_bridge import SESSION_CLOSED, collect, main, observe, silent_state

from app.local_gold import scheduled_gap


def snapshot() -> str:
    fields = {
        "account_mode": "DEMO",
        "server": "Monex-Demo",
        "symbol": "XAUUSD.m",
        "timestamp_basis": "broker/server chart time; UTC offset and DST UNVERIFIED",
        "quote_freshness": "UNVERIFIED",
        "session_time_basis": "raw broker session seconds; UTC offset UNVERIFIED",
        "tick_time_server": "2026.09.23 10:50:29",
        "tick_time_msc_raw": "1760000000000",
        "bid": "2500.20",
        "ask": "2500.40",
        "digits": "2",
        "point": "0.01",
        "tick_size": "0.01",
        "tick_value": "1",
        "contract_size": "100",
        "volume_min": "0.01",
        "volume_step": "0.01",
        "spread_mode": "FLOATING",
        "spread_points": "20",
        "stops_level_points": "0",
        "freeze_level_points": "0",
        "chart_price_basis": "BID",
        "profit_currency": "USD",
        "session.WEDNESDAY.0": "0,86400",
        "M15.closed_open_server": "2026.09.23 10:30:00",
        "M15.running_open_server": "2026.09.23 10:45:00",
        "M15.open": "2501.00",
        "M15.high": "2502.00",
        "M15.low": "2499.00",
        "M15.close": "2500.00",
        "H1.closed_open_server": "2026.09.23 09:00:00",
        "H1.running_open_server": "2026.09.23 10:00:00",
        "H1.open": "2495.00",
        "H1.high": "2505.00",
        "H1.low": "2490.00",
        "H1.close": "2501.00",
    }
    return "VSignal MT5-2A local broker snapshot\n" + "\n".join(
        f"{key}={value}" for key, value in fields.items()
    )


def test_bridge_collects_raw_time_and_independent_file_provenance(tmp_path: Path):
    path = tmp_path / "VSignal_MT5_2A_XAUUSD_m_1760000000000.txt"
    path.write_text(snapshot())
    observed = datetime(2026, 9, 23, 12, tzinfo=UTC)
    old_mtime = observed - timedelta(hours=1)
    os.utime(path, (old_mtime.timestamp(), old_mtime.timestamp()))
    result = collect(path, before=observed, after=observed + timedelta(seconds=1))
    assert result["server"] == "Monex-Demo"
    assert result["timeframe"] == "M15"
    assert result["chart_price_basis"] == "BID"
    assert result["closed_open_server"] == "2026-09-23T10:30:00"
    assert datetime.fromisoformat(result["file_modified_utc"]).tzinfo == UTC
    assert result["terminal_capture_utc"] is None
    assert result["bridge_read_before_utc"] == observed.isoformat()
    assert result["bridge_read_after_utc"] == (observed + timedelta(seconds=1)).isoformat()
    assert datetime.fromisoformat(result["file_modified_utc"]) == old_mtime
    assert result["nonce"]
    assert result["tick_time_msc_raw"] == 1760000000000
    assert result["snapshot_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    link = tmp_path / "link"
    link.symlink_to(path)
    with pytest.raises(OSError):
        collect(link)
    path.write_text(snapshot().replace("Monex-Demo", "Other-Demo"))
    with pytest.raises(ValueError):
        collect(path)


def test_bridge_rejects_filename_tick_mismatch_and_uses_exact_file_bytes(tmp_path: Path):
    path = tmp_path / "VSignal_MT5_2A_XAUUSD_m_1760000000000.txt"
    path.write_text(snapshot())
    first = collect(path)
    path.write_text(snapshot().replace("bid=2500.20", "bid=2500.21"))
    second = collect(path)
    assert second["snapshot_sha256"] != first["snapshot_sha256"]
    assert second["terminal_capture_utc"] is None
    path.rename(tmp_path / "VSignal_MT5_2A_XAUUSD_m_1760000000001.txt")
    with pytest.raises(ValueError, match="filename"):
        collect(tmp_path / "VSignal_MT5_2A_XAUUSD_m_1760000000001.txt")


@pytest.mark.parametrize("field,value", [
    ("chart_price_basis", "MID"),
    ("tick_time_server", "2026.09.23 10:44:59"),
    ("server", "Other-Demo"),
    ("symbol", "XAUUSD"),
])
def test_bridge_refuses_unbound_tick_bar_or_identity(tmp_path: Path, field: str, value: str):
    path = tmp_path / "VSignal_MT5_2A_XAUUSD_m_1760000000000.txt"
    row = snapshot()
    old_line = next(line for line in row.splitlines() if line.startswith(f"{field}="))
    row = row.replace(old_line, f"{field}={value}")
    path.write_text(row)
    with pytest.raises(ValueError):
        collect(path)


def test_bridge_relays_missing_candles_and_the_backend_refuses_them(tmp_path: Path):
    """The chart series skips closed sessions, so only the schedule can judge a gap."""
    from app.local_gold import BrokerEvidence

    path = tmp_path / "VSignal_MT5_2A_XAUUSD_m_1760000000000.txt"
    path.write_text(
        snapshot().replace(
            "M15.closed_open_server=2026.09.23 10:30:00",
            "M15.closed_open_server=2026.09.23 10:15:00",
        )
    )
    relayed = collect(path)
    assert relayed["closed_open_server"] == "2026-09-23T10:15:00"
    # The snapshot's own schedule has Wednesday open all day, so 10:30 is missing data.
    assert relayed["sessions"] == {"WEDNESDAY": [[0, 86400]]}
    with pytest.raises(ValueError):
        BrokerEvidence.model_validate(relayed)


def test_bridge_preserves_last_and_rejects_missing_or_duplicate_basis(tmp_path: Path):
    path = tmp_path / "VSignal_MT5_2A_XAUUSD_m_1760000000000.txt"
    path.write_text(snapshot().replace("chart_price_basis=BID", "chart_price_basis=LAST"))
    assert collect(path)["chart_price_basis"] == "LAST"
    for raw in (snapshot().replace("chart_price_basis=BID\n", ""),
                snapshot() + "\nchart_price_basis=LAST"):
        path.write_text(raw)
        with pytest.raises(ValueError):
            collect(path)


def test_invalid_snapshot_reports_failure_without_provider_or_terminal_call(
    monkeypatch, tmp_path: Path
):
    path = tmp_path / "bad.txt"
    path.write_text("wrong source")
    called = []

    monkeypatch.setattr("sys.argv", ["bridge", str(path)])
    monkeypatch.setattr(
        "mt5.local_gold_bridge.urlopen",
        lambda request, timeout: called.append(request.full_url),
    )
    assert main() == 2
    assert called == []


def test_watched_disconnect_reports_failure_only_with_explicit_post(monkeypatch, tmp_path: Path):
    called = []
    class Reply:
        status = 200
        def __enter__(self):
            return self
        def __exit__(self, *_args):
            pass
    monkeypatch.setattr("mt5.local_gold_bridge.observe", lambda _, **__: (_ for _ in ()).throw(
        ValueError("no connected snapshot")))
    monkeypatch.setattr("mt5.local_gold_bridge.urlopen", lambda request, timeout: (
        called.append(request.full_url), Reply())[1])
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "b" * 32)
    monkeypatch.setattr("sys.argv", ["bridge", "--watch", str(tmp_path), "--post"])
    assert main() == 2
    assert called == ["http://127.0.0.1:8000/api/local/gold/failure"]


def test_absent_and_malformed_snapshots_report_different_source_failures(
    monkeypatch, tmp_path: Path
):
    """A silent terminal is an outage; a file that never parses is a bad snapshot."""
    posted: list[bytes] = []

    class Reply:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            pass

    def record(request, timeout):
        posted.append(request.data)
        return Reply()

    monkeypatch.setattr("mt5.local_gold_bridge.urlopen", record)
    monkeypatch.setenv("VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN", "b" * 32)
    monkeypatch.setattr("sys.argv", ["bridge", "--watch", str(tmp_path), "--post"])

    # Nothing is ever written: the source is unavailable, not invalid.
    monkeypatch.setattr("mt5.local_gold_bridge.observe", lambda _, **__: (_ for _ in ()).throw(
        TimeoutError("no new snapshot observed")))
    assert main() == 2
    assert json.loads(posted[-1])["reason"] == "SOURCE_UNAVAILABLE"

    # A file appears but never parses: that is a malformed snapshot.
    monkeypatch.setattr("mt5.local_gold_bridge.observe", lambda _, **__: (_ for _ in ()).throw(
        ValueError("new snapshot never became readable")))
    assert main() == 2
    assert json.loads(posted[-1])["reason"] == "INVALID_SNAPSHOT"


def test_watcher_distinguishes_an_empty_folder_from_an_unreadable_snapshot(
    monkeypatch, tmp_path: Path
):
    with pytest.raises(TimeoutError):
        observe(tmp_path, timeout_seconds=1)
    unreadable = tmp_path / "VSignal_MT5_2A_XAUUSD_m_1760000000002.txt"
    monkeypatch.setattr(
        "mt5.local_gold_bridge.time.sleep", lambda _: unreadable.write_text("wrong source")
    )
    with pytest.raises(ValueError, match="never became readable"):
        observe(tmp_path, timeout_seconds=1)


def test_an_injected_clock_stamps_the_read_around_the_file_io(monkeypatch, tmp_path: Path):
    """The read-after reading must be taken after the read, not before it.

    Two readings evaluated at the call site are both taken before any I/O, so
    `bridge_read_after_utc` would describe a read that had not happened yet —
    and the witnessing in `monitor` relies on that stamp being the real end of
    the read. This records how much file I/O had happened at each reading.
    """
    path = tmp_path / "VSignal_MT5_2A_XAUUSD_m_1760000000000.txt"
    path.write_text(snapshot())
    start = datetime(2026, 9, 23, 12, tzinfo=UTC)
    reads: list[int] = []
    done = {"io": 0}
    real_read = os.read

    def traced(fd: int, size: int) -> bytes:
        payload = real_read(fd, size)
        done["io"] += 1
        return payload

    def clock() -> datetime:
        reads.append(done["io"])
        return start + timedelta(seconds=len(reads))

    monkeypatch.setattr("mt5.local_gold_bridge.os.read", traced)

    result = collect(path, clock=clock)

    # The first reading precedes every read; the second follows the one read.
    assert reads == [0, 1]
    assert result["bridge_read_before_utc"] == (start + timedelta(seconds=1)).isoformat()
    assert result["bridge_read_after_utc"] == (start + timedelta(seconds=2)).isoformat()
    assert datetime.fromisoformat(
        result["bridge_read_before_utc"]
    ) < datetime.fromisoformat(result["bridge_read_after_utc"])


def test_explicit_read_stamps_still_win_over_the_clock(tmp_path: Path):
    """Existing callers pass both stamps and are unaffected."""
    path = tmp_path / "VSignal_MT5_2A_XAUUSD_m_1760000000000.txt"
    path.write_text(snapshot())
    observed = datetime(2026, 9, 23, 12, tzinfo=UTC)

    result = collect(
        path,
        before=observed,
        after=observed + timedelta(seconds=1),
        clock=lambda: observed + timedelta(hours=5),
    )

    assert result["bridge_read_before_utc"] == observed.isoformat()
    assert result["bridge_read_after_utc"] == (observed + timedelta(seconds=1)).isoformat()


def test_watcher_binds_new_file_to_host_window_without_claiming_capture_utc(
    monkeypatch, tmp_path: Path
):
    old = tmp_path / "VSignal_MT5_2A_XAUUSD_m_1759999999999.txt"
    old.write_text(snapshot())
    fresh = tmp_path / "VSignal_MT5_2A_XAUUSD_m_1760000000000.txt"
    monkeypatch.setattr("mt5.local_gold_bridge.time.sleep", lambda _: fresh.write_text(snapshot()))
    result = observe(tmp_path, timeout_seconds=1)
    assert result["snapshot_sha256"] == hashlib.sha256(fresh.read_bytes()).hexdigest()
    assert result["terminal_capture_utc"] is None
    assert datetime.fromisoformat(result["host_observed_before_utc"]) <= datetime.fromisoformat(
        result["bridge_read_before_utc"]
    ) <= datetime.fromisoformat(result["bridge_read_after_utc"]) <= datetime.fromisoformat(
        result["host_observed_after_utc"]
    )
    assert result["host_monotonic_elapsed_ns"] > 0


def test_watcher_rejects_ambiguous_or_backwards_host_clock(monkeypatch, tmp_path: Path):
    first = tmp_path / "VSignal_MT5_2A_XAUUSD_m_1760000000000.txt"
    second = tmp_path / "VSignal_MT5_2A_XAUUSD_m_1760000000001.txt"
    def write_two(_):
        first.write_text(snapshot())
        second.write_text(snapshot())
    monkeypatch.setattr("mt5.local_gold_bridge.time.sleep", write_two)
    with pytest.raises(ValueError, match="ambiguous"):
        observe(tmp_path, timeout_seconds=1)
    second.unlink()
    first.unlink()
    monkeypatch.setattr("mt5.local_gold_bridge.time.sleep", lambda _: first.write_text(snapshot()))
    times = iter([
        datetime(2026, 9, 23, 12, tzinfo=UTC),
        datetime(2026, 9, 23, 12, 0, 1, tzinfo=UTC),
        datetime(2026, 9, 23, 12, 0, 2, tzinfo=UTC),
        datetime(2026, 9, 23, 11, 59, tzinfo=UTC),
    ])
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return next(times)
    monkeypatch.setattr("mt5.local_gold_bridge.datetime", Clock)
    with pytest.raises(ValueError, match="clock moved backwards"):
        observe(tmp_path, timeout_seconds=1)


@pytest.mark.parametrize(
    ("calendar", "offset"),
    [
        ({day: [[0, 86400]] for day in ("MONDAY", "WEDNESDAY", "FRIDAY")}, 0),
        ({"WEDNESDAY": [[0, 41400], [42300, 86400]]}, 0),
        ({"WEDNESDAY": [[0, 126000]]}, 0),
        ({"SATURDAY": [[0, 86400]]}, 0),
        ({"WEDNESDAY": [[0, 86400]]}, 7200),
    ],
)
def test_the_bridges_session_rule_agrees_with_the_engines(calendar: dict, offset: int):
    """The bridge cannot import the engine, so its copy of the rule is pinned here.

    `mt5/` stays dependency-free for the static CI job, so the raw-broker session
    overlap exists in both places. This is the only test that can see both, and
    it fails if they ever drift. Neither side derives a UTC offset: the offset
    here is an input, exactly as an approved policy value would be.
    """
    window = timedelta(minutes=15)
    for step in range(8):
        opened = datetime(2026, 9, 23, 10, 45, tzinfo=UTC) + step * window
        broker_open = (opened + timedelta(seconds=offset)).replace(tzinfo=None)
        sessions = {day: [tuple(item) for item in ranges] for day, ranges in calendar.items()}
        # scheduled_gap asks whether every candle between the two is shut, so
        # one window's worth of it is the same question silent_state asks.
        engine_closed = scheduled_gap(broker_open - window, broker_open + window, sessions)
        bridge_closed = silent_state(opened, calendar, offset) == SESSION_CLOSED
        assert engine_closed == bridge_closed
