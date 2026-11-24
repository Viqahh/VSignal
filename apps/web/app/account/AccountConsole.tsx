"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { PageHeader } from "../../components/ui/PageHeader";
import { Badge, Card, Tile, control } from "../gold/ui";
import {
  ALERT_KINDS, TIMEFRAMES, type Dashboard, type ExecSettings, type LotPreviewAnswer, type Timeframe,
  type TimeframeSettings,
} from "./types";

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
  READY: "flat", PAUSED: "warn", OFF: "flat", ARMED: "warn", EXPIRED: "bad",
  BLOCKED: "bad", REVOKED: "bad", MISMATCH: "bad", UNAVAILABLE: "bad", REJECTED: "bad",
  STOPPED: "flat",
};
const badge = (value: string | null | undefined) => BADGE_FOR[value ?? ""] ?? "flat";
const wib = (value: string | null | undefined) => value
  ? new Date(value).toLocaleString("id-ID", { timeZone: "Asia/Jakarta", dateStyle: "short", timeStyle: "short" })
  : "—";

type SmokePreview = {
  account_masked: string; server: string; symbol: string; side: "BUY" | "SELL";
  lot: string; entry_quote: string; sl: string; tp: string; commission: string;
  max_cash_loss: string; notional_exposure_usd: string; max_exposure_lots: string;
  approval_expires_no_later_than_utc: string; positions_total: number;
  pending_orders_total: number; reference_status: string; ready: boolean;
  risk_gates: { name: string; state: string; detail: string }[];
};

