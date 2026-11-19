import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { GET, POST } from "../../app/api/local-gold/[action]/route";
import { GoldMonitor } from "../../app/gold/GoldMonitor";
import type { ExecView, View } from "../../app/gold/types";

const token = "o".repeat(32);
const context = (action: string) => ({ params: Promise.resolve({ action }) });

const view: View = {
  timeframe: "M15",
  running: false, consent: false, device_bound: false, verification: "VERIFIED",
  reason: "Approved M15 broker comparison passed",
  broker: { server: "Monex-Demo", symbol: "XAUUSD.m", bid: "2700.00", ask: "2700.30",
    closed_open_server: "2026-09-23T09:45:00" },
  reference: null,
  decision: { direction: "BUY", generated_at: "2026-09-23T12:00:00+00:00",
    latest_observation: "2026-09-23T11:45:00+00:00", entry: "2700.10" },
  alert: "SUPPRESSED", delivery: "DISABLED", simulated: true,
};

const exec: ExecView = {
  simulated: true,
  execution_authorization: { simulated: "AVAILABLE", mt5_demo: "NOT_AUTHORIZED", live: "LOCKED" },
  connection: { kind: "SIMULATED", state: "CONNECTED", error: null },
  account: { login_masked: "SIM-****0001", server: "VSIGNAL-Simulated", currency: "USD",
    is_demo: true, balance: "1000.00", equity: "1000.00", free_margin: "970.00", leverage: 100,
    provenance: "SIMULATED", read_at_utc: "2026-09-23T12:00:00+00:00" },
  symbol_spec: { symbol: "XAUUSD.m", volume_min: "0.01", volume_step: "0.01", volume_max: "50.00",
    contract_size: "100", digits: 2, commission_per_lot: "7.00", trade_allowed: true },
  quote: { bid: "2700.00", ask: "2700.30", at_utc: "2026-09-23T12:00:00+00:00" },
  candles: [
    { open_utc: "2026-09-23T11:30:00+00:00", open: "2698.00", high: "2702.00", low: "2697.00", close: "2701.00" },
    { open_utc: "2026-09-23T11:45:00+00:00", open: "2701.00", high: "2703.00", low: "2699.00", close: "2700.00" },
  ],
  positions: [],
  settings: { mode: "SIMULATED", direction: "BOTH", lot_mode: "AUTO_COMPOUND",
    manual_lot: "0.01", equity_divisor: 100000, exit_mode: "MANUAL", tp_distance: "6",
    sl_distance: "4", session_mode: "BROKER_HOURS", session_start: "08:00", session_end: "22:00",
    daily_profit_target_pct: "3", daily_loss_limit_pct: "2", max_trades_per_day: 2,
    max_concurrent: 1, cooldown_minutes_after_tp: 60, max_reentry_after_sl: 1 },
  kill_switch: false,
  plan: { allowed: true, lot: "0.01", sl: "2696.30", tp: "2706.30", reference_price: "2700.30",
    gates: [
      { name: "Kill switch", state: "PASS", detail: "Released." },
      { name: "Volume rules", state: "PASS", detail: "Equity 1000.00 / 100000 rounded down." },
    ] },
  signal: { direction: "BUY", bar_open_utc: "2026-09-23T11:45:00+00:00", entry: "2700.10",
    verification: "VERIFIED" },
  orders: [
    { intent_id: "SIMULATED:BUY:2026-09-23T11:45:00+00:00", created: "2026-09-23T12:00:00+00:00",
      trade_day: "2026-09-23", account_mode: "SIMULATED", direction: "BUY", lot: "0.01",
      entry: "2700.30", sl: "2696.30", tp: "2706.30", status: "CLOSED",
      retcode: "TRADE_RETCODE_DONE", ticket: "SIM-ABCDEF0123", refusals: [],
      signal_bar: "2026-09-23T11:45:00+00:00", signal_nonce: "nonce-1",
      closed: "2026-09-23T13:00:00+00:00", exit_price: "2706.30", exit_reason: "TP",
      gross: "6.00", fees: "0.07", net: "5.93" },
    { intent_id: "blocked-1", created: "2026-09-23T11:00:00+00:00", trade_day: "2026-09-23",
      account_mode: "SIMULATED", direction: "BUY", lot: "0", entry: null, sl: null, tp: null,
      status: "BLOCKED", retcode: null, ticket: null,
      refusals: ["Equity 500 / 100000 rounds down to 0.00 — below the broker minimum 0.01"],
      signal_bar: "2026-09-23T10:45:00+00:00", signal_nonce: "nonce-0", closed: null,
      exit_price: null, exit_reason: null, gross: null, fees: null, net: null },
  ],
  performance: { SIMULATED: { closed_trades: 1, wins: 1, losses: 0, net: "5.93",
    win_rate: "100.0", sample_note: "1 closed SIMULATED trade(s). Too small to describe as performance." } },
  day: { trade_day: "2026-09-23", entries: 1, closed: 1, blocked: 1, targets: 1, stops: 0,
    realized: "5.93", last_target_close: "2026-09-23T13:00:00+00:00" },
  exit_policy: { mode: "MANUAL", status: "AVAILABLE",
    detail: "Manual distances: stop 4, target 6." },
  session_policy: { mode: "BROKER_HOURS", calendar: "NONE",
    detail: "Broker-hours mode. No verified session calendar is available offline, so only the weekend close is enforced; holidays and session breaks are not known." },
  clock: { now_utc: "2026-09-23T12:00:00+00:00", replay_bars: 0, replay_label: "No synthetic price replay.",
    trade_day_jakarta: "2026-09-23", in_session: true },
  notice: "All execution on this page is SIMULATED. No broker order is sent.",
};

