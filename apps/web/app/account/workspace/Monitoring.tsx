"use client";

import { Activity, Play, RefreshCw, Square } from "lucide-react";
import { Badge } from "../../gold/ui";
import { TIMEFRAMES, type Dashboard, type Monitoring as MonitoringItem } from "../types";
import type { Act } from "./AutoTrading";
import { badge, label, text, wib } from "./labels";
import { Figure, gold, Note, Panel, secondary } from "./parts";

const approved = (item: MonitoringItem) => item.approval?.active === true;
/** Without a current approval nothing is observed, whatever the switch says. */
export const monitoringState = (item: MonitoringItem): string => approved(item) ? item.state : "BLOCKED";

const OPERATION: Record<string, [string, string]> = {
  OBSERVING: ["Observing", "Completed candles are analyzed automatically."],
  MARKET_CLOSED: ["Market closed", "The broker session is closed. No candle is due."],
  DATA_STALE: ["Market data stale", "The terminal is alive but quotes are not moving. Stale data produces no decision."],
  TERMINAL_DISCONNECTED: ["Terminal disconnected", "The terminal is not publishing data. Open it and check the EA."],
  HOST_UNAVAILABLE: ["Host unavailable", "Host is not reporting. During an active continuous session, Victory AI attempts recovery."],
  PAUSED: ["Monitoring paused", "Authorization is still valid; both timeframes are off."],
  AUTHORIZATION_EXPIRED: ["Authorization expired", "Start a new session in the Victory AI app. It does not renew automatically."],
  NOT_AUTHORIZED: ["Not authorized", "Start monitoring in the Victory AI app."],
  CANDLE_MISSED: ["Candle missed", "Missed candles are not analyzed retroactively. The next candle is processed normally."],
};
const RECOVERY: Record<string, string> = { NONE: "no disruption", RECOVERED: "recovered", RECOVERING: "recovering",
  BACKOFF: "waiting before retry", WAITING: "waiting for safe data" };

/** The same answer the desktop panel shows, from the same engine view. */
function Operation({ item }: { item: NonNullable<Dashboard["operation"]> }) {
  const [title, detail] = OPERATION[item.state] ?? [item.state, ""];
  const good = item.state === "OBSERVING" || item.state === "MARKET_CLOSED";
  const until = item.state === "NOT_AUTHORIZED" || item.state === "AUTHORIZATION_EXPIRED"
    || item.session.ended_reason ? null : item.session.deadline_utc;
  const session = item.session.kind === "DEMO_EXECUTION" ? "Demo execution" : "Read-only monitoring";
  return (
    <Panel title="Operational status" icon={<Activity size={18} />} aside={<Badge kind={good ? "ok" : "warn"}>{title}</Badge>}>
      <p className="text-sm text-secondary-foreground">{detail}</p>
      <dl className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-4">
        <Figure label="Session" value={until ? session : "No active session"} />
        <Figure label="Authorization until" value={until ? `${wib(until)} WIB` : "no session"}
          note={item.session.max_until_utc ? `extension limit ${wib(item.session.max_until_utc)} WIB` : undefined} />
        <Figure label="Market" value={item.market === "OPEN" ? "open" : item.market === "CLOSED" ? "closed" : "unknown"} />
        <Figure label="Recovery" value={RECOVERY[item.recovery.state] ?? item.recovery.state} note={item.recovery.reason} />
        <Figure label="Next observation" value={TIMEFRAMES.map((frame) =>
          `${frame} ${item.timeframes[frame].next_utc ? wib(item.timeframes[frame].next_utc!) : "—"}`).join(" · ")} />
      </dl>
    </Panel>
  );
}

