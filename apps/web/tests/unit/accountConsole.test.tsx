import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { AccountConsole } from "../../app/account/AccountConsole";
import type { Dashboard, Monitoring, PerTimeframePerformance } from "../../app/account/types";

const monitoring = (over: Partial<Monitoring> = {}): Monitoring => ({
  enabled: false,
  state: "STOPPED",
  detail: "Pemantauan otomatis monitoring is off for this timeframe.",
  approval: { approval_id: null, valid_until_utc: null, active: false },
  decision: {
    verification: null, reason: null, direction: null, entry: null,
    bar_open_utc: null, quote_eligibility: null, checked_at_utc: null,
  },
  cycles: [],
  counts: { recorded: 0, missed: 0, verified: 0 },
  ...over,
});

const figures: PerTimeframePerformance = {
  intents: 0, blocked: 0, closed_trades: 0, wins: 0, losses: 0, targets: 0, stops: 0,
  net: "0.00", win_rate: null,
  coverage: { cycles_recorded: 0, verified: 0, missed: 0, window: "no cycle recorded" },
  limitations: "No closed trade has been recorded on this account.",
};

const dashboard = (over: Partial<Dashboard> = {}): Dashboard => ({
  email: "person@example.test",
  synthetic_deployment: true,
  market_data: { state: "SYNTHETIC", detail: "Labelled synthetic series.", provenance: "SYNTHETIC" },
  monitoring: { M15: monitoring(), H1: monitoring() },
  agents: [],
  execution: {
    settings: {
      mode: "DISABLED", direction: "BOTH", lot_mode: "MANUAL", manual_lot: "0.01",
      equity_divisor: 100000, exit_mode: "MANUAL", tp_distance: "5.0", sl_distance: "3.0",
      session_mode: "BROKER_HOURS", session_start: "00:00", session_end: "23:59",
      daily_profit_target_pct: "2.0", daily_loss_limit_pct: "2.0", max_trades_per_day: 4,
      max_concurrent: 2, cooldown_minutes_after_tp: 60, max_reentry_after_sl: 1,
      close_after_24h: false, max_spread: "1.0", max_exposure_lots: "0.10",
      auto_execute: false, auto_timeframes: ["M15"],
      strategy_profile: "CUSTOM", risk_per_trade_pct: "0.5", reentry_mode: "LIMITED",
      daily_limit_unit: "PCT", daily_profit_target_usd: "100", daily_loss_limit_usd: "50",
      m15: null, h1: null,
    },
    connection: {},
    kill_switch: true,
    account: null,
    unrealized_pl: null,
    connected_account: null,
    connected_unrealized_pl: null,
    connected_positions: [],
    positions: [],
    unavailable_detail: "No trading account is connected on this account.",
    orders: [],
    day: { entries: 0, realized: "0.00" },
    session_notice: null,
    live_send: { state: "DISABLED", detail: "No order leaves this deployment for a broker." },
  },
  performance: {
    by_timeframe: { M15: figures, H1: figures },
    by_account_mode: {},
    boundary: "Forward outcomes are kept apart from historical backtests.",
  },
  alerts: {
    recent: [],
    summary: {},
    opted_in: ["SIGNAL_ELIGIBLE"],
    delivery: { channel: "OUTBOX", state: "RECORD_ONLY", detail: "Nothing is sent." },
  },
  ...over,
});

const answer = (body: unknown, status = 200) =>
  Promise.resolve(
    new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }),
  );

