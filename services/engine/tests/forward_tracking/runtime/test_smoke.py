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
    APPROVED_IMAGE_PREFIXES,
    DISPOSABLE_LABEL,
    INSTANCE_TOKEN_GUC,
    LOOPBACK_HOST,
    MAX_SMOKE_REQUESTS,
    BudgetExhausted,
    ContainerProvenance,
    CountingTransport,
    DatabaseTargetRefused,
    InstanceProbe,
    RequestBudget,
    TargetClass,
    classify_database_target,
    inspect_container,
    require_local_docker_context,
    require_loopback_endpoint,
    require_provisioned_container,
    token_fingerprint,
    verify_container_provenance,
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


def _fake_prov():
    """What a verified container looks like to the reporter."""
    from app.forward_tracking.runtime.smoke import ContainerProvenance

    return ContainerProvenance(
        reference="a11e-pg", container_id="c0ffee1234567890", name="a11e-pg",
        image="postgres:16-alpine", running=True, disposable_label="true",
        published=(("127.0.0.1", "55010"),),
    )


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


def test_only_a_literal_loopback_endpoint_is_accepted() -> None:
    assert require_loopback_endpoint(
        "postgresql://u:p@127.0.0.1:55010/vsignal"
    ) == (LOOPBACK_HOST, 55010)


@pytest.mark.parametrize(
    "url",
    [
        # The D192 bypass: a local-looking name whose port matches an
        # approved container's, but which the resolver may send anywhere.
        "postgresql://u:p@other.test:55010/vsignal",
        "postgresql://u:p@db.localhost:55010/vsignal",
        # A name, not a literal -- even this one.
        "postgresql://u:p@localhost:55010/vsignal",
        # No address-family ambiguity is entertained.
        "postgresql+psycopg://u:p@[::1]:55010/vsignal",
        # Remote, private and managed targets.
        "postgresql://u:p@db.example.com:5432/vsignal",
        "postgresql://u:p@10.0.0.7:5432/vsignal",
        f"postgresql://owner:{SECRET}@ep-cool-sun-1.eu-central-1.aws.neon.tech/x",
        # Loopback-adjacent but not the literal address.
        "postgresql://u:p@127.0.0.2:55010/vsignal",
        "postgresql://u:p@localhost.attacker.example:55010/vsignal",
    ],
)
def test_any_other_endpoint_is_refused_and_never_echoed(url) -> None:
    with pytest.raises(DatabaseTargetRefused) as excinfo:
        require_loopback_endpoint(url)
    message = str(excinfo.value)
    assert SECRET not in message
    assert "postgresql://" not in message
    assert "No provider request and no write was made" in message


@pytest.mark.parametrize(
    "url", ["postgresql://u:p@127.0.0.1/vsignal", "", "not a url"]
)
def test_an_endpoint_without_an_explicit_port_is_refused(url) -> None:
    with pytest.raises(DatabaseTargetRefused):
        require_loopback_endpoint(url)


def test_the_general_classifier_is_still_only_a_report() -> None:
    """`classify_database_target` stays permissive for reporting; the gate
    is what refuses. Pinned so the two are not confused again."""
    assert classify_database_target(
        "postgresql://u:p@other.test:55010/x"
    )[0] == TargetClass.DISPOSABLE_LOCAL
    with pytest.raises(DatabaseTargetRefused):
        require_loopback_endpoint("postgresql://u:p@other.test:55010/x")


# =====================================================================
# Docker context locality
# =====================================================================


def test_a_remote_docker_host_is_refused() -> None:
    """Refused on **Docker's own report** of the effective endpoint, not on
    our own reading of `DOCKER_HOST` (D193)."""
    for endpoint in ("tcp://10.0.0.9:2375", "ssh://user@build-box",
                     "https://docker.example.com:2376"):
        with pytest.raises(DatabaseTargetRefused) as excinfo:
            require_local_docker_context({"DOCKER_HOST": endpoint})
        # Docker reports some of these as a non-unix endpoint and rejects
        # others outright; both are refusals, and each wording has its own
        # dedicated test. What matters here is that none is accepted.
        assert (
            "not a local unix socket" in str(excinfo.value)
            or "could not read the Docker context" in str(excinfo.value)
        ), endpoint