export function AccountConsole({ accountOnly = false }: { accountOnly?: boolean }) {
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [signedIn, setSignedIn] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [timeframe, setTimeframe] = useState<Timeframe>("M15");
  const [enrollment, setEnrollment] = useState("");
  const [mobileId, setMobileId] = useState("");
  const [smokePreview, setSmokePreview] = useState<SmokePreview | null>(null);

  const run = useCallback(async (work: () => Promise<void>) => {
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
    const timer = window.setInterval(() => {
      void call<Dashboard>("dashboard").then(setDashboard).catch(() => {});
    }, 15_000);
    return () => window.clearInterval(timer);
  }, [signedIn, dashboard?.monitoring.M15.enabled, dashboard?.monitoring.H1.enabled,
    dashboard?.execution.settings.auto_execute]);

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
        <p className="text-sm text-muted-foreground">Memuat akun…</p>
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
  const approvalRequired = monitoring.approval?.active !== true;
  const execution = dashboard.execution;

  return (
    <main className="mx-auto flex max-w-5xl flex-col gap-4 p-4">
      <PageHeader
        title={accountOnly ? "Akun VSignal" : "Ruang Kerja Emas"}
        lead={accountOnly ? `Masuk sebagai ${dashboard.email}. Kelola akses host di sini.` : "Pantau XAU/USD M15 dan H1, eksekusi simulasi, peringatan, dan kinerja dalam satu tempat."}
      />
      <nav aria-label="Navigasi ruang kerja" className="flex flex-wrap gap-2 text-sm">
        <Link href="/gold" aria-current={!accountOnly ? "page" : undefined} className={`${control} border ${!accountOnly ? "border-primary text-primary" : "border-border"}`}>Ruang Kerja Emas</Link>
        <Link href="/account" aria-current={accountOnly ? "page" : undefined} className={`${control} border ${accountOnly ? "border-primary text-primary" : "border-border"}`}>Akun &amp; Host</Link>
      </nav>
      {dashboard.synthetic_deployment && (
        <p className="rounded-md border border-amber-500 bg-amber-500/10 p-3 text-sm">
          <strong>Lingkungan sintetis.</strong> Data pasar dan persetujuan di sini hanya untuk simulasi.
          Tidak ada pengamatan pasar nyata atau order yang dikirim ke broker.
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
        {!accountOnly && <>
        <span className="text-sm text-secondary-foreground">Kerangka waktu</span>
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
        </>}
        <button
          type="button"
          className={`${control} ml-auto border border-border`}
          disabled={busy}
          onClick={() => void run(refresh)}
        >
          Muat ulang
        </button>
        <button
          type="button"
          className={`${control} border border-border`}
          disabled={busy}
          onClick={() => void act("logout", {}, "Sesi diakhiri.")}
        >
          Keluar
        </button>
      </div>

      {!accountOnly && <><Card
        title={`Pemantauan ${timeframe}`}
        aside={<Badge kind={badge(approvalRequired ? "BLOCKED" : monitoring.state)}>
          {approvalRequired ? "BLOCKED" : monitoring.state}
        </Badge>}
      >
        <p className="text-sm text-muted-foreground">
          {approvalRequired ? `Authorization required for ${timeframe}; monitoring is not active.` : monitoring.detail}
        </p>
        <p className="mt-2 text-sm text-muted-foreground">
          Host: {dashboard.agents.some((agent) => agent.state === "LIVE") ? "melapor" : "tidak melapor"}.
        </p>
        {monitoring.state === "DEGRADED" && <p role="status" className="mt-2 rounded-md border border-amber-500/50 bg-amber-500/10 p-3 text-sm">
          {monitoring.capture
            ? "Candle broker sudah diterima secara lokal. Pemetaan waktu broker dan pembanding belum diverifikasi; tidak ada keputusan atau entri otomatis."
            : dashboard.agents.some((agent) => agent.state === "LIVE")
            ? "Host saat ini melapor. Status ini berasal dari siklus verifikasi terakhir yang gagal; periksa waktu dan alasannya di riwayat. Verifikasi baru diperlukan sebelum entri otomatis."
            : "Tidak ada host yang melapor dalam 5 menit terakhir. Pemantauan tidak menerima pengamatan baru; periksa agen pada halaman Akun & Host."}
        </p>}
        {monitoring.capture && <p className="mt-3 text-sm text-muted-foreground">
          Candle selesai (waktu broker): {monitoring.capture.closed_open_server}. Tick: {monitoring.capture.tick_time_server}.
          Basis harga: {monitoring.capture.chart_price_basis ?? "belum diketahui"}. Spread: {monitoring.capture.spread}.
          Diterima host: {monitoring.capture.host_observed_after_utc ?? "belum diketahui"}.
          Kesegaran tick terhadap UTC: belum terverifikasi.
        </p>}
        <div className="mt-3 flex flex-wrap gap-2">
          {!dashboard.synthetic_deployment && <button
            type="button"
            className={`${control} border border-border`}
            disabled={busy || !monitoring.approval?.active}
            onClick={() => void act(`check-now?timeframe=${timeframe}`, {}, `${timeframe} diperiksa ulang.`)}
          >
            Periksa sekarang
          </button>}
          <button
            type="button"
            className={`${control} border border-border`}
            disabled={busy || monitoring.enabled || approvalRequired}
            onClick={() =>
              void act(
                "monitoring",
                { timeframe, enabled: true },
                `Pemantauan otomatis ${timeframe} aktif. Agen pada host Anda melakukan pengamatan.`,
              )
            }
          >
            Mulai pemantauan otomatis
          </button>
          <button
            type="button"
            className={`${control} border border-border`}
            disabled={busy || !monitoring.enabled}
            onClick={() =>
              void act(
                "monitoring",
                { timeframe, enabled: false },
                `Pemantauan otomatis ${timeframe} nonaktif.`,
              )
            }
          >
            Hentikan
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
                  `Persetujuan sintetis berlabel untuk ${timeframe} terpasang.`,
                )
              }
            >
              Pasang persetujuan sintetis
            </button>
          )}
        </div>
        <dl className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Tile
            label="Persetujuan"
            value={monitoring.approval?.active ? "Aktif" : "Tidak ada"}
            note={
              monitoring.approval?.approval_id
                ? `${monitoring.approval.approval_id}${
                    monitoring.approval.valid_until_utc
                      ? ` · berakhir ${new Date(monitoring.approval.valid_until_utc).toLocaleString("id-ID", { timeZone: "Asia/Jakarta", dateStyle: "short", timeStyle: "short" })} WIB`
                      : ""
                  }`
                : "Belum ada persetujuan untuk timeframe ini"
            }
            tone={monitoring.approval?.active ? "positive" : "warning"}
          />
          <Tile
            label="Keputusan terakhir"
            value={monitoring.decision?.direction ?? "—"}
            note={monitoring.decision?.reason ?? "Belum ada keputusan"}
          />
          <Tile
            label="Verifikasi"
            value={monitoring.decision?.verification ?? "—"}
            note={monitoring.decision?.bar_open_utc ?? "Belum ada candle"}
          />
          <Tile
            label={monitoring.capture ? "Data pembanding" : "Data pasar"}
            value={dashboard.market_data.provenance ?? dashboard.market_data.state}
            note={dashboard.market_data.detail ?? "Setiap keputusan mencatat asal data"}
            tone={dashboard.market_data.state === "AVAILABLE" ? undefined : "warning"}
          />
        </dl>
        {monitoring.cycles && monitoring.cycles.length > 0 && (
          <table className="mt-4 w-full text-left text-sm">
            <caption className="sr-only">Siklus pemantauan tercatat</caption>
            <thead className="text-xs uppercase tracking-wider text-secondary-foreground">
              <tr>
                <th scope="col" className="py-1">Candle</th>
                <th scope="col" className="py-1">Verifikasi</th>
                <th scope="col" className="py-1">Arah</th>
                <th scope="col" className="py-1">Alasan</th>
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
            Belum ada siklus yang tercatat untuk timeframe ini.
          </p>
        )}
      </Card></>}

      {accountOnly && <Card
        title="Host akun ini"
        aside={<Badge kind={dashboard.agents.some((a) => a.state === "LIVE") ? "good" : "warn"}>
          {dashboard.agents.filter((a) => a.state === "LIVE").length} melapor
        </Badge>}
      >
        <p className="text-sm text-muted-foreground">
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
            <p className="font-semibold">Jalankan di host Anda:</p>
            <pre className="mt-2 overflow-x-auto whitespace-pre-wrap break-all text-xs">
{`python -m mt5.vsignal_agent enroll --code ${enrollment}`}
            </pre>
            <p className="mt-2 text-xs text-muted-foreground">
              Kode hanya dapat digunakan sekali. Token agen muncul di host Anda dan tidak melewati halaman ini.
            </p>
          </div>
        )}
        <ul className="mt-3 divide-y divide-border text-sm">
          {dashboard.agents.map((agent) => (
            <li key={agent.agent_id} className="flex flex-wrap items-center gap-3 py-2">
              <Badge kind={badge(agent.state)}>{agent.state}</Badge>
              <span className="font-medium">{agent.label}</span>
              <span className="text-xs text-muted-foreground">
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
            <li className="py-2 text-muted-foreground">Belum ada host yang terdaftar.</li>
          )}
        </ul>
      </Card>}

      {!accountOnly && <><Card
        title="Entri otomatis"
        aside={<Badge kind={execution.status ? badge(execution.status.state)
          : execution.kill_switch ? "bad" : badge(execution.settings.mode)}>
          {execution.status?.state ?? (execution.kill_switch ? "KILL SWITCH" : execution.settings.mode)}
        </Badge>}
      >
        {execution.status && (
          <p className="mb-2 text-sm" aria-label="Status eksekusi">
            <strong>{execution.status.state}</strong> · {execution.settings.mode}
            {execution.kill_switch ? " · kill switch ON" : ""} — {execution.status.reason}
          </p>
        )}
        {execution.status?.send && (
          <p className="mb-2 text-xs text-amber-200" aria-label="Kesiapan kirim">
            {execution.status.send.path === "SIMULATED"
              ? "Simulasi: tidak ada order yang dikirim ke broker."
              : `Kesiapan kirim Demo: engine ${execution.status.send.engine_verified ? "terverifikasi" : "belum terverifikasi"}; host dan EA belum terverifikasi dari sini. ${execution.status.armed ? "Aktif (armed) bukan bukti order dapat terkirim." : ""}`}
          </p>
        )}
        {execution.session && (
          <div className="mb-2 rounded-md border border-border p-2 text-xs" aria-label="Sesi eksekusi Demo">
            <p>
              <strong>Sesi eksekusi Demo: {execution.session.state}</strong>
              {execution.session.session_id
                ? ` · ${execution.session.session_id} · berakhir ${wib(execution.session.valid_until_utc)} WIB · ${execution.session.timeframes.join(", ")} · maks ${execution.session.max_lot} lot, ${execution.session.max_concurrent} posisi`
                : " · tidak ada sesi aktif"}
              {execution.session.policy
                ? ` · kebijakan ${execution.session.policy.review_id} (${execution.session.policy.account_masked}) s.d. ${wib(execution.session.policy.valid_until_utc)} WIB`
                : ""}
            </p>
            <p className="mt-1 text-muted-foreground">
              Kesiapan — engine: {execution.session.readiness.engine}; host: {execution.session.readiness.host === "UNKNOWN" ? "belum diketahui" : execution.session.readiness.host}; EA: {execution.session.readiness.ea === "UNKNOWN" ? "belum diketahui" : execution.session.readiness.ea}. Status tidak diketahui tidak pernah berarti terverifikasi.
            </p>
            <p className="mt-1 text-muted-foreground">
              {execution.session.instructions
                ?? "Sesi dimulai, dijeda dan diakhiri hanya dari VSignal.app. Tombol Mulai di halaman ini hanya mengaktifkan entri di dalam sesi yang sudah berlaku."}
            </p>
          </div>
        )}
        <p className="mb-2 text-xs text-muted-foreground" aria-label="Persetujuan Demo">
          {execution.authorization
            ? `Persetujuan Demo ${execution.authorization.review_id}: ${execution.authorization.current ? "berlaku" : "tidak berlaku"} s.d. ${new Date(execution.authorization.valid_until_utc).toLocaleString("id-ID", { timeZone: "Asia/Jakarta", dateStyle: "short", timeStyle: "short" })} WIB · ${execution.authorization.server} ${execution.authorization.symbol} · maks ${execution.authorization.max_lot} lot`
            : "Belum ada persetujuan operator untuk Demo. Mode MT5_DEMO tetap terkunci."}
        </p>
        <p className="rounded-md border border-border bg-muted p-3 text-sm">
          <strong>{execution.live_send.state}.</strong> {execution.live_send.detail}
        </p>
        <p className="mt-2 text-sm text-amber-200">{execution.live_send.state === "READY"
          ? "Koneksi Demo siap. Setiap entri tetap memerlukan keputusan terverifikasi, batas risiko, dan pemeriksaan terminal."
          : "Order MT5 Demo belum diizinkan. Persetujuan broker, waktu, dan uji penerimaan masih diperlukan."}</p>
        <div className="mt-3 flex flex-wrap gap-2">
          <button
            type="button"
            className={`${control} border border-border`}
            disabled={busy || execution.connection.kind === "SIMULATED"}
            onClick={() =>
              void act("exec-connect", { kind: "SIMULATED" }, "Akun simulasi terhubung.")
            }
          >
            Hubungkan akun simulasi
          </button>
          {!dashboard.synthetic_deployment && <button type="button"
            className={`${control} border border-border`}
            disabled={busy || execution.connection.kind === "MT5_LOCAL"}
            onClick={() => void act("exec-connect", { kind: "MT5_LOCAL" },
              "Snapshot MT5 Demo tersambung untuk dibaca. Pengiriman order tetap nonaktif.")}
          >Hubungkan MT5 Demo baca saja</button>}
          <button
            type="button"
            className={`${control} border border-border`}
            disabled={busy || !execution.connection.kind}
            onClick={() => void act("exec-disconnect", {}, "Koneksi terputus dan otomasi nonaktif.")}
          >
            Putuskan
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
                  ? "Penghentian darurat dilepas. Eksekusi tetap nonaktif sampai Anda mengaktifkannya."
                  : "Penghentian darurat aktif. Tidak ada entri baru; posisi tidak ditutup.",
              )
            }
          >
            {execution.kill_switch ? "Lepas penghentian darurat" : "Aktifkan penghentian darurat"}
          </button>
        </div>
        <LimitsPanel execution={execution} performance={dashboard.performance} />
        <Settings
          settings={execution.settings}
          demoReady={execution.live_send.state === "READY"}
          busy={busy || execution.kill_switch}
          onSave={(next) => void act("exec-settings", next, "Pengaturan eksekusi disimpan.")}
        />
        <div className="mt-3 flex flex-wrap gap-2" aria-label="Kontrol eksekusi otomatis">
          <button type="button" className={`${control} border border-ring font-semibold`}
            disabled={busy || execution.kill_switch || execution.settings.auto_execute
              || execution.settings.mode === "DISABLED"}
            onClick={() => {
              const settings = execution.settings;
              const demo = settings.mode === "MT5_DEMO";
              const summary = `Mulai entri otomatis ${settings.mode} untuk ${settings.auto_timeframes.join(", ")}? `
                + `Arah ${settings.direction}, profil ${settings.strategy_profile ?? "CUSTOM"}, lot ${settings.strategy_profile && settings.strategy_profile !== "CUSTOM"
                  ? "berdasarkan risiko profil"
                  : settings.lot_mode === "MANUAL" ? settings.manual_lot
                    : settings.lot_mode === "RISK_PCT" ? `${settings.risk_per_trade_pct}% risiko` : "saldo / 100000"}, `
                + `maks ${settings.max_concurrent} posisi. `
                + (demo ? "Ini dapat mengirim order ke akun Monex-Demo. " : "")
                + "Setiap entri tetap memerlukan sinyal BUY/SELL baru dan semua batas risiko. Hasil tidak dijamin.";
              if (window.confirm(summary)) void act("exec-control", { action: "START" }, "Entri otomatis aktif.");
            }}>
            Mulai
          </button>
          <button type="button" className={`${control} border border-border`}
            disabled={busy || !execution.settings.auto_execute}
            onClick={() => void act("exec-control", { action: "PAUSE" }, "Entri baru dijeda; posisi tetap dipantau.")}>
            Jeda
          </button>
          <button type="button" className={`${control} border border-border`}
            disabled={busy || execution.settings.mode === "DISABLED"}
            onClick={() => void act("exec-control", { action: "STOP" }, "Entri otomatis dihentikan.")}>
            Hentikan
          </button>
        </div>
        <LotPreview disabled={busy} />
        {execution.session_notice && (
          <p className="mt-3 text-xs text-muted-foreground">{execution.session_notice}</p>
        )}
        {execution.unavailable_detail && (
          <p className="mt-3 rounded-md border border-amber-500 bg-amber-500/10 p-3 text-sm">
            {execution.unavailable_detail}
          </p>
        )}
        <dl className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Tile label="Posisi VSignal terbuka" value={execution.positions.length} />
          {Object.keys(execution.day.by_account_mode ?? {}).length === 0 && <>
            <Tile label="Entri hari ini" value={String(execution.day.entries ?? 0)} />
            <Tile label="Hasil hari ini" value={String(execution.day.realized ?? "0.00")} />
          </>}
          {Object.entries(execution.day.by_account_mode ?? {}).map(([mode, item]) => (
            <Tile key={mode} label={`Hari ini · ${mode}`} value={item.realized}
              note={`${item.entries} entri, target ${item.targets} / stop ${item.stops}`} />
          ))}
          <Tile
            label="Saldo broker"
            value={execution.connected_account?.balance ?? execution.account?.balance ?? "—"}
            note={execution.connected_account?.server ?? execution.account?.server ?? "Belum ada akun terhubung"}
          />
          <Tile label="Ekuitas broker" value={execution.connected_account?.equity ?? execution.account?.equity ?? "—"} />
          <Tile label="P/L berjalan" value={execution.connected_unrealized_pl ?? execution.unrealized_pl ?? "—"} />
          {execution.connected_account && <Tile label="Posisi broker" value={execution.connected_positions.length} />}
        </dl>
        {execution.connected_positions.length > 0 && <table className="mt-4 w-full text-left text-sm">
          <caption className="sr-only">Posisi terbuka akun broker</caption>
          <thead><tr><th scope="col">Tiket</th><th scope="col">Arah</th><th scope="col">Lot</th><th scope="col">Harga masuk</th></tr></thead>
          <tbody>{execution.connected_positions.map((position) => <tr key={position.ticket}>
            <td>{position.ticket}</td><td>{position.direction}</td><td>{position.lot}</td><td>{position.entry}</td>
          </tr>)}</tbody>
        </table>}
        {execution.orders.length > 0 && (
          <table className="mt-4 w-full text-left text-sm">
            <caption className="sr-only">Niat order akun ini</caption>
            <thead className="text-xs uppercase tracking-wider text-secondary-foreground">
              <tr>
                <th scope="col" className="py-1">Waktu</th>
                <th scope="col" className="py-1">TF</th>
                <th scope="col" className="py-1">Arah</th>
                <th scope="col" className="py-1">Lot</th>
                <th scope="col" className="py-1">SL / TP</th>
                <th scope="col" className="py-1">Status</th>
                <th scope="col" className="py-1">Tiket broker</th>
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
                    <span className="ml-2 text-xs text-muted-foreground">{order.origin}{order.account_mode ? ` · ${order.account_mode}` : ""}</span>
                  </td>
                  <td className="py-1 tabular-nums">{order.ticket ?? "—"}</td>
                  <td className="py-1 tabular-nums">{order.net ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {execution.orders.length === 0 && (
          <p className="mt-4 text-sm text-muted-foreground">
            Belum ada niat order yang tercatat pada akun ini.
          </p>
        )}
      </Card>

      {!dashboard.synthetic_deployment && <Card title="Uji transport Demo — pratinjau saja"
        aside={<Badge kind="warn">TANPA ORDER</Badge>}>
        <p className="text-sm text-muted-foreground">
          BUY 0,01 lot dipilih pemilik untuk memeriksa jalur terminal. Ini bukan sinyal AI dan
          tombol ini hanya membaca harga serta gerbang risiko; pengiriman order tetap nonaktif.
        </p>
        <button type="button" className={`${control} mt-3 border border-primary text-primary`}
          disabled={busy || execution.connection.kind !== "MT5_LOCAL"}
          onClick={() => void run(async () => {
            setSmokePreview(null);
            const preview = await call<SmokePreview>("demo-smoke-preview", { side: "BUY" });
            setSmokePreview(preview);
            setNotice("Pratinjau dibaca. Belum ada order atau persetujuan pengiriman.");
          })}>
          Lihat pratinjau BUY 0,01 lot
        </button>
        {execution.connection.kind !== "MT5_LOCAL" && <p className="mt-2 text-xs text-muted-foreground">
          Hubungkan MT5 Demo baca saja untuk melihat pratinjau.
        </p>}
        {smokePreview && <div className="mt-4 rounded-md border border-border p-3 text-sm" role="status">
          <p className="font-semibold">DEMO_TRANSPORT_SMOKE · {smokePreview.ready ? "Gerbang lulus" : "Terblokir"}</p>
          <p className="text-xs text-muted-foreground">Pembanding: {smokePreview.reference_status}. Bukan keputusan AI.</p>
          <dl className="mt-3 grid gap-2 sm:grid-cols-2">
            <Figure label="Akun Demo" value={`${smokePreview.server} · ${smokePreview.account_masked}`} />
            <Figure label="Simbol / arah" value={`${smokePreview.symbol} · ${smokePreview.side}`} />
            <Figure label="Lot" value={smokePreview.lot} />
            <Figure label="Harga masuk broker" value={smokePreview.entry_quote} />
            <Figure label="Stop loss / take profit" value={`${smokePreview.sl} / ${smokePreview.tp}`} />
            <Figure label="Komisi minimum (USD)" value={smokePreview.commission} />
            <Figure label="Kerugian terencana maksimum (USD)" value={smokePreview.max_cash_loss} />
            <Figure label="Eksposur nosional (USD)" value={smokePreview.notional_exposure_usd} />
            <Figure label="Batas lot eksposur" value={smokePreview.max_exposure_lots} />
            <Figure label="Posisi / order tertunda" value={`${smokePreview.positions_total} / ${smokePreview.pending_orders_total}`} />
            <Figure label="Batas akhir persetujuan" value={smokePreview.approval_expires_no_later_than_utc} />
          </dl>
          <p className="mt-3 font-semibold">Gerbang eksekusi dan risiko</p>
          <ul className="mt-2 space-y-1">
            {smokePreview.risk_gates.map((gate) => <li key={gate.name}>
              <Badge kind={gate.state === "PASS" ? "good" : "bad"}>{gate.state}</Badge>
              <span className="ml-2">{gate.name}: {gate.detail}</span>
            </li>)}
          </ul>
          <p className="mt-3 text-xs text-amber-200">Pratinjau hilang saat kedaluwarsa. Order memerlukan persetujuan terpisah atas rincian persis ini.</p>
        </div>}
      </Card>}

      <Card title="Kinerja">
        <p className="text-sm text-muted-foreground">{dashboard.performance.boundary}</p>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          {TIMEFRAMES.map((frame) => {
            const row = dashboard.performance.by_timeframe[frame];
            return (
              <div key={frame} className="rounded-lg border border-border p-3">
                <h3 className="font-semibold">{frame}</h3>
                <dl className="mt-2 grid grid-cols-2 gap-2 text-sm">
                  {row.closed_trades !== null && <>
                    {row.account_mode && <Figure label="Kelas" value={row.account_mode} />}
                    <Figure label="Transaksi selesai" value={row.closed_trades} />
                    <Figure label="Menang / kalah" value={`${row.wins} / ${row.losses}`} />
                    <Figure label="Target / stop" value={`${row.targets} / ${row.stops}`} />
                    <Figure label="Net" value={row.net ?? "—"} />
                    <Figure label="Rasio menang" value={row.win_rate ?? "—"} />
                    <Figure label="Niat terblokir" value={row.blocked ?? 0} />
                  </>}
                  <Figure label="Siklus tercatat" value={row.coverage.cycles_recorded} />
                  <Figure label="Terverifikasi" value={row.coverage.verified} />
                </dl>
                <p className="mt-2 text-xs text-muted-foreground">{row.limitations}</p>
                {row.closed_trades === null
                  && Object.entries(row.by_account_mode ?? {}).map(([mode, item]) => (
                  <p key={mode} className="mt-1 text-sm" aria-label={`${frame} ${mode}`}>
                    <strong>{mode}</strong>: {item.closed_trades} selesai, {item.wins} menang / {item.losses} kalah, target {item.targets} / stop {item.stops}, net {item.net}, rasio {item.win_rate ?? "—"}, terblokir {item.blocked}
                  </p>
                ))}
                <p className="mt-1 text-xs text-muted-foreground">
                  Cakupan: {row.coverage.window}; {row.coverage.missed} candle terlewat.
                </p>
              </div>
            );
          })}
        </div>
      </Card>

      <Card title="Peringatan pintar">
        <p className="rounded-md border border-border bg-muted p-3 text-sm">
          <strong>{dashboard.alerts.delivery.state}.</strong> {dashboard.alerts.delivery.detail}
        </p>
        <div className="mt-3 rounded-md border border-border p-3 text-sm">
          <p className="font-semibold">MT5 Mobile: {dashboard.alerts.mobile?.enabled
            ? "Disiapkan, pengiriman nonaktif" : "Belum disiapkan"}</p>
          <p className="mt-1 text-secondary-foreground">Siapkan MetaQuotes ID milik Anda untuk peringatan seluler. Pengiriman tetap nonaktif sampai persetujuan dan uji penerimaan pada perangkat.</p>
          {dashboard.alerts.mobile?.id_suffix && <p className="mt-1">ID tersimpan: ••••{dashboard.alerts.mobile.id_suffix}</p>}
          <label className="mt-3 flex flex-col gap-1">
            <span>MetaQuotes ID</span>
            <input type="password" autoComplete="off" value={mobileId}
              onChange={(event) => setMobileId(event.target.value)}
              className={`${control} border border-border bg-background`} />
          </label>
          <div className="mt-2 flex flex-wrap gap-2">
            <button type="button" className={`${control} border border-border`}
              disabled={busy || mobileId.length < 6}
              onClick={() => void run(async () => {
                await call("alerts-mobile", { enabled: true, metaquotes_id: mobileId });
                setMobileId("");
                await refresh();
                setNotice("MT5 Mobile disiapkan. Pengiriman tetap nonaktif.");
              })}>Siapkan ID</button>
            <button type="button" className={`${control} border border-border`}
              disabled={busy || !dashboard.alerts.mobile?.enabled}
              onClick={() => void run(async () => {
                await call("alerts-mobile", { enabled: false });
                setMobileId("");
                await refresh();
                setNotice("MT5 Mobile dinonaktifkan dan ID dihapus.");
              })}>Hapus ID</button>
          </div>
        </div>
        <fieldset className="mt-3">
          <legend className="text-sm font-semibold">Jenis peringatan yang dicatat</legend>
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
              Belum ada peringatan. Aktifkan jenis peringatan yang ingin dicatat.
            </li>
          )}
        </ul>
      </Card></>}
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
      onDone(mode === "register" ? "Akun dibuat dan sesi dimulai." : "Berhasil masuk.");
    } catch (cause) {
      onError(cause instanceof Error ? cause.message : "Upaya masuk ditolak");
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="mx-auto max-w-md p-4">
      <PageHeader
        title="VSignal"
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
            <span className="text-xs text-muted-foreground">Minimal 12 karakter.</span>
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
    </main>
  );
}

