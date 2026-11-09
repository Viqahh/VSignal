/**
 * Classifies what a news check actually established, from the
 * AUTHORITATIVE decision state -- never from the mere presence of an
 * event.
 *
 * Collapsing any two of these misrepresents what happened:
 * - NOT_CONFIGURED: the provider was never set up on the server. Nothing
 *   was attempted, and this is an operator fact, not a market fact.
 * - FETCH_FAILED: the provider exists but could not be used for this
 *   request (unavailable, rate-limited, unusable response). The check was
 *   attempted and did not complete.
 * - NO_RELEVANT_EVENT: the provider answered and nothing met the
 *   freshness/relevance rules. This is a COMPLETE check with a real,
 *   negative result -- not a failure.
 * - EVENT_UNCONFIRMED: an event was found, but the market reaction did
 *   not confirm a direction.
 * - EVENT_CONFIRMED: an event was found AND its measured reaction
 *   produced a direction.
 * - CHECK_UNRECORDED: a check ran, but this artifact does not record what
 *   it found. An AUTO result that routed to a technical strategy carries
 *   the routing status only, never the NEWS decision's quality reasons,
 *   so claiming "no relevant event" there would be more specific than the
 *   artifact supports.
 *
 * The distinction that matters most: `evaluate_news` attaches
 * `news_evidence` on three NO_TRADE paths --
 * NEWS_AWAITING_POST_PUBLICATION_CANDLE,
 * INSUFFICIENT_NEWS_REACTION_HISTORY and
 * NEWS_WITHOUT_MARKET_REACTION_CONFIRMATION. An event being present
 * therefore says nothing about confirmation, so the decision's own
 * direction and `quality_reasons` decide, not `news_evidence != null`.
 */

export type NewsCheckKind =
  | "NOT_CONFIGURED"
  | "FETCH_FAILED"
  | "NO_RELEVANT_EVENT"
  | "EVENT_UNCONFIRMED"
  | "EVENT_CONFIRMED"
  | "CHECK_UNRECORDED";

/** `degraded` means the check did not complete; `checked` means it did. */
export type NewsCheckTone = "checked" | "degraded";

export type NewsCheck = {
  kind: NewsCheckKind;
  tone: NewsCheckTone;
  /** Short state label for the one-line summary. */
  state: string;
};

/** The provider exists but this request could not use it. */
const FETCH_FAILURE_CODES = new Set([
  "NEWS_PROVIDER_RATE_LIMITED",
  "NEWS_PROVIDER_UNAVAILABLE",
  "NEWS_PROVIDER_INVALID_RESPONSE",
]);

/** An event was found; only its reaction confirmation is missing. */
const UNCONFIRMED_CODES = new Set([
  "NEWS_AWAITING_POST_PUBLICATION_CANDLE",
  "INSUFFICIENT_NEWS_REACTION_HISTORY",
  "NEWS_WITHOUT_MARKET_REACTION_CONFIRMATION",
]);

export function isProviderFailure(code: string | null | undefined): boolean {
  return (
    code === "NEWS_PROVIDER_NOT_CONFIGURED" ||
    (code != null && FETCH_FAILURE_CODES.has(code))
  );
}

/**
 * @param newsStatus the routing audit's own `news_status`, when present.
 * @param reasonCode the degradation / unavailable reason, when present.
 * @param hasEvent whether authoritative news evidence is attached.
 */
export type NewsCheckInput = {
  /** The routing audit's `news_status`, or the provider status. */
  routingStatus?: string | null;
  /** Routing degradation or strategy-unavailable reason. */
  degradationReason?: string | null;
  /** The NEWS decision's own direction, when there is a decision. */
  decisionDirection?: string | null;
  /** The NEWS decision's own `quality_reasons`. */
  qualityReasons?: readonly string[];
  /** Whether authoritative news evidence is attached. */
  hasEvent?: boolean;
  /** Whether that evidence carries a measured reaction. */
  hasMeasuredReaction?: boolean;
};

export function classifyNewsCheck({
  routingStatus,
  degradationReason,
  decisionDirection,
  qualityReasons = [],
  hasEvent = false,
  hasMeasuredReaction = false,
}: NewsCheckInput): NewsCheck {
  // 1. Provider health first: these are operator facts, and nothing about
  //    the market was established.
  if (degradationReason === "NEWS_PROVIDER_NOT_CONFIGURED") {
    return {
      kind: "NOT_CONFIGURED",
      tone: "degraded",
      state: "Provider not configured",
    };
  }
  if (degradationReason != null && FETCH_FAILURE_CODES.has(degradationReason)) {
    return { kind: "FETCH_FAILED", tone: "degraded", state: "Check failed" };
  }

  // 2. The decision's own reasons are authoritative about the result.
  const reasons = new Set(qualityReasons);
  if ([...UNCONFIRMED_CODES].some((code) => reasons.has(code))) {
    return {
      kind: "EVENT_UNCONFIRMED",
      tone: "checked",
      state: "Event found — reaction unconfirmed",
    };
  }
  if (reasons.has("NO_FRESH_RELEVANT_NEWS")) {
    return {
      kind: "NO_RELEVANT_EVENT",
      tone: "checked",
      state: "Checked — no relevant event",
    };
  }

  // 3. Confirmed ONLY when the engine turned a measured reaction into a
  //    direction. An event alone is three NO_TRADE paths away from that.
  if (
    hasEvent &&
    hasMeasuredReaction &&
    (decisionDirection === "BUY" || decisionDirection === "SELL")
  ) {
    return { kind: "EVENT_CONFIRMED", tone: "checked", state: "Event confirmed" };
  }
  if (hasEvent) {
    return {
      kind: "EVENT_UNCONFIRMED",
      tone: "checked",
      state: "Event found — reaction unconfirmed",
    };
  }

  // 4. No event and no reason we recognise. Say only what is known.
  if (routingStatus === "UNAVAILABLE") {
    return { kind: "FETCH_FAILED", tone: "degraded", state: "Check failed" };
  }
  return { kind: "CHECK_UNRECORDED", tone: "checked", state: "Checked" };
}
