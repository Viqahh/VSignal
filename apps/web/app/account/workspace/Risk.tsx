"use client";

import { Check, Gauge, Minus, ShieldCheck } from "lucide-react";
import { Badge } from "../../gold/ui";
import { TIMEFRAMES, type Dashboard } from "../types";
import { BOUND_LABEL, badge, gate, label, text, wib } from "./labels";
import { Disclosure, Figure, Panel } from "./parts";
import { DYNAMIC_SHORT, lotText } from "./settings";
import type { ExecSettings } from "../types";

type Execution = Dashboard["execution"];

export const executionState = (execution: Execution): string =>
  execution.status?.state ?? (execution.settings.mode === "DISABLED" ? "OFF"
    : execution.kill_switch ? "BLOCKED" : "READY");

/** Which rules the engine's limit figures were computed under. It applies the owner policy in MT5 Demo only. */
export function limitBasis(execution: Execution): { name: string; detail: string; demo: boolean } {
  const { settings: { mode }, owner_policy: policy } = execution;
  const ceilings = policy ? ` Separate owner limits for MT5 Demo: daily loss $${policy.max_daily_loss}, ${policy.max_concurrent} positions, ${policy.max_exposure_lots} lot.` : "";
  if (mode === "MT5_DEMO") return policy
    ? { name: "Effective MT5 Demo limits", demo: true,
      detail: `The stricter of your settings and owner policy${policy.current ? "" : " (policy is inactive; entry refused)"}.` }
    : { name: "MT5 Demo settings", demo: false, detail: "Owner policy unavailable; these are not Demo authorization or capacity." };
  return mode === "SIMULATED"
    ? { name: "Simulation capacity", demo: false, detail: `From your settings only; owner policy is not applied to these figures.${ceilings}` }
    : { name: "Settings preview", demo: false, detail: `Mode disabled. From your settings only; owner policy is not applied to these figures.${ceilings}` };
}

export function RiskToday({ execution }: { execution: Execution }) {
  const limits = execution.limits;
  // Loss budget, positions and exposure are account-wide: both timeframes report the same figure.
  const row = limits?.available ? limits.timeframes.M15 ?? limits.timeframes.H1 : undefined;
  const basis = limitBasis(execution);
  const left = row?.daily_risk_remaining;
  const known = row && left != null;
  const share = known && Number(row.daily_loss_limit) > 0
    ? Math.min(1, Math.max(0, 1 - Number(left) / Number(row.daily_loss_limit))) : 0;
  return (
    <Panel title="Risk Status Today" icon={<Gauge size={18} />}
      aside={!row ? <Badge>Unavailable</Badge> : !known ? <Badge kind="warn">Unknown</Badge>
        : Number(left) <= 0 ? <Badge kind="bad">Limit reached</Badge> : <Badge kind="good">Within limits</Badge>}>
      {!row && <p className="text-sm text-secondary-foreground">
        {text(limits?.detail) || "Effective limits are unavailable. Connect an account to calculate them."}
      </p>}
      {row && <>
        <p className="mb-3 text-xs text-secondary-foreground"><strong className={basis.demo ? "text-primary" : "text-foreground"}>{basis.name}.</strong> {basis.detail}</p>
        {known && <div role="progressbar" aria-label="Daily risk budget used" aria-valuemin={0}
          aria-valuemax={100} aria-valuenow={Math.round(share * 100)}
          className="h-2.5 overflow-hidden rounded-full bg-secondary">
          <div className={`h-full rounded-full ${share >= 1 ? "bg-negative" : share >= 0.75 ? "bg-warning" : "bg-positive"}`}
            style={{ width: `${Math.max(share * 100, 1.5)}%` }} />
        </div>}
        <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
          <Figure label="Risk used" value={`$${row.daily_risk_used}`} note={`of $${row.daily_loss_limit}`} />
          <Figure label="Risk remaining" value={known ? `$${left}` : "unknown"} />
          <Figure label="Positions remaining" value={row.positions_remaining} />
          <Figure label="Exposure remaining" value={`${row.exposure_lots_remaining} lot`} />
        </dl>
        {(row.owner_policy_binds ?? []).length > 0 && <p className="mt-2 text-xs text-secondary-foreground">
          Limited by owner policy: {row.owner_policy_binds!.map((key) => BOUND_LABEL[key] ?? key).join(", ")}
        </p>}
      </>}
    </Panel>
  );
}

