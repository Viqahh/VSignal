#!/usr/bin/env python3
"""A11E controlled forward smoke -- bounded operator command.

    python scripts/a11e_controlled_forward_smoke.py plan
    python scripts/a11e_controlled_forward_smoke.py preflight
    python scripts/a11e_controlled_forward_smoke.py observe  --live --budget 6
    python scripts/a11e_controlled_forward_smoke.py advance   --live --budget 6 \
        --signal <forward_signal_id>
    python scripts/a11e_controlled_forward_smoke.py replay --signal <id>

Every subcommand is **one explicit operator step**. There is no scheduler,
no worker, no polling loop and no retry loop: `advance` performs at most one
acquisition attempt and exits, so a stalled market costs nothing and an
operator decides when to try again.

`plan`, `preflight` and `replay` are offline and make **zero** outbound
requests. `observe` and `advance` refuse to run without both `--live` and a
positive `--budget`, so the default of any invocation is a dry run.

Safety, mechanically:

* the request budget is enforced inside the httpx transport
  (`CountingTransport`), so a timeout, a 429 and each internal pagination
  page are all charged; the ledger file carries spend **across** operator
  invocations, which is what makes "12 for the entire run" enforceable;
* the database target is read from `VSIGNAL_SMOKE_DATABASE_URL` and nothing
  else. The ambient `DATABASE_URL` -- which on this machine points at
  managed production -- is never read by this script, so production cannot
  be reached even by misconfiguration. The smoke URL is classified by host
  and refused unless disposable and local, **before** any request or write;
* nothing is printed but instruments, timeframes, canonical keys,
  dispositions, event types, sequence numbers, digests and counts. No URL,
  no query string, no header, no credential, no raw provider payload, and
  no price beyond what a sealed signal already records.

This script seals and resolves signals through the **accepted A11D**
`crypto_capture`, `capture_forward_decision`, `CryptoForwardAcquisition` and
`advance_forward_signal`. It adds no provider, no capability, no timeframe
inference and no analysis or risk logic of its own.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import httpx

REPO_ENGINE_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ENGINE_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ENGINE_ROOT))

from app.api.analysis_v3_service import AnalysisV3HttpService  # noqa: E402
from app.api.cross_asset_analysis_service import (  # noqa: E402
    RUNTIME_HISTORY_LIMIT,
    CrossAssetAnalysisService,
    resolve_runtime_capability,
)
from app.config import settings  # noqa: E402
from app.cross_asset.settings import cross_asset_settings  # noqa: E402
from app.cross_asset.twelve_data import (  # noqa: E402
    TwelveDataCrossAssetProvider,
)
from app.forward_tracking import repository as repo  # noqa: E402
from app.forward_tracking.models import ForwardOutcomeEvent  # noqa: E402
from app.forward_tracking.resolver import rebuild  # noqa: E402
from app.forward_tracking.runtime.acquisition import (  # noqa: E402  # noqa: E402
    CrossAssetForwardAcquisition,
    CryptoForwardAcquisition,
)
from app.forward_tracking.runtime.capture import (  # noqa: E402
    cross_asset_capture,
    crypto_capture,
)
from app.forward_tracking.runtime.ingestion import (  # noqa: E402
    advance_forward_signal,
)
from app.forward_tracking.runtime.smoke import (  # noqa: E402
    DISPOSABLE_LABEL,
    MAX_SMOKE_REQUESTS,
    BudgetExhausted,
    CountingTransport,
    RequestBudget,
    classify_database_target,
    probe_instance,
    require_loopback_endpoint,
    require_provisioned_container,
    stamp_disposable_marker,
    token_fingerprint,
    verify_disposable_instance,
)
from app.forward_tracking.runtime.tracking import (  # noqa: E402
    capture_forward_decision,
)
from app.market_data.binance import BinanceSpotProvider  # noqa: E402
from app.multi_strategy.domain import StrategyFamily  # noqa: E402
from app.multi_strategy.news import NewsService  # noqa: E402
from app.persistence.db import get_engine  # noqa: E402
from app.reference_quotes import (  # noqa: E402
    BinanceReferenceQuoteProvider,
    ReferenceQuoteService,
)
from app.trading_modes.acquisition import TradingModeMarketDataService  # noqa: E402
from app.trading_modes.domain import TradingStyle  # noqa: E402

#: The frozen observation plan. Closed on purpose: no symbol, timeframe or
#: style may be supplied on the command line, so an operator cannot widen
#: the smoke into an unplanned provider sweep.
#:
#: `M5` is the deliberate choice. `M1` needs 1,446 closed bars of analysis
#: history, which is two Binance pages and therefore two charged requests
#: for the same decision; `M5` needs 294, one page. `TREND_FOLLOWING` is
#: chosen over `AUTO`/`NEWS` because a technical family needs no Alpha
#: Vantage NEWS request, and the budget is a ceiling to stay under, not to
#: spend.
PLAN = {
    "surface": "CRYPTO_V3",
    "symbol": "BTCUSDT",
    "timeframe": "M5",
    "trading_style": "SCALPING",
    "strategy_family": "TREND_FOLLOWING",
}

#: The frozen cross-asset observation plan, used only when crypto is
#: unavailable or already complete. `EURUSD M5` is a **verified**
#: `INTRADAY_CANDLES` capability on Twelve Data in the accepted registry; no
#: instrument, timeframe or provider is substituted, and an unverified cell
#: is refused by the accepted `CrossAssetForwardAcquisition` itself.
CROSS_PLAN = {
    "surface": "CROSS_ASSET",
    "instrument": "EURUSD",
    "timeframe": "M5",
    "trading_style": "SCALPING",
    "strategy_family": "TREND_FOLLOWING",
}

_LEDGER_DEFAULT = Path("artifacts/a11e/request_ledger.json")

EXIT_OK = 0
EXIT_REFUSED = 2
EXIT_BUDGET = 3
EXIT_INCOMPLETE = 4


# =====================================================================
# wiring
# =====================================================================


def _smoke_database_url() -> str:
    url = os.environ.get("VSIGNAL_SMOKE_DATABASE_URL")
    if not url:
        raise SystemExit(
            "VSIGNAL_SMOKE_DATABASE_URL is not set. The A11E smoke never "
            "falls back to the ambient DATABASE_URL: point it at a "
            "disposable local PostgreSQL instance explicitly."
        )
    return url


def _verified_begin():
    """Both database gates, in order, before anything else can happen.

    1. the URL must name the literal loopback endpoint
       (`require_loopback_endpoint`), and the container Docker reports must
       publish exactly that `host:port` from a **local** daemon
       (`require_provisioned_container`) -- a matching port alone is not a
       matching destination;
    2. the **instance** must then prove it is disposable
       (`verify_disposable_instance`), because a loopback address can
       still be a tunnel to a managed production database.

    Returns the transaction factory for the verified target. Every
    connection in this script is scoped to this explicit URL; no engine is
    ever created from the ambient configuration.
    """
    url = _smoke_database_url()
    host, _port = require_loopback_endpoint(url)
    # -- the identity gate, BEFORE the first connection -----------------
    provenance = require_provisioned_container(url, _smoke_container())
    engine = get_engine(url)
    with engine.begin() as conn:
        probe = probe_instance(conn)
    verify_disposable_instance(probe, expected_token=_smoke_instance_token())
    return engine.begin, host, (probe, provenance)


def _smoke_container() -> str:
    """The container this run provisioned -- the identity proof's subject.

    Verified through the **Docker daemon**, not through the database. D190
    asked the database to vouch for itself via a custom configuration
    parameter; a client can set those itself with `SET`, `set_config()` or
    `PGOPTIONS`, so that proved nothing.
    """
    reference = os.environ.get("VSIGNAL_SMOKE_CONTAINER")
    if not reference:
        raise SystemExit(
            "VSIGNAL_SMOKE_CONTAINER is not set. Provision a throwaway "
            f"PostgreSQL container labelled {DISPOSABLE_LABEL}=true and name "
            "it here, so its identity can be verified through Docker rather "
            "than by asking the database about itself."
        )
    return reference


def _smoke_instance_token() -> str | None:
    """An optional correlation token. **Not** an identity proof."""
    return os.environ.get("VSIGNAL_SMOKE_INSTANCE_TOKEN") or None


def _counted_client(budget: RequestBudget, base_url: str) -> httpx.Client:
    return httpx.Client(
        base_url=base_url, timeout=10.0, transport=CountingTransport(budget)
    )


class CountedTwelveDataGateway:
    """The accepted Twelve Data provider, with a budget-counted client.

    The accepted `LiveCrossAssetMarketDataGateway` builds its providers
    internally and takes no client, so a request through it cannot be
    charged at the transport. This shim exists only to inject the counted
    client into the **accepted** `TwelveDataCrossAssetProvider`, which is
    the same injection the existing provider tests use.

    It is not a new adapter and cannot become one: it serves exactly one
    provider and refuses every other capability, so no instrument,
    timeframe or provider substitution is reachable through it.
    """

    def __init__(self, budget: RequestBudget) -> None:
        self._budget = budget

    def fetch(
        self, capability, *, instrument: str, limit: int, reference_time: datetime | None = None
    ):
        if capability.provider != "TWELVE_DATA" or capability.timeframe is None:
            raise SystemExit(
                f"refusing to dispatch capability provider {capability.provider!r}: "
                "the A11E cross-asset path serves the verified Twelve Data "
                "intraday cell only, and substitutes nothing"
            )
        client = _counted_client(self._budget, cross_asset_settings.twelve_data_base_url)
        try:
            provider_clock = (
                (lambda: reference_time) if reference_time is not None
                else (lambda: datetime.now(UTC))
            )
            with TwelveDataCrossAssetProvider(client=client, clock=provider_clock) as provider:
                return provider.fetch_candles(
                    instrument=instrument,
                    timeframe=capability.timeframe,
                    limit=limit,
                )
        finally:
            client.close()


def _budget(args) -> RequestBudget:
    return RequestBudget(cap=args.budget, ledger_path=Path(args.ledger))


def _require_live(args) -> None:
    if not args.live:
        raise SystemExit(
            "refusing to run without --live. This subcommand makes real "
            "provider requests and durable writes; the default is a dry run."
        )
    if args.budget <= 0:
        raise SystemExit("--budget must be a positive number of requests")


#: Every persisted field a replay or an audit depends on. Built from the
#: model's own field list rather than a hand-picked subset, so a field the
#: accepted A11B/A11C contract adds later is covered automatically instead
#: of silently falling outside the digest.
#:
#: The first digest shipped in D188 covered only sequence, event type,
#: target level, market key, lifecycle state and idempotency key -- so a
#: changed evidence OHLC value, a changed provider, a changed coverage
#: window or a changed target state all produced an *identical* digest, and
#: the digest could not do the one job an audit digest exists for. This
#: changes no A11C resolution semantics and no historical event: it only
#: widens what the operator hashes.
_DIGEST_EXCLUDED = frozenset({"recorded_at"})


def _digest_value(value):
    """Canonical, type-stable rendering for the digest."""
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        # Exact digits, so 1 and 1.00 are not silently the same evidence.
        return f"{value:f}"
    if isinstance(value, UUID):
        return str(value)
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(getattr(value, "value", value))


def _event_digest(events: list[ForwardOutcomeEvent]) -> str:
    """A stable digest binding **all** persisted event facts.

    Covers the evidence OHLC, the provider and `provider_as_of`, the
    coverage window and watermark, the target level and state, the
    lifecycle state, the data semantics, the acquisition identity and the
    idempotency key -- everything a replay reconstructs from and an auditor
    would need to detect tampering. A digest match therefore means the
    replayed stream is materially the stream that was persisted, not merely
    one with the same shape.
    """
    payload = [
        {
            name: _digest_value(getattr(event, name))
            for name in sorted(type(event).model_fields)
            if name not in _DIGEST_EXCLUDED
        }
        for event in sorted(events, key=lambda e: e.sequence)
    ]
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _load_events(begin, signal_id: str) -> list[ForwardOutcomeEvent]:
    with begin() as conn:
        return [
            ForwardOutcomeEvent(
                **{k: v for k, v in row.items() if k != "recorded_at"}
            )
            for row in repo.list_events(conn, forward_signal_id=signal_id)
        ]


def _load_signal(begin, signal_id: str):
    from app.forward_tracking.models import ForwardSignal

    with begin() as conn:
        row = repo.find_signal(conn, forward_signal_id=signal_id)
    if row is None:
        raise SystemExit(f"no sealed signal {signal_id} in the smoke database")
    return ForwardSignal(**{k: v for k, v in row.items() if k != "recorded_at"})


# =====================================================================
# subcommands
# =====================================================================


def run_plan(args) -> int:
    print("A11E CONTROLLED FORWARD SMOKE — PLAN (NO REQUEST IS MADE)")
    print(f"frozen ceiling: {MAX_SMOKE_REQUESTS} outbound requests for the whole run\n")
    for key, value in PLAN.items():
        print(f"  {key:<16} {value}")
    print("\nexpected spend for one crypto observation:")
    print("  observe : 1 klines page (M5 needs 294 closed bars) + 1 reference quote")
    print("            0 NEWS requests — TREND_FOLLOWING is a technical family")
    print("  advance : 1 bounded klines request per attempt, 0 when not due")
    print("\ncross-asset: attempted only if crypto completes inside the ceiling.")
    print("A non-actionable disposition is reported as such and is not a failure.")
    return EXIT_OK


def run_preflight(args) -> int:
    """Offline. Proves isolation and readiness without spending anything."""
    print("A11E PREFLIGHT (OFFLINE — NO REQUEST IS MADE)\n")
    url = _smoke_database_url()
    classification, host = classify_database_target(url)
    print(f"  smoke database host        {host}")
    print(f"  classification             {classification}")
    try:
        require_loopback_endpoint(url)
    except Exception as exc:
        print(f"\nREFUSED (endpoint gate): {exc}")
        return EXIT_REFUSED

    try:
        provenance = require_provisioned_container(url, _smoke_container())
    except Exception as exc:
        print(f"\nREFUSED (container identity gate): {exc}")
        return EXIT_REFUSED
    print(f"  container                  {provenance.name} "
          f"{provenance.container_id[:12]}")
    print(f"  container image            {provenance.image}")
    print("  published 5432/tcp         "
          f"{[f'{h}:{p}' for h, p in provenance.published]}")

    engine = get_engine(url)
    with engine.begin() as conn:
        probe = probe_instance(conn)
        tables = conn.exec_driver_sql(
            "select table_name from information_schema.tables "
            "where table_schema = 'public' and table_name like 'forward%%'"
        ).scalars().all()
    print(f"  database name              {probe.database_name}")
    print(f"  correlation token          {token_fingerprint(probe.instance_token)}")
    print(f"  cluster system id          {probe.system_identifier}")
    print(f"  managed-provider settings  {probe.managed_settings}")
    print(f"  disposable marker          {probe.marker_present}")
    print(f"  accepted production rows   {probe.production_rows}")
    try:
        verify_disposable_instance(probe, expected_token=_smoke_instance_token())
    except Exception as exc:
        print(f"\nREFUSED (instance gate): {exc}")
        return EXIT_REFUSED
    print(f"\n  forward tables present     {sorted(tables)}")
    if len(tables) < 3:
        print("\nINCOMPLETE: run `alembic upgrade head` against the smoke URL first.")
        return EXIT_INCOMPLETE

    budget = RequestBudget(cap=min(args.budget, MAX_SMOKE_REQUESTS), ledger_path=Path(args.ledger))
    print(f"  ledger                     {args.ledger}")
    print(f"  spent / cap                {budget.spent} / {budget.cap}")
    print("\n  credentials                presence only, values never read here:")
    print(f"    binance base url set     {bool(settings.binance_base_url)}")
    print("\nPREFLIGHT OK — host and instance both verified, nothing spent.")
    print("The ambient DATABASE_URL is loaded by `app.config.settings` at")
    print("import, as it is for any engine command, but no engine, session or")
    print("connection in this script is ever created from it: every database")
    print("call is scoped to the explicit smoke URL verified above.")
    return EXIT_OK


def run_init_marker(args) -> int:
    """Stamp a throwaway instance as disposable. No provider request.

    Separate and explicit on purpose: the marker is what distinguishes a
    genuine disposable instance from a managed database reached through a
    local tunnel, so it must be an operator decision rather than something
    the smoke quietly creates for itself.
    """
    url = _smoke_database_url()
    host, _port = require_loopback_endpoint(url)
    try:
        require_provisioned_container(url, _smoke_container())
    except Exception as exc:
        print(f"REFUSED (container identity gate): {exc}")
        return EXIT_REFUSED
    engine = get_engine(url)
    try:
        with engine.begin() as conn:
            stamp_disposable_marker(conn, expected_token=_smoke_instance_token())
            probe = probe_instance(conn)
    except Exception as exc:
        print(f"REFUSED: {exc}")
        return EXIT_REFUSED
    print(f"stamped {host} / {probe.database_name} as DISPOSABLE")
    print(f"  correlation token          {token_fingerprint(probe.instance_token)}")
    print(f"  cluster system id          {probe.system_identifier}")
    print(f"  managed-provider settings  {probe.managed_settings}")
    print(f"  accepted production rows   {probe.production_rows}")
    return EXIT_OK


def run_observe(args) -> int:
    """Seal one forward signal from one genuine real analysis decision."""
    _require_live(args)
    begin, host, (probe, prov) = _verified_begin()
    budget = _budget(args)
    print("A11E OBSERVE — LIVE")
    print(f"  database host {host} / {probe.database_name}   VERIFIED DISPOSABLE")
    print(f"  container           {prov.name} {prov.container_id[:12]} "
          f"({prov.image})")
    print(f"  correlation token   {token_fingerprint(probe.instance_token)} "
          f"/ cluster {probe.system_identifier}")
    print(f"  budget {budget.spent}/{budget.cap} spent\n")

    if args.surface == "cross":
        return _observe_cross(args, budget, begin)

    market_client = _counted_client(budget, settings.binance_base_url)
    quote_client = _counted_client(budget, settings.binance_base_url)
    try:
        service = AnalysisV3HttpService(
            TradingModeMarketDataService(
                BinanceSpotProvider(settings.binance_base_url, client=market_client)
            ),
            # The accepted degradation path: no NEWS provider is constructed,
            # so no Alpha Vantage request is made and `strategy_analysis`
            # degrades exactly as the accepted service already handles.
            NewsService(provider=None),
            ReferenceQuoteService(
                BinanceReferenceQuoteProvider(
                    settings.binance_base_url, client=quote_client
                )
            ),
            clock=lambda: datetime.now(tz=UTC),
        )
        result = service.build_analysis(
            symbol=PLAN["symbol"],
            timeframe=PLAN["timeframe"],
            trading_style=PLAN["trading_style"],
            strategy_family=PLAN["strategy_family"],
        )
        sealed_at = datetime.now(tz=UTC)
        capture = crypto_capture(result.analysis, sealed_at=sealed_at)
        with begin() as conn:
            capture_forward_decision(conn, capture)
    except BudgetExhausted as exc:
        print(f"BUDGET: {exc}")
        return EXIT_BUDGET
    finally:
        market_client.close()
        quote_client.close()

    return _report_capture(capture, sealed_at, budget)


def _label(value) -> str:
    """Render an enum or a plain string identically."""
    return getattr(value, "value", value)


def _report_capture(capture, sealed_at, budget) -> int:
    opp = capture.opportunity
    print(f"  requests spent      {budget.spent}/{budget.cap}")
    print(f"  opportunity         {opp.forward_opportunity_id}")
    print(f"  disposition         {_label(opp.disposition)}")
    print(f"  analysis anchor     {_label(opp.anchor_kind)} {opp.anchor_value}")
    print(f"  sealed at           {sealed_at.isoformat()}")
    if capture.signal is None:
        print("\n  NO SIGNAL SEALED — this is a genuine, recorded disposition,")
        print("  not a failure, and must not be reported as a tracked signal.")
        return EXIT_OK
    signal = capture.signal
    print(f"  signal              {signal.forward_signal_id}")
    print(f"  instrument / tf     {signal.instrument} {signal.timeframe}")
    print(f"  direction           {_label(signal.direction)}")
    print(f"  first admissible    {signal.first_admissible_market_key.isoformat()}")
    print(f"  expires at          {signal.expires_at.isoformat()}")
    print("\n  Next: wait for that bar to close, then `advance --signal <id>`.")
    return EXIT_OK


def _observe_cross(args, budget: RequestBudget, begin) -> int:
    """One genuine cross-asset decision through the accepted service."""
    capability = resolve_runtime_capability(
        instrument=CROSS_PLAN["instrument"], timeframe=CROSS_PLAN["timeframe"]
    )
    print(f"  capability          {capability.provider} "
          f"{capability.timeframe} {_label(capability.data_shape)}")
    try:
        service = CrossAssetAnalysisService(
            CountedTwelveDataGateway(budget),
            clock=lambda: datetime.now(tz=UTC),
        )
        analysis = service.analyze(
            instrument=CROSS_PLAN["instrument"],
            timeframe=CROSS_PLAN["timeframe"],
            style=TradingStyle(CROSS_PLAN["trading_style"]),
            strategy=StrategyFamily(CROSS_PLAN["strategy_family"]),
        )
        sealed_at = datetime.now(tz=UTC)
        capture = cross_asset_capture(analysis, sealed_at=sealed_at)
        with begin() as conn:
            capture_forward_decision(conn, capture)
    except BudgetExhausted as exc:
        print(f"BUDGET: {exc}")
        return EXIT_BUDGET
    print(f"  history limit       {RUNTIME_HISTORY_LIMIT} bars requested")
    return _report_capture(capture, sealed_at, budget)


def _advance_cross(args, budget: RequestBudget, begin) -> int:
    try:
        result = advance_forward_signal(
            forward_signal_id=args.signal,
            begin=begin,
            acquisition=CrossAssetForwardAcquisition(
                CountedTwelveDataGateway(budget)
            ),
            reference_time=datetime.now(tz=UTC),
        )
    except BudgetExhausted as exc:
        print(f"BUDGET: {exc}")
        return EXIT_BUDGET
    return _report_advance(result, budget)


def _report_advance(result, budget: RequestBudget) -> int:
    print(f"  requests spent      {budget.spent}/{budget.cap}")
    print(f"  provider called     {result.provider_called}")
    print(f"  coverage recorded   {result.coverage_recorded}")
    print(f"  events appended     {result.events_appended}")
    snapshot = result.resolution.snapshot
    print(f"  lifecycle           {_label(snapshot.lifecycle_state)}")
    print(f"  next market key     {snapshot.expected_next_market_key.isoformat()}")
    if snapshot.waiting_for_market_key is not None:
        print(f"  waiting for         {snapshot.waiting_for_market_key.isoformat()}")
        if not result.provider_called:
            # Only honest when this invocation really made no call. A cycle
            # that ingested evidence and *then* ran out of due keys has
            # spent a request, and saying otherwise would misreport the
            # ledger in the evidence packet.
            print("\n  NOT DUE — zero provider requests were made, by design.")
        else:
            print("\n  Evidence ingested; the next key is not due yet.")
    if result.acquisition is not None and result.acquisition.failure:
        print(f"  provider failure    {result.acquisition.failure}")
        print("  (uncertainty, not a market gap and not an outcome)")
    return EXIT_OK


def run_advance(args) -> int:
    """One acquisition/ingestion attempt. No retry, no loop."""
    _require_live(args)
    if not args.signal:
        raise SystemExit("--signal is required")
    begin, host, (probe, prov) = _verified_begin()
    budget = _budget(args)
    print("A11E ADVANCE — LIVE")
    print(f"  database host {host} / {probe.database_name}   VERIFIED DISPOSABLE")
    print(f"  container           {prov.name} {prov.container_id[:12]} "
          f"({prov.image})")
    print(f"  correlation token   {token_fingerprint(probe.instance_token)} "
          f"/ cluster {probe.system_identifier}")
    print(f"  budget {budget.spent}/{budget.cap} spent\n")

    if budget.remaining <= 0:
        print(
            f"BUDGET: {budget.spent}/{budget.cap} already spent for this run; "
            "no further provider request is permitted"
        )
        return EXIT_BUDGET
    if args.surface == "cross":
        return _advance_cross(args, budget, begin)
    client = _counted_client(budget, settings.binance_base_url)
    try:
        market = TradingModeMarketDataService(
            BinanceSpotProvider(settings.binance_base_url, client=client)
        )
        result = advance_forward_signal(
            forward_signal_id=args.signal,
            begin=begin,
            acquisition=CryptoForwardAcquisition(market.get_bounded_history),
            reference_time=datetime.now(tz=UTC),
        )
    except BudgetExhausted as exc:
        print(f"BUDGET: {exc}")
        return EXIT_BUDGET
    finally:
        client.close()

    return _report_advance(result, budget)


def _canonical(model) -> dict:
    """Every persisted field, rendered deterministically."""
    return {
        name: _digest_value(getattr(model, name))
        for name in sorted(type(model).model_fields)
        if name not in _DIGEST_EXCLUDED
    }


def run_export(args) -> int:
    """Export the sealed signal and **all** persisted event fields.

    Written so a reviewer can recompute the digest and re-derive every
    observed state from the file alone, with no database and no provider.
    A summarized event list in prose cannot be verified; this can.

    Run this **before** any container cleanup: a disposable instance is
    disposable, and Run #2's store survived only by luck in a dangling
    Docker volume.
    """
    if not args.signal:
        raise SystemExit("--signal is required")
    if not args.out:
        raise SystemExit("--out is required")
    begin, host, (probe, prov) = _verified_begin()
    signal = _load_signal(begin, args.signal)
    events = _load_events(begin, args.signal)
    payload = {
        "export_version": "a11e-evidence-export-v1",
        "exported_at": datetime.now(tz=UTC).isoformat(),
        "source": {
            "database_host": host,
            "database_name": probe.database_name,
            "cluster_system_identifier": probe.system_identifier,
            "container": prov.name,
            "container_id": prov.container_id,
            "container_image": prov.image,
        },
        "signal": _canonical(signal),
        "events": [_canonical(event) for event in events],
        "event_count": len(events),
        "stream_digest": _event_digest(events),
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print(f"exported {len(events)} events for {args.signal}")
    print(f"  stream digest   {payload['stream_digest']}")
    print(f"  written to      {out}")
    print("\nNo credential, connection string or provider payload is included.")
    return EXIT_OK


def run_verify_export(args) -> int:
    """Recompute the digest and replay the outcome from the export alone.

    **Offline and database-free**: this reads nothing but the file, so a
    reviewer can reproduce the published digest and terminal state
    independently.
    """
    if not args.export:
        raise SystemExit("--export is required")
    from app.forward_tracking.models import ForwardOutcomeEvent, ForwardSignal

    payload = json.loads(Path(args.export).read_text())
    signal = ForwardSignal.model_validate(payload["signal"])
    events = [ForwardOutcomeEvent.model_validate(row) for row in payload["events"]]
    recomputed = _event_digest(events)
    claimed = payload["stream_digest"]
    snapshot = rebuild(signal, events, reference_time=signal.expires_at)

    print("A11E EXPORT VERIFICATION (OFFLINE — NO DATABASE, NO REQUEST)\n")
    print(f"  export version    {payload.get('export_version')}")
    print(f"  signal            {signal.forward_signal_id}")
    print(f"  instrument / tf   {signal.instrument} {signal.timeframe}")
    print(f"  events            {len(events)}")
    sequences = [event.sequence for event in events]
    gapless = sequences == list(range(1, len(events) + 1))
    print(f"  gapless sequence  {gapless}")
    print(f"  claimed digest    {claimed}")
    print(f"  recomputed digest {recomputed}")
    print(f"  DIGEST MATCH      {recomputed == claimed}")
    print("\n  replayed from the export alone:")
    print(f"    lifecycle       {_label(snapshot.lifecycle_state)}")
    states = ", ".join(
        f"{level}: {_label(state)}" for level, state in snapshot.target_states.items()
    )
    print(f"    target states   {states}")
    print(f"    ingested keys   {len(snapshot.ingested_market_keys)}")
    print(f"    evaluated keys  {len(snapshot.evaluated_market_keys)}")
    print(f"    provenance      {sorted({e.provider for e in events if e.provider})}")
    if recomputed != claimed or not gapless:
        print("\nVERIFICATION FAILED")
        return EXIT_INCOMPLETE
    print("\nVERIFIED — digest reproduced and every state replayed offline.")
    return EXIT_OK


def run_replay(args) -> int:
    """Offline. Rebuild every observed state from the append-only events."""
    if not args.signal:
        raise SystemExit("--signal is required")
    begin, _host, _verified = _verified_begin()
    signal = _load_signal(begin, args.signal)
    events = _load_events(begin, args.signal)
    now = datetime.now(tz=UTC)
    snapshot = rebuild(signal, events, reference_time=now)

    print("A11E REPLAY (OFFLINE — NO REQUEST IS MADE)\n")
    print(f"  signal              {signal.forward_signal_id}")
    print(f"  identity version    {signal.forward_identity_version}")
    print(f"  instrument / tf     {signal.instrument} {signal.timeframe}")
    print(f"  first admissible    {signal.first_admissible_market_key.isoformat()}")
    print(f"  expires at          {signal.expires_at.isoformat()}")
    print(f"  events              {len(events)}")
    sequences = [event.sequence for event in events]
    gapless = sequences == list(range(1, len(events) + 1))
    print(f"  gapless sequence    {gapless}  {sequences}")
    print(f"  stream digest       {_event_digest(events)}")
    print("\n  event stream:")
    for event in events:
        key = (
            event.evidence_market_key.isoformat()
            if event.evidence_market_key
            else "-"
        )
        print(
            f"    {event.sequence:>3}  {event.event_type.value:<22} "
            f"{key:<26} {event.provider or '-'}"
        )
    print("\n  replayed state:")
    print(f"    lifecycle         {_label(snapshot.lifecycle_state)}")
    states = ", ".join(
        f"{level}: {_label(state)}" for level, state in snapshot.target_states.items()
    )
    print(f"    target states     {states}")
    print(f"    ingested keys     {[k.isoformat() for k in snapshot.ingested_market_keys]}")
    print(f"    evaluated keys    {[k.isoformat() for k in snapshot.evaluated_market_keys]}")
    print(f"    coverage marks    {[k.isoformat() for k in snapshot.coverage_watermarks]}")
    print(f"    certified gaps    {[k.isoformat() for k in snapshot.certified_gap_keys]}")
    print(f"    unavailable keys  {[k.isoformat() for k in snapshot.evidence_unavailable_keys]}")
    print(f"    next market key   {snapshot.expected_next_market_key.isoformat()}")
    providers = sorted({e.provider for e in events if e.provider})
    print(f"    provenance        {providers}")
    if not gapless:
        print("\nINCOMPLETE: the event sequence is not gapless.")
        return EXIT_INCOMPLETE
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=["plan", "preflight", "init-marker", "observe", "advance",
                 "replay", "export", "verify-export"],
    )
    parser.add_argument(
        "--live", action="store_true",
        help="make real provider requests and durable writes (default: dry run)",
    )
    parser.add_argument(
        "--budget", type=int, default=MAX_SMOKE_REQUESTS,
        help=f"outbound request ceiling for the whole run (max {MAX_SMOKE_REQUESTS})",
    )
    parser.add_argument("--ledger", default=str(_LEDGER_DEFAULT))
    parser.add_argument("--signal", default=None)
    parser.add_argument("--out", default=None, help="export destination path")
    parser.add_argument("--export", default=None, help="export file to verify")
    parser.add_argument(
        "--surface", choices=["crypto", "cross"], default="crypto",
        help="which frozen plan to observe; neither plan's instrument, "
             "timeframe or style can be set from the command line",
    )
    args = parser.parse_args(argv)
    handlers = {
        "plan": run_plan,
        "preflight": run_preflight,
        "init-marker": run_init_marker,
        "observe": run_observe,
        "advance": run_advance,
        "replay": run_replay,
        "export": run_export,
        "verify-export": run_verify_export,
    }
    return handlers[args.command](args)


if __name__ == "__main__":  # pragma: no cover - operator entry point
    raise SystemExit(main())
