import { describe, expect, it } from "vitest";
import { crossAssetAnalysisSchema } from "../../lib/contracts/crossAssetAnalysis";
import { CAPABILITY_PROVIDERS } from "../../lib/contracts/crossAssets";
import {
  buildCrossAssetAnalysisFixture,
  buildCtraderAnalysisFixture,
} from "../fixtures/crossAssetAnalysis";

/**
 * The analysis contract used to carry its own copy of the provider union.
 * When cTrader joined `CAPABILITY_PROVIDERS`, that copy was left behind, so
 * a healthy engine 200 was rejected here and the BFF reported 502.
 */
describe("cross-asset analysis provider contract", () => {
  it("accepts a cTrader analysis", () => {
    const parsed = crossAssetAnalysisSchema.safeParse(
      buildCtraderAnalysisFixture(),
    );
    expect(parsed.success).toBe(true);
    if (parsed.success) {
      expect(parsed.data.provider).toBe("CTRADER");
      expect(parsed.data.capability_provenance.provider).toBe("CTRADER");
    }
  });

  it("requires the provenance provider to match the analysis provider", () => {
    // Identity consistency must still bite for cTrader, not just for the
    // providers that happened to be listed before.
    const parsed = crossAssetAnalysisSchema.safeParse(
      buildCtraderAnalysisFixture({
        capability_provenance: {
          provider: "TWELVE_DATA",
          instrument: "US100",
          data_kind: "INTRADAY_CANDLES",
          timeframe: "M15",
          scope: "CONTROLLED_PREFLIGHT",
          verified_in: "CTRADER_LIVE_RECOVERY",
        },
      }),
    );
    expect(parsed.success).toBe(false);
  });

  it("still accepts every previously supported provider", () => {
    for (const provider of ["TWELVE_DATA", "ALPHA_VANTAGE", "FMP", "MASSIVE"] as const) {
      const parsed = crossAssetAnalysisSchema.safeParse(
        buildCrossAssetAnalysisFixture({
          provider,
          capability_provenance: {
            provider,
            instrument: "EURUSD",
            data_kind: "INTRADAY_CANDLES",
            timeframe: "M15",
            scope: "CONTROLLED_PREFLIGHT",
            verified_in: "D163A1",
          },
        }),
      );
      expect(parsed.success, provider).toBe(true);
    }
  });

  it("still rejects an unknown provider", () => {
    const parsed = crossAssetAnalysisSchema.safeParse(
      buildCrossAssetAnalysisFixture({
        provider: "SOMETHING_NEW" as never,
      }),
    );
    expect(parsed.success).toBe(false);
  });

  it("covers the whole shared registry, so the next provider cannot drift", () => {
    // The actual fix: one registry, read in both places. A provider added to
    // CAPABILITY_PROVIDERS is accepted here without a second edit.
    for (const provider of CAPABILITY_PROVIDERS) {
      const parsed = crossAssetAnalysisSchema.safeParse(
        buildCrossAssetAnalysisFixture({
          provider,
          capability_provenance: {
            provider,
            instrument: "EURUSD",
            data_kind: "INTRADAY_CANDLES",
            timeframe: "M15",
            scope: provider === "MT5_BROKER" ? "AUTHORIZED_BROKER_CAPTURE" :
              provider === "MT5_REFERENCE" ? "RUNTIME_OBSERVATION" : "CONTROLLED_PREFLIGHT",
            verified_in: "D163A1",
          },
        }),
      );
      expect(parsed.success, provider).toBe(true);
    }
  });
});
