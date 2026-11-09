"use client";

import { formatUtcTimestamp } from "../../../lib/format/datetime";
import type { ExecAction, ExecView, View } from "../types";
import { Badge, Card, Empty, control } from "../ui";

const GATES = [
  ["G1", "Compile approved snapshot EA"],
  ["G2", "Install / attach dedicated chart"],
  ["G3", "Approve broker time and policy"],
  ["G4", "Quote and spread risk policy"],
  ["G5", "Device binding"],
  ["G6", "Real monitoring window"],
  ["G7", "Handset send"],
] as const;

export function SettingsTab({ view, exec, busy, run }: {
  view: View | null;
  exec: ExecView | null;
  busy: boolean;
  run: (action: ExecAction, body?: unknown) => void;
}) {
  const account = exec?.account ?? null;
  const connected = exec?.connection.state === "CONNECTED";

  return <div className="vs-stack">
    <div className="grid gap-4 xl:grid-cols-3">
      <Card title="Account and terminal connection"
        aside={<Badge kind={connected ? "good" : "warn"}>
          {connected ? "CONNECTED" : "DISCONNECTED"}
        </Badge>}>
        <p className="text-sm text-muted-foreground">
          Connected means a local adapter answered with an account, not that a page loaded. No MT5
          login or password is ever accepted, stored or displayed here.
        </p>
        <div className="mt-3 flex flex-wrap gap-2">
          <button type="button" disabled={busy}
            onClick={() => run("exec-connect", { kind: "SIMULATED" })}
            className={`${control} border border-border`}>Connect simulated demo</button>
          <button type="button" disabled={busy}
            onClick={() => run("exec-connect", { kind: "MT5_LOCAL" })}
            className={`${control} border border-border`}>Connect local MT5 (read-only)</button>
          <button type="button" disabled={busy || !connected} onClick={() => run("exec-disconnect")}
            className={`${control} border border-border`}>Disconnect</button>
        </div>
        {exec?.connection.error && <p role="alert"
          className="mt-3 rounded-md border border-amber-500/50 bg-amber-500/10 px-3 py-2 text-sm">
          {exec.connection.error}
        </p>}
        {account ? <dl className="mt-4 space-y-2 text-sm">
          <div className="flex justify-between gap-3"><dt>Account</dt>
            <dd className="break-all">{account.login_masked}</dd></div>
          <div className="flex justify-between gap-3"><dt>Server</dt>
            <dd className="break-all">{account.server}</dd></div>
          <div className="flex justify-between gap-3"><dt>Class</dt>
            <dd>{account.is_demo ? "DEMO" : "NOT DEMO"}</dd></div>
          <div className="flex justify-between gap-3"><dt>Provenance</dt>
            <dd>{account.provenance}</dd></div>
          <div className="flex justify-between gap-3"><dt>Balance / equity</dt>
            <dd className="tabular-nums">{account.balance} / {account.equity}</dd></div>
          <div className="flex justify-between gap-3"><dt>Free margin / leverage</dt>
            <dd className="tabular-nums">{account.free_margin} / 1:{account.leverage}</dd></div>
          <div className="flex justify-between gap-3"><dt>Read at</dt>
            <dd className="text-right">{formatUtcTimestamp(account.read_at_utc, true)}</dd></div>
        </dl> : <Empty>No account connected.</Empty>}
        <p className="mt-3 text-xs text-muted-foreground">
          Account data is read-only in every mode. This page is one local owner and one local
          journal; it is not multi-user, and nothing here implies account isolation.
        </p>
      </Card>

      <Card title="Symbol and permissions">
        {exec?.symbol_spec ? <dl className="space-y-2 text-sm">
          <div className="flex justify-between gap-3"><dt>Symbol</dt>
            <dd>{exec.symbol_spec.symbol}</dd></div>
          <div className="flex justify-between gap-3"><dt>Volume min / step / max</dt>
            <dd className="tabular-nums">{exec.symbol_spec.volume_min} / {exec.symbol_spec.volume_step} / {exec.symbol_spec.volume_max}</dd></div>
          <div className="flex justify-between gap-3"><dt>Contract size / digits</dt>
            <dd className="tabular-nums">{exec.symbol_spec.contract_size} / {exec.symbol_spec.digits}</dd></div>
          <div className="flex justify-between gap-3"><dt>Trading permitted</dt>
            <dd>{exec.symbol_spec.trade_allowed ? "YES" : "NO"}</dd></div>
          <div className="flex justify-between gap-3"><dt>Timeframe</dt><dd>M15</dd></div>
          <div className="flex justify-between gap-3"><dt>Display timezone</dt>
            <dd>Asia/Jakarta (trading day); timestamps shown in UTC</dd></div>
          <div className="flex justify-between gap-3"><dt>Trading day now</dt>
            <dd>{exec.clock.trade_day_jakarta}</dd></div>
          <div className="flex justify-between gap-3"><dt>Inside session</dt>
            <dd>{exec.clock.in_session ? "YES" : "NO"}</dd></div>
        </dl> : <Empty>Connect an account to read its symbol specification.</Empty>}
      </Card>

      <Card title="Notification and consent">
        <dl className="space-y-2 text-sm">
          <div className="flex justify-between gap-3"><dt>In-app alert feed</dt>
            <dd>{view ? view.alert : "—"}</dd></div>
          <div className="flex justify-between gap-3"><dt>Handset pairing</dt>
            <dd>{view?.device_bound ? "BOUND" : "UNBOUND"}</dd></div>
          <div className="flex justify-between gap-3"><dt>Push delivery</dt>
            <dd>{view?.delivery ?? "DISABLED"}</dd></div>
          <div className="flex justify-between gap-3"><dt>Consent</dt>
            <dd>{view?.consent ? "GRANTED" : "NOT GRANTED"}</dd></div>
        </dl>
        <p className="mt-3 text-xs text-muted-foreground">
          Consent is changed on the Monitoring tab beside the decision it applies to. Delivery and
          pairing are separate gates; an alert reservation is never a handset receipt.
        </p>
      </Card>
    </div>

    <div className="grid gap-4 xl:grid-cols-2">
      <Card title="Safety gates and approval status">
        <ul className="divide-y divide-border text-sm">
          {GATES.map(([id, label]) => <li key={id} className="flex items-center gap-3 py-2">
            <span className="font-mono text-xs">{id}</span>
            <span className="min-w-0 break-words">{label}</span>
            <span className="ml-auto shrink-0"><Badge kind="bad">NOT GRANTED</Badge></span>
          </li>)}
        </ul>
        <p className="mt-3 text-xs text-muted-foreground">
          G1–G7 are unchanged and grant nothing about trading orders. Auto Execution needs its own
          separate authorization track: a disabled control in this page is not an approval.
        </p>
      </Card>

      <Card title="Execution authorization and security">
        <dl className="space-y-2 text-sm">
          <div className="flex justify-between gap-3"><dt>Simulated execution</dt>
            <dd><Badge kind="warn">{exec?.execution_authorization.simulated ?? "AVAILABLE"}</Badge></dd></div>
          <div className="flex justify-between gap-3"><dt>MT5 demo order sending</dt>
            <dd><Badge kind="bad">{exec?.execution_authorization.mt5_demo ?? "NOT_AUTHORIZED"}</Badge></dd></div>
          <div className="flex justify-between gap-3"><dt>Live execution</dt>
            <dd><Badge kind="bad">{exec?.execution_authorization.live ?? "LOCKED"}</Badge></dd></div>
          <div className="flex justify-between gap-3"><dt>Interface</dt>
            <dd>Loopback only, owner token required</dd></div>
          <div className="flex justify-between gap-3"><dt>Credentials</dt>
            <dd>Never collected or stored</dd></div>
          <div className="flex justify-between gap-3"><dt>Order audit</dt>
            <dd>Every attempt recorded, refusals included</dd></div>
          <div className="flex justify-between gap-3"><dt>Restart behaviour</dt>
            <dd>Fail closed; positions reconciled from the broker book</dd></div>
          <div className="flex justify-between gap-3"><dt>Kill switch</dt>
            <dd>{exec?.kill_switch ? "ENGAGED" : "Released"}</dd></div>
        </dl>
        <p className="mt-3 text-xs text-muted-foreground">
          Every control on this page is checked again server-side. A disabled button in the browser
          authorizes nothing.
        </p>
      </Card>
    </div>
  </div>;
}