export function Monitoring({ dashboard, busy, act }: { dashboard: Dashboard; busy: boolean; act: Act }) {
  const live = dashboard.agents.some((agent) => agent.state === "LIVE");
  return (
    <div className="grid min-w-0 gap-4">
      <p className="text-sm text-secondary-foreground">
        Monitoring observes candles and records analysis. It sends no orders; entries are controlled separately in Auto Trading.
        {" "}Host: <strong className="text-foreground">{live ? "reporting" : "not reporting"}</strong>.
      </p>
      {dashboard.operation && <Operation item={dashboard.operation} />}
      <div className="grid min-w-0 gap-4 xl:grid-cols-2">
        {TIMEFRAMES.map((frame) => {
          const item = dashboard.monitoring[frame];
          const ok = approved(item);
          const state = monitoringState(item);
          const decision = item.decision;
          const started = item.approval?.valid_from_utc;
          const current = (at: string | null | undefined) =>
            ok && !!started && !!at && Date.parse(at) >= Date.parse(started);
          const historicalDecision = !!decision?.checked_at_utc && !current(decision.checked_at_utc);
          return (
            <Panel key={frame} title={`Monitoring ${frame}`} icon={<Activity size={18} />}
              aside={<Badge kind={badge(state)}>{label(state)}</Badge>}>
              {!ok ? <Note tone="warn">
                <strong>Authorization for {frame} is required; monitoring is inactive.</strong>{" "}
                {dashboard.synthetic_deployment ? "Install a synthetic approval to test."
                  : "Start a monitoring session in the Victory AI app. This page cannot grant authorization."}
              </Note> : <p className="text-sm text-secondary-foreground">{text(item.detail)}</p>}
              {item.state === "DEGRADED" && <div className="mt-3"><Note tone="warn" role="status">
                {item.capture
                  ? "Broker candles have been received locally. Broker time mapping and the reference have not been verified; there are no decisions or automatic entries."
                  : live
                    ? "The host is reporting. This state comes from the last failed verification cycle; check its time and reason in history. A new verification is required before automatic entry."
                    : "No host has reported in the last five minutes. Monitoring is receiving no new observations; check the agent on Account & Host."}
              </Note></div>}
              <div role="group" aria-label={`Monitoring controls ${frame}`} className="mt-4 flex flex-wrap gap-2">
                <button type="button" className={gold} disabled={busy || item.enabled || !ok}
                  onClick={() => act("monitoring", { timeframe: frame, enabled: true },
                    `Automatic ${frame} monitoring is on. The agent on your host is observing.`)}>
                  <Play size={16} aria-hidden="true" />Start automatic monitoring</button>
                <button type="button" className={secondary} disabled={busy || !item.enabled} aria-label={`Stop monitoring ${frame}`}
                  onClick={() => act("monitoring", { timeframe: frame, enabled: false }, `Automatic ${frame} monitoring is off.`)}>
                  <Square size={16} aria-hidden="true" />Stop</button>
                {!dashboard.synthetic_deployment && <button type="button" className={secondary} disabled={busy || !ok}
                  onClick={() => act(`check-now?timeframe=${frame}`, {}, `${frame} checked again.`)}>
                  <RefreshCw size={16} aria-hidden="true" />Check now</button>}
                {dashboard.synthetic_deployment && !ok && <button type="button" className={secondary} disabled={busy}
                  onClick={() => act("approval-synthetic", { timeframe: frame }, `Labeled synthetic approval for ${frame} installed.`)}>
                  Install synthetic approval</button>}
              </div>
              <dl className="mt-5 grid grid-cols-2 gap-4 sm:grid-cols-3">
                <Figure label="Latest decision" value={label(decision?.direction)}
                  tone={decision?.direction === "BUY" ? "positive" : decision?.direction === "SELL" ? "negative" : undefined}
                  note={historicalDecision ? `Previous session · ${label(decision?.reason)}`
                    : decision?.reason ? label(decision.reason) : "No decision yet"} />
                <Figure label="Verification" value={label(decision?.verification)}
                  note={decision?.bar_open_utc ? `${historicalDecision ? "Previous session · " : ""}candle ${wib(decision.bar_open_utc)} WIB` : "No candle yet"} />
                <Figure label="Analysis entry price" value={decision?.entry ?? "—"}
                  note={decision?.quote_eligibility ? `quote eligibility: ${label(decision.quote_eligibility)}` : undefined} />
                <Figure label="Latest check" value={decision?.checked_at_utc ? `${wib(decision.checked_at_utc)} WIB` : "—"} />
                <Figure label={item.capture ? "Reference data" : "Market data"}
                  value={label(dashboard.market_data.provenance ?? dashboard.market_data.state)}
                  note={dashboard.market_data.detail ?? "Each decision records data provenance"} />
                <Figure label="Approval" value={ok ? "Active" : "None"}
                  note={item.approval?.approval_id ? `${item.approval.approval_id}${item.approval.valid_until_utc
                    ? ` · expires ${wib(item.approval.valid_until_utc)} WIB` : ""}` : "No approval for this timeframe"} />
              </dl>
              {item.capture && <dl aria-label={`Broker data ${frame}`} className="mt-4 grid grid-cols-2 gap-4 rounded-lg border border-border bg-background p-4 sm:grid-cols-3">
                <Figure label="Closed candle (broker time)" value={item.capture.closed_open_server} />
                <Figure label="Tick (broker time)" value={item.capture.tick_time_server} />
                <Figure label="Price basis" value={item.capture.chart_price_basis ?? "unknown"} />
                <Figure label="Spread" value={item.capture.spread} />
                <Figure label="Received by host" value={item.capture.host_observed_after_utc ? `${wib(item.capture.host_observed_after_utc)} WIB` : "unknown"} />
                <Figure label="Tick freshness against UTC" value="unverified" />
              </dl>}
              <h3 className="mb-2 mt-5 text-sm font-semibold">Cycle history</h3>
              {(item.cycles ?? []).length === 0
                ? <p className="text-sm text-secondary-foreground">No cycle has been recorded for this timeframe.</p>
                : <table className="gm-table">
                  <caption className="sr-only">Monitoring cycles {frame} recorded</caption>
                  <thead><tr>{["Candle (WIB)", "Verification", "Direction", "Reason"].map((name) => <th key={name} scope="col">{name}</th>)}</tr></thead>
                  <tbody>{item.cycles!.slice(0, 12).map((cycle) => <tr key={`${cycle.bar_open_utc}-${cycle.recorded_utc}`}>
                    <td data-label="Candle (WIB)">{wib(cycle.bar_open_utc)}</td>
                    <td data-label="Verification"><Badge kind={badge(cycle.verification)}>{label(cycle.verification)}</Badge>{!current(cycle.recorded_utc) && <span className="ml-2 text-xs text-secondary-foreground">Previous session</span>}</td>
                    <td data-label="Direction">{label(cycle.direction)}</td>
                    <td data-label="Reason" className="text-secondary-foreground">{label(cycle.reason)}</td>
                  </tr>)}</tbody>
                </table>}
            </Panel>
          );
        })}
      </div>
    </div>
  );
}
