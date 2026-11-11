"use client";

import { useState } from "react";
import type { AutoTimeframe, ExecAction, ExecSettings, ExecView } from "../types";
import { Badge, Card, Empty, GateList, control, focusRing } from "../ui";

const field = `min-h-11 w-full rounded-md border border-border bg-background px-3 text-sm
  text-foreground ${focusRing}`;

function Choice<T extends string>({ label, value, options, onChange, disabled }: {
  label: string; value: T; options: readonly { id: T; label: string }[];
  onChange: (next: T) => void; disabled?: boolean;
}) {
  return <fieldset disabled={disabled} className="min-w-0">
    <legend className="text-xs font-semibold uppercase tracking-wider text-secondary-foreground">
      {label}
    </legend>
    <div className="mt-2 flex flex-wrap gap-2" role="group">
      {options.map((option) => <button key={option.id} type="button"
        aria-pressed={value === option.id} onClick={() => onChange(option.id)}
        className={`${control} border ${value === option.id
          ? "border-primary bg-primary text-primary-foreground font-semibold"
          : "border-border text-foreground"}`}>{option.label}</button>)}
    </div>
  </fieldset>;
}

function Number_({ label, value, onChange, step, hint }: {
  label: string; value: string | number; onChange: (next: string) => void;
  step?: string; hint?: string;
}) {
  const id = `exec-${label.replace(/\W+/g, "-").toLowerCase()}`;
  return <div className="min-w-0">
    <label htmlFor={id}
      className="block text-xs font-semibold uppercase tracking-wider text-secondary-foreground">
      {label}
    </label>
    <input id={id} type="number" inputMode="decimal" step={step ?? "1"} value={String(value)}
      onChange={(event) => onChange(event.target.value)} className={`mt-2 ${field}`} />
    {hint && <p className="mt-1 text-xs text-muted-foreground">{hint}</p>}
  </div>;
}