const NUMBERS: { key: keyof ExecSettings; label: string; step?: string }[] = [
  { key: "manual_lot", label: "Lot manual", step: "0.01" },
  { key: "tp_distance", label: "Jarak take profit", step: "0.1" },
  { key: "sl_distance", label: "Jarak stop loss", step: "0.1" },
  { key: "daily_profit_target_pct", label: "Target laba harian %", step: "0.1" },
  { key: "daily_loss_limit_pct", label: "Batas rugi harian %", step: "0.1" },
  { key: "max_trades_per_day", label: "Batas entri per hari", step: "1" },
  { key: "max_concurrent", label: "Batas posisi bersamaan", step: "1" },
  { key: "daily_profit_target_usd", label: "Target laba harian USD", step: "1" },
  { key: "daily_loss_limit_usd", label: "Batas rugi harian USD", step: "1" },
  { key: "risk_per_trade_pct", label: "Risiko per entri %", step: "0.05" },
  { key: "max_reentry_after_sl", label: "Entri ulang setelah stop", step: "1" },
  { key: "max_spread", label: "Batas spread", step: "0.01" },
  { key: "max_exposure_lots", label: "Batas eksposur (lot)", step: "0.01" },
];

// Fields a preset fixes. Mirrors PRESETS in local_gold_exec.py; the engine decides.
const PRESET_FIELDS: readonly (keyof ExecSettings)[] = [
  "lot_mode", "manual_lot", "exit_mode", "tp_distance", "sl_distance", "reentry_mode",
  "max_reentry_after_sl",
];
// Fields a preset only caps: the stricter of the preset and the saved value applies.
const PRESET_CAPS: readonly (keyof ExecSettings)[] = [
  "max_trades_per_day", "max_concurrent", "risk_per_trade_pct", "daily_loss_limit_pct",
  "daily_profit_target_pct",
];

