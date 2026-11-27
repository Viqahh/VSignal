"use client";

import { Activity, ArrowRight, Briefcase, Landmark, Zap } from "lucide-react";
import { Badge } from "../../gold/ui";
import { TIMEFRAMES, type Dashboard } from "../types";
import { badge, label, text, wib } from "./labels";
import { monitoringState } from "./Monitoring";
import { Figure, Panel, secondary, signed } from "./parts";
import { executionState, OwnerPolicy, RiskToday, StateChain } from "./Risk";

export type TabId = "overview" | "monitoring" | "auto-trading" | "kinerja" | "peringatan";

export function Overview({ dashboard, go }: { dashboard: Dashboard; go: (tab: TabId) => void }) {
  const { execution, monitoring } = dashboard;
  const account = execution.connected_account ?? execution.account;
  const floating = execution.connected_account ? execution.connected_unrealized_pl : execution.unrealized_pl;
  const positions: Record<string, string>[] = execution.connected_account ? execution.connected_positions : execution.positions;
  const days = Object.entries(execution.day.by_account_mode ?? {});
  const link = (tab: TabId, name: string) =>
    <button type="button" className={`${secondary} !px-3`} onClick={() => go(tab)}>{name}<ArrowRight size={15} aria-hidden="true" /></button>;
  return (
    <div className="grid min-w-0 gap-4 lg:grid-cols-2">
      <Panel title="Broker" icon={<Landmark size={18} />}
        aside={<Badge kind={account ? "good" : "flat"}>{account ? "Connected" : "Disconnected"}</Badge>}>
        <dl className="grid grid-cols-2 gap-4">
          <Figure label="Account mode" value={label(execution.connection.kind)} note={account?.server ?? undefined} />
          <Figure label="Balance" value={account?.balance ?? "—"} />
          <Figure label="Equity" value={account?.equity ?? "—"} />
          <Figure label="Open P/L" value={floating ?? "—"} tone={signed(floating)} />
        </dl>
        {!account && <p className="mt-3 text-sm text-secondary-foreground">
          {text(execution.unavailable_detail) || "No account connected."}</p>}
        {execution.connected_account && execution.settings.mode === "SIMULATED" && <p className="mt-3 text-xs text-secondary-foreground">
          The figures above come from the read-only broker account; entries run in simulation.</p>}
      </Panel>

      <Panel title="Auto Trading" icon={<Zap size={18} />}
        aside={<Badge kind={badge(executionState(execution))}>{label(executionState(execution))}</Badge>}>
        <p className="mb-3 text-sm text-secondary-foreground">
          Mode {label(execution.settings.mode)} · profile {label(execution.settings.strategy_profile ?? "CUSTOM")} · timeframe {execution.settings.auto_timeframes.join(", ")}
          {execution.kill_switch ? " · emergency stop active" : ""}
          {execution.status ? ` — ${text(execution.status.reason)}` : ""}
        </p>
        <StateChain execution={execution} />
        <div className="mt-4 flex flex-wrap gap-2">{link("auto-trading", "Configure Auto Trading")}{link("kinerja", "View performance")}</div>
      </Panel>

      <Panel title="Monitoring and recent signals" icon={<Activity size={18} />} className="lg:col-span-2"
        aside={link("monitoring", "Open Monitoring")}>
        <div className="grid gap-4 md:grid-cols-2">
          {TIMEFRAMES.map((frame) => {
            const item = monitoring[frame];
            const direction = item.decision?.direction;
            return (
              <div key={frame} role="group" aria-label={`${frame} summary`} className="min-w-0 rounded-lg border border-border bg-background p-4">
                <div className="mb-3 flex items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold">{frame}</h3>
                  <Badge kind={badge(monitoringState(item))}>{label(monitoringState(item))}</Badge>
                </div>
                <dl className="grid grid-cols-2 gap-3">
                  <Figure label="Latest signal" value={label(direction)}
                    tone={direction === "BUY" ? "positive" : direction === "SELL" ? "negative" : undefined} />
                  <Figure label="Verification" value={label(item.decision?.verification)} />
                  <Figure label="Analysis entry price" value={item.decision?.entry ?? "—"} />
                  <Figure label="Checked" value={item.decision?.checked_at_utc ? `${wib(item.decision.checked_at_utc)} WIB` : "—"} />
                </dl>
              </div>
            );
          })}
        </div>
        <p className="mt-3 text-xs text-secondary-foreground">
          Market data: {label(dashboard.market_data.provenance ?? dashboard.market_data.state)}
          {dashboard.market_data.state !== "AVAILABLE" && dashboard.market_data.detail ? ` — ${dashboard.market_data.detail}` : ""}
          {" · "}Host {dashboard.agents.some((agent) => agent.state === "LIVE") ? "reporting" : "not reporting"}.
          Signals show the latest recorded decisions, not entry recommendations.
        </p>
      </Panel>

      <RiskToday execution={execution} />
      <OwnerPolicy execution={execution} />

      <Panel title="Open positions" icon={<Briefcase size={18} />} className="lg:col-span-2"
        aside={<Badge>{positions.length} positions</Badge>}>
        <dl className="mb-4 grid grid-cols-2 gap-4 sm:grid-cols-4">
          <Figure label="Open Victory AI positions" value={execution.positions.length} />
          {execution.connected_account && <Figure label="Broker positions" value={execution.connected_positions.length} />}
          {days.length === 0 && <>
            <Figure label="Entries today" value={String(execution.day.entries ?? 0)} />
            <Figure label="Results today" value={String(execution.day.realized ?? "0.00")} tone={signed(execution.day.realized)} />
          </>}
          {days.map(([mode, item]) => <Figure key={mode} label={`Today · ${label(mode)}`} value={item.realized} tone={signed(item.realized)}
            note={`${item.entries} entries, target ${item.targets} / stop ${item.stops}`} />)}
        </dl>
        {positions.length === 0 ? <p className="text-sm text-secondary-foreground">No open positions.</p>
          : <table className="gm-table">
            <caption className="sr-only">Open broker account positions</caption>
            <thead><tr>{["Ticket", "Direction", "Lot", "Entry price"].map((name) => <th key={name} scope="col">{name}</th>)}</tr></thead>
            <tbody>{positions.map((position) => <tr key={position.ticket}>
              <td data-label="Ticket">{position.ticket}</td><td data-label="Direction">{position.direction}</td>
              <td data-label="Lot">{position.lot}</td><td data-label="Entry price">{position.entry}</td>
            </tr>)}</tbody>
          </table>}
      </Panel>
    </div>
  );
}