describe("account console", () => {
  const fetchMock = vi.fn();
  beforeEach(() => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockReset();
  });
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  const urls = () => fetchMock.mock.calls.map(([url]) => String(url));
  const bodyOf = (url: string) => {
    const call = fetchMock.mock.calls.find(([at]) => String(at) === url);
    return JSON.parse(String((call?.[1] as { body?: string } | undefined)?.body ?? "{}"));
  };

  it("asks for a sign-in when the cookie session is gone, and never holds a token itself", async () => {
    fetchMock.mockImplementation(() => answer({ error: "sign in required" }, 401));
    render(<AccountConsole />);
    expect(await screen.findByRole("button", { name: "Masuk" })).toBeTruthy();
    // The page asked the server; it did not read a token from storage.
    expect(urls()).toEqual(["/api/platform/dashboard"]);
    expect(document.body.textContent).not.toContain("Bearer");
  });

  it("signs in through the proxy and then loads the account", async () => {
    fetchMock.mockImplementation((url: string) =>
      url.endsWith("/login")
        ? answer({ email: "person@example.test", signed_in: true })
        : urls().filter((at) => at.endsWith("/dashboard")).length > 1
          ? answer(dashboard())
          : answer({ error: "sign in required" }, 401),
    );
    render(<AccountConsole />);
    const email = await screen.findByLabelText("Email");
    fireEvent.change(email, { target: { value: "person@example.test" } });
    fireEvent.change(screen.getByLabelText("Kata sandi"), { target: { value: "a".repeat(12) } });
    fireEvent.click(screen.getByRole("button", { name: "Masuk" }));

    expect(await screen.findByRole("heading", { name: "Ruang Kerja Emas" })).toBeTruthy();
    expect(bodyOf("/api/platform/login")).toEqual({
      email: "person@example.test",
      password: "a".repeat(12),
    });
    expect(screen.getByText(/Pantau XAU\/USD M15 dan H1/)).toBeTruthy();
  });

  it("says plainly that the deployment is synthetic and that no order is sent", async () => {
    fetchMock.mockImplementation(() => answer(dashboard()));
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Ruang Kerja Emas" });
    expect(screen.getByText(/Lingkungan sintetis\./)).toBeTruthy();
    expect(screen.getByText("DISABLED.")).toBeTruthy();
    expect(screen.getByText("RECORD_ONLY.")).toBeTruthy();
    expect(
      screen.getByText(/Forward outcomes are kept apart from historical backtests/),
    ).toBeTruthy();
  });

  it("starts monitoring for the timeframe on screen, and the host does the observing", async () => {
    fetchMock.mockImplementation((url: string) =>
      url.endsWith("/monitoring")
        ? answer(dashboard({ monitoring: { M15: monitoring(), H1: monitoring({ enabled: true, state: "RUNNING", detail: "on", approval: { approval_id: "approved", valid_until_utc: "later", active: true } }) } }))
        : answer(dashboard({ monitoring: { M15: monitoring(), H1: monitoring({ approval: { approval_id: "approved", valid_until_utc: "later", active: true } }) } })),
    );
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Ruang Kerja Emas" });
    fireEvent.click(screen.getByRole("button", { name: "H1" }));
    fireEvent.click(screen.getByRole("button", { name: "Mulai pemantauan otomatis" }));

    await waitFor(() => expect(screen.getByText("RUNNING")).toBeTruthy());
    expect(bodyOf("/api/platform/monitoring")).toEqual({ timeframe: "H1", enabled: true });
    expect(screen.getByRole("link", { name: "Akun & Host" })).toBeTruthy();
  });

  it.each(["M15", "H1"] as const)("shows %s as BLOCKED without a current approval", async (frame) => {
    fetchMock.mockImplementation(() => answer(dashboard({
      synthetic_deployment: false,
      monitoring: {
        M15: monitoring({ enabled: true, state: "RUNNING", detail: "on" }),
        H1: monitoring({ enabled: true, state: "RUNNING", detail: "on" }),
      },
    })));
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Ruang Kerja Emas" });
    fireEvent.click(screen.getByRole("button", { name: frame }));
    expect(screen.getByText("BLOCKED")).toBeTruthy();
    expect(screen.getByText(`Authorization required for ${frame}; monitoring is not active.`)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Mulai pemantauan otomatis" })).toBeDisabled();
    expect(urls()).not.toContain("/api/platform/monitoring");
  });

  it("shows the enrollment command without ever showing an agent token", async () => {
    fetchMock.mockImplementation((url: string) =>
      url.endsWith("/agents-enroll")
        ? answer({ enrollment_code: "CODE-123" })
        : answer(dashboard()),
    );
    render(<AccountConsole accountOnly />);
    await screen.findByText("Akun VSignal");
    fireEvent.click(screen.getByRole("button", { name: "Daftarkan host" }));

    expect(
      await screen.findByText("python -m mt5.vsignal_agent enroll --code CODE-123"),
    ).toBeTruthy();
    expect(screen.getByText(/tidak melewati halaman ini/)).toBeTruthy();
  });

  it("keeps account management off the monitoring workspace", async () => {
    fetchMock.mockImplementation(() => answer(dashboard()));
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Ruang Kerja Emas" });
    expect(screen.queryByRole("button", { name: "Daftarkan host" })).toBeNull();
    expect(screen.getByRole("link", { name: "Akun & Host" })).toBeTruthy();
  });

  it("distinguishes a silent host from a failed historical cycle", async () => {
    fetchMock.mockImplementation(() => answer(dashboard({
      monitoring: { M15: monitoring({ enabled: true, state: "DEGRADED", detail: "last cycle failed" }), H1: monitoring() },
      agents: [{ agent_id: "a", label: "host", device: "device", created_utc: "2026-01-01", last_seen_utc: "2026-01-01", last_status: "RUNNING", state: "NOT_REPORTING" }],
    })));
    const view = render(<AccountConsole />);
    expect(await screen.findByText(/Tidak ada host yang melapor dalam 5 menit terakhir/)).toBeTruthy();
    view.unmount();
    fetchMock.mockImplementation(() => answer(dashboard({
      monitoring: { M15: monitoring({ enabled: true, state: "DEGRADED", detail: "last cycle failed" }), H1: monitoring() },
      agents: [{ agent_id: "a", label: "host", device: "device", created_utc: "2026-01-01", last_seen_utc: "2026-01-01", last_status: "RUNNING", state: "LIVE" }],
    })));
    render(<AccountConsole />);
    expect(await screen.findByText(/Status ini berasal dari siklus verifikasi terakhir/)).toBeTruthy();
  });

  it("prepares a private MT5 Mobile ID without claiming delivery", async () => {
    fetchMock.mockImplementation((url: string) => url.endsWith("/alerts-mobile")
      ? answer({ enabled: true, state: "PREPARED_DISABLED" })
      : answer(dashboard({ alerts: {
        ...dashboard().alerts,
        mobile: { enabled: true, id_suffix: "1234", state: "PREPARED_DISABLED" },
      } })));
    render(<AccountConsole />);
    const input = await screen.findByLabelText("MetaQuotes ID");
    expect(input).toHaveAttribute("type", "password");
    fireEvent.change(input, { target: { value: "ABCD1234" } });
    fireEvent.click(screen.getByRole("button", { name: "Siapkan ID" }));
    await waitFor(() => expect(bodyOf("/api/platform/alerts-mobile"))
      .toEqual({ enabled: true, metaquotes_id: "ABCD1234" }));
    expect(await screen.findByText("MT5 Mobile disiapkan. Pengiriman tetap nonaktif.")).toBeTruthy();
    expect(screen.queryByText("ABCD1234")).toBeNull();
  });

  it("shows broker ticket and Demo mode only for an approved connection", async () => {
    const base = dashboard();
    fetchMock.mockImplementation(() => answer(dashboard({
      synthetic_deployment: false,
      execution: {
        ...base.execution,
        connection: { kind: "MT5_LOCAL" },
        live_send: { state: "READY", detail: "Demo bridge approved." },
        orders: [{
          intent_id: "demo-one", created: "2026-11-12T03:00:00+00:00", direction: "BUY",
          lot: "0.02", entry: "2700.20", sl: "2696.20", tp: "2706.20",
          status: "OPEN", ticket: "98765", timeframe: "M15", origin: "AUTO",
          exit_reason: null, net: null, refusals: [],
        }],
      },
    })));
    render(<AccountConsole />);
    expect(await screen.findByText("98765")).toBeTruthy();
    expect(screen.getByRole("option", { name: "MT5_DEMO" })).toBeTruthy();
    expect(screen.getByText(/Koneksi Demo siap/)).toBeTruthy();
  });

  it("shows an authenticated BUY transport preview without offering order submission", async () => {
    const base = dashboard();
    fetchMock.mockImplementation((url: string) => url.endsWith("/demo-smoke-preview")
      ? answer({
          origin: "DEMO_TRANSPORT_SMOKE", ready: true, account_masked: "****123",
          server: "Monex-Demo", symbol: "XAUUSD.m", side: "BUY", lot: "0.01",
          entry_quote: "2700.20", sl: "2696.20", tp: "2706.20",
          commission: "0.02", max_cash_loss: "4.22",
          notional_exposure_usd: "2700.20", max_exposure_lots: "0.01",
          positions_total: 0, pending_orders_total: 0,
          reference_status: "NOT_APPLICABLE_TRANSPORT_SMOKE",
          approval_expires_no_later_than_utc: new Date(Date.now() + 120_000).toISOString(),
          risk_gates: [{ name: "Kill switch", state: "PASS", detail: "Off." }],
        })
      : answer(dashboard({ synthetic_deployment: false, execution: {
          ...base.execution, connection: { kind: "MT5_LOCAL" },
        } })));
    render(<AccountConsole />);
    fireEvent.click(await screen.findByRole("button", { name: "Lihat pratinjau BUY 0,01 lot" }));
    expect((await screen.findAllByText("2700.20")).length).toBeGreaterThan(0);
    expect(screen.getByText("4.22")).toBeTruthy();
    expect(screen.getByText(/Bukan keputusan AI/)).toBeTruthy();
    expect(bodyOf("/api/platform/demo-smoke-preview")).toEqual({ side: "BUY" });
    expect(urls()).not.toContain("/api/platform/demo-smoke-submit");
  });

  it("engages the kill switch and locks the settings form behind it", async () => {
    fetchMock.mockImplementation((url: string) =>
      url.endsWith("/exec-kill")
        ? answer(dashboard({ execution: { ...dashboard().execution, kill_switch: true } }))
        : answer(dashboard({ execution: { ...dashboard().execution, kill_switch: false } })),
    );
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Ruang Kerja Emas" });
    fireEvent.click(screen.getByRole("button", { name: "Aktifkan penghentian darurat" }));

    expect(await screen.findByRole("button", { name: "Lepas penghentian darurat" })).toBeTruthy();
    expect(bodyOf("/api/platform/exec-kill")).toEqual({ engaged: true });
    // The engine refuses a settings change while the switch is engaged; the
    // page does not offer to send one.
    expect(screen.getByRole("button", { name: "Simpan pengaturan eksekusi" })).toHaveProperty(
      "disabled",
      true,
    );
  });

  it("records an alert kind only when the account holder opts in", async () => {
    fetchMock.mockImplementation(() => answer(dashboard()));
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Ruang Kerja Emas" });
    const stopped = screen.getByRole("checkbox", { name: "monitoring stopped" });
    expect(stopped).toHaveProperty("checked", false);
    expect(screen.getByRole("checkbox", { name: "signal eligible" })).toHaveProperty(
      "checked",
      true,
    );
    fireEvent.click(stopped);
    await waitFor(() =>
      expect(bodyOf("/api/platform/alerts-opt")).toEqual({
        kind: "MONITORING_STOPPED",
        enabled: true,
      }),
    );
  });

  it("returns to the sign-in form when the session expires mid-session", async () => {
    let signedIn = true;
    fetchMock.mockImplementation((url: string) => {
      if (url.endsWith("/exec-connect")) {
        signedIn = false;
        return answer({ error: "sign in required" }, 401);
      }
      return signedIn ? answer(dashboard()) : answer({ error: "sign in required" }, 401);
    });
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Ruang Kerja Emas" });
    fireEvent.click(screen.getByRole("button", { name: "Hubungkan akun simulasi" }));
    expect(await screen.findByRole("button", { name: "Masuk" })).toBeTruthy();
    expect(screen.getByRole("alert").textContent).toContain("sign in required");
  });

  it("names what the account holder can do when the platform is switched off", async () => {
    fetchMock.mockImplementation((url: string) =>
      url.endsWith("/dashboard") ? answer({}, 404) : answer({}, 404),
    );
    render(<AccountConsole />);
    const email = await screen.findByLabelText("Email");
    fireEvent.change(email, { target: { value: "person@example.test" } });
    fireEvent.change(screen.getByLabelText("Kata sandi"), { target: { value: "a".repeat(12) } });
    fireEvent.click(screen.getByRole("button", { name: "Masuk" }));
    expect(
      await screen.findByText("Platform akun tidak aktif di lingkungan ini"),
    ).toBeTruthy();
  });

  const ready = () => dashboard({
    execution: {
      ...dashboard().execution,
      settings: { ...dashboard().execution.settings, mode: "SIMULATED" },
      kill_switch: false,
      status: { state: "READY", reason: "Configured and connected; automatic entries not started." },
      authorization: null,
    },
  });

  it("asks for confirmation before starting automatic entries and sends nothing when declined", async () => {
    fetchMock.mockImplementation(() => answer(ready()));
    const confirm = vi.fn(() => false);
    vi.stubGlobal("confirm", confirm);
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Ruang Kerja Emas" });

    fireEvent.click(screen.getByRole("button", { name: "Mulai" }));
    expect(confirm).toHaveBeenCalledTimes(1);
    expect(String(confirm.mock.calls[0])).toContain("Hasil tidak dijamin");
    expect(fetchMock.mock.calls.some(([at]) => String(at).endsWith("/exec-control"))).toBe(false);

    confirm.mockReturnValue(true);
    fireEvent.click(screen.getByRole("button", { name: "Mulai" }));
    await waitFor(() => expect(bodyOf("/api/platform/exec-control")).toEqual({ action: "START" }));
  });

  it("shows the execution state, its reason and the missing Demo authorization", async () => {
    fetchMock.mockImplementation(() => answer(ready()));
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Ruang Kerja Emas" });

    expect(screen.getByLabelText("Status eksekusi").textContent).toContain("READY");
    expect(screen.getByLabelText("Persetujuan Demo").textContent).toContain(
      "Belum ada persetujuan operator untuk Demo",
    );
  });

  it("previews a lot from capital without saving or placing anything", async () => {
    fetchMock.mockImplementation((url: string) =>
      url.endsWith("/exec-lot-preview")
        ? answer({
          capital: "500", divisor: 100000, lot: null, blocked: true,
          detail: "Balance 500 / 100000 = 0.0050 lot, which rounds down to 0.00 — below the broker minimum 0.01.",
          volume_min: "0.01", volume_step: "0.01", volume_max: "50", note: "A preview only.",
        })
        : answer(ready()),
    );
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Ruang Kerja Emas" });

    fireEvent.change(screen.getByLabelText("Modal untuk pratinjau lot (USD)"), { target: { value: "500" } });
    fireEvent.click(screen.getByRole("button", { name: "Pratinjau lot" }));

    expect(await screen.findByText(/Hipotetis: di bawah lot minimum broker/)).toBeTruthy();
    expect(bodyOf("/api/platform/exec-lot-preview")).toEqual({ capital: "500" });
    expect(fetchMock.mock.calls.some(([at]) => /exec-(settings|control)$/.test(String(at)))).toBe(false);
  });

  it("never presents an armed Demo state as verified send readiness", async () => {
    const running = ready();
    running.execution.settings = { ...running.execution.settings, mode: "MT5_DEMO", auto_execute: true };
    running.execution.status = {
      state: "RUNNING", armed: true, reason: "Automatic entries are armed for M15.",
      send: { path: "MT5_DEMO", engine_verified: true, host_and_ea_verified: false, detail: "" },
    };
    fetchMock.mockImplementation(() => answer(running));
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Ruang Kerja Emas" });

    const send = screen.getByLabelText("Kesiapan kirim").textContent ?? "";
    expect(send).toContain("host dan EA belum terverifikasi");
    expect(send).toContain("bukan bukti order dapat terkirim");
  });

  it("shows the native Demo session with host and EA readiness never labelled verified", async () => {
    const board = ready();
    board.execution.session = {
      state: "ARMED", detail: "ACTIVE", session_id: "20261124T010000Z-0a1b2c3d",
      valid_until_utc: "2026-11-24T02:30:00+00:00", timeframes: ["M15"], max_lot: "0.10",
      max_concurrent: 2,
      policy: { review_id: "owner-policy-review", valid_until_utc: "2026-11-30T00:00:00+00:00",
        account_masked: "****258", max_session_minutes: 90 },
      readiness: { engine: "READY", host: "UNKNOWN", ea: "UNKNOWN" },
      instructions: null,
    };
    fetchMock.mockImplementation(() => answer(board));
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Ruang Kerja Emas" });

    const panel = screen.getByLabelText("Sesi eksekusi Demo").textContent ?? "";
    expect(panel).toContain("Sesi eksekusi Demo: ARMED");
    expect(panel).toContain("20261124T010000Z-0a1b2c3d");
    expect(panel).toContain("host: belum diketahui");
    expect(panel).toContain("EA: belum diketahui");
    expect(panel).toContain("hanya dari VSignal.app");
  });

  it("explains a missing Demo policy instead of offering a session", async () => {
    const board = ready();
    board.execution.session = {
      state: "OFF", detail: "NO_SESSION", session_id: null, valid_until_utc: null,
      timeframes: [], max_lot: null, max_concurrent: null, policy: null,
      readiness: { engine: "NOT_READY", host: "UNKNOWN", ea: "UNKNOWN" },
      instructions: "No owner-approved Demo execution policy is provisioned.",
    };
    fetchMock.mockImplementation(() => answer(board));
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Ruang Kerja Emas" });
    expect(screen.getByLabelText("Sesi eksekusi Demo").textContent).toContain(
      "No owner-approved Demo execution policy is provisioned.",
    );
  });

  it("disables settings the selected modes do not use", async () => {
    const board = ready();
    board.execution.settings = {
      ...board.execution.settings, lot_mode: "AUTO_COMPOUND", exit_mode: "DYNAMIC",
      session_mode: "BROKER_HOURS",
    };
    fetchMock.mockImplementation(() => answer(board));
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Ruang Kerja Emas" });

    expect(screen.getByLabelText("Lot manual")).toHaveProperty("disabled", true);
    expect(screen.getByLabelText("Jarak take profit")).toHaveProperty("disabled", true);
    expect(screen.getByLabelText("Jarak stop loss")).toHaveProperty("disabled", true);
    expect(screen.getByLabelText("Mulai sesi")).toHaveProperty("disabled", true);
    expect(screen.getByLabelText("Batas posisi bersamaan")).toHaveProperty("disabled", false);

    fireEvent.change(screen.getByLabelText("Ukuran lot"), { target: { value: "MANUAL" } });
    expect(screen.getByLabelText("Lot manual")).toHaveProperty("disabled", false);
  });

  it("sends every adaptive control to the engine and disables what a mode ignores", async () => {
    const board = ready();
    fetchMock.mockImplementation(() => answer(board));
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Ruang Kerja Emas" });
    const put = (label: string, value: string) =>
      fireEvent.change(screen.getByLabelText(label), { target: { value } });
    const off = (label: string) =>
      (screen.getByLabelText(label) as HTMLInputElement).disabled;

    expect(off("Risiko per entri %")).toBe(true);
    expect(off("Batas rugi harian USD")).toBe(true);
    put("Ukuran lot", "RISK_PCT");
    put("Satuan batas harian", "USD");
    expect(off("Risiko per entri %")).toBe(false);
    expect(off("Batas rugi harian USD")).toBe(false);
    expect(off("Batas rugi harian %")).toBe(true);
    expect(off("M15 lot manual")).toBe(true);
    put("Risiko per entri %", "0.4");
    put("Batas rugi harian USD", "25");
    put("Target laba harian USD", "40");
    put("Entri ulang", "RISK_LIMITED");
    expect(off("Entri ulang setelah stop")).toBe(true);
    put("M15 stop loss", "8");
    put("M15 entri per hari", "1");
    put("H1 arah", "SELL_ONLY");
    put("H1 aturan keluar", "DYNAMIC");
    expect(off("H1 stop loss")).toBe(true);
    expect(off("M15 stop loss")).toBe(false);
    fireEvent.click(screen.getByText("Simpan pengaturan eksekusi"));
    await waitFor(() => expect(fetchMock.mock.calls.some(
      ([url]) => String(url).includes("exec-settings"))).toBe(true));
    const call = fetchMock.mock.calls.find(([url]) => String(url).includes("exec-settings"))!;
    const sent = JSON.parse(String((call[1] as RequestInit).body));
    expect(sent).toMatchObject({
      strategy_profile: "CUSTOM", lot_mode: "RISK_PCT", risk_per_trade_pct: "0.4",
      daily_limit_unit: "USD", daily_loss_limit_usd: "25", daily_profit_target_usd: "40",
      reentry_mode: "RISK_LIMITED", sl_distance: "3.0", manual_lot: "0.01",
      m15: { sl_distance: "8", max_trades_per_day: 1, direction: null },
      h1: { direction: "SELL_ONLY", exit_mode: "DYNAMIC" },
    });
  });

  it("locks preset-owned fields with the reason and restores them under CUSTOM", async () => {
    const board = ready();
    fetchMock.mockImplementation(() => answer(board));
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Ruang Kerja Emas" });
    const profile = screen.getByLabelText("Profil strategi");
    fireEvent.change(profile, { target: { value: "CONSERVATIVE" } });
    for (const label of ["Ukuran lot", "Aturan keluar", "Entri ulang", "Jarak stop loss",
      "M15 stop loss", "H1 arah"]) {
      expect(screen.getByLabelText(label)).toHaveProperty("disabled", true);
    }
    expect(screen.getAllByText(/ditetapkan profil CONSERVATIVE/).length).toBeGreaterThan(5);
    expect(screen.getByLabelText("Keterangan profil").textContent).toContain("BELUM TERVALIDASI untuk keuntungan");
    expect(screen.getByLabelText("Eksekusi")).toHaveProperty("disabled", false);
    fireEvent.change(profile, { target: { value: "CUSTOM" } });
    expect(screen.getByLabelText("Jarak stop loss")).toHaveProperty("disabled", false);
  });

  it("shows effective limits, block reasons and that no strategy passed", async () => {
    const board = ready();
    const frame = {
      enabled: true,
      effective: {
        direction: "BOTH" as const, lot_mode: "MANUAL" as const, manual_lot: "0.01",
        risk_per_trade_pct: "0.5", exit_mode: "MANUAL" as const, sl_distance: "8",
        tp_distance: "12", reentry_mode: "OFF" as const, max_reentry_after_sl: 1,
        max_trades_per_day: 1, max_concurrent: 1, max_spread: "0.5", max_exposure_lots: "0.1",
        daily_limit_unit: "PCT" as const,
      },
      timeframe_trades_cap: null, owner_policy_binds: ["daily_risk_remaining"], max_spread: "0.30",
      daily_loss_limit: "200.00", daily_profit_target: "300.00",
      daily_risk_used: "10.00", daily_risk_remaining: "190.00", trades_remaining: 0,
      positions_remaining: 1, exposure_lots_remaining: "0.09",
      sides: {
        BUY: { blocked: true, lot: "0.01", sl: null, tp: null },
        SELL: { blocked: true, lot: null, sl: null, tp: null },
      },
      blocks: [{ gate: "Trades today", detail: "1 of 1 entries claimed today" }],
    };
    board.execution.limits = {
      available: true, profile: "CONSERVATIVE", day_open_equity: "10000", realized_today: "-10",
      timeframes: { M15: frame, H1: frame },
    };
    const r = {
      trades: 10, win_rate_pct: 40, expectancy_r: -0.1, profit_factor: 0.8, max_drawdown_r: 9,
    };
    const row = {
      baseline_2022_2025: r, baseline_holdout_2026: r, preset_distances_2022_2025: r,
      best_rejected: {
        name: "X", status: "REJECTED", holdout_2026: r, pooled_oos: r, failed_gates: ["pf"],
      },
    };
    board.performance.research = {
      verdict: "NO_STRATEGY_PASSED", holdout: "2026", timeframes: { M15: row, H1: row },
    };
    fetchMock.mockImplementation(() => answer(board));
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Ruang Kerja Emas" });
    const text = screen.getByLabelText("Batas risiko efektif").textContent!;
    expect(text).toContain("sisa risiko harian 190.00 dari 200.00");
    expect(text).toContain("Trades today: 1 of 1 entries claimed today");
    expect(text).toContain("Tidak ada strategi yang lulus");
    expect(text).toContain("Dibatasi kebijakan pemilik: risiko harian");
    expect(text).toContain("spread maks 0.30");
    expect(text).toContain("Empat jenis bukti tidak pernah digabung");
  });

  it("keeps simulated and Demo results apart per timeframe", async () => {
    const board = ready();
    const item = (net: string) => ({
      closed_trades: 2, wins: 1, losses: 1, targets: 1, stops: 1, net, win_rate: "50.0",
      blocked: 0, limitations: "small",
    });
    board.performance.by_timeframe.M15 = {
      ...figures, intents: null, blocked: null, closed_trades: null, wins: null, losses: null,
      targets: null, stops: null, net: null, win_rate: null, account_mode: null,
      limitations: "MT5_DEMO and SIMULATED results are kept apart below.",
      by_account_mode: { MT5_DEMO: item("-9.05"), SIMULATED: item("4.00") },
    };
    const day = (realized: string) => ({
      entries: 1, closed: 1, targets: 0, stops: 1, blocked: 0, realized,
    });
    board.execution.day = {
      entries: 2, realized: "-5.05",
      by_account_mode: { MT5_DEMO: day("-9.05"), SIMULATED: day("4.00") },
    };
    fetchMock.mockImplementation(() => answer(board));
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Ruang Kerja Emas" });
    expect(screen.getByLabelText("M15 MT5_DEMO").textContent).toContain("net -9.05");
    expect(screen.getByLabelText("M15 SIMULATED").textContent).toContain("net 4.00");
    const m15 = screen.getByLabelText("M15 MT5_DEMO").parentElement!;
    for (const total of ["Transaksi selesai", "Menang / kalah", "Target / stop", "Net"]) {
      expect(within(m15).queryByText(total)).toBeNull();
    }
    expect(screen.getByText("Hari ini · MT5_DEMO")).toBeTruthy();
    expect(screen.getByText("Hari ini · SIMULATED")).toBeTruthy();
    expect(screen.queryByText("Hasil hari ini")).toBeNull();
    expect(screen.queryByText("-5.05")).toBeNull();
  });
});
