"use client";

import { formatUtcTimestamp } from "../../../lib/format/datetime";
import { TIMEFRAMES, type Timeframe, type View } from "../types";
import { control, focusRing } from "../ui";

const tone: Record<View["verification"], string> = {
  VERIFIED: "border-emerald-500 bg-emerald-500/10 text-emerald-200",
  // Valid, but corroborated by nothing: its own colour, not the green one.
  BROKER_VERIFIED: "border-sky-500 bg-sky-500/10 text-sky-200",
  MISMATCH: "border-red-500 bg-red-500/10 text-red-200",
  STALE: "border-amber-500 bg-amber-500/10 text-amber-200",
  UNAVAILABLE: "border-border bg-muted text-foreground",
};

// Display only. The engine, its API and the audit rows keep their own word
// for an open manual session; the owner reads the one the banner uses, so a
// stopped session is never described twice in two vocabularies.
export const sessionLabel = (session: string) => (session === "LIVE" ? "ACTIVE" : session);

// Monitoring is the scheduler's state, never the manual session's: an open
// session only means an eligible alert could be reserved. `NONE` is not a
// health word — it says no scheduler is configured here at all.
export const schedulerLabel = (state: string | undefined) =>
  !state || state === "NONE" ? "NO SCHEDULER" : state;

const schedulerTone: Record<string, string> = {
  RUNNING: "border-emerald-500 bg-emerald-500/10 text-emerald-200",
  DEGRADED: "border-amber-500 bg-amber-500/10 text-amber-200",
  BLOCKED: "border-red-500 bg-red-500/10 text-red-200",
  STOPPED: "border-border bg-muted text-foreground",
};

const candle = (value: string | null | undefined) =>
  !value ? "None processed" : value === "UNREADABLE" ? "UNREADABLE" : formatUtcTimestamp(value, true);

/** One timeframe at a glance. Each is its own journal, session and approval. */
function Summary({ frame, view, failure, selected, select }: {
  frame: Timeframe; view: View | null; failure: string; selected: boolean;
  select: (frame: Timeframe) => void;
}) {
  const verification = view ? (view.simulated ? `SIMULATED ${view.verification}` : view.verification) : null;
  return <button type="button" role="radio" aria-checked={selected} onClick={() => select(frame)}
    className={`min-w-0 flex-1 rounded-lg border p-3 text-left text-sm ${focusRing} ${selected
      ? "border-primary bg-primary/10" : "border-border bg-card hover:border-foreground/40"}`}>
    <span className="flex flex-wrap items-baseline justify-between gap-2">
      <span className="text-base font-semibold">XAU/USD {frame}</span>
      <span className="text-xs font-semibold uppercase tracking-wider">
        {view ? schedulerLabel(view.monitor?.scheduler) : "NO STATUS"}
      </span>
    </span>
    {view ? <span className="mt-2 block space-y-1 break-words">
      <span className="block font-medium">{`Verification: ${verification}`}</span>
      <span className="block">{`Monitoring: ${schedulerLabel(view.monitor?.scheduler)} · Manual session: ${view.running ? "ACTIVE" : "STOPPED"}`}</span>
      <span className="block">{`Last completed candle: ${candle(view.monitor?.last_processed_bar_utc)}`}</span>
      <span className="block">{`Missed candles: ${view.monitor?.missed ?? 0} · ${view.monitor?.latest
        ? `Last cycle alert: ${view.monitor.latest.alert}` : `Alert: ${view.alert}`}`}</span>
    </span> : <span className="mt-2 block break-words text-red-200">{failure || "Not loaded"}</span>}
  </button>;
}