const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200 });

describe("Gold Monitor five-tab interface", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    process.env.VSIGNAL_LOCAL_GOLD_ENABLED = "true";
    process.env.VSIGNAL_LOCAL_GOLD_OWNER_TOKEN = token;
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockReset();
    // The tab is deep-linked through the hash, which jsdom keeps between tests.
    window.history.replaceState(null, "", "/gold");
  });
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    delete process.env.VSIGNAL_LOCAL_GOLD_ENABLED;
    delete process.env.VSIGNAL_LOCAL_GOLD_OWNER_TOKEN;
  });

  async function open(execView: ExecView | null = exec, monitorView: View = view) {
    fetchMock.mockResolvedValueOnce(json(monitorView));
    if (execView) fetchMock.mockResolvedValueOnce(json(execView));
    render(<GoldMonitor />);
    fireEvent.change(screen.getByLabelText("Local owner key"), { target: { value: token } });
    fireEvent.click(screen.getByRole("button", { name: "Open local monitor" }));
    await screen.findByRole("tab", { name: "Overview" });
    // Then the H1 summary, which this file does not configure: its failure is its own.
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(execView ? 3 : 2));
  }

  const tab = (name: string) => fireEvent.click(screen.getByRole("tab", { name }));

  it("renders all five tabs and switches between them", async () => {
    await open();
    for (const name of ["Overview", "Monitoring", "Auto Execution", "Trade History", "Settings"]) {
      expect(screen.getByRole("tab", { name })).toBeInTheDocument();
    }
    expect(screen.getByRole("tab", { name: "Overview" })).toHaveAttribute("aria-selected", "true");
    tab("Auto Execution");
    expect(await screen.findByText("Execution mode and direction")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Auto Execution" }))
      .toHaveAttribute("aria-selected", "true");
    tab("Trade History");
    expect(await screen.findByText("Signal-to-order ledger")).toBeInTheDocument();
    tab("Settings");
    expect(await screen.findByText("Account and terminal connection")).toBeInTheDocument();
    tab("Monitoring");
    expect(await screen.findByText("Last completed M15 candle verification")).toBeInTheDocument();
  });

  it("keeps the arrow keys on the tab list", async () => {
    await open();
    fireEvent.keyDown(screen.getByRole("tab", { name: "Overview" }), { key: "ArrowRight" });
    expect(await screen.findByRole("tab", { name: "Monitoring" }))
      .toHaveAttribute("aria-selected", "true");
  });

  it("shows account, signal and simulated provenance on Overview", async () => {
    await open();
    expect(screen.getByText("Account equity")).toBeInTheDocument();
    expect(screen.getByText("USD 1000.00")).toBeInTheDocument();
    expect(screen.getAllByText("SIMULATED").length).toBeGreaterThan(0);
    expect(screen.getByText("SIMULATED SERIES")).toBeInTheDocument();
    expect(screen.getAllByText("BUY").length).toBeGreaterThan(0);
    expect(screen.getByText(/A signal is not permission to place an order/)).toBeInTheDocument();
    expect(screen.getByText("Live execution locked")).toBeInTheDocument();
  });

  it("says plainly when no candle series exists rather than drawing one", async () => {
    await open({ ...exec, simulated: false, candles: [],
      connection: { kind: "MT5_LOCAL", state: "CONNECTED", error: null },
      account: { ...exec.account!, provenance: "MT5_LOCAL_READ_ONLY" } },
      { ...view, simulated: false });
    expect(screen.getByText(/rather than drawing an invented series/)).toBeInTheDocument();
    expect(screen.getByText("NO LIVE FEED")).toBeInTheDocument();
  });

  it("shows the validated lot, broker volume rules and order preview", async () => {
    await open();
    tab("Auto Execution");
    expect(await screen.findByText("Validated lot")).toBeInTheDocument();
    expect(screen.getByText("Validated lot").parentElement)
      .toHaveTextContent(/^Validated lot0\.01\s*lot$/);
    expect(screen.getByText("0.01 / 0.01 / 50.00")).toBeInTheDocument();
    expect(screen.getByText(/never raised to reach the minimum/)).toBeInTheDocument();
    // 4 price units * 100 contract * 0.01 lot + 7.00 * 0.01 commission
    expect(screen.getByText("4.07")).toBeInTheDocument();
    expect(screen.getByText("WOULD SUBMIT")).toBeInTheDocument();
  });

  it("shows every refusal in the pre-trade checklist and still allows the attempt", async () => {
    await open({ ...exec, plan: { ...exec.plan!, allowed: false, lot: null, gates: [
      { name: "Volume rules", state: "BLOCK",
        detail: "Equity 500 / 100000 rounds down to 0.00 — below the broker minimum 0.01." },
      { name: "Cooldown after target", state: "BLOCK", detail: "Cooldown until 14:00." },
    ] } });
    tab("Auto Execution");
    expect(await screen.findByText("BLOCKED")).toBeInTheDocument();
    expect(screen.getByText(/below the broker minimum 0.01/)).toBeInTheDocument();
    expect(screen.getByText("Attempt entry (2 blocks)")).toBeInTheDocument();
    expect(screen.getByText(/A blocked attempt is still recorded/)).toBeInTheDocument();
  });

  it("sends validated settings to the engine and marks unsaved edits", async () => {
    await open();
    tab("Auto Execution");
    fireEvent.click(await screen.findByRole("button", { name: "Sell only" }));
    expect(screen.getByText(/Unsaved changes/)).toBeInTheDocument();
    fetchMock.mockResolvedValueOnce(json({ ...exec,
      settings: { ...exec.settings, direction: "SELL_ONLY" } }));
    fireEvent.click(screen.getByRole("button", { name: "Save execution settings" }));
    await waitFor(() => expect(screen.queryByText(/Unsaved changes/)).not.toBeInTheDocument());
    const [url, init] = fetchMock.mock.calls[fetchMock.mock.calls.length - 1];
    expect(url).toBe("/api/local-gold/exec-settings");
    expect(JSON.parse((init as RequestInit).body as string).direction).toBe("SELL_ONLY");
  });

  it("engages the kill switch through the engine", async () => {
    await open();
    tab("Auto Execution");
    fetchMock.mockResolvedValueOnce(json({ ...exec, kill_switch: true,
      settings: { ...exec.settings, mode: "DISABLED" } }));
    fireEvent.click(await screen.findByRole("button", { name: "Engage kill switch" }));
    expect(await screen.findByRole("button", { name: "Release kill switch" })).toBeInTheDocument();
    const [url, init] = fetchMock.mock.calls[fetchMock.mock.calls.length - 1];
    expect(url).toBe("/api/local-gold/exec-kill");
    expect(JSON.parse((init as RequestInit).body as string)).toEqual({ engaged: true });
    expect(screen.getByText(/never closes an open position behind your back/)).toBeInTheDocument();
  });

  it("says the price replay does not move the clock", async () => {
    await open();
    tab("Auto Execution");
    expect(await screen.findByText("Synthetic price replay")).toBeInTheDocument();
    expect(screen.getByText(/does not move the clock/)).toBeInTheDocument();
  });

  it("says strategy-derived exits are unavailable rather than pretending", async () => {
    await open();
    tab("Auto Execution");
    expect(screen.queryByText(/UNAVAILABLE/)).not.toBeInTheDocument();
    fetchMock.mockResolvedValueOnce(json({ ...exec,
      exit_policy: { mode: "DYNAMIC", status: "UNAVAILABLE",
        detail: "No grounded dynamic stop/target policy is implemented in this phase." } }));
    fireEvent.click(screen.getByRole("button", { name: "Save execution settings" }));
    expect(await screen.findByText(/Strategy-derived exits are UNAVAILABLE/)).toBeInTheDocument();
  });

  it("admits that broker hours has no session calendar", async () => {
    await open();
    tab("Auto Execution");
    expect(await screen.findByText(/No verified session calendar/)).toBeInTheDocument();
  });

  it("steps the simulated clock and reports what settled", async () => {
    await open();
    tab("Auto Execution");
    fetchMock.mockResolvedValueOnce(json({ ...exec, events: ["SIM-ABCDEF0123 closed TP net 5.93"],
      clock: { ...exec.clock, replay_bars: 4 } }));
    fireEvent.click(await screen.findByRole("button", { name: "Step 4 bars" }));
    expect(await screen.findByText(/closed TP net 5.93/)).toBeInTheDocument();
    expect(screen.getByText("+4 bars")).toBeInTheDocument();
  });

  it("filters the ledger and keeps refused attempts out of the trade rows", async () => {
    await open();
    tab("Trade History");
    const table = within(await screen.findByRole("table"));
    expect(table.getAllByRole("row")).toHaveLength(3);
    fireEvent.click(screen.getByRole("button", { name: "Trades only" }));
    expect(within(screen.getByRole("table")).getAllByRole("row")).toHaveLength(2);
    fireEvent.click(screen.getByRole("button", { name: "Blocked only" }));
    const blocked = within(screen.getByRole("table"));
    expect(blocked.getAllByRole("row")).toHaveLength(2);
    expect(blocked.getByText("BLOCKED")).toBeInTheDocument();
  });

  it("shows a refused Demo quote separately from its conservative risk entry", async () => {
    const refused = { ...exec.orders[0], intent_id: "demo-refused", account_mode: "MT5_DEMO",
      direction: "SELL", status: "REFUSED_BY_ADAPTER", ticket: null,
      entry: "3731.13", planned_entry: "3733.13", sl: "3737.13", tp: "3727.13" };
    await open({ ...exec, orders: [refused] as ExecView["orders"] });
    tab("Trade History");
    const table = within(await screen.findByRole("table"));
    expect(table.getByText("3733.13")).toBeInTheDocument();
    expect(table.queryByText("3731.13")).not.toBeInTheDocument();
    expect(screen.getByText("Worst-case risk entry, no fill").parentElement)
      .toHaveTextContent("3731.13");
  });

  it("labels the win-rate sample and never merges account modes", async () => {
    await open({ ...exec, performance: {
      SIMULATED: exec.performance.SIMULATED,
      MT5_LOCAL_READ_ONLY: { closed_trades: 2, wins: 1, losses: 1, net: "-1.00",
        win_rate: "50.0", sample_note: "2 closed MT5_LOCAL_READ_ONLY trade(s). Too small to describe as performance." },
    } });
    tab("Trade History");
    expect(await screen.findByText("Outcomes — SIMULATED")).toBeInTheDocument();
    expect(screen.getByText("Outcomes — MT5_LOCAL_READ_ONLY")).toBeInTheDocument();
    expect(screen.getByText(/never combined into one figure/)).toBeInTheDocument();
  });

  it("shows the signal-to-order audit trail for a selected row", async () => {
    await open();
    tab("Trade History");
    fireEvent.click(await screen.findByRole("button", { name: "23 Sep 2026, 11:00:00 UTC" }));
    expect(screen.getByText("Refusal reasons")).toBeInTheDocument();
    expect(screen.getByText(/below the broker minimum 0.01/)).toBeInTheDocument();
    expect(screen.getByText("CrossAssetAnalysisService")).toBeInTheDocument();
  });

  it("connects and disconnects an account from Settings", async () => {
    await open({ ...exec, connection: { kind: null, state: "DISCONNECTED", error: null },
      account: null, symbol_spec: null, quote: null, candles: [] });
    tab("Settings");
    expect(await screen.findByText("DISCONNECTED")).toBeInTheDocument();
    fetchMock.mockResolvedValueOnce(json(exec));
    fireEvent.click(screen.getByRole("button", { name: "Connect simulated demo" }));
    expect(await screen.findByText("SIM-****0001")).toBeInTheDocument();
    const [url, init] = fetchMock.mock.calls[fetchMock.mock.calls.length - 1];
    expect(url).toBe("/api/local-gold/exec-connect");
    expect(JSON.parse((init as RequestInit).body as string)).toEqual({ kind: "SIMULATED" });
  });

  it("reports honestly when no local MT5 export exists", async () => {
    await open({ ...exec, connection: { kind: null, state: "DISCONNECTED",
      error: "No local MT5 account export is configured." }, account: null });
    tab("Settings");
    expect(await screen.findByRole("alert"))
      .toHaveTextContent(/No local MT5 account export is configured/);
  });

  it("states every execution authorization as locked except the simulator", async () => {
    await open();
    tab("Settings");
    expect(await screen.findByText("NOT_AUTHORIZED")).toBeInTheDocument();
    expect(screen.getByText("LOCKED")).toBeInTheDocument();
    const gates = within(screen.getByRole("region", { name: "Safety gates and approval status" }));
    expect(gates.getAllByText("NOT GRANTED")).toHaveLength(7);
    expect(screen.getByText(/disabled button in the browser\s+authorizes nothing/)).toBeInTheDocument();
  });
  it("shows automatic execution off, its timeframes and the inactive H1 filter", async () => {
    await open({ ...exec, auto: {
      enabled: false, timeframes: ["M15"], h1_filter_for_m15: "INACTIVE",
      candidates: { M15: { state: "ELIGIBLE", detail: "M15 BUY on the completed bar." },
        H1: { state: "NO_JOURNAL", detail: "No H1 monitoring journal is configured." } },
      attempts: [], detail: "All timeframes share one ledger, one risk budget and one set of limits.",
    } });
    tab("Auto Execution");
    expect(await screen.findByText("AUTO OFF")).toBeInTheDocument();
    expect(screen.getByText("ELIGIBLE")).toBeInTheDocument();
    expect(screen.getByText("NO_JOURNAL")).toBeInTheDocument();
    expect(screen.getByText("INACTIVE")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Run automatic pass now" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "H1" }));
    fireEvent.click(screen.getByRole("button", { name: "On (simulated)" }));
    fetchMock.mockResolvedValueOnce(json(exec));
    fireEvent.click(screen.getByRole("button", { name: "Save execution settings" }));
    // open() made three calls (both timeframe summaries and the execution view); Save is the fourth.
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(4));
    const [saveUrl, saveInit] = fetchMock.mock.calls[3];
    expect(saveUrl).toBe("/api/local-gold/exec-settings");
    const body = JSON.parse((saveInit as RequestInit).body as string);
    expect(body.auto_execute).toBe(true);
    expect(body.auto_timeframes).toEqual(["M15", "H1"]);
  });

  it("runs an automatic pass through the engine and reports what it did", async () => {
    const autoOn = { ...exec, auto: {
      enabled: true, timeframes: ["M15" as const], h1_filter_for_m15: "INACTIVE" as const,
      candidates: { M15: { state: "ELIGIBLE", detail: "" }, H1: { state: "NOT_ENABLED", detail: "" } },
      attempts: [{ timeframe: "M15" as const, bar_open: "2026-09-23T11:45:00+00:00", nonce: "n",
        direction: "BUY", claimed: "2026-09-23T12:00:01+00:00", outcome: "OPEN",
        intent_id: "SIMULATED:M15:BUY:2026-09-23T11:45:00+00:00", detail: "OPEN" }],
      detail: "" } };
    await open(autoOn);
    tab("Auto Execution");
    expect(await screen.findByText("AUTO ON")).toBeInTheDocument();
    fetchMock.mockResolvedValueOnce(json({ ...autoOn, auto_result: { state: "RAN", events: [],
      timeframes: { M15: { state: "ATTEMPTED", outcome: "OPEN" }, H1: { state: "NOT_ENABLED" } } } }));
    fireEvent.click(screen.getByRole("button", { name: "Run automatic pass now" }));
    expect(await screen.findByText("Automatic pass: RAN · M15 OPEN")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(4);
    const [url, init] = fetchMock.mock.calls[3];
    expect(url).toBe("/api/local-gold/exec-auto");
    expect((init as RequestInit).method).toBe("POST");
  });

  it("runs the 30-second automatic pass only while auto is on, beside both timeframes", async () => {
    const interval = vi.spyOn(window, "setInterval");
    try {
      await open();
      // The open page also re-reads monitoring status on a 30-second timer, so
      // the delay alone no longer tells the two apart. What must not happen
      // with automatic execution off is an execution pass: firing every
      // 30-second timer the page installed proves none of them makes one.
      for (const [fire, delay] of interval.mock.calls) {
        if (delay === 30_000) (fire as () => void)();
      }
      await waitFor(() => expect(fetchMock).toHaveBeenCalled());
      expect(fetchMock.mock.calls.some(([url]) =>
        String(url).includes("exec-auto"))).toBe(false);
      cleanup();
      fetchMock.mockReset();
      const autoOn = { ...exec, auto: {
        enabled: true, timeframes: ["M15" as const, "H1" as const],
        h1_filter_for_m15: "INACTIVE" as const,
        candidates: { M15: { state: "ELIGIBLE", detail: "" }, H1: { state: "ELIGIBLE", detail: "" } },
        attempts: [], detail: "" } };
      await open(autoOn);
      // Both 30-second timers are installed now; exactly one of them makes the
      // execution pass, so each is fired and the pass is found by its route.
      const timers = interval.mock.calls
        .filter(([, delay]) => delay === 30_000)
        .map(([fire]) => fire as () => void);
      expect(timers.length).toBeGreaterThan(0);
      const passed = { ...autoOn, auto_result: { state: "RAN", events: [],
        timeframes: { M15: { state: "NO_NEW_BAR" }, H1: { state: "NO_NEW_BAR" } } } };
      fetchMock.mockImplementation((route: unknown) => Promise.resolve(
        String(route).includes("exec") ? json(passed) : json(view)));
      const before = fetchMock.mock.calls.length;
      for (const fire of timers) fire();
      const auto = () => fetchMock.mock.calls.slice(before)
        .find(([route]) => route === "/api/local-gold/exec-auto");
      await waitFor(() => expect(auto()).toBeDefined());
      expect((auto()![1] as RequestInit).method).toBe("POST");
      // Quiet: a pass that attempted nothing leaves no notice and never locks the controls.
      expect(screen.queryByText(/Automatic pass:/)).not.toBeInTheDocument();
      tab("Monitoring");
      expect(screen.getByRole("radio", { name: /XAU\/USD H1/ })).toBeEnabled();
      expect(screen.getByRole("button", { name: "Check Now M15" })).toBeEnabled();
    } finally {
      interval.mockRestore();
    }
  });

  it("labels each ledger row with its timeframe and origin", async () => {
    await open({ ...exec, orders: [{ ...exec.orders[0], timeframe: "H1", origin: "AUTO" },
      exec.orders[1]] });
    tab("Trade History");
    expect((await screen.findAllByText("H1 · AUTO")).length).toBeGreaterThan(0);
    // A row from before G6 is shown as what it was: M15, owner-submitted.
    expect(screen.getAllByText("M15 · MANUAL").length).toBeGreaterThan(0);
  });
});

