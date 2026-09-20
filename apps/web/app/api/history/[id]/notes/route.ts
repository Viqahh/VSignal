import { NextResponse, type NextRequest } from "next/server";
import { historyNoteRevisionSchema } from "../../../../../lib/contracts/history";
import {
  BffError,
  HISTORY_BFF_TIMEOUT_MS,
  callEngine,
  sanitizedEngineErrorBody,
} from "../../../../../lib/server/engineFetch";
import { MAX_HISTORY_NOTE_BODY_BYTES, readBoundedJsonBody } from "../../../../../lib/server/historyBody";
import {
  HISTORY_SESSION_REQUEST_HEADER_NAME,
  attachHistorySessionCookie,
  resolveHistorySession,
} from "../../../../../lib/server/historySession";

export const dynamic = "force-dynamic";

function noStoreJson(body: unknown, status: number): NextResponse {
  return NextResponse.json(body, {
    status,
    headers: { "Cache-Control": "no-store" },
  });
}

/**
 * Same-origin BFF for `POST /api/v1/history/{id}/notes`. Journal notes
 * are plain text, append-only revisions -- this route never renders or
 * interprets the note content, only forwards/validates it.
 */
export async function POST(
  request: NextRequest,
  { params }: { params: Promise<{ id: string }> },
): Promise<NextResponse> {
  const { id } = await params;
  const { value: sessionValue, isNew } = resolveHistorySession(request);
  const idempotencyKey = request.headers.get("Idempotency-Key");

  let response: NextResponse;
  try {
    const body = await readBoundedJsonBody(request, MAX_HISTORY_NOTE_BODY_BYTES);

    const headers: Record<string, string> = {
      "content-type": "application/json",
      [HISTORY_SESSION_REQUEST_HEADER_NAME]: sessionValue,
    };
    if (idempotencyKey !== null) headers["Idempotency-Key"] = idempotencyKey;

    const { httpStatus, json } = await callEngine(
      `/api/v1/history/${encodeURIComponent(id)}/notes`,
      {
        method: "POST",
        body: JSON.stringify(body),
        headers,
        timeoutMs: HISTORY_BFF_TIMEOUT_MS,
      },
    );

    if (httpStatus < 200 || httpStatus >= 300) {
      response = noStoreJson({ detail: sanitizedEngineErrorBody(json) }, httpStatus);
    } else {
      const parsed = historyNoteRevisionSchema.safeParse(json);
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
