import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { GET } from "../../app/api/cross-assets/route";

function jsonResponse(body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "content-type": "application/json" },
  });
}

function catalog(evidenceInstrument: string) {
  return {
    count: 1,
    supported_timeframes: ["M1", "M5", "M15", "M30", "H1", "H4", "D1"],
    instruments: [
      {
        instrument: "WTIUSD",
        display_name: "WTI Crude Oil",
        asset_class: "ENERGY",
        quote_currency: "USD",
        denominated_in: "USD",
        supported_timeframes: ["M1", "M5", "M15", "M30", "H1", "H4", "D1"],
        volume_semantics: "UNKNOWN",
        data_status: "PROVIDER_NOT_AVAILABLE",
        provider: null,
        provider_note: null,
        verified_capabilities: [
          {
            provider: "ALPHA_VANTAGE",
            instrument: evidenceInstrument,
            data_kind: "DAILY_REFERENCE",
            timeframe: null,
            scope: "CONTROLLED_PREFLIGHT",
            verified_in: "D162",
          },
        ],
        market_available: true,
      },
    ],
  };
}

describe("GET /api/cross-assets", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("accepts evidence belonging to its parent catalog entry", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(catalog("WTIUSD")));

    const response = await GET();

    expect(response.status).toBe(200);
    expect((await response.json()).instruments[0].instrument).toBe("WTIUSD");
  });

  it("accepts authorized broker capture without inventing vendor capability", async () => {
    const source = catalog("WTIUSD");
    const body = { ...source, instruments: [{ ...source.instruments[0],
      instrument: "XAUUSD", asset_class: "METAL", verified_capabilities: [{
        provider: "MT5_BROKER", instrument: "XAUUSD", data_kind: "INTRADAY_CANDLES",
        timeframe: "M15", scope: "AUTHORIZED_BROKER_CAPTURE", verified_in: "AM1E",
      }],
    }] };
    fetchMock.mockResolvedValueOnce(jsonResponse(body));
    const response = await GET();
    expect(response.status).toBe(200);
    expect((await response.json()).instruments[0].verified_capabilities[0].scope)
      .toBe("AUTHORIZED_BROKER_CAPTURE");
  });

  it("rejects a parent/evidence mismatch before forwarding the catalog", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(catalog("BRENTUSD")));

    const response = await GET();
    const body = await response.json();

    expect(response.status).toBe(502);
    expect(body).toEqual({
      detail: {
        code: "ENGINE_UPSTREAM_ERROR",
        message: "engine returned an unexpected shape",
      },
    });
    expect(JSON.stringify(body)).not.toContain("BRENTUSD");
    expect(JSON.stringify(body)).not.toContain("WTI Crude Oil");
  });
});