def test_a_local_unix_docker_host_is_still_resolved_through_docker(
    monkeypatch,
) -> None:
    """A unix-looking `DOCKER_HOST` is **not** trusted on its own.

    D192 returned early here. `DOCKER_CONTEXT` can override `DOCKER_HOST`,
    so the early return accepted a local-looking value while
    `docker inspect` used a different daemon. The effective endpoint must
    come from Docker.
    """
    from app.forward_tracking.runtime import smoke

    asked = {}
    monkeypatch.setattr(smoke.shutil, "which", lambda _n: "/usr/bin/docker")

    class _Res:
        returncode = 0
        stdout = "unix:///var/run/docker.sock\n"

    def _run(cmd, **kwargs):
        asked["cmd"] = cmd
        return _Res()

    monkeypatch.setattr(smoke.subprocess, "run", _run)
    assert require_local_docker_context(
        {"DOCKER_HOST": "unix:///var/run/docker.sock"}
    ) == "unix"
    # The point: Docker was consulted, not short-circuited.
    assert asked["cmd"][1:3] == ["context", "inspect"]


def test_an_unreadable_docker_context_fails_closed(monkeypatch) -> None:
    from app.forward_tracking.runtime import smoke

    monkeypatch.setattr(smoke.shutil, "which", lambda _n: "/usr/bin/docker")

    class _Res:
        returncode = 1
        stdout = ""

    monkeypatch.setattr(smoke.subprocess, "run", lambda *a, **k: _Res())
    with pytest.raises(DatabaseTargetRefused, match="Docker context endpoint"):
        require_local_docker_context({})


def test_a_non_unix_docker_context_endpoint_is_refused(monkeypatch) -> None:
    from app.forward_tracking.runtime import smoke

    monkeypatch.setattr(smoke.shutil, "which", lambda _n: "/usr/bin/docker")

    class _Res:
        returncode = 0
        stdout = "tcp://10.0.0.9:2375\n"

    monkeypatch.setattr(smoke.subprocess, "run", lambda *a, **k: _Res())
    with pytest.raises(DatabaseTargetRefused, match="not a local unix socket"):
        require_local_docker_context({})


def test_a_missing_docker_binary_fails_closed(monkeypatch) -> None:
    from app.forward_tracking.runtime import smoke

    monkeypatch.setattr(smoke.shutil, "which", lambda _n: None)
    with pytest.raises(DatabaseTargetRefused, match="Docker is not available"):
        require_local_docker_context({})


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
        lambda: (get_engine().begin, "localhost", (_fake_probe(), _fake_prov())),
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
        lambda: (get_engine().begin, "localhost", (_fake_probe(), _fake_prov())),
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
        _probe(instance_token=OTHER_TOKEN),
    ):
        with pytest.raises(DatabaseTargetRefused) as excinfo:
            _verify(probe)
        message = str(excinfo.value)
        assert SECRET not in message
        assert "postgresql://" not in message
        assert "No provider request and no write was made" in message


@requires_db
def test_a_real_postgres_can_spoof_the_correlation_token_via_pgoptions() -> None:
    """**The D190 defeat, reproduced against a real PostgreSQL 16.**

    A client can supply a two-part custom configuration parameter itself
    through `PGOPTIONS`, so `current_setting()` returning the expected
    value proves nothing about how the server was launched. This test
    exists so the refuted assumption cannot quietly return.
    """
    import os as _os

    from sqlalchemy import create_engine

    from app.forward_tracking.runtime.smoke import (
        MARKER_TABLE,
        probe_instance,
        stamp_disposable_marker,
    )

    url = _os.environ["VSIGNAL_TEST_DATABASE_URL"]
    engine = create_engine(url.replace("postgresql://", "postgresql+psycopg://", 1))
    with engine.begin() as conn:
        conn.exec_driver_sql(f"drop table if exists {MARKER_TABLE}")
        # This server is NOT launched with the parameter.
        assert probe_instance(conn).instance_token is None

    spoofed = create_engine(
        url.replace("postgresql://", "postgresql+psycopg://", 1),
        connect_args={"options": f"-c {INSTANCE_TOKEN_GUC}={TOKEN}"},
    )
    try:
        with spoofed.begin() as conn:
            probe = probe_instance(conn)
            # The client's own connection option is reflected back...
            assert probe.instance_token == TOKEN
            stamp_disposable_marker(conn, expected_token=TOKEN)
        with spoofed.begin() as conn:
            probe = probe_instance(conn)
        # ...and the in-database layer therefore accepts it outright.
        verify_disposable_instance(probe, expected_token=TOKEN)
        # Which is precisely why the identity proof is Docker provenance:
        # this same target has no approved container behind it, so the
        # gate refuses it however the shared test database is addressed.
        # The *reason* is deliberately not asserted here -- CI addresses
        # the container as `localhost`, which the D192 endpoint gate
        # refuses before Docker is even consulted, while a `127.0.0.1`
        # URL would reach the container gate. Either refusal makes the
        # point; the specific wordings are pinned by their own tests.
        with pytest.raises(DatabaseTargetRefused):
            require_provisioned_container(url, "no-such-a11e-container")
    finally:
        with engine.begin() as conn:
            conn.exec_driver_sql(f"drop table if exists {MARKER_TABLE}")
        spoofed.dispose()
        engine.dispose()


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
    monkeypatch.setattr(operator, "_smoke_container", lambda: "no-such-a11e-container")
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


