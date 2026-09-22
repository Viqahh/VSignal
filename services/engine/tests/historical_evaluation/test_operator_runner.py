"""D149 §19 -- offline tests for the A10B2B2 operator runner.

Zero network calls: the provider is a fake, the accepted production
functions are spied on, and every root is a `tmp_path`. Nothing here
touches Binance.
"""

from __future__ import annotations

import importlib.util
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.historical_evaluation.dataset import CANONICAL_SERIES_KEYS, DatasetSeriesKey
from app.historical_evaluation.persistence import (
    COMPLETE,
    IN_PROGRESS,
    SeriesState,
    series_paths,
    write_series_state,
)

from .acquisition_helpers import kline_row, to_ms

ENGINE_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ENGINE_ROOT / "scripts" / "materialize_a10_historical_dataset.py"


def load_runner():
    """Import the operator script by path; it lives outside the package."""
    spec = importlib.util.spec_from_file_location("a10_operator", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["a10_operator"] = module
    spec.loader.exec_module(module)
    return module


runner = load_runner()
M1_MS = 60_000


class FakePreflightProvider:
    """Returns rows for the exact requested half-open range."""

    def __init__(self, rows=None, *, opens=None):
        base = to_ms(datetime(2022, 1, 1, tzinfo=UTC))
        self._opens = opens if opens is not None else [base + i * M1_MS for i in range(5)]
        self._rows = rows
        self.calls: list[dict] = []

    def fetch_klines(self, **kwargs):
        self.calls.append(kwargs)
        if self._rows is not None:
            return self._rows
        return [kline_row(open_ms, M1_MS) for open_ms in self._opens]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


# --------------------------------------------------------------------------- #
# 1-4, 15: root safety
# --------------------------------------------------------------------------- #


def test_01_a_root_inside_the_repository_is_rejected():
    for inside in (
        runner.REPO_ROOT,
        runner.REPO_ROOT / "services" / "engine" / "data",
        runner.REPO_ROOT / "apps" / "web" / "data",
        runner.REPO_ROOT / "services" / "data",
        runner.REPO_ROOT / "research",
        runner.REPO_ROOT / "a10-data",
    ):
        with pytest.raises(runner.OperatorError, match="inside the repository"):
            runner.resolve_root(str(inside))


def test_02_an_explicit_external_root_is_accepted(tmp_path):
    resolved = runner.resolve_root(str(tmp_path / "a10"))
    assert resolved.is_absolute()
    assert runner.REPO_ROOT not in resolved.parents


def test_02b_the_recommended_operator_root_resolves_outside_the_repository():
    recommended = runner.REPO_ROOT.parent / "VSignal-data" / "a10" / "historical-dataset-v0.1"
    resolved = runner.resolve_root(str(recommended))
    assert runner.REPO_ROOT not in resolved.parents and resolved != runner.REPO_ROOT


def test_03_an_unrelated_non_empty_root_is_rejected(tmp_path):
    root = tmp_path / "someone-elses-folder"
    root.mkdir()
    (root / "holiday-photos.txt").write_text("not a dataset")
    with pytest.raises(runner.OperatorError, match="non-empty directory"):
        runner.check_existing_root(root)


def test_03b_an_empty_or_snapshotted_root_is_accepted(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    runner.check_existing_root(empty)  # no raise

    resumable = tmp_path / "resumable"
    resumable.mkdir()
    (resumable / "snapshot.json").write_text("{}")
    (resumable / "series").mkdir()
    runner.check_existing_root(resumable)  # no raise


def test_04_no_destructive_force_or_reset_mode_exists():
    source = SCRIPT.read_text()
    for forbidden in ("--force", "--reset", "shutil.rmtree", "rmtree", "unlink("):
        assert forbidden not in source, f"operator must not offer {forbidden}"

    parser = runner.build_parser()
    help_text = parser.format_help()
    assert "--force" not in help_text
    assert set(parser._subparsers._group_actions[0].choices) == {
        "preflight",
        "materialize",
        "verify",
        "status",
    }


def test_14_the_cli_requires_an_explicit_command():
    with pytest.raises(SystemExit) as exc:
        runner.build_parser().parse_args([])
    assert exc.value.code != 0


@pytest.mark.parametrize("command", ["materialize", "verify", "status"])
def test_15_every_root_command_requires_an_explicit_root(command):
    with pytest.raises(SystemExit) as exc:
        runner.build_parser().parse_args([command])
    assert exc.value.code != 0
    # And there is no default root hiding in the parser.
    parsed = runner.build_parser().parse_args([command, "--root", "/tmp/x"])
    assert parsed.root == "/tmp/x"


# --------------------------------------------------------------------------- #
# 5-7: orchestration order and trust boundaries
# --------------------------------------------------------------------------- #


def test_05_materialize_acquires_then_verifies_in_that_order(tmp_path, monkeypatch):
    calls: list[str] = []

    monkeypatch.setattr(runner, "BinanceSpotProvider", lambda url: FakePreflightProvider())
    monkeypatch.setattr(
        runner,
        "acquire_production_dataset",
        lambda provider, root: calls.append("acquire"),
    )

    class FakeManifest:
        dataset_version = "historical-dataset-v0.1"
        provider_identity = "BINANCE_SPOT_PUBLIC_KLINES"
        window_start = datetime(2022, 1, 1, tzinfo=UTC)
        window_end = datetime(2025, 1, 1, tzinfo=UTC)
        series_summaries = ()
        dataset_hash = "a" * 64

    def fake_verify(root):
        calls.append("verify")
        return FakeManifest()

    monkeypatch.setattr(runner, "verify_persisted_dataset", fake_verify)

    assert runner.run_materialize(tmp_path / "a10") == 0
    assert calls == ["acquire", "verify"]


def test_06_verify_never_fetches_from_a_provider(tmp_path, monkeypatch):
    def exploding_provider(*args, **kwargs):
        raise AssertionError("verify must not construct a provider")

    monkeypatch.setattr(runner, "BinanceSpotProvider", exploding_provider)
    monkeypatch.setattr(
        runner, "acquire_production_dataset", lambda *a, **k: pytest.fail("no acquisition")
    )

    seen = {}

    class FakeManifest:
        dataset_version = "historical-dataset-v0.1"
        provider_identity = "BINANCE_SPOT_PUBLIC_KLINES"
        window_start = datetime(2022, 1, 1, tzinfo=UTC)
        window_end = datetime(2025, 1, 1, tzinfo=UTC)
        series_summaries = ()
        dataset_hash = "b" * 64

    def fake_verify(root):
        seen["root"] = root
        return FakeManifest()

    monkeypatch.setattr(runner, "verify_persisted_dataset", fake_verify)
    assert runner.run_verify(tmp_path) == 0
    assert seen["root"] == tmp_path


def test_07_status_never_verifies_and_labels_itself(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(
        runner,
        "verify_persisted_dataset",
        lambda root: pytest.fail("status must not verify the dataset"),
    )
    monkeypatch.setattr(
        runner,
        "BinanceSpotProvider",
        lambda *a, **k: pytest.fail("status must not construct a provider"),
    )

    assert runner.run_status(tmp_path) == 0
    out = capsys.readouterr().out
    assert "OPERATIONAL STATUS — NOT DATASET VERIFICATION" in out
    # It must not imply dataset evidence.
    assert "dataset hash" not in out.lower() or "established only by `verify`" in out
    for forbidden in ("win rate", "signal coverage", "accuracy", "profitab"):
        assert forbidden not in out.lower()


def test_08_status_distinguishes_the_three_series_states(tmp_path, capsys):
    started = CANONICAL_SERIES_KEYS[0]
    finished = CANONICAL_SERIES_KEYS[1]

    def state_for(key: DatasetSeriesKey, status: str, candles: int) -> SeriesState:
        return SeriesState(
            symbol=key.symbol,
            timeframe=key.timeframe,
            status=status,
            next_request_start_ms=to_ms(datetime(2025, 1, 1, tzinfo=UTC)),
            committed_byte_offset=10 * candles,
            committed_candle_count=candles,
            last_open_time="2022-01-01T00:00:00.000000Z",
        )

    write_series_state(series_paths(tmp_path, started), state_for(started, IN_PROGRESS, 3))
    write_series_state(series_paths(tmp_path, finished), state_for(finished, COMPLETE, 7))

    runner.run_status(tmp_path)
    out = capsys.readouterr().out
    assert f"{started.symbol:<9} {started.timeframe:<4} IN_PROGRESS" in out
    assert f"{finished.symbol:<9} {finished.timeframe:<4} COMPLETE" in out
    assert "NOT_STARTED" in out
    assert f"1/{len(CANONICAL_SERIES_KEYS)} complete" in out
    assert "committed: 10 candles" in out


# --------------------------------------------------------------------------- #
# 9-12: preflight
# --------------------------------------------------------------------------- #


def test_09_preflight_uses_the_configured_base_url(monkeypatch):
    from app.config import settings

    seen = {}

    def fake_provider(url):
        seen["url"] = url
        return FakePreflightProvider()

    monkeypatch.setattr(runner, "BinanceSpotProvider", fake_provider)
    assert runner.main(["preflight"]) == 0
    assert seen["url"] == settings.binance_base_url

    # No second production URL is hardcoded anywhere in the script.
    source = SCRIPT.read_text()
    assert source.count("https://api.binance.com") == 0
    assert "settings.binance_base_url" in source


def test_10_preflight_rejects_an_empty_response():
    provider = FakePreflightProvider(rows=[])
    with pytest.raises(runner.OperatorError, match="no rows"):
        runner.run_preflight(provider)


def test_11_preflight_validates_the_returned_candles():
    base = to_ms(datetime(2022, 1, 1, tzinfo=UTC))

    # An impossible OHLC row the accepted validator must reject.
    broken = kline_row(base, M1_MS)
    broken[2] = "1.00000000"  # high far below open/close
    from app.market_data.errors import MarketDataInvalid

    with pytest.raises(MarketDataInvalid):
        runner.run_preflight(FakePreflightProvider(rows=[broken]))


def test_11b_preflight_rejects_rows_outside_the_requested_range():
    outside = to_ms(datetime(2022, 1, 1, 0, 30, tzinfo=UTC))
    with pytest.raises(runner.OperatorError, match="outside the requested range"):
        runner.run_preflight(FakePreflightProvider(rows=[kline_row(outside, M1_MS)]))


def test_11c_preflight_rejects_non_ascending_open_times():
    base = to_ms(datetime(2022, 1, 1, tzinfo=UTC))
    rows = [kline_row(base + M1_MS, M1_MS), kline_row(base, M1_MS)]
    with pytest.raises(runner.OperatorError, match="ascending and unique"):
        runner.run_preflight(FakePreflightProvider(rows=rows))


def test_11d_preflight_issues_exactly_one_bounded_request():
    provider = FakePreflightProvider()
    assert runner.run_preflight(provider) == 0
    assert len(provider.calls) == 1
    call = provider.calls[0]
    assert call["symbol"] == "BTCUSDT"
    assert call["interval"] == "1m"
    assert call["end_ms"] - call["start_ms"] == 5 * M1_MS


def test_12_preflight_creates_no_dataset_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(runner, "BinanceSpotProvider", lambda url: FakePreflightProvider())
    assert runner.main(["preflight"]) == 0
    assert list(tmp_path.iterdir()) == []

    source = SCRIPT.read_text()
    preflight = source[source.index("def run_preflight("):source.index("def _print_manifest(")]
    for forbidden in ("init_snapshot", "append_page", "write_series_state", "mkdir"):
        assert forbidden not in preflight


# --------------------------------------------------------------------------- #
# 13: interruption
# --------------------------------------------------------------------------- #


def test_13_an_interrupted_materialization_does_not_claim_success(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "BinanceSpotProvider", lambda url: FakePreflightProvider())

    def interrupted(provider, root):
        raise KeyboardInterrupt("operator stopped the download")

    monkeypatch.setattr(runner, "acquire_production_dataset", interrupted)
    monkeypatch.setattr(
        runner,
        "verify_persisted_dataset",
        lambda root: pytest.fail("verification must not run after an interruption"),
    )

    # The interrupt propagates: the process exits interrupted, not "done".
    with pytest.raises(KeyboardInterrupt):
        runner.run_materialize(tmp_path / "a10")

    source = SCRIPT.read_text()
    assert "except KeyboardInterrupt" not in source


def test_13b_the_operator_owns_no_second_resume_implementation():
    """Resume belongs to the accepted A10B2B1 layer."""
    source = SCRIPT.read_text()
    for forbidden in ("prepare_resume", "resolve_completion_crash", "append_page", "truncate"):
        assert forbidden not in source
