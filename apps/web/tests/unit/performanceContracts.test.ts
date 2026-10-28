import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import {
  PERFORMANCE_TARGETS,
  coverageIsDefinedFor,
  forwardAnalyticsResponseSchema,
  historicalAnalyticsResponseSchema,
  isEvidenceClassId,
  ratePayloadSchema,
  resolveHistoricalDimension,
  resolveTarget,
} from "../../lib/contracts/performance";
import { performanceErrorCopy, suppressionCopy } from "../../lib/product/copy";

const fixtures = JSON.parse(
  readFileSync(join(__dirname, "..", "fixtures", "performance.json"), "utf-8"),
);

describe("A12C response contracts", () => {
  it("accepts the accepted historical and forward response shapes", () => {
    expect(
      historicalAnalyticsResponseSchema.safeParse(fixtures.historical).success,
    ).toBe(true);
    expect(
      forwardAnalyticsResponseSchema.safeParse(fixtures.forward).success,
    ).toBe(true);
  });

  it("rejects a rate carrying a value alongside suppressed:true", () => {
    // The engine's own `validate_rate` forbids this, and the whole point
    // of D198's correction is that a suppressed metric has no computed
    // percentage anywhere. A payload claiming otherwise is not rendered.
    const parsed = ratePayloadSchema.safeParse({
      value: "0.500000000000",
      numerator: 1,
      denominator: 2,
      sample_size: 2,
      suppressed: true,
      suppression_reason: "BELOW_MIN_RESOLVED",
      min_required: 30,
    });
    expect(parsed.success).toBe(false);
  });

  it("rejects a suppressed rate with no reason, and a null value not marked suppressed", () => {
    const noReason = ratePayloadSchema.safeParse({
      value: null,
      numerator: 0,
      denominator: 0,
      sample_size: 0,
      suppressed: true,
      suppression_reason: null,
      min_required: null,
    });
    const notMarked = ratePayloadSchema.safeParse({
      value: null,
      numerator: 0,
      denominator: 0,
      sample_size: 0,
      suppressed: false,
      suppression_reason: null,
      min_required: null,
    });
    expect(noReason.success).toBe(false);
    expect(notMarked.success).toBe(false);
  });

  it("rejects a sample size that disagrees with the denominator", () => {
    expect(
      ratePayloadSchema.safeParse({
        value: "0.500000000000",
        numerator: 1,
        denominator: 2,
        sample_size: 999,
        suppressed: false,
        suppression_reason: null,
        min_required: null,
      }).success,
    ).toBe(false);
  });

  it("rejects a forward payload whose evidence class is the historical one", () => {
    expect(
      forwardAnalyticsResponseSchema.safeParse({
        ...fixtures.forward,
        evidence_class: "HISTORICAL_SIMULATED",
      }).success,
    ).toBe(false);
  });
});

describe("A12C target population mapping", () => {
  it("keeps the stored crypto target levels and only labels them", () => {
    expect(
      PERFORMANCE_TARGETS.map((target) => [
        target.family,
        target.level,
        target.label,
      ]),
    ).toEqual([
      ["CRYPTO", "1", "Crypto TP1"],
      ["CRYPTO", "2", "Crypto TP2"],
      ["CRYPTO", "3", "Crypto TP3"],
      ["CROSS_ASSET", "PRIMARY", "Cross-Asset PRIMARY"],
    ]);
  });

  it("maps each target to its own sealed historical population", () => {
    expect(
      PERFORMANCE_TARGETS.map((target) => target.historicalPopulation),
    ).toEqual([
      "risk-v0.3/TP1",
      "risk-v0.3/TP2",
      "risk-v0.3/TP3",
      "CROSS_ASSET_PRIMARY_TARGET/PRIMARY",
    ]);
  });

  it("falls back to the first target and the default dimension for unknown input", () => {
    expect(resolveTarget("CRYPTO_TP9").id).toBe("CRYPTO_TP1");
    expect(resolveTarget(undefined).id).toBe("CRYPTO_TP1");
    expect(resolveHistoricalDimension("not_a_dimension")).toBe("asset_class");
    expect(resolveHistoricalDimension("timeframe")).toBe("timeframe");
  });

  it("offers no combined evidence class", () => {
    expect(isEvidenceClassId("historical")).toBe(true);
    expect(isEvidenceClassId("forward")).toBe(true);
    expect(isEvidenceClassId("both")).toBe(false);
    expect(isEvidenceClassId("combined")).toBe(false);
  });

  it("treats Signal Coverage as undefined on a direction slice", () => {
    expect(coverageIsDefinedFor("direction")).toBe(false);
    expect(coverageIsDefinedFor("asset_class")).toBe(true);
  });
});

