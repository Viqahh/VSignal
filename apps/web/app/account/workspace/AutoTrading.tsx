"use client";

import { useId, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { Clock, Pause, Play, Plug, RotateCcw, Save, Scale, ShieldCheck, SlidersHorizontal, Square, TestTube } from "lucide-react";
import { Badge } from "../../gold/ui";
import {
  TIMEFRAMES, type Dashboard, type ExecSettings, type LotPreviewAnswer, type Timeframe, type TimeframeSettings,
} from "../types";
import { badge, label, text, wib } from "./labels";
import { Orders } from "./Orders";
import { WindowsSessions } from "./WindowsSessions";
import {
  Confirm, danger, Disclosure, Field, Figure, gold, input, Note, Panel, secondary, Segmented, Select, Tabs,
} from "./parts";
import { executionState, LimitsPanel, OwnerPolicy, RiskToday, StateChain } from "./Risk";
import {
  BARE_WARNING, BOUNDS, changed, DYNAMIC_NOTE, DYNAMIC_SHORT, effective, EMPTY_FRAME, FRAME_NUMBERS, frameKey, lotText, PRESETS, profileOf, rebase, riskReward, validate,
  type FrameNumberKey, type NumberKey, type Profile,
} from "./settings";

export type Act = (action: string, body?: unknown, message?: string) => void;
export type Post = <T>(action: string, body?: unknown) => Promise<T>;

const DIRECTIONS = [{ value: "BUY_ONLY", label: "Buy" }, { value: "SELL_ONLY", label: "Sell" }, { value: "BOTH", label: "Both" }] as const;
const EXITS = [{ value: "MANUAL", label: "Manual" }, { value: "DYNAMIC", label: "Dynamic (ATR)" },
  { value: "NONE", label: "No SL/TP" }] as const;
const PROFILES: { id: Profile; icon: typeof Scale; note: string }[] = [
  { id: "CONSERVATIVE", icon: ShieldCheck, note: "Stricter risk" },
  { id: "BALANCED", icon: Scale, note: "Moderate risk" },
  { id: "CUSTOM", icon: SlidersHorizontal, note: "Set your own limits" },
];
const profileSummary = (id: Profile) => id === "CUSTOM" ? "All values below apply"
  : `${PRESETS[id].risk_per_trade_pct}% per entry · max. ${PRESETS[id].max_trades_per_day} entries · ${PRESETS[id].max_concurrent} positions`;

const HIDDEN_FIELD_HOME: Record<string, "daily" | "advanced"> = {
  daily_profit_target_pct: "daily", daily_loss_limit_pct: "daily", daily_profit_target_usd: "daily",
  daily_loss_limit_usd: "daily", max_trades_per_day: "daily", max_concurrent: "daily", max_reentry_after_sl: "daily",
  session_start: "advanced", session_end: "advanced", max_spread: "advanced", max_exposure_lots: "advanced",
};

export function AutoTrading({ dashboard, busy, act, post, children }: {
  dashboard: Dashboard; busy: boolean; act: Act; post: Post; children?: React.ReactNode;
}) {
  const execution = dashboard.execution;
  const settings = execution.settings;
  const formId = useId();
  const [saved, setSaved] = useState(settings);
  const [draft, setDraft] = useState(settings);
  const [scope, setScope] = useState<"general" | Timeframe>("general");
  const [confirming, setConfirming] = useState(false);
  // Derived from props during render, React's pattern for this. The page polls: an identical
  // answer is a new object, and edits in progress must outlive it.
  if (saved !== settings) {
    setSaved(settings);
    if (changed(saved, settings)) setDraft(rebase(saved, draft, settings));
  }
  const set = <K extends keyof ExecSettings>(key: K, value: ExecSettings[K]) =>
    setDraft((current) => ({ ...current, [key]: value }));

  const form = useRef<HTMLFormElement>(null);
  // Invalid fields the current mode or profile hides, opened for correction on request.
  const [fixing, setFixing] = useState<string[]>([]);
  const at = (path: string) => {
    const [frame, key] = path.includes(".") ? path.split(".") as ["m15" | "h1", FrameNumberKey] : [null, path as keyof ExecSettings];
    return frame ? { frame, key: key as FrameNumberKey, value: draft[frame]?.[key as FrameNumberKey] }
      : { frame: null, key: key as keyof ExecSettings, value: draft[key as keyof ExecSettings] };
  };
  const edit = (path: string, raw: string) => {
    const field = at(path);
    const whole = (BOUNDS as Record<string, { whole?: boolean }>)[field.key]?.whole;
    const value = whole ? raw === "" ? NaN : Number(raw) : raw;
    setDraft((current) => field.frame
      ? { ...current, ...(field.key === "tp_distance" ? { rr_ratio: null } : {}),
          [field.frame]: { ...(current[field.frame] ?? EMPTY_FRAME), [field.key]: value } }
      : { ...current, ...(field.key === "tp_distance" ? { rr_ratio: null } : {}), [field.key]: value });
  };
  /** Take the owner to one field, changing no setting: its own control if shown, else a correction box. */
  const reveal = (path: string) => {
    const find = () => form.current?.querySelector<HTMLElement>(`[data-field="${path}"]`);
    const frame = TIMEFRAMES.find((item) => path.startsWith(`${frameKey(item)}.`));
    if (!find()) flushSync(() => setScope(frame ?? "general"));
    if (!find()) flushSync(() => setFixing((list) => [...list, path]));
    const field = find();
    const section = field?.closest("details");
    if (section) section.open = true;
    field?.focus();
    field?.scrollIntoView?.({ block: "center" });
  };
  const errors = validate(draft);
  const invalid = Object.keys(errors).length > 0;
  const dirty = changed(settings, draft);
  const profile = profileOf(draft);
  const preset = profile !== "CUSTOM";
  const demoReady = execution.live_send.state === "READY";
  const policy = execution.owner_policy;
  const state = executionState(execution);
  const sessionState = execution.session?.state;

  const policyWarn = (value: unknown, limit: string | number | undefined, unit = "") =>
    limit !== undefined && Number(value) > Number(limit)
      ? `Owner policy ${unit}${limit} remains in force for MT5 Demo.` : undefined;
  const number = (key: NumberKey, name: string, step: string, extra: { hint?: string; warn?: string; tone?: string } = {}) => (
    <Field label={name} error={errors[key]} warn={extra.warn}
      hint={extra.hint && <p className={`text-xs ${extra.hint.startsWith("Risk :") ? "font-semibold text-primary" : "text-secondary-foreground"}`}>{extra.hint}</p>}>
      <input type="number" inputMode="decimal" data-field={key} aria-label={name} step={step} className={`${input} ${extra.tone ?? ""}`} aria-invalid={Boolean(errors[key])}
        value={typeof draft[key] === "number" && Number.isNaN(draft[key]) ? "" : String(draft[key] ?? "")}
        onChange={(event) => setDraft((current) => ({ ...current,
          ...(key === "tp_distance" ? { rr_ratio: null } : {}), [key]: (typeof settings[key] === "number"
          ? event.target.value === "" ? NaN : Number(event.target.value)
          : event.target.value) as ExecSettings[NumberKey] }))} />
    </Field>
  );
  const capHint = preset ? "The profile applies the stricter limit." : undefined;
  const eff = effective(draft, "M15");
  const usd = draft.daily_limit_unit === "USD";
  const daily = (kind: "loss_limit" | "profit_target") => usd ? `$${eff[`daily_${kind}_usd`]}` : `${eff[`daily_${kind}_pct`]}%`;
  const hidden = (home: string) => Object.keys(errors).some((key) => HIDDEN_FIELD_HOME[key] === home);

  const startBlock = execution.kill_switch ? dashboard.windows_session
    ? "For Demo, use the Windows owner session above. For simulation, release the emergency stop first."
    : "For a Demo account, start in the Victory AI app. For simulation, release the emergency stop first."
    : settings.mode === "DISABLED" ? "Select an execution mode and save."
      : settings.auto_execute ? "Automatic entries are already active."
        : dirty ? "Save or reset changes first; Start uses saved settings only."
          : settings.mode === "MT5_DEMO" && sessionState !== undefined && sessionState !== "READY"
            ? "Start the Demo session in the Victory AI app; confirmation there also enables automatic entries."
            : state === "BLOCKED" ? text(execution.status?.reason) || "Execution is blocked." : "";
  // Settings are configuration: they save with execution off and the emergency stop on.
  const saveBlock = invalid ? Object.values(errors)[0] : "";
  const toSave = execution.kill_switch ? { ...draft, mode: "DISABLED" as const, auto_execute: false } : draft;

  return (
    <div className="flex min-w-0 flex-col gap-4">
      <div className="grid min-w-0 gap-4 lg:grid-cols-2">
        <OwnerPolicy execution={execution} />
        <RiskToday execution={execution} />
      </div>

      <Panel title="Execution status" aside={<Badge kind={badge(state)}>{label(state)}</Badge>}>
        <p className="mb-3 text-sm text-secondary-foreground" aria-label="Execution status details">
          <strong className="text-foreground">{label(state)}</strong> · mode {label(settings.mode)}
          {execution.kill_switch ? " · emergency stop active" : ""}
          {execution.status ? ` — ${text(execution.status.reason)}` : ""}
        </p>
        <StateChain execution={execution} wide />
        {execution.status?.send && <p className="mt-3 text-xs text-amber-200" aria-label="Send readiness">
          {execution.status.send.path === "SIMULATED"
            ? "Simulation: no orders are sent to the broker."
            : `Demo send readiness: engine ${execution.status.send.engine_verified ? "verified" : "unverified"}; host and EA cannot be verified here. ${execution.status.armed ? "Armed status does not prove an order can be sent." : ""}`}
        </p>}
        <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-border pt-4">
          <p className="min-w-0 flex-1 basis-60 text-sm text-secondary-foreground">
            <strong className="text-foreground">Emergency stop {execution.kill_switch ? "active" : "standing by"}.</strong>{" "}
            {execution.kill_switch
              ? "No new entries; open positions are not closed."
              : "The control stays visible in the top bar; it blocks new entries without closing positions."}
          </p>
          {execution.kill_switch && <p className="w-full text-xs text-secondary-foreground">
            Settings can still be saved. For Demo Auto Trading, {dashboard.windows_session
              ? "use the Windows owner session above" : "use Start Demo session in the Victory AI app"}.</p>}
          {execution.kill_switch && !dashboard.switch_blockers?.includes("SESSION_OPEN") && !dashboard.windows_session?.active && <button type="button" className={secondary} disabled={busy}
            onClick={() => act("exec-kill", { engaged: false },
              "Emergency stop released. Execution remains disabled until you enable it.")}>
            Release for simulation
          </button>}
        </div>
      </Panel>

      <Connection dashboard={dashboard} busy={busy} act={act} />
      <WindowsSessions dashboard={dashboard} busy={busy} act={act} />

      <form ref={form} id={formId} noValidate className="flex min-w-0 flex-col gap-4" onSubmit={(event) => {
        event.preventDefault();
        if (!invalid) setFixing([]);
        if (!invalid) act("exec-settings", toSave, "Execution settings saved.");
      }}>
        <div className="grid min-w-0 gap-4 xl:grid-cols-[3fr_2fr]">
          <Panel title="1. Select profile">
            <fieldset aria-label="Strategy profile" className="grid gap-3 sm:grid-cols-3">
              {PROFILES.map(({ id, icon: Icon, note }) => (
                <label key={id} className={`relative flex min-w-0 cursor-pointer gap-3 rounded-lg border p-3.5 has-focus-visible:ring-2 has-focus-visible:ring-ring ${
                  profile === id ? "gm-gold-selected" : "border-border bg-background hover:border-secondary-foreground"}`}>
                  <input type="radio" name={`${formId}-profile`} aria-label={label(id)} className="absolute inset-0 m-0 cursor-pointer opacity-0"
                    checked={profile === id} onChange={() => set("strategy_profile", id)} />
                  <Icon size={22} aria-hidden="true" className="mt-0.5 shrink-0 text-primary" />
                  <span className="min-w-0 flex-1">
                    <span className="block text-sm font-semibold">{label(id)}</span>
                    <span className="block text-xs text-secondary-foreground">{note}</span>
                    <span className="mt-1.5 block text-xs text-secondary-foreground">{profileSummary(id)}</span>
                  </span>
                  <span aria-hidden="true" className={`mt-0.5 grid size-4 shrink-0 place-items-center rounded-full border ${profile === id ? "border-primary" : "border-secondary-foreground"}`}>
                    {profile === id && <span className="size-2 rounded-full bg-primary" />}</span>
                </label>
              ))}
            </fieldset>
            <fieldset aria-label="Risk : Reward" className="mt-4 border-t border-border pt-4">
              <legend className="text-sm font-semibold">Risk : Reward</legend>
              <div className="mt-2 flex flex-wrap gap-2">
                {(["1", "2"] as const).map((ratio) => <button key={ratio} type="button"
                  data-field="rr_ratio" aria-pressed={draft.rr_ratio === ratio}
                  className={`${secondary} ${draft.rr_ratio === ratio ? "gm-gold-selected" : ""}`}
                  onClick={() => set("rr_ratio", ratio)}>1:{ratio}</button>)}
                {profile === "CUSTOM" && draft.rr_ratio && <button type="button" className={secondary}
                  onClick={() => set("rr_ratio", null)}>Manual settings</button>}
              </div>
              <p className="mt-2 text-xs text-secondary-foreground">
                {draft.rr_ratio ? "With Manual exits, TP is calculated from the effective M15/H1 SL. Editing TP manually clears the RR selection; Dynamic exits still use ATR."
                  : "No new RR selected: saved TP remains in use, including the previous 1:1.5 ratio."}
              </p>
              {errors.rr_ratio && <p className="mt-1 text-xs text-red-300">{errors.rr_ratio}</p>}
              <EffectiveSummary draft={draft} />
            </fieldset>
            <p className="mt-3 text-xs text-secondary-foreground" aria-label="Profile details">
              {preset
                ? `${label(profile)} limits risk; profitability is NOT VALIDATED. Your Custom values remain saved.`
                : "Profiles set risk limits; they are not validated strategies or a profit guarantee. With Custom, M15/H1 values override general values."}
            </p>
          </Panel>
          <Panel title="2. Mode & timeframe active">
            <div className="flex flex-col gap-4">
              <Segmented label="Execution" value={draft.mode} onChange={(value) => set("mode", value)}
                options={[{ value: "DISABLED", label: "Disabled" }, { value: "SIMULATED", label: "Simulation" },
                  ...(draft.mode === "MT5_DEMO" || demoReady ? [{ value: "MT5_DEMO" as const, label: "MT5 Demo" }] : [])]}
                note="Demo Auto Trading is enabled in the Victory AI app (Start Demo session); this mode follows automatically." />
              <a className={`${secondary} no-underline`} href="vsignal://auto-trading">Open Victory AI app</a>
              <fieldset aria-label="Active timeframes" className="grid grid-cols-2 gap-3">
                {TIMEFRAMES.map((frame) => {
                  const on = draft.auto_timeframes.includes(frame);
                  return (
                    <label key={frame} className={`flex min-h-14 cursor-pointer items-center gap-3 rounded-lg border px-3 ${on ? "gm-gold-selected" : "border-border bg-background"}`}>
                      <input type="checkbox" data-field={frame === "M15" ? "auto_timeframes" : undefined} aria-label={frame} className="size-5 shrink-0 accent-primary" checked={on}
                        onChange={(event) => set("auto_timeframes", event.target.checked
                          ? TIMEFRAMES.filter((item) => item === frame || draft.auto_timeframes.includes(item))
                          : draft.auto_timeframes.filter((item) => item !== frame))} />
                      <span className="min-w-0 text-sm"><span className="font-semibold">{frame}</span>
                        <span className="block text-xs text-secondary-foreground">{on ? "Active" : "Inactive"}</span></span>
                    </label>
                  );
                })}
              </fieldset>
              {errors.auto_timeframes && <p className="text-xs text-red-300">{errors.auto_timeframes}</p>}
            </div>
          </Panel>
        </div>

        {fixing.length > 0 && <Panel title="Correct hidden values"
          aside={<button type="button" className={`${secondary} !px-3`} disabled={fixing.some((path) => errors[path])}
            onClick={() => setFixing([])}>Close</button>}>
          <p className="mb-4 text-sm text-secondary-foreground">
            These values are not used by the selected mode or profile, but remain saved. Only these values will change.
          </p>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {fixing.map((path) => {
              const field = at(path);
              const frame = field.frame ? `${field.frame.toUpperCase()} ` : "";
              const name = field.key === "session_start" ? "Session start" : field.key === "session_end" ? "Session end"
                : `${frame}${BOUNDS[field.key as NumberKey].label}`;
              return <Field key={path} label={name} error={errors[path]}>
                <input type={String(field.key).startsWith("session_") ? "time" : "number"} step="any" data-field={path} aria-label={`${name} (hidden)`}
                  className={input} aria-invalid={Boolean(errors[path])}
                  value={Number.isNaN(field.value) ? "" : String(field.value ?? "")}
                  onChange={(event) => edit(path, event.target.value)} />
              </Field>;
            })}
          </div>
        </Panel>}

        <Panel title="3. Trading settings">
          <Tabs label="Settings scope" prefix="scope" value={scope} onChange={setScope} className="max-w-md"
            items={[{ id: "general", label: "General" }, ...TIMEFRAMES.map((frame) => ({
              id: frame, label: frame, mark: !preset && draft[frameKey(frame)] ? "•" : undefined }))]} />
          <div role="tabpanel" id={`scope-panel-${scope}`} aria-labelledby={`scope-tab-${scope}`} className="mt-4">
            {scope === "general" ? <>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                <Segmented label="Allowed direction" value={draft.direction} options={[...DIRECTIONS]}
                  onChange={(value) => set("direction", value)} />
                {!preset && <>
                  <Select label="Lot size" value={draft.lot_mode} onChange={(value) => set("lot_mode", value)}
                    options={[{ value: "MANUAL", label: "Manual" }, { value: "AUTO_COMPOUND", label: "Auto Compound" },
                      { value: "RISK_PCT", label: "Risk based (%)" }]} />
                  {draft.lot_mode === "MANUAL" && number("manual_lot", "Manual lot", "0.01",
                    { warn: policyWarn(draft.manual_lot, policy?.max_lot) })}
                  {draft.lot_mode === "AUTO_COMPOUND" && <>
                    <Derived label="Lot per order" value={draft.starting_capital ? "capital / 100,000" : "balance / 100,000"}
                      note="Rounded down to the broker volume step." />
                    <Field label="Starting capital (USD)" error={errors.starting_capital}
                      hint={<p className="text-xs text-secondary-foreground">Empty: broker balance. If set: this capital plus Victory AI results since it was saved, never above broker balance.</p>}>
                      <input type="number" inputMode="decimal" data-field="starting_capital" aria-label="Starting capital (USD)" step="1" min="0" className={input}
                        aria-invalid={Boolean(errors.starting_capital)} value={draft.starting_capital ?? ""}
                        onChange={(event) => set("starting_capital", event.target.value === "" ? null : event.target.value)} />
                    </Field></>}
                  <Select label="Exit rule" value={draft.exit_mode} options={[...EXITS]}
                    onChange={(value) => set("exit_mode", value)} />
                </>}
                {(preset || draft.lot_mode === "RISK_PCT") && number("risk_per_trade_pct", "Risk per entry %", "0.05",
                  { hint: preset ? `${capHint} Effective ${eff.risk_per_trade_pct}%.` : "Based on equity at the start of the day, including commission; rounded down." })}
                {!preset && draft.exit_mode === "MANUAL" && <>
                  {number("tp_distance", "Take profit distance", "0.1", { tone: "!border-positive" })}
                  {number("sl_distance", "Stop loss distance", "0.1", {
                    tone: "!border-negative",
                    hint: riskReward(draft.sl_distance, draft.tp_distance)
                      ? `Risk : Reward — ${riskReward(draft.sl_distance, draft.tp_distance)}` : undefined })}
                </>}
                {!preset && draft.exit_mode === "NONE" && <Derived label="SL / TP" value="None" note={policy && !policy.allow_unprotected
                  ? "This account’s Demo authorization does not permit entries without SL/TP." : undefined} />}
                {!preset && draft.exit_mode === "DYNAMIC" && <Derived label="SL / TP" value={DYNAMIC_SHORT} note={DYNAMIC_NOTE} />}
              </div>
              {!preset && TIMEFRAMES.some((frame) => effective(draft, frame).exit_mode === "NONE")
                && <div className="mt-4" role="alert"><Note tone="warn">{BARE_WARNING}</Note></div>}
              {!preset && draft.lot_mode === "AUTO_COMPOUND" && <LotPreview disabled={busy} post={post} />}
            </> : <FrameFields key={scope} frame={scope} draft={draft} errors={errors}
              onChange={(value, manualTp) => setDraft((current) => ({ ...current,
                ...(manualTp ? { rr_ratio: null } : {}), [frameKey(scope)]: value }))} />}
          </div>
        </Panel>

        <Disclosure title="4. Daily risk management" icon={<ShieldCheck size={18} />} problem={hidden("daily")}
          summary={`Max. loss ${daily("loss_limit")} · target ${daily("profit_target")} · ${eff.max_trades_per_day} entries · ${eff.max_concurrent} positions · re-entry ${label(eff.reentry_mode).toLowerCase()}`}>
          <div className="flex flex-col gap-4">
            <Segmented label="Daily limit unit" value={draft.daily_limit_unit ?? "PCT"} onChange={(value) => set("daily_limit_unit", value)}
              options={[{ value: "USD", label: "USD" }, { value: "PCT", label: "Percentage" }]} />
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {usd ? <>
                {number("daily_profit_target_usd", "Daily profit target USD", "1")}
                {number("daily_loss_limit_usd", "Daily loss limit USD", "1", { warn: policyWarn(draft.daily_loss_limit_usd, policy?.max_daily_loss, "$") })}
              </> : <>
                {number("daily_profit_target_pct", "Daily profit target %", "0.1", { hint: preset ? `Effective ${eff.daily_profit_target_pct}%.` : undefined })}
                {number("daily_loss_limit_pct", "Daily loss limit %", "0.1", { hint: preset ? `Effective ${eff.daily_loss_limit_pct}%.` : undefined })}
              </>}
              {number("max_trades_per_day", "Entries per day limit", "1", { hint: preset ? `Effective ${eff.max_trades_per_day}.` : undefined, warn: policyWarn(eff.max_trades_per_day, policy?.max_trades_per_day) })}
              {number("max_concurrent", "Concurrent position limit", "1", { hint: preset ? `Effective ${eff.max_concurrent}.` : undefined, warn: policyWarn(eff.max_concurrent, policy?.max_concurrent) })}
              {preset ? <Derived label="Re-entry after stop" value={label(eff.reentry_mode)} note={`Set by profile ${label(profile)}.`} />
                : <Select label="Re-entry" value={draft.reentry_mode ?? "LIMITED"} onChange={(value) => set("reentry_mode", value)}
                  options={[{ value: "OFF", label: "Off" }, { value: "LIMITED", label: "Limited" }, { value: "RISK_LIMITED", label: "Risk limited" }]} />}
              {!preset && (draft.reentry_mode ?? "LIMITED") === "LIMITED" && number("max_reentry_after_sl", "Number of re-entries", "1")}
            </div>
            <p className="text-xs text-secondary-foreground">
              {preset && capHint ? `${capHint} ` : ""}
              {eff.reentry_mode === "RISK_LIMITED" ? "Risk limited: max. 3 stops, no larger lot, and the sum of losses and new risk cannot exceed half the strictest daily loss limit. " : ""}
              {policy ? `Owner policy always takes precedence in MT5 Demo: daily loss $${policy.max_daily_loss}, loss per order $${policy.max_cash_loss_per_order}, ${policy.max_trades_per_day} entries, ${policy.max_concurrent} positions.` : "No owner policy is installed."}
            </p>
          </div>
        </Disclosure>

        <Disclosure title="5. Advanced settings" icon={<SlidersHorizontal size={18} />} problem={hidden("advanced")}
          summary={`${draft.session_mode === "CUSTOM" ? `${draft.session_start}–${draft.session_end} WIB` : "Broker hours"} · spread ${draft.max_spread} · exposure ${draft.max_exposure_lots} lot · 24-hour close ${draft.close_after_24h ? "active" : "off"}`}>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <Select label="Trading session" value={draft.session_mode} onChange={(value) => set("session_mode", value)}
              options={[{ value: "BROKER_HOURS", label: "Broker hours" }, { value: "CUSTOM", label: "Custom time window" }]} />
            {draft.session_mode === "CUSTOM" && (["session_start", "session_end"] as const).map((key) => (
              <Field key={key} label={key === "session_start" ? "Session start (WIB)" : "Session end (WIB)"} error={errors[key]}>
                <input type="time" data-field={key} aria-label={key === "session_start" ? "Session start" : "Session end"} value={draft[key]}
                  className={input} aria-invalid={Boolean(errors[key])} onChange={(event) => set(key, event.target.value)} />
              </Field>
            ))}
            {number("max_spread", "Spread limit", "0.01")}
            {number("max_exposure_lots", "Exposure limit (lots)", "0.01", { warn: policyWarn(draft.max_exposure_lots, policy?.max_exposure_lots) })}
          </div>
          <label className="mt-4 flex min-h-11 cursor-pointer items-center gap-3 text-sm">
            <input type="checkbox" className="size-5 shrink-0 accent-primary" checked={draft.close_after_24h}
              onChange={(event) => set("close_after_24h", event.target.checked)} />
            <span>Close automatically after 24 hours without TP/SL</span>
          </label>
          <p className="mt-1 flex items-center gap-2 text-xs text-secondary-foreground">
            <Clock size={14} aria-hidden="true" className="shrink-0" />Cooldown after TP: {draft.cooldown_minutes_after_tp} minutes (fixed). Timeframe-specific spread and entry limits are on the M15/H1 tabs.
          </p>
          {execution.session_notice && draft.session_mode === "BROKER_HOURS" && <p className="mt-2 text-xs text-secondary-foreground">{text(execution.session_notice)}</p>}
        </Disclosure>
      </form>

      <LimitsPanel execution={execution} />
      <Orders execution={execution} />
      {children}

      <div role="group" aria-label="Automatic execution controls"
        className="sticky bottom-0 z-10 -mx-4 border-t border-border bg-background/95 px-4 py-3 backdrop-blur-sm lg:mx-0 lg:rounded-t-xl lg:border-x">
        <p role="status" aria-label="Form status" className={`mb-2 text-xs ${invalid ? "text-red-300" : dirty ? "text-warning" : "text-secondary-foreground"}`}>
          {invalid ? `${Object.keys(errors).length} values need correction — ${Object.values(errors)[0]}`
            : dirty ? `Unsaved changes.${execution.kill_switch ? " You can save now; execution remains off." : ""}`
              : settings.auto_execute ? `Automatic entries: ${label(state)}. All changes saved.`
                : `All changes saved.${startBlock ? ` Start unavailable: ${startBlock}` : ""}`}
        </p>
        {invalid && <button type="button" className={`${secondary} mb-2 !px-3 max-sm:w-full`}
          onClick={() => reveal(Object.keys(errors)[0])}>Show &amp; correct</button>}
        <div className="grid grid-cols-6 gap-2 sm:flex sm:flex-wrap">
          <button type="button" className={`${secondary} col-span-3 !px-3 ${dirty ? "" : "max-sm:hidden"}`} disabled={busy || !dirty} onClick={() => { setDraft(settings); setFixing([]); }}
            title="Reset form to saved settings"><RotateCcw size={16} aria-hidden="true" />Reset</button>
          <button type="submit" form={formId} className={`${secondary} col-span-3 !px-3 ${dirty ? "" : "max-sm:hidden"}`} aria-label="Save execution settings"
            disabled={busy || !dirty || Boolean(saveBlock)} title={saveBlock || undefined}><Save size={16} aria-hidden="true" />Save</button>
          <button type="button" className={`${gold} col-span-2 !px-2 sm:ml-auto sm:!px-5`} disabled={busy || Boolean(startBlock)}
            title={startBlock || undefined} onClick={() => setConfirming(true)}><Play size={16} aria-hidden="true" />Start</button>
          <button type="button" className={`${secondary} col-span-2 !px-2 sm:!px-4`} disabled={busy || !settings.auto_execute}
            onClick={() => act("exec-control", { action: "PAUSE" }, "New entries paused; positions remain monitored.")}>
            <Pause size={16} aria-hidden="true" />Pause</button>
          <button type="button" className={`${danger} col-span-2 !px-2 sm:!px-4`} disabled={busy || settings.mode === "DISABLED"}
            onClick={() => act("exec-control", { action: "STOP" }, "Automatic entries stopped.")}>
            <Square size={16} aria-hidden="true" />Stop</button>
        </div>
      </div>

      {confirming && <Confirm title={`Start automatic entries ${label(settings.mode)}?`} action="Yes, start"
        onCancel={() => setConfirming(false)} onConfirm={() => {
          setConfirming(false);
          // Conditions can change while the dialog is open; the engine checks again either way.
          if (!startBlock) act("exec-control", { action: "START" }, "Automatic entries active.");
        }}>
        <dl className="grid grid-cols-2 gap-3">
          <Figure label="Profile" value={label(profileOf(settings))} />
          <Figure label="Timeframe" value={settings.auto_timeframes.join(", ")} />
          {settings.auto_timeframes.map((frame) => {
            const e = effective(settings, frame);
            return <Figure key={frame} label={`${frame} efektif`} value={frameText(e)} />;
          })}
          <Figure label="Max. positions" value={effective(settings, "M15").max_concurrent} />
        </dl>
        {settings.mode === "MT5_DEMO" && <p className="mt-4 rounded-md border border-warning/40 bg-warning/10 p-3 text-amber-100">
          This may send orders to the Demo account within the existing owner session. This button does not create or extend authorization.
        </p>}
        <p className="mt-4 text-secondary-foreground">
          Every entry still requires a new BUY/SELL signal and all risk limits. Results are not guaranteed.
        </p>
      </Confirm>}
    </div>
  );
}

const frameText = (e: ExecSettings) =>
  `${e.exit_mode === "DYNAMIC" ? DYNAMIC_SHORT : e.exit_mode === "NONE" ? "NO SL/TP" : `TP ${e.tp_distance} | SL ${e.sl_distance}`} | ${lotText(e)} | ${label(e.direction)}`;

function Derived({ label: name, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="min-w-0 text-sm">
      <p className="mb-1.5 text-secondary-foreground">{name}</p>
      <p className="flex min-h-11 items-center rounded-md border border-dashed border-border px-3 font-semibold">{value}</p>
      {note && <p className="mt-1.5 text-xs text-secondary-foreground">{note}</p>}
    </div>
  );
}

function EffectiveSummary({ draft }: { draft: ExecSettings }) {
  return (
    <div className="mt-3 rounded-lg border border-border bg-background p-3">
      <p className="mb-3 text-sm font-semibold">Effective trading values</p>
      <div className="grid gap-4 sm:grid-cols-2 sm:gap-0">
        {TIMEFRAMES.map((frame, index) => {
          const e = effective(draft, frame);
          return <dl key={frame} aria-label={`Effective profile ${frame}`}
            className={`grid grid-cols-2 gap-3 ${index === 0 ? "sm:pr-4" : "border-t border-border pt-4 sm:border-t-0 sm:border-l sm:border-primary/50 sm:pt-0 sm:pl-4"}`}>
            <Figure label={`${frame} SL / TP`} value={e.exit_mode === "MANUAL" ? `${e.sl_distance} / ${e.tp_distance}` : e.exit_mode === "DYNAMIC" ? DYNAMIC_SHORT : "None"} />
            <Figure label={`${frame} Lot size`} value={lotText(e)} />
          </dl>;
        })}
      </div>
    </div>
  );
}

function FrameFields({ frame, draft, errors, onChange }: {
  frame: Timeframe; draft: ExecSettings; errors: Record<string, string>; onChange: (value: TimeframeSettings | null, manualTp?: boolean) => void;
}) {
  const own = draft[frameKey(frame)] ?? EMPTY_FRAME;
  const [open, setOpen] = useState(draft[frameKey(frame)] !== null);
  const [stash, setStash] = useState<TimeframeSettings | null>(null);
  const preset = profileOf(draft) !== "CUSTOM";
  const custom = open || (draft[frameKey(frame)] ?? null) !== null;
  const put = (change: Partial<TimeframeSettings>) => {
    const next = { ...own, ...change };
    setOpen(true);
    onChange(Object.values(next).every((item) => item === null) ? null : next,
      Object.hasOwn(change, "tp_distance"));
  };
  const e = effective(draft, frame);
  const summary = <p aria-label={`Effective ${frame}`} className="rounded-md bg-muted px-3 py-2 text-xs text-secondary-foreground">
    Efektif: <span className="font-semibold text-foreground">{frameText(e)}</span>
    {` | spread ${e.max_spread} | ${!preset && own.max_trades_per_day !== null ? `max. ${own.max_trades_per_day} entries ${frame}, ` : ""}max. ${e.max_trades_per_day} entries total`}
  </p>;
  if (preset) return <div className="flex flex-col gap-3">
    {summary}
    <p className="text-sm text-secondary-foreground">
      Parameters for {frame} are set by profile {label(profileOf(draft))}.
      {draft[frameKey(frame)] ? ` Your Custom ${frame} values remain saved.` : ""}
    </p>
  </div>;
  const shown = FRAME_NUMBERS.filter(({ key }) =>
    (key !== "sl_distance" && key !== "tp_distance") || e.exit_mode === "MANUAL")
    .filter(({ key }) => key !== "manual_lot" || draft.lot_mode === "MANUAL");
  // An override nobody can see would be a surprise, so a hidden one is always counted here.
  const kept = FRAME_NUMBERS.filter((item) => !shown.includes(item) && own[item.key] !== null).map((item) => item.label);
  const follow = (key: FrameNumberKey) => String(key === "max_trades_per_day" ? draft.max_trades_per_day : draft[key]);
  return (
    <div className="flex min-w-0 flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <label className="flex min-h-11 cursor-pointer items-center gap-3 text-sm">
          <input type="checkbox" className="size-5 shrink-0 accent-primary" checked={!custom} aria-label={`${frame} use general settings`}
            onChange={(event) => {
              if (event.target.checked) {
                setStash(draft[frameKey(frame)]);
                setOpen(false);
                onChange(null);
              } else {
                setOpen(true);
                onChange(stash);
              }
            }} />
          <span>Use general settings</span>
        </label>
        {summary}
      </div>
      {!custom && <p className="text-sm text-secondary-foreground">
        {frame} inherits all General values. Uncheck to override individual values.
      </p>}
      {custom && <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        <Select label={`${frame} direction`} value={own.direction ?? "UMUM"}
          options={[{ value: "UMUM", label: `Inherit general (${label(draft.direction)})` }, ...DIRECTIONS]}
          onChange={(value) => put({ direction: value === "UMUM" ? null : value })} />
        <Select label={`${frame} exit rule`} value={own.exit_mode ?? "UMUM"}
          options={[{ value: "UMUM", label: `Inherit general (${label(draft.exit_mode)})` }, ...EXITS]}
          onChange={(value) => put({ exit_mode: value === "UMUM" ? null : value })} />
        {shown.map(({ key, label: name, step }) => {
          const inherited = own[key] === null;
          const error = errors[`${frameKey(frame)}.${key}`];
          const value = own[key];
          return (
            <Field key={key} label={`${frame} ${name}`} error={error}
              hint={<label className="flex min-h-8 cursor-pointer items-center gap-2 text-xs text-secondary-foreground">
                <input type="checkbox" className="size-4 shrink-0 accent-primary" checked={inherited} aria-label={`${frame} ${name} inherit general`}
                  onChange={(event) => put({ [key]: event.target.checked ? null
                    : key === "max_trades_per_day" ? draft.max_trades_per_day : draft[key] })} />
                {inherited ? `Inherit general (${follow(key)}${key === "max_trades_per_day" ? " combined" : ""})` : "Inherit general"}
              </label>}>
              <input type="number" inputMode="decimal" data-field={`${frameKey(frame)}.${key}`} step={step} aria-label={`${frame} ${name}`} disabled={inherited} className={input}
                aria-invalid={Boolean(error)}
                value={inherited ? follow(key) : typeof value === "number" && Number.isNaN(value) ? "" : String(value)}
                onChange={(event) => put({ [key]: key === "max_trades_per_day"
                  ? event.target.value === "" ? NaN : Number(event.target.value) : event.target.value })} />
            </Field>
          );
        })}
      </div>}
      {custom && <p className="text-xs text-secondary-foreground">
        {e.exit_mode === "MANUAL" && riskReward(e.sl_distance, e.tp_distance) ? `Risk : Reward ${frame} — ${riskReward(e.sl_distance, e.tp_distance)}. ` : ""}
        Limits for {frame} never relax account limits.
        {kept.length > 0 ? ` Saved but unused in this mode: ${kept.join(", ")}.` : ""}
      </p>}
    </div>
  );
}

function Connection({ dashboard, busy, act }: { dashboard: Dashboard; busy: boolean; act: Act }) {
  const execution = dashboard.execution;
  const session = execution.session;
  const ready = (value: string) => value === "UNKNOWN" ? "unknown" : label(value).toLowerCase();
  return (
    <Disclosure title="Demo connection and authorization" icon={<Plug size={18} />}
      summary={`${execution.connection.kind ? label(execution.connection.kind) : "Not connected"} · Demo session ${label(session?.state ?? "OFF").toLowerCase()} · approval ${execution.authorization?.current ? "valid" : "none"}`}>
      <div className="flex flex-col gap-3 text-sm">
        <div className="flex flex-wrap gap-2">
          <button type="button" className={secondary} disabled={busy || execution.connection.kind === "SIMULATED"}
            onClick={() => act("exec-connect", { kind: "SIMULATED" }, "Simulation account connected.")}>Connect simulation account</button>
          {!dashboard.synthetic_deployment && <button type="button" className={secondary} disabled={busy || execution.connection.kind === "MT5_LOCAL"}
            onClick={() => act("exec-connect", { kind: "MT5_LOCAL" }, "MT5 Demo snapshot connected for reading. Order sending remains disabled.")}>
            Connect read-only MT5 Demo</button>}
          <button type="button" className={secondary} disabled={busy || !execution.connection.kind}
            onClick={() => act("exec-disconnect", {}, "Connection disconnected and automation disabled.")}>Disconnect</button>
        </div>
        {execution.unavailable_detail && <Note tone="warn">{text(execution.unavailable_detail)}</Note>}
        {session && <Note aria-label="Demo execution session" role="group">
          <p><strong className="text-foreground">Demo execution session: {label(session.state)}</strong>
            {session.session_id
              ? ` · ${session.session_id} · ends ${wib(session.valid_until_utc)} WIB · ${session.timeframes.join(", ")} · max. ${session.max_lot} lot, ${session.max_concurrent} positions`
              : " · no active session"}
            {session.policy ? ` · policy ${session.policy.review_id} (${session.policy.account_masked}) until ${wib(session.policy.valid_until_utc)} WIB` : ""}
          </p>
          <p className="mt-1">Readiness — engine: {ready(session.readiness.engine)}; host: {ready(session.readiness.host)}; EA: {ready(session.readiness.ea)}. Unknown status never means verified.</p>
          <p className="mt-1">{session.instructions ? text(session.instructions)
            : "Sessions are started, paused, and ended only in the Victory AI app. Start on this page enables entries only within an existing valid session."}</p>
        </Note>}
        <p className="text-secondary-foreground" aria-label="Demo approval">
          {execution.authorization
            ? `Demo approval ${execution.authorization.review_id}: ${execution.authorization.current ? "valid" : "invalid"} until ${wib(execution.authorization.valid_until_utc)} WIB · ${execution.authorization.server} ${execution.authorization.symbol} · max. ${execution.authorization.max_lot} lot`
            : "No operator approval for Demo exists. MT5 Demo mode remains locked."}
        </p>
        <p className="text-secondary-foreground"><strong className="text-foreground">Demo sending: {label(execution.live_send.state)}.</strong> {text(execution.live_send.detail)}</p>
      </div>
    </Disclosure>
  );
}

function LotPreview({ disabled, post }: { disabled: boolean; post: Post }) {
  const [capital, setCapital] = useState("");
  const [answer, setAnswer] = useState<LotPreviewAnswer | null>(null);
  const [problem, setProblem] = useState("");
  const ready = !disabled && /^\d+(\.\d{1,2})?$/.test(capital);
  const preview = async () => {
    setProblem("");
    setAnswer(null);
    try {
      setAnswer(await post<LotPreviewAnswer>("exec-lot-preview", { capital }));
    } catch (failure) {
      setProblem(failure instanceof Error ? failure.message : "Lot preview unavailable.");
    }
  };
  return (
    <div className="mt-4 rounded-lg border border-border bg-background p-4 text-sm" role="group" aria-label="Lot preview">
      <Field label="Lot preview from hypothetical capital (USD) — not saved; does not change order size">
        <span className="flex flex-wrap gap-2">
          <input inputMode="decimal" aria-label="Capital for lot preview (USD)" value={capital} className={`${input} max-w-48`}
            // Enter here previews; it must not submit the settings form around it.
            onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); if (ready) void preview(); } }}
            onChange={(event) => setCapital(event.target.value)} />
          <button type="button" className={secondary} disabled={!ready} onClick={() => void preview()}>Lot preview</button>
        </span>
      </Field>
      {answer && <p className={`mt-2 ${answer.blocked ? "text-amber-200" : ""}`}>
        {answer.blocked ? "Hypothetical: below broker minimum lot; this entry would be rejected. Lot is not raised automatically. " : `Hypothetical: lot ${answer.lot}. `}
        Broker step {answer.volume_step}, minimum {answer.volume_min}, maximum {answer.volume_max}.
        <span lang="en" className="block text-xs text-secondary-foreground">{answer.detail} {answer.note}</span>
      </p>}
      {problem && <p role="alert" className="mt-2 text-amber-200">{problem}</p>}
    </div>
  );
}

