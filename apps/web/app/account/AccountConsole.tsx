"use client";

import { Fragment, useCallback, useEffect, useRef, useState } from "react";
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
  { id: "kinerja", label: "Kinerja" },
  { id: "peringatan", label: "Peringatan Pintar" },
];

// Every message names what the account holder can do about it, and none of
// them implies anything was verified.
function failure(status: number, detail: string): string {
  if (detail) return detail;
  if (status === 401) return "Masuk untuk melanjutkan";
  if (status === 403) return "Lingkungan ini menolak permintaan";
  if (status === 404) return "Platform akun tidak aktif di lingkungan ini";
  if (status === 409) return "Perubahan bertentangan dengan status akun saat ini";
  if (status === 422) return "Pengaturan ditolak karena tidak konsisten";
  if (status === 429) return "Batas permintaan tercapai; coba lagi sebentar lagi";
  if (status === 503) return "Mesin tidak tersedia; jalankan lalu coba lagi";
  return "Permintaan ditolak";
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
      setError(cause instanceof Error ? cause.message : "Permintaan ditolak");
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
        <p role="status" className="text-sm text-secondary-foreground">Memuat akun…</p>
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
    <button type="button" className={`${secondary} !px-3`} disabled={busy} aria-label="Muat ulang" onClick={() => void run(refresh)}>
      <RefreshCw size={16} aria-hidden="true" /><span className="max-xl:hidden">Muat ulang</span></button>
    <button type="button" className={`${secondary} !px-3`} disabled={busy} aria-label="Keluar"
      onClick={() => void act("logout", {}, "Sesi diakhiri.")}><LogOut size={16} aria-hidden="true" /><span className="max-xl:hidden">Keluar</span></button>
  </>;

  const messages = <>
    {error && <p role="alert" className="rounded-lg border border-negative bg-[#2a1517] p-3 text-sm">{error}</p>}
    {notice && !error && <p role="status" className="rounded-lg border border-positive/40 bg-muted p-3 text-sm">{notice}</p>}
  </>;

  return (
    <div className="gm flex min-w-0 flex-col gap-4 [&>:first-child]:mb-0 lg:[&>:first-child]:mb-2">
      <PageHeader
        title={accountOnly ? "Akun Victory AI" : "Gold Monitor"}
        lead={accountOnly ? `Masuk sebagai ${dashboard.email}. Kelola akses host di sini.`
          : ["XAU/USD · M15 dan H1", ...(shown ? [accountName(shown)] : [])].join(" · ")}
        action={<div className="flex flex-wrap items-center gap-2">
          {!accountOnly && <>
            <ExecutionBadge execution={execution} />
          </>}
          <Link href={accountOnly ? "/gold" : "/account"} className={`${secondary} !px-3 ${accountOnly ? "" : "max-xl:hidden"}`}>{accountOnly ? "Gold Monitor" : "Akun & Host"}</Link>
          {session}
        </div>}
      />
      {dashboard.synthetic_deployment && (
        <p className="rounded-lg border border-warning/40 bg-warning/10 p-3 text-sm text-amber-100">
          <strong>Lingkungan sintetis.</strong> Data pasar dan persetujuan di sini hanya untuk simulasi.
          Tidak ada pengamatan pasar nyata atau order yang dikirim ke broker.
        </p>
      )}
      {accountOnly && messages}

      {!accountOnly && <Fragment key={dashboard.account_id}>
        {/* Stays on screen on every tab, so the emergency control is never scrolled away. */}
        <div className="sticky top-14 z-20 -mx-4 flex flex-col gap-2 bg-background px-4 py-2 lg:top-0 lg:-mx-2 lg:px-2">
          <div className="flex min-w-0 items-center gap-2">
            <Tabs label="Bagian Gold Monitor" prefix="gold" items={TABS} value={tab} onChange={go} className="flex-1" />
            {execution.kill_switch
              ? <Badge kind="bad">Darurat aktif</Badge>
              : <button type="button" className={`${danger} !min-h-13 shrink-0 !px-2.5`} disabled={busy} aria-label="Aktifkan penghentian darurat"
                onClick={() => void act("exec-kill", { engaged: true },
                  "Penghentian darurat aktif. Tidak ada entri baru; posisi tidak ditutup.")}>
                <OctagonX size={16} aria-hidden="true" /><span className="max-xl:hidden">Penghentian darurat</span><span className="xl:hidden">Darurat</span></button>}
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
              setNotice("Pratinjau dibaca. Belum ada order atau persetujuan pengiriman.");
            })} />}
        </AutoTrading>)}
        {panel("kinerja", <Performance performance={dashboard.performance} />)}
        {panel("peringatan", <Alerts alerts={dashboard.alerts} agents={dashboard.agents} busy={busy} act={act}
          mobileId={mobileId} setMobileId={setMobileId}
          onMobile={(enabled, agentId) => void run(async () => {
            await call("alerts-mobile", enabled
              ? { enabled, metaquotes_id: mobileId, ...(agentId ? { agent_id: agentId } : {}) } : { enabled });
            setMobileId("");
            await refresh();
            setNotice(enabled ? "MT5 Mobile disiapkan. Pengiriman tetap nonaktif." : "MT5 Mobile dinonaktifkan dan ID dihapus.");
          })} />)}
      </Fragment>}

      {accountOnly && <Card
        title="Host akun ini"
        aside={<Badge kind={dashboard.agents.some((a) => a.state === "LIVE") ? "good" : "warn"}>
          {dashboard.agents.filter((a) => a.state === "LIVE").length} melapor
        </Badge>}
      >
        <p className="text-sm text-secondary-foreground">
          Pemantauan berjalan pada host Anda meski halaman ini ditutup. Daftarkan host sekali;
          aksesnya terikat pada perangkat tersebut dan dapat dicabut di sini.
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
                setNotice("Kode sekali pakai diterbitkan dan berlaku 15 menit.");
                await refresh();
              })
            }
          >
            Daftarkan host
          </button>
        </div>
        {enrollment && (
          <div className="mt-3 rounded-md border border-border bg-muted p-3 text-sm">
            <p className="font-semibold">Biasanya tidak diperlukan: Victory AI menghubungkan Mac ini saat sesi pertama dimulai. Untuk host lain:</p>
            <pre className="mt-2 overflow-x-auto whitespace-pre-wrap break-all text-xs">
{`python -m mt5.vsignal_agent enroll --code ${enrollment}`}
            </pre>
            <p className="mt-2 text-xs text-secondary-foreground">
              Kode hanya dapat digunakan sekali. Token agen muncul di host Anda dan tidak melewati halaman ini.
            </p>
          </div>
        )}
        <ul className="mt-3 divide-y divide-border text-sm">
          {dashboard.agents.map((agent) => (
            <li key={agent.agent_id} className="flex flex-wrap items-center gap-3 py-2">
              <Badge kind={badge(agent.state)}>{agent.state}</Badge>
              <span className="font-medium">{agent.label}</span>
              <span className="text-xs text-secondary-foreground">
                host {agent.device}… · terakhir terlihat {agent.last_seen_utc ?? "belum pernah"}
                {agent.last_status ? ` · ${agent.last_status}` : ""}
              </span>
              {agent.state === "NOT_REPORTING" && <span className="text-xs text-amber-200">{agent.last_seen_utc ? "Tidak melapor lebih dari 5 menit; periksa proses agen dan koneksi host." : "Belum pernah melapor; jalankan agen di host."}</span>}
              {agent.state !== "REVOKED" && (
                <button
                  type="button"
                  className={`${control} ml-auto border border-border`}
                  disabled={busy}
                  onClick={() =>
                    void act(
                      "agents-revoke",
                      { agent_id: agent.agent_id },
                      "Akses host dicabut.",
                    )
                  }
                >
                  Cabut akses
                </button>
              )}
            </li>
          ))}
          {dashboard.agents.length === 0 && (
            <li className="py-2 text-secondary-foreground">Belum ada host yang terdaftar.</li>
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
      onDone(mode === "register" ? "Akun dibuat dan sesi dimulai." : "Berhasil masuk.");
    } catch (cause) {
      onError(cause instanceof Error ? cause.message : "Upaya masuk ditolak");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="gm mx-auto max-w-md p-4">
      <PageHeader
        title="Victory AI"
        lead="Masuk ke akun, host, pengaturan, dan jurnal Anda."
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
          <span>Kata sandi</span>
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
            <span className="text-xs text-secondary-foreground">Minimal 12 karakter.</span>
          )}
        </label>
        <button
          type="submit"
          disabled={busy}
          className={`${control} border border-ring bg-muted font-semibold`}
        >
          {mode === "register" ? "Buat akun" : "Masuk"}
        </button>
        <button
          type="button"
          className={`${control} border border-border`}
          onClick={() => setMode(mode === "login" ? "register" : "login")}
        >
          {mode === "login" ? "Buat akun baru" : "Saya sudah punya akun"}
        </button>
      </form>
    </div>
  );
}