// Why a setting has no effect in the selected mode; "" means it applies. A setting that
// does not apply is shown disabled with this reason, never silently applied.
const inactive = (key: keyof ExecSettings, draft: ExecSettings): string => {
  const preset = (draft.strategy_profile ?? "CUSTOM") !== "CUSTOM";
  if (preset && PRESET_FIELDS.includes(key)) {
    return `ditetapkan profil ${draft.strategy_profile}`;
  }
  if (key === "manual_lot" && draft.lot_mode !== "MANUAL") return "tidak dipakai pada mode ini";
  if (key === "risk_per_trade_pct" && !preset && draft.lot_mode !== "RISK_PCT") {
    return "tidak dipakai pada mode ini";
  }
  if ((key === "tp_distance" || key === "sl_distance") && draft.exit_mode === "DYNAMIC") {
    return "tidak dipakai pada mode ini";
  }
  if (key === "max_reentry_after_sl" && (draft.reentry_mode ?? "LIMITED") !== "LIMITED") {
    return `tidak dipakai pada entri ulang ${draft.reentry_mode}`;
  }
  const unit = draft.daily_limit_unit ?? "PCT";
  if (key.startsWith("daily_") && key.endsWith("_usd") && unit !== "USD") {
    return "tidak dipakai pada satuan PCT";
  }
  if (key.startsWith("daily_") && key.endsWith("_pct") && unit !== "PCT") {
    return "tidak dipakai pada satuan USD";
  }
  return "";
};