export type SmokePreview = {
  account_masked: string; server: string; symbol: string; side: "BUY" | "SELL";
  lot: string; entry_quote: string; sl: string; tp: string; commission: string;
  max_cash_loss: string; notional_exposure_usd: string; max_exposure_lots: string;
  approval_expires_no_later_than_utc: string; positions_total: number;
  pending_orders_total: number; reference_status: string; ready: boolean;
  risk_gates: { name: string; state: string; detail: string }[];
};

export function Smoke({ connected, busy, preview, onPreview }: {
  connected: boolean; busy: boolean; preview: SmokePreview | null; onPreview: () => void;
}) {
  return (
    <Disclosure title="Demo transport test — preview only" icon={<TestTube size={18} />} summary="No orders">
      <div className="text-sm">
        <p className="text-secondary-foreground">
          Owner-selected BUY 0.01 lot checks the terminal path. This is not an AI signal, and
          this button only reads prices and risk gates; order sending remains disabled.
        </p>
        <button type="button" className={`${secondary} mt-3`} disabled={busy || !connected} onClick={onPreview}>Preview BUY 0.01 lot</button>
        {!connected && <p className="mt-2 text-xs text-secondary-foreground">Connect read-only MT5 Demo to view a preview.</p>}
        {preview && <div className="mt-4 rounded-lg border border-border bg-background p-4" role="status">
          <p className="font-semibold">Demo transport test · {preview.ready ? "Gates passed" : "Blocked"}</p>
          <p className="text-xs text-secondary-foreground">Reference: {label(preview.reference_status)}. Not an AI decision.</p>
          <dl className="mt-3 grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Figure label="Demo account" value={`${preview.server} · ${preview.account_masked}`} />
            <Figure label="Simbol / direction" value={`${preview.symbol} · ${preview.side}`} />
            <Figure label="Lot" value={preview.lot} />
            <Figure label="Broker entry quote" value={preview.entry_quote} />
            <Figure label="Stop loss / take profit" value={`${preview.sl} / ${preview.tp}`} />
            <Figure label="Minimum commission (USD)" value={preview.commission} />
            <Figure label="Maximum planned loss (USD)" value={preview.max_cash_loss} />
            <Figure label="Notional exposure (USD)" value={preview.notional_exposure_usd} />
            <Figure label="Exposure lot limit" value={preview.max_exposure_lots} />
            <Figure label="Positions / pending orders" value={`${preview.positions_total} / ${preview.pending_orders_total}`} />
            <Figure label="Approval deadline" value={`${wib(preview.approval_expires_no_later_than_utc)} WIB`} />
          </dl>
          <p className="mt-4 font-semibold">Execution and risk gates</p>
          <ul className="mt-2 list-none space-y-2 p-0">
            {preview.risk_gates.map((item) => <li key={item.name} className="flex flex-wrap items-center gap-2">
              <Badge kind={item.state === "PASS" ? "good" : "bad"}>{item.state === "PASS" ? "Passed" : label(item.state)}</Badge>
              <span lang="en">{item.name}: {item.detail}</span></li>)}
          </ul>
          <p className="mt-3 text-xs text-amber-200">Preview expires automatically. An order requires separate approval of these exact details.</p>
        </div>}
      </div>
    </Disclosure>
  );
}
