"use client";

import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { LogOut, OctagonX, RefreshCw } from "lucide-react";
import { PageHeader } from "../../components/ui/PageHeader";
import { Badge, Card, control } from "../gold/ui";
import type { Dashboard } from "./types";
import { Alerts } from "./workspace/Alerts";
import { AutoTrading, Smoke, type SmokePreview } from "./workspace/AutoTrading";
import { accountName, BrokerAccounts } from "./workspace/BrokerAccounts";
import { badge } from "./workspace/labels";
import { Monitoring } from "./workspace/Monitoring";
import { Overview, type TabId } from "./workspace/Overview";
import { danger, secondary, Tabs } from "./workspace/parts";
import { Performance } from "./workspace/Performance";
import { ExecutionBadge } from "./workspace/Risk";

const TABS: { id: TabId; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "monitoring", label: "Monitoring" },
  { id: "auto-trading", label: "Auto Trading" },
  { id: "kinerja", label: "Performance" },
  { id: "peringatan", label: "Smart Alerts" },
];

// Every message names what the account holder can do about it, and none of
// them implies anything was verified.
function failure(status: number, detail: string): string {
  if (detail) return detail;
  if (status === 401) return "Sign in to continue";
  if (status === 403) return "This environment refused the request";
  if (status === 404) return "The account platform is unavailable in this environment";
  if (status === 409) return "This change conflicts with the current account state";
  if (status === 422) return "Settings rejected because they are inconsistent";
  if (status === 429) return "Request limit reached; try again shortly";
  if (status === 503) return "Engine unavailable; start it and try again";
  return "Request refused";
}

class Refused extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

// The account the page is showing, sent with every write: another tab may have switched.
let shownAccount: string | undefined;

