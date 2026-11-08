/**
 * Classifies a news reason code into the four states a reader must be
 * able to tell apart.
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
 * - EVENT_UNCONFIRMED: an event was found, but the market reaction could
 *   not confirm a direction.
 * - EVENT_CONFIRMED: an event was found and its reaction was used.
 */

export type NewsCheckKind =
  | "NOT_CONFIGURED"
  | "FETCH_FAILED"
  | "NO_RELEVANT_EVENT"
  | "EVENT_UNCONFIRMED"
  | "EVENT_CONFIRMED";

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
export function classifyNewsCheck(
  newsStatus: string | null | undefined,
  reasonCode: string | null | undefined,
  hasEvent = false,
): NewsCheck {
  // The REASON outranks the status, because the status is coarse and the
  // reason is specific. A9C routing legitimately reports
  // `news_status: "UNAVAILABLE"` together with `NO_FRESH_RELEVANT_NEWS`
  // -- that pair means the provider WAS consulted and nothing relevant
  // was found, so NEWS was not selectable. Reading the status first would
  // report a completed check as a provider failure, which is exactly the
  // confusion this module exists to prevent.
  if (reasonCode === "NEWS_PROVIDER_NOT_CONFIGURED") {
    return {
      kind: "NOT_CONFIGURED",
      tone: "degraded",
      state: "Provider not configured",
    };
  }
  if (reasonCode != null && FETCH_FAILURE_CODES.has(reasonCode)) {
    return { kind: "FETCH_FAILED", tone: "degraded", state: "Check failed" };
  }
  if (reasonCode === "NO_FRESH_RELEVANT_NEWS") {
    return {
      kind: "NO_RELEVANT_EVENT",
      tone: "checked",
      state: "Checked — no relevant event",
    };
  }
  if (reasonCode != null && UNCONFIRMED_CODES.has(reasonCode)) {
    return {
      kind: "EVENT_UNCONFIRMED",
      tone: "checked",
      state: "Event found — reaction unconfirmed",
    };
  }
  if (reasonCode) {
    // An unmapped reason: say a check ran, claim nothing about its result.
    return { kind: "EVENT_UNCONFIRMED", tone: "checked", state: "Checked" };
  }
  // No reason at all. An UNAVAILABLE status does not say a check
  // succeeded, so no completed check is claimed.
  if (newsStatus === "UNAVAILABLE") {
    return { kind: "FETCH_FAILED", tone: "degraded", state: "Check failed" };
  }
  return hasEvent
    ? {
        kind: "EVENT_CONFIRMED",
        tone: "checked",
        state: "Event confirmed",
      }
    : { kind: "NO_RELEVANT_EVENT", tone: "checked", state: "Checked" };
}
