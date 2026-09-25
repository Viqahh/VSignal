import { describe, expect, it } from "vitest";
import { buildChartReviewUnavailableFixture } from "../fixtures/chartReview";
import { chartStatusCopy, EXPLANATION_REASON_COPY } from "../../lib/product/copy";

describe("sanitized Gemini failure copy", () => {
  it("distinguishes rate limit, transient/timeout, auth, and generic explanation states", () => {
    expect(EXPLANATION_REASON_COPY.RATE_LIMITED.title).toContain("usage limit");
    expect(EXPLANATION_REASON_COPY.TRANSIENT.title).toContain("temporarily unavailable");
    expect(EXPLANATION_REASON_COPY.TIMEOUT.title).toContain("too long");
    expect(EXPLANATION_REASON_COPY.AUTH_CONFIG.title).toContain("provider configuration");
    expect(EXPLANATION_REASON_COPY.PROVIDER_ERROR.title).toContain("currently unavailable");
  });

  it("uses only sanitized Chart Review failure codes", () => {
    const base = {
      ...buildChartReviewUnavailableFixture(),
      status: "PROVIDER_ERROR" as const,
      failure_detail: "chart vision provider error" as const,
    };
    expect(chartStatusCopy({ ...base, failure_code: "RATE_LIMITED" })).toContain(
      "usage limit",
    );
    expect(chartStatusCopy({ ...base, failure_code: "TIMEOUT" })).toContain(
      "temporarily unavailable",
    );
    expect(chartStatusCopy({ ...base, failure_code: "TRANSIENT" })).toContain(
      "temporarily unavailable",
    );
    expect(chartStatusCopy({ ...base, failure_code: "AUTH_CONFIG" })).toContain(
      "provider configuration",
    );
    expect(chartStatusCopy({ ...base, failure_code: "PROVIDER_ERROR" })).toContain(
      "currently unavailable",
    );
  });
});
