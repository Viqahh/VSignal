import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { POST } from "../../app/api/cross-assets/analysis/route";
import {
  buildCrossAssetAnalysisFixture,
  buildCtraderAnalysisFixture,
} from "../fixtures/crossAssetAnalysis";

function upstream(body: unknown, status = 200, capture?: string): Response {
  const headers = new Headers({ "content-type": "application/json" });
  if (capture) headers.set("X-VSignal-History-Capture", capture);
  return new Response(JSON.stringify(body), { status, headers });
}

function request(body: unknown): Request {
  return new Request("http://localhost/api/cross-assets/analysis", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
}

const VALID_REQUEST = {
  instrument: "EURUSD",
  timeframe: "M15",
  style: "DAY_TRADE",
  strategy: "AUTO",
};

describe("POST /api/cross-assets/analysis", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => vi.unstubAllGlobals());

  it("forwards exactly the canonical request fields", async () => {
    fetchMock.mockResolvedValueOnce(upstream(buildCrossAssetAnalysisFixture()));
    const response = await POST(request(VALID_REQUEST));
    expect(response.status).toBe(200);
    const options = fetchMock.mock.calls[0][1] as RequestInit;
    expect(JSON.parse(String(options.body))).toEqual(VALID_REQUEST);
  });

  it("rejects arbitrary provider ticker input before upstream", async () => {
    const response = await POST(
      request({ ...VALID_REQUEST, provider_ticker: "EUR/USD" }),
    );
    expect(response.status).toBe(400);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("refuses an oversized body before parsing or upstream", async () => {
    const response = await POST(request({ ...VALID_REQUEST, padding: "x".repeat(20_000) }));
    expect(response.status).toBe(413);
    expect(fetchMock).not.toHaveBeenCalled();
    const malformed = await POST(new Request("http://localhost/api/cross-assets/analysis",
      { method: "POST", body: "{" }));
    expect(malformed.status).toBe(400);
  });

  it("accepts a cTrader engine response instead of turning it into 502", async () => {
    // The regression: the analysis schema kept its own provider union, so a
    // genuine 200 carrying provider="CTRADER" failed validation here and the
    // BFF reported an upstream error for a healthy engine.
    fetchMock.mockResolvedValueOnce(upstream(buildCtraderAnalysisFixture()));
    const response = await POST(
      request({ ...VALID_REQUEST, instrument: "US100" }),
    );
    expect(response.status).toBe(200);
    const body = await response.json();
    expect(body.provider).toBe("CTRADER");
    expect(body.capability_provenance.provider).toBe("CTRADER");
  });

  it("rejects a malformed engine response instead of rendering it", async () => {
    fetchMock.mockResolvedValueOnce(
      upstream({ ...buildCrossAssetAnalysisFixture(), signal_strength: 101 }),
    );
    const response = await POST(request(VALID_REQUEST));
    expect(response.status).toBe(502);
    expect((await response.json()).detail.code).toBe("ENGINE_UPSTREAM_ERROR");
  });

  it("rejects a noncanonical analysis instrument", async () => {
    fetchMock.mockResolvedValueOnce(
      upstream({ ...buildCrossAssetAnalysisFixture(), instrument: "FAKEUSD" }),
    );
    expect((await POST(request(VALID_REQUEST))).status).toBe(502);
  });

  it.each([
    ["EURUSD", "METAL"],
    ["XAUUSD", "FOREX"],
    ["WTIUSD", "INDEX"],
    ["SPX", "ENERGY"],
  ] as const)("rejects canonical identity mismatch %s + %s", async (instrument, assetClass) => {
    const provider = instrument === "WTIUSD" ? "ALPHA_VANTAGE" : instrument === "SPX" ? "FMP" : "TWELVE_DATA";
    const timeframe = instrument === "WTIUSD" ? null : instrument === "SPX" ? "D1" : "M15";
    const dataShape = instrument === "WTIUSD" ? "DAILY_REFERENCE" : "OHLC";
    const dataKind = instrument === "WTIUSD" ? "DAILY_REFERENCE" : instrument === "SPX" ? "D1_CANDLES" : "INTRADAY_CANDLES";
    fetchMock.mockResolvedValueOnce(
      upstream({
        ...buildCrossAssetAnalysisFixture(),
        instrument,
        asset_class: assetClass,
        provider,
        timeframe,
        data_shape: dataShape,
        latest_observation: instrument === "WTIUSD" ? "2026-09-23" : buildCrossAssetAnalysisFixture().latest_observation,
        capability_provenance: {
          provider,
          instrument,
          data_kind: dataKind,
          timeframe,
          scope: "CONTROLLED_PREFLIGHT",
          verified_in: "D163",
        },
      }),
    );
    expect((await POST(request(VALID_REQUEST))).status).toBe(502);
  });

  it("rejects capability evidence for a different instrument", async () => {
    fetchMock.mockResolvedValueOnce(
      upstream(
        buildCrossAssetAnalysisFixture({
          capability_provenance: {
            provider: "TWELVE_DATA",
            instrument: "GBPUSD",
            data_kind: "INTRADAY_CANDLES",
            timeframe: "M15",
            scope: "CONTROLLED_PREFLIGHT",
            verified_in: "D163A1",
          },
        }),
      ),
    );
    expect((await POST(request(VALID_REQUEST))).status).toBe(502);
  });

  it("rejects invalid directional level ordering", async () => {
    fetchMock.mockResolvedValueOnce(
      upstream(buildCrossAssetAnalysisFixture({ stop_loss: "1.13" })),
    );
    expect((await POST(request(VALID_REQUEST))).status).toBe(502);
  });

  it("rejects candle semantics on a reference-series result", async () => {
    fetchMock.mockResolvedValueOnce(
      upstream(
        buildCrossAssetAnalysisFixture({
          instrument: "WTIUSD",
          asset_class: "ENERGY",
          timeframe: null,
          data_shape: "DAILY_REFERENCE",
          strategy_used: "BREAKOUT",
          provider: "ALPHA_VANTAGE",
        }),
      ),
    );
    expect((await POST(request(VALID_REQUEST))).status).toBe(502);
  });

  it("forwards only the validated capture header", async () => {
    const capture = `v1.CROSS_ASSET_ANALYSIS.${"a".repeat(64)}.${"b".repeat(43)}`;
    fetchMock.mockResolvedValueOnce(
      upstream(buildCrossAssetAnalysisFixture(), 200, capture),
    );
    const response = await POST(request(VALID_REQUEST));
    expect(response.headers.get("X-VSignal-History-Capture")).toBe(capture);
  });
});