export function MonitoringTab({ views, failures, timeframe, select, busy, run }: {
  views: Record<Timeframe, View | null>;
  failures: Record<Timeframe, string>;
  timeframe: Timeframe;
  select: (frame: Timeframe) => void;
  busy: boolean;
  run: (action: "status" | "check" | "start" | "stop" | "consent", enabled?: boolean) => void;
}) {
  const view = views[timeframe];
  const failure = failures[timeframe];
  const detail = view?.monitor?.scheduler_detail;
  const scheduler = view?.monitor?.scheduler ?? "NONE";
  return <div className="vs-stack">
    <div role="radiogroup" aria-label="Monitored timeframe" className="flex flex-col gap-2 sm:flex-row">
      {TIMEFRAMES.map((frame) => <Summary key={frame} frame={frame} view={views[frame]}
        failure={failures[frame]} selected={frame === timeframe} select={select} />)}
    </div>
    <p className="text-xs text-muted-foreground">M15 and H1 are monitored independently: each has its own journal, session, approval, cooldown and alert ledger, and neither filters the other. The controls below act on {timeframe} only.</p>
    <div className="flex flex-wrap gap-2">
      <button type="button" disabled={busy} onClick={() => run("status")}
        className={`${control} border border-border`}>Refresh status</button>
      <button type="button" disabled={busy} onClick={() => run("check")}
        className={`${control} bg-primary text-primary-foreground`}>Check Now {timeframe}</button>
      <button type="button"
        disabled={busy || !view || view.running
          || !["VERIFIED", "BROKER_VERIFIED"].includes(view.verification)}
        onClick={() => run("start")}
        className={`${control} border border-border`}>Start {timeframe} monitoring</button>
      <button type="button" disabled={busy || !view || !view.running} onClick={() => run("stop")}
        className={`${control} border border-border`}>Stop {timeframe}</button>
    </div>
    {!view && failure && <p className="rounded-md border border-red-500 p-3 text-sm text-red-200">{timeframe} unavailable: {failure}</p>}
    {view && <>
      <div className="rounded-lg border border-border bg-card p-4" role="status" aria-live="polite">
        <p className="font-semibold">{timeframe} manual session: {view.running ? "ACTIVE" : "STOPPED"}</p>
        <p className="mt-1 text-sm text-muted-foreground">{view.running
          ? `The owner's manual session is open, so an eligible alert may be reserved. ${scheduler === "NONE" ? "Nothing observes or polls on its own: no automatic scheduler runs here." : "An open session is not monitoring: whether anything runs a cycle is the scheduler's state below."}`
          : "The manual session is stopped, so no alert can be reserved. The verification below is the last check, not an active session."}</p>
      </div>
      <div className={`rounded-lg border-l-4 p-4 ${schedulerTone[scheduler] ?? "border-border bg-muted text-foreground"}`}
        role="status" aria-live="polite">
        <p className="text-sm font-medium">{timeframe} monitoring scheduler</p>
        <p className="text-lg font-semibold">{schedulerLabel(scheduler)}</p>
        <p className="text-sm">{scheduler === "NONE"
          ? "No local scheduler is configured for this timeframe, so no cycle runs unless this engine is asked for one. Nothing here is a heartbeat."
          : scheduler === "STOPPED"
            ? `The scheduler is not running${detail?.reason ? ` (${detail.reason})` : ""}. No completed candle is being cycled, and a candle that passes while it is stopped is not back-filled.`
            : scheduler === "BLOCKED"
              ? `The scheduler is running but refuses to cycle: ${detail?.reason || "a prerequisite is absent or expired"}. It fails closed — nothing is assumed, inferred or replayed.`
              : scheduler === "DEGRADED"
                ? `Cycles are running with a fault: ${detail?.reason || "the last cycle did not verify"}. Verification below is still per candle; a degraded scheduler verifies nothing by itself.`
                : "The scheduler is running and cycling this timeframe's completed candles. A recorded cycle is an audit row, not a delivered alert."}</p>
        {detail && scheduler !== "NONE" && <dl className="mt-3 grid grid-cols-2 gap-2 text-sm sm:grid-cols-3">
          <div><dt className="text-muted-foreground">Scheduler candle</dt><dd className="break-words">{detail.last_bar_utc ? formatUtcTimestamp(detail.last_bar_utc, true) : "None"}</dd></div>
          <div><dt className="text-muted-foreground">Scheduler cycle</dt><dd className="break-words">{detail.last_cycle_utc ? formatUtcTimestamp(detail.last_cycle_utc, true) : "Never"}</dd></div>
          <div><dt className="text-muted-foreground">Last outcome</dt><dd className="break-words">{detail.last_outcome ?? "None"}</dd></div>
          <div><dt className="text-muted-foreground">Missed candles (scheduler)</dt><dd>{detail.missed_bars}</dd></div>
          <div><dt className="text-muted-foreground">Cycles attempted</dt><dd>{detail.cycles_attempted}</dd></div>
          <div><dt className="text-muted-foreground">Heartbeat</dt><dd className="break-words">{detail.heartbeat_utc ? formatUtcTimestamp(detail.heartbeat_utc, true) : "None"}</dd></div>
        </dl>}
      </div>
      <div className={`rounded-lg border-l-4 p-4 ${tone[view.verification]}`} role="status" aria-live="polite">
        <p className="text-sm font-medium">Last completed {timeframe} candle verification</p>
        <p className="text-lg font-semibold">{view.simulated ? `SIMULATED ${view.verification}` : view.verification}</p><p>{view.reason}</p>
        <p className="mt-1 text-sm">Broker evidence: {view.broker_evidence_status ?? "UNVERIFIED"} · Reference: {view.reference_status ?? "UNVERIFIED"} · Demo eligibility: {view.trade_eligible === true ? "ELIGIBLE" : "BLOCKED"}</p>
        {view.simulated && <p className="mt-1 text-sm font-semibold">Synthetic prices and UTC mapping. This is not Monex or Twelve Data verification.</p>}
        {view.checked_at_utc && <p className="mt-1 text-xs">Checked: {formatUtcTimestamp(view.checked_at_utc, true)}</p>}
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <section className="rounded-lg border border-border bg-card p-4" aria-labelledby="broker-heading">
          <h2 id="broker-heading" className="font-semibold">Broker evidence</h2>
          {view.broker ? <dl className="mt-3 grid grid-cols-2 gap-2 text-sm">
            <dt>Source</dt><dd className="break-words">{view.broker.server} / {view.broker.symbol}</dd>
            <dt>Candle price basis</dt><dd>{view.broker.chart_price_basis ?? "UNKNOWN / UNVERIFIED"}</dd>
            <dt>Bid / Ask</dt><dd className="break-words">{view.broker.bid} / {view.broker.ask}</dd>
            <dt>Closed {timeframe} (server)</dt><dd className="break-words">{view.broker.closed_open_server.replace("T", " ")} broker time</dd>
            <dt>Running {timeframe} (server)</dt><dd className="break-words">{view.broker.running_open_server ? `${view.broker.running_open_server.replace("T", " ")} broker time${view.broker.session_gap ? " — candles skipped by a broker session gap; the closed candle above is not the current interval" : ""}` : "Unknown"}</dd>
            <dt>Mapped UTC</dt><dd className="break-words">{view.broker.closed_open_utc ? formatUtcTimestamp(view.broker.closed_open_utc, true) : "Unverified"}</dd>
            <dt>Capture binding</dt><dd className="break-words">{view.broker.capture_after_utc
              ? <>Ran after {formatUtcTimestamp(view.broker.capture_after_utc, true)}
                <span className="mt-1 block text-xs text-muted-foreground">Single-use challenge this backend issued. Proves script execution order only: not tick freshness, not the broker&apos;s UTC offset.</span></>
              : view.broker.terminal_capture_utc
                ? <>NOT CHALLENGE-BOUND
                  <span className="mt-1 block text-xs text-muted-foreground">No challenge was echoed. Freshness rests on the terminal&apos;s own capture claim below, which is not proof of execution order.</span></>
                : <>UNBOUND
                  <span className="mt-1 block text-xs text-muted-foreground">Neither a server-issued challenge nor a terminal capture claim, so this capture can never verify.</span></>}</dd>
            <dt>Terminal capture UTC</dt><dd className="break-words">{view.broker.terminal_capture_utc ? formatUtcTimestamp(view.broker.terminal_capture_utc, true) : "UNVERIFIED"}</dd>
            <dt>macOS file observation</dt><dd className="break-words">{view.broker.host_observed_before_utc && view.broker.host_observed_after_utc ? `${formatUtcTimestamp(view.broker.host_observed_before_utc, true)} → ${formatUtcTimestamp(view.broker.host_observed_after_utc, true)} (file arrival, not tick capture)` : "Not witnessed"}</dd>
            <dt>File modified UTC</dt><dd className="break-words">{formatUtcTimestamp(view.broker.file_modified_utc, true)}</dd>
            <dt>Bridge read UTC</dt><dd className="break-words">{formatUtcTimestamp(view.broker.bridge_read_at_utc, true)}</dd>
          </dl> : <p className="mt-2 text-sm">No broker snapshot received.</p>}
        </section>
        <section className="rounded-lg border border-border bg-card p-4" aria-labelledby="reference-heading">
          <h2 id="reference-heading" className="font-semibold">Twelve Data reference</h2>
          {view.reference ? <dl className="mt-3 grid grid-cols-2 gap-2 text-sm">
            <dt>Source</dt><dd className="break-words">{view.reference.provider} / {view.reference.symbol}</dd>
            <dt>Reference price basis</dt><dd>{view.reference.price_basis ?? "UNKNOWN / UNVERIFIED"}</dd>
            <dt>Closed {timeframe} UTC</dt><dd className="break-words">{formatUtcTimestamp(view.reference.open_utc, true)}</dd>
            <dt>Close</dt><dd className="break-words">{view.reference.close}</dd>
            <dt>Absolute OHLC differences</dt><dd className="break-words">{view.differences ? Object.entries(view.differences).map(([key, value]) => `${key}: ${value}`).join(", ") : "Unassessed"}</dd>
            <dt>Signed OHLC difference (broker − reference)</dt><dd className="break-words">{view.signed_differences ? Object.entries(view.signed_differences).map(([key, value]) => `${key}: ${value}`).join(", ") : "Unassessed"}</dd>
          </dl> : <p className="mt-2 text-sm">Run Check Now after broker evidence arrives.</p>}
          <p className="mt-2 text-xs text-muted-foreground">Broker BID/LAST OHLC and Twelve Data reference prices come from different feeds. The reference BID/MID basis is unspecified; no spread adjustment is made.</p>
        </section>
      </div>
      <section className="rounded-lg border border-border bg-card p-4" aria-labelledby="decision-heading">
        <h2 id="decision-heading" className="font-semibold">Final Victory AI decision</h2>
        <p className="mt-2 text-sm">{view.decision ? `${view.decision.direction} · ${formatUtcTimestamp(view.decision.latest_observation, true)} · entry ${view.decision.entry ?? "—"}` : "Unavailable"}</p>
        <p className="mt-2 text-sm">Alert: {view.alert}. Delivery: {view.delivery}. Device: {view.device_bound ? "bound" : "not verified"}.</p>
        <p className="mt-2 text-sm">Broker Bid/Ask and spread for alerts: {view.quote_eligibility ?? "UNVERIFIED"}. Bar verification alone does not authorize an alert.</p>
        {view.verification === "BROKER_VERIFIED" && <p className="mt-2 text-sm">Broker-first: this decision came from the broker&apos;s own candles and was compared with no external provider. It can start and run monitoring; it never alerts and never becomes an order.</p>}
        {view.candle_history && <p className="mt-2 text-sm">Candle history: {view.candle_history.CAPTURE} captured live, {view.candle_history.BOOTSTRAP} bootstrapped from an owner-attested chart export. The decided candle itself is always a live capture.</p>}
        {view.handoff_withdrawal_failed ? <p role="alert" className="mt-2 rounded-md border border-destructive px-3 py-2 text-sm break-words">Cancelled, but the exported alert file could not be removed: {view.handoff_withdrawal_failed}. Delete it yourself before running the sender.</p> : null}
        <label className="mt-4 flex items-start gap-3 text-sm">
          <input type="checkbox" checked={view.consent} disabled={busy} onChange={(event) => run("consent", event.target.checked)} className={`mt-0.5 size-6 shrink-0 ${focusRing}`} />
          Enable eligible BUY/SELL notifications after a verified device binding and controlled live authorization.
        </label>
        <p className="mt-2 text-xs text-muted-foreground">NO_TRADE stays silent. Verification never changes the canonical direction. Send status is not handset receipt. Consent applies to {timeframe} alerts only. The H1 filter for M15 is prepared but disabled pending approval.</p>
      </section>
      {view.monitor && <section className="rounded-lg border border-border bg-card p-4" aria-labelledby="monitor-heading">
        <h2 id="monitor-heading" className="font-semibold">{timeframe} per-candle cycle audit</h2>
        <p className="mt-1 text-xs text-muted-foreground">Cycles the owner-local engine recorded when it was asked for one. {view.monitor.scheduler === "NONE" ? "No scheduler runs cycles, so this list is not a heartbeat and silence here is not an outage." : `The local scheduler is ${view.monitor.scheduler}, so a gap in this list is a gap in monitoring and not a quiet market. A candle it missed is counted above and never back-filled.`} Capture provenance is {view.monitor.provenance}{view.simulated ? ", and this environment is a local simulation" : ""}: the engine cannot attest whether any capture was real or synthetic.</p>
        <dl className="mt-3 grid grid-cols-2 gap-2 text-sm sm:grid-cols-3">
          <div><dt className="text-muted-foreground">Manual session</dt><dd className="font-semibold">{sessionLabel(view.monitor.manual_session)}</dd></div>
          <div><dt className="text-muted-foreground">Last cycle</dt><dd className="break-words">{view.monitor.last_cycle_utc ? formatUtcTimestamp(view.monitor.last_cycle_utc, true) : "Never"}</dd></div>
          <div><dt className="text-muted-foreground">Latest candle</dt><dd className="break-words">{view.monitor.latest ? formatUtcTimestamp(view.monitor.latest.bar_open_utc, true) : "None processed"}</dd></div>
          <div><dt className="text-muted-foreground">Watermark</dt><dd className="break-words">{view.monitor.last_processed_bar_utc && view.monitor.last_processed_bar_utc !== "UNREADABLE" ? formatUtcTimestamp(view.monitor.last_processed_bar_utc, true) : view.monitor.last_processed_bar_utc ?? "None"}</dd></div>
          <div><dt className="text-muted-foreground">Cycles</dt><dd>{view.monitor.cycles_recorded}</dd></div>
          <div><dt className="text-muted-foreground">Missed candles</dt><dd>{view.monitor.missed ?? 0}</dd></div>
          <div><dt className="text-muted-foreground">Unusable candles</dt><dd>{view.monitor.gaps}</dd></div>
          <div><dt className="text-muted-foreground">Interrupted</dt><dd>{view.monitor.interrupted}</dd></div>
        </dl>
        {view.monitor.manual_session === "STOPPED" && <p role="status" className="mt-3 rounded-md border border-amber-500/50 bg-amber-500/10 px-3 py-2 text-sm">The manual session is stopped. A cycle can still record its own verification result in this audit while it is stopped; what it cannot do is reserve an alert until the session is started again. Nothing notifies the owner about that either: local notification is {view.monitor.notification} and owner approval for it is pending.</p>}
        {view.cycles && view.cycles.length > 0 ? <ul className="mt-3 divide-y divide-border text-sm">
          {view.cycles.map((cycle) => <li key={`${cycle.bar_open_utc}-${cycle.recorded_utc}`} className="flex flex-col gap-1 py-2 sm:flex-row sm:items-baseline sm:gap-3">
            <span className="shrink-0 font-mono text-xs">{formatUtcTimestamp(cycle.bar_open_utc, true)}</span>
            <span className="shrink-0 font-semibold">{view.simulated ? `SIMULATED ${cycle.verification}` : cycle.verification}</span>
            <span className="min-w-0 break-words text-muted-foreground">{cycle.reason || "—"}</span>
            <span className="shrink-0 sm:ml-auto">{cycle.direction} · {cycle.alert} · {sessionLabel(cycle.session)}</span>
          </li>)}
        </ul> : <p className="mt-3 text-sm">No automatic cycle has been recorded.</p>}
        <p className="mt-2 text-xs text-muted-foreground">Reserved alerts stay {view.device_bound ? "undelivered" : "SUPPRESSED until a verified device binding"}. Delivery: {view.delivery}. This history is an audit of recorded cycles, not evidence of live or continuous operation.</p>
      </section>}
    </>}
  </div>;
}
