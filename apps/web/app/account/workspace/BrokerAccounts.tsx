"use client";

import { useState } from "react";
import { Landmark } from "lucide-react";
import { Badge } from "../../gold/ui";
import type { BrokerAccount, Dashboard } from "../types";
import type { Act } from "./AutoTrading";
import { wib } from "./labels";
import { Disclosure, Field, Figure, input, Note, secondary, Select } from "./parts";

export const accountName = (item: BrokerAccount) =>
  item.label || (item.terminal ? `${item.terminal.server} ${item.terminal.login_masked}` : "First account");

const CONNECTION = {
  LIVE: ["good", "Connected"], STALE: ["warn", "Last data received; disconnected"], NEVER: ["flat", "Never connected"],
} as const;
const BLOCKER: Record<string, string> = {
  EXECUTION_NOT_OFF: "Disable execution and engage the emergency stop.",
  UNRESOLVED_ORDER: "An order has not finished reconciling.",
  OPEN_POSITION: "This broker account has an open position or pending order.",
  UNRESOLVED_COMMAND: "A command is awaiting the terminal response.",
  MONITORING_ON: "Stop M15 and H1 monitoring.",
  SESSION_OPEN: "End the session in the Victory AI app.",
};
const SPEC: Record<string, string> = {
  digits: "Price digits", tick_size: "Tick size", tick_value: "Tick value (account currency)", contract_size: "Contract size",
  volume_min: "Lot minimum", volume_max: "Maximum lot", volume_step: "Lot step", stop_level_points: "Stop distance (points)",
  freeze_level_points: "Freeze level (points)", margin_per_lot: "Margin per lot", margin_currency: "Margin currency",
  profit_currency: "Profit currency", commission_per_lot: "Commission per lot", swap_mode: "Swap mode", swap_long: "Long swap",
  swap_short: "Short swap", filling_flags: "Filling mode", execution_mode: "Execution mode", sessions: "Trading hours",
};
const CASH: Record<string, string> = {
  "account currency is not verified for risk": "Account currency is unverified for risk calculation.",
  "account currency differs from the symbol's profit currency": "Account currency differs from the symbol profit currency.",
  "broker tick value does not match the contract size": "Broker tick value does not match contract size.",
};
type Step = NonNullable<Dashboard["journey"]>[number];
const STATE = { OK: ["good", "Met"], TODO: ["warn", "Pending"], WARN: ["bad", "Review"], UNKNOWN: ["flat", "Unknown"] } as const;
const APP = "Open Victory AI from Applications, then choose Start read-only monitoring.";
const FAULT: [RegExp, string][] = [
  [/binding|identity|login/i, "The open terminal is not the enrolled account. Sign in to the correct Demo account in its isolated terminal."],
  [/tick_at|stale|future/i, "Broker quotes are not moving: the market may be closed or disconnected. Data resumes when the connection returns."],
  [/No such file|unsafe|missing|FileNotFound/i, "The EA has not reported data. Attach the Victory AI EA in this account’s terminal."],
  [/422|403/, "Terminal data was refused: the account, symbol, or authorization does not match this session."],
];
const STEP: Record<string, (item: Step) => { title: string; todo: string }> = {
  HOST_ENROLLED: () => ({ title: "Mac connected to this account", todo: `${APP} This Mac will be connected to the displayed account.` }),
  APPROVAL: (item) => ({ title: "Valid session authorization", todo: item.reason === "EXPIRED"
    ? `Authorization expired${item.until ? ` ${wib(item.until)} WIB` : ""}. ${APP}` : APP }),
  HOST_REPORTING: () => ({ title: "Host reporting", todo: "A session exists but the agent has not reported. Wait one minute; if it persists, end and restart the session." }),
  TERMINAL: (item) => ({ title: "Fresh terminal data", todo: FAULT.find(([test]) => test.test(item.fault ?? ""))?.[1]
    ?? "Open this account’s isolated terminal; confirm it is connected and the Victory AI EA is attached." }),
  EA_BUILD: (item) => ({ title: "Terminal EA reporting", todo: item.order_code
    ? "Trader EA attached: it can send Demo orders only during a session you authorize in the Victory AI app."
    : "EA details have not been reported; they appear after the updated terminal publishes data." }),
  BROKER_CONNECTED: () => ({ title: "Read-only MT5 connected", todo: "In Auto Trading, select Connect read-only MT5 Demo." }),
  MONITORING: () => ({ title: "M15/H1 monitoring enabled", todo: "In Monitoring, select Start automatic monitoring." }),
};
const LABEL = /^[A-Za-z0-9][A-Za-z0-9 ._-]{1,39}$/;
const MARGIN = ["Netting", "Exchange", "Hedging"];

