import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { GET as analysisGET } from "../../app/api/analysis/[symbol]/route";
import { buildAnalysisFixture } from "../fixtures/analysis";

/**
 * D96 (Finding 3): `resolveEngineBaseUrl()` must fail closed when
 * `NODE_ENV === "production"` and `VSIGNAL_ENGINE_BASE_URL` is missing or
 * blank -- it must throw *before* any `fetch()` is issued, never silently
 * fall back to the `http://127.0.0.1:8018` local-dev convenience default.
 * Every test below saves and restores `process.env` so environment state
 * from one case can never leak into another.
 */

// NODE_ENV is stubbed via `vi.stubEnv` (TypeScript's ProcessEnv type marks
// it read-only, and `vi.unstubAllEnvs()` restores it faithfully); only
// VSIGNAL_ENGINE_BASE_URL is ever assigned directly, so only it needs
// manual save/restore.
let savedEngineBaseUrl: string | undefined;

beforeEach(() => {
  savedEngineBaseUrl = process.env.VSIGNAL_ENGINE_BASE_URL;
});

afterEach(() => {
  vi.unstubAllEnvs();
  if (savedEngineBaseUrl === undefined) {
    delete process.env.VSIGNAL_ENGINE_BASE_URL;
  } else {
    process.env.VSIGNAL_ENGINE_BASE_URL = savedEngineBaseUrl;
  }
  vi.unstubAllGlobals();
});

function request(): Request {
  return new Request("http://localhost/api/analysis/BTCUSDT?timeframe=H1");
}

describe("production engine-config fail-closed (D96)", () => {
  it("A. dev/test with a missing engine URL still uses the documented localhost default", async () => {
    vi.stubEnv("NODE_ENV", "test");
    delete process.env.VSIGNAL_ENGINE_BASE_URL;

    const fetchMock = vi.fn(async (url: string) => {
      expect(url).toContain("http://127.0.0.1:8018");
      return new Response(JSON.stringify(buildAnalysisFixture()), { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);

    const response = await analysisGET(request(), { params: Promise.resolve({ symbol: "BTCUSDT" }) });

    expect(response.status).toBe(200);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("B. production with a configured engine URL uses the configured URL", async () => {
    vi.stubEnv("NODE_ENV", "production");
    process.env.VSIGNAL_ENGINE_BASE_URL = "https://engine.internal.example";

    const fetchMock = vi.fn(async (url: string) => {
      expect(url.startsWith("https://engine.internal.example")).toBe(true);
      return new Response(JSON.stringify(buildAnalysisFixture()), { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);

    const response = await analysisGET(request(), { params: Promise.resolve({ symbol: "BTCUSDT" }) });

    expect(response.status).toBe(200);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("C. production with a missing engine URL performs zero fetch calls and returns a sanitized error", async () => {
    vi.stubEnv("NODE_ENV", "production");
    delete process.env.VSIGNAL_ENGINE_BASE_URL;

    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    const response = await analysisGET(request(), { params: Promise.resolve({ symbol: "BTCUSDT" }) });

    expect(fetchMock).not.toHaveBeenCalled();
    expect(response.status).toBe(503);
    const body = await response.json();
    expect(body.detail.code).toBe("ENGINE_UPSTREAM_ERROR");
    const text = JSON.stringify(body);
    expect(text).not.toContain("127.0.0.1");
    expect(text).not.toContain("VSIGNAL_ENGINE_BASE_URL");
    expect(text).not.toContain("8000");
  });

  it("D. production with a blank/whitespace-only engine URL fails closed identically", async () => {
    vi.stubEnv("NODE_ENV", "production");
    process.env.VSIGNAL_ENGINE_BASE_URL = "   ";

    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    const response = await analysisGET(request(), { params: Promise.resolve({ symbol: "BTCUSDT" }) });

    expect(fetchMock).not.toHaveBeenCalled();
    expect(response.status).toBe(503);
    const body = await response.json();
    expect(body.detail.code).toBe("ENGINE_UPSTREAM_ERROR");
    const text = JSON.stringify(body);
    expect(text).not.toContain("127.0.0.1");
    expect(text).not.toContain("8000");
  });
});