def test_the_in_database_checks_alone_accept_a_production_like_database() -> None:
    """Why the Docker gate has to exist, stated as a test.

    An empty, non-managed, stamped database behind a local address passes
    **every** in-database check. D190 thought a custom configuration
    parameter closed that, but a client can set one itself, so the
    in-database layer cannot be the identity proof and this test pins that
    honestly rather than pretending otherwise.
    """
    production_like = _probe(
        managed_settings=0, production_rows=0, marker_present=True,
        instance_token=None,
    )
    _verify(production_like, token=None)  # accepted by this layer alone


def test_a_correlation_token_mismatch_is_still_refused() -> None:
    """Retained as a cheap signal, with fingerprints and neither token."""
    with pytest.raises(DatabaseTargetRefused, match="does not match") as excinfo:
        _verify(_probe(instance_token=OTHER_TOKEN))
    message = str(excinfo.value)
    assert TOKEN not in message
    assert OTHER_TOKEN not in message
    assert token_fingerprint(TOKEN) in message


def test_a_matching_correlation_token_is_never_sufficient_on_its_own() -> None:
    """The D190 defect, asserted so it cannot come back.

    A matching token must not substitute for container provenance: the
    identity decision belongs to `verify_container_provenance()`.
    """
    import inspect as _inspect

    from app.forward_tracking.runtime import smoke

    # The in-database verifier must not be the thing that decides identity.
    source = _inspect.getsource(smoke.verify_disposable_instance)
    assert "identity proof is not here" in source.lower()
    # And a matching token alone, with nothing else, is accepted by that
    # layer -- which is exactly why the operator never calls it first.
    _verify(_probe())


def test_the_token_is_never_disclosed_by_the_fingerprint() -> None:
    assert token_fingerprint(TOKEN) != TOKEN
    assert TOKEN not in token_fingerprint(TOKEN)
    assert len(token_fingerprint(TOKEN)) == 12
    assert token_fingerprint(None) == "<none>"
    assert token_fingerprint(TOKEN) != token_fingerprint(OTHER_TOKEN)


# =====================================================================
# P1 (D191) — the identity proof is Docker provenance, not SQL
# =====================================================================


def _prov(**over) -> ContainerProvenance:
    base = dict(
        reference="a11e-pg",
        container_id="c0ffee1234567890abcdef",
        name="a11e-pg",
        image="postgres:16-alpine",
        running=True,
        disposable_label="true",
        published=(("127.0.0.1", "55010"),),
    )
    base.update(over)
    return ContainerProvenance(**base)


def test_an_approved_ephemeral_container_is_accepted() -> None:
    verify_container_provenance(_prov(), expected_port=55010)


def test_a_stopped_container_is_refused() -> None:
    """Its old port may now be answered by something else entirely."""
    with pytest.raises(DatabaseTargetRefused, match="not running"):
        verify_container_provenance(_prov(running=False), expected_port=55010)


@pytest.mark.parametrize("label", [None, "", "false", "TRUE-ish", "1"])
def test_an_unlabelled_container_is_refused(label) -> None:
    with pytest.raises(DatabaseTargetRefused, match=DISPOSABLE_LABEL):
        verify_container_provenance(
            _prov(disposable_label=label), expected_port=55010
        )


@pytest.mark.parametrize(
    "image", ["alpine:3", "alpine/socat", "edoburu/pgbouncer:latest",
              "gcr.io/cloudsql-docker/gce-proxy:latest", "linuxserver/openssh-server"]
)
def test_a_tunnel_or_proxy_container_is_refused_by_the_image_check(image) -> None:
    """A labelled container publishing 5432 is not enough: a proxy or
    tunnel forwarding to production runs a non-PostgreSQL image."""
    with pytest.raises(DatabaseTargetRefused, match="approved PostgreSQL image"):
        verify_container_provenance(_prov(image=image), expected_port=55010)
    assert all(not image.startswith(p) for p in APPROVED_IMAGE_PREFIXES)