export function ExecutionTab({ exec, busy, run }: {
  exec: ExecView | null;
  busy: boolean;
  run: (action: ExecAction, body?: unknown) => void;
}) {
  // The server's validated settings are the truth. An edit is held here only
  // while the owner is still making it, so no effect has to copy state back.
  const [edit, setEdit] = useState<ExecSettings | null>(null);

  if (!exec) return <Empty>Open the local monitor to load execution state.</Empty>;

  const draft = edit ?? exec.settings;
  const dirty = edit !== null;
  const set = <K extends keyof ExecSettings>(key: K, value: ExecSettings[K]) =>
    setEdit({ ...draft, [key]: value });
  const connected = exec.connection.state === "CONNECTED";
  const plan = exec.plan;
  const spec = exec.symbol_spec;
  const blocked = plan?.gates.filter((gate) => gate.state === "BLOCK") ?? [];
  const auto = exec.auto;
  const autoFrames: AutoTimeframe[] = draft.auto_timeframes ?? ["M15"];
  const toggleFrame = (frame: AutoTimeframe) => {
    const next = autoFrames.includes(frame)
      ? autoFrames.filter((item) => item !== frame) : [...autoFrames, frame];
    // At least one timeframe stays selected; the engine refuses an empty set.
    if (next.length) set("auto_timeframes", (["M15", "H1"] as const).filter((item) => next.includes(item)));
  };

  return <div className="vs-stack">
    <div role="note" className="rounded-lg border border-amber-500/50 bg-amber-500/10 p-4 text-sm">
      Simulated execution only. Orders are matched by an offline simulator against a synthetic
      price series and are labelled SIMULATED everywhere. MT5 demo sending is {" "}
      {exec.execution_authorization.mt5_demo} and live execution is{" "}
      {exec.execution_authorization.live}: neither is reachable from this page.
    </div>

    <div className="grid gap-4 xl:grid-cols-[2fr_1fr]">
      <div className="vs-stack">
        <Card title="Execution mode and direction"
          aside={<Badge kind={connected ? "good" : "warn"}>
            {connected ? `${exec.account?.provenance} CONNECTED` : "DISCONNECTED"}
          </Badge>}>
          <div className="grid gap-4 sm:grid-cols-2">
            <Choice label="Execution mode" value={draft.mode} disabled={!connected}
              onChange={(mode) => set("mode", mode)}
              options={[{ id: "DISABLED", label: "Disabled" },
                { id: "SIMULATED", label: "Simulated" }]} />
            <Choice label="Trade direction (filter only; never overrides NO_TRADE)"
              value={draft.direction} onChange={(direction) => set("direction", direction)}
              options={[{ id: "BOTH", label: "Buy & Sell" }, { id: "BUY_ONLY", label: "Buy only" },
                { id: "SELL_ONLY", label: "Sell only" }]} />
          </div>
          {!connected && <p className="mt-3 text-sm text-muted-foreground">
            Connect an account on the Settings tab before enabling a mode.
          </p>}
        </Card>

        <Card title="Automatic execution (SIMULATED)"
          aside={<Badge kind={auto?.enabled ? "warn" : "flat"}>
            {auto?.enabled ? "AUTO ON" : "AUTO OFF"}
          </Badge>}>
          <div className="grid gap-4 sm:grid-cols-2">
            <Choice label="Automatic entries" value={draft.auto_execute ? "ON" : "OFF"}
              disabled={!connected || !exec.simulated}
              onChange={(next) => set("auto_execute", next === "ON")}
              options={[{ id: "OFF", label: "Off" }, { id: "ON", label: "On (simulated)" }]} />
            <fieldset className="min-w-0">
              <legend className="text-xs font-semibold uppercase tracking-wider text-secondary-foreground">
                Timeframes acted on
              </legend>
              <div className="mt-2 flex flex-wrap gap-2" role="group">
                {(["M15", "H1"] as const).map((frame) => <button key={frame} type="button"
                  aria-pressed={autoFrames.includes(frame)} onClick={() => toggleFrame(frame)}
                  className={`${control} border ${autoFrames.includes(frame)
                    ? "border-primary bg-primary text-primary-foreground font-semibold"
                    : "border-border text-foreground"}`}>{frame}</button>)}
              </div>
            </fieldset>
          </div>
          <p className="mt-3 text-xs text-muted-foreground">
            {auto?.detail ?? "Automatic execution acts once per completed bar on the decision the monitoring cycle verified."}
          </p>
          <p className="mt-2 text-xs text-muted-foreground">
            H1 filter for M15: <span className="font-semibold">{auto?.h1_filter_for_m15 ?? "INACTIVE"}</span>{" "}
            (not approved, never applied). Each timeframe trades only its own verified decision.
          </p>
          {auto && <dl className="mt-3 space-y-2 text-sm">
            {(["M15", "H1"] as const).map((frame) => <div key={frame}
              className="flex flex-wrap justify-between gap-x-3">
              <dt className="font-semibold">{frame}</dt>
              <dd className="text-right"><Badge kind={auto.candidates[frame]?.state === "ELIGIBLE"
                ? "good" : "flat"}>{auto.candidates[frame]?.state ?? "—"}</Badge></dd>
              <dd className="w-full text-xs text-muted-foreground">{auto.candidates[frame]?.detail}</dd>
            </div>)}
          </dl>}
          <button type="button" disabled={busy || !connected || !auto?.enabled}
            onClick={() => run("exec-auto")}
            className={`${control} mt-3 border border-border`}>Run automatic pass now</button>
          <p className="mt-2 text-xs text-muted-foreground">
            While automatic entries are on and this page is open, a pass also runs every 30
            seconds. A pass never trades the same completed bar twice, so running it again is safe.
          </p>
          {auto && auto.attempts.length > 0 && <div className="mt-3">
            <p className="text-xs font-semibold uppercase tracking-wider text-secondary-foreground">
              Recent automatic attempts
            </p>
            <ul className="mt-2 space-y-1 text-xs">
              {auto.attempts.slice(0, 6).map((attempt) => <li key={`${attempt.timeframe}-${attempt.bar_open}`}>
                <span className="font-semibold">{attempt.timeframe}</span> {attempt.direction} ·
                bar {attempt.bar_open} · <span className="font-semibold">{attempt.outcome}</span>
                {attempt.detail && attempt.detail !== attempt.outcome
                  ? <span className="text-muted-foreground"> — {attempt.detail}</span> : null}
              </li>)}
            </ul>
          </div>}
        </Card>

        <Card title="Lot management">
          <Choice label="Sizing" value={draft.lot_mode} onChange={(mode) => set("lot_mode", mode)}
            options={[{ id: "AUTO_COMPOUND", label: "Auto compound" },
              { id: "MANUAL", label: "Manual lot" }]} />
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            {draft.lot_mode === "AUTO_COMPOUND"
              ? <Number_ label="Equity divisor" value={draft.equity_divisor}
                  onChange={(value) => set("equity_divisor", Number(value) || 0)}
                  hint="Lot = account equity / divisor, rounded DOWN to the broker volume step." />
              : <Number_ label="Manual lot" value={draft.manual_lot} step="0.01"
                  onChange={(value) => set("manual_lot", value)} />}
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-secondary-foreground">
                Validated lot
              </p>
              <p className="mt-2 text-2xl font-semibold tabular-nums">{plan?.lot ?? "0.00"}{" "}
                <span className="text-sm font-normal text-muted-foreground">lot</span></p>
            </div>
          </div>
          {spec && <dl className="mt-4 space-y-1 text-sm">
            <div className="flex justify-between gap-3"><dt>Broker minimum / step / maximum</dt>
              <dd className="tabular-nums">{spec.volume_min} / {spec.volume_step} / {spec.volume_max}</dd></div>
            <div className="flex justify-between gap-3"><dt>Contract size</dt>
              <dd className="tabular-nums">{spec.contract_size}</dd></div>
            <div className="flex justify-between gap-3"><dt>Commission per lot</dt>
              <dd className="tabular-nums">{spec.commission_per_lot}</dd></div>
            <div className="flex justify-between gap-3"><dt>Account equity source</dt>
              <dd>{exec.account?.provenance ?? "NOT CONNECTED"}</dd></div>
          </dl>}
          <p className="mt-3 text-xs text-muted-foreground">
            Rounded down to a valid step. A result below the broker minimum blocks the order; the
            lot is never raised to reach the minimum.
          </p>
        </Card>

        <Card title="Entry and exit strategy">
          <Choice label="Exit policy" value={draft.exit_mode}
            onChange={(mode) => set("exit_mode", mode)}
            options={[{ id: "MANUAL", label: "Manual TP / SL" },
              { id: "DYNAMIC", label: "Strategy-derived TP / SL" }]} />
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <Number_ label="TP distance (price units)" value={draft.tp_distance} step="0.1"
              onChange={(value) => set("tp_distance", value)} />
            <Number_ label="SL distance (price units)" value={draft.sl_distance} step="0.1"
              onChange={(value) => set("sl_distance", value)} />
          </div>
          {exec.exit_policy.status === "UNAVAILABLE" ? (
            <p className="mt-3 rounded-md border border-destructive/60 bg-destructive/10 px-3 py-2 text-xs">
              <span className="font-semibold">Strategy-derived exits are UNAVAILABLE.</span>{" "}
              {exec.exit_policy.detail} Every entry is refused while this mode is selected.
            </p>
          ) : null}
          <p className="mt-3 rounded-md border border-amber-500/50 bg-amber-500/10 px-3 py-2 text-xs">
            Distances are price units, not cash. A broker-side protective stop is always placed;
            there is no mode without one.
          </p>
        </Card>

        <Card title="Re-entry and cooldown">
          <div className="grid gap-4 sm:grid-cols-2">
            <Number_ label="Cooldown after target (minutes)" value={draft.cooldown_minutes_after_tp}
              onChange={(value) => set("cooldown_minutes_after_tp", Number(value) || 0)} />
            <Number_ label="Maximum re-entries after a stop" value={draft.max_reentry_after_sl}
              onChange={(value) => set("max_reentry_after_sl", Number(value) || 0)}
              hint="A re-entry needs a new valid signal, a new decision bar and remaining budget." />
          </div>
          <p className="mt-3 text-xs text-muted-foreground">
            The lot is never doubled and losses are never chased. A stopped-out bar can never be
            traded again.
          </p>
        </Card>

        <Card title="Session filter and daily limits">
          <Choice label="Session" value={draft.session_mode}
            onChange={(mode) => set("session_mode", mode)}
            options={[{ id: "BROKER_HOURS", label: "Broker market hours (weekend close only)" },
              { id: "CUSTOM", label: "Custom hours (Jakarta)" }]} />
          <p className="mt-2 text-xs text-muted-foreground">{exec.session_policy.detail}</p>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            {draft.session_mode === "CUSTOM" && <>
              <div>
                <label htmlFor="exec-start"
                  className="block text-xs font-semibold uppercase tracking-wider text-secondary-foreground">
                  Start (Asia/Jakarta)
                </label>
                <input id="exec-start" type="time" value={draft.session_start}
                  onChange={(event) => set("session_start", event.target.value)}
                  className={`mt-2 ${field}`} />
              </div>
              <div>
                <label htmlFor="exec-end"
                  className="block text-xs font-semibold uppercase tracking-wider text-secondary-foreground">
                  End (Asia/Jakarta)
                </label>
                <input id="exec-end" type="time" value={draft.session_end}
                  onChange={(event) => set("session_end", event.target.value)}
                  className={`mt-2 ${field}`} />
              </div>
            </>}
            <Number_ label="Daily profit target (%)" value={draft.daily_profit_target_pct}
              step="0.1" onChange={(value) => set("daily_profit_target_pct", value)} />
            <Number_ label="Daily loss limit (%)" value={draft.daily_loss_limit_pct} step="0.1"
              onChange={(value) => set("daily_loss_limit_pct", value)} />
            <Number_ label="Maximum trades per day" value={draft.max_trades_per_day}
              onChange={(value) => set("max_trades_per_day", Number(value) || 0)} />
            <Number_ label="Maximum concurrent positions" value={draft.max_concurrent}
              onChange={(value) => set("max_concurrent", Number(value) || 0)}
              hint="Shared by M15 and H1 and by manual entries." />
            <Number_ label="Maximum spread (price units)" value={draft.max_spread ?? "0.50"}
              step="0.01" onChange={(value) => set("max_spread", value)} />
            <Number_ label="Maximum exposure (lots)" value={draft.max_exposure_lots ?? "1.00"}
              step="0.01" onChange={(value) => set("max_exposure_lots", value)}
              hint="Total live volume across every timeframe, broker positions included." />
          </div>
          <p className="mt-3 text-xs text-muted-foreground">
            24-hour eligibility means every hour the market is actually open and every gate passes,
            not forced round-the-clock trading. Both limits stop new entries; open risk is still
            managed.
          </p>
        </Card>

        <div className="flex flex-wrap gap-2">
          <button type="button" disabled={busy} onClick={() => { run("exec-settings", draft); setEdit(null); }}
            className={`${control} bg-primary text-primary-foreground font-semibold`}>
            Save execution settings
          </button>
          <button type="button" disabled={busy || !dirty}
            onClick={() => setEdit(null)}
            className={`${control} border border-border`}>Discard changes</button>
          {dirty && <p role="status" className="self-center text-sm text-warning">
            Unsaved changes. Nothing is validated or applied until you save.
          </p>}
        </div>
      </div>

      <div className="vs-stack">
        <Card title="Order preview"
          aside={<Badge kind={plan?.allowed ? "good" : "bad"}>
            {plan?.allowed ? "WOULD SUBMIT" : "BLOCKED"}
          </Badge>}>
          {plan ? <dl className="space-y-2 text-sm">
            <div className="flex justify-between gap-3"><dt>Direction</dt>
              <dd className="font-semibold">{exec.signal.direction}
                {exec.signal.timeframe ? ` · ${exec.signal.timeframe}` : ""}</dd></div>
            <div className="flex justify-between gap-3"><dt>Volume</dt>
              <dd className="tabular-nums">{plan.lot ?? "—"}</dd></div>
            <div className="flex justify-between gap-3"><dt>Reference price</dt>
              <dd className="tabular-nums">{plan.reference_price ?? "—"}</dd></div>
            <div className="flex justify-between gap-3"><dt>Protective stop</dt>
              <dd className="tabular-nums">{plan.sl ?? "—"}</dd></div>
            <div className="flex justify-between gap-3"><dt>Target</dt>
              <dd className="tabular-nums">{plan.tp ?? "—"}</dd></div>
            <div className="flex justify-between gap-3"><dt>Estimated risk at stop</dt>
              <dd className="tabular-nums">{plan.lot && spec
                ? (Number(draft.sl_distance) * Number(spec.contract_size) * Number(plan.lot)
                    + Number(spec.commission_per_lot) * Number(plan.lot)).toFixed(2)
                : "—"}</dd></div>
            <div className="flex justify-between gap-3"><dt>Estimated gain at target</dt>
              <dd className="tabular-nums">{plan.lot && spec
                ? (Number(draft.tp_distance) * Number(spec.contract_size) * Number(plan.lot)
                    - Number(spec.commission_per_lot) * Number(plan.lot)).toFixed(2)
                : "—"}</dd></div>
          </dl> : <Empty>Connect an account to evaluate an order.</Empty>}
          <p className="mt-3 text-xs text-muted-foreground">
            Estimates use the owner&apos;s own distances and the broker contract size. Slippage,
            swap and gaps are not modelled.
          </p>
        </Card>

        <Card title="Pre-trade safety checklist">
          {plan ? <GateList gates={plan.gates} /> : <Empty>No account connected.</Empty>}
          <button type="button" disabled={busy || !connected} onClick={() => run("exec-submit")}
            className={`${control} mt-3 w-full border font-semibold ${plan?.allowed
              ? "border-primary bg-primary text-primary-foreground"
              : "border-border text-muted-foreground"}`}>
            {plan?.allowed ? "Submit simulated entry" : `Attempt entry (${blocked.length} block${blocked.length === 1 ? "" : "s"})`}
          </button>
          <p className="mt-2 text-xs text-muted-foreground">
            A blocked attempt is still recorded, with its reasons, in the trade history.
          </p>
        </Card>

        <Card title="Synthetic price replay"
          aside={<Badge kind="warn">+{exec.clock.replay_bars} bars</Badge>}>
          <p className="text-sm text-muted-foreground">
            Steps the SIMULATED price path forward in whole M15 bars so an entry, a target, a
            stop and a cooldown are observable in one sitting. It moves nothing real, and it does
            not move the clock: freshness, cooldown and the trading day stay on the real one, so a
            past decision can never be replayed into the fresh window.
          </p>
          <p className="mt-2 text-xs text-muted-foreground">{exec.clock.replay_label}</p>
          <div className="mt-3 flex flex-wrap gap-2">
            {[1, 4, 12].map((bars) => <button key={bars} type="button"
              disabled={busy || !exec.simulated} onClick={() => run("exec-step", { bars })}
              className={`${control} border border-border`}>Step {bars} bar{bars > 1 ? "s" : ""}</button>)}
          </div>
        </Card>

        <Card title="Emergency controls">
          <p className="text-sm text-muted-foreground">
            The kill switch stops every new entry and sets the mode to DISABLED. It never closes an
            open position behind your back: a close can slip or fail, so closing stays a deliberate
            act.
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <button type="button" disabled={busy}
              onClick={() => run("exec-kill", { engaged: !exec.kill_switch })}
              className={`${control} border font-semibold ${exec.kill_switch
                ? "border-border" : "border-red-500 bg-red-500/10 text-red-200"}`}>
              {exec.kill_switch ? "Release kill switch" : "Engage kill switch"}
            </button>
            <button type="button" disabled={busy || !exec.simulated} onClick={() => run("exec-reset")}
              className={`${control} border border-border`}>Reset simulated ledger</button>
          </div>
        </Card>
      </div>
    </div>
  </div>;
}
