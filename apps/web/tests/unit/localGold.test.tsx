import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { GET, POST } from "../../app/api/local-gold/[action]/route";
import { GoldMonitor } from "../../app/gold/GoldMonitor";
import type { SchedulerDetail } from "../../app/gold/types";

const context = (action: string) => ({ params: Promise.resolve({ action }) });

/** Overview is the default tab; these assertions are about Monitoring. */
async function openMonitoringTab() {
  fireEvent.click(await screen.findByRole("tab", { name: "Monitoring" }));
}
const token = "o".repeat(32);
const view = { timeframe: "M15", running: false, consent: false, device_bound: false,
  verification: "UNAVAILABLE", reason: "UTC/DST unverified", broker: null,
  reference: null, decision: null, alert: "NONE", delivery: "DISABLED" };

function request(action: string, method: "GET" | "POST", key = token, origin = "http://localhost") {
  return new Request(`http://localhost/api/local-gold/${action}`, { method,
    headers: { "x-local-owner-token": key, ...(method === "POST" ? { origin } : {}) } });
}

describe("owner-local Gold BFF", () => {
  const fetchMock = vi.fn();
  beforeEach(() => {
    process.env.VSIGNAL_LOCAL_GOLD_ENABLED = "true";
    process.env.VSIGNAL_LOCAL_GOLD_OWNER_TOKEN = token;
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockReset();
  });
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    delete process.env.VSIGNAL_LOCAL_GOLD_ENABLED;
    delete process.env.VSIGNAL_LOCAL_GOLD_OWNER_TOKEN;
  });

  it("denies disabled, wrong key and cross-origin mutations before engine access", async () => {
    delete process.env.VSIGNAL_LOCAL_GOLD_ENABLED;
    expect((await GET(request("status", "GET"), context("status"))).status).toBe(404);
    process.env.VSIGNAL_LOCAL_GOLD_ENABLED = "true";
    expect((await GET(request("status", "GET", "bad"), context("status"))).status).toBe(401);
    expect((await POST(request("start", "POST", token, "http://evil.test"), context("start"))).status).toBe(403);
    process.env.VSIGNAL_ENGINE_BASE_URL = "https://remote.example";
    expect((await GET(request("status", "GET"), context("status"))).status).toBe(503);
    delete process.env.VSIGNAL_ENGINE_BASE_URL;
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("accepts the browser's loopback Host when Next normalizes the internal URL", async () => {
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(view), { status: 200 }));
    const browserRequest = new Request("http://localhost:3000/api/local-gold/check", {
      method: "POST",
      headers: { host: "127.0.0.1:3000", origin: "http://127.0.0.1:3000", "x-local-owner-token": token },
    });
    expect((await POST(browserRequest, context("check"))).status).toBe(200);
  });

  it("forwards only authorized local status and rejects malformed engine data", async () => {
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(view), { status: 200 }));
    const result = await GET(request("status", "GET"), context("status"));
    expect(result.status).toBe(200);
    expect(result.headers.get("Cache-Control")).toBe("no-store");
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect((init.headers as Record<string, string>).Authorization).toBe(`Bearer ${token}`);
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ verification: "FAKE" }), { status: 200 }));
    expect((await GET(request("status", "GET"), context("status"))).status).toBe(502);
  });

  it("labels the local browser simulation and never claims real verification", async () => {
    process.env.VSIGNAL_LOCAL_GOLD_DEMO = "true";
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ ...view, verification: "VERIFIED" }), { status: 200 }));
    const response = await GET(request("status", "GET"), context("status"));
    expect((await response.json()).simulated).toBe(true);
    render(<GoldMonitor />);
    fireEvent.change(screen.getByLabelText("Local owner key"), { target: { value: token } });
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ ...view, verification: "VERIFIED", simulated: true }), { status: 200 }));
    fireEvent.click(screen.getByRole("button", { name: "Open local monitor" }));
    await openMonitoringTab();
    expect(await screen.findByText("SIMULATED VERIFIED")).toBeInTheDocument();
    expect(screen.getByText(/not Monex or Twelve Data verification/i)).toBeInTheDocument();
    delete process.env.VSIGNAL_LOCAL_GOLD_DEMO;
  });

  it("shows Stop separately from the last verification and formats UTC", async () => {
    const checked = { ...view, verification: "VERIFIED", checked_at_utc: "2026-09-23T12:00:00Z" };
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(checked), { status: 200 }));
    render(<GoldMonitor />);
    fireEvent.change(screen.getByLabelText("Local owner key"), { target: { value: token } });
    fireEvent.click(screen.getByRole("button", { name: "Open local monitor" }));
    await openMonitoringTab();
    expect(await screen.findByText("M15 manual session: STOPPED")).toBeInTheDocument();
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ ...checked, running: true }), { status: 200 }));
    fireEvent.click(screen.getByRole("button", { name: "Start M15 monitoring" }));
    expect(await screen.findByText("M15 manual session: ACTIVE")).toBeInTheDocument();
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(checked), { status: 200 }));
    fireEvent.click(screen.getByRole("button", { name: "Stop M15" }));
    expect(await screen.findByText("M15 manual session: STOPPED")).toBeInTheDocument();
    expect(screen.getByText("Last completed M15 candle verification")).toBeInTheDocument();
    expect(screen.getByText("VERIFIED")).toBeInTheDocument();
    expect(screen.getByText("Checked: 23 Sep 2026, 12:00:00 UTC")).toBeInTheDocument();
    expect(screen.getByText(/not an active session/i)).toBeInTheDocument();
  });

  it("separates terminal capture, file mtime and bridge read time", async () => {
    const unverified = { ...view, broker: {
      server: "Monex-Demo", symbol: "XAUUSD.m", bid: "2500.20", ask: "2500.40",
      closed_open_server: "2026-09-23T09:45:00", terminal_capture_utc: null,
      host_observed_before_utc: "2026-09-23T07:02:40Z",
      host_observed_after_utc: "2026-09-23T07:02:44Z",
      file_modified_utc: "2026-09-23T07:02:43Z", bridge_read_at_utc: "2026-09-23T07:11:32Z",
    }, quote_eligibility: "UNVERIFIED" };
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(unverified), { status: 200 }));
    render(<GoldMonitor />);
    fireEvent.change(screen.getByLabelText("Local owner key"), { target: { value: token } });
    fireEvent.click(screen.getByRole("button", { name: "Open local monitor" }));
    await openMonitoringTab();
    expect(await screen.findByText("Terminal capture UTC")).toBeInTheDocument();
    expect(screen.getByText("File modified UTC")).toBeInTheDocument();
    expect(screen.getByText("Bridge read UTC")).toBeInTheDocument();
    expect(screen.getByText("macOS file observation")).toBeInTheDocument();
    expect(screen.getByText(/file arrival, not tick capture/)).toBeInTheDocument();
    expect(screen.getAllByText("UNVERIFIED").length).toBeGreaterThan(0);
    expect(screen.getByText("23 Sep 2026, 07:02:43 UTC")).toBeInTheDocument();
    expect(screen.getByText("23 Sep 2026, 07:11:32 UTC")).toBeInTheDocument();
  });

  it.each(["BID", "LAST", null] as const)("shows broker basis %s separately from unspecified reference and signed residuals", async (basis) => {
    const result = { ...view,
      broker: { server: "Monex-Demo", symbol: "XAUUSD.m", bid: "2500.20", ask: "2500.40",
        chart_price_basis: basis, closed_open_server: "2026-09-23T09:45:00" },
      reference: { provider: "TWELVE_DATA", symbol: "XAUUSD", price_basis: "UNSPECIFIED",
        open_utc: "2026-09-23T06:45:00Z", close: "2500.60" },
      differences: { close: "0.60" }, signed_differences: { close: "-0.60" },
    };
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(result), { status: 200 }));
    const response = await GET(request("status", "GET"), context("status"));
    expect((await response.json()).broker.chart_price_basis).toBe(basis);
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(result), { status: 200 }));
    render(<GoldMonitor />);
    fireEvent.change(screen.getByLabelText("Local owner key"), { target: { value: token } });
    fireEvent.click(screen.getByRole("button", { name: "Open local monitor" }));
    await openMonitoringTab();
    expect(await screen.findByText(basis ?? "UNKNOWN / UNVERIFIED")).toBeInTheDocument();
    expect(screen.getByText("UNSPECIFIED")).toBeInTheDocument();
    expect(screen.getByText("close: -0.60")).toBeInTheDocument();
    expect(screen.getByText("close: 0.60")).toBeInTheDocument();
    expect(screen.getByText(/no spread adjustment is made/)).toBeInTheDocument();
  });

  it("shows valid broker evidence and reference mismatch without implying trade eligibility", async () => {
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ ...view,
      verification: "MISMATCH", broker_evidence_status: "BROKER_EVIDENCE_VALID",
      reference_status: "REFERENCE_MISMATCH", trade_eligible: false,
    }), { status: 200 }));
    render(<GoldMonitor />);
    fireEvent.change(screen.getByLabelText("Local owner key"), { target: { value: token } });
    fireEvent.click(screen.getByRole("button", { name: "Open local monitor" }));
    await openMonitoringTab();
    expect(screen.getAllByText("MISMATCH").length).toBeGreaterThan(0);
    expect(screen.getByText(/Broker evidence: BROKER_EVIDENCE_VALID/)).toHaveTextContent("Reference: REFERENCE_MISMATCH");
    expect(screen.getByText(/Broker evidence: BROKER_EVIDENCE_VALID/)).toHaveTextContent("Demo eligibility: BLOCKED");
    expect(screen.getByRole("button", { name: "Start M15 monitoring" })).toBeDisabled();
  });

  it("warns when an exported alert file could not be taken back", async () => {
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ ...view,
      handoff_withdrawal_failed: "/terminal/Files/VSignalGoldAlert.txt: Permission denied" }), { status: 200 }));
    render(<GoldMonitor />);
    fireEvent.change(screen.getByLabelText("Local owner key"), { target: { value: token } });
    fireEvent.click(screen.getByRole("button", { name: "Open local monitor" }));
    await openMonitoringTab();
    expect(await screen.findByRole("alert")).toHaveTextContent(/could not be removed/);
    expect(screen.getByRole("alert")).toHaveTextContent(/VSignalGoldAlert\.txt/);
    // A clean withdrawal leaves no warning behind.
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ ...view,
      handoff_withdrawal_failed: null }), { status: 200 }));
    fireEvent.click(screen.getByRole("button", { name: "Refresh status" }));
    await waitFor(() => expect(screen.queryByText(/could not be removed/)).not.toBeInTheDocument());
  });

  it("states whether the capture is bound to a challenge this backend issued", async () => {
    const broker = {
      server: "Monex-Demo", symbol: "XAUUSD.m", bid: "2500.20", ask: "2500.40",
      closed_open_server: "2026-09-23T09:45:00", terminal_capture_utc: null,
      host_observed_before_utc: "2026-09-23T07:02:40Z",
      host_observed_after_utc: "2026-09-23T07:02:44Z",
      file_modified_utc: "2026-09-23T07:02:43Z", bridge_read_at_utc: "2026-09-23T07:02:44Z",
    };
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ ...view,
      broker: { ...broker, capture_after_utc: "2026-09-23T07:02:30Z" } }), { status: 200 }));
    render(<GoldMonitor />);
    fireEvent.change(screen.getByLabelText("Local owner key"), { target: { value: token } });
    fireEvent.click(screen.getByRole("button", { name: "Open local monitor" }));
    await openMonitoringTab();
    expect(await screen.findByText("Capture binding")).toBeInTheDocument();
    expect(screen.getByText(/Ran after 23 Sep 2026, 07:02:30 UTC/)).toBeInTheDocument();
    expect(screen.getByText(/Proves script execution order only/)).toBeInTheDocument();
    // An unbound capture must say so, not look merely incomplete.
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ ...view,
      broker: { ...broker, capture_after_utc: null } }), { status: 200 }));
    fireEvent.click(screen.getByRole("button", { name: "Refresh status" }));
    expect(await screen.findByText(/UNBOUND/)).toBeInTheDocument();
    expect(screen.getByText(/can never verify/)).toBeInTheDocument();
    // A terminal-claimed capture is weaker than a challenge, but the engine can
    // still verify it, so the panel must not contradict a VERIFIED verdict.
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ ...view,
      broker: { ...broker, capture_after_utc: null, terminal_capture_utc: "2026-09-23T07:02:41Z" } }), { status: 200 }));
    fireEvent.click(screen.getByRole("button", { name: "Refresh status" }));
    expect(await screen.findByText(/NOT CHALLENGE-BOUND/)).toBeInTheDocument();
    expect(screen.queryByText(/can never verify/)).not.toBeInTheDocument();
  });

  it.each([
    [403, /loopback/i],
    [404, /switched off/i],
    [409, /fresh verified broker evidence/i],
    [502, /will not trust/i],
    [503, /start the owner-local backend/i],
  ] as const)("explains HTTP %i instead of a bare unavailable", async (status, message) => {
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(view), { status: 200 }));
    render(<GoldMonitor />);
    fireEvent.change(screen.getByLabelText("Local owner key"), { target: { value: token } });
    fireEvent.click(screen.getByRole("button", { name: "Open local monitor" }));
    await openMonitoringTab();
    expect(await screen.findByText("M15 manual session: STOPPED")).toBeInTheDocument();
    fetchMock.mockResolvedValueOnce(new Response("{}", { status }));
    fireEvent.click(screen.getByRole("button", { name: "Check Now M15" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
    expect(screen.getByRole("button", { name: "Check Now M15" })).toBeEnabled();
    expect(screen.queryByText("Last completed M15 candle verification")).not.toBeInTheDocument();
  });

  it.each(["VERIFIED", "MISMATCH", "STALE", "UNAVAILABLE"] as const)(
    "shows %s and keeps live delivery clearly disabled", async (verification) => {
    render(<GoldMonitor />);
    expect(screen.getByText(/Notification delivery is disabled/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Check Now M15" })).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Local owner key"), { target: { value: token } });
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ ...view, verification }), { status: 200 }));
    fireEvent.click(screen.getByRole("button", { name: "Open local monitor" }));
    await openMonitoringTab();
    expect(await screen.findByText(verification)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Check Now M15" })).toBeEnabled();
    expect(screen.getByText(/Device: not verified/i)).toBeInTheDocument();
  });

  // ------------------------------------------------- MVP2-C monitoring dashboard

  const cycle = {
    bar_open_utc: "2026-09-23T11:45:00+00:00", recorded_utc: "2026-09-23T12:00:05+00:00",
    verification: "VERIFIED", reason: "Approved M15 broker comparison passed",
    direction: "BUY", alert: "RESERVED_DISABLED", session: "LIVE",
  };
  const monitored = {
    ...view, verification: "VERIFIED", running: true, device_bound: true, consent: true,
    cycles: [cycle], monitor: {
      last_processed_bar_utc: "2026-09-23T11:45:00+00:00", latest: cycle,
      cycles_recorded: 1, gaps: 0, interrupted: 0,
      last_cycle_utc: "2026-09-23T12:00:05+00:00", manual_session: "LIVE",
      scheduler: "NONE", provenance: "UNVERIFIED", notification: "DISABLED",
    },
  };

  async function open(payload: unknown) {
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(payload), { status: 200 }));
    render(<GoldMonitor />);
    fireEvent.change(screen.getByLabelText("Local owner key"), { target: { value: token } });
    fireEvent.click(screen.getByRole("button", { name: "Open local monitor" }));
    await openMonitoringTab();
    await screen.findByText("M15 per-candle cycle audit");
  }

  it("never claims an observer while no scheduler runs", async () => {
    await open({ ...monitored, running: true });
    // The manual session is a session, not an observer: with scheduler NONE
    // nothing on the page may say anything is observing or polling.
    expect(screen.getByText("M15 manual session: ACTIVE")).toBeInTheDocument();
    expect(screen.getByText(/no automatic scheduler runs here/)).toBeInTheDocument();
    expect(screen.queryByText(/OBSERVING/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Observing new local broker snapshots/)).not.toBeInTheDocument();
    // The engine's own word for an open session stays in the API and the
    // audit rows; the page shows the owner one word for one state.
    expect(screen.queryByText(/LIVE/)).not.toBeInTheDocument();
  });

  it("shows the cycle audit and per-bar reasons without implying a heartbeat", async () => {
    await open(monitored);
    expect(screen.getAllByText("23 Sep 2026, 11:45:00 UTC").length).toBeGreaterThan(0);
    expect(screen.getByText("Approved M15 broker comparison passed")).toBeInTheDocument();
    expect(screen.getByText("BUY · RESERVED_DISABLED · ACTIVE")).toBeInTheDocument();
    // The manual session is named as itself; nothing is called OBSERVING here.
    expect(screen.getByText("Manual session")).toBeInTheDocument();
    expect(screen.getByText("ACTIVE", { selector: "dd" })).toBeInTheDocument();
    expect(screen.getByText(/not a heartbeat and silence here is not an outage/)).toBeInTheDocument();
    expect(screen.getByText(/cannot attest whether any capture was real or synthetic/)).toBeInTheDocument();
    expect(screen.getByText(/not evidence of live or continuous operation/)).toBeInTheDocument();
    expect(screen.getByText("23 Sep 2026, 12:00:05 UTC")).toBeInTheDocument();
  });

  it("claims no capture provenance the engine cannot support", async () => {
    await open(monitored);
    expect(screen.getByText(/Capture provenance is UNVERIFIED/)).toBeInTheDocument();
    expect(screen.queryByText(/No real broker capture/)).not.toBeInTheDocument();
    expect(screen.queryByText(/from synthetic captures/)).not.toBeInTheDocument();
    cleanup();
    // Only the local demo environment may call a run simulated.
    await open({ ...monitored, simulated: true });
    expect(screen.getByText(/this environment is a local simulation/)).toBeInTheDocument();
    expect(screen.getByText("SIMULATED VERIFIED", { selector: "span" })).toBeInTheDocument();
  });

  it("explains a stopped manual session and offers no notification while D6 is pending", async () => {
    await open({ ...monitored, running: false, cycles: [{ ...cycle, session: "STOPPED" }],
      monitor: { ...monitored.monitor, manual_session: "STOPPED",
        latest: { ...cycle, session: "STOPPED" } } });
    expect(screen.getByText("M15 manual session: STOPPED")).toBeInTheDocument();
    expect(screen.getByText(/so no alert can be reserved/)).toBeInTheDocument();
    expect(screen.getByText(/can still record its own verification result in this audit/)).toBeInTheDocument();
    expect(screen.getByText(/cannot do is reserve an alert until the session is started again/)).toBeInTheDocument();
    expect(screen.getByText(/local notification is DISABLED/)).toBeInTheDocument();
    expect(screen.getByText(/approval for it is pending/)).toBeInTheDocument();
  });

  // ------------------------------------------------- G8A: the local scheduler

  const schedulerDetail: SchedulerDetail = {
    state: "RUNNING", reason: "", last_bar_utc: "2026-09-23T11:45:00+00:00",
    last_cycle_utc: "2026-09-23T12:00:05+00:00", last_outcome: "VERIFIED",
    in_flight_bar_utc: null, missed_bars: 0, cycles_attempted: 4, cycles_recorded: 4,
    heartbeat_utc: "2026-09-23T12:00:10+00:00", pid: 4242,
  };
  const scheduled = (detail: Partial<SchedulerDetail>) => ({
    ...monitored,
    monitor: { ...monitored.monitor, scheduler: detail.state ?? schedulerDetail.state,
      scheduler_detail: { ...schedulerDetail, ...detail } },
  });

  it("reports a running scheduler as the monitoring state, beside the manual session", async () => {
    await open(scheduled({}));
    expect(screen.getByText("M15 monitoring scheduler")).toBeInTheDocument();
    expect(screen.getByText("RUNNING", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByText(/running and cycling this timeframe/)).toBeInTheDocument();
    // The summary names both, and never one as the other.
    expect(screen.getByText(/Monitoring: RUNNING · Manual session: ACTIVE/)).toBeInTheDocument();
    expect(screen.getByText("M15 manual session: ACTIVE")).toBeInTheDocument();
    expect(screen.getByText(/An open session is not monitoring/)).toBeInTheDocument();
    expect(screen.queryByText(/no automatic scheduler runs here/)).not.toBeInTheDocument();
    expect(screen.getByText(/a gap in this list is a gap in monitoring/)).toBeInTheDocument();
    expect(screen.getByText("Cycles attempted")).toBeInTheDocument();
  });

  it("never calls monitoring active because the manual session is open", async () => {
    // The owner's session was left open; the scheduler's heartbeat has expired.
    await open(scheduled({ state: "STOPPED", reason: "HEARTBEAT_STALE" }));
    expect(screen.getByText("M15 manual session: ACTIVE")).toBeInTheDocument();
    expect(screen.getByText("STOPPED", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByText(/HEARTBEAT_STALE/)).toBeInTheDocument();
    expect(screen.getByText(/not back-filled/)).toBeInTheDocument();
    expect(screen.getByText(/Monitoring: STOPPED · Manual session: ACTIVE/)).toBeInTheDocument();
  });

  it("shows a blocked scheduler with the prerequisite it is refusing on", async () => {
    await open(scheduled({ state: "BLOCKED", reason: "POLICY_EXPIRED" }));
    expect(screen.getByText("BLOCKED", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByText(/refuses to cycle: POLICY_EXPIRED/)).toBeInTheDocument();
    expect(screen.getByText(/fails closed/)).toBeInTheDocument();
  });

  it("shows a degraded scheduler and the candles it missed", async () => {
    await open(scheduled({ state: "DEGRADED", reason: "MISSED_BARS:2", missed_bars: 2,
      cycles_recorded: 2 }));
    expect(screen.getByText("DEGRADED", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByText(/Cycles are running with a fault: MISSED_BARS:2/)).toBeInTheDocument();
    expect(screen.getByText("Missed candles (scheduler)")).toBeInTheDocument();
    expect(screen.getByText("2", { selector: "dd" })).toBeInTheDocument();
  });

  it("says plainly when no scheduler is configured at all", async () => {
    await open(monitored);
    expect(screen.getAllByText("NO SCHEDULER").length).toBeGreaterThan(0);
    expect(screen.getByText(/No local scheduler is configured for this timeframe/))
      .toBeInTheDocument();
    expect(screen.queryByText("Cycles attempted")).not.toBeInTheDocument();
  });

  it("counts unusable candles and reports an unreadable watermark", async () => {
    await open({ ...monitored, cycles: [{ ...cycle, verification: "UNAVAILABLE",
      reason: "No broker evidence", direction: "NONE", alert: "NONE" }],
      monitor: { ...monitored.monitor, gaps: 3, interrupted: 1,
        last_processed_bar_utc: "UNREADABLE" } });
    expect(screen.getByText("No broker evidence")).toBeInTheDocument();
    expect(screen.getByText("UNREADABLE")).toBeInTheDocument();
    expect(screen.getByText("Unusable candles")).toBeInTheDocument();
  });

  it("says an automatic alert stays suppressed until a device is bound", async () => {
    await open({ ...monitored, device_bound: false,
      cycles: [{ ...cycle, alert: "SUPPRESSED" }] });
    expect(screen.getByText(/SUPPRESSED until a verified device binding/)).toBeInTheDocument();
    expect(screen.getAllByText(/Delivery: DISABLED/).length).toBe(2);
  });

  it("has no monitoring section when the engine reports no audit", async () => {
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(view), { status: 200 }));
    render(<GoldMonitor />);
    fireEvent.change(screen.getByLabelText("Local owner key"), { target: { value: token } });
    fireEvent.click(screen.getByRole("button", { name: "Open local monitor" }));
    await openMonitoringTab();
    expect(await screen.findByText("M15 manual session: STOPPED")).toBeInTheDocument();
    expect(screen.queryByText("M15 per-candle cycle audit")).not.toBeInTheDocument();
  });

  it("passes the engine's cycle audit through the BFF untouched", async () => {
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(monitored), { status: 200 }));
    const result = await GET(request("status", "GET"), context("status"));
    const data = await result.json();
    expect(data.cycles).toEqual([cycle]);
    expect(data.monitor.scheduler).toBe("NONE");
    expect(data.monitor.provenance).toBe("UNVERIFIED");
    expect(data.monitor.notification).toBe("DISABLED");
  });

  // --------------------------------------------------------- MVP 1 P2 fixes

  it("keeps Start unavailable until the comparison is VERIFIED", async () => {
    await open({ ...monitored, running: false, verification: "STALE",
      monitor: { ...monitored.monitor, manual_session: "STOPPED" } });
    expect(screen.getByRole("button", { name: "Start M15 monitoring" })).toBeDisabled();
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ ...monitored, running: false }), { status: 200 }));
    fireEvent.click(screen.getByRole("button", { name: "Refresh status" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Start M15 monitoring" })).toBeEnabled());
  });

  it("keeps the consent checkbox from shrinking beside its label", async () => {
    await open(monitored);
    const checkbox = screen.getByRole("checkbox");
    expect(checkbox.className).toContain("size-6");
    expect(checkbox.className).toContain("shrink-0");
  });

  // ------------------------------------------------- G3–G5: M15 and H1

  const engineUrl = (call: number) => String(fetchMock.mock.calls[call][0]);
  const asked = (call: number) => {
    const url = String(fetchMock.mock.calls[call][0]);
    return url.slice(url.indexOf("/api/local-gold/"));
  };
  const h1Cycle = { bar_open_utc: "2026-09-23T11:00:00+00:00", recorded_utc: "2026-09-23T12:00:05+00:00",
    verification: "VERIFIED", reason: "Approved H1 broker comparison passed", direction: "BUY",
    alert: "RESERVED_DISABLED", session: "LIVE" };
  const h1 = { ...view, timeframe: "H1", verification: "VERIFIED", running: false,
    reason: "Approved H1 broker comparison passed", alert: "SUPPRESSED",
    cycles: [h1Cycle], monitor: { last_processed_bar_utc: "2026-09-23T11:00:00+00:00", latest: h1Cycle,
      cycles_recorded: 1, missed: 2, gaps: 2, interrupted: 0,
      last_cycle_utc: "2026-09-23T12:00:05+00:00", manual_session: "STOPPED",
      scheduler: "NONE", provenance: "UNVERIFIED", notification: "DISABLED" } };
  const m15 = { ...view, timeframe: "M15" };

  function requestTo(path: string, method: "GET" | "POST") {
    return new Request(`http://localhost/api/local-gold/${path}`, { method,
      headers: { "x-local-owner-token": token, ...(method === "POST" ? { origin: "http://localhost" } : {}) } });
  }

  it("forwards an allow-listed timeframe to that timeframe's engine journal", async () => {
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(h1), { status: 200 }));
    const response = await POST(requestTo("check?timeframe=H1", "POST"), context("check"));
    expect(response.status).toBe(200);
    expect(engineUrl(0)).toMatch(/\/api\/local\/gold\/check\?timeframe=H1$/);
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(m15), { status: 200 }));
    await GET(requestTo("status", "GET"), context("status"));
    expect(engineUrl(1)).toMatch(/\/api\/local\/gold$/);
  });

  it("refuses an unknown timeframe and an H1 execution call before the engine", async () => {
    expect((await GET(requestTo("status?timeframe=D1", "GET"), context("status"))).status).toBe(400);
    expect((await GET(requestTo("status?timeframe=h1", "GET"), context("status"))).status).toBe(400);
    expect((await GET(requestTo("exec?timeframe=H1", "GET"), context("exec"))).status).toBe(400);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("never passes another timeframe's view off as the one requested", async () => {
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(m15), { status: 200 }));
    expect((await GET(requestTo("status?timeframe=H1", "GET"), context("status"))).status).toBe(502);
  });

  it("summarizes M15 and H1 side by side and runs H1 controls on H1 only", async () => {
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(m15), { status: 200 }));
    fetchMock.mockResolvedValueOnce(new Response("{}", { status: 503 })); // exec
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(h1), { status: 200 }));
    render(<GoldMonitor />);
    fireEvent.change(screen.getByLabelText("Local owner key"), { target: { value: token } });
    fireEvent.click(screen.getByRole("button", { name: "Open local monitor" }));
    await openMonitoringTab();
    expect(asked(2)).toBe("/api/local-gold/status?timeframe=H1");
    const choices = screen.getAllByRole("radio");
    expect(choices).toHaveLength(2);
    // The badge is the monitoring state, which is the scheduler's; the manual
    // session is named separately and never stands in for it.
    expect(choices[0]).toHaveTextContent(/^XAU\/USD M15NO SCHEDULER/);
    expect(choices[1]).toHaveTextContent(/^XAU\/USD H1NO SCHEDULER/);
    expect(choices[1]).toHaveTextContent("Monitoring: NO SCHEDULER · Manual session: STOPPED");
    expect(choices[1]).toHaveTextContent("Verification: VERIFIED");
    expect(choices[1]).toHaveTextContent("Last completed candle: 23 Sep 2026, 11:00:00 UTC");
    // The summary reports the latest cycle's alert, not an older Check Now view's.
    expect(choices[1]).toHaveTextContent("Missed candles: 2 · Last cycle alert: RESERVED_DISABLED");
    expect(choices[0]).toHaveTextContent("Alert: NONE");
    fireEvent.click(choices[1]);
    expect(choices[1]).toHaveAttribute("aria-checked", "true");
    expect(screen.getByText("H1 manual session: STOPPED")).toBeInTheDocument();
    expect(screen.getByText("Last completed H1 candle verification")).toBeInTheDocument();
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ ...h1, running: true }), { status: 200 }));
    fireEvent.click(screen.getByRole("button", { name: "Start H1 monitoring" }));
    expect(await screen.findByText("H1 manual session: ACTIVE")).toBeInTheDocument();
    expect(asked(3)).toBe("/api/local-gold/start?timeframe=H1");
    expect(fetchMock).toHaveBeenCalledTimes(4); // H1 never refreshes the M15 execution view
    // M15 is untouched by H1's Start.
    expect(choices[0]).toHaveTextContent("STOPPED");
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(h1), { status: 200 }));
    fireEvent.click(screen.getByRole("button", { name: "Stop H1" }));
    expect(await screen.findByText("H1 manual session: STOPPED")).toBeInTheDocument();
    expect(asked(4)).toBe("/api/local-gold/stop?timeframe=H1");
  });

  it("explains an unconfigured H1 journal without hiding M15", async () => {
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(m15), { status: 200 }));
    fetchMock.mockResolvedValueOnce(new Response("{}", { status: 503 })); // exec
    fetchMock.mockResolvedValueOnce(new Response(
      JSON.stringify({ error: "local journal unavailable" }), { status: 503 }));
    render(<GoldMonitor />);
    fireEvent.change(screen.getByLabelText("Local owner key"), { target: { value: token } });
    fireEvent.click(screen.getByRole("button", { name: "Open local monitor" }));
    await openMonitoringTab();
    const [first, second] = screen.getAllByRole("radio");
    expect(first).toHaveTextContent("Verification: UNAVAILABLE");
    expect(second).toHaveTextContent("NO STATUS");
    expect(second).toHaveTextContent(/No local journal is configured for this timeframe/);
    fireEvent.click(second);
    expect(screen.getByRole("button", { name: "Start H1 monitoring" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Stop H1" })).toBeDisabled();
    expect(screen.queryByText("Last completed H1 candle verification")).not.toBeInTheDocument();
  });

  it("shows a timeframe's failed action against that timeframe only", async () => {
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(m15), { status: 200 }));
    fetchMock.mockResolvedValueOnce(new Response("{}", { status: 503 }));
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(h1), { status: 200 }));
    render(<GoldMonitor />);
    fireEvent.change(screen.getByLabelText("Local owner key"), { target: { value: token } });
    fireEvent.click(screen.getByRole("button", { name: "Open local monitor" }));
    await openMonitoringTab();
    fireEvent.click(screen.getAllByRole("radio")[1]);
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ error: "fresh verified comparison required before Start" }), { status: 409 }));
    fireEvent.click(screen.getByRole("button", { name: "Start H1 monitoring" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/^H1: Run Check Now/);
    // The stale H1 verification is dropped; M15's view is still there.
    expect(screen.queryByText("Last completed H1 candle verification")).not.toBeInTheDocument();
    expect(screen.getAllByRole("radio")[0]).toHaveTextContent("Verification: UNAVAILABLE");
  });

  // ------------------------------------------- PM review: availability and identity

  const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
  /** The same view as an engine from before H1 sends it: no timeframe field. */
  const unlabel = (body: Record<string, unknown>) =>
    Object.fromEntries(Object.entries(body).filter(([key]) => key !== "timeframe"));

  async function openWith(m15Status: Response, h1Status: Response) {
    fetchMock.mockResolvedValueOnce(m15Status);
    fetchMock.mockResolvedValueOnce(reply({ error: "local engine unavailable" }, 503)); // exec
    fetchMock.mockResolvedValueOnce(h1Status);
    render(<GoldMonitor />);
    fireEvent.change(screen.getByLabelText("Local owner key"), { target: { value: token } });
    fireEvent.click(screen.getByRole("button", { name: "Open local monitor" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(3));
  }

  it("opens on a valid H1 journal when M15 is unavailable", async () => {
    await openWith(reply({ error: "local journal unavailable" }, 503), reply(h1));
    await openMonitoringTab();
    const [first, second] = screen.getAllByRole("radio");
    expect(second).toHaveAttribute("aria-checked", "true"); // the timeframe that answered
    expect(second).toHaveTextContent("Verification: VERIFIED");
    expect(first).toHaveTextContent("NO STATUS");
    expect(first).toHaveTextContent(/No local journal is configured for this timeframe/);
    expect(screen.getByText("H1 manual session: STOPPED")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start H1 monitoring" })).toBeEnabled();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    // M15 stays closed: switching to it shows its own failure and no controls act.
    fireEvent.click(first);
    expect(screen.getByRole("button", { name: "Start M15 monitoring" })).toBeDisabled();
    expect(screen.queryByText("Last completed M15 candle verification")).not.toBeInTheDocument();
  });

  it.each([
    ["M15", () => reply({ error: "authorization required" }, 401), () => reply(h1)],
    ["H1", () => reply(m15), () => reply({ error: "authorization required" }, 401)],
  ] as const)("never opens when the key is rejected for %s, whatever else answered", async (_frame, a, b) => {
    await openWith(a(), b());
    expect(await screen.findByRole("alert")).toHaveTextContent("Local owner key rejected");
    expect(screen.queryByRole("tab", { name: "Monitoring" })).not.toBeInTheDocument();
    expect(screen.queryByRole("radio")).not.toBeInTheDocument();
    expect(screen.queryByText(/manual session/)).not.toBeInTheDocument();
  });

  it("stays closed and names each failure when neither timeframe answers", async () => {
    await openWith(reply({ error: "local engine unavailable" }, 503),
      reply({ error: "local journal unavailable" }, 503));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/^M15: No local engine on loopback/);
    expect(alert).toHaveTextContent(/H1: No local journal is configured/);
    expect(screen.queryByRole("tab", { name: "Monitoring" })).not.toBeInTheDocument();
  });

  it.each([
    ["missing (an engine from before H1)", unlabel],
    ["lower-case", (body: Record<string, unknown>) => ({ ...body, timeframe: "h1" })],
    ["not a string", (body: Record<string, unknown>) => ({ ...body, timeframe: 60 })],
    ["null", (body: Record<string, unknown>) => ({ ...body, timeframe: null })],
  ])("the BFF refuses a monitoring view whose timeframe is %s", async (_label, mangle) => {
    for (const [path, body] of [["status", m15], ["status?timeframe=H1", h1]] as const) {
      fetchMock.mockResolvedValueOnce(reply(mangle(body)));
      expect((await GET(requestTo(path, "GET"), context("status"))).status).toBe(502);
    }
    fetchMock.mockResolvedValueOnce(reply(mangle(h1)));
    expect((await POST(requestTo("check?timeframe=H1", "POST"), context("check"))).status).toBe(502);
  });

  it("keeps M15-only execution views unchanged: no timeframe is required there", async () => {
    fetchMock.mockResolvedValueOnce(reply({ connection: { state: "DISCONNECTED" }, settings: {} }));
    expect((await GET(requestTo("exec", "GET"), context("exec"))).status).toBe(200);
  });

  it("never renders an M15 or unlabelled view as H1 in the page", async () => {
    const unlabelled = unlabel(h1);
    await openWith(reply(m15), reply(unlabelled));
    await openMonitoringTab();
    const [, second] = screen.getAllByRole("radio");
    expect(second).toHaveTextContent("NO STATUS");
    expect(second).toHaveTextContent(/will not trust/);
    fireEvent.click(second);
    expect(screen.queryByText("H1 manual session: STOPPED")).not.toBeInTheDocument();
    // An H1 action answered with M15's journal is dropped, not shown as H1.
    fetchMock.mockResolvedValueOnce(reply(m15));
    fireEvent.click(screen.getByRole("button", { name: "Refresh status" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/^H1: The local engine answered with data this page will not trust/);
    expect(screen.queryByText("H1 manual session: STOPPED")).not.toBeInTheDocument();
    expect(screen.queryByText("Last completed H1 candle verification")).not.toBeInTheDocument();
  });

  it("stays closed when the only view is unlabelled, as an old engine would send", async () => {
    const unlabelled = unlabel(m15);
    await openWith(reply(unlabelled), reply({ error: "local journal unavailable" }, 503));
    expect(await screen.findByRole("alert")).toHaveTextContent(/^M15: The local engine answered with data this page will not trust/);
    expect(screen.queryByRole("tab", { name: "Monitoring" })).not.toBeInTheDocument();
  });
});