async function call<T>(action: string, body?: unknown): Promise<T> {
  const answer = await fetch(`/api/platform/${action}`, {
    method: body === undefined ? "GET" : "POST",
    cache: "no-store",
    ...(body === undefined
      ? {}
      : { headers: { "Content-Type": "application/json", ...(shownAccount ? { "X-VSignal-Account": shownAccount } : {}) },
        body: JSON.stringify(body) }),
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

export function AccountConsole({ accountOnly = false }: { accountOnly?: boolean }) {
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [signedIn, setSignedIn] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [tab, setTab] = useState<TabId>("overview");
  const [enrollment, setEnrollment] = useState("");
  const [mobileId, setMobileId] = useState("");
  const [smokePreview, setSmokePreview] = useState<SmokePreview | null>(null);

  const actions = useRef(0);
  const run = useCallback(async (work: () => Promise<void>) => {
    actions.current += 1;
    setBusy(true);
    setError("");
    try {
      await work();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Request refused");
      if (cause instanceof Refused && cause.status === 401) {
        setSignedIn(false);
        setDashboard(null);
        setSmokePreview(null);
      }
    } finally {
      setBusy(false);
    }
  }, []);

  const refresh = useCallback(async () => {
    const next = await call<Dashboard>("dashboard");
    setDashboard(next);
    setSignedIn(true);
    setSmokePreview(null);
  }, []);

  // Records what happened since the last pass; a read of the page alone records nothing.
  const observe = useCallback(() => {
    const started = actions.current;
    // An answer overtaken by the owner's own action is older than what that action returned.
    void call<Dashboard>("alerts-refresh", {})
      .then((next) => { if (actions.current === started) setDashboard(next); })
      .catch((cause) => {
        // Another tab selected another account: show that one instead of going quietly stale.
        if (cause instanceof Refused && cause.status === 409) void refresh().catch(() => {});
      });
  }, [refresh]);

  useEffect(() => {
    if (!smokePreview) return;
    const remaining = Date.parse(smokePreview.approval_expires_no_later_than_utc) - Date.now();
    const timer = window.setTimeout(() => setSmokePreview(null), Math.max(0, remaining));
    return () => window.clearTimeout(timer);
  }, [smokePreview]);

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
          // A refresh or deep link returns to the same tab.
          const hash = window.location.hash.slice(1);
          const found = TABS.find((item) => item.id === hash);
          if (found) setTab(found.id);
        }
      } catch {
        if (!cancelled) setSignedIn(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!signedIn || !dashboard || (!dashboard.execution.settings.auto_execute
      && !Object.values(dashboard.monitoring).some((item) => item.enabled))) return;
    const timer = window.setInterval(observe, 15_000);
    return () => window.clearInterval(timer);
  }, [observe, signedIn, dashboard?.monitoring.M15.enabled, dashboard?.monitoring.H1.enabled,
    dashboard?.execution.settings.auto_execute]);

  // A link into a page that is already open, and a page that was hidden, show what is true now.
  useEffect(() => {
    if (!signedIn) return;
    const follow = () => {
      const found = TABS.find((item) => item.id === window.location.hash.slice(1));
      if (found) setTab(found.id);
    };
    const shown = () => { if (document.visibilityState === "visible") observe(); };
    window.addEventListener("hashchange", follow);
    document.addEventListener("visibilitychange", shown);
    const timer = window.setInterval(shown, 30_000);
    return () => {
      window.removeEventListener("hashchange", follow);
      document.removeEventListener("visibilitychange", shown);
      window.clearInterval(timer);
    };
  }, [signedIn, observe]);

  // Follows what is on screen, so a write always names the account the owner was looking at.
  useEffect(() => { shownAccount = dashboard?.account_id; }, [dashboard?.account_id]);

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
      <div className="gm p-4">
        <p role="status" className="text-sm text-secondary-foreground">Loading account…</p>
      </div>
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

  const execution = dashboard.execution;
  const shown = dashboard.broker_accounts?.find((item) => item.active);
  const go = (next: TabId) => {
    setTab(next);
    window.history.replaceState(null, "", `#${next}`);
    window.scrollTo?.({ top: 0 });
    if (next === "peringatan") observe();
  };
  const panel = (id: TabId, content: React.ReactNode) => (
    // Every panel stays mounted: leaving a tab must not discard edits in progress.
    <div role="tabpanel" id={`gold-panel-${id}`} aria-labelledby={`gold-tab-${id}`} hidden={tab !== id}
      tabIndex={0} className="min-w-0 rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
      {content}
    </div>
  );
  const session = <>
    <button type="button" className={`${secondary} !px-3`} disabled={busy} aria-label="Refresh" onClick={() => void run(refresh)}>
      <RefreshCw size={16} aria-hidden="true" /><span className="max-xl:hidden">Refresh</span></button>
    <button type="button" className={`${secondary} !px-3`} disabled={busy} aria-label="Sign out"
      onClick={() => void act("logout", {}, "Session ended.")}><LogOut size={16} aria-hidden="true" /><span className="max-xl:hidden">Sign out</span></button>
  </>;

  const messages = <>
    {error && <p role="alert" className="rounded-lg border border-negative bg-[#2a1517] p-3 text-sm">{error}</p>}
    {notice && !error && <p role="status" className="rounded-lg border border-positive/40 bg-muted p-3 text-sm">{notice}</p>}
  </>;

  return (
    <div className="gm flex min-w-0 flex-col gap-4 [&>:first-child]:mb-0 lg:[&>:first-child]:mb-2">
      <PageHeader
        title={accountOnly ? "Victory AI Account" : "Gold Monitor"}
        lead={accountOnly ? `Signed in as ${dashboard.email}. Manage host access here.`
          : ["XAU/USD · M15 and H1", ...(shown ? [accountName(shown)] : [])].join(" · ")}
        action={<div className="flex flex-wrap items-center gap-2">
          {!accountOnly && <>
            <ExecutionBadge execution={execution} />
          </>}
          <Link href={accountOnly ? "/gold" : "/account"} className={`${secondary} !px-3 ${accountOnly ? "" : "max-xl:hidden"}`}>{accountOnly ? "Gold Monitor" : "Account & Host"}</Link>
          {session}
        </div>}
      />
      {dashboard.synthetic_deployment && (
        <p className="rounded-lg border border-warning/40 bg-warning/10 p-3 text-sm text-amber-100">
          <strong>Synthetic environment.</strong> Market data and approvals here are for simulation only.
          No live market observation or broker order is sent.
        </p>
      )}
      {accountOnly && messages}

      {!accountOnly && <Fragment key={dashboard.account_id}>
        {/* Stays on screen on every tab, so the emergency control is never scrolled away. */}
        <div className="sticky top-14 z-20 -mx-4 flex flex-col gap-2 bg-background px-4 py-2 lg:top-0 lg:-mx-2 lg:px-2">
          <div className="flex min-w-0 items-center gap-2">
            <Tabs label="Gold Monitor sections" prefix="gold" items={TABS} value={tab} onChange={go} className="flex-1" />
            {execution.kill_switch
              ? <Badge kind="bad">Emergency stop active</Badge>
              : <button type="button" className={`${danger} !min-h-13 shrink-0 !px-2.5`} disabled={busy} aria-label="Engage emergency stop"
                onClick={() => void act("exec-kill", { engaged: true },
                  "Emergency stop engaged. No new entries; open positions are not closed.")}>
                <OctagonX size={16} aria-hidden="true" /><span className="max-xl:hidden">Emergency stop</span><span className="xl:hidden">Emergency</span></button>}
          </div>
          {messages}
        </div>
        {panel("overview", <>
          <BrokerAccounts dashboard={dashboard} busy={busy} act={act} />
          <Overview dashboard={dashboard} go={go} />
        </>)}
        {panel("monitoring", <Monitoring dashboard={dashboard} busy={busy} act={act} />)}
        {panel("auto-trading", <AutoTrading dashboard={dashboard} busy={busy} act={act} post={call}>
          {!dashboard.synthetic_deployment && <Smoke connected={execution.connection.kind === "MT5_LOCAL"} busy={busy}
            preview={smokePreview} onPreview={() => void run(async () => {
              setSmokePreview(null);
              setSmokePreview(await call<SmokePreview>("demo-smoke-preview", { side: "BUY" }));
              setNotice("Preview read. No order or sending approval has been made.");
            })} />}
        </AutoTrading>)}
        {panel("kinerja", <Performance dashboard={dashboard} />)}
        {panel("peringatan", <Alerts alerts={dashboard.alerts} agents={dashboard.agents} busy={busy} act={act}
          mobileId={mobileId} setMobileId={setMobileId}
          onMobile={(enabled, agentId) => void run(async () => {
            await call("alerts-mobile", enabled
              ? { enabled, metaquotes_id: mobileId, ...(agentId ? { agent_id: agentId } : {}) } : { enabled });
            setMobileId("");
            await refresh();
            setNotice(enabled ? "MT5 Mobile configured. Sending remains disabled." : "MT5 Mobile disabled and ID removed.");
          })} />)}
      </Fragment>}

      {accountOnly && <Card
        title="Hosts for this account"
        aside={<Badge kind={dashboard.agents.some((a) => a.state === "LIVE") ? "good" : "warn"}>
          {dashboard.agents.filter((a) => a.state === "LIVE").length} reporting
        </Badge>}
      >
        <p className="text-sm text-secondary-foreground">
          Monitoring runs on your host even when this page is closed. Enroll the host once;
          access is bound to that device and can be revoked here.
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
                setNotice("One-time code issued; valid for 15 minutes.");
                await refresh();
              })
            }
          >
            Enroll host
          </button>
        </div>
        {enrollment && (
          <div className="mt-3 rounded-md border border-border bg-muted p-3 text-sm">
            <p className="font-semibold">Usually unnecessary: Victory AI connects this Mac when the first session starts. For another host:</p>
            <pre className="mt-2 overflow-x-auto whitespace-pre-wrap break-all text-xs">
{`python -m mt5.vsignal_agent enroll --code ${enrollment}`}
            </pre>
            <p className="mt-2 text-xs text-secondary-foreground">
              The code can be used once. The agent token appears on your host and does not pass through this page.
            </p>
          </div>
        )}
        <ul className="mt-3 divide-y divide-border text-sm">
          {dashboard.agents.map((agent) => (
            <li key={agent.agent_id} className="flex flex-wrap items-center gap-3 py-2">
              <Badge kind={badge(agent.state)}>{agent.state}</Badge>
              <span className="font-medium">{agent.label}</span>
              <span className="text-xs text-secondary-foreground">
                host {agent.device}… · last seen {agent.last_seen_utc ?? "never"}
                {agent.last_status ? ` · ${agent.last_status}` : ""}
              </span>
              {agent.state === "NOT_REPORTING" && <span className="text-xs text-amber-200">{agent.last_seen_utc ? "Not reporting for over five minutes; check the agent process and host connection." : "Never reported; start the agent on the host."}</span>}
              {agent.state !== "REVOKED" && (
                <button
                  type="button"
                  className={`${control} ml-auto border border-border`}
                  disabled={busy}
                  onClick={() =>
                    void act(
                      "agents-revoke",
                      { agent_id: agent.agent_id },
                      "Host access revoked.",
                    )
                  }
                >
                  Revoke access
                </button>
              )}
            </li>
          ))}
          {dashboard.agents.length === 0 && (
            <li className="py-2 text-secondary-foreground">No host is enrolled.</li>
          )}
        </ul>
      </Card>}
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
      onDone(mode === "register" ? "Account created and session started." : "Signed in.");
    } catch (cause) {
      onError(cause instanceof Error ? cause.message : "Sign-in attempt refused");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="gm mx-auto max-w-md p-4">
      <Image src="/brand/victory-ai-logo.png" alt="" width={227} height={40} priority unoptimized
        className="mb-4 h-10 w-auto" />
      <PageHeader
        title="Victory AI"
        lead="Sign in to access your account, hosts, settings, and journal."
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
            <span className="text-xs text-secondary-foreground">At least 12 characters.</span>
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
          {mode === "login" ? "Create an account" : "I already have an account"}
        </button>
      </form>
    </div>
  );
}
