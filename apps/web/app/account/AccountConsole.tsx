"use client";

import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "../../components/ui/PageHeader";
import { Badge, Card, Tile, control } from "../gold/ui";
import {
  ALERT_KINDS, TIMEFRAMES, type Dashboard, type ExecSettings, type Timeframe,
} from "./types";

// Every message names what the account holder can do about it, and none of
// them implies anything was verified.
function failure(status: number, detail: string): string {
  if (detail) return detail;
  if (status === 401) return "Sign in to continue";
  if (status === 403) return "This deployment refused the request";
  if (status === 404) return "The account platform is switched off in this environment";
  if (status === 409) return "That change conflicts with the account's current state";
  if (status === 422) return "Those settings were refused as inconsistent";
  if (status === 429) return "This account has reached a request budget; try again shortly";
  if (status === 503) return "The engine is unavailable: start it and retry";
  return "The request was refused";
}

class Refused extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

async function call<T>(action: string, body?: unknown): Promise<T> {
  const answer = await fetch(`/api/platform/${action}`, {
    method: body === undefined ? "GET" : "POST",
    cache: "no-store",
    ...(body === undefined
      ? {}
      : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
  });
  let payload: Record<string, unknown> = {};
  try {
    payload = (await answer.json()) as Record<string, unknown>;
  } catch {
    payload = {};
  }
  if (!answer.ok) {
    throw new Refused(
      failure(answer.status, typeof payload.error === "string" ? payload.error : ""),
      answer.status,
    );
  }
  return payload as T;
}

const BADGE_FOR: Record<string, "good" | "bad" | "warn" | "flat"> = {
  RUNNING: "good", LIVE: "good", VERIFIED: "good", OPEN: "good",
  DEGRADED: "warn", NOT_REPORTING: "warn", STALE: "warn", UNCERTAIN: "warn",
  BLOCKED: "bad", REVOKED: "bad", MISMATCH: "bad", UNAVAILABLE: "bad", REJECTED: "bad",
  STOPPED: "flat",
};
const badge = (value: string | null | undefined) => BADGE_FOR[value ?? ""] ?? "flat";

export function AccountConsole() {
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [signedIn, setSignedIn] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [timeframe, setTimeframe] = useState<Timeframe>("M15");
  const [enrollment, setEnrollment] = useState("");

  const run = useCallback(async (work: () => Promise<void>) => {
    setBusy(true);
    setError("");
    try {
      await work();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The request was refused");
      if (cause instanceof Refused && cause.status === 401) {
        setSignedIn(false);
        setDashboard(null);
      }
    } finally {
      setBusy(false);
    }
  }, []);

  const refresh = useCallback(async () => {
    const next = await call<Dashboard>("dashboard");
    setDashboard(next);
    setSignedIn(true);
  }, []);

  // One attempt on load: the session lives in an httpOnly cookie, so the page
  // cannot tell whether it is signed in without asking.
  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const next = await call<Dashboard>("dashboard");
        if (!cancelled) {
          setDashboard(next);
          setSignedIn(true);
        }
      } catch {
        if (!cancelled) setSignedIn(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  if (!signedIn) {
    return (
      <SignIn
        busy={busy}
        error={error}
        onDone={(message) => {
          setNotice(message);
          void run(refresh);
        }}
        onError={setError}
        setBusy={setBusy}
      />
    );
  }
  if (!dashboard) {
    return (
      <main className="mx-auto max-w-5xl p-4">
        <p className="text-sm text-muted-foreground">Loading this account…</p>
      </main>
    );
  }

  const act = (action: string, body?: unknown, message = "") =>
    run(async () => {
      const answer = await call<Dashboard | Record<string, unknown>>(action, body ?? {});
      if (answer && typeof answer === "object" && "monitoring" in answer) {
        setDashboard(answer as Dashboard);
      } else {
        await refresh();
      }
      setNotice(message);
    });

  const monitoring = dashboard.monitoring[timeframe];
  const execution = dashboard.execution;

  return (
    <main className="mx-auto flex max-w-5xl flex-col gap-4 p-4">
      <PageHeader
        title="My VSignal account"
        lead={`Signed in as ${dashboard.email}.`}
      />
      {dashboard.synthetic_deployment && (
        <p className="rounded-md border border-amber-500 bg-amber-500/10 p-3 text-sm">
          <strong>Synthetic deployment.</strong> The market data and the approval on this
          deployment are synthetic and labelled as such. Nothing here is an observation of a
          real market, and no real broker order can be sent.
        </p>
      )}
      {error && (
        <p role="alert" className="rounded-md border border-red-500 bg-red-500/10 p-3 text-sm">
          {error}
        </p>
      )}
      {notice && !error && (
        <p role="status" className="rounded-md border border-border bg-muted p-3 text-sm">
          {notice}
        </p>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm text-secondary-foreground">Timeframe</span>
        {TIMEFRAMES.map((frame) => (
          <button
            key={frame}
            type="button"
            onClick={() => setTimeframe(frame)}
            aria-pressed={timeframe === frame}
            className={`${control} border ${
              timeframe === frame ? "border-ring bg-muted" : "border-border"
            }`}
          >
            {frame}
          </button>
        ))}
        <button
          type="button"
          className={`${control} ml-auto border border-border`}
          disabled={busy}
          onClick={() => void run(refresh)}
        >
          Refresh
        </button>
        <button
          type="button"
          className={`${control} border border-border`}
          disabled={busy}
          onClick={() => void act("logout", {}, "Signed out.")}
        >
          Sign out
        </button>
      </div>

      <Card
        title={`${timeframe} monitoring`}
        aside={<Badge kind={badge(monitoring.state)}>{monitoring.state}</Badge>}
      >
        <p className="text-sm text-muted-foreground">{monitoring.detail}</p>
        <div className="mt-3 flex flex-wrap gap-2">
          <button
            type="button"
            className={`${control} border border-border`}
            disabled={busy || monitoring.enabled}
            onClick={() =>
              void act(
                "monitoring",
                { timeframe, enabled: true },
                `Automatic ${timeframe} monitoring is on. Your own agent is what observes.`,
              )
            }
          >
            Start automatic monitoring
          </button>
          <button
            type="button"
            className={`${control} border border-border`}
            disabled={busy || !monitoring.enabled}
            onClick={() =>
              void act(
                "monitoring",
                { timeframe, enabled: false },
                `Automatic ${timeframe} monitoring is off.`,
              )
            }
          >
            Stop
          </button>
          {dashboard.synthetic_deployment && !monitoring.approval?.active && (
            <button
              type="button"
              className={`${control} border border-border`}
              disabled={busy}
              onClick={() =>
                void act(
                  "approval-synthetic",
                  { timeframe },
                  `A labelled synthetic ${timeframe} approval is installed.`,
                )
              }
            >
              Install synthetic approval
            </button>
          )}
        </div>
        <dl className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Tile
            label="Approval"
            value={monitoring.approval?.active ? "Active" : "None"}
            note={monitoring.approval?.approval_id ?? "No approval for this timeframe"}
            tone={monitoring.approval?.active ? "positive" : "warning"}
          />
          <Tile
            label="Last decision"
            value={monitoring.decision?.direction ?? "—"}
            note={monitoring.decision?.reason ?? "No decision recorded"}
          />
          <Tile
            label="Verification"
            value={monitoring.decision?.verification ?? "—"}
            note={monitoring.decision?.bar_open_utc ?? "No candle recorded"}
          />
          <Tile
            label="Market data"
            value={dashboard.market_data.provenance ?? dashboard.market_data.state}
            note={dashboard.market_data.detail ?? "Every decision carries this provenance"}
            tone={dashboard.market_data.state === "AVAILABLE" ? undefined : "warning"}
          />
        </dl>
        {monitoring.cycles && monitoring.cycles.length > 0 && (
          <table className="mt-4 w-full text-left text-sm">
            <caption className="sr-only">Recorded monitoring cycles</caption>
            <thead className="text-xs uppercase tracking-wider text-secondary-foreground">
              <tr>
                <th scope="col" className="py-1">Candle</th>
                <th scope="col" className="py-1">Verification</th>
                <th scope="col" className="py-1">Direction</th>
                <th scope="col" className="py-1">Reason</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {monitoring.cycles.slice(0, 12).map((cycle) => (
                <tr key={`${cycle.bar_open_utc}-${cycle.recorded_utc}`}>
                  <td className="py-1 tabular-nums">{cycle.bar_open_utc}</td>
                  <td className="py-1">
                    <Badge kind={badge(cycle.verification)}>{cycle.verification}</Badge>
                  </td>
                  <td className="py-1">{cycle.direction}</td>
                  <td className="py-1 text-muted-foreground">{cycle.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {(monitoring.cycles ?? []).length === 0 && (
          <p className="mt-4 text-sm text-muted-foreground">
            No cycle has been recorded for this timeframe yet.
          </p>
        )}
      </Card>

      <Card
        title="This account's hosts"
        aside={<Badge kind={dashboard.agents.some((a) => a.state === "LIVE") ? "good" : "warn"}>
          {dashboard.agents.filter((a) => a.state === "LIVE").length} reporting
        </Badge>}
      >
        <p className="text-sm text-muted-foreground">
          Monitoring runs on your own host, not in this browser. Enroll it once; it then
          observes whether or not this page is open. Its authorization is bound to that host
          and you can revoke it here at any time.
        </p>
        <div className="mt-3 flex flex-wrap gap-2">
          <button
            type="button"
            className={`${control} border border-border`}
            disabled={busy}
            onClick={() =>
              void run(async () => {
                const issued = await call<{ enrollment_code: string }>("agents-enroll", {
                  label: "my host",
                });
                setEnrollment(issued.enrollment_code);
                setNotice("Single-use code issued. It expires in 15 minutes.");
                await refresh();
              })
            }
          >
            Enroll a host
          </button>
        </div>
        {enrollment && (
          <div className="mt-3 rounded-md border border-border bg-muted p-3 text-sm">
            <p className="font-semibold">Run this on your own host:</p>
            <pre className="mt-2 overflow-x-auto whitespace-pre-wrap break-all text-xs">
{`python -m mt5.vsignal_agent enroll --code ${enrollment}`}
            </pre>
            <p className="mt-2 text-xs text-muted-foreground">
              The code is single use. The agent token it returns never passes through this
              page: the agent prints it on your host, for your own environment.
            </p>
          </div>
        )}
        <ul className="mt-3 divide-y divide-border text-sm">
          {dashboard.agents.map((agent) => (
            <li key={agent.agent_id} className="flex flex-wrap items-center gap-3 py-2">
              <Badge kind={badge(agent.state)}>{agent.state}</Badge>
              <span className="font-medium">{agent.label}</span>
              <span className="text-xs text-muted-foreground">
                host {agent.device}… · last seen {agent.last_seen_utc ?? "never"}
                {agent.last_status ? ` · ${agent.last_status}` : ""}
              </span>
              {agent.state !== "REVOKED" && (
                <button
                  type="button"
                  className={`${control} ml-auto border border-border`}
                  disabled={busy}
                  onClick={() =>
                    void act(
                      "agents-revoke",
                      { agent_id: agent.agent_id },
                      "That host's authorization is revoked.",
                    )
                  }
                >
                  Revoke
                </button>
              )}
            </li>
          ))}
          {dashboard.agents.length === 0 && (
            <li className="py-2 text-muted-foreground">No host is enrolled on this account.</li>
          )}
        </ul>
      </Card>

      <Card
        title="Automatic entry"
        aside={<Badge kind={execution.kill_switch ? "bad" : badge(execution.settings.mode)}>
          {execution.kill_switch ? "KILL SWITCH" : execution.settings.mode}
        </Badge>}
      >
        <p className="rounded-md border border-border bg-muted p-3 text-sm">
          <strong>{execution.live_send.state}.</strong> {execution.live_send.detail}
        </p>
        <div className="mt-3 flex flex-wrap gap-2">
          <button
            type="button"
            className={`${control} border border-border`}
            disabled={busy || execution.connection.kind === "SIMULATED"}
            onClick={() =>
              void act("exec-connect", { kind: "SIMULATED" }, "The simulated account is connected.")
            }
          >
            Connect simulated account
          </button>
          <button
            type="button"
            className={`${control} border border-border`}
            disabled={busy || !execution.connection.kind}
            onClick={() => void act("exec-disconnect", {}, "Disconnected, and automation is off.")}
          >
            Disconnect
          </button>
          <button
            type="button"
            className={`${control} border ${
              execution.kill_switch ? "border-border" : "border-red-500 text-red-200"
            }`}
            disabled={busy}
            onClick={() =>
              void act(
                "exec-kill",
                { engaged: !execution.kill_switch },
                execution.kill_switch
                  ? "The kill switch is released. Execution stays disabled until you enable it."
                  : "The kill switch is engaged. No new entry will be sent; nothing was closed.",
              )
            }
          >
            {execution.kill_switch ? "Release kill switch" : "Engage kill switch"}
          </button>
        </div>
        <Settings
          settings={execution.settings}
          busy={busy || execution.kill_switch}
          onSave={(next) => void act("exec-settings", next, "Execution settings saved.")}
        />
        {execution.session_notice && (
          <p className="mt-3 text-xs text-muted-foreground">{execution.session_notice}</p>
        )}
        {execution.unavailable_detail && (
          <p className="mt-3 rounded-md border border-amber-500 bg-amber-500/10 p-3 text-sm">
            {execution.unavailable_detail}
          </p>
        )}
        <dl className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Tile label="Open positions" value={execution.positions.length} />
          <Tile label="Entries today" value={String(execution.day.entries ?? 0)} />
          <Tile label="Realized today" value={String(execution.day.realized ?? "0.00")} />
          <Tile
            label="Balance"
            value={execution.account?.balance ?? "—"}
            note={execution.account ? `${execution.account.mode ?? ""}` : "No account connected"}
          />
        </dl>
        {execution.orders.length > 0 && (
          <table className="mt-4 w-full text-left text-sm">
            <caption className="sr-only">This account&apos;s order intents</caption>
            <thead className="text-xs uppercase tracking-wider text-secondary-foreground">
              <tr>
                <th scope="col" className="py-1">When</th>
                <th scope="col" className="py-1">TF</th>
                <th scope="col" className="py-1">Side</th>
                <th scope="col" className="py-1">Lot</th>
                <th scope="col" className="py-1">SL / TP</th>
                <th scope="col" className="py-1">Status</th>
                <th scope="col" className="py-1">Net</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {execution.orders.slice(0, 15).map((order) => (
                <tr key={order.intent_id}>
                  <td className="py-1 tabular-nums">{order.created.slice(0, 19)}</td>
                  <td className="py-1">{order.timeframe}</td>
                  <td className="py-1">{order.direction}</td>
                  <td className="py-1 tabular-nums">{order.lot}</td>
                  <td className="py-1 tabular-nums">
                    {order.sl ?? "—"} / {order.tp ?? "—"}
                  </td>
                  <td className="py-1">
                    <Badge kind={badge(order.status)}>{order.status}</Badge>
                    <span className="ml-2 text-xs text-muted-foreground">{order.origin}</span>
                  </td>
                  <td className="py-1 tabular-nums">{order.net ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {execution.orders.length === 0 && (
          <p className="mt-4 text-sm text-muted-foreground">
            No order intent has been recorded on this account.
          </p>
        )}
      </Card>

      <Card title="Performance">
        <p className="text-sm text-muted-foreground">{dashboard.performance.boundary}</p>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          {TIMEFRAMES.map((frame) => {
            const row = dashboard.performance.by_timeframe[frame];
            return (
              <div key={frame} className="rounded-lg border border-border p-3">
                <h3 className="font-semibold">{frame}</h3>
                <dl className="mt-2 grid grid-cols-2 gap-2 text-sm">
                  <Figure label="Closed trades" value={row.closed_trades} />
                  <Figure label="Wins / losses" value={`${row.wins} / ${row.losses}`} />
                  <Figure label="Targets / stops" value={`${row.targets} / ${row.stops}`} />
                  <Figure label="Net" value={row.net} />
                  <Figure label="Win rate" value={row.win_rate ?? "—"} />
                  <Figure label="Blocked intents" value={row.blocked} />
                  <Figure label="Cycles recorded" value={row.coverage.cycles_recorded} />
                  <Figure label="Verified" value={row.coverage.verified} />
                </dl>
                <p className="mt-2 text-xs text-muted-foreground">{row.limitations}</p>
                <p className="mt-1 text-xs text-muted-foreground">
                  Coverage: {row.coverage.window}; {row.coverage.missed} missed candle(s).
                </p>
              </div>
            );
          })}
        </div>
      </Card>

      <Card title="Alerts">
        <p className="rounded-md border border-border bg-muted p-3 text-sm">
          <strong>{dashboard.alerts.delivery.state}.</strong> {dashboard.alerts.delivery.detail}
        </p>
        <fieldset className="mt-3">
          <legend className="text-sm font-semibold">What to record</legend>
          <div className="mt-2 grid gap-2 sm:grid-cols-2">
            {ALERT_KINDS.map((kind) => {
              const on = dashboard.alerts.opted_in.includes(kind);
              return (
                <label key={kind} className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={on}
                    disabled={busy}
                    onChange={() =>
                      void act(
                        "alerts-opt",
                        { kind, enabled: !on },
                        `${kind} alerts are ${on ? "off" : "on"}.`,
                      )
                    }
                  />
                  <span>{kind.replaceAll("_", " ").toLowerCase()}</span>
                </label>
              );
            })}
          </div>
        </fieldset>
        <ul className="mt-4 divide-y divide-border text-sm">
          {dashboard.alerts.recent.map((alert) => (
            <li key={alert.id} className="py-2">
              <div className="flex flex-wrap items-center gap-2">
                <Badge kind={alert.severity === "INFO" ? "flat" : "warn"}>{alert.severity}</Badge>
                <span className="font-medium">{alert.subject}</span>
                <span className="ml-auto text-xs text-muted-foreground">
                  {alert.delivery}
                  {alert.last_error ? ` · ${alert.last_error}` : ""}
                </span>
              </div>
              <p className="text-muted-foreground">{alert.detail}</p>
              <p className="text-xs text-muted-foreground">{alert.created_utc}</p>
            </li>
          ))}
          {dashboard.alerts.recent.length === 0 && (
            <li className="py-2 text-muted-foreground">
              Nothing recorded yet. Alerts are off until you turn one on.
            </li>
          )}
        </ul>
      </Card>
    </main>
  );
}

function Figure({ label, value }: { label: string; value: string | number }) {
  return (
    <div>
      <dt className="text-xs uppercase tracking-wider text-secondary-foreground">{label}</dt>
      <dd className="tabular-nums">{value}</dd>
    </div>
  );
}

function SignIn({ busy, error, onDone, onError, setBusy }: {
  busy: boolean;
  error: string;
  onDone: (message: string) => void;
  onError: (message: string) => void;
  setBusy: (value: boolean) => void;
}) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mode, setMode] = useState<"login" | "register">("login");

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    onError("");
    try {
      await call(mode, { email, password });
      setPassword("");
      onDone(mode === "register" ? "Account created and signed in." : "Signed in.");
    } catch (cause) {
      onError(cause instanceof Error ? cause.message : "Sign-in was refused");
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="mx-auto max-w-md p-4">
      <PageHeader
        title="VSignal"
        lead="Sign in to your own account, its hosts, its settings and its journal."
      />
      {error && (
        <p role="alert" className="mt-4 rounded-md border border-red-500 bg-red-500/10 p-3 text-sm">
          {error}
        </p>
      )}
      <form className="mt-4 flex flex-col gap-3" onSubmit={submit}>
        <label className="flex flex-col gap-1 text-sm">
          <span>Email</span>
          <input
            type="email"
            autoComplete="username"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            className={`${control} border border-border bg-background`}
          />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span>Password</span>
          <input
            type="password"
            autoComplete={mode === "register" ? "new-password" : "current-password"}
            required
            minLength={12}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            className={`${control} border border-border bg-background`}
          />
          {mode === "register" && (
            <span className="text-xs text-muted-foreground">At least 12 characters.</span>
          )}
        </label>
        <button
          type="submit"
          disabled={busy}
          className={`${control} border border-ring bg-muted font-semibold`}
        >
          {mode === "register" ? "Create account" : "Sign in"}
        </button>
        <button
          type="button"
          className={`${control} border border-border`}
          onClick={() => setMode(mode === "login" ? "register" : "login")}
        >
          {mode === "login" ? "I need an account" : "I already have an account"}
        </button>
      </form>
    </main>
  );
}

const NUMBERS: { key: keyof ExecSettings; label: string; step?: string }[] = [
  { key: "manual_lot", label: "Manual lot", step: "0.01" },
  { key: "tp_distance", label: "Take profit distance", step: "0.1" },
  { key: "sl_distance", label: "Stop loss distance", step: "0.1" },
  { key: "daily_profit_target_pct", label: "Daily profit target %", step: "0.1" },
  { key: "daily_loss_limit_pct", label: "Daily loss limit %", step: "0.1" },
  { key: "max_trades_per_day", label: "Max entries per day", step: "1" },
  { key: "max_concurrent", label: "Max concurrent positions", step: "1" },
  { key: "cooldown_minutes_after_tp", label: "Cooldown after target (minutes)", step: "1" },
  { key: "max_reentry_after_sl", label: "Re-entries after a stop", step: "1" },
  { key: "max_spread", label: "Max spread", step: "0.01" },
  { key: "max_exposure_lots", label: "Max exposure (lots)", step: "0.01" },
  { key: "equity_divisor", label: "Equity divisor (auto lot)", step: "1000" },
];

function Settings({ settings, busy, onSave }: {
  settings: ExecSettings;
  busy: boolean;
  onSave: (next: ExecSettings) => void;
}) {
  // The form is a draft of the saved settings. When the saved settings change
  // -- because a save succeeded, or the kill switch rewrote them -- the draft
  // is reset from them during render, which is React's own pattern for state
  // derived from props and needs no effect.
  const [saved, setSaved] = useState<ExecSettings>(settings);
  const [draft, setDraft] = useState<ExecSettings>(settings);
  if (saved !== settings) {
    setSaved(settings);
    setDraft(settings);
  }
  const set = <K extends keyof ExecSettings>(key: K, value: ExecSettings[K]) =>
    setDraft((current) => ({ ...current, [key]: value }));

  return (
    <form
      className="mt-4 flex flex-col gap-3"
      onSubmit={(event) => {
        event.preventDefault();
        onSave(draft);
      }}
    >
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <Choice label="Execution" value={draft.mode} options={["DISABLED", "SIMULATED"]}
          onChange={(value) => set("mode", value as ExecSettings["mode"])} />
        <Choice label="Sides allowed" value={draft.direction}
          options={["BOTH", "BUY_ONLY", "SELL_ONLY"]}
          onChange={(value) => set("direction", value as ExecSettings["direction"])} />
        <Choice label="Lot sizing" value={draft.lot_mode}
          options={["MANUAL", "AUTO_COMPOUND"]}
          onChange={(value) => set("lot_mode", value as ExecSettings["lot_mode"])} />
        <Choice label="Exits" value={draft.exit_mode} options={["MANUAL", "DYNAMIC"]}
          onChange={(value) => set("exit_mode", value as ExecSettings["exit_mode"])} />
        <Choice label="Trading session" value={draft.session_mode}
          options={["BROKER_HOURS", "CUSTOM"]}
          onChange={(value) => set("session_mode", value as ExecSettings["session_mode"])} />
        <label className="flex flex-col gap-1 text-sm">
          <span>Session window (Asia/Jakarta)</span>
          <span className="flex gap-2">
            <input type="time" value={draft.session_start}
              onChange={(event) => set("session_start", event.target.value)}
              className={`${control} w-full border border-border bg-background`} />
            <input type="time" value={draft.session_end}
              onChange={(event) => set("session_end", event.target.value)}
              className={`${control} w-full border border-border bg-background`} />
          </span>
        </label>
        {NUMBERS.map((field) => (
          <label key={field.key} className="flex flex-col gap-1 text-sm">
            <span>{field.label}</span>
            <input
              type="number"
              step={field.step}
              value={String(draft[field.key])}
              onChange={(event) =>
                set(
                  field.key,
                  (typeof settings[field.key] === "number"
                    ? Number(event.target.value)
                    : event.target.value) as ExecSettings[typeof field.key],
                )
              }
              className={`${control} border border-border bg-background`}
            />
          </label>
        ))}
      </div>
      <fieldset>
        <legend className="text-sm font-semibold">Automatic entry</legend>
        <label className="mt-2 flex items-center gap-2 text-sm">
          <input type="checkbox" checked={draft.auto_execute}
            onChange={(event) => set("auto_execute", event.target.checked)} />
          <span>Enter automatically when a decision and every risk gate allow it</span>
        </label>
        <div className="mt-2 flex flex-wrap gap-3">
          {TIMEFRAMES.map((frame) => (
            <label key={frame} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={draft.auto_timeframes.includes(frame)}
                onChange={(event) =>
                  set(
                    "auto_timeframes",
                    event.target.checked
                      ? [...draft.auto_timeframes, frame]
                      : draft.auto_timeframes.filter((item) => item !== frame),
                  )
                }
              />
              <span>{frame}</span>
            </label>
          ))}
        </div>
      </fieldset>
      <button type="submit" disabled={busy}
        className={`${control} self-start border border-ring bg-muted font-semibold`}>
        Save execution settings
      </button>
    </form>
  );
}

function Choice({ label, value, options, onChange }: {
  label: string;
  value: string;
  options: string[];
  onChange: (value: string) => void;
}) {
  return (
    <label className="flex flex-col gap-1 text-sm">
      <span>{label}</span>
      <select
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className={`${control} border border-border bg-background`}
      >
        {options.map((option) => (
          <option key={option} value={option}>{option}</option>
        ))}
      </select>
    </label>
  );
}
