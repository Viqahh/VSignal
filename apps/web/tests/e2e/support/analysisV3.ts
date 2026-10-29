import type { Page } from "@playwright/test";

/**
 * D210: the Analysis page (`/`) runs the canonical v3 workflow, so the
 * specs that drive it stub the v3 boundary rather than the legacy v1
 * one. Shared here because four specs drive that page -- Analysis,
 * History, keyboard and responsive -- and they must all stub the same
 * two endpoints the workflow actually calls.
 *
 * The legacy v1 `/api/analysis/{symbol}` boundary is untouched and still
 * has its own BFF and contract coverage; it simply has no page driving
 * it any more.
 */

export const V3_EXPLANATION_TOKEN =
  `es1.ANALYSIS_V3.9999999999.${"e".repeat(64)}.fake-e2e-mac`;

/** An explanation response whose AI section is explicitly unavailable. */
export function v3ExplanationResponse(
  analysis: unknown,
  aiExplanation: unknown = {
    status: "UNAVAILABLE",
    reason_code: "PROVIDER_UNAVAILABLE",
    provenance: null,
    sections: null,
    provider: null,
    model: null,
    latency_ms: null,
    token_usage: null,
  },
) {
  return { analysis, ai_explanation: aiExplanation };
}

/**
 * Stub the deterministic v3 analysis and its snapshot explanation.
 *
 * `captureToken` is forwarded as the History capture header when given,
 * exactly as the BFF does, so a spec can exercise the save path.
 * `explanation` overrides the explanation response body.
 */
export async function stubV3Analysis(
  page: Page,
  analysis: unknown,
  options: { captureToken?: string; explanation?: unknown } = {},
) {
  await page.route("**/api/v3/analysis/**", async (route) => {
    await route.fulfill({
      json: analysis as object,
      headers: {
        "X-VSignal-Explanation-Snapshot": V3_EXPLANATION_TOKEN,
        ...(options.captureToken
          ? { "X-VSignal-History-Capture": options.captureToken }
          : {}),
      },
    });
  });
  await page.route("**/api/snapshot-explanations/analysis-v3", async (route) => {
    await route.fulfill({
      json: (options.explanation ?? v3ExplanationResponse(analysis)) as object,
    });
  });
}
