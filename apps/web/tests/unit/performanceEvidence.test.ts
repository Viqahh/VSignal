import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import {
  loadForwardEvidence,
  loadHistoricalEvidence,
} from "../../lib/server/performanceEvidence";

const fixtures = JSON.parse(
  readFileSync(join(__dirname, "..", "fixtures", "performance.json"), "utf-8"),
);

const calls: string[] = [];

function respond(status: number, body: unknown) {
  return vi.fn(async (url: string) => {
    calls.push(url);
    return new Response(JSON.stringify(body), {
      status,
      headers: { "content-type": "application/json" },
    });
  });
}

beforeEach(() => {
  calls.length = 0;
  process.env.VSIGNAL_ENGINE_BASE_URL = "http://engine.test:8000";
});

afterEach(() => {
  vi.unstubAllGlobals();
  delete process.env.VSIGNAL_ENGINE_BASE_URL;
});

describe("A12C evidence reads", () => {
  it("returns the validated historical payload", async () => {
    vi.stubGlobal("fetch", respond(200, fixtures.historical));
    const result = await loadHistoricalEvidence({
      population: "risk-v0.3/TP1",
      dimension: "requested_strategy",
    });
    expect(result.ok).toBe(true);
    expect(calls[0]).toBe(
      "http://engine.test:8000/api/v1/performance/historical?population=risk-v0.3%2FTP1&dimension=requested_strategy",
    );
  });

  it("asks the forward endpoint for a target geometry and no narrowing filter", async () => {
    vi.stubGlobal("fetch", respond(200, fixtures.forward));
    const result = await loadForwardEvidence({ family: "CRYPTO", level: "1" });
    expect(result.ok).toBe(true);
    // Instrument/timeframe/strategy narrowing fails closed with 403 by
    // design, so the request never carries one -- a control that cannot
    // work is not offered, and the URL proves none is being sent.
    expect(calls[0]).toBe(
      "http://engine.test:8000/api/v1/performance/forward?family=CRYPTO&level=1",
    );
    for (const parameter of [
      "instrument",
      "timeframe",
      "asset_family",
      "surface",
      "trading_style",
      "requested_strategy_family",
      "selected_strategy_family",
    ]) {
      expect(calls[0]).not.toContain(parameter);
    }
  });

  it("surfaces the engine's own disclosure refusal as its own state", async () => {
    vi.stubGlobal(
      "fetch",
      respond(403, {
        detail: {
          code: "POPULATION_BELOW_DISCLOSURE_FLOOR",
          message: "performance evidence not available",
        },
      }),
    );
    const result = await loadForwardEvidence({ family: "CRYPTO", level: "1" });
    expect(result).toEqual({
      ok: false,
      code: "POPULATION_BELOW_DISCLOSURE_FLOOR",
    });
  });

  it("reads an unmounted analytics router as a configuration state, not a failure", async () => {
    vi.stubGlobal("fetch", respond(404, { detail: "Not Found" }));
    const result = await loadForwardEvidence({ family: "CRYPTO", level: "1" });
    expect(result).toEqual({ ok: false, code: "ANALYTICS_NOT_ENABLED" });
  });

  it("discards a payload that does not match the accepted contract", async () => {
    vi.stubGlobal(
      "fetch",
      respond(200, {
        ...fixtures.forward,
        metrics: {
          ...fixtures.forward.metrics,
          // A suppressed rate that smuggles a value back in.
          tp_vs_sl: {
            ...fixtures.forward.metrics.tp_vs_sl,
            value: "0.571428571429",
          },
        },
      }),
    );
    const result = await loadForwardEvidence({ family: "CRYPTO", level: "1" });
    expect(result).toEqual({ ok: false, code: "EVIDENCE_CONTRACT_MISMATCH" });
  });

  it("sanitizes an unexpected upstream error", async () => {
    vi.stubGlobal("fetch", respond(500, { oops: "stack trace" }));
    const result = await loadHistoricalEvidence({
      population: "risk-v0.3/TP1",
      dimension: "asset_class",
    });
    expect(result).toEqual({ ok: false, code: "ENGINE_UPSTREAM_ERROR" });
  });

  it("sanitizes a network failure without leaking the engine address", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new TypeError("fetch failed: http://engine.test:8000");
      }),
    );
    const result = await loadForwardEvidence({ family: "CRYPTO", level: "1" });
    expect(result).toEqual({ ok: false, code: "ENGINE_UPSTREAM_ERROR" });
    expect(JSON.stringify(result)).not.toContain("engine.test");
  });
});
