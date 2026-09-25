import { describe, expect, it } from "vitest";
import { buildChartReviewUnavailableFixture } from "../fixtures/chartReview";
import { chartStatusCopy, EXPLANATION_REASON_COPY } from "../../lib/product/copy";

describe("sanitized Gemini failure copy", () => {
  it("distinguishes rate limit, transient/timeout, auth, and generic explanation states", () => {
    expect(EXPLANATION_REASON_COPY.RATE_LIMITED.title).toContain("batas penggunaan");
    expect(EXPLANATION_REASON_COPY.TRANSIENT.title).toContain("sementara tidak tersedia");
    expect(EXPLANATION_REASON_COPY.TIMEOUT.title).toContain("terlalu lama");
    expect(EXPLANATION_REASON_COPY.AUTH_CONFIG.title).toContain("konfigurasi provider");
    expect(EXPLANATION_REASON_COPY.PROVIDER_ERROR.title).toContain("mengalami gangguan");
  });

  it("uses only sanitized Chart Review failure codes", () => {
    const base = {
      ...buildChartReviewUnavailableFixture(),
      status: "PROVIDER_ERROR" as const,
      failure_detail: "chart vision provider error" as const,
    };
    expect(chartStatusCopy({ ...base, failure_code: "RATE_LIMITED" })).toContain(
      "batas penggunaan",
    );
    expect(chartStatusCopy({ ...base, failure_code: "TIMEOUT" })).toContain(
      "sementara tidak tersedia",
    );
    expect(chartStatusCopy({ ...base, failure_code: "TRANSIENT" })).toContain(
      "sementara tidak tersedia",
    );
    expect(chartStatusCopy({ ...base, failure_code: "AUTH_CONFIG" })).toContain(
      "konfigurasi provider",
    );
    expect(chartStatusCopy({ ...base, failure_code: "PROVIDER_ERROR" })).toContain(
      "mengalami gangguan",
    );
  });
});
