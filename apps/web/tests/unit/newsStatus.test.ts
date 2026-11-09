import { describe, expect, it } from "vitest";
import { classifyNewsCheck } from "../../lib/product/newsStatus";

/**
 * Every case below is one state of the real `evaluate_news()`
 * (`services/engine/app/multi_strategy/news.py`), captured by running it
 * and recording what it returned. The point is that these states are
 * genuinely distinct and the UI must not collapse them.
 *
 * The decisive fact, which the earlier classifier got wrong: `evaluate_news`
 * attaches `news_evidence` on THREE separate NO_TRADE paths, so the
 * presence of an event says nothing about whether a direction was
 * confirmed. Only the decision does.
 */
describe("classifyNewsCheck mirrors the engine's own NEWS states", () => {
  it("A. a measured reaction that produced a direction is confirmed", () => {
    // routing AVAILABLE, direction SELL, quality_reasons [], reaction -0.00396518
    const check = classifyNewsCheck({
      routingStatus: "AVAILABLE",
      degradationReason: null,
      decisionDirection: "SELL",
      qualityReasons: [],
      hasEvent: true,
      hasMeasuredReaction: true,
    });
    expect(check.kind).toBe("EVENT_CONFIRMED");
    expect(check.tone).toBe("checked");
  });

  it("B. an event published after the analysed candle is NOT confirmed", () => {
    // quality_reasons ['NEWS_AWAITING_POST_PUBLICATION_CANDLE'], evidence
    // present with a null anchor.
    const check = classifyNewsCheck({
      routingStatus: "AVAILABLE",
      degradationReason: null,
      decisionDirection: "NO_TRADE",
      qualityReasons: ["NEWS_AWAITING_POST_PUBLICATION_CANDLE"],
      hasEvent: true,
      hasMeasuredReaction: false,
    });
    expect(check.kind).toBe("EVENT_UNCONFIRMED");
    expect(check.state).toMatch(/unconfirmed/i);
  });

  it("C. too little history to measure a reaction is NOT confirmed", () => {
    const check = classifyNewsCheck({
      routingStatus: "AVAILABLE",
      decisionDirection: "NO_TRADE",
      qualityReasons: ["INSUFFICIENT_NEWS_REACTION_HISTORY"],
      hasEvent: true,
      hasMeasuredReaction: false,
    });
    expect(check.kind).toBe("EVENT_UNCONFIRMED");
  });

  it("D. a MEASURED reaction that still failed confirmation is NOT confirmed", () => {
    /*
      The case that proves evidence presence cannot be the test. Here the
      engine really did measure a reaction (-0.00396518, anchor
      13:59:59.999) but the volume gate failed, so the decision is
      NO_TRADE with NEWS_WITHOUT_MARKET_REACTION_CONFIRMATION. Event
      present AND reaction present, yet nothing is confirmed.
    */
    const check = classifyNewsCheck({
      routingStatus: "AVAILABLE",
      decisionDirection: "NO_TRADE",
      qualityReasons: ["NEWS_WITHOUT_MARKET_REACTION_CONFIRMATION"],
      hasEvent: true,
      hasMeasuredReaction: true,
    });
    expect(check.kind).toBe("EVENT_UNCONFIRMED");
  });

  it("E. a completed check that found nothing is a result, not a failure", () => {
    // routing AVAILABLE + degradation None; the reason lives on the decision.
    const check = classifyNewsCheck({
      routingStatus: "AVAILABLE",
      degradationReason: null,
      decisionDirection: "NO_TRADE",
      qualityReasons: ["NO_FRESH_RELEVANT_NEWS"],
      hasEvent: false,
    });
    expect(check.kind).toBe("NO_RELEVANT_EVENT");
    expect(check.tone).toBe("checked");
  });

  it("F. an unconfigured provider is an operator fact, not a market one", () => {
    const check = classifyNewsCheck({
      routingStatus: "UNAVAILABLE",
      degradationReason: "NEWS_PROVIDER_NOT_CONFIGURED",
      decisionDirection: null,
      hasEvent: false,
    });
    expect(check.kind).toBe("NOT_CONFIGURED");
    expect(check.tone).toBe("degraded");
  });

  it("separates a failed fetch from an unconfigured provider", () => {
    expect(
      classifyNewsCheck({
        routingStatus: "UNAVAILABLE",
        degradationReason: "NEWS_PROVIDER_RATE_LIMITED",
      }).kind,
    ).toBe("FETCH_FAILED");
  });

  it("claims no completed check when only an UNAVAILABLE status is known", () => {
    const check = classifyNewsCheck({ routingStatus: "UNAVAILABLE" });
    expect(check.kind).toBe("FETCH_FAILED");
    expect(check.tone).toBe("degraded");
  });

  it("never reports confirmed from an event alone", () => {
    const check = classifyNewsCheck({
      routingStatus: "AVAILABLE",
      decisionDirection: "NO_TRADE",
      qualityReasons: [],
      hasEvent: true,
      hasMeasuredReaction: true,
    });
    expect(check.kind).not.toBe("EVENT_CONFIRMED");
  });
});