function Settings({ settings, busy, demoReady, onSave }: {
  settings: ExecSettings;
  busy: boolean;
  demoReady: boolean;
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
        <Choice label="Profil strategi" value={draft.strategy_profile ?? "CUSTOM"}
          options={["CUSTOM", "CONSERVATIVE", "BALANCED"]}
          onChange={(value) => set("strategy_profile", value as ExecSettings["strategy_profile"])} />
        <Choice label="Eksekusi" value={draft.mode}
          options={demoReady || draft.mode === "MT5_DEMO"
            ? ["DISABLED", "SIMULATED", "MT5_DEMO"] : ["DISABLED", "SIMULATED"]}
          onChange={(value) => set("mode", value as ExecSettings["mode"])} />
        <Choice label="Arah yang diizinkan" value={draft.direction}
          options={["BOTH", "BUY_ONLY", "SELL_ONLY"]}
          onChange={(value) => set("direction", value as ExecSettings["direction"])} />
        <Choice label="Ukuran lot" value={draft.lot_mode} reason={inactive("lot_mode", draft)}
          options={["MANUAL", "AUTO_COMPOUND", "RISK_PCT"]}
          onChange={(value) => set("lot_mode", value as ExecSettings["lot_mode"])} />
        <Choice label="Aturan keluar" value={draft.exit_mode} reason={inactive("exit_mode", draft)}
          options={["MANUAL", "DYNAMIC"]}
          onChange={(value) => set("exit_mode", value as ExecSettings["exit_mode"])} />
        <Choice label="Entri ulang" value={draft.reentry_mode ?? "LIMITED"}
          reason={inactive("reentry_mode", draft)} options={["LIMITED", "RISK_LIMITED", "OFF"]}
          onChange={(value) => set("reentry_mode", value as ExecSettings["reentry_mode"])} />
        <Choice label="Satuan batas harian" value={draft.daily_limit_unit ?? "PCT"}
          options={["PCT", "USD"]}
          onChange={(value) => set("daily_limit_unit", value as ExecSettings["daily_limit_unit"])} />
        <Choice label="Sesi perdagangan" value={draft.session_mode}
          options={["BROKER_HOURS", "CUSTOM"]}
          onChange={(value) => set("session_mode", value as ExecSettings["session_mode"])} />
        <label className="flex flex-col gap-1 text-sm">
          <span>Jendela sesi (Asia/Jakarta){draft.session_mode !== "CUSTOM" ? " — tidak dipakai pada BROKER_HOURS" : ""}</span>
          <span className="flex gap-2">
            <input type="time" value={draft.session_start} aria-label="Mulai sesi"
              disabled={draft.session_mode !== "CUSTOM"}
              onChange={(event) => set("session_start", event.target.value)}
              className={`${control} w-full border border-border bg-background disabled:opacity-50`} />
            <input type="time" value={draft.session_end} aria-label="Akhir sesi"
              disabled={draft.session_mode !== "CUSTOM"}
              onChange={(event) => set("session_end", event.target.value)}
              className={`${control} w-full border border-border bg-background disabled:opacity-50`} />
          </span>
        </label>
        {NUMBERS.map((field) => (
          <label key={field.key} className="flex flex-col gap-1 text-sm">
            <span>{field.label}{inactive(field.key, draft) ? ` — ${inactive(field.key, draft)}`
              : (draft.strategy_profile ?? "CUSTOM") !== "CUSTOM" && PRESET_CAPS.includes(field.key)
                ? " — dipakai bila lebih ketat dari profil" : ""}</span>
            <input
              type="number"
              aria-label={field.label}
              step={field.step}
              disabled={inactive(field.key, draft) !== ""}
              value={String(draft[field.key] ?? "")}
              onChange={(event) =>
                set(
                  field.key,
                  (typeof settings[field.key] === "number"
                    ? Number(event.target.value)
                    : event.target.value) as ExecSettings[typeof field.key],
                )
              }
              className={`${control} border border-border bg-background disabled:opacity-50`}
            />
          </label>
        ))}
      </div>
      <p className="text-sm text-muted-foreground" aria-label="Keterangan profil">
        {(draft.strategy_profile ?? "CUSTOM") === "CUSTOM"
          ? "CUSTOM: semua nilai di formulir ini dipakai, dan nilai M15/H1 di bawah mengganti nilai umum."
          : `${draft.strategy_profile}: lebih sedikit entri dan risiko lebih kecil; BELUM TERVALIDASI untuk keuntungan. Nilai CUSTOM Anda tetap tersimpan.`}
      </p>
      {TIMEFRAMES.map((frame) => (
        <FrameFields key={frame} frame={frame} draft={draft}
          onChange={(value) => set(frame === "M15" ? "m15" : "h1", value)} />
      ))}
      <fieldset>
        <legend className="text-sm font-semibold">Entri otomatis</legend>
        <p className="mt-2 text-sm text-muted-foreground">
          Lot otomatis = saldo / 100000, dibulatkan turun ke langkah volume broker.
          Setelah TP, entri baru dijeda 60 menit. Maksimum dua posisi terkelola.
        </p>
        <label className="mt-2 flex items-center gap-2 text-sm">
          <input type="checkbox" checked={draft.close_after_24h}
            onChange={(event) => set("close_after_24h", event.target.checked)} />
          <span>Tutup otomatis setelah 24 jam tanpa TP/SL</span>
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
        Simpan pengaturan eksekusi
      </button>
    </form>
  );
}

