"use client";

import { formatUtcTimestamp } from "../../../lib/format/datetime";
import { CandleChart } from "../CandleChart";
import type { ExecView, TabId, View } from "../types";
import { Badge, Card, Empty, Tile } from "../ui";

const money = (value: string | null | undefined, currency = "USD") =>
  value === null || value === undefined ? "—" : `${Number(value) >= 0 ? "" : "-"}${currency} ${Math.abs(Number(value)).toFixed(2)}`;

export function OverviewTab({ view, exec, go }: {
  view: View | null; exec: ExecView | null; go: (tab: TabId) => void;
}) {
  const account = exec?.account ?? null;
  const connected = exec?.connection.state === "CONNECTED";
  const simulated = Boolean(exec?.simulated || view?.simulated);
  const decision = view?.decision ?? null;
  const plan = exec?.plan ?? null;

  return <div className="vs-stack">
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <Tile label={`${exec?.symbol_spec?.symbol ?? "XAUUSD.m"} price`}
        value={exec?.quote ? `${exec.quote.bid} / ${exec.quote.ask}` : "—"}
        note={exec?.quote
          ? `bid / ask · ${simulated ? "SIMULATED series" : account?.provenance ?? "source unverified"}`
          : "Connect an account to read a price."} />
      <Tile label="Account equity" value={account ? money(account.equity, account.currency) : "—"}
        note={account ? `balance ${account.balance} · free margin ${account.free_margin}`
          : "No account connected."} />
      <Tile label="Realized today"
        value={exec ? money(exec.day.realized, account?.currency ?? "USD") : "—"}
        tone={exec && Number(exec.day.realized) > 0 ? "positive"
          : exec && Number(exec.day.realized) < 0 ? "negative" : undefined}
        note={exec ? `${exec.day.closed} closed · ${exec.day.blocked} blocked · ${exec.day.trade_day} Jakarta`
          : "No execution ledger yet."} />
      <Tile label="Operation status"
        value={exec?.kill_switch ? "KILL SWITCH ENGAGED"
          : exec?.settings.mode === "SIMULATED" ? "SIMULATED EXECUTION"
          : view?.running ? "MANUAL SESSION OPEN" : "MONITOR ONLY"}
        tone={exec?.kill_switch ? "negative" : undefined}
        note={connected ? `${account?.provenance} · ${account?.is_demo ? "DEMO" : "NOT DEMO"}`
          : "DISCONNECTED"} />
    </div>

    <div className="grid gap-4 xl:grid-cols-[2fr_1fr]">
      <Card title={`${exec?.symbol_spec?.symbol ?? "XAUUSD.m"} — M15`}
        aside={<Badge kind={simulated && (exec?.candles.length ?? 0) > 0 ? "warn" : "flat"}>
          {(exec?.candles.length ?? 0) === 0 ? "NO LIVE FEED"
            : simulated ? "SIMULATED SERIES" : "BROKER SERIES"}
        </Badge>}>
        <CandleChart candles={exec?.candles ?? []}
          label={simulated ? "Simulated XAUUSD.m M15 series" : "XAUUSD.m M15"} />
      </Card>

      <Card title="Latest verified signal"
        aside={<Badge kind={view?.verification === "VERIFIED" ? "good"
          : view?.verification === "MISMATCH" ? "bad" : "warn"}>
          {view ? (simulated ? `SIMULATED ${view.verification}` : view.verification) : "NO CHECK"}
        </Badge>}>
        {decision ? <>
          <p className={`rounded-md border px-3 py-4 text-center text-2xl font-bold ${
            decision.direction === "BUY" ? "border-emerald-500 bg-emerald-500/10 text-emerald-200"
              : decision.direction === "SELL" ? "border-red-500 bg-red-500/10 text-red-200"
              : "border-border bg-muted"}`}>{decision.direction}</p>
          <dl className="mt-3 space-y-2 text-sm">
            <div className="flex justify-between gap-3"><dt>Decision bar</dt>
              <dd className="text-right">{formatUtcTimestamp(decision.latest_observation, true)}</dd></div>
            <div className="flex justify-between gap-3"><dt>Canonical entry</dt>
              <dd className="tabular-nums">{decision.entry ?? "—"}</dd></div>
            <div className="flex justify-between gap-3"><dt>Planned stop</dt>
              <dd className="tabular-nums">{plan?.sl ?? "—"}</dd></div>
            <div className="flex justify-between gap-3"><dt>Planned target</dt>
              <dd className="tabular-nums">{plan?.tp ?? "—"}</dd></div>
            <div className="flex justify-between gap-3"><dt>Alert</dt>
              <dd>{view?.alert} · delivery {view?.delivery}</dd></div>
          </dl>
          <p className="mt-3 rounded-md border border-amber-500/50 bg-amber-500/10 px-3 py-2 text-xs">
            A signal is not permission to place an order. Stop and target above are the executor&apos;s
            plan from the owner&apos;s distance settings, not part of the canonical decision.
          </p>
        </> : <Empty>No canonical decision yet. Run Check Now on the Monitoring tab.</Empty>}
      </Card>
    </div>

    <div className="grid gap-4 xl:grid-cols-2">
      <Card title="Open positions">
        {exec && exec.positions.length > 0 ? <ul className="divide-y divide-border text-sm">
          {exec.positions.map((position) => <li key={position.ticket}
            className="flex flex-wrap items-baseline gap-x-3 gap-y-1 py-2">
            <span className="font-semibold">{position.direction}</span>
            <span className="tabular-nums">{position.lot} lot @ {position.entry}</span>
            <span className="text-muted-foreground">SL {position.sl} · TP {position.tp}</span>
            <span className="ml-auto font-mono text-xs">{position.ticket}</span>
          </li>)}
        </ul> : <Empty>No open position.</Empty>}
      </Card>
      <Card title="Recent activity">
        {exec && exec.orders.length > 0 ? <ul className="divide-y divide-border text-sm">
          {exec.orders.slice(0, 5).map((order) => <li key={order.intent_id}
            className="flex flex-wrap items-baseline gap-x-3 gap-y-1 py-2">
            <span className="font-mono text-xs">{formatUtcTimestamp(order.created, true)}</span>
            <span className="font-semibold">{order.direction}</span>
            <span>{order.status}</span>
            <span className="min-w-0 break-words text-muted-foreground">
              {order.refusals[0] ?? order.exit_reason ?? ""}
            </span>
            {order.net && <span className="ml-auto tabular-nums">{money(order.net)}</span>}
          </li>)}
        </ul> : <Empty>No execution attempt recorded.</Empty>}
      </Card>
    </div>

    <Card title="At-a-glance controls">
      <div className="flex flex-wrap gap-2 text-sm">
        <button type="button" onClick={() => go("monitoring")}
          className="min-h-11 rounded-md border border-border px-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
          Open Monitoring
        </button>
        <button type="button" onClick={() => go("execution")}
          className="min-h-11 rounded-md border border-border px-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
          Open Auto Execution
        </button>
        <button type="button" onClick={() => go("settings")}
          className="min-h-11 rounded-md border border-border px-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
          Open Settings
        </button>
      </div>
      <p className="mt-3 text-xs text-muted-foreground">
        Notification delivery stays disabled and no trading order leaves this machine. Simulated
        and real figures are never combined anywhere on this page.
      </p>
    </Card>
  </div>;
}
