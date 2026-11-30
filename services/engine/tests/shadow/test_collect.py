"""The unattended collector: idempotent, fails closed, recovers, and stays private."""

import fcntl
import json
import os
from datetime import UTC, datetime, timedelta

import pytest

np = pytest.importorskip("numpy")

from research.adaptive_mvp import data, sim  # noqa: E402
from research.shadow import collect, run  # noqa: E402
from tests.adaptive_mvp.test_research_sim import bars  # noqa: E402
from tests.shadow.test_shadow import spec  # noqa: E402

# Mon 30 Dec 2024 server time, so warm-up precedes FROM; market-closed minutes are removed.
RAW = bars(40000, seed=9)
UTC_T = data.to_utc(RAW["t"])
OPEN = np.array([
    not (w.weekday() == 5 or (w.weekday() == 4 and w.hour >= 22)
         or (w.weekday() == 6 and w.hour < 23) or w.hour == 22)
    for w in (datetime.fromtimestamp(int(x), UTC) for x in UTC_T)])
FULL = RAW[OPEN]
G = {"min_trades": 10**6, "min_days": 0}


@pytest.fixture
def world(tmp_path, monkeypatch):
    class World:
        root = tmp_path / "shadow"
        m1 = FULL
        specs = [spec(id="ctl", control=None, gates={**spec()["gates"], **G}),
                 spec(id="cand", control="ctl", geometry="ATR3_2R",
                      gates={**spec()["gates"], **G})]

        def pass_(self, now):
            return collect.collect(now, self.root, self.specs)
    w = World()

    def stable(forward_from, now):
        m1 = w.m1[data.to_utc(w.m1["t"]) <= int(now.timestamp())]
        return (m1, None) if len(m1) else (None, "SOURCE_MISSING")
    monkeypatch.setattr(collect, "stable_bars", stable)
    return w


NOW = datetime(2025, 1, 15, 12, tzinfo=UTC)


def ledger(w, cid="cand"):
    return (w.root / f"{cid}.ndjson").read_bytes()


def test_repeated_passes_add_nothing_and_later_ones_only_append(world):
    a = world.pass_(NOW)
    assert a["state"] == "OK", a
    first = ledger(world)
    b = world.pass_(NOW + timedelta(minutes=5))
    assert b["results"]["cand"]["appended"] == 0 and ledger(world) == first
    # A Mac asleep for four days catches up in one pass.
    c = world.pass_(NOW + timedelta(days=4))
    assert c["results"]["cand"]["appended"] > 0 and ledger(world).startswith(first)


def test_a_missed_run_changes_no_record(world, tmp_path):
    for d in range(8):
        world.pass_(NOW + timedelta(days=d))
    daily = [json.loads(x)["record"] for x in ledger(world).splitlines()]
    world.root = tmp_path / "once"
    world.pass_(NOW + timedelta(days=7))
    assert [json.loads(x)["record"] for x in ledger(world).splitlines()] == daily


def test_bars_younger_than_the_hold_are_never_judged(world):
    world.pass_(NOW)
    limit = (NOW - collect.HOLD).timestamp()
    for line in ledger(world).splitlines():
        row = json.loads(line)
        assert row["record"]["signal_utc"] <= limit and row["data_through_utc"] <= limit


def test_stale_data_is_reported_and_nothing_is_invented(world):
    world.m1 = FULL[data.to_utc(FULL["t"]) <= sim.ts("2025-01-10")]
    s = world.pass_(NOW)
    assert s["state"] == "STALE_DATA" and s["needs_attention"]
    last = max(json.loads(x)["record"]["signal_utc"] for x in ledger(world).splitlines())
    assert last <= sim.ts("2025-01-10")
    before = ledger(world)
    assert world.pass_(NOW + timedelta(days=1))["state"] == "STALE_DATA"
    assert ledger(world) == before
    world.m1 = FULL  # the terminal comes back
    assert world.pass_(NOW + timedelta(days=1))["state"] == "OK"
    assert ledger(world).startswith(before) and len(ledger(world)) > len(before)


def test_a_weekend_is_not_stale():
    fri = int(datetime(2025, 1, 10, 21, 59, tzinfo=UTC).timestamp())
    sun = int(datetime(2025, 1, 12, 23, 1, tzinfo=UTC).timestamp())
    assert collect.market_open_seconds(fri, sun) < 300
    assert collect.gaps(np.array([fri, sun]), 0) == []


def test_a_fresh_hole_holds_and_a_backfill_is_then_accepted(world):
    t = data.to_utc(FULL["t"])
    a, b = sim.ts("2025-01-14") + 3600, sim.ts("2025-01-14") + 5 * 3600
    world.m1 = FULL[(t < a) | (t > b)]
    s = world.pass_(NOW + timedelta(days=1))
    assert s["state"] == "DATA_GAP_HOLD" and len(s["gaps"]) == 1
    assert all(json.loads(x)["record"]["signal_utc"] <= a for x in ledger(world).splitlines())
    held = ledger(world)
    world.m1 = FULL
    s = world.pass_(NOW + timedelta(days=2))
    assert s["state"] == "OK" and ledger(world).startswith(held)