describe("Gold execution BFF", () => {
  const fetchMock = vi.fn();
  const request = (action: string, method: "GET" | "POST", body?: unknown) =>
    new Request(`http://localhost/api/local-gold/${action}`, {
      method,
      headers: { "x-local-owner-token": token,
        ...(method === "POST" ? { origin: "http://localhost" } : {}) },
      ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
    });

  beforeEach(() => {
    process.env.VSIGNAL_LOCAL_GOLD_ENABLED = "true";
    process.env.VSIGNAL_LOCAL_GOLD_OWNER_TOKEN = token;
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockReset();
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    delete process.env.VSIGNAL_LOCAL_GOLD_ENABLED;
    delete process.env.VSIGNAL_LOCAL_GOLD_OWNER_TOKEN;
  });

  it("forwards the automatic pass only as an owner POST from this origin", async () => {
    fetchMock.mockResolvedValueOnce(json({ ...exec, auto_result: { state: "DISABLED",
      events: [], timeframes: {} } }));
    const response = await POST(request("exec-auto", "POST"), context("exec-auto"));
    expect(response.status).toBe(200);
    expect(String(fetchMock.mock.calls[0][0])).toContain("/api/local/gold/exec/auto");
    expect((await GET(request("exec-auto", "GET"), context("exec-auto"))).status).toBe(405);
    const forged = new Request("http://localhost/api/local-gold/exec-auto", {
      method: "POST", headers: { "x-local-owner-token": token, origin: "http://evil.test" },
    });
    expect((await POST(forged, context("exec-auto"))).status).toBe(403);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("refuses an action that is not in the allow-list", async () => {
    expect((await POST(request("exec-fire-everything", "POST"), context("exec-fire-everything")))
      .status).toBe(404);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("refuses a cross-origin execution mutation before reaching the engine", async () => {
    const forged = new Request("http://localhost/api/local-gold/exec-kill", {
      method: "POST",
      headers: { "x-local-owner-token": token, origin: "http://evil.test" },
      body: JSON.stringify({ engaged: true }),
    });
    expect((await POST(forged, context("exec-kill"))).status).toBe(403);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("refuses an unauthenticated execution read", async () => {
    const anonymous = new Request("http://localhost/api/local-gold/exec", { method: "GET" });
    expect((await GET(anonymous, context("exec"))).status).toBe(401);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("maps each flat action onto its engine route", async () => {
    fetchMock.mockResolvedValue(json(exec));
    await POST(request("exec-step", "POST", { bars: 2 }), context("exec-step"));
    expect(String(fetchMock.mock.calls[0][0])).toContain("/api/local/gold/exec/step");
    await GET(request("exec", "GET"), context("exec"));
    expect(String(fetchMock.mock.calls[1][0])).toContain("/api/local/gold/exec");
  });

  it("rejects a non-object or oversized body without calling the engine", async () => {
    expect((await POST(request("exec-kill", "POST", [1, 2]), context("exec-kill"))).status)
      .toBe(400);
    const big = new Request("http://localhost/api/local-gold/exec-settings", {
      method: "POST",
      headers: { "x-local-owner-token": token, origin: "http://localhost" },
      body: JSON.stringify({ pad: "x".repeat(5000) }),
    });
    expect((await POST(big, context("exec-settings"))).status).toBe(413);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("refuses an engine reply that is not an execution view", async () => {
    fetchMock.mockResolvedValueOnce(json({ anything: true }));
    expect((await GET(request("exec", "GET"), context("exec"))).status).toBe(502);
  });

  it("passes the engine's refusal text through for a 503 or 409", async () => {
    fetchMock.mockResolvedValueOnce(new Response(
      JSON.stringify({ detail: "No local MT5 account export is configured." }), { status: 503 }));
    const response = await POST(request("exec-connect", "POST", { kind: "MT5_LOCAL" }),
      context("exec-connect"));
    expect(response.status).toBe(503);
    expect((await response.json()).error).toContain("MT5 account export");
  });

  it("is absent when the owner-local Gold monitor is switched off", async () => {
    delete process.env.VSIGNAL_LOCAL_GOLD_ENABLED;
    expect((await GET(request("exec", "GET"), context("exec"))).status).toBe(404);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
