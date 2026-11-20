import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { GoldMonitor } from "../../app/gold/GoldMonitor";

const token = "o".repeat(32);

/** One broker-only view, shaped for whichever timeframe was asked for. Each
 *  timeframe is its own journal and its own session, so the server answers
 *  per frame and the page must never read one frame's state onto the other. */
function view(timeframe: string, running: boolean) {
  return {
    timeframe, running, consent: false, device_bound: false,
    verification: "BROKER_VERIFIED",
    reason: "Approved broker-only candle validation passed",
    broker_evidence_status: "BROKER_EVIDENCE_VALID",
    reference_status: "NOT_COMPARED",
    trade_eligible: false,
    broker: null, reference: null, decision: null,
    alert: "SUPPRESSED", delivery: "DISABLED",
    candle_history: { CAPTURE: 1, BOOTSTRAP: 64 },
  };
}

describe("the /gold monitoring controls act on the selected timeframe", () => {
  const fetchMock = vi.fn();
  // The sessions the fake engine holds, one per timeframe, toggled by the
  // very start/stop calls under test.
  let running: Record<string, boolean>;

  beforeEach(() => {
    running = { M15: false, H1: false };
    fetchMock.mockReset();
    fetchMock.mockImplementation((url: unknown) => {
      const asked = String(url);
      if (asked.includes("/exec")) {
        return Promise.resolve(new Response(JSON.stringify({ error: "local engine unavailable" }),
          { status: 503 }));
      }
      const frame = asked.includes("timeframe=H1") ? "H1" : "M15";
      if (asked.includes("/start")) running[frame] = true;
      if (asked.includes("/stop")) running[frame] = false;
      return Promise.resolve(new Response(JSON.stringify(view(frame, running[frame])),
        { status: 200 }));
    });
    vi.stubGlobal("fetch", fetchMock);
  });
  afterEach(() => {
    cleanup();
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  async function monitor() {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    render(<GoldMonitor />);
    fireEvent.change(screen.getByLabelText("Local owner key"), { target: { value: token } });
    fireEvent.click(screen.getByRole("button", { name: "Open local monitor" }));
    fireEvent.click(await screen.findByRole("tab", { name: "Monitoring" }));
    fetchMock.mockClear();
  }

  const asked = () => fetchMock.mock.calls.map((call) => String(call[0]));

  it("starts and stops M15 on the bare routes", async () => {
    await monitor();
    fireEvent.click(await screen.findByRole("button", { name: "Start M15 monitoring" }));
    await waitFor(() => expect(asked()).toContain("/api/local-gold/start"));
    expect(asked().some((url) => url.includes("timeframe=H1"))).toBe(false);

    fireEvent.click(await screen.findByRole("button", { name: "Stop M15" }));
    await waitFor(() => expect(asked()).toContain("/api/local-gold/stop"));
    expect(running).toEqual({ M15: false, H1: false });
  });

  it("starts and stops H1 once H1 is the selected timeframe", async () => {
    await monitor();
    fireEvent.click(screen.getByRole("radio", { name: /XAU\/USD H1/ }));

    fireEvent.click(await screen.findByRole("button", { name: "Start H1 monitoring" }));
    await waitFor(() => expect(asked()).toContain("/api/local-gold/start?timeframe=H1"));
    // The other timeframe's session was never touched.
    expect(running.M15).toBe(false);
    await waitFor(() => expect(running.H1).toBe(true));

    fireEvent.click(await screen.findByRole("button", { name: "Stop H1" }));
    await waitFor(() => expect(asked()).toContain("/api/local-gold/stop?timeframe=H1"));
    expect(asked()).not.toContain("/api/local-gold/stop");
    expect(running.M15).toBe(false);
  });

  it("reports each timeframe's own session on its own card", async () => {
    await monitor();
    fireEvent.click(screen.getByRole("radio", { name: /XAU\/USD H1/ }));
    fireEvent.click(await screen.findByRole("button", { name: "Start H1 monitoring" }));

    const h1 = await screen.findByRole("radio", { name: /XAU\/USD H1/ });
    await waitFor(() => expect(h1.textContent).toContain("Manual session: ACTIVE"));
    expect(screen.getByRole("radio", { name: /XAU\/USD M15/ }).textContent)
      .toContain("Manual session: STOPPED");
  });
});