def test_a_mismatched_published_port_is_refused() -> None:
    """The URL must reach *this* container, not a neighbour."""
    with pytest.raises(DatabaseTargetRefused, match="does not publish"):
        verify_container_provenance(_prov(), expected_port=55011)
    # A container publishing nothing cannot be reached by any URL.
    with pytest.raises(DatabaseTargetRefused, match="does not publish"):
        verify_container_provenance(_prov(published=()), expected_port=55010)


def test_a_url_without_a_port_is_refused() -> None:
    with pytest.raises(DatabaseTargetRefused, match="names no port"):
        verify_container_provenance(_prov(), expected_port=None)


@pytest.mark.parametrize(
    "error",
    ["DockerNotAvailable", "InspectFailed", "EmptyInspect",
     "TimeoutExpired", "NoContainerReference"],
)
def test_unverifiable_provenance_fails_closed(error) -> None:
    """Missing Docker access, a missing daemon, an unknown container and a
    timeout are all refusals, never silent passes."""
    with pytest.raises(DatabaseTargetRefused, match="Unverifiable"):
        verify_container_provenance(
            ContainerProvenance(reference="x", error=error), expected_port=55010
        )


def test_missing_docker_is_detected_without_running_anything(monkeypatch) -> None:
    from app.forward_tracking.runtime import smoke

    monkeypatch.setattr(smoke.shutil, "which", lambda _name: None)
    monkeypatch.setattr(
        smoke.subprocess, "run",
        lambda *a, **k: pytest.fail("docker was invoked despite being absent"),
    )
    assert inspect_container("a11e-pg").error == "DockerNotAvailable"
    assert inspect_container("").error == "NoContainerReference"


def test_no_refusal_message_names_another_container_or_a_secret() -> None:
    for prov, port in (
        (_prov(running=False), 55010),
        (_prov(disposable_label=None), 55010),
        (_prov(image="alpine:3"), 55010),
        (_prov(), 55011),
        (ContainerProvenance(reference="x", error="InspectFailed"), 55010),
    ):
        with pytest.raises(DatabaseTargetRefused) as excinfo:
            verify_container_provenance(prov, expected_port=port)
        message = str(excinfo.value)
        assert SECRET not in message
        assert "postgresql://" not in message
        assert "no database connection, no write and no provider request" in (
            message.lower()
        )


def test_the_identity_gate_runs_before_any_connection(monkeypatch) -> None:
    """P1 ordering: a refusal must cost no connection and no write.

    `require_provisioned_container` is called before `get_engine`, so a bad
    container cannot even open a socket to the database.
    """
    operator = _operator()
    monkeypatch.setattr(
        operator, "_smoke_database_url",
        lambda: "postgresql://u:p@127.0.0.1:55010/vsignal",
    )
    monkeypatch.setattr(operator, "_smoke_container", lambda: "a11e-pg")
    monkeypatch.setattr(
        operator, "require_provisioned_container",
        lambda *_a: (_ for _ in ()).throw(DatabaseTargetRefused("nope")),
    )
    monkeypatch.setattr(
        operator, "get_engine",
        lambda *_a, **_k: pytest.fail("an engine was created despite a refusal"),
    )
    monkeypatch.setattr(
        operator, "_counted_client",
        lambda *a, **k: pytest.fail("a client was built despite a refusal"),
    )
    with pytest.raises(DatabaseTargetRefused):
        operator._verified_begin()


def test_every_live_subcommand_goes_through_the_container_gate() -> None:
    """`preflight`, `init-marker`, `observe`, `advance` and `replay` must
    all reach the Docker identity gate; none may read the database without
    it."""
    operator = _operator()
    source = Path(operator.__file__).read_text()
    for handler in ("run_preflight", "run_init_marker", "run_observe",
                    "run_advance", "run_replay"):
        body = source.split(f"def {handler}(")[1].split("\ndef ")[0]
        assert (
            "_verified_begin()" in body
            or "require_provisioned_container(" in body
        ), handler


# =====================================================================
# P1 (D192) — the published binding must match the whole endpoint
# =====================================================================


