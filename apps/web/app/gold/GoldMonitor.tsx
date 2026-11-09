"use client";

import { useState } from "react";
import { PageHeader } from "../../components/ui/PageHeader";
import { formatUtcTimestamp } from "../../lib/format/datetime";

type View = {
  simulated?: boolean;
  running: boolean;
  consent: boolean;
  device_bound: boolean;
  verification: "VERIFIED" | "MISMATCH" | "STALE" | "UNAVAILABLE";
  reason: string;
  broker: null | { server: string; symbol: string; bid: string; ask: string;
    chart_price_basis?: "BID" | "LAST" | null;
    bridge_read_at_utc?: string; file_modified_utc?: string; terminal_capture_utc?: string | null;
    host_observed_before_utc?: string | null; host_observed_after_utc?: string | null;
    closed_open_server: string; closed_open_utc?: string;
    running_open_server?: string; session_gap?: boolean;
    capture_after_utc?: string | null };
  reference: null | { provider: string; symbol: string; open_utc: string; close: string; price_basis?: "MID" };
  decision: null | { direction: string; generated_at: string; latest_observation: string; entry: string | null };
  differences?: Record<string, string>;
  signed_differences?: Record<string, string>;
  alert: string;
  quote_eligibility?: "ELIGIBLE" | "UNAPPROVED" | "UNVERIFIED" | "MISMATCH" | "STALE";
  delivery: string;
  handoff_withdrawal_failed?: string | null;
  checked_at_utc?: string;
  cycles?: Cycle[];
  monitor?: {
    last_processed_bar_utc: string | null;
    latest: Cycle | null;
    cycles_recorded: number;
    gaps: number;
    interrupted: number;
    last_cycle_utc: string | null;
    manual_session: string;
    scheduler: string;
    provenance: string;
    notification: string;
  };
};

type Cycle = {
  bar_open_utc: string;
  recorded_utc: string;
  verification: string;
  reason: string;
  direction: string;
  alert: string;
  session: string;
};

const tone: Record<View["verification"], string> = {
  VERIFIED: "border-emerald-500 bg-emerald-500/10 text-emerald-200",
  MISMATCH: "border-red-500 bg-red-500/10 text-red-200",
  STALE: "border-amber-500 bg-amber-500/10 text-amber-200",
  UNAVAILABLE: "border-border bg-muted text-foreground",
};
const buttonFocus = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

// Display only. The engine, its API and the audit rows keep their own word
// for an open manual session; the owner reads the one the banner uses, so a
// stopped session is never described twice in two vocabularies.
const sessionLabel = (session: string) => (session === "LIVE" ? "ACTIVE" : session);

// Each message names what the owner can do about it. None of them implies the
// monitor verified anything.
function failure(status: number): string {
  if (status === 401) return "Local owner key rejected";
  if (status === 403) return "Open this page from loopback (localhost or 127.0.0.1) in a local browser";
  if (status === 404) return "The local Gold monitor is switched off in this environment";
  if (status === 409) return "Run Check Now with fresh verified broker evidence before Start";
  if (status === 502) return "The local engine answered with data this page will not trust";
  if (status === 503) return "No local engine on loopback: start the owner-local backend and retry";
  return "Local monitor unavailable";
}

