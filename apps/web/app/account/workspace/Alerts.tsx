"use client";

import { useState } from "react";
import { Bell, Inbox, Send, Smartphone } from "lucide-react";
import { Badge, focusRing } from "../../gold/ui";
import { ALERT_KINDS, type Dashboard, type Timeframe } from "../types";
import type { Act } from "./AutoTrading";
import { label, text, wib } from "./labels";
import { Confirm, Field, input, Note, Panel, secondary, Select } from "./parts";

type Kind = (typeof ALERT_KINDS)[number];
const GROUPS: { id: string; title: string; kinds: readonly Kind[] }[] = [
  { id: "signal", title: "Signals", kinds: ["SIGNAL_ELIGIBLE", "BROKER_SIGNAL_OBSERVED", "SIGNAL_EXPIRED", "NO_TRADE_SUMMARY"] },
  { id: "monitoring", title: "Monitoring", kinds: ["MONITORING_STARTED", "MONITORING_STOPPED", "MONITORING_DEGRADED",
    "MONITORING_RECOVERED", "CANDLE_MISSED", "BROKER_DATA_STALE", "AGENT_NOT_REPORTING", "SESSION_EXPIRED",
    "TERMINAL_DISCONNECTED", "TERMINAL_RECOVERED"] },
  { id: "execution", title: "Execution", kinds: ["EXECUTION_FILLED", "EXECUTION_REJECTED", "EXECUTION_UNCERTAIN",
    "AUTO_TRADING_STARTED", "AUTO_TRADING_STOPPED",
    "POSITION_CLOSED_TARGET", "POSITION_CLOSED_STOP", "POSITION_CLOSED_OTHER"] },
  { id: "risk", title: "Risk and safety", kinds: ["RISK_LIMIT_REACHED", "DAILY_TRADES_REACHED",
    "MAX_POSITIONS_REACHED", "TP_COOLDOWN", "KILL_SWITCH_ENGAGED"] },
];

// What each condition is, and what would clear it.
const GATES: Record<string, { title: string; blocked: string }> = {
  ENGINE_AUTHORIZED: { title: "Engine send authorization",
    blocked: "Disabled. Sending requires separate, owner-approved controlled UAT." },
  NATIVE_GRANT: { title: "Send permission from the Victory AI app",
    blocked: "Not active for this account. The owner must grant it in Victory AI Smart Alerts on the configured host." },
  DEVICE_PAIRED: { title: "MetaQuotes ID configured", blocked: "Enter the MetaQuotes ID from the MT5 app on your phone." },
  HOST_BOUND: { title: "Bound host", blocked: "Register one host in Accounts & Hosts, then configure the ID again." },
  HOST_REPORTING: { title: "Host reporting", blocked: "The bound host is not reporting." },
  HANDSET_VERIFIED: { title: "Phone receipt", blocked: "Not verified. Only a test message may be sent first." },
  HOST_AUTHORIZED: { title: "Host send authorization", blocked: "Not reported or disabled. Configure it using the guide in Victory AI." },
  HOST_ID_HELD: { title: "Host holds the ID for this device", blocked: "Provided by the Victory AI app when send permission is active. The test button becomes available after the host reports." },
  EA_READY: { title: "Notification EA and terminal push permission", blocked: "Enabled by the Victory AI EA when send permission is active; terminal push (Tools, Options, Notifications) must be enabled." },
};

const PAGE = 20;

