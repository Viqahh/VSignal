/**
 * Classifies a news reason code into the two things a reader must never
 * confuse: the provider was consulted and found nothing relevant, versus
 * the provider could not be consulted at all.
 *
 * The distinction is the whole point. "No relevant news" is a real,
 * complete result. "Provider unavailable" means the check did not happen,
 * and presenting it as "no news" would claim a check that never ran.
 */

export type NewsCheckTone = "checked" | "degraded";

export type NewsCheck = {
  tone: NewsCheckTone;
  /** Short state, for the one-line summary. */
  state: string;
};

/** Reason codes that mean the provider itself could not be used. */
const PROVIDER_FAILURE_CODES = new Set([
  "NEWS_PROVIDER_NOT_CONFIGURED",
  "NEWS_PROVIDER_RATE_LIMITED",
  "NEWS_PROVIDER_UNAVAILABLE",
  "NEWS_PROVIDER_INVALID_RESPONSE",
]);

export function isProviderFailure(code: string | null | undefined): boolean {
  return code != null && PROVIDER_FAILURE_CODES.has(code);
}

/**
 * @param newsStatus the routing audit's own `news_status`, when present.
 * @param reasonCode the degradation / unavailable reason, when present.
 */
export function classifyNewsCheck(
  newsStatus: string | null | undefined,
  reasonCode: string | null | undefined,
): NewsCheck {
  // The REASON outranks the status, because the status is coarse and the
  // reason is specific. A9C routing legitimately reports
  // `news_status: "UNAVAILABLE"` together with
  // `NO_FRESH_RELEVANT_NEWS` -- that pair means the provider WAS
  // consulted and nothing relevant was found, so NEWS was not selectable.
  // Reading the status first would report a completed check as a provider
  // failure, which is exactly the confusion this module exists to prevent.
  if (isProviderFailure(reasonCode)) {
    return { tone: "degraded", state: "Not checked" };
  }
  if (reasonCode === "NO_FRESH_RELEVANT_NEWS") {
    return { tone: "checked", state: "Checked — nothing relevant" };
  }
  if (reasonCode) {
    // Checked, news existed, but the reaction could not be confirmed.
    return { tone: "checked", state: "Checked — not confirmed" };
  }
  // No reason at all: an UNAVAILABLE status is then the only signal, and
  // it does not say a check succeeded, so no check is claimed.
  if (newsStatus === "UNAVAILABLE") {
    return { tone: "degraded", state: "Not checked" };
  }
  return { tone: "checked", state: "Checked" };
}