describe("A12C failure copy", () => {
  it("distinguishes a withheld population from unreadable evidence", () => {
    expect(performanceErrorCopy("POPULATION_BELOW_DISCLOSURE_FLOOR")).toContain(
      "too few observations",
    );
    expect(performanceErrorCopy("ANALYTICS_NOT_ENABLED")).toContain(
      "not enabled",
    );
    expect(performanceErrorCopy("HISTORICAL_EVIDENCE_UNAVAILABLE")).toContain(
      "sealed historical report",
    );
  });

  it("falls back safely for an unknown code", () => {
    expect(performanceErrorCopy("SOME_FUTURE_CODE")).toBe(
      "Performance evidence could not be loaded.",
    );
    expect(performanceErrorCopy(undefined)).toBe(
      "Performance evidence could not be loaded.",
    );
  });

  it("never renders a suppression reason as a number", () => {
    for (const reason of [
      "ZERO_DENOMINATOR",
      "BELOW_MIN_RESOLVED",
      "BELOW_MIN_SETTLED",
      "BELOW_MIN_CANDIDATES",
      null,
    ]) {
      expect(suppressionCopy(reason)).not.toMatch(/\d/);
    }
  });
});

describe("A12C availability gate", () => {
  const original = process.env.VSIGNAL_PERFORMANCE_UI_ENABLED;

  beforeEach(() => {
    vi.resetModules();
  });

  afterEach(() => {
    if (original === undefined) delete process.env.VSIGNAL_PERFORMANCE_UI_ENABLED;
    else process.env.VSIGNAL_PERFORMANCE_UI_ENABLED = original;
  });

  async function enabled(value: string | undefined): Promise<boolean> {
    if (value === undefined) delete process.env.VSIGNAL_PERFORMANCE_UI_ENABLED;
    else process.env.VSIGNAL_PERFORMANCE_UI_ENABLED = value;
    const { isPerformanceUiEnabled } = await import(
      "../../lib/server/performanceGate"
    );
    return isPerformanceUiEnabled();
  }

  it("is off unless the value is exactly 'true'", async () => {
    // Fail closed: an operator who sets "1", "yes" or "TRUE" has not
    // enabled a publicly reachable analytics surface by accident.
    expect(await enabled(undefined)).toBe(false);
    expect(await enabled("")).toBe(false);
    expect(await enabled("false")).toBe(false);
    expect(await enabled("1")).toBe(false);
    expect(await enabled("yes")).toBe(false);
    expect(await enabled("TRUE")).toBe(false);
    expect(await enabled(" true")).toBe(false);
    expect(await enabled("true")).toBe(true);
  });

  it("is read at call time, so a build can never bake the decision in", async () => {
    const { isPerformanceUiEnabled } = await import(
      "../../lib/server/performanceGate"
    );
    process.env.VSIGNAL_PERFORMANCE_UI_ENABLED = "true";
    expect(isPerformanceUiEnabled()).toBe(true);
    delete process.env.VSIGNAL_PERFORMANCE_UI_ENABLED;
    expect(isPerformanceUiEnabled()).toBe(false);
  });
});