export function BrokerAccounts({ dashboard, busy, act }: { dashboard: Dashboard; busy: boolean; act: Act }) {
  const [name, setName] = useState("");
  const [rename, setRename] = useState("");
  const accounts = dashboard.broker_accounts;
  const active = accounts?.find((item) => item.active);
  if (!accounts || !active) return null;
  const blockers = dashboard.switch_blockers ?? [];
  const terminal = active.terminal;
  const valid = LABEL.test(name);
  const journey = (dashboard.journey ?? []).map((item) => ({ ...item, ...STEP[item.code]?.(item) }));
  const next = journey.find((item) => item.state === "TODO");
  return (
    <section aria-label="Broker account" className="mb-4 min-w-0 rounded-xl border border-border bg-card p-4 sm:p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-base font-semibold">
          <span aria-hidden="true" className="flex text-primary"><Landmark size={18} /></span>Broker accounts</h2>
        <Badge kind={CONNECTION[active.connection][0]}>{CONNECTION[active.connection][1]}</Badge>
      </div>
      <div className="grid gap-4 lg:grid-cols-[minmax(0,20rem)_minmax(0,1fr)]">
        <div className="min-w-0">
          <Select label="Displayed account" value={active.id}
            options={accounts.map((item) => ({ value: item.id, label: accountName(item), disabled: item.id !== active.id && (busy || blockers.length > 0) }))}
            onChange={(id) => { if (id !== active.id && !busy) act("accounts-activate", { account_id: id }, "Broker account changed. Each account’s settings and history remain separate."); }} />
          {accounts.length > 1 && blockers.length > 0 && <div className="mt-2"><Note tone="warn">
            Account cannot be changed: {blockers.map((code) => BLOCKER[code] ?? code).join(" ")}</Note></div>}
        </div>
        <dl className="grid min-w-0 grid-cols-2 gap-4 sm:grid-cols-4">
          <Figure label="Server" value={terminal?.server ?? "—"} note={terminal?.login_masked} />
          <Figure label={terminal?.cent ? "Broker balance (cents)" : "Broker balance"} value={terminal ? `${terminal.balance} ${terminal.currency}` : "—"}
            note={terminal?.cent ? "Cent account: 100 cents = 1 unit" : "Actual terminal balance, not simulated"} />
          <Figure label="Gold symbol" value={terminal?.symbol ?? "—"} note={terminal?.bid ? `${terminal.bid} / ${terminal.ask}` : undefined} />
          <Figure label="Leverage" value={terminal?.leverage ? `1:${terminal.leverage}` : "—"}
            note={terminal?.margin_mode != null ? MARGIN[terminal.margin_mode] : undefined} />
        </dl>
      </div>
      {active.connection !== "LIVE" && terminal?.read_at_utc && <p className="mt-3 text-xs text-secondary-foreground">
        The figures above were last read at {wib(terminal.read_at_utc)} WIB; they may not reflect the current state.</p>}
      {active.cash_note && <div className="mt-3"><Note tone="warn">{CASH[active.cash_note] ?? active.cash_note} Lot calculation and entries are refused.</Note></div>}
      {journey.length > 0 && <div className="mt-4" role="group" aria-label="Monitoring readiness">
        <p className="mb-2 text-sm font-semibold">{next ? `Next step: ${next.title}` : "All monitoring steps are met."}</p>
        {next?.todo && <p className="mb-3 text-sm text-secondary-foreground">{next.todo}</p>}
        <ul className="m-0 grid list-none gap-x-4 gap-y-1 p-0 text-sm sm:grid-cols-2">
          {journey.map((item) => <li key={item.code} className="flex items-start justify-between gap-2 border-b border-border py-1.5">
            <span className="min-w-0">{item.title ?? item.code}
              {item.state !== "OK" && item !== next && item.todo && <span className="block text-xs text-secondary-foreground">{item.todo}</span>}</span>
            <Badge kind={STATE[item.state][0]}>{STATE[item.state][1]}</Badge></li>)}
        </ul>
        {dashboard.observation_only && <p className="mt-3 text-xs text-secondary-foreground">
          This account is observation-only until you grant its Demo authorization in the Victory AI app.</p>}
      </div>}
      <div className="mt-4 grid gap-3">
        {terminal && <Disclosure title="Broker specifications"
          summary={active.unavailable.length ? `${active.unavailable.length} unavailable` : "complete"}>
          <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            {Object.entries(active.specification).map(([key, value]) => <Figure key={key} label={SPEC[key] ?? key}
              value={key === "sessions" ? `${String(value).split(";").length - 1} sessions per week` : String(value)} />)}
          </dl>
          {active.unavailable.length > 0 && <p className="mt-3 text-sm text-secondary-foreground">
            Unavailable: {active.unavailable.map((key) => SPEC[key] ?? key).join(", ")}. Actions requiring them are refused.</p>}
        </Disclosure>}
        <Disclosure title="Rename account" summary={accountName(active)}>
          <Field label="New name"><input value={rename} maxLength={40} className={input} onChange={(event) => setRename(event.target.value)} /></Field>
          <button type="button" className={`${secondary} mt-3`} disabled={busy || !LABEL.test(rename)}
            onClick={() => { act("accounts-rename", { account_id: active.id, label: rename.trim() }, "Account renamed."); setRename(""); }}>
            Save name</button>
          <p className="mt-3 text-xs text-secondary-foreground">Disconnect or remove the account in Victory AI, Broker & Accounts.</p>
        </Disclosure>
        <Disclosure title="Add broker account" summary="starts empty and disabled">
          <p className="mb-3 text-sm text-secondary-foreground">The simplest path is Victory AI, Broker & Accounts, Add broker account. It prepares an isolated MT5 terminal and guides each step. An account added here can be continued there under the same name.</p>
          <Field label="Account name" hint={<p className="text-xs text-secondary-foreground">Letters, numbers, spaces, periods, or hyphens. Other accounts’ permissions, settings, and history are not copied.</p>}>
            <input value={name} maxLength={40} className={input} onChange={(event) => setName(event.target.value)} />
          </Field>
          <button type="button" className={`${secondary} mt-3`} disabled={busy || !valid}
            onClick={() => { act("accounts-add", { label: name.trim() }, "Broker account added. Select it to finish setup."); setName(""); }}>
            Add account</button>
        </Disclosure>
      </div>
    </section>
  );
}