export function GoldMonitor() {
  const [token, setToken] = useState("");
  const [view, setView] = useState<View | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  // Once the key is accepted the controls stay, so one failed call does not
  // strand the owner back at the key form. The view itself is still dropped:
  // a stale verification must never sit on screen beside a failure.
  const [opened, setOpened] = useState(false);

  async function run(action: "status" | "check" | "start" | "stop" | "consent", enabled?: boolean) {
    setBusy(true);
    setError("");
    try {
      const response = await fetch(`/api/local-gold/${action}`, {
        method: action === "status" ? "GET" : "POST",
        headers: { "x-local-owner-token": token,
          ...(action !== "status" ? { "Content-Type": "application/json" } : {}) },
        ...(action === "consent" ? { body: JSON.stringify({ enabled }) } : {}),
        cache: "no-store",
      });
      if (!response.ok) throw new Error(failure(response.status));
      const result = await response.json() as View;
      setView(result);
      setOpened(true);
    } catch (cause) {
      setView(null);
      setError(cause instanceof Error ? cause.message : "Local monitor unavailable");
    } finally {
      setBusy(false);
    }
  }

  return <div className="vs-stack">
    <PageHeader title="Gold Monitor" lead="Owner-local XAU/USD M15 manual verification against Monex-Demo XAUUSD.m." />
    <div className="rounded-lg border border-amber-500/50 bg-amber-500/10 p-4 text-sm" role="note">
      Offline implementation. Broker UTC/DST, comparison bounds, source rights and handset pairing require separate approval and a controlled live test. Notification delivery is disabled. No trading orders are sent.
    </div>
    <form className="rounded-lg border border-border bg-card p-4" onSubmit={(event) => { event.preventDefault(); void run("status"); }}>
      <label htmlFor="owner-key" className="block text-sm font-medium">Local owner key</label>
      <div className="mt-2 flex flex-wrap gap-2">
        <input id="owner-key" type="password" autoComplete="off" value={token} onChange={(event) => { setToken(event.target.value); setView(null); setOpened(false); }}
          className="min-h-11 min-w-0 flex-1 rounded-md border border-border bg-background px-3 text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring" />
        <button type="submit" disabled={busy || token.length < 32} className={`min-h-11 rounded-md bg-primary px-4 text-primary-foreground disabled:opacity-50 ${buttonFocus}`}>Open local monitor</button>
      </div>
      <p className="mt-2 text-xs text-muted-foreground">Held only in this page while open. Use a loopback browser and backend.</p>
    </form>
    {error && <p role="alert" className="rounded-md border border-red-500 p-3 text-red-200">{error}</p>}
    {busy && <p role="status" className="text-sm">Checking local monitor…</p>}
    {opened && <div className="flex flex-wrap gap-2">
      <button type="button" disabled={busy} onClick={() => void run("status")} className={`min-h-11 rounded-md border border-border px-4 disabled:opacity-50 ${buttonFocus}`}>Refresh status</button>
      <button type="button" disabled={busy} onClick={() => void run("check")} className={`min-h-11 rounded-md bg-primary px-4 text-primary-foreground disabled:opacity-50 ${buttonFocus}`}>Check Now</button>
      <button type="button" disabled={busy || !view || view.running || view.verification !== "VERIFIED"} onClick={() => void run("start")} className={`min-h-11 rounded-md border border-border px-4 disabled:opacity-50 ${buttonFocus}`}>Start manual monitoring</button>
      <button type="button" disabled={busy || !view || !view.running} onClick={() => void run("stop")} className={`min-h-11 rounded-md border border-border px-4 disabled:opacity-50 ${buttonFocus}`}>Stop</button>
    </div>}
    {view && <>
      <div className="rounded-lg border border-border bg-card p-4" role="status" aria-live="polite">
        <p className="font-semibold">Manual session: {view.running ? "ACTIVE" : "STOPPED"}</p>
        <p className="mt-1 text-sm text-muted-foreground">{view.running ? "The owner's manual session is open, so an eligible alert may be reserved. Nothing observes or polls on its own: no automatic scheduler runs here." : "The manual session is stopped, so no alert can be reserved. The verification below is the last check, not an active session."}</p>
      </div>
      <div className={`rounded-lg border-l-4 p-4 ${tone[view.verification]}`} role="status" aria-live="polite">
        <p className="text-sm font-medium">Last completed-bar verification</p>
        <p className="text-lg font-semibold">{view.simulated ? `SIMULATED ${view.verification}` : view.verification}</p><p>{view.reason}</p>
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
            <dt>Closed M15 (server)</dt><dd className="break-words">{view.broker.closed_open_server.replace("T", " ")} broker time</dd>
            <dt>Running M15 (server)</dt><dd className="break-words">{view.broker.running_open_server ? `${view.broker.running_open_server.replace("T", " ")} broker time${view.broker.session_gap ? " — candles skipped by a broker session gap; the closed candle above is not the current interval" : ""}` : "Unknown"}</dd>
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
            <dt>Closed M15 UTC</dt><dd className="break-words">{formatUtcTimestamp(view.reference.open_utc, true)}</dd>
            <dt>Close</dt><dd className="break-words">{view.reference.close}</dd>
            <dt>Absolute OHLC differences</dt><dd className="break-words">{view.differences ? Object.entries(view.differences).map(([key, value]) => `${key}: ${value}`).join(", ") : "Unassessed"}</dd>
            <dt>Signed OHLC (broker − MID)</dt><dd className="break-words">{view.signed_differences ? Object.entries(view.signed_differences).map(([key, value]) => `${key}: ${value}`).join(", ") : "Unassessed"}</dd>
          </dl> : <p className="mt-2 text-sm">Run Check Now after broker evidence arrives.</p>}
          <p className="mt-2 text-xs text-muted-foreground">Broker BID/LAST and reference MID are distinct feeds. No price or half-spread correction is applied.</p>
        </section>
      </div>
      <section className="rounded-lg border border-border bg-card p-4" aria-labelledby="decision-heading">
        <h2 id="decision-heading" className="font-semibold">Final VSignal decision</h2>
        <p className="mt-2 text-sm">{view.decision ? `${view.decision.direction} · ${formatUtcTimestamp(view.decision.latest_observation, true)} · entry ${view.decision.entry ?? "—"}` : "Unavailable"}</p>
        <p className="mt-2 text-sm">Alert: {view.alert}. Delivery: {view.delivery}. Device: {view.device_bound ? "bound" : "not verified"}.</p>
        <p className="mt-2 text-sm">Broker Bid/Ask and spread for alerts: {view.quote_eligibility ?? "UNVERIFIED"}. Bar verification alone does not authorize an alert.</p>
        {view.handoff_withdrawal_failed ? <p role="alert" className="mt-2 rounded-md border border-destructive px-3 py-2 text-sm break-words">Cancelled, but the exported alert file could not be removed: {view.handoff_withdrawal_failed}. Delete it yourself before running the sender.</p> : null}
        <label className="mt-4 flex items-start gap-3 text-sm">
          <input type="checkbox" checked={view.consent} disabled={busy} onChange={(event) => void run("consent", event.target.checked)} className="mt-0.5 size-6 shrink-0" />
          Enable eligible BUY/SELL notifications after a verified device binding and controlled live authorization.
        </label>
        <p className="mt-2 text-xs text-muted-foreground">NO_TRADE stays silent. Verification never changes the canonical direction. Send status is not handset receipt.</p>
      </section>
      {view.monitor && <section className="rounded-lg border border-border bg-card p-4" aria-labelledby="monitor-heading">
        <h2 id="monitor-heading" className="font-semibold">Per-candle cycle audit</h2>
        <p className="mt-1 text-xs text-muted-foreground">Cycles the owner-local engine recorded when it was asked for one. {view.monitor.scheduler === "NONE" ? "No scheduler runs cycles, so this list is not a heartbeat and silence here is not an outage." : "Scheduler state unverified."} Capture provenance is {view.monitor.provenance}{view.simulated ? ", and this environment is a local simulation" : ""}: the engine cannot attest whether any capture was real or synthetic.</p>
        <dl className="mt-3 grid grid-cols-2 gap-2 text-sm sm:grid-cols-3">
          <div><dt className="text-muted-foreground">Manual session</dt><dd className="font-semibold">{sessionLabel(view.monitor.manual_session)}</dd></div>
          <div><dt className="text-muted-foreground">Last cycle</dt><dd className="break-words">{view.monitor.last_cycle_utc ? formatUtcTimestamp(view.monitor.last_cycle_utc, true) : "Never"}</dd></div>
          <div><dt className="text-muted-foreground">Latest candle</dt><dd className="break-words">{view.monitor.latest ? formatUtcTimestamp(view.monitor.latest.bar_open_utc, true) : "None processed"}</dd></div>
          <div><dt className="text-muted-foreground">Watermark</dt><dd className="break-words">{view.monitor.last_processed_bar_utc && view.monitor.last_processed_bar_utc !== "UNREADABLE" ? formatUtcTimestamp(view.monitor.last_processed_bar_utc, true) : view.monitor.last_processed_bar_utc ?? "None"}</dd></div>
          <div><dt className="text-muted-foreground">Cycles</dt><dd>{view.monitor.cycles_recorded}</dd></div>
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