def test_a_matching_port_on_a_different_host_cannot_authorize() -> None:
    """The exact D192 bypass, at the gate that let it through.

    An approved container publishing `127.0.0.1:55010` must not authorize
    a connection to any other address on the same port.
    """
    approved = _prov(published=(("127.0.0.1", "55010"),))
    verify_container_provenance(
        approved, expected_host="127.0.0.1", expected_port=55010
    )
    for other in ("127.0.0.2", "10.0.0.7", "0.0.0.0", "::1"):
        with pytest.raises(DatabaseTargetRefused, match="does not publish"):
            verify_container_provenance(
                approved, expected_host=other, expected_port=55010
            )


def test_a_wildcard_published_container_is_refused() -> None:
    """`-p 55010:5432` binds `0.0.0.0` and `::`, which are reachable from
    other interfaces and do not pin the destination."""
    wildcard = _prov(published=(("0.0.0.0", "55010"), ("::", "55010")))
    with pytest.raises(DatabaseTargetRefused, match="wildcard bind is refused"):
        verify_container_provenance(
            wildcard, expected_host=LOOPBACK_HOST, expected_port=55010
        )


def test_an_address_family_mismatch_is_refused() -> None:
    """A container published on IPv6 loopback does not serve `127.0.0.1`."""
    v6_only = _prov(published=(("::1", "55010"),))
    with pytest.raises(DatabaseTargetRefused, match="does not publish"):
        verify_container_provenance(
            v6_only, expected_host=LOOPBACK_HOST, expected_port=55010
        )


def test_the_refusal_names_the_correct_publish_flag() -> None:
    with pytest.raises(DatabaseTargetRefused) as excinfo:
        verify_container_provenance(
            _prov(published=()), expected_host=LOOPBACK_HOST, expected_port=55010
        )
    assert "-p 127.0.0.1:55010:5432" in str(excinfo.value)


def test_the_full_gate_refuses_an_alias_before_touching_docker(monkeypatch) -> None:
    """Ordering: the endpoint check precedes any Docker or database work,
    so an alias URL costs neither an inspect nor a connection."""
    from app.forward_tracking.runtime import smoke

    monkeypatch.setattr(
        smoke, "inspect_container",
        lambda *_a, **_k: pytest.fail("docker was consulted for an alias URL"),
    )
    with pytest.raises(DatabaseTargetRefused, match="literal address"):
        require_provisioned_container(
            "postgresql://u:p@other.test:55010/vsignal", "a11e-pg"
        )


def test_the_full_gate_refuses_a_remote_context_before_inspecting(
    monkeypatch,
) -> None:
    from app.forward_tracking.runtime import smoke

    monkeypatch.setenv("DOCKER_HOST", "tcp://10.0.0.9:2375")
    monkeypatch.delenv("DOCKER_CONTEXT", raising=False)
    monkeypatch.setattr(
        smoke, "inspect_container",
        lambda *_a, **_k: pytest.fail("a remote context was inspected"),
    )
    with pytest.raises(DatabaseTargetRefused, match="not a local unix socket"):
        require_provisioned_container(
            "postgresql://u:p@127.0.0.1:55010/vsignal", "a11e-pg"
        )


# =====================================================================
# P1 (D193) — Docker environment precedence
# =====================================================================


def test_a_local_docker_host_with_a_remote_context_is_refused() -> None:
    """**The D193 bypass.**

    Docker documents `DOCKER_CONTEXT` as overriding `DOCKER_HOST`; the CLI
    observed while fixing this reported `DOCKER_HOST` winning instead.
    That disagreement is version-dependent, so a gate that has to guess
    which one wins is not a gate: both set is refused outright.

    Required regression: a local unix `DOCKER_HOST` alongside a
    `DOCKER_CONTEXT` naming a remote daemon.
    """
    with pytest.raises(DatabaseTargetRefused, match="both set"):
        require_local_docker_context(
            {
                "DOCKER_HOST": "unix:///var/run/docker.sock",
                "DOCKER_CONTEXT": "remote-prod",
            }
        )


def test_the_conflict_is_refused_before_docker_is_even_located(monkeypatch) -> None:
    """Ambiguity costs no subprocess, no inspect and no connection."""
    from app.forward_tracking.runtime import smoke

    monkeypatch.setattr(
        smoke.shutil, "which",
        lambda _n: pytest.fail("docker was located despite an ambiguous env"),
    )
    with pytest.raises(DatabaseTargetRefused, match="both set"):
        require_local_docker_context(
            {"DOCKER_HOST": "unix:///x.sock", "DOCKER_CONTEXT": "remote-prod"}
        )