const FRAME_NUMBERS: { key: keyof TimeframeSettings; label: string; step: string }[] = [
  { key: "sl_distance", label: "stop loss", step: "0.1" },
  { key: "tp_distance", label: "take profit", step: "0.1" },
  { key: "manual_lot", label: "lot manual", step: "0.01" },
  { key: "max_trades_per_day", label: "entri per hari", step: "1" },
  { key: "max_spread", label: "spread", step: "0.01" },
];
const EMPTY_FRAME: TimeframeSettings = {
  direction: null, exit_mode: null, sl_distance: null, tp_distance: null, manual_lot: null,
  max_trades_per_day: null, max_spread: null,
};

function FrameFields({ frame, draft, onChange }: {
  frame: "M15" | "H1";
  draft: ExecSettings;
  onChange: (value: TimeframeSettings | null) => void;
}) {
  const own = (frame === "M15" ? draft.m15 : draft.h1) ?? EMPTY_FRAME;
  const preset = (draft.strategy_profile ?? "CUSTOM") !== "CUSTOM";
  const put = (change: Partial<TimeframeSettings>) => {
    const next = { ...own, ...change };
    onChange(Object.values(next).every((item) => item === null) ? null : next);
  };
  const exit = own.exit_mode ?? draft.exit_mode;
  const reason = (key: keyof TimeframeSettings) =>
    preset ? `ditetapkan profil ${draft.strategy_profile}`
      : (key === "sl_distance" || key === "tp_distance") && exit === "DYNAMIC"
        ? "tidak dipakai pada DYNAMIC"
        : key === "manual_lot" && draft.lot_mode !== "MANUAL" ? "tidak dipakai pada mode lot ini" : "";
  return (
    <fieldset>
      <legend className="text-sm font-semibold">Parameter {frame} (kosong = nilai umum)</legend>
      <div className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <Choice label={`${frame} arah`} value={own.direction ?? "UMUM"} reason={reason("direction")}
          options={["UMUM", "BOTH", "BUY_ONLY", "SELL_ONLY"]}
          onChange={(value) => put({
            direction: value === "UMUM" ? null : value as TimeframeSettings["direction"] })} />
        <Choice label={`${frame} aturan keluar`} value={own.exit_mode ?? "UMUM"}
          reason={reason("exit_mode")} options={["UMUM", "MANUAL", "DYNAMIC"]}
          onChange={(value) => put({
            exit_mode: value === "UMUM" ? null : value as TimeframeSettings["exit_mode"] })} />
        {FRAME_NUMBERS.map((field) => (
          <label key={field.key} className="flex flex-col gap-1 text-sm">
            <span>{frame} {field.label}{reason(field.key) ? ` — ${reason(field.key)}` : ""}</span>
            <input type="number" step={field.step} aria-label={`${frame} ${field.label}`}
              disabled={reason(field.key) !== ""} value={String(own[field.key] ?? "")}
              onChange={(event) => put({
                [field.key]: event.target.value === "" ? null
                  : field.key === "max_trades_per_day" ? Number(event.target.value)
                    : event.target.value,
              })}
              className={`${control} border border-border bg-background disabled:opacity-50`} />
          </label>
        ))}
      </div>
    </fieldset>
  );
}

