"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { PageHeader } from "../../components/ui/PageHeader";
import { ExecutionTab } from "./tabs/ExecutionTab";
import { HistoryTab } from "./tabs/HistoryTab";
import { MonitoringTab } from "./tabs/MonitoringTab";
import { OverviewTab } from "./tabs/OverviewTab";
import { SettingsTab } from "./tabs/SettingsTab";
import {
  TABS, TIMEFRAMES, type AutoResult, type ExecAction, type ExecView, type TabId, type Timeframe,
  type View,
} from "./types";
import { Badge, control } from "./ui";

// Each message names what the owner can do about it. None of them implies the
// monitor verified anything.
function failure(status: number, detail = ""): string {
  if (detail === "local journal unavailable") return "No local journal is configured for this timeframe, so it cannot be monitored";
  if (detail === "local journal shared between timeframes") return "M15 and H1 point at the same journal file; each timeframe needs its own";
  if (detail === "invalid timeframe") return "That timeframe is not monitored here";
  if (status === 401) return "Local owner key rejected";
  if (status === 403) return "Open this page from loopback (localhost or 127.0.0.1) in a local browser";
  if (status === 404) return "The local Gold monitor is switched off in this environment";
  if (status === 409) return "Run Check Now with fresh verified broker evidence before Start";
  if (status === 502) return "The local engine answered with data this page will not trust";
  if (status === 503) return "No local engine on loopback: start the owner-local backend and retry";
  return "Local monitor unavailable";
}

/** A refused call, with the HTTP status that refused it (0 when there was none). */
class LocalFailure extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

const reason = (cause: unknown) => cause instanceof Error ? cause.message : "Local monitor unavailable";

const focusPanel =
  "rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

const isTab = (value: string): value is TabId => TABS.some((tab) => tab.id === value);

type MonitorAction = "status" | "check" | "start" | "stop" | "consent";

// How often the open page re-reads each timeframe's status. One completed M15
// candle is 15 minutes, so 30 seconds is well inside a bar and still costs the
// engine nothing but a journal read.
const MONITOR_REFRESH_MS = 30_000;
const EMPTY: Record<Timeframe, View | null> = { M15: null, H1: null };
const NO_ERRORS: Record<Timeframe, string> = { M15: "", H1: "" };

