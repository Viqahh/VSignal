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
    vi.stubGlobal("scrollTo", vi.fn());
    window.history.replaceState(null, "", "/gold");
    // jsdom has no modal dialogs; showing one is all these tests need.
    HTMLDialogElement.prototype.showModal = function showModal() { this.open = true; };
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

  const open = (tab: string) => fireEvent.click(screen.getByRole("tab", { name: tab }));
  const group = (name: string) => within(screen.getByRole("group", { name }));
  const pick = (name: string, option: string) =>
    fireEvent.click(group(name).getByRole("radio", { name: option }));
  const put = (label: string, value: string) =>
    fireEvent.change(screen.getByLabelText(label, { exact: true }), { target: { value } });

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

    expect(await screen.findByRole("heading", { name: "Gold Monitor" })).toBeTruthy();
    expect(bodyOf("/api/platform/login")).toEqual({
      email: "person@example.test",
      password: "a".repeat(12),
    });
    expect(screen.getByText("XAU/USD · M15 dan H1")).toBeTruthy();
    expect(screen.getByRole("tab", { name: "Overview" })).toHaveAttribute("aria-selected", "true");
  });

  it("says plainly that the deployment is synthetic and that no order is sent", async () => {
    fetchMock.mockImplementation(() => answer(dashboard()));
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Gold Monitor" });
    expect(screen.getByText(/Lingkungan sintetis\./)).toBeTruthy();
    expect(screen.getByText("Pengiriman Demo: Nonaktif.")).toBeTruthy();
    expect(screen.getByText("Hanya dicatat.")).toBeTruthy();
    open("Kinerja");
    expect(screen.getByRole("tab", { name: "Trading Performance" })).toHaveAttribute("aria-selected", "true");
  });

  it("starts monitoring for the timeframe on screen, and the host does the observing", async () => {
    fetchMock.mockImplementation((url: string) =>
      url.endsWith("/monitoring")
        ? answer(dashboard({ monitoring: { M15: monitoring(), H1: monitoring({ enabled: true, state: "RUNNING", detail: "on", approval: { approval_id: "approved", valid_until_utc: "later", active: true } }) } }))
        : answer(dashboard({ monitoring: { M15: monitoring(), H1: monitoring({ approval: { approval_id: "approved", valid_until_utc: "later", active: true } }) } })),
    );
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Gold Monitor" });
    open("Monitoring");
    const h1 = within(screen.getByRole("region", { name: "Pemantauan H1" }));
    fireEvent.click(h1.getByRole("button", { name: "Mulai pemantauan otomatis" }));

    await waitFor(() => expect(h1.getByText("Berjalan")).toBeTruthy());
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
    await screen.findByRole("heading", { name: "Gold Monitor" });
    open("Monitoring");
    const card = within(screen.getByRole("region", { name: `Pemantauan ${frame}` }));
    expect(card.getByText("Diblokir")).toBeTruthy();
    expect(card.getByText(`Otorisasi ${frame} diperlukan; pemantauan tidak aktif.`)).toBeTruthy();
    expect(card.getByRole("button", { name: "Mulai pemantauan otomatis" })).toBeDisabled();
    expect(card.getByRole("button", { name: "Periksa sekarang" })).toBeDisabled();
    expect(urls()).not.toContain("/api/platform/monitoring");
  });

  it("shows the enrollment command without ever showing an agent token", async () => {
    fetchMock.mockImplementation((url: string) =>
      url.endsWith("/agents-enroll")
        ? answer({ enrollment_code: "CODE-123" })
        : answer(dashboard()),
    );
    render(<AccountConsole accountOnly />);
    await screen.findByText("Akun Victory AI");
    fireEvent.click(screen.getByRole("button", { name: "Daftarkan host" }));

    expect(
      await screen.findByText("python -m mt5.vsignal_agent enroll --code CODE-123"),
    ).toBeTruthy();
    expect(screen.getByText(/tidak melewati halaman ini/)).toBeTruthy();
  });

  it("keeps account management off the monitoring workspace", async () => {
    fetchMock.mockImplementation(() => answer(dashboard()));
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Gold Monitor" });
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
    open("Peringatan Pintar");
    fireEvent.click(screen.getByRole("button", { name: "Simpan ID" }));
    await waitFor(() => expect(bodyOf("/api/platform/alerts-mobile"))
      .toEqual({ enabled: true, metaquotes_id: "ABCD1234" }));
    expect(await screen.findByText("MT5 Mobile disiapkan. Pengiriman tetap nonaktif.")).toBeTruthy();
    expect(screen.queryByText("ABCD1234")).toBeNull();
  });

  it("explains why a notification cannot be sent, filters history and marks it read", async () => {
    const row = { severity: "INFO", detail: "d", channel: "OUTBOX", delivery: "RECORDED", attempts: 1, last_error: null,
      created_utc: "2026-11-25T03:00:00+00:00", read_utc: null };
    fetchMock.mockImplementation(() => answer(dashboard({ alerts: {
      ...dashboard().alerts,
      summary: { unread: 2 },
      recent: [
        { ...row, id: 2, kind: "EXECUTION_FILLED", subject: "H1 SELL position opened",
          context: { timeframe: "H1", evidence: "SIMULATED" }, mobile_state: "TERMINAL_ACCEPTED_UNVERIFIED" },
        { ...row, id: 1, kind: "BROKER_DATA_STALE", subject: "M15 capture is not fresh", severity: "WARNING",
          context: { timeframe: "M15" } },
      ],
      mobile: { enabled: true, id_suffix: "1234", state: "PREPARED_DISABLED" },
      timeframes: { M15: true, H1: false },
      readiness: { state: "DISABLED", can_test: false, handset_verified_at: null, host: "mac", gates: [
        { code: "ENGINE_AUTHORIZED", state: "BLOCK" }, { code: "EA_READY", state: "UNKNOWN" }] },
      proposed: ["BROKER_SIGNAL_OBSERVED"],
      last_test: { alert_id: 9, state: "TERMINAL_ACCEPTED_UNVERIFIED", created_utc: "2026-11-25T03:00:00+00:00", current_pairing: false },
    } })));
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Gold Monitor" });
    open("Peringatan Pintar");
    expect(screen.getByRole("button", { name: "Kirim pesan uji" })).toHaveProperty("disabled", true);
    expect(screen.getByText(/Tidak ada pesan yang keluar dari host ini/)).toBeTruthy();
    expect(screen.getByText(/memerlukan UAT terkontrol/)).toBeTruthy();
    // A test of an earlier device cannot be confirmed, and a proposed kind cannot be switched on.
    expect(screen.queryByRole("button", { name: /tampil di ponsel saya/ })).toBeNull();
    expect(screen.getByRole("checkbox", { name: /Pengamatan BUY\/SELL broker/ })).toHaveProperty("disabled", true);
    expect(screen.getAllByText("Simulasi").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/belum terbukti sampai di ponsel/).length).toBeGreaterThan(0);
    expect(screen.getByRole("checkbox", { name: "Peringatan H1" })).toHaveProperty("checked", false);
    fireEvent.change(screen.getByLabelText("Timeframe peringatan"), { target: { value: "H1" } });
    expect(screen.queryByText("M15 capture is not fresh")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Tandai dibaca: Order terisi" }));
    await waitFor(() => expect(bodyOf("/api/platform/alerts-read")).toEqual({ ids: [2], read: true }));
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
    open("Auto Trading");
    expect(group("Eksekusi").getByRole("radio", { name: "MT5 Demo" })).toBeEnabled();
    expect(screen.getByText("Pengiriman Demo: Siap.")).toBeTruthy();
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
    fireEvent.click(await screen.findByText("Lihat pratinjau BUY 0,01 lot"));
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
    await screen.findByRole("heading", { name: "Gold Monitor" });
    fireEvent.click(screen.getByRole("button", { name: "Aktifkan penghentian darurat" }));

    await screen.findByText("Darurat aktif");
    open("Auto Trading");
    expect(screen.getByRole("button", { name: "Lepas untuk simulasi" })).toBeTruthy();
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
    await screen.findByRole("heading", { name: "Gold Monitor" });
    open("Peringatan Pintar");
    const stopped = screen.getByRole("checkbox", { name: "Pemantauan berhenti" });
    expect(stopped).toHaveProperty("checked", false);
    expect(screen.getByRole("checkbox", { name: "Sinyal memenuhi syarat" })).toHaveProperty(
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
    await screen.findByRole("heading", { name: "Gold Monitor" });
    fireEvent.click(screen.getByText("Hubungkan akun simulasi"));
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
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Gold Monitor" });
    open("Auto Trading");
    const started = () => fetchMock.mock.calls.some(([at]) => String(at).endsWith("/exec-control"));

    fireEvent.click(screen.getByRole("button", { name: "Mulai" }));
    const dialog = screen.getByRole("dialog", { name: "Mulai entri otomatis Simulasi?" });
    expect(dialog.textContent).toContain("Hasil tidak dijamin");
    fireEvent.click(within(dialog).getByRole("button", { name: "Batal" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(started()).toBe(false);

    fireEvent.click(screen.getByRole("button", { name: "Mulai" }));
    fireEvent.click(screen.getByRole("button", { name: "Ya, mulai" }));
    await waitFor(() => expect(bodyOf("/api/platform/exec-control")).toEqual({ action: "START" }));
  });

  it("warns before and while entries without SL and TP are chosen, and saves the capital", async () => {
    fetchMock.mockImplementation(() => answer(ready()));
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Gold Monitor" });
    open("Auto Trading");
    expect(screen.queryByText(/TANPA SL\/TP: broker tidak membatasi/)).toBeNull();
    const choose = (name: string, value: string) =>
      fireEvent.change(screen.getByLabelText(name), { target: { value } });
    choose("Aturan keluar", "NONE");
    expect(screen.getByText(/TANPA SL\/TP: broker tidak membatasi/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Jarak stop loss")).toBeNull();
    choose("Ukuran lot", "AUTO_COMPOUND");
    fireEvent.change(screen.getByLabelText("Modal awal (USD)"), { target: { value: "1000" } });
    fireEvent.click(screen.getByRole("button", { name: /Simpan/ }));
    await vi.waitFor(() => {
      const call = fetchMock.mock.calls.find(([url]) => String(url).includes("exec-settings"));
      expect(JSON.parse(String(call?.[1]?.body))).toMatchObject({ exit_mode: "NONE", starting_capital: "1000" });
    });
  });

  it.each([
    ["the native session is missing", { session: "OFF" as const, state: "READY" as const }, "Mulai sesi Demo dari Victory AI app"],
    ["the engine blocks execution", { session: "READY" as const, state: "BLOCKED" as const }, "Demo sending lacks"],
  ])("does not offer Start in Demo when %s", async (_name, { session, state }, why) => {
    const board = ready();
    board.execution.settings = { ...board.execution.settings, mode: "MT5_DEMO" };
    board.execution.status = { state, reason: "Demo sending lacks something new." };
    board.execution.session = {
      state: session, detail: "NO_SESSION", session_id: null, valid_until_utc: null, timeframes: [],
      max_lot: null, max_concurrent: null, policy: null,
      readiness: { engine: "NOT_READY", host: "UNKNOWN", ea: "UNKNOWN" }, instructions: null,
    };
    fetchMock.mockImplementation(() => answer(board));
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Gold Monitor" });
    open("Auto Trading");
    expect(screen.getByRole("button", { name: "Mulai" })).toBeDisabled();
    expect(screen.getByLabelText("Status formulir").textContent).toContain(why);
  });

  it("shows the execution state, its reason and the missing Demo authorization", async () => {
    fetchMock.mockImplementation(() => answer(ready()));
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Gold Monitor" });

    expect(screen.getByLabelText("Rincian status eksekusi").textContent).toContain("Siap");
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
    await screen.findByRole("heading", { name: "Gold Monitor" });

    put("Ukuran lot", "AUTO_COMPOUND");
    fireEvent.change(screen.getByLabelText("Modal untuk pratinjau lot (USD)"), { target: { value: "500" } });
    fireEvent.click(screen.getByText("Pratinjau lot"));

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
    await screen.findByRole("heading", { name: "Gold Monitor" });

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
    await screen.findByRole("heading", { name: "Gold Monitor" });

    const panel = screen.getByLabelText("Sesi eksekusi Demo").textContent ?? "";
    expect(panel).toContain("Sesi eksekusi Demo: Aktif (armed)");
    expect(panel).toContain("20261124T010000Z-0a1b2c3d");
    expect(panel).toContain("host: belum diketahui");
    expect(panel).toContain("EA: belum diketahui");
    expect(panel).toContain("hanya dari Victory AI app");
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
    await screen.findByRole("heading", { name: "Gold Monitor" });
    expect(screen.getByLabelText("Sesi eksekusi Demo").textContent).toContain(
      "No owner-approved Demo execution policy is provisioned.",
    );
  });

  const loaded = async (board: Dashboard) => {
    fetchMock.mockImplementation(() => answer(board));
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Gold Monitor" });
    open("Auto Trading");
  };
  const saveForm = async () => {
    fireEvent.click(screen.getByLabelText("Simpan pengaturan eksekusi"));
    await waitFor(() => expect(urls()).toContain("/api/platform/exec-settings"));
    return bodyOf("/api/platform/exec-settings");
  };
  const shown = (label: string) => screen.queryByLabelText(label, { exact: true }) !== null;

  it("shows only the settings the selected modes use", async () => {
    const board = ready();
    board.execution.settings = { ...board.execution.settings, lot_mode: "AUTO_COMPOUND", exit_mode: "DYNAMIC" };
    await loaded(board);
    for (const label of ["Lot manual", "Jarak take profit", "Jarak stop loss", "Mulai sesi", "Batas rugi harian USD", "Risiko per entri %"]) {
      expect(shown(label), label).toBe(false);
    }
    expect(shown("Batas posisi bersamaan")).toBe(true);
    put("Ukuran lot", "MANUAL");
    put("Aturan keluar", "MANUAL");
    put("Sesi perdagangan", "CUSTOM");
    for (const label of ["Lot manual", "Jarak take profit", "Jarak stop loss", "Mulai sesi", "Akhir sesi"]) {
      expect(shown(label), label).toBe(true);
    }
    expect(screen.queryByLabelText("Pratinjau lot")).toBeNull();
  });

  it("sends every adaptive control to the engine and keeps hidden values", async () => {
    await loaded(ready());
    put("Ukuran lot", "RISK_PCT");
    put("Risiko per entri %", "0.4");
    pick("Satuan batas harian", "USD");
    expect(shown("Batas rugi harian %")).toBe(false);
    put("Batas rugi harian USD", "25");
    put("Target laba harian USD", "40");
    put("Entri ulang", "RISK_LIMITED");
    expect(shown("Jumlah entri ulang")).toBe(false);
    open("M15");
    fireEvent.click(screen.getByLabelText("M15 gunakan pengaturan umum"));
    expect(shown("M15 lot manual")).toBe(false);
    fireEvent.click(screen.getByLabelText("M15 stop loss ikuti umum"));
    put("M15 stop loss", "8");
    fireEvent.click(screen.getByLabelText("M15 entri per hari ikuti umum"));
    put("M15 entri per hari", "1");
    open("H1");
    fireEvent.click(screen.getByLabelText("H1 gunakan pengaturan umum"));
    put("H1 arah", "SELL_ONLY");
    put("H1 aturan keluar", "DYNAMIC");
    expect(shown("H1 stop loss")).toBe(false);
    expect(await saveForm()).toMatchObject({
      strategy_profile: "CUSTOM", lot_mode: "RISK_PCT", risk_per_trade_pct: "0.4",
      daily_limit_unit: "USD", daily_loss_limit_usd: "25", daily_profit_target_usd: "40",
      daily_loss_limit_pct: "2.0", reentry_mode: "RISK_LIMITED", max_reentry_after_sl: 1,
      sl_distance: "3.0", manual_lot: "0.01",
      m15: { sl_distance: "8", tp_distance: null, max_trades_per_day: 1, direction: null },
      h1: { direction: "SELL_ONLY", exit_mode: "DYNAMIC" },
    });
  });

  it("states inherited M15/H1 values and restores an override that was switched off", async () => {
    const board = ready();
    board.execution.settings = { ...board.execution.settings, m15: {
      direction: null, exit_mode: null, sl_distance: "2", tp_distance: null, manual_lot: null,
      max_trades_per_day: null, max_spread: null,
    } };
    await loaded(board);
    open("M15");
    // A partial override loads as one: its own value editable, the rest visibly inherited.
    expect(screen.getByLabelText("M15 stop loss")).toHaveValue(2);
    expect(screen.getByLabelText("M15 take profit")).toHaveValue(5);
    expect(screen.getByLabelText("M15 take profit")).toBeDisabled();
    expect(screen.getByLabelText("Efektif M15").textContent).toContain("TP 5.0 | SL 2");
    fireEvent.click(screen.getByLabelText("M15 gunakan pengaturan umum"));
    expect(screen.getByLabelText("Efektif M15").textContent).toContain("TP 5.0 | SL 3.0");
    fireEvent.click(screen.getByLabelText("M15 gunakan pengaturan umum"));
    expect(screen.getByLabelText("M15 stop loss")).toHaveValue(2);
    expect(screen.getByLabelText("Status formulir").textContent).toContain("tersimpan");
    open("H1");
    expect(screen.getByLabelText("H1 gunakan pengaturan umum")).toBeChecked();
    expect(shown("H1 stop loss")).toBe(false);
  });

  it("shows a preset's effective values and never overwrites the custom ones", async () => {
    const board = ready();
    board.execution.settings = { ...board.execution.settings, reentry_mode: "LIMITED", max_trades_per_day: 4 };
    await loaded(board);
    pick("Profil strategi", "Conservative");
    for (const label of ["Ukuran lot", "Aturan keluar", "Entri ulang", "Jarak stop loss"]) {
      expect(shown(label), label).toBe(false);
    }
    expect(screen.getByLabelText("Efektif profil M15").textContent).toContain("8 / 12");
    expect(screen.getByLabelText("Efektif profil H1").textContent).toContain("16 / 24");
    expect(screen.getByLabelText("Keterangan profil").textContent).toContain("BELUM TERVALIDASI untuk keuntungan");
    expect(shown("Batas spread")).toBe(true);
    const sent = await saveForm();
    expect(sent).toEqual({ ...board.execution.settings, strategy_profile: "CONSERVATIVE" });
    pick("Profil strategi", "Custom");
    expect(screen.getByLabelText("Jarak stop loss")).toHaveValue(3);
  });

  it("keeps legacy targets until an owner chooses RR and saves that account's choice", async () => {
    const board = ready();
    await loaded(board);
    expect(screen.getByLabelText("Efektif profil M15").textContent).toContain("3.0 / 5.0");
    fireEvent.click(group("Risk : Reward").getByRole("button", { name: "1:2" }));
    expect(screen.getByLabelText("Efektif profil M15").textContent).toContain("3.0 / 6");
    expect(screen.getByLabelText("Efektif profil H1").textContent).toContain("3.0 / 6");
    pick("Profil strategi", "Balanced");
    expect(screen.getByLabelText("Efektif profil M15").textContent).toContain("8 / 16");
    expect(screen.getByLabelText("Efektif profil H1").textContent).toContain("16 / 32");
    expect(await saveForm()).toMatchObject({ strategy_profile: "BALANCED", rr_ratio: "2", tp_distance: "5.0" });
    pick("Profil strategi", "Custom");
    fireEvent.click(group("Risk : Reward").getByRole("button", { name: "TP manual" }));
    expect(screen.getByLabelText("Efektif profil M15").textContent).toContain("3.0 / 5.0");
  });

  it("keeps unsaved edits through tabs and a poll, and refuses Start until they are saved", async () => {
    await loaded(ready());
    put("Jarak stop loss", "2.5");
    open("Kinerja");
    fireEvent.click(screen.getByRole("button", { name: "Muat ulang" }));
    await waitFor(() => expect(urls().filter((at) => at.endsWith("/dashboard")).length).toBeGreaterThan(1));
    open("Auto Trading");
    await waitFor(() => expect(screen.getByLabelText("Jarak stop loss")).toHaveValue(2.5));
    expect(screen.getByLabelText("Status formulir").textContent).toContain("belum disimpan");
    expect(screen.getByRole("button", { name: "Mulai" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Reset" }));
    expect(screen.getByLabelText("Jarak stop loss")).toHaveValue(3);
    expect(screen.getByRole("button", { name: "Mulai" })).toBeEnabled();
  });

  it("names an invalid value and sends nothing", async () => {
    await loaded(ready());
    put("Batas posisi bersamaan", "3");
    expect(screen.getByLabelText("Status formulir").textContent).toContain("Maks. posisi bersamaan: maksimal 2");
    expect(screen.getByLabelText("Simpan pengaturan eksekusi")).toBeDisabled();
    put("Batas posisi bersamaan", "");
    expect(screen.getByLabelText("Status formulir").textContent).toContain("isi angka");
    expect(urls()).not.toContain("/api/platform/exec-settings");
  });

  it.each([
    ["a mode", () => { put("Jarak stop loss", "0"); put("Aturan keluar", "DYNAMIC"); }, "Stop loss (tersembunyi)", "sl_distance"],
    ["a profile", () => { put("Lot manual", "0"); pick("Profil strategi", "Balanced"); }, "Lot manual (tersembunyi)", "manual_lot"],
    ["the limit unit", () => { put("Batas rugi harian %", ""); pick("Satuan batas harian", "USD"); }, "Batas rugi harian % (tersembunyi)", "daily_loss_limit_pct"],
  ])("reveals and corrects exactly the value hidden by %s", async (_name, hide, label, key) => {
    const board = ready();
    await loaded(board);
    hide();
    expect(screen.getByLabelText("Simpan pengaturan eksekusi")).toBeDisabled();
    expect(shown(label)).toBe(false);
    fireEvent.click(screen.getByText("Tampilkan & perbaiki"));
    expect(screen.getByLabelText(label)).toHaveFocus();
    put(label, "1.5");
    // It stays open while typing, and nothing else changed.
    expect(screen.getByLabelText(label)).toBeTruthy();
    const sent = await saveForm();
    expect(sent[key]).toBe("1.5");
    const saved = board.execution.settings as unknown as Record<string, unknown>;
    const other = Object.keys(sent).filter((name) => name !== key && sent[name] !== null && sent[name] !== saved[name]
      && typeof sent[name] !== "object");
    expect(other).toHaveLength(1); // only the mode, profile or unit the owner chose
  });

  it("reveals a value inside a collapsed section or another timeframe tab", async () => {
    await loaded(ready());
    put("Batas spread", "0");
    fireEvent.click(screen.getByText("Tampilkan & perbaiki"));
    expect(screen.getByLabelText("Batas spread")).toHaveFocus();
    expect(screen.getByLabelText("Batas spread").closest("details")).toHaveProperty("open", true);
    put("Batas spread", "0.4");
    open("H1");
    fireEvent.click(screen.getByLabelText("H1 gunakan pengaturan umum"));
    fireEvent.click(screen.getByLabelText("H1 stop loss ikuti umum"));
    put("H1 stop loss", "0");
    open("M15");
    fireEvent.click(screen.getByText("Tampilkan & perbaiki"));
    expect(screen.getByLabelText("H1 stop loss")).toHaveFocus();
    expect(screen.queryByText("Perbaiki nilai tersembunyi")).toBeNull();
    pick("Profil strategi", "Conservative");
    fireEvent.click(screen.getByText("Tampilkan & perbaiki"));
    put("H1 Stop loss (tersembunyi)", "7");
    expect(await saveForm()).toMatchObject({ strategy_profile: "CONSERVATIVE", max_spread: "0.4", h1: { sl_distance: "7", tp_distance: null } });
  });

  it("describes Dynamic as the engine computes it", async () => {
    await loaded(ready());
    put("Aturan keluar", "DYNAMIC");
    const body = document.body.textContent ?? "";
    expect(body).toContain("SL terbesar dari 1,5 × ATR(14) atau 2 × spread; TP 2 × SL");
    expect(body).toContain("15 candle broker tertutup berurutan");
  });

  it.each([
    ["SIMULATED" as const, "Kapasitas simulasi", "kebijakan pemilik tidak diterapkan pada angka ini"],
    ["DISABLED" as const, "Pratinjau pengaturan", "kebijakan pemilik tidak diterapkan pada angka ini"],
    ["MT5_DEMO" as const, "Batas efektif MT5 Demo", "Yang lebih ketat dari pengaturan Anda dan kebijakan pemilik"],
  ])("names what the %s limits were computed under", async (mode, name, detail) => {
    const board = ready();
    board.execution.settings = { ...board.execution.settings, mode };
    board.execution.owner_policy = {
      max_cash_loss_per_order: "10", max_daily_loss: "30", max_trades_per_day: 3,
      max_exposure_lots: "0.02", max_lot: "0.01", max_concurrent: 1, current: true,
    };
    board.execution.limits = { available: true, profile: "CUSTOM", day_open_equity: "1000", realized_today: "0",
      timeframes: { M15: {
        enabled: true, effective: { ...board.execution.settings }, timeframe_trades_cap: null, owner_policy_binds: [],
        daily_loss_limit: "20", daily_profit_target: "30", daily_risk_used: "0", daily_risk_remaining: "20",
        trades_remaining: 2, positions_remaining: 2, exposure_lots_remaining: "1", blocks: [],
        sides: { BUY: { blocked: false, lot: "0.01", sl: null, tp: null }, SELL: { blocked: false, lot: "0.01", sl: null, tp: null } },
      } } };
    await loaded(board);
    const card = screen.getByRole("region", { name: "Status Risiko Hari Ini" }).textContent!;
    expect(card).toContain(name);
    expect(card).toContain(detail);
    expect(card.includes("Batas pemilik di MT5 Demo terpisah: rugi harian $30")).toBe(mode !== "MT5_DEMO");
    expect(screen.getByLabelText("Batas risiko efektif").textContent).toContain(name);
  });

  it("warns where the owner policy is stricter than the form", async () => {
    const board = ready();
    board.execution.owner_policy = {
      max_cash_loss_per_order: "10", max_daily_loss: "30", max_trades_per_day: 3,
      max_exposure_lots: "0.02", max_lot: "0.01", max_concurrent: 1, current: true,
    };
    await loaded(board);
    expect(screen.getByText("Kebijakan pemilik 0.02 tetap berlaku di MT5 Demo.")).toBeTruthy();
    expect(screen.getAllByLabelText("Kebijakan pemilik")[0].textContent).toContain("$30");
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
      data_quality: {
        interval: "2023-10-02..2024-01-26", verdict_changed: false,
        corrected_baseline_expectancy_r: { M15: -0.21, H1: -0.152 },
      },
      corrected: {
        source: "docs/STRATEGY_INTELLIGENCE_V2_REPORT.md", method: "quarantined-v2",
        verdict: "NO_CANDIDATE_PASSED",
        timeframes: { M15: { baseline: { ...r, expectancy_ci95: [-0.2, 0] },
          candidate: { ...r, name: "X", sample: "2022–2025", expectancy_ci95: [-0.2, 0] },
          candidate_oos: { ...r, name: "X", sample: "Pooled", expectancy_ci95: [-0.2, 0] } },
          H1: { baseline: { ...r, expectancy_ci95: [-0.2, 0] },
            candidate: { ...r, name: "X", sample: "2022–2025", expectancy_ci95: [-0.2, 0] },
            candidate_oos: { ...r, name: "X", sample: "Pooled", expectancy_ci95: [-0.2, 0] } } },
      },
    };
    fetchMock.mockImplementation(() => answer(board));
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Gold Monitor" });
    const text = screen.getByLabelText("Batas risiko efektif").textContent!;
    expect(text).toContain("$190.00 dari $200.00");
    expect(text).toContain("Batas entri hari ini tercapai1 of 1 entries claimed today");
    expect(text).toContain("Dibatasi kebijakan pemilik: risiko harian");
    expect(text).toContain("Spread maks.0.30");
    open("Kinerja");
    fireEvent.click(screen.getByRole("tab", { name: "Strategy Research" }));
    const history = screen.getByRole("region", { name: "Backtest historis · data terkoreksi" }).textContent!;
    expect(history).toContain("Tidak ada strategi yang lolos");
    expect(history).toContain("X · 2022–25");
    expect(history).toContain("Koreksi: 83 hari");
    expect(screen.getByText(/Metode dan angka terbitan awal/)).toBeTruthy();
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
    board.performance.analytics = {
      "MT5_DEMO:ALL:ALL": { since_utc: null, closed_trades: 2, net: "-9.05", win_rate: "50.0", profit_factor: "0.80", max_drawdown: "9.05", curve: [] },
      "SIMULATED:ALL:ALL": { since_utc: null, closed_trades: 2, net: "4.00", win_rate: "50.0", profit_factor: "1.20", max_drawdown: "2.00", curve: [] },
    };
    fetchMock.mockImplementation(() => answer(board));
    render(<AccountConsole />);
    await screen.findByRole("heading", { name: "Gold Monitor" });
    open("Kinerja");
    const result = screen.getByRole("region", { name: "Hasil trading" });
    expect(result.textContent).toContain("-9.05");
    expect(result.textContent).not.toContain("4.00");
    fireEvent.change(screen.getByRole("combobox", { name: "Jenis bukti" }), { target: { value: "SIMULATED" } });
    expect(result.textContent).toContain("4.00");
    expect(result.textContent).not.toContain("-9.05");
    expect(screen.getByText("Hari ini · MT5 Demo")).toBeTruthy();
    expect(screen.getByText("Hari ini · Simulasi")).toBeTruthy();
    expect(screen.queryByText("Hasil hari ini")).toBeNull();
    expect(screen.queryByText("-5.05")).toBeNull();
  });
});