const BOUND_LABEL: Record<string, string> = {
  daily_risk_remaining: "risiko harian", trades_remaining: "jumlah entri",
  positions_remaining: "jumlah posisi", exposure_lots_remaining: "eksposur", max_spread: "spread",
};

function LimitsPanel({ execution, performance }: {
  execution: Dashboard["execution"];
  performance: Dashboard["performance"];
}) {
  const limits = execution.limits;
  const policy = execution.owner_policy;
  const research = performance.research;
  return (
    <section className="mt-4 rounded-md border border-border p-3 text-sm" aria-label="Batas risiko efektif">
      <h3 className="font-semibold">Batas risiko efektif</h3>
      {!limits?.available && (
        <p className="mt-1 text-muted-foreground">{limits?.detail ?? "Belum tersedia."}</p>
      )}
      {limits?.available && (
        <p className="mt-1 text-muted-foreground">
          Profil {limits.profile} · ekuitas awal hari {limits.day_open_equity} · realisasi untuk batas risiko (semua kelas pada akun ini, bukan kinerja) {limits.realized_today}
        </p>
      )}
      {limits?.available && TIMEFRAMES.map((frame) => {
        const row = limits.timeframes[frame];
        return row && (
          <div key={frame} className="mt-2" aria-label={`Batas ${frame}`}>
            <p>
              <strong>{frame}{row.enabled ? "" : " (otomatis mati)"}</strong>
              {` · sisa risiko harian ${row.daily_risk_remaining ?? "tidak diketahui"} dari ${row.daily_loss_limit}`}
              {` · sisa entri ${row.trades_remaining} · sisa posisi ${row.positions_remaining}`}
              {` · sisa eksposur ${row.exposure_lots_remaining} lot`}
              {row.max_spread ? ` · spread maks ${row.max_spread}` : ""}
              {` · ${row.effective.exit_mode === "DYNAMIC" ? "keluar DYNAMIC" : `SL ${row.effective.sl_distance} / TP ${row.effective.tp_distance}`}`}
              {` · lot BUY ${row.sides.BUY.lot ?? "diblokir"} / SELL ${row.sides.SELL.lot ?? "diblokir"}`}
            </p>
            {(row.owner_policy_binds ?? []).length > 0 && (
              <p className="text-muted-foreground">
                Dibatasi kebijakan pemilik: {row.owner_policy_binds!.map((key) => BOUND_LABEL[key] ?? key).join(", ")}
              </p>
            )}
            {row.blocks.length > 0 && (
              <ul className="mt-1 list-disc pl-5 text-amber-200">
                {row.blocks.map((block) => (
                  <li key={block.gate}>{block.gate}: {block.detail}</li>
                ))}
              </ul>
            )}
          </div>
        );
      })}
      {policy && (
        <p className="mt-2 text-muted-foreground">
          Kebijakan pemilik (selalu menang): rugi per order {policy.max_cash_loss_per_order} USD, rugi harian {policy.max_daily_loss} USD, {policy.max_trades_per_day} entri, {policy.max_exposure_lots} lot, {policy.current ? "berlaku" : "tidak berlaku"}.
        </p>
      )}
      {(performance.by_profile ?? []).map((row) => (
        <p key={`${row.profile}${row.timeframe}${row.account_mode}`} className="mt-1">
          Hasil tercatat {row.profile} {row.timeframe} {row.account_mode}: {row.closed_trades} ditutup, {row.wins} menang, net {row.net}
        </p>
      ))}
      {research && (
        <details className="mt-2">
          <summary>Riset historis per strategi (terpisah dari hasil akun)</summary>
          <p className="mt-1 text-muted-foreground">
            Empat jenis bukti tidak pernah digabung: HISTORIS (simulasi dengan asumsi biaya, di bawah ini), SHADOW (pencatatan maju tanpa order, di luar halaman ini), SIMULATED dan MT5_DEMO (hasil akun di atas).
          </p>
          <p className="mt-1 text-amber-200">
            Tidak ada strategi yang lulus kriteria. Filter regime/berita, break-even dan trailing tidak disediakan karena tidak tervalidasi.
          </p>
          {TIMEFRAMES.map((frame) => {
            const r = research.timeframes[frame];
            const text = (f: typeof r.baseline_2022_2025) =>
              `${f.trades} entri, menang ${f.win_rate_pct}%, ${f.expectancy_r} R/entri, PF ${f.profit_factor}, DD ${f.max_drawdown_r} R`;
            return (
              <ul key={frame} className="mt-1 list-disc pl-5">
                <li>{frame} SL 4/TP 6, 2022–2025: {text(r.baseline_2022_2025)}; 2026: {text(r.baseline_holdout_2026)}</li>
                <li>{frame} jarak profil, 2022–2025: {text(r.preset_distances_2022_2025)}</li>
                <li>{frame} {r.best_rejected.name} (DITOLAK), 2026: {text(r.best_rejected.holdout_2026)}</li>
              </ul>
            );
          })}
        </details>
      )}
    </section>
  );
}