def test_an_old_hole_is_accepted_as_missing_not_filled(world):
    t = data.to_utc(FULL["t"])
    a, b = sim.ts("2025-01-08") + 3600, sim.ts("2025-01-08") + 5 * 3600
    world.m1 = FULL[(t < a) | (t > b)]
    s = world.pass_(NOW + timedelta(days=3))
    assert s["state"] == "OK" and len(s["gaps"]) == 1
    assert not any(a < json.loads(x)["record"].get("trade", {}).get("entry_utc", 0) < b
                   for x in ledger(world).splitlines())


def test_revised_bars_stop_the_collector_and_keep_the_ledger(world):
    world.pass_(NOW)
    before = ledger(world)
    world.m1 = FULL.copy()
    k = data.to_utc(FULL["t"]) > sim.ts("2025-01-09")
    for f in ("o", "h", "l", "c"):
        world.m1[f][k] += 4
    s = world.pass_(NOW + timedelta(days=1))
    assert s["state"] == "REVISED" and s["needs_attention"] and ledger(world) == before


def test_truncation_after_a_pass_is_detected_and_a_backup_restores_it(world):
    s = world.pass_(NOW)
    path = world.root / "cand.ndjson"
    lines = path.read_bytes().splitlines(keepends=True)
    path.write_bytes(b"".join(lines[:-2]))
    assert world.pass_(NOW)["state"] == "REVISED"
    path.write_bytes((world.root / "backups" / s["backup"] / "cand.ndjson").read_bytes())
    assert world.pass_(NOW)["state"] == "OK"
    (world.root / "ctl.ndjson").unlink()
    assert world.pass_(NOW)["state"] == "REVISED"


def test_a_line_torn_by_a_power_cut_is_dropped_and_rewritten(world):
    world.pass_(NOW)
    whole = ledger(world)
    later = world.pass_(NOW + timedelta(days=2))
    path = world.root / "cand.ndjson"
    full = ledger(world)
    # The crash happened before that pass finished, so only the earlier pins exist.
    path.write_bytes(full[:len(whole) + 40])
    status = json.loads((world.root / "status.json").read_text())
    status["heads"]["cand"] = {"rows": whole.count(b"\n"),
                               "head": json.loads(whole.splitlines()[-1])["hash"]}
    (world.root / "status.json").write_text(json.dumps(status))
    s = world.pass_(NOW + timedelta(days=2))
    assert later["state"] == s["state"] == "OK" and s["torn_tail_removed"] == ["cand.ndjson"]
    assert ledger(world).startswith(whole)
    assert [json.loads(x)["record"] for x in ledger(world).splitlines()] == [
        json.loads(x)["record"] for x in full.splitlines()]


def test_files_are_private_and_backups_are_bounded(world, monkeypatch):
    monkeypatch.setattr(collect, "KEEP_BACKUPS", 3)
    for d in range(6):
        world.pass_(NOW + timedelta(days=d))
    kept = sorted((world.root / "backups").iterdir())
    assert len(kept) == 3
    assert (kept[-1] / "cand.ndjson").read_bytes() == ledger(world)
    for p in [world.root, *world.root.rglob("*")]:
        assert p.stat().st_mode & 0o077 == 0, p


def test_two_collectors_cannot_run_at_once(world):
    world.pass_(NOW)
    with (world.root / "collector.lock").open("w") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        assert world.pass_(NOW) == {"state": "ALREADY_RUNNING"}


def test_before_the_window_nothing_is_recorded(world):
    s = world.pass_(datetime(2025, 1, 5, tzinfo=UTC))
    assert s["state"] == "NOT_OPEN" and not list(world.root.glob("*.ndjson"))
    assert not s["needs_attention"]


def history(folder, symbol="XAUUSD.m", kind="History", year=2025):
    folder.mkdir(parents=True, exist_ok=True)
    head = bytearray(0xE4)
    head[0x84:0x84 + 2 * len(kind)] = kind.encode("utf-16-le")
    head[0xA4:0xA4 + 2 * len(symbol)] = symbol.encode("utf-16-le")
    f = folder / f"{year}.hcc"
    f.write_bytes(bytes(head))
    return f