export function OwnerPolicy({ execution }: { execution: Execution }) {
  const policy = execution.owner_policy;
  const until = execution.session?.policy?.valid_until_utc;
  return (
    <section aria-label="Owner policy" className="min-w-0 rounded-xl border border-primary/30 bg-primary/5 p-4 sm:p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-base font-semibold">
          <ShieldCheck size={18} aria-hidden="true" className="text-primary" />Owner Policy
          <span className="text-sm font-normal text-secondary-foreground">(MT5 Demo)</span>
        </h2>
        {policy && <Badge kind={policy.current ? "good" : "bad"}>{policy.current ? "Current" : "Inactive"}</Badge>}
      </div>
      {!policy && <p className="text-sm text-secondary-foreground">
        No owner policy is installed. MT5 Demo stays locked; form limits apply to simulation.
      </p>}
      {policy && <>
        <dl className="grid grid-cols-3 gap-3">
          {[["Loss limit / order", `$${policy.max_cash_loss_per_order}`], ["Loss limit / day", `$${policy.max_daily_loss}`],
            ["Max. lot / order", policy.max_lot]].map(([name, value]) => (
            <div key={name} className="min-w-0 border-l border-border pl-3 first:border-l-0 first:pl-0">
              <dt className="text-xs text-secondary-foreground">{name}</dt>
              <dd className="mt-1 break-words text-xl font-semibold tabular-nums sm:text-2xl">{value}</dd>
            </div>
          ))}
        </dl>
        <p className="mt-3 text-xs text-secondary-foreground">
          {execution.settings.mode === "MT5_DEMO" ? "Always overrides your settings." : "Not applied to simulation; always overrides settings in MT5 Demo."}{" "}
          Max. {policy.max_trades_per_day} entries/day · {policy.max_concurrent} positions · {policy.max_exposure_lots} lot total
          {until ? ` · until ${wib(until)} WIB` : ""}
        </p>
      </>}
    </section>
  );
}

/** Four separate facts. Being configured or armed never stands in for being authorized. */
export function StateChain({ execution, wide }: { execution: Execution; wide?: boolean }) {
  const { settings, session, status, authorization } = execution;
  const demo = settings.mode === "MT5_DEMO";
  const allowed = demo && authorization?.current === true && (session?.state === "READY" || session?.state === "ARMED");
  const running = executionState(execution) === "RUNNING";
  const steps: [string, boolean, string][] = [
    ["Configured", settings.mode !== "DISABLED", settings.mode === "DISABLED" ? "Mode disabled" : `Mode ${label(settings.mode)}`],
    ["Authorized", allowed, demo ? allowed ? "Owner Demo session is current" : "No current Demo session"
      : settings.mode === "SIMULATED" ? "Not required for simulation" : "No execution authorization"],
    ["Armed", settings.auto_execute && status?.armed !== false, settings.auto_execute ? "Automatic entries enabled" : "Automatic entries not enabled"],
    ["Running", running, running ? demo ? "Waiting for a signal; host and EA are not verified here" : "Waiting for a new signal" : "Not processing entries"],
  ];
  return (
    <ol aria-label="Execution stages" className={`m-0 grid list-none grid-cols-2 gap-2 p-0 ${wide ? "xl:grid-cols-4" : ""}`}>
      {steps.map(([name, on, detail]) => (
        <li key={name} className={`flex items-start gap-2 rounded-lg border p-2.5 sm:p-3 ${on ? "border-positive/40 bg-positive-muted" : "border-border bg-background"}`}>
          <span aria-hidden="true" className={`mt-0.5 grid size-5 shrink-0 place-items-center rounded-full ${on ? "bg-positive text-background" : "bg-secondary text-secondary-foreground"}`}>
            {on ? <Check size={13} strokeWidth={3} /> : <Minus size={13} strokeWidth={3} />}
          </span>
          <span className="min-w-0 text-sm"><span className="font-semibold">{name}</span><span className="sr-only">{on ? ": yes" : ": no"}</span>
            <span className="block text-xs text-secondary-foreground">{detail}</span></span>
        </li>
      ))}
    </ol>
  );
}