export function GoldMonitor() {
  const [token, setToken] = useState("");
  // One view per timeframe: each is its own journal, so neither is ever shown
  // in place of, or merged with, the other.
  const [views, setViews] = useState<Record<Timeframe, View | null>>(EMPTY);
  const [failures, setFailures] = useState<Record<Timeframe, string>>(NO_ERRORS);
  const [timeframe, setTimeframe] = useState<Timeframe>("M15");
  const [exec, setExec] = useState<ExecView | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  // Once the key is accepted the controls stay, so one failed call does not
  // strand the owner back at the key form. The view itself is still dropped:
  // a stale verification must never sit on screen beside a failure.
  const [opened, setOpened] = useState(false);
  const [tab, setTab] = useState<TabId>("overview");

  const go = useCallback((next: TabId) => {
    setTab(next);
    if (typeof window !== "undefined") window.history.replaceState(null, "", `#${next}`);
  }, []);

  async function call(action: string, method: "GET" | "POST", body?: unknown,
    frame: Timeframe = "M15") {
    const query = frame === "M15" ? "" : `?timeframe=${frame}`;
    const response = await fetch(`/api/local-gold/${action}${query}`, {
      method,
      headers: { "x-local-owner-token": token,
        ...(body !== undefined ? { "Content-Type": "application/json" } : {}) },
      ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
      cache: "no-store",
    });
    if (!response.ok) {
      let detail = "";
      try {
        const reply = await response.json() as { error?: unknown };
        if (typeof reply.error === "string") detail = reply.error;
      } catch {
        // No body: the status alone says what failed.
      }
      throw new LocalFailure(failure(response.status, detail), response.status);
    }
    return response.json();
  }

  const setFor = (frame: Timeframe, next: View | null, problem: string) => {
    setViews((current) => ({ ...current, [frame]: next }));
    setFailures((current) => ({ ...current, [frame]: problem }));
  };

  async function load(action: MonitorAction, frame: Timeframe, enabled?: boolean) {
    const result = await call(
      action,
      action === "status" ? "GET" : "POST",
      action === "consent" ? { enabled } : undefined,
      frame,
    ) as View;
    // Exactly the timeframe asked for. A view naming another timeframe, or
    // none at all (an engine from before H1), could be M15's journal.
    if (result?.timeframe !== frame) throw new LocalFailure(failure(502), 502);
    setFor(frame, result, "");
  }

  /** One timeframe's status at open. Its failure is recorded as its own. */
  async function attempt(frame: Timeframe): Promise<{ status: number; message: string }> {
    try {
      await load("status", frame);
      return { status: 200, message: "" };
    } catch (cause) {
      setFor(frame, null, reason(cause));
      return { status: cause instanceof LocalFailure ? cause.status : 0, message: reason(cause) };
    }
  }

  async function open() {
    // Either timeframe may be the one that works: each is read on its own,
    // and the monitor opens if at least one of them answered.
    const outcomes: Partial<Record<Timeframe, { status: number; message: string }>> = {};
    outcomes.M15 = await attempt("M15");
    // The execution view reads the M15 journal.
    try {
      setExec(await call("exec", "GET") as ExecView);
    } catch {
      setExec(null);
    }
    for (const other of TIMEFRAMES.filter((frame) => frame !== "M15")) {
      outcomes[other] = await attempt(other);
    }
    const codes = TIMEFRAMES.map((frame) => outcomes[frame]?.status);
    const available = TIMEFRAMES.filter((frame) => outcomes[frame]?.status === 200);
    if (codes.includes(401) || available.length === 0) {
      // A rejected key is never access, whatever else answered: nothing is
      // kept on screen and the monitor stays closed.
      setViews(EMPTY);
      setExec(null);
      setFailures(NO_ERRORS);
      setError(codes.includes(401) ? failure(401)
        : TIMEFRAMES.map((frame) => `${frame}: ${outcomes[frame]?.message}`).join(" · "));
      return;
    }
    setTimeframe(available.includes(timeframe) ? timeframe : available[0]);
    // Deep link: #execution opens straight onto that tab. Read once, on the
    // click that opens the monitor, so no effect writes state.
    const hash = window.location.hash.replace("#", "");
    if (isTab(hash)) setTab(hash);
    setOpened(true);
  }

  async function run(action: MonitorAction, enabled?: boolean, frame: Timeframe = timeframe) {
    setBusy(true);
    setError("");
    try {
      if (!opened) {
        await open();
        return;
      }
      await load(action, frame, enabled);
      // The execution view reads the M15 journal, so it is refreshed with it.
      if (frame === "M15") {
        try {
          setExec(await call("exec", "GET") as ExecView);
        } catch {
          setExec(null);
        }
      }
    } catch (cause) {
      // A stale verification never sits on screen beside a failure.
      setFor(frame, null, reason(cause));
      setError(`${frame}: ${reason(cause)}`);
    } finally {
      setBusy(false);
    }
  }

  // `quiet` is the in-page automatic loop: it never toggles the busy state,
  // so the owner's own controls are not disabled every 30 seconds.
  async function runExec(action: ExecAction, body?: unknown, quiet = false) {
    if (!quiet) {
      setBusy(true);
      setError("");
      setNotice("");
    }
    try {
      const result = await call(action, action === "exec" ? "GET" : "POST", body) as ExecView
        & { outcome?: { status: string }; events?: string[]; auto_result?: AutoResult };
      setExec(result);
      if (result.outcome) setNotice(`Entry attempt: ${result.outcome.status}`);
      if (result.auto_result) {
        const frames = Object.entries(result.auto_result.timeframes)
          .filter(([, entry]) => entry && entry.state !== "NOT_ENABLED");
        const attempted = frames.some(([, entry]) => entry?.state === "ATTEMPTED");
        if (!quiet || attempted) {
          const parts = frames.map(([frame, entry]) => `${frame} ${entry?.outcome ?? entry?.state}`);
          setNotice(`Automatic pass: ${result.auto_result.state}${parts.length
            ? ` · ${parts.join(" · ")}` : ""}`);
        }
      }
      if (result.events?.length) setNotice(result.events.join(" · "));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Local execution unavailable");
    } finally {
      if (!quiet) setBusy(false);
    }
  }

  // The simulated automatic loop runs while the owner has it on and this page
  // is open. The engine claims each completed bar once, so an extra pass —
  // from a second tab, a restart or this timer — can never trade twice.
  const autoPass = useRef<() => void>(() => undefined);
  useEffect(() => {
    autoPass.current = () => void runExec("exec-auto", undefined, true);
  });

  // Monitoring updates itself while the monitor is open: one read-only status
  // read per timeframe, so a decision the engine already made from a new
  // capture appears without the owner pressing Check Now. This is not a second
  // scheduler and not a second monitor: it issues no challenge, forces no
  // comparison, records no cycle and reserves nothing. The engine's own
  // capture path does all of that, and this only reads the result. It is
  // deliberately independent of automatic execution, which stays off.
  const refresh = useRef<() => void>(() => undefined);
  useEffect(() => {
    refresh.current = async () => {
      // Never while the owner's own call is in flight: that call writes the
      // same views and must not race a background read.
      if (busy) return;
      const codes: number[] = [];
      for (const frame of TIMEFRAMES) codes.push((await attempt(frame)).status);
      if (codes.includes(401)) {
        // The key stopped being accepted — revoked, rotated or the engine
        // restarted. Nothing stays on screen and the monitor closes, exactly
        // as a rejected key at open does.
        setViews(EMPTY);
        setExec(null);
        setFailures(NO_ERRORS);
        setOpened(false);
        setError(failure(401));
      }
    };
  });
  useEffect(() => {
    if (!opened) return undefined;
    const timer = window.setInterval(() => refresh.current(), MONITOR_REFRESH_MS);
    return () => window.clearInterval(timer);
  }, [opened]);
  const autoOn = Boolean(exec?.auto?.enabled);
  useEffect(() => {
    if (!autoOn) return undefined;
    const timer = window.setInterval(() => autoPass.current(), 30_000);
    return () => window.clearInterval(timer);
  }, [autoOn]);

  const simulated = Boolean(views.M15?.simulated || views.H1?.simulated || exec?.simulated);

  return <div className="vs-stack">
    <PageHeader title="Gold Monitor"
      lead="Owner-local XAU/USD M15 and H1 monitoring, alerts and simulated execution."
      action={<div className="flex flex-wrap gap-2">
        {simulated && <Badge kind="warn">SIMULATED</Badge>}
        <Badge kind={exec?.connection.state === "CONNECTED" ? "good" : "flat"}>
          {exec?.connection.state === "CONNECTED"
            ? `${exec.account?.is_demo ? "DEMO" : "NOT DEMO"} · ${exec.account?.provenance}`
            : "MT5: Disconnected"}
        </Badge>
        <Badge kind="bad">Live execution locked</Badge>
      </div>} />
    <div className="rounded-lg border border-amber-500/50 bg-amber-500/10 p-4 text-sm" role="note">
      Offline implementation. Broker UTC/DST, comparison bounds, source rights and handset pairing require separate approval and a controlled live test. Notification delivery is disabled. No trading orders are sent.
    </div>
    <form className="rounded-lg border border-border bg-card p-4" onSubmit={(event) => { event.preventDefault(); void run("status"); }}>
      <label htmlFor="owner-key" className="block text-sm font-medium">Local owner key</label>
      <div className="mt-2 flex flex-wrap gap-2">
        <input id="owner-key" type="password" autoComplete="off" value={token} onChange={(event) => { setToken(event.target.value); setViews(EMPTY); setFailures(NO_ERRORS); setExec(null); setOpened(false); }}
          className="min-h-11 min-w-0 flex-1 rounded-md border border-border bg-background px-3 text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring" />
        <button type="submit" disabled={busy || token.length < 32} className={`${control} bg-primary text-primary-foreground`}>Open local monitor</button>
      </div>
      <p className="mt-2 text-xs text-muted-foreground">Held only in this page while open. Use a loopback browser and backend.</p>
    </form>
    {error && <p role="alert" className="rounded-md border border-red-500 p-3 text-red-200">{error}</p>}
    {notice && <p role="status" className="rounded-md border border-border p-3 text-sm">{notice}</p>}
    {busy && <p role="status" className="text-sm">Checking local monitor…</p>}
    {opened && <>
      <div role="tablist" aria-label="Gold Monitor sections"
        className="flex flex-wrap gap-1 rounded-lg border border-border bg-card p-1">
        {TABS.map((item) => <button key={item.id} type="button" role="tab" id={`tab-${item.id}`}
          aria-selected={tab === item.id} aria-controls={`panel-${item.id}`}
          tabIndex={tab === item.id ? 0 : -1}
          onKeyDown={(event) => {
            const index = TABS.findIndex((candidate) => candidate.id === tab);
            if (event.key === "ArrowRight") go(TABS[(index + 1) % TABS.length].id);
            if (event.key === "ArrowLeft") go(TABS[(index - 1 + TABS.length) % TABS.length].id);
          }}
          onClick={() => go(item.id)}
          className={`${control} ${tab === item.id
            ? "bg-primary font-semibold text-primary-foreground"
            : "text-secondary-foreground hover:text-foreground"}`}>{item.label}</button>)}
      </div>
      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`} tabIndex={0}
        className={focusPanel}>
        {tab === "overview" && <OverviewTab view={views.M15} exec={exec} go={go} />}
        {tab === "monitoring" && <MonitoringTab views={views} failures={failures}
          timeframe={timeframe} select={setTimeframe} busy={busy}
          run={(action, enabled) => void run(action, enabled)} />}
        {tab === "execution" && <ExecutionTab exec={exec} busy={busy} run={(action, body) => void runExec(action, body)} />}
        {tab === "history" && <HistoryTab exec={exec} />}
        {tab === "settings" && <SettingsTab view={views.M15} exec={exec} busy={busy} run={(action, body) => void runExec(action, body)} />}
      </div>
    </>}
  </div>;
}