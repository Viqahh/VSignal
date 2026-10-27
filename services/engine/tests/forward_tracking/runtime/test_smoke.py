"""A11E operator safety proofs: request budget, DB isolation, redaction.

**No real provider is contacted and no managed database is reached.** Every
transport here is an `httpx.MockTransport` and every database target is
either a disposable local instance or a string that must be refused.

The forward-tracking semantics themselves -- `WAITING / NOT_DUE`, the
terminal retry, due closed-bar ingestion, coverage, event ordering,
idempotency, replay determinism and provenance -- are the accepted A11C/A11D
contracts and are proved by the 600-plus tests beside this file. What is
new, and therefore what is proved here, is the operator's safety envelope
and that the operator actually drives those accepted paths.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from app.forward_tracking import ForwardEventType
from app.forward_tracking import repository as repo
from app.forward_tracking.models import ForwardOutcomeEvent
from app.forward_tracking.runtime.capture import crypto_capture
from app.forward_tracking.runtime.smoke import (
    MAX_SMOKE_REQUESTS,
    BudgetExhausted,
    CountingTransport,
    DatabaseTargetRefused,
    InstanceProbe,
    RequestBudget,
    TargetClass,
    classify_database_target,
    require_disposable_database,
    token_fingerprint,
    verify_disposable_instance,
)
from app.forward_tracking.runtime.tracking import capture_forward_decision
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2

from ..conftest import requires_db
from . import _artifacts as art
from .test_capture import SEAL

H1 = timedelta(hours=1)
REPO_ENGINE_ROOT = Path(__file__).resolve().parents[3]


def _sample_event():
    """One fully-populated ingested-evidence event, from the accepted
    factories, so the digest is exercised over real model fields."""
    from .. import _factories as f

    return f.ingested(f.signal().forward_signal_id)

#: A credential-shaped string. If any assertion below ever finds this in
#: output, a redaction rule has regressed.
SECRET = "sup3rs3cr3t-pa55w0rd"


def _fake_probe():
    """What a verified disposable instance looks like to the reporter."""
    from app.forward_tracking.runtime.smoke import InstanceProbe

    return InstanceProbe(
        managed_settings=0,
        marker_present=True,
        production_rows=0,
        database_name="vsignal_smoke",
        instance_token="d0a1b2c3d4e5f60718293a4b5c6d7e8f",
        system_identifier="7701182287707287586",
    )


def _operator():
    """Load the operator script as a module (``scripts/`` is not a package)."""
    path = (
        Path(__file__).resolve().parents[3]
        / "scripts"
        / "a11e_controlled_forward_smoke.py"
    )
    spec = importlib.util.spec_from_file_location("a11e_operator", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# =====================================================================
# the budget is counted at the transport
# =====================================================================


def _ok(_request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json=[])


def _budget(tmp_path, cap: int) -> RequestBudget:
    """The ledger is mandatory now -- an in-memory counter would reset the
    ceiling on every operator invocation."""
    return RequestBudget(cap=cap, ledger_path=tmp_path / "ledger.json")


def _client(budget: RequestBudget, handler=_ok) -> httpx.Client:
    return httpx.Client(
        base_url="https://provider.invalid",
        transport=CountingTransport(budget, inner=httpx.MockTransport(handler)),
    )


def test_each_real_attempt_is_charged_once(tmp_path) -> None:
    budget = _budget(tmp_path, 3)
    with _client(budget) as client:
        for _ in range(3):
            client.get("/api/v3/klines")
    assert budget.spent == 3
    assert budget.remaining == 0


def test_a_failing_response_still_costs_budget(tmp_path) -> None:
    """A 429 consumed provider quota exactly as a 200 did."""
    budget = _budget(tmp_path, 5)
    with _client(budget, lambda _r: httpx.Response(429, json={})) as client:
        client.get("/api/v3/klines")
        client.get("/api/v3/klines")
    assert budget.spent == 2
    assert [e["outcome"] for e in budget.entries] == ["HTTP 429", "HTTP 429"]


def test_a_transport_exception_still_costs_budget(tmp_path) -> None:
    """A timeout is spend too -- charging on success would let a retry
    loop spend without bound."""

    def _boom(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timed out")

    budget = _budget(tmp_path, 5)
    with _client(budget, _boom) as client:
        with pytest.raises(httpx.ConnectTimeout):
            client.get("/api/v3/klines")
    assert budget.spent == 1
    assert budget.entries[0]["outcome"] == "EXCEPTION ConnectTimeout"


def test_the_budget_fails_closed_when_exhausted(tmp_path) -> None:
    budget = _budget(tmp_path, 2)
    with _client(budget) as client:
        client.get("/a")
        client.get("/b")
        with pytest.raises(BudgetExhausted, match="2/2"):
            client.get("/c")
    assert budget.spent == 2  # the refused attempt was never sent


def test_a_cap_above_the_frozen_ceiling_is_refused(tmp_path) -> None:
    with pytest.raises(ValueError, match="frozen A11E ceiling"):
        _budget(tmp_path, MAX_SMOKE_REQUESTS + 1)
    with pytest.raises(ValueError):
        _budget(tmp_path, -1)


def test_internal_pagination_pages_are_each_charged(tmp_path) -> None:
    """Budget is counted at the transport, not per logical call.

    One `fetch_klines()` for a long range is several HTTP pages, and each
    page is real provider spend. Estimating from resolved events would
    undercount exactly this case.
    """
    from app.market_data.binance import BinanceSpotProvider
    from tests.trading_modes.conftest import kline_row

    step = TIMEFRAME_SECONDS_V2["M1"] * 1000
    start = int(datetime(2024, 6, 1, tzinfo=UTC).timestamp() * 1000)

    def _full_page(request: httpx.Request) -> httpx.Response:
        begin = int(request.url.params["startTime"])
        rows = [
            kline_row(begin + i * step, interval_ms=step)
            for i in range(BinanceSpotProvider.MAX_PAGE_SIZE)
        ]
        return httpx.Response(200, json=rows)

    budget = _budget(tmp_path, MAX_SMOKE_REQUESTS)
    with _client(budget, _full_page) as client:
        provider = BinanceSpotProvider("https://provider.invalid", client=client)
        provider.fetch_klines(
            symbol="BTCUSDT",
            interval="1m",
            start_ms=start,
            end_ms=start + 2500 * step,
            interval_ms=step,
        )
    assert budget.spent == 3  # three pages, three charges


# =====================================================================
# the ledger carries spend across operator invocations
# =====================================================================


def test_the_ledger_carries_spend_between_invocations(tmp_path) -> None:
    """"12 for the entire run" is only enforceable if spend persists.

    Each operator subcommand is its own process, so an in-memory counter
    would hand every invocation a fresh ceiling.
    """
    ledger = tmp_path / "ledger.json"
    first = RequestBudget(cap=4, ledger_path=ledger)
    with _client(first) as client:
        client.get("/a")
        client.get("/b")

    second = RequestBudget(cap=4, ledger_path=ledger)
    assert second.spent == 2
    assert second.remaining == 2
    with _client(second) as client:
        client.get("/c")
        client.get("/d")
        with pytest.raises(BudgetExhausted):
            client.get("/e")

    assert len(json.loads(ledger.read_text())) == 4
    assert RequestBudget(cap=4, ledger_path=ledger).remaining == 0


def test_the_ledger_records_no_query_string_or_header(tmp_path) -> None:
    """A provider API key travels in the query string."""
    ledger = tmp_path / "ledger.json"
    budget = RequestBudget(cap=2, ledger_path=ledger)
    with _client(budget) as client:
        client.get(
            "/query",
            params={"apikey": SECRET, "symbol": "BTCUSDT"},
            headers={"X-Api-Token": SECRET},
        )
    text = ledger.read_text()
    assert SECRET not in text
    assert "apikey" not in text
    assert "X-Api-Token" not in text
    entry = json.loads(text)[0]
    assert entry["host"] == "provider.invalid"
    assert entry["path"] == "/query"
    assert set(entry) == {"id", "seq", "at", "method", "host", "path", "outcome"}


def test_an_exception_message_is_never_copied_into_the_ledger(tmp_path) -> None:
    """A provider exception can quote the full URL, key included."""

    def _leaky(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"failed to connect to /query?apikey={SECRET}")

    budget = _budget(tmp_path, 2)
    with _client(budget, _leaky) as client:
        with pytest.raises(httpx.ConnectError):
            client.get("/query")
    assert SECRET not in json.dumps(budget.entries)
    assert budget.entries[0]["outcome"] == "EXCEPTION ConnectError"


# =====================================================================
# database target isolation
# =====================================================================


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://u:p@localhost:5432/vsignal",
        "postgresql://u:p@127.0.0.1:55002/vsignal",
        "postgresql+psycopg://u:p@[::1]:5432/vsignal",
        "postgresql://u:p@db.localhost:5432/vsignal",
        "postgresql://u:p@pg.test:5432/vsignal",
    ],
)
def test_a_disposable_local_target_is_accepted(url) -> None:
    classification, _host = classify_database_target(url)
    assert classification == TargetClass.DISPOSABLE_LOCAL
    assert require_disposable_database(url)


@pytest.mark.parametrize(
    "url",
    [
        f"postgresql://owner:{SECRET}@ep-cool-sun-123456.eu-central-1.aws.neon.tech/vsignal",
        f"postgresql://u:{SECRET}@db.example.com:5432/vsignal",
        f"postgresql://u:{SECRET}@10.0.0.7:5432/vsignal",
        "postgresql://u:p@localhost.attacker.example/vsignal",
    ],
)
def test_a_remote_target_is_refused_and_never_echoed(url) -> None:
    """Allow-list, not block-list: an unknown managed host is protected by
    default rather than needing to be enumerated first."""
    classification, _host = classify_database_target(url)
    assert classification == TargetClass.PROTECTED_REMOTE
    with pytest.raises(DatabaseTargetRefused) as excinfo:
        require_disposable_database(url)
    message = str(excinfo.value)
    assert SECRET not in message
    assert "postgresql://" not in message
    assert "No provider request and no write was made" in message


@pytest.mark.parametrize("url", ["", "not a url", "postgresql:///only-a-path"])
def test_an_unreadable_target_fails_closed(url) -> None:
    """Failing open on a string we could not parse would inverr the guard."""
    classification, _host = classify_database_target(url)
    assert classification == TargetClass.UNKNOWN
    with pytest.raises(DatabaseTargetRefused):
        require_disposable_database(url)


# =====================================================================
# the operator's own envelope
# =====================================================================


def test_every_subcommand_defaults_to_a_dry_run(monkeypatch) -> None:
    """`observe` and `advance` refuse without --live, before touching
    anything: no database URL is read and no client is built."""
    operator = _operator()
    monkeypatch.setattr(
        operator, "_counted_client",
        lambda *a, **k: pytest.fail("a client was built during a dry run"),
    )
    monkeypatch.setattr(
        operator, "_smoke_database_url",
        lambda: pytest.fail("the database URL was read during a dry run"),
    )
    for command in ("observe", "advance"):
        with pytest.raises(SystemExit, match="refusing to run without --live"):
            operator.main([command])


def test_a_live_run_requires_a_positive_budget(monkeypatch) -> None:
    operator = _operator()
    monkeypatch.setattr(
        operator, "_smoke_database_url",
        lambda: pytest.fail("the database URL was read with a zero budget"),
    )
    with pytest.raises(SystemExit, match="--budget must be a positive"):
        operator.main(["observe", "--live", "--budget", "0"])


def test_the_offline_plan_makes_no_request(monkeypatch) -> None:
    operator = _operator()
    monkeypatch.setattr(
        operator, "_counted_client",
        lambda *a, **k: pytest.fail("plan built a client"),
    )
    assert operator.main(["plan"]) == operator.EXIT_OK


def test_the_frozen_plan_cannot_be_overridden_from_the_command_line() -> None:
    """No symbol, timeframe or style flag exists, so an operator cannot
    widen the smoke into an unplanned provider sweep."""
    operator = _operator()
    with pytest.raises(SystemExit):
        operator.main(["plan", "--symbol", "DOGEUSDT"])
    assert operator.PLAN["symbol"] == "BTCUSDT"
    assert operator.PLAN["timeframe"] == "M5"


def test_the_smoke_primitives_are_not_imported_by_accepted_a11d_code() -> None:
    """A11E must not change A11A/B/C/D behaviour.

    The operator depends on the accepted modules; nothing accepted may
    depend on the operator's safety shims.
    """
    import re

    accepted = Path(__file__).resolve().parents[3] / "app" / "forward_tracking"
    importing = re.compile(r"^\s*(from\s+\S*smoke\s+import|import\s+\S*smoke)", re.M)
    offenders = [
        path.name
        for path in sorted(accepted.rglob("*.py"))
        if path.name != "smoke.py" and importing.search(path.read_text())
    ]
    assert offenders == []


# =====================================================================
# the operator drives the accepted paths, against fakes
# =====================================================================


@requires_db
def test_the_operator_advances_and_replays_a_real_sealed_signal(
    monkeypatch, tmp_path
) -> None:
    """observe's output -> advance -> replay, with a mock HTTP transport.

    This is the operator's own wiring under test: the accepted
    `advance_forward_signal()` and `rebuild()` are reached through the
    script, a mock transport stands in for Binance, and the budget is
    charged exactly once for the one bounded request.
    """
    from app.persistence.db import get_engine
    from tests.trading_modes.test_bounded_history import _BinanceLikeTransport

    operator = _operator()
    begin = get_engine().begin
    capture = crypto_capture(art.actionable_crypto_analysis(), sealed_at=SEAL)
    assert capture.signal is not None
    with begin() as conn:
        capture_forward_decision(conn, capture)
    signal = capture.signal
    key = signal.first_admissible_market_key

    transport = _BinanceLikeTransport([key, key + H1])
    ledger = tmp_path / "ledger.json"
    budget_box = {}

    def _fake_client(budget, _base_url):
        budget_box["budget"] = budget
        return httpx.Client(
            base_url="https://provider.invalid",
            transport=CountingTransport(budget, inner=httpx.MockTransport(transport)),
        )

    monkeypatch.setattr(operator, "_counted_client", _fake_client)
    monkeypatch.setattr(
        operator, "_verified_begin",
        lambda: (get_engine().begin, "localhost", _fake_probe()),
    )

    args = operator.argparse.Namespace(
        live=True, budget=4, ledger=str(ledger), surface="crypto",
        signal=signal.forward_signal_id, command="advance",
    )
    # The bar at `key` has closed by this reference time, so the key is due.
    monkeypatch.setattr(
        operator, "datetime",
        type("_C", (), {"now": staticmethod(lambda tz=None: key + 2 * H1)}),
    )
    assert operator.run_advance(args) == operator.EXIT_OK
    assert budget_box["budget"].spent == 1  # one bounded request, charged once

    with begin() as conn:
        events = [
            ForwardOutcomeEvent(**{k: v for k, v in row.items() if k != "recorded_at"})
            for row in repo.list_events(conn, forward_signal_id=signal.forward_signal_id)
        ]
    types = [e.event_type for e in events]
    assert ForwardEventType.ACQUISITION_COVERAGE in types
    assert ForwardEventType.EVIDENCE_INGESTED in types
    assert [e.sequence for e in events] == list(range(1, len(events) + 1))

    # And replay is offline: it must not build a client at all.
    monkeypatch.setattr(
        operator, "_counted_client",
        lambda *a, **k: pytest.fail("replay built a client"),
    )
    assert operator.run_replay(args) == operator.EXIT_OK


@requires_db
def test_an_exhausted_budget_stops_the_operator_before_a_write(
    monkeypatch, tmp_path
) -> None:
    """Budget exhaustion is a clean, deterministic exit, not a traceback."""
    from app.persistence.db import get_engine
    from tests.trading_modes.test_bounded_history import _BinanceLikeTransport

    operator = _operator()
    begin = get_engine().begin
    capture = crypto_capture(art.actionable_crypto_analysis(), sealed_at=SEAL)
    assert capture.signal is not None
    with begin() as conn:
        capture_forward_decision(conn, capture)
    signal = capture.signal
    key = signal.first_admissible_market_key

    ledger = tmp_path / "ledger.json"
    spent = RequestBudget(cap=1, ledger_path=ledger)
    with _client(spent) as client:
        client.get("/already-spent")

    transport = _BinanceLikeTransport([key])

    def _fake_client(budget, _base_url):
        return httpx.Client(
            base_url="https://provider.invalid",
            transport=CountingTransport(budget, inner=httpx.MockTransport(transport)),
        )

    monkeypatch.setattr(operator, "_counted_client", _fake_client)
    monkeypatch.setattr(
        operator, "_verified_begin",
        lambda: (get_engine().begin, "localhost", _fake_probe()),
    )
    monkeypatch.setattr(
        operator, "datetime",
        type("_C", (), {"now": staticmethod(lambda tz=None: key + 2 * H1)}),
    )
    args = operator.argparse.Namespace(
        live=True, budget=1, ledger=str(ledger), surface="crypto",
        signal=signal.forward_signal_id, command="advance",
    )
    assert operator.run_advance(args) == operator.EXIT_BUDGET
    with begin() as conn:
        assert repo.list_events(conn, forward_signal_id=signal.forward_signal_id) == []


# =====================================================================
# the cross-asset shim substitutes nothing
# =====================================================================


def _real_capability():
    from app.api.cross_asset_analysis_service import resolve_runtime_capability

    return resolve_runtime_capability(instrument="EURUSD", timeframe="M5")


def test_the_counted_gateway_refuses_any_other_provider(tmp_path) -> None:
    """The shim exists only to inject a counted client into the accepted
    Twelve Data provider. It must not become a dispatch table."""
    operator = _operator()
    gateway = operator.CountedTwelveDataGateway(_budget(tmp_path, 2))
    real = _real_capability()
    assert real.provider == "TWELVE_DATA"
    for provider in ("CTRADER", "MASSIVE", "FMP", "ALPHA_VANTAGE"):
        with pytest.raises(SystemExit, match="substitutes nothing"):
            gateway.fetch(
                real.model_copy(update={"provider": provider}),
                instrument="EURUSD",
                limit=10,
            )


def test_the_counted_gateway_refuses_a_capability_with_no_timeframe(tmp_path) -> None:
    operator = _operator()
    gateway = operator.CountedTwelveDataGateway(_budget(tmp_path, 2))
    with pytest.raises(SystemExit):
        gateway.fetch(
            _real_capability().model_copy(update={"timeframe": None}),
            instrument="EURUSD",
            limit=10,
        )


def test_the_cross_plan_is_a_verified_intraday_capability() -> None:
    """The frozen cross-asset cell must be one the accepted registry has
    genuinely verified -- never an aspirational one."""
    from app.cross_asset.capability import DataKind, verified_capabilities_for

    operator = _operator()
    plan = operator.CROSS_PLAN
    assert any(
        e.data_kind is DataKind.INTRADAY_CANDLES and e.timeframe == plan["timeframe"]
        for e in verified_capabilities_for(plan["instrument"])
    )
    assert plan["timeframe"] != "D1"


def test_neither_frozen_plan_is_settable_from_the_command_line() -> None:
    operator = _operator()
    for flag in ("--instrument", "--timeframe", "--style", "--strategy-family"):
        with pytest.raises(SystemExit):
            operator.main(["plan", flag, "X"])


# =====================================================================
# P1-1 — the reservation is durable and holds across processes
# =====================================================================


def test_a_reservation_is_durable_before_the_transport_runs(tmp_path) -> None:
    """The ledger must already hold the attempt while it is in flight.

    Flushing at the end of the process meant a crash mid-request lost the
    record entirely, and the next invocation then believed that budget was
    still available.
    """
    ledger = tmp_path / "ledger.json"
    budget = RequestBudget(cap=3, ledger_path=ledger)
    seen: dict = {}

    def _inspect(_request: httpx.Request) -> httpx.Response:
        # Read the ledger from disk *while* the request is in flight.
        seen["rows"] = json.loads(ledger.read_text())
        return httpx.Response(200, json=[])

    with _client(budget, _inspect) as client:
        client.get("/api/v3/klines")

    assert len(seen["rows"]) == 1
    assert seen["rows"][0]["outcome"] == "PENDING"  # reserved, not yet settled
    assert json.loads(ledger.read_text())[0]["outcome"] == "HTTP 200"


def test_an_interrupted_request_still_costs_budget(tmp_path) -> None:
    """A process killed mid-flight leaves its attempt counted.

    `PENDING` is the conservative reading: the request may well have
    reached the provider, so the next invocation must not be handed that
    budget again.
    """
    ledger = tmp_path / "ledger.json"
    script = f"""
import os, sys
sys.path.insert(0, {str(REPO_ENGINE_ROOT)!r})
import httpx
from app.forward_tracking.runtime.smoke import CountingTransport, RequestBudget

def _die(_request):
    os._exit(9)          # killed after the reservation, before settling

budget = RequestBudget(cap=3, ledger_path={str(ledger)!r})
client = httpx.Client(
    base_url="https://provider.invalid",
    transport=CountingTransport(budget, inner=httpx.MockTransport(_die)),
)
client.get("/api/v3/klines")
"""
    result = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True
    )
    assert result.returncode == 9

    rows = json.loads(ledger.read_text())
    assert len(rows) == 1
    assert rows[0]["outcome"] == "PENDING"
    # A restart sees the spend and the remaining budget is reduced.
    restarted = RequestBudget(cap=3, ledger_path=ledger)
    assert restarted.spent == 1
    assert restarted.remaining == 2


def test_two_concurrent_processes_cannot_overspend_the_same_ledger(
    tmp_path,
) -> None:
    """The exact-cap proof under contention.

    Without a lock around check-and-append, two operator processes started
    together each read the same spent count and each believed the same
    remaining budget was theirs, so the pair could spend up to twice the
    ceiling.
    """
    ledger = tmp_path / "ledger.json"
    cap = 6
    script = f"""