def test_a_source_changing_while_read_or_absent_is_not_used(tmp_path, monkeypatch):
    folder = tmp_path / "Monex-Demo/history/XAUUSD.m"
    f = history(folder)
    monkeypatch.setattr(data, "SOURCE", folder)
    monkeypatch.setattr(run, "bars", lambda *_: FULL)
    assert collect.stable_bars(0, NOW)[1] is None

    def read(*_):
        os.utime(f, (1, 1))
        return FULL
    monkeypatch.setattr(run, "bars", read)
    assert collect.stable_bars(0, NOW) == (None, "SOURCE_UNSTABLE")
    f.unlink()
    assert collect.stable_bars(0, NOW) == (None, "SOURCE_MISSING")


@pytest.mark.parametrize(("folder", "symbol", "kind", "state"), [
    ("Monex-Live/history/XAUUSD.m", "XAUUSD.m", "History", "SOURCE_MISMATCH"),
    ("Monex-Demo/history/XAUUSD.m", "XAUUSD", "History", "SOURCE_MISMATCH"),
    ("Monex-Demo/history/XAUUSD.m", "XAUUSD.m", "HistoryCache", "SOURCE_MISMATCH"),
])
def test_another_server_symbol_or_file_kind_is_refused(
    tmp_path, monkeypatch, folder, symbol, kind, state,
):
    history(tmp_path / folder, symbol, kind)
    monkeypatch.setattr(data, "SOURCE", tmp_path / folder)
    monkeypatch.setattr(run, "bars", lambda *_: FULL)
    assert collect.stable_bars(0, NOW) == (None, state)


def test_an_unusable_source_appends_nothing_and_asks_for_attention(world, monkeypatch):
    world.pass_(NOW)
    before = ledger(world)
    for state in ("SOURCE_MISSING", "SOURCE_UNSTABLE", "SOURCE_MISMATCH"):
        monkeypatch.setattr(collect, "stable_bars", lambda *_, s=state: (None, s))
        s = world.pass_(NOW + timedelta(days=3))
        assert s["state"] == state and s["needs_attention"] and s["results"] == {}
        assert ledger(world) == before


def test_a_stale_pass_appends_only_what_was_already_settled(world):
    """Documented: STALE_DATA warns about the future, it does not discard settled bars."""
    world.m1 = FULL[data.to_utc(FULL["t"]) <= sim.ts("2025-01-13")]
    s = world.pass_(NOW + timedelta(days=2))
    assert s["state"] == "STALE_DATA" and s["results"]["cand"]["appended"] > 0
    again = world.pass_(NOW + timedelta(days=3))
    assert again["state"] == "STALE_DATA" and again["results"]["cand"]["appended"] == 0


def test_stale_outranks_a_gap_hold_and_the_hold_still_applies(world):
    t = data.to_utc(FULL["t"])
    a, b = sim.ts("2025-01-13") + 3600, sim.ts("2025-01-13") + 5 * 3600
    world.m1 = FULL[((t < a) | (t > b)) & (t <= sim.ts("2025-01-14"))]
    s = world.pass_(NOW + timedelta(days=3))
    assert s["state"] == "STALE_DATA" and len(s["gaps"]) == 1
    assert all(json.loads(x)["record"]["signal_utc"] <= a for x in ledger(world).splitlines())


def test_the_frozen_source_is_the_default_terminal_not_the_isolated_one():
    path = str(data.SOURCE)
    assert path.endswith("net.metaquotes.wine.metatrader5/drive_c/Program Files/MetaTrader 5/"
                         "Bases/Monex-Demo/history/XAUUSD.m")
    assert "VSignal-MT5-Demo-Offline" not in path


def test_a_definition_changed_after_freezing_records_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(collect.freeze, "code_digest", lambda: "0" * 64)
    s = collect.collect(datetime(2026, 12, 1, tzinfo=UTC), tmp_path)
    assert s["state"] == "ERROR" and "changed after freezing" in s["detail"]
    assert not list(tmp_path.glob("*.ndjson"))


def _t(s):
    return int(datetime.fromisoformat(s + "+00:00").timestamp())


def test_the_dated_thanksgiving_2026_closures_are_not_gaps_or_stale():
    # Real Monex-Demo boundaries: last bar 19:29 Thu, reopen 23:01; last bar 19:44 Fri.
    thu = np.array([_t("2026-11-26T19:29"), _t("2026-11-26T23:01")])
    fri = np.array([_t("2026-11-27T19:44"), _t("2026-11-29T23:01")])
    assert collect.gaps(thu, 0) == [] and collect.gaps(fri, 0) == []
    assert collect.market_open_seconds(*fri) == 120


def test_a_hole_beyond_a_known_closure_still_holds():
    early = np.array([_t("2026-11-26T18:00"), _t("2026-11-26T23:01")])  # 90 extra minutes
    late = np.array([_t("2026-11-26T19:29"), _t("2026-11-27T00:30")])  # 91 extra minutes
    other_year = np.array([_t("2027-11-25T19:29"), _t("2027-11-25T23:01")])  # no entry
    for hole in (early, late, other_year):
        assert collect.gaps(hole, 0) == [tuple(int(x) for x in hole)]
