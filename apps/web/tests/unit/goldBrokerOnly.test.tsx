import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { GET } from "../../app/api/local-gold/[action]/route";
import { GoldMonitor } from "../../app/gold/GoldMonitor";

const context = (action: string) => ({ params: Promise.resolve({ action }) });
const token = "o".repeat(32);

/** A broker-first view: decided from the terminal's own candles, no provider. */
const brokerOnly = {
  timeframe: "M15", running: false, consent: false, device_bound: false,
  verification: "BROKER_VERIFIED",
  reason: "Approved broker-only candle validation passed",
  broker_evidence_status: "BROKER_EVIDENCE_VALID",
  reference_status: "NOT_COMPARED",
  trade_eligible: false,
  broker: null, reference: null, decision: null,
  alert: "SUPPRESSED", delivery: "DISABLED",
  candle_history: { CAPTURE: 1, BOOTSTRAP: 64 },
};

/** Answers each action the page asks for, so no call falls through unshaped.
 *  The execution view is deliberately refused: this page is about monitoring,
 *  and the component already renders without one. */
function serve(status = 200, body: unknown = brokerOnly) {
  return (url: unknown) => Promise.resolve(
    String(url).includes("/exec")
      ? new Response(JSON.stringify({ error: "local engine unavailable" }), { status: 503 })
      : new Response(JSON.stringify(body), { status }),
  );
}

function request(action: string, key = token) {
  return new Request(`http://localhost/api/local-gold/${action}`, {
    method: "GET", headers: { "x-local-owner-token": key },
  });
}

describe("broker-only monitoring reaches the browser", () => {
  const fetchMock = vi.fn();
  beforeEach(() => {
    process.env.VSIGNAL_LOCAL_GOLD_ENABLED = "true";
    process.env.VSIGNAL_LOCAL_GOLD_OWNER_TOKEN = token;
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockReset();
  });
  afterEach(() => {
    cleanup();
    vi.useRealTimers();
    vi.unstubAllGlobals();
    delete process.env.VSIGNAL_LOCAL_GOLD_ENABLED;
    delete process.env.VSIGNAL_LOCAL_GOLD_OWNER_TOKEN;
  });

  it("forwards a BROKER_VERIFIED view instead of rejecting it as malformed", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify(brokerOnly), { status: 200 }),
    );
    const result = await GET(request("status"), context("status"));
    expect(result.status).toBe(200);
    const body = await result.json() as Record<string, unknown>;
    expect(body.verification).toBe("BROKER_VERIFIED");
    expect(body.reference_status).toBe("NOT_COMPARED");
    // Forwarding the verdict never promotes it.
    expect(body.trade_eligible).toBe(false);
    // The engine's bearer stays server-side; the response carries no token.
    expect(JSON.stringify(body)).not.toContain(token);
  });

  it("still rejects a verdict the engine could not have produced", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ ...brokerOnly, verification: "BROKER_TRUSTED" }),
        { status: 200 }),
    );
    expect((await GET(request("status"), context("status"))).status).toBe(502);
  });

  it("re-reads each timeframe on its own while the monitor is open", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    fetchMock.mockImplementation(serve());
    render(<GoldMonitor />);
    fireEvent.change(screen.getByLabelText("Local owner key"), { target: { value: token } });
    fireEvent.click(screen.getByRole("button", { name: "Open local monitor" }));
    await screen.findByRole("tab", { name: "Monitoring" });
    const opened = fetchMock.mock.calls.length;

    await vi.advanceTimersByTimeAsync(30_000);
    await waitFor(() => expect(fetchMock.mock.calls.length).toBeGreaterThan(opened));
    const refreshed = fetchMock.mock.calls
      .slice(opened)
      .map((call) => String(call[0]));
    // Read-only, one status read per timeframe, and nothing that could decide:
    // no check, no challenge, no cycle is issued by the page's own timer.
    expect(refreshed.some((url) => url === "/api/local-gold/status")).toBe(true);
    expect(refreshed.some((url) => url === "/api/local-gold/status?timeframe=H1")).toBe(true);
    expect(refreshed.some((url) => url.includes("check"))).toBe(false);
    expect(refreshed.some((url) => url.includes("cycle"))).toBe(false);
  });

  it("closes itself when the owner key stops being accepted", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    fetchMock.mockImplementation(serve());
    render(<GoldMonitor />);
    fireEvent.change(screen.getByLabelText("Local owner key"), { target: { value: token } });
    fireEvent.click(screen.getByRole("button", { name: "Open local monitor" }));
    await screen.findByRole("tab", { name: "Monitoring" });

    // The key is revoked between refreshes.
    fetchMock.mockImplementation(() =>
      Promise.resolve(new Response(JSON.stringify({ error: "authorization required" }),
        { status: 401 })));
    await vi.advanceTimersByTimeAsync(30_000);
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Open local monitor" })).toBeInTheDocument());
    expect(screen.queryByRole("tab", { name: "Monitoring" })).not.toBeInTheDocument();
  });
});