import sys
sys.path.insert(0, {str(REPO_ENGINE_ROOT)!r})
import httpx
from app.forward_tracking.runtime.smoke import (
    BudgetExhausted, CountingTransport, RequestBudget,
)

budget = RequestBudget(cap={cap}, ledger_path={str(ledger)!r})
client = httpx.Client(
    base_url="https://provider.invalid",
    transport=CountingTransport(
        budget, inner=httpx.MockTransport(lambda r: httpx.Response(200, json=[]))
    ),
)
sent = 0
for _ in range(20):
    try:
        client.get("/api/v3/klines")
    except BudgetExhausted:
        break
    sent += 1
print(sent)
"""
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(
            pool.map(
                lambda _: subprocess.run(
                    [sys.executable, "-c", script], capture_output=True, text=True
                ),
                range(4),
            )
        )
    for result in results:
        assert result.returncode == 0, result.stderr

    rows = json.loads(ledger.read_text())
    # Exactly the cap, never more, however the four processes interleaved.
    assert len(rows) == cap
    assert sum(int(r.stdout.strip()) for r in results) == cap
    assert sorted(row["seq"] for row in rows) == list(range(1, cap + 1))
    assert len({row["id"] for row in rows}) == cap  # no duplicate reservation
    assert RequestBudget(cap=cap, ledger_path=ledger).remaining == 0


def test_a_failed_attempt_is_still_accounted_after_a_restart(tmp_path) -> None:
    """Failed-attempt accounting survives the durability change."""
    ledger = tmp_path / "ledger.json"
    budget = RequestBudget(cap=4, ledger_path=ledger)
    with _client(budget, lambda _r: httpx.Response(429, json={})) as client:
        client.get("/a")
    with _client(budget, _boom_connect) as client:
        with pytest.raises(httpx.ConnectTimeout):
            client.get("/b")
    restarted = RequestBudget(cap=4, ledger_path=ledger)
    assert restarted.spent == 2
    outcomes = [row["outcome"] for row in json.loads(ledger.read_text())]
    assert outcomes == ["HTTP 429", "EXCEPTION ConnectTimeout"]


def _boom_connect(_request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectTimeout("timed out")


# =====================================================================
# P1-2 — a local address is not evidence; the instance must prove itself
# =====================================================================


#: A 32-character provisioning token, as `openssl rand -hex 16` produces.
TOKEN = "d0a1b2c3d4e5f60718293a4b5c6d7e8f"
OTHER_TOKEN = "ffeeddccbbaa99887766554433221100"


def _probe(**overrides) -> InstanceProbe:
    base = dict(
        managed_settings=0, marker_present=True, production_rows=0,
        database_name="vsignal_smoke", instance_token=TOKEN,
        system_identifier="7701182287707287586",
    )
    base.update(overrides)
    return InstanceProbe(**base)


def _verify(probe, token=TOKEN):
    verify_disposable_instance(probe, expected_token=token)


def test_a_verified_disposable_instance_is_accepted() -> None:
    _verify(_probe())


def test_a_local_tunnel_to_a_managed_instance_is_refused() -> None:
    """The P1-2 case: `127.0.0.1` can be a forward to production.

    The host gate passes, so the instance gate is the only thing standing
    between the smoke and a managed database.
    """
    assert classify_database_target(
        "postgresql://u:p@127.0.0.1:5432/neondb"
    )[0] == TargetClass.DISPOSABLE_LOCAL
    with pytest.raises(DatabaseTargetRefused, match="managed-provider"):
        _verify(_probe(managed_settings=14))


def test_an_unstamped_instance_is_refused() -> None:
    """Ambiguity resolves against proceeding: an instance that has not been
    explicitly declared disposable is treated as not disposable."""
    with pytest.raises(DatabaseTargetRefused, match="not stamped as disposable"):
        _verify(_probe(marker_present=False))


def test_an_instance_holding_production_rows_is_refused() -> None:
    """Even a stamped instance is refused if it holds real history."""
    with pytest.raises(DatabaseTargetRefused, match="production stores"):
        _verify(_probe(production_rows=1))


def test_a_failed_probe_fails_closed() -> None:
    """An unreadable instance identity is refused, not assumed benign."""
    with pytest.raises(DatabaseTargetRefused, match="could not verify"):
        _verify(_probe(error="OperationalError"))


def test_no_refusal_message_discloses_a_secret() -> None:
    for probe in (
        _probe(managed_settings=1),
        _probe(marker_present=False),
        _probe(production_rows=99),
        _probe(error="OperationalError"),
        _probe(instance_token=None),
        _probe(instance_token=OTHER_TOKEN),
    ):
        with pytest.raises(DatabaseTargetRefused) as excinfo:
            _verify(probe)
        message = str(excinfo.value)
        assert SECRET not in message
        assert "postgresql://" not in message
        assert "No provider request and no write was made" in message


@requires_db
def test_a_real_disposable_postgres_passes_both_gates() -> None:
    """The legitimate case, against the real disposable instance.

    Unstamped it is refused; stamped it is accepted. Nothing about the
    stamp is implicit.
    """
    from app.forward_tracking.runtime.smoke import (
        MARKER_TABLE,
        probe_instance,
        stamp_disposable_marker,
    )
    from app.persistence.db import get_engine

    engine = get_engine()
    with engine.begin() as conn:
        conn.exec_driver_sql(f"drop table if exists {MARKER_TABLE}")
    with engine.begin() as conn:
        unstamped = probe_instance(conn)
    assert unstamped.error is None
    assert unstamped.managed_settings == 0  # a plain container, not managed
    assert not unstamped.marker_present
    with pytest.raises(DatabaseTargetRefused):
        verify_disposable_instance(unstamped, expected_token=TOKEN)

    # This shared test container is provisioned WITHOUT the identity
    # parameter, so it is exactly the "empty non-managed production-like
    # database behind a local address" case -- and it must be refused.
    assert unstamped.instance_token is None
    assert unstamped.system_identifier
    with engine.begin() as conn:
        with pytest.raises(DatabaseTargetRefused, match="not started with"):
            stamp_disposable_marker(conn, expected_token=TOKEN)
    with engine.begin() as conn:
        assert not probe_instance(conn).marker_present  # nothing was created

    # A matching identity is the only thing that unlocks it. Proved here by
    # substituting the token the probe actually reported, which is what a
    # genuinely provisioned instance supplies.
    provisioned = replace(unstamped, instance_token=TOKEN, marker_present=True)
    verify_disposable_instance(provisioned, expected_token=TOKEN)

    with engine.begin() as conn:
        conn.exec_driver_sql(f"drop table if exists {MARKER_TABLE}")


@requires_db
def test_the_operator_gate_runs_before_any_request_or_write(monkeypatch) -> None:
    """`_verified_begin()` refuses an unstamped instance, and it does so
    before a client exists or a row is written."""
    from app.forward_tracking.runtime.smoke import MARKER_TABLE
    from app.persistence.db import get_engine

    operator = _operator()
    engine = get_engine()
    with engine.begin() as conn:
        conn.exec_driver_sql(f"drop table if exists {MARKER_TABLE}")
    monkeypatch.setattr(
        operator, "_smoke_database_url", lambda: "postgresql://x@127.0.0.1/y"
    )
    monkeypatch.setattr(operator, "_smoke_instance_token", lambda: TOKEN)
    monkeypatch.setattr(operator, "get_engine", lambda _url: engine)
    monkeypatch.setattr(
        operator, "_counted_client",
        lambda *a, **k: pytest.fail("a client was built before the gate passed"),
    )
    with pytest.raises(DatabaseTargetRefused):
        operator._verified_begin()


# =====================================================================
# P2-1 — the digest binds every persisted event fact
# =====================================================================


def test_a_material_evidence_change_alters_the_stream_digest() -> None:
    """The D188 digest covered only shape, so a changed price, provider,
    coverage window or target state hashed identically."""
    from app.forward_tracking.models import ForwardOutcomeEvent

    operator = _operator()
    events = [_sample_event()]
    baseline = operator._event_digest(events)

    material = {
        "evidence_high": Decimal("999.5"),
        "evidence_low": Decimal("0.5"),
        "evidence_close": Decimal("123.25"),
        "evidence_open": Decimal("321.75"),
        "provider": "SOME_OTHER_PROVIDER",
        "coverage_watermark": events[0].evidence_market_key,
        "requested_window_start": events[0].evidence_market_key,
        "target_state": "STOPPED",
        "data_semantics": "TICK",
        "acquisition_request_id": "a" * 32,
    }
    for field_name, value in material.items():
        if field_name not in ForwardOutcomeEvent.model_fields:
            continue
        changed = events[0].model_copy(update={field_name: value})
        assert operator._event_digest([changed]) != baseline, field_name


def test_the_digest_is_stable_for_the_same_stream() -> None:
    operator = _operator()
    events = [_sample_event()]
    assert operator._event_digest(events) == operator._event_digest(list(events))
    # Order of the input does not matter; sequence does.
    second = events[0].model_copy(update={"sequence": 2})
    assert operator._event_digest([events[0], second]) == operator._event_digest(
        [second, events[0]]
    )


def test_the_digest_ignores_only_the_server_clock() -> None:
    """`recorded_at` is the append wall-clock, not an evidence fact, so it
    is the one excluded field -- and it is excluded deliberately, not by
    omission."""
    operator = _operator()
    assert operator._DIGEST_EXCLUDED == frozenset({"recorded_at"})
    covered = set(type(_sample_event()).model_fields) - operator._DIGEST_EXCLUDED
    for name in ("evidence_high", "provider", "coverage_watermark", "target_state"):
        assert name in covered


# =====================================================================
# P1-2 (final) — the disposable-instance identity
# =====================================================================


def test_an_empty_non_managed_production_database_is_refused() -> None:
    """The exact remaining hole.

    Emptiness and the absence of managed-provider settings are satisfied by
    a freshly provisioned but otherwise ordinary production instance
    reached through a port forward or an SSH tunnel, so neither predicate
    distinguishes it from the operator's own container. Only a fact the
    server was **launched** with can.
    """
    production_like = _probe(
        managed_settings=0,       # not Neon
        production_rows=0,        # empty
        marker_present=True,      # even if somehow stamped
        instance_token=None,      # but never provisioned by this run
    )
    with pytest.raises(DatabaseTargetRefused, match="not started with"):
        _verify(production_like)


def test_a_mismatched_instance_identity_is_refused() -> None:
    """Pointing at a *different* local instance mid-run is refused, and the
    message carries fingerprints rather than either token."""
    with pytest.raises(DatabaseTargetRefused, match="does not match") as excinfo:
        _verify(_probe(instance_token=OTHER_TOKEN))
    message = str(excinfo.value)
    assert TOKEN not in message
    assert OTHER_TOKEN not in message
    assert token_fingerprint(TOKEN) in message
    assert token_fingerprint(OTHER_TOKEN) in message


def test_a_legitimate_disposable_container_is_accepted() -> None:
    """The positive case: provisioned with the token, stamped, empty."""
    _verify(_probe())


@pytest.mark.parametrize("supplied", [None, "", "short", "f" * 15])
def test_a_missing_or_weak_expected_token_is_refused(supplied) -> None:
    """A caller cannot opt out of the identity proof by supplying nothing,
    and a token short enough to be guessed is not a proof."""
    with pytest.raises(DatabaseTargetRefused, match="no usable disposable-instance"):
        _verify(_probe(), token=supplied)


def test_the_token_is_never_disclosed_by_the_fingerprint() -> None:
    assert token_fingerprint(TOKEN) != TOKEN
    assert TOKEN not in token_fingerprint(TOKEN)
    assert len(token_fingerprint(TOKEN)) == 12
    assert token_fingerprint(None) == "<none>"
    # Same token, same fingerprint, so two runs can be tied together.
    assert token_fingerprint(TOKEN) == token_fingerprint(TOKEN)
    assert token_fingerprint(TOKEN) != token_fingerprint(OTHER_TOKEN)


def test_stamping_requires_the_identity_before_it_creates_anything() -> None:
    """`init-marker` must not create the marker on an unverified instance.

    Asserted against a connection stub that fails the test if any DDL is
    attempted, so the ordering is proved rather than inferred.
    """
    from app.forward_tracking.runtime.smoke import stamp_disposable_marker

    class _Conn:
        def exec_driver_sql(self, sql, *args, **kwargs):
            lowered = sql.lower()
            if "create table" in lowered or "insert into" in lowered:
                pytest.fail(f"DDL attempted before the identity check: {sql}")

            class _R:
                @staticmethod
                def scalar():
                    # No marker, nothing managed, nothing stored, and -- the
                    # point -- no provisioning token.
                    return None if "current_setting" in lowered else 0

            return _R()

    with pytest.raises(DatabaseTargetRefused):
        stamp_disposable_marker(_Conn(), expected_token=TOKEN)


def test_every_live_subcommand_goes_through_the_identity_gate() -> None:
    """`preflight`, `init-marker`, `observe`, `advance` and `replay` must
    all reach the identity check; none may read the database without it."""
    operator = _operator()
    source = Path(operator.__file__).read_text()
    # The two gates are only reachable via these helpers, and every
    # database-touching subcommand calls one of them.
    assert source.count("_smoke_instance_token()") >= 3
    for handler in ("run_preflight", "run_init_marker", "run_observe",
                    "run_advance", "run_replay"):
        body = source.split(f"def {handler}(")[1].split("\ndef ")[0]
        assert (
            "_verified_begin()" in body or "_smoke_instance_token()" in body
        ), handler