const exitText = (eff: Pick<ExecSettings, "exit_mode" | "sl_distance" | "tp_distance">) =>
  eff.exit_mode === "DYNAMIC" ? DYNAMIC_SHORT : eff.exit_mode === "NONE" ? "No SL/TP" : `SL ${eff.sl_distance} / TP ${eff.tp_distance}`;

export function LimitsPanel({ execution }: { execution: Execution }) {
  const limits = execution.limits;
  const blocked = limits?.available ? TIMEFRAMES.map((frame) => {
    const count = limits.timeframes[frame]?.blocks.length ?? 0;
    return `${frame}: ${count ? `${count} blocking reasons` : "no blocks"}`;
  }).join(" · ") : "Unavailable";
  return (
    <Disclosure title="Effective limits and blocking reasons" icon={<ShieldCheck size={18} />} summary={blocked}>
      <section aria-label="Effective risk limits" className="text-sm">
        {!limits?.available && <p className="text-secondary-foreground">{text(limits?.detail) || "Unavailable."}</p>}
        {limits?.available && <>
          <p className="text-secondary-foreground">
            <strong className="text-foreground">{limitBasis(execution).name}.</strong> {limitBasis(execution).detail} Saved values currently used by the engine. Profile {label(limits.profile)} · day-opening equity ${limits.day_open_equity} ·
            realized amount for the risk limit ${limits.realized_today} (all asset classes on this account; not performance).
          </p>
          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            {TIMEFRAMES.map((frame) => {
              const row = limits.timeframes[frame];
              if (!row) return null;
              return (
                <div key={frame} role="group" aria-label={`Limits for ${frame}`} className="min-w-0 rounded-lg border border-border bg-background p-4">
                  <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold">{frame}
                    {!row.enabled && <Badge>Automatic entries off</Badge>}</h3>
                  <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                    <Figure label="Daily risk remaining" value={row.daily_risk_remaining === null ? "unknown" : `$${row.daily_risk_remaining} of $${row.daily_loss_limit}`} />
                    <Figure label="Daily profit target" value={`$${row.daily_profit_target}`} />
                    <Figure label="Exit" value={exitText(row.effective)} />
                    <Figure label="Size" value={lotText(row.effective as ExecSettings)} />
                    <Figure label="Direction" value={label(row.effective.direction)} />
                    <Figure label="Max. spread" value={row.max_spread ?? row.effective.max_spread} />
                    <Figure label="Entries remaining" value={row.trades_remaining}
                      note={row.timeframe_trades_cap !== null ? `${frame} limit: ${row.timeframe_trades_cap}` : undefined} />
                    <Figure label="Positions remaining" value={row.positions_remaining} />
                    <Figure label="Exposure remaining" value={`${row.exposure_lots_remaining} lot`} />
                    <Figure label="Lot Buy" value={row.sides.BUY.lot ?? "blocked"} />
                    <Figure label="Lot Sell" value={row.sides.SELL.lot ?? "blocked"} />
                  </dl>
                  {(row.owner_policy_binds ?? []).length > 0 && <p className="mt-3 text-xs text-secondary-foreground">
                    Limited by owner policy: {row.owner_policy_binds!.map((key) => BOUND_LABEL[key] ?? key).join(", ")}
                  </p>}
                  {row.blocks.length > 0 && <div className="mt-3 rounded-md border border-warning/40 bg-warning/10 p-3">
                    <p className="text-xs font-semibold text-amber-200">Entries blocked by:</p>
                    <ul className="mt-1 list-disc space-y-1 pl-5">
                      {row.blocks.map((block) => <li key={block.gate}>{gate(block.gate)}
                        <span lang="en" className="block text-xs text-secondary-foreground">{block.detail}</span></li>)}
                    </ul>
                  </div>}
                </div>
              );
            })}
          </div>
        </>}
      </section>
    </Disclosure>
  );
}

export function ExecutionBadge({ execution }: { execution: Execution }) {
  const state = executionState(execution);
  return <Badge kind={execution.kill_switch && state !== "OFF" ? "bad" : badge(state)}>Execution: {label(state)}</Badge>;
}
