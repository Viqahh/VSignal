"use client";

import { useState } from "react";
import { formatUtcTimestamp } from "../../../lib/format/datetime";
import type { ExecView, Order } from "../types";
import { Badge, Card, Empty, Tile, control } from "../ui";

const FILTERS = [
  { id: "all", label: "All" },
  { id: "trades", label: "Trades only" },
  { id: "blocked", label: "Blocked only" },
] as const;

const matches = (order: Order, filter: string) =>
  filter === "all"
  || (filter === "trades" && ["OPEN", "CLOSED"].includes(order.status))
  || (filter === "blocked" && !["OPEN", "CLOSED"].includes(order.status));

export function HistoryTab({ exec }: { exec: ExecView | null }) {
  const [filter, setFilter] = useState<string>("all");
  const [selected, setSelected] = useState<string | null>(null);

  if (!exec) return <Empty>Open the local monitor to load the execution ledger.</Empty>;
  const rows = exec.orders.filter((order) => matches(order, filter));
  const chosen = exec.orders.find((order) => order.intent_id === selected) ?? rows[0] ?? null;
  const modes = Object.entries(exec.performance);

  return <div className="vs-stack">
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <Tile label="Realized today" value={exec.day.realized}
        tone={Number(exec.day.realized) > 0 ? "positive"
          : Number(exec.day.realized) < 0 ? "negative" : undefined}
        note={`${exec.day.trade_day} Asia/Jakarta`} />
      <Tile label="Entries today" value={exec.day.entries}
        note={`${exec.day.targets} target · ${exec.day.stops} stop`} />
      <Tile label="Blocked today" value={exec.day.blocked} note="Refusals, with reasons" />
      <Tile label="Open positions" value={exec.positions.length}
        note={exec.simulated ? "SIMULATED book" : exec.account?.provenance ?? "—"} />
    </div>

    {modes.length === 0
      ? <Card title="Outcome statistics"><Empty>
          No closed trade yet, so there is no win rate or P/L to show.
        </Empty></Card>
      : <div className="grid gap-4 sm:grid-cols-2">
          {modes.map(([mode, stats]) => <Card key={mode} title={`Outcomes — ${mode}`}
            aside={<Badge kind={mode === "SIMULATED" ? "warn" : "flat"}>{mode}</Badge>}>
            <dl className="space-y-2 text-sm">
              <div className="flex justify-between gap-3"><dt>Closed trades</dt>
                <dd className="tabular-nums">{stats.closed_trades}</dd></div>
              <div className="flex justify-between gap-3"><dt>Wins / losses</dt>
                <dd className="tabular-nums">{stats.wins} / {stats.losses}</dd></div>
              <div className="flex justify-between gap-3"><dt>Win rate</dt>
                <dd className="tabular-nums">{stats.win_rate ? `${stats.win_rate}%` : "—"}</dd></div>
              <div className="flex justify-between gap-3"><dt>Net</dt>
                <dd className="tabular-nums">{stats.net}</dd></div>
            </dl>
            <p className="mt-2 text-xs text-muted-foreground">{stats.sample_note}</p>
          </Card>)}
          {modes.length > 1 && <p className="text-xs text-warning sm:col-span-2">
            Each account mode is counted on its own. Simulated and real outcomes are never
            combined into one figure.
          </p>}
        </div>}

    <div className="grid grid-cols-1 gap-4 xl:grid-cols-[2fr_1fr]">
      <Card title="Signal-to-order ledger" aside={<div className="flex flex-wrap gap-2">
        {FILTERS.map((option) => <button key={option.id} type="button"
          aria-pressed={filter === option.id} onClick={() => setFilter(option.id)}
          className={`${control} border py-1 ${filter === option.id
            ? "border-primary bg-primary text-primary-foreground" : "border-border"}`}>
          {option.label}
        </button>)}
      </div>}>
        {rows.length === 0 ? <Empty>No row matches this filter.</Empty>
          : <div className="overflow-x-auto">
            <table className="w-full min-w-[46rem] text-left text-sm">
              <caption className="sr-only">Every execution attempt, taken and refused</caption>
              <thead className="text-xs uppercase tracking-wider text-secondary-foreground">
                <tr>
                  <th scope="col" className="py-2 pr-3">Opened (UTC)</th>
                  <th scope="col" className="py-2 pr-3">Source</th>
                  <th scope="col" className="py-2 pr-3">Direction</th>
                  <th scope="col" className="py-2 pr-3">Lot</th>
                  <th scope="col" className="py-2 pr-3">Broker entry / planned quote</th>
                  <th scope="col" className="py-2 pr-3">Exit</th>
                  <th scope="col" className="py-2 pr-3">Net</th>
                  <th scope="col" className="py-2 pr-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {rows.map((order) => <tr key={order.intent_id}
                  className={order.intent_id === chosen?.intent_id ? "bg-secondary/40" : ""}>
                  <th scope="row" className="py-2 pr-3 font-normal">
                    <button type="button" onClick={() => setSelected(order.intent_id)}
                      className="text-left underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
                      {formatUtcTimestamp(order.created, true)}
                    </button>
                  </th>
                  <td className="py-2 pr-3">{`${order.timeframe ?? "M15"} · ${order.origin ?? "MANUAL"}`}</td>
                  <td className="py-2 pr-3">{order.direction}</td>
                  <td className="py-2 pr-3 tabular-nums">{order.lot}</td>
                  <td className="py-2 pr-3 tabular-nums">{
                    order.ticket ? order.entry ?? "—"
                      : order.planned_entry ?? (order.account_mode === "MT5_DEMO" ? "—" : order.entry ?? "—")
                  }</td>
                  <td className="py-2 pr-3 tabular-nums">{order.exit_price ?? "—"}</td>
                  <td className={`py-2 pr-3 tabular-nums ${order.net
                    ? Number(order.net) >= 0 ? "text-positive" : "text-negative" : ""}`}>
                    {order.net ?? "—"}
                  </td>
                  <td className="py-2 pr-3">
                    <Badge kind={order.status === "CLOSED" ? "flat"
                      : order.status === "OPEN" ? "good" : "bad"}>{order.status}</Badge>
                  </td>
                </tr>)}
              </tbody>
            </table>
          </div>}
      </Card>

      <Card title="Selected attempt and audit">
        {chosen ? <>
          <p className="font-semibold break-all">{chosen.intent_id}</p>
          <dl className="mt-3 space-y-2 text-sm">
            <div className="flex justify-between gap-3"><dt>Account mode</dt>
              <dd>{chosen.account_mode}</dd></div>
            <div className="flex justify-between gap-3"><dt>Timeframe / origin</dt>
              <dd>{`${chosen.timeframe ?? "M15"} · ${chosen.origin ?? "MANUAL"}`}</dd></div>
            <div className="flex justify-between gap-3"><dt>Signal authority</dt>
              <dd>CrossAssetAnalysisService</dd></div>
            <div className="flex justify-between gap-3"><dt>Decision bar</dt>
              <dd className="text-right">{chosen.signal_bar
                ? formatUtcTimestamp(chosen.signal_bar, true) : "—"}</dd></div>
            <div className="flex justify-between gap-3"><dt>Evidence nonce</dt>
              <dd className="break-all font-mono text-xs">{chosen.signal_nonce ?? "—"}</dd></div>
            <div className="flex justify-between gap-3"><dt>Broker ticket</dt>
              <dd className="font-mono text-xs">{chosen.ticket ?? "NONE"}</dd></div>
            <div className="flex justify-between gap-3"><dt>Broker retcode</dt>
              <dd className="font-mono text-xs">{chosen.retcode ?? "—"}</dd></div>
            <div className="flex justify-between gap-3"><dt>Planned broker quote</dt>
              <dd className="tabular-nums">{chosen.planned_entry ?? "—"}</dd></div>
            {!chosen.ticket && chosen.account_mode === "MT5_DEMO" && (
              <div className="flex justify-between gap-3"><dt>Worst-case risk entry, no fill</dt>
                <dd className="tabular-nums">{chosen.entry ?? "—"}</dd></div>
            )}
            <div className="flex justify-between gap-3"><dt>Stop / target</dt>
              <dd className="tabular-nums">{chosen.sl ?? "—"} / {chosen.tp ?? "—"}</dd></div>
            <div className="flex justify-between gap-3"><dt>Exit reason</dt>
              <dd>{chosen.exit_reason ?? "—"}</dd></div>
            <div className="flex justify-between gap-3"><dt>Gross / fees / net</dt>
              <dd className="tabular-nums">{chosen.gross ?? "—"} / {chosen.fees ?? "—"} / {chosen.net ?? "—"}</dd></div>
          </dl>
          {chosen.refusals.length > 0 && <div className="mt-3">
            <p className="text-xs font-semibold uppercase tracking-wider text-secondary-foreground">
              Refusal reasons
            </p>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-muted-foreground">
              {chosen.refusals.map((reason) => <li key={reason}>{reason}</li>)}
            </ul>
          </div>}
          {chosen.exit_reason === "AMBIGUOUS_SL_ASSUMED" && <p className="mt-3 text-xs text-warning">
            Both levels fell inside one candle. Without tick data the stop is assumed to have come
            first, which is the pessimistic reading.
          </p>}
        </> : <Empty>Select a row to see its audit trail.</Empty>}
      </Card>
    </div>

    <Card title="Monitor cycle history is not trade history">
      <p className="text-sm text-muted-foreground">
        The Monitoring tab records evidence validity, verdicts and alert decisions per candle. This
        page records order attempts, fills, refusals and realized P/L. A cycle with no trade never
        appears here as a filled trade.
      </p>
    </Card>
  </div>;
}
