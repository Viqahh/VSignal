import { NextResponse } from "next/server";
import { dailyScannerResultSchema, scannerTimeframeSchema } from "../../../lib/contracts/scanner";
import {
  BffError,
  SCANNER_BFF_TIMEOUT_MS,
  callEngine,
  sanitizedEngineErrorBody,
} from "../../../lib/server/engineFetch";

export const dynamic = "force-dynamic";

/**
 * Same-origin BFF for `GET /api/v1/scanner`. The browser never calls the
 * engine scanner route directly. The client controls only `timeframe`;
 * there is no symbol/universe/markets/sort/confidence/min_score query
 * parameter -- an explicit allowlisted check, never generic query
 * forwarding, so a spoof parameter can never influence which markets are
 * scanned or how they are presented. This route never touches the A5
 * History session cookie -- the scanner works in a fresh browser with no
 * History cookie at all.
 */

function noStoreJson(body: unknown, status: number): NextResponse {
  return NextResponse.json(body, {
    status,
    headers: { "Cache-Control": "no-store" },
  });
}

export async function GET(request: Request): Promise<NextResponse> {
  const rawTimeframe = new URL(request.url).searchParams.get("timeframe");
  const parsedTimeframe = scannerTimeframeSchema.safeParse(rawTimeframe);

  // Reject an unsupported/missing timeframe before any upstream engine
  // fetch -- the engine also validates this again (defense in depth),
  // but this is the intended same-origin boundary check.
  if (!parsedTimeframe.success) {
    return noStoreJson(
      {
        detail: {
          code: "UNSUPPORTED_TIMEFRAME",
          message: "timeframe must be one of M1, M5, M15, M30, H1, H4, D1",
        },
      },
      400,
    );
  }

  try {
    const { httpStatus, json } = await callEngine(
      `/api/v1/scanner?timeframe=${parsedTimeframe.data}`,
      {
        method: "GET",
        timeoutMs: SCANNER_BFF_TIMEOUT_MS,
      },
    );

    if (httpStatus < 200 || httpStatus >= 300) {
      return noStoreJson({ detail: sanitizedEngineErrorBody(json) }, httpStatus);
    }

    const parsed = dailyScannerResultSchema.safeParse(json);
    if (!parsed.success) {
      return noStoreJson(
        { detail: { code: "ENGINE_UPSTREAM_ERROR", message: "engine returned an unexpected shape" } },
        502,
      );
    }
    return noStoreJson(parsed.data, 200);
  } catch (error) {
    if (error instanceof BffError) {
      return noStoreJson({ detail: { code: error.code, message: error.message } }, error.httpStatus);
    }
    return noStoreJson(
      { detail: { code: "ENGINE_UPSTREAM_ERROR", message: "an unexpected error occurred" } },
      502,
    );
  }
}
