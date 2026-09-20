import { NextResponse, type NextRequest } from "next/server";
import { historyEntryDetailSchema } from "../../../../lib/contracts/history";
import {
  BffError,
  HISTORY_BFF_TIMEOUT_MS,
  callEngine,
  sanitizedEngineErrorBody,
} from "../../../../lib/server/engineFetch";
import {
  HISTORY_SESSION_REQUEST_HEADER_NAME,
  attachHistorySessionCookie,
  resolveHistorySession,
} from "../../../../lib/server/historySession";

export const dynamic = "force-dynamic";

function noStoreJson(body: unknown, status: number): NextResponse {
  return NextResponse.json(body, {
    status,
    headers: { "Cache-Control": "no-store" },
  });
}

/**
 * Same-origin BFF for `GET /api/v1/history/{id}`. Returns the persisted
 * historical artifact exactly as stored -- this route never calls
 * `/api/analysis`, `/api/explanations`, `/api/chart-review`, Binance, or
 * Gemini.
 */
export async function GET(
  request: NextRequest,
  { params }: { params: Promise<{ id: string }> },
): Promise<NextResponse> {
  const { id } = await params;
  const { value: sessionValue, isNew } = resolveHistorySession(request);

  let response: NextResponse;
  try {
    const { httpStatus, json } = await callEngine(`/api/v1/history/${encodeURIComponent(id)}`, {
      method: "GET",
      headers: { [HISTORY_SESSION_REQUEST_HEADER_NAME]: sessionValue },
      timeoutMs: HISTORY_BFF_TIMEOUT_MS,
    });

    if (httpStatus < 200 || httpStatus >= 300) {
      response = noStoreJson({ detail: sanitizedEngineErrorBody(json) }, httpStatus);
    } else {
      const parsed = historyEntryDetailSchema.safeParse(json);
      response = parsed.success
        ? noStoreJson(parsed.data, 200)
        : noStoreJson(
            { detail: { code: "ENGINE_UPSTREAM_ERROR", message: "engine returned an unexpected shape" } },
            502,
          );
    }
  } catch (error) {
    response =
      error instanceof BffError
        ? noStoreJson({ detail: { code: error.code, message: error.message } }, error.httpStatus)
        : noStoreJson(
            { detail: { code: "ENGINE_UPSTREAM_ERROR", message: "an unexpected error occurred" } },
            502,
          );
  }
  if (isNew) attachHistorySessionCookie(response, sessionValue);
  return response;
}