export function Alerts({ alerts, agents = [], busy, act, mobileId, setMobileId, onMobile }: {
  alerts: Dashboard["alerts"]; agents?: Dashboard["agents"]; busy: boolean; act: Act;
  mobileId: string; setMobileId: (value: string) => void; onMobile: (enabled: boolean, agentId?: string) => void;
}) {
  const [group, setGroup] = useState("all");
  const [frame, setFrame] = useState("all");
  const [state, setState] = useState("all");
  const [shown, setShown] = useState(PAGE);
  const [host, setHost] = useState("");
  const [ask, setAsk] = useState<"test" | "revoke" | null>(null);
  const [ownerPassword, setOwnerPassword] = useState("");
  const [mobileMinutes, setMobileMinutes] = useState(30);
  const [mobileQuota, setMobileQuota] = useState(5);
  const [mobileKinds, setMobileKinds] = useState<string[]>([]);
  const [besideDemo, setBesideDemo] = useState(false);

  const readiness = alerts.readiness;
  const paired = !!alerts.mobile?.enabled;
  const hosts = agents.filter((agent) => agent.state !== "REVOKED");
  const unread = alerts.summary.unread ?? 0;
  const kinds = GROUPS.find((item) => item.id === group)?.kinds as readonly string[] | undefined;
  const rows = alerts.recent.filter((alert) =>
    (!kinds || kinds.includes(alert.kind))
    && (frame === "all" || alert.context?.timeframe === frame)
    && (state === "all" || (state === "unread" ? !alert.read_utc : alert.severity !== "INFO")));
  const test = alerts.last_test;
  const windows = alerts.windows;
  const eligibleKinds = alerts.opted_in.filter((kind) => kind !== "NO_TRADE_SUMMARY");
  const ownerMobile = (action: "START_TEST" | "START_ALERTS" | "REVOKE") => {
    if (!window.confirm(action === "REVOKE"
      ? "Revoke this account's notification grant now? An in-flight terminal message cannot be recalled."
      : `Authorize ${action === "START_TEST" ? "one test message" : `up to ${mobileQuota} selected alerts`} for this account? No message is queued by this action.`)) return;
    act("alerts-windows-session", {
      action, review_id: windows?.policy?.review_id ?? "", password: ownerPassword,
      confirmation: action.replaceAll("_", " "), minutes: mobileMinutes,
      messages: mobileQuota, kinds: action === "START_ALERTS" ? mobileKinds : [],
      beside_demo: action === "START_ALERTS" && besideDemo,
    });
    setOwnerPassword("");
  };
  // A filter change starts from the first page of its own result.
  const filter = (set: (value: string) => void) => (value: string) => { set(value); setShown(PAGE); };

  return (
    <div className="grid min-w-0 gap-4 lg:grid-cols-2">
      <div className="lg:col-span-2"><Note>
        <strong className="text-foreground">{label(alerts.delivery.state)}.</strong> {text(alerts.delivery.detail)}
        {" "}Alert types that are not enabled are not recorded.
      </Note></div>
      <Panel title="Recorded alert types" icon={<Bell size={18} />}
        aside={<Badge>{alerts.opted_in.length} of {ALERT_KINDS.length} active</Badge>}>
        <div className="grid gap-5">
          <fieldset>
            <legend className="mb-1 text-xs font-semibold text-secondary-foreground">Timeframe</legend>
            <div className="flex flex-wrap gap-x-6">
              {(["M15", "H1"] as Timeframe[]).map((item) => {
                const on = alerts.timeframes?.[item] ?? true;
                return (
                  <label key={item} className="flex min-h-11 cursor-pointer items-center gap-3 text-sm">
                    <input type="checkbox" className="size-5 shrink-0 accent-primary" checked={on} disabled={busy}
                      onChange={() => act("alerts-timeframe", { timeframe: item, enabled: !on },
                        `${item} alerts ${on ? "disabled" : "enabled"}. Monitoring is unchanged.`)} />
                    {`${item} alerts`}
                  </label>
                );
              })}
            </div>
          </fieldset>
          {GROUPS.map((item) => (
            <fieldset key={item.id}>
              <legend className="mb-1 text-xs font-semibold text-secondary-foreground">{item.title}</legend>
              {item.kinds.map((kind) => {
                const on = alerts.opted_in.includes(kind);
                const proposed = alerts.proposed?.includes(kind) ?? false;
                return (
                  <label key={kind} className="flex min-h-11 cursor-pointer items-center gap-3 border-b border-border text-sm">
                    <span className="flex-1">{label(kind)}{proposed && <span className="block text-xs text-secondary-foreground">Unavailable: the contract does not apply</span>}</span>
                    <input type="checkbox" className="size-5 shrink-0 accent-primary" checked={on} disabled={busy || proposed}
                      onChange={() => act("alerts-opt", { kind, enabled: !on },
                        `Recording of "${label(kind)}" ${on ? "disabled" : "enabled"}.`)} />
                  </label>
                );
              })}
              {item.id === "signal" && <p className="mt-2 text-xs text-secondary-foreground">
                Eligible signals require a Verified decision. Broker observations are for monitoring
                only; they do not authorize execution. NO_TRADE summaries stay in the app.
              </p>}
            </fieldset>
          ))}
        </div>
      </Panel>
      <div className="flex min-w-0 flex-col gap-4">
        <Panel title="MT5 Mobile" icon={<Smartphone size={18} />}
          aside={<Badge kind={readiness?.state === "READY" ? "good" : "flat"}>
            {readiness?.state === "READY" ? "Ready" : readiness?.handset_verified_at ? "Phone verified, sending disabled"
              : paired ? "ID saved, phone unverified" : "Not configured"}</Badge>}>
          <ol className="mb-3 list-none space-y-1 p-0 text-sm" aria-label="MT5 Mobile status">
            <li>1. MetaQuotes ID: {paired ? `saved (••••${alerts.mobile?.id_suffix ?? ""})` : "pending"}</li>
            <li>2. Phone receipt: {readiness?.handset_verified_at ? `confirmed ${wib(readiness.handset_verified_at)} WIB` : "pending"}</li>
            <li>3. Send permission: {alerts.authorization?.current ? `until ${wib(alerts.authorization.valid_until_utc)} WIB` : "none"}</li>
          </ol>
          <p className="text-sm text-secondary-foreground">
            Configure a MetaQuotes ID for this broker account. The same ID may be used on other accounts, or you may use another phone ID; pairing and permission remain separate for each account. Sending stays disabled until approval and a device receipt test.
          </p>
          {alerts.mobile?.id_suffix && <p className="mt-2 text-sm">Saved ID: ••••{alerts.mobile.id_suffix}
            {readiness?.host && ` · host ${readiness.host}`}</p>}
          <div className="mt-3 grid gap-3">
            <Field label="MetaQuotes ID">
              <input type="password" autoComplete="off" value={mobileId} className={input} onChange={(event) => setMobileId(event.target.value)} />
            </Field>
            {hosts.length > 1 && <Select label="Bound host" value={host} onChange={setHost}
              options={[{ value: "", label: "Select host" }, ...hosts.map((item) => ({ value: item.agent_id, label: item.label }))]} />}
          </div>
          <div className="mt-3 flex flex-wrap gap-2">
            <button type="button" className={secondary} disabled={busy || mobileId.length < 6 || (hosts.length > 1 && !host)}
              onClick={() => onMobile(true, host || undefined)}>Save ID</button>
            <button type="button" className={secondary} disabled={busy || !paired} onClick={() => setAsk("revoke")}>Remove ID</button>
          </div>
        </Panel>
        {readiness && <Panel title="Send readiness" icon={<Send size={18} />}
          aside={<Badge kind={readiness.state === "READY" ? "good" : "warn"}>
            {readiness.state === "READY" ? "Ready" : readiness.state === "DISABLED" ? "Disabled" : "Not ready"}</Badge>}>
          <ul className="m-0 list-none divide-y divide-border p-0 text-sm">
            {readiness.gates.map((gate) => (
              <li key={gate.code} className="flex flex-wrap items-start justify-between gap-2 py-2 first:pt-0">
                <span className="min-w-0 flex-1">
                  <span className="block font-medium">{GATES[gate.code]?.title ?? gate.code}</span>
                  {gate.state !== "PASS" && <span className="block text-xs text-secondary-foreground">{GATES[gate.code]?.blocked}</span>}
                </span>
                <Badge kind={gate.state === "PASS" ? "good" : gate.state === "BLOCK" ? "warn" : "flat"}>
                  {gate.state === "PASS" ? "Met" : gate.state === "BLOCK" ? "Pending" : "Unknown"}</Badge>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-sm">Send permission: {alerts.authorization?.current
            ? `${alerts.authorization.scope === "MOBILE_ALERTS_BOUNDED" ? `up to ${alerts.authorization.max_messages} alerts` : "one test message"}, until ${wib(alerts.authorization.valid_until_utc)} WIB`
            : "none. Permission requires explicit owner authorization"}.</p>
          {test && <p className="mt-3 text-sm">Last test {wib(test.created_utc)} WIB: {label(test.state)}{test.current_pairing ? "" : " (previous device)"}.</p>}
          <div className="mt-3 flex flex-wrap gap-2">
            <button type="button" className={secondary} disabled={busy || !readiness.can_test} aria-describedby="mobile-test-note"
              onClick={() => setAsk("test")}>Send test message</button>
            {test?.state === "TERMINAL_ACCEPTED_UNVERIFIED" && test.current_pairing && <button type="button" className={secondary} disabled={busy}
              onClick={() => act("alerts-mobile-confirm", { alert_id: test.alert_id }, "Phone receipt recorded.")}>
              The test message appeared on my phone</button>}
          </div>
          <p id="mobile-test-note" className="mt-2 text-xs text-secondary-foreground">
            {readiness.can_test
              ? "The test message contains no account or order data. Terminal acceptance does not prove phone delivery."
              : "A test message cannot be sent until the above conditions are met. No message leaves this host, and one-message permission is not consumed."}
          </p>
        </Panel>}
        {windows && <Panel title="Windows notification authorization" icon={<Smartphone size={18} />}>
          <p className="text-sm">Capability review: {windows.policy
            ? <><code>{windows.policy.review_id}</code> · {windows.policy.used ? "used" : "unused"} · valid until {wib(windows.policy.valid_until_utc)} WIB</>
            : "none"}. Current grant: {windows.session
              ? `${windows.session.scope} · until ${wib(windows.session.deadline_utc)} WIB` : "off"}.</p>
          <p className="mt-2 text-xs text-secondary-foreground">IT must prepare the separate reviewed notification build while stopped. Start a monitoring session first. Pair the ID above, then the owner enters that same ID privately on the Windows host. This grant does not authorize trading.</p>
          <Field label="Owner password">
            <input type="password" autoComplete="current-password" className={input} value={ownerPassword}
              onChange={(event) => setOwnerPassword(event.target.value)} />
          </Field>
          <div className="mt-3 flex flex-wrap gap-2">
            <button type="button" className={secondary} disabled={busy || !ownerPassword || !!windows.session}
              onClick={() => {
                if (!window.confirm("Create a separate, one-day notification capability review for this bound Demo account? No sending is enabled.")) return;
                act("alerts-windows-authorize", { password: ownerPassword, confirmation: "AUTHORIZE NOTIFICATIONS" });
                setOwnerPassword("");
              }}>Authorize capability review</button>
            <button type="button" className={secondary} disabled={busy || !ownerPassword || !windows.policy || windows.policy.used || !!windows.session}
              onClick={() => ownerMobile("START_TEST")}>Grant one test</button>
            <button type="button" className={secondary} disabled={busy || !ownerPassword || !windows.policy || windows.policy.used || !!windows.session || !mobileKinds.length}
              onClick={() => ownerMobile("START_ALERTS")}>Grant bounded alerts</button>
            <button type="button" className={secondary} disabled={busy || !windows.session}
              onClick={() => ownerMobile("REVOKE")}>Revoke notifications</button>
          </div>
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            <Field label="Grant minutes (test: at most 30; alerts: at most 1,440)">
              <input type="number" min="1" max="1440" className={input} value={mobileMinutes}
                onChange={(event) => setMobileMinutes(Number(event.target.value))} />
            </Field>
            <Field label="Maximum alerts (1–50)">
              <input type="number" min="1" max="50" className={input} value={mobileQuota}
                onChange={(event) => setMobileQuota(Number(event.target.value))} />
            </Field>
          </div>
          <fieldset className="mt-3 text-sm"><legend className="font-medium">Kinds permitted for bounded delivery</legend>
            {eligibleKinds.map((kind) => <label key={kind} className="flex items-center gap-2 py-1">
              <input type="checkbox" checked={mobileKinds.includes(kind)} onChange={(event) => setMobileKinds((old) =>
                event.target.checked ? [...old, kind] : old.filter((value) => value !== kind))} />{label(kind)}
            </label>)}
          </fieldset>
          <label className="mt-2 flex items-center gap-2 text-sm"><input type="checkbox" checked={besideDemo}
            onChange={(event) => setBesideDemo(event.target.checked)} />Allow bounded alerts during this account&apos;s Demo session</label>
        </Panel>}
      </div>
      <Panel className="lg:col-span-2" title="Recent alerts" icon={<Inbox size={18} />}
        aside={<Badge kind={unread ? "warn" : "flat"}>{unread} unread</Badge>}>
        <div className="mb-4 grid gap-3 sm:grid-cols-3">
          <Select label="Category" value={group} onChange={filter(setGroup)}
            options={[{ value: "all", label: "All" }, ...GROUPS.map((item) => ({ value: item.id, label: item.title }))]} />
          <Select label="Alert timeframe" value={frame} onChange={filter(setFrame)}
            options={[{ value: "all", label: "All" }, { value: "M15", label: "M15" }, { value: "H1", label: "H1" }]} />
          <Select label="Alert status" value={state} onChange={filter(setState)}
            options={[{ value: "all", label: "All" }, { value: "unread", label: "Unread" }, { value: "important", label: "Warning & critical" }]} />
        </div>
        <button type="button" className={`${secondary} mb-3`} disabled={busy || !unread}
          onClick={() => act("alerts-read", { read: true }, "All alerts marked read.")}>Mark all read</button>
        <ul className="m-0 list-none divide-y divide-border p-0 text-sm">
          {rows.slice(0, shown).map((alert) => (
            <li key={alert.id} className="py-3 first:pt-0">
              <div className="flex flex-wrap items-center gap-2">
                <Badge kind={alert.severity === "CRITICAL" ? "bad" : alert.severity === "INFO" ? "flat" : "warn"}>{label(alert.severity)}</Badge>
                {alert.context?.evidence && <Badge>{label(alert.context.evidence)}</Badge>}
                <span className={`min-w-0 break-words ${alert.read_utc ? "" : "font-semibold"}`}>{label(alert.kind)}</span>
                {!alert.read_utc && <span className="text-xs text-primary">New</span>}
              </div>
              <p className="mt-1 break-words" lang="en">{alert.subject}</p>
              <p className="mt-1 break-words text-secondary-foreground" lang="en">{alert.detail}</p>
              <div className="mt-1 flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs text-secondary-foreground">{wib(alert.context?.occurred_utc ?? alert.created_utc)} WIB · {label(alert.delivery)}
                  {alert.mobile_state ? ` · Phone: ${label(alert.mobile_state)}` : ""}{alert.last_error ? ` · ${alert.last_error}` : ""}</p>
                <button type="button" className={`min-h-11 cursor-pointer rounded-md border-0 bg-transparent px-2 text-xs text-foreground underline disabled:opacity-45 ${focusRing}`} disabled={busy}
                  aria-label={`${alert.read_utc ? "Mark unread" : "Mark read"}: ${label(alert.kind)}`}
                  onClick={() => act("alerts-read", { ids: [alert.id], read: !alert.read_utc })}>
                  {alert.read_utc ? "Mark unread" : "Mark read"}</button>
              </div>
            </li>
          ))}
          {rows.length === 0 && <li className="text-secondary-foreground">{alerts.recent.length === 0
            ? "No alerts yet. Enable the alert types you want to record."
            : "No alerts match the filters."}</li>}
        </ul>
        {rows.length > shown && <button type="button" className={`${secondary} mt-3`} onClick={() => setShown(shown + PAGE)}>
          Show more</button>}
        <p className="mt-3 text-xs text-secondary-foreground">Up to 100 recent alerts; retained for 30 days.</p>
      </Panel>
      {ask === "test" && <Confirm title="Send one test message?" action="Send test message" onCancel={() => setAsk(null)}
        onConfirm={() => { setAsk(null); act("alerts-mobile-test", {}, "Test message queued. Awaiting the terminal result."); }}>
        <p>One message without account or order data will be handed to the bound terminal. This permission covers one message only.</p></Confirm>}
      {ask === "revoke" && <Confirm title="Remove MetaQuotes ID?" action="Remove" onCancel={() => setAsk(null)}
        onConfirm={() => { setAsk(null); onMobile(false); }}>
        <p>Messages still held are cancelled and receipt evidence is invalidated. Messages already handed to the terminal cannot be recalled; their results remain recorded. In-app alert history is preserved.</p></Confirm>}
    </div>
  );
}