function Choice({ label, value, options, onChange, reason = "" }: {
  reason?: string;
  label: string;
  value: string;
  options: string[];
  onChange: (value: string) => void;
}) {
  return (
    <label className="flex flex-col gap-1 text-sm">
      <span>{label}{reason ? ` — ${reason}` : ""}</span>
      <select
        aria-label={label}
        disabled={reason !== ""}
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


function LotPreview({ disabled }: { disabled: boolean }) {
  const [capital, setCapital] = useState("");
  const [answer, setAnswer] = useState<LotPreviewAnswer | null>(null);
  const [problem, setProblem] = useState("");
  const preview = async () => {
    setProblem("");
    setAnswer(null);
    try {
      setAnswer(await call<LotPreviewAnswer>("exec-lot-preview", { capital }));
    } catch (failure) {
      setProblem(failure instanceof Error ? failure.message : "Pratinjau lot tidak tersedia.");
    }
  };
  return (
    <div className="mt-3 rounded-md border border-border p-3 text-sm" aria-label="Pratinjau lot">
      <label className="flex flex-wrap items-center gap-2">
        <span>Modal hipotetis untuk pratinjau lot (USD) — tidak disimpan, tidak mengubah ukuran order</span>
        <input inputMode="decimal" aria-label="Modal untuk pratinjau lot (USD)" value={capital}
          onChange={(event) => setCapital(event.target.value)}
          className="w-32 rounded-md border border-border bg-background px-2 py-1" />
        <button type="button" className={`${control} border border-border`}
          disabled={disabled || !/^\d+(\.\d{1,2})?$/.test(capital)} onClick={() => void preview()}>
          Pratinjau lot
        </button>
      </label>
      {answer && (
        <p className={`mt-2 ${answer.blocked ? "text-amber-200" : ""}`}>
          {answer.blocked ? "Hipotetis: di bawah lot minimum broker, entri seperti ini akan ditolak; lot tidak dinaikkan otomatis. " : `Hipotetis: lot ${answer.lot}. `}
          {answer.detail} Langkah broker {answer.volume_step}, minimum {answer.volume_min}, maksimum {answer.volume_max}. {answer.note}
        </p>
      )}
      {problem && <p className="mt-2 text-amber-200">{problem}</p>}
    </div>
  );
}