def test_a_remote_docker_context_alone_is_refused_by_dockers_own_answer(
    monkeypatch,
) -> None:
    """With only `DOCKER_CONTEXT` set, Docker resolves it and we validate
    whatever it reports -- no precedence reasoning of our own."""
    from app.forward_tracking.runtime import smoke

    monkeypatch.setattr(smoke.shutil, "which", lambda _n: "/usr/bin/docker")

    class _Res:
        returncode = 0
        stdout = "tcp://10.0.0.9:2375\n"

    monkeypatch.setattr(smoke.subprocess, "run", lambda *a, **k: _Res())
    with pytest.raises(DatabaseTargetRefused, match="not a local unix socket"):
        require_local_docker_context({"DOCKER_CONTEXT": "remote-prod"})


def test_the_injected_environment_reaches_the_docker_subprocess(
    monkeypatch,
) -> None:
    """The endpoint validated must be the one `docker inspect` will use,
    so the same environment is handed to the resolving call."""
    from app.forward_tracking.runtime import smoke

    seen = {}
    monkeypatch.setattr(smoke.shutil, "which", lambda _n: "/usr/bin/docker")

    class _Res:
        returncode = 0
        stdout = "unix:///var/run/docker.sock\n"

    def _run(_cmd, **kwargs):
        seen["env"] = kwargs.get("env")
        return _Res()

    monkeypatch.setattr(smoke.subprocess, "run", _run)
    require_local_docker_context({"DOCKER_CONTEXT": "some-context"})
    assert seen["env"] is not None
    assert seen["env"]["DOCKER_CONTEXT"] == "some-context"


def test_an_unknown_docker_context_fails_closed_against_real_docker() -> None:
    """Real Docker, no mocks: an unresolvable context is a refusal.

    Skipped where Docker is unavailable; nothing is created or changed on
    the machine, and no container is contacted.
    """
    import shutil as _shutil

    if _shutil.which("docker") is None:
        pytest.skip("docker is not available")
    with pytest.raises(DatabaseTargetRefused):
        require_local_docker_context(
            {"DOCKER_CONTEXT": "vsignal-no-such-context-d193"}
        )


def test_the_smoke_endpoint_may_not_be_the_test_database(monkeypatch) -> None:
    """The live smoke instance and the test instance must differ.

    Learned the hard way during Run #2: pointing the focused suite at the
    live smoke database let the forward-tracking fixtures truncate the
    forward stores, destroying a sealed signal and sixteen real events
    mid-run. Care is not a control; this is.
    """
    monkeypatch.setenv(
        "VSIGNAL_TEST_DATABASE_URL", "postgresql://u:p@127.0.0.1:55062/vsignal"
    )
    with pytest.raises(DatabaseTargetRefused, match="also VSIGNAL_TEST_DATABASE_URL"):
        require_loopback_endpoint("postgresql://u:p@127.0.0.1:55062/vsignal")
    # A different port on the same host is fine -- that is a separate
    # container, which is the whole point.
    assert require_loopback_endpoint(
        "postgresql://u:p@127.0.0.1:55099/vsignal"
    ) == (LOOPBACK_HOST, 55099)


def test_the_shared_database_guard_is_inert_when_no_test_url_is_set(
    monkeypatch,
) -> None:
    monkeypatch.delenv("VSIGNAL_TEST_DATABASE_URL", raising=False)
    assert require_loopback_endpoint(
        "postgresql://u:p@127.0.0.1:55062/vsignal"
    ) == (LOOPBACK_HOST, 55062)


# =====================================================================
# P1-2 (D195) — the destructive fixture itself refuses a smoke database
# =====================================================================


