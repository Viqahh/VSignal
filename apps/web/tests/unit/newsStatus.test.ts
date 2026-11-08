import { describe, expect, it } from "vitest";
import { classifyNewsCheck } from "../../lib/product/newsStatus";

/**
 * The four states must stay distinguishable. Collapsing any two of them
 * misrepresents what the server actually did.
 */
describe("classifyNewsCheck", () => {
  it("separates a missing configuration from a failed fetch", () => {
    expect(classifyNewsCheck(null, "NEWS_PROVIDER_NOT_CONFIGURED")).toMatchObject(
      { kind: "NOT_CONFIGURED", tone: "degraded" },
    );
    expect(classifyNewsCheck(null, "NEWS_PROVIDER_UNAVAILABLE")).toMatchObject({
      kind: "FETCH_FAILED",
      tone: "degraded",
    });
    expect(classifyNewsCheck(null, "NEWS_PROVIDER_RATE_LIMITED")).toMatchObject({
      kind: "FETCH_FAILED",
    });
  });

  it("treats a completed check that found nothing as a result, not a failure", () => {
    const check = classifyNewsCheck(null, "NO_FRESH_RELEVANT_NEWS");
    expect(check.kind).toBe("NO_RELEVANT_EVENT");
    expect(check.tone).toBe("checked");
  });

  it("lets the specific reason outrank a coarse UNAVAILABLE status", () => {
    // A9C routing emits exactly this pair: the provider WAS consulted and
    // nothing relevant was found, so NEWS was not selectable for routing.
    // Reading the status first reports a completed check as a failure.
    const check = classifyNewsCheck("UNAVAILABLE", "NO_FRESH_RELEVANT_NEWS");
    expect(check.kind).toBe("NO_RELEVANT_EVENT");
    expect(check.tone).toBe("checked");
  });

  it("marks an event whose reaction could not be confirmed", () => {
    expect(
      classifyNewsCheck(null, "NEWS_AWAITING_POST_PUBLICATION_CANDLE").kind,
    ).toBe("EVENT_UNCONFIRMED");
  });

  it("claims no completed check when only an UNAVAILABLE status is known", () => {
    expect(classifyNewsCheck("UNAVAILABLE", null)).toMatchObject({
      kind: "FETCH_FAILED",
      tone: "degraded",
    });
  });

  it("reports a confirmed event only when evidence is attached", () => {
    expect(classifyNewsCheck("AVAILABLE", null, true).kind).toBe(
      "EVENT_CONFIRMED",
    );
    expect(classifyNewsCheck("AVAILABLE", null, false).kind).toBe(
      "NO_RELEVANT_EVENT",
    );
  });
});
