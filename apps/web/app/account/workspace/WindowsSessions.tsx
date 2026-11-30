"use client";

import { useState } from "react";
import type { Dashboard } from "../types";
import { danger, input, Panel, secondary } from "./parts";
import type { Act } from "./AutoTrading";

const FIELDS = [
  ["max_lot", "Maximum lot"], ["max_spread", "Maximum spread"],
  ["max_cash_loss_per_order", "Maximum cash loss per order (USD)"],
  ["max_daily_loss", "Maximum daily loss (USD)"],
  ["max_exposure_lots", "Maximum exposure (lots)"],
  ["max_concurrent", "Maximum concurrent positions"],
  ["max_trades_per_day", "Maximum entries per day"],
  ["max_deviation_points", "Maximum price deviation (points)"],
  ["max_session_minutes", "Maximum session length (minutes)"],
  ["valid_days", "Authorization days"],
] as const;

export function WindowsSessions({ dashboard, busy, act }: {
  dashboard: Dashboard; busy: boolean; act: Act;
}) {
  const session = dashboard.windows_session;
  const [password, setPassword] = useState("");
  const [minutes, setMinutes] = useState(60);
  const [limits, setLimits] = useState<Record<string, string>>({
    max_session_minutes: "60", valid_days: "1", max_concurrent: "1",
    max_trades_per_day: "1", max_deviation_points: "20",
  });
  const [frames, setFrames] = useState<string[]>(["M15"]);
  if (!session) return null;

  const confirmAction = (action: string, detail: string, body: Record<string, unknown> = {}) => {
    if (!window.confirm(detail)) return;
    act("windows-session", { action, minutes, password, confirmation: action.replaceAll("_", " "), ...body });
    setPassword("");
  };
  const authorize = () => {
    if (!password || FIELDS.some(([key]) => !limits[key]) || frames.length === 0) return;
    if (!window.confirm(`Authorize Demo trading for this account and the selected ${frames.join(", ")} timeframe? Review every cash, lot and time limit before continuing. No order is placed now.`)) return;
    act("windows-authorize", {
      password, confirmation: "AUTHORIZE DEMO",
      limits: {
        ...Object.fromEntries(FIELDS.map(([key]) => [key,
          ["max_concurrent", "max_trades_per_day", "max_deviation_points", "max_session_minutes", "valid_days"].includes(key)
            ? Number(limits[key]) : limits[key]])),
        timeframes: frames, allow_unprotected: false,
      },
    });
    setPassword("");
  };

  return <Panel title="Windows owner session">
    <p className="text-sm">Cutoff: {session.cutoff ? "healthy" : "unavailable"}. Session: {session.active
      ? `${session.scope} · ${session.phase} · until ${session.deadline_utc}` : "off"}.</p>
    <p className="mt-2 text-xs text-secondary-foreground">The account-bound host and broker policy must be ready. Ending or emergency stop removes grants; open positions remain for reconciliation. {session.demo_capability
      ? "Demo capability is present; orders still require a current owner grant, healthy cutoff and explicit resume."
      : "All send capabilities are off in this build."}</p>
    {dashboard.execution.owner_policy?.review_id && <p className="mt-1 text-xs text-secondary-foreground">
      Owner review ID: <code>{dashboard.execution.owner_policy.review_id}</code>
    </p>}
    <label className="mt-4 block text-sm">Owner password for authorization, start or resume
      <input type="password" autoComplete="current-password" className={`${input} mt-1`} value={password}
        onChange={(event) => setPassword(event.target.value)} />
    </label>
    {!dashboard.execution.owner_policy && <details className="mt-4 rounded-lg border border-border p-3">
      <summary className="cursor-pointer font-semibold">Authorize Demo limits</summary>
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        {FIELDS.map(([key, label]) => <label key={key} className="text-sm">{label}
          <input type="number" min="0" step="any" className={`${input} mt-1`} value={limits[key] ?? ""}
            onChange={(event) => setLimits((old) => ({ ...old, [key]: event.target.value }))} />
        </label>)}
      </div>
      <fieldset className="mt-3 flex gap-4 text-sm"><legend>Approved timeframes</legend>
        {(["M15", "H1"] as const).map((frame) => <label key={frame} className="flex items-center gap-2">
          <input type="checkbox" checked={frames.includes(frame)} onChange={(event) => setFrames((old) =>
            event.target.checked ? [...old, frame] : old.filter((item) => item !== frame))} />{frame}</label>)}
      </fieldset>
      <button type="button" className={`${secondary} mt-3`} disabled={busy || !password || frames.length === 0}
        onClick={authorize}>Authorize Demo limits</button>
    </details>}
    {dashboard.execution.owner_policy && !session.active && <button type="button" className={`${secondary} mt-3`}
      disabled={busy || !password} onClick={() => confirmAction("REVOKE_AUTHORIZATION",
        "Revoke this account's Demo authorization and remove its grants?")}>
      Revoke Demo authorization
    </button>}
    <label className="mt-4 block text-sm">Session minutes
      <input type="number" min="1" max="1440" className={`${input} mt-1`} value={minutes}
        onChange={(event) => setMinutes(Number(event.target.value))} />
    </label>
    <div className="mt-3 flex flex-wrap gap-2">
      {!session.active && <>
        <button type="button" className={secondary} disabled={busy || !session.cutoff || !password}
          onClick={() => confirmAction("START_MONITORING", "Start a time-bounded read-only monitoring session for this account?")}>Start monitoring</button>
        {dashboard.execution.owner_policy && <button type="button" className={secondary} disabled={busy || !session.cutoff || !password}
          onClick={() => confirmAction("START_DEMO", "Start a time-bounded Demo session paused, with emergency stop engaged? No order is placed now.")}>Start Demo session</button>}
      </>}
      {session.active && <>
        {session.phase !== "PAUSED" && <button type="button" className={secondary} disabled={busy}
          onClick={() => confirmAction("PAUSE", "Pause this account's session now?")}>Pause</button>}
        {session.phase === "PAUSED" && <button type="button" className={secondary} disabled={busy || !password || !session.cutoff}
          onClick={() => confirmAction("RESUME", "Resume this account's session after checking the broker and risk state?")}>Resume</button>}
        <button type="button" className={secondary} disabled={busy}
          onClick={() => confirmAction("END", "End this session and remove its grants?")}>End</button>
      </>}
      <button type="button" className={danger} disabled={busy}
        onClick={() => confirmAction("EMERGENCY_STOP", "Engage emergency stop and remove this account's session grants now?")}>Emergency stop</button>
    </div>
  </Panel>;
}