@requires_db
def test_the_destructive_fixture_refuses_a_smoke_marked_database(tmp_path) -> None:
    """The real protection, proved end to end with a real pytest run.

    The operator-side guard was not enough: the destruction originated in
    `tests/forward_tracking/conftest.py`, which migrates and `TRUNCATE`s
    the forward stores. This stamps a throwaway database as a smoke
    instance, seeds a row, runs pytest against it in a subprocess, and
    asserts that pytest **refused** and that the row **survived**.
    """
    import os as _os

    from sqlalchemy import create_engine, text

    from app.forward_tracking.runtime.capture import crypto_capture
    from app.forward_tracking.runtime.smoke import MARKER_TABLE
    from app.forward_tracking.runtime.tracking import capture_forward_decision
    from app.persistence.db import get_engine

    url = _os.environ["VSIGNAL_TEST_DATABASE_URL"]

    # Seed one real sealed signal, then stamp the instance as a smoke DB.
    capture = crypto_capture(art.actionable_crypto_analysis(), sealed_at=SEAL)
    assert capture.signal is not None
    with get_engine().begin() as conn:
        capture_forward_decision(conn, capture)
    engine = create_engine(url)
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    f"create table if not exists {MARKER_TABLE} "
                    "(stamped_at timestamptz not null default now())"
                )
            )
            conn.execute(text(f"insert into {MARKER_TABLE} default values"))

        result = subprocess.run(
            [
                sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                "tests/forward_tracking/test_models.py",
            ],
            cwd=str(REPO_ENGINE_ROOT),
            capture_output=True,
            text=True,
            env={**_os.environ, "VSIGNAL_TEST_DATABASE_URL": url},
        )
        combined = result.stdout + result.stderr
        assert "refusing to run the forward-tracking suite" in combined, combined[-2000:]
        assert result.returncode != 0

        # Fail closed means fail *closed*: the marker and the seeded signal
        # are both still there.
        with engine.begin() as conn:
            assert conn.execute(
                text(f"select count(*) from {MARKER_TABLE}")
            ).scalar() == 1
            assert conn.execute(
                text("select count(*) from forward_signals where forward_signal_id = :s"),
                {"s": capture.signal.forward_signal_id},
            ).scalar() == 1
    finally:
        with engine.begin() as conn:
            conn.execute(text(f"drop table if exists {MARKER_TABLE}"))
        engine.dispose()


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://u:p@127.0.0.1:1/nope",   # nothing listening
        "not a url",                            # unparseable
        "postgresql://u:p@127.0.0.1:55099/absent",  # no such database
    ],
)
def test_the_fixture_guard_refuses_when_absence_cannot_be_established(
    url, monkeypatch
) -> None:
    """**Fail closed.** The first version of this guard returned "not a
    smoke database" for any exception, so an unreadable marker authorized
    the migration and the `TRUNCATE`. Absence must be proved, not assumed.
    """
    from tests.forward_tracking import conftest as ft_conftest

    class _Exited(RuntimeError):
        """Stands in for `pytest.exit`, so the guard's own abort is
        observable without ending this session."""

    exited = {}

    def _fake_exit(reason, returncode=0):
        exited["reason"] = reason
        raise _Exited(reason)

    monkeypatch.setattr(ft_conftest.pytest, "exit", _fake_exit)
    with pytest.raises(_Exited):
        ft_conftest._assert_not_a11e_smoke_database(url)
    assert "could not be established" in exited["reason"]
    assert "Nothing was migrated, truncated or dropped" in exited["reason"]


@requires_db
def test_the_fixture_guard_accepts_a_database_with_no_marker() -> None:
    """A genuinely fresh, isolated test database must still be usable --
    absence is positively established here, not assumed."""
    import os as _os

    from tests.forward_tracking import conftest as ft_conftest

    # This very suite is running against it, so by construction the marker
    # is absent and the guard returns cleanly.
    ft_conftest._assert_not_a11e_smoke_database(
        _os.environ["VSIGNAL_TEST_DATABASE_URL"]
    )


@requires_db
def test_the_fixture_refuses_an_empty_marker_table(tmp_path) -> None:
    """**Existence disqualifies, rows or no rows (D196).**

    A stamped instance whose marker rows were cleared is still a smoke
    instance. The earlier guard keyed on row count and would have
    migrated and truncated it.
    """
    import os as _os

    from sqlalchemy import create_engine, text

    from app.forward_tracking.runtime.capture import crypto_capture
    from app.forward_tracking.runtime.smoke import MARKER_TABLE
    from app.forward_tracking.runtime.tracking import capture_forward_decision
    from app.persistence.db import get_engine

    url = _os.environ["VSIGNAL_TEST_DATABASE_URL"]
    capture = crypto_capture(art.actionable_crypto_analysis(), sealed_at=SEAL)
    assert capture.signal is not None
    with get_engine().begin() as conn:
        capture_forward_decision(conn, capture)

    engine = create_engine(url)
    try:
        with engine.begin() as conn:
            # Created, deliberately with NO rows.
            conn.execute(
                text(
                    f"create table if not exists {MARKER_TABLE} "
                    "(stamped_at timestamptz not null default now())"
                )
            )
            assert conn.execute(
                text(f"select count(*) from {MARKER_TABLE}")
            ).scalar() == 0

        result = _run_suite_against(url)
        assert "refusing to run the forward-tracking suite" in result, result[-1500:]
        _assert_rows_survived(engine, capture.signal.forward_signal_id)
    finally:
        try:
            with engine.begin() as conn:
                conn.execute(text(f"drop table if exists {MARKER_TABLE}"))
        finally:
            engine.dispose()


@requires_db
def test_the_fixture_refuses_when_marker_rows_are_unreadable(tmp_path) -> None:
    """Insufficient privilege on the marker table is still a refusal.

    Existence is read from the catalog via `to_regclass`, which needs no
    `SELECT` on the table, so revoking access hides the rows but not the
    instance. Verified directly: the limited role is denied `SELECT` yet
    the catalog still reports the table.
    """
    import os as _os
    from urllib.parse import urlsplit, urlunsplit

    from sqlalchemy import create_engine, text

    from app.forward_tracking.runtime.capture import crypto_capture
    from app.forward_tracking.runtime.smoke import MARKER_TABLE
    from app.forward_tracking.runtime.tracking import capture_forward_decision
    from app.persistence.db import get_engine

    url = _os.environ["VSIGNAL_TEST_DATABASE_URL"]
    capture = crypto_capture(art.actionable_crypto_analysis(), sealed_at=SEAL)
    assert capture.signal is not None
    with get_engine().begin() as conn:
        capture_forward_decision(conn, capture)

    role, password = "a11e_d196_limited", "d196pw"
    engine = create_engine(url)
    parts = urlsplit(url)
    limited_url = urlunsplit(
        (
            parts.scheme,
            f"{role}:{password}@{parts.hostname}:{parts.port}",
            parts.path,
            "",
            "",
        )
    )
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    f"create table if not exists {MARKER_TABLE} "
                    "(stamped_at timestamptz not null default now())"
                )
            )
            conn.execute(text(f"insert into {MARKER_TABLE} default values"))
            conn.execute(text(f"drop role if exists {role}"))
            conn.execute(
                text(f"create role {role} login password '{password}'")
            )
            conn.execute(text("grant usage on schema public to " + role))
            conn.execute(
                text(f"revoke all on {MARKER_TABLE} from {role}")
            )

        limited = create_engine(limited_url)
        try:
            from sqlalchemy.exc import ProgrammingError

            with limited.connect() as conn:
                # The rows are genuinely unreadable...
                with pytest.raises(ProgrammingError, match="permission denied"):
                    conn.execute(text(f"select count(*) from {MARKER_TABLE}"))
            with limited.connect() as conn:
                # ...but the catalog still reports the table.
                assert conn.execute(
                    text(
                        "select to_regclass('public."
                        f"{MARKER_TABLE}') is not null"
                    )
                ).scalar() is True
        finally:
            limited.dispose()

        result = _run_suite_against(limited_url)
        assert "refusing to run the forward-tracking suite" in result, result[-1500:]
        _assert_rows_survived(engine, capture.signal.forward_signal_id)
    finally:
        # Each statement in its own transaction and best-effort: batching
        # them meant one failure rolled back the marker drop and left the
        # instance looking like a smoke database to every later run.
        for statement in (
            f"drop table if exists {MARKER_TABLE}",
            f"revoke all on schema public from {role}",
            f"drop owned by {role}",
            f"drop role if exists {role}",
        ):
            try:
                with engine.begin() as conn:
                    conn.execute(text(statement))
            except Exception:
                pass
        engine.dispose()


def _run_suite_against(url: str) -> str:
    """Run a real pytest session against `url` and return its output."""
    import os as _os

    result = subprocess.run(
        [
            sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
            "tests/forward_tracking/test_models.py",
        ],
        cwd=str(REPO_ENGINE_ROOT),
        capture_output=True,
        text=True,
        env={**_os.environ, "VSIGNAL_TEST_DATABASE_URL": url},
    )
    assert result.returncode != 0, "pytest should have refused"
    return result.stdout + result.stderr


def _assert_rows_survived(engine, signal_id: str) -> None:
    """Fail closed means fail closed: nothing was truncated or dropped."""
    from sqlalchemy import text

    from app.forward_tracking.runtime.smoke import MARKER_TABLE

    with engine.begin() as conn:
        assert conn.execute(
            text("select count(*) from forward_signals where forward_signal_id = :s"),
            {"s": signal_id},
        ).scalar() == 1
        assert conn.execute(
            text(f"select to_regclass('public.{MARKER_TABLE}') is not null")
        ).scalar() is True
