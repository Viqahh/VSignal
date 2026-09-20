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
import { isValidIdempotencyKey } from "../../../../../lib/server/idempotencyKey";
import { isCanonicalUuid } from "../../../../../lib/server/uuid";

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

  // D101 Finding B: reject a malformed History id before any upstream
  // engine fetch -- mirrors the engine's own 404 semantics exactly, so a
  // malformed id is indistinguishable from a well-formed-but-unknown one.
  if (!isCanonicalUuid(id)) {
    const rejected = noStoreJson(
      { detail: { code: "HISTORY_NOT_FOUND", message: "no such history entry" } },
      404,
    );
    if (isNew) attachHistorySessionCookie(rejected, sessionValue);
    return rejected;
  }

  // D100 (Finding 6): reject an obviously-malformed Idempotency-Key
  // before any upstream engine fetch.
  if (!isValidIdempotencyKey(idempotencyKey)) {
    const rejected = noStoreJson(
      { detail: { code: "INVALID_HISTORY_ARTIFACT", message: "Idempotency-Key must be a UUID" } },
      400,
    );
    if (isNew) attachHistorySessionCookie(rejected, sessionValue);
    return rejected;
  }

  let response: NextResponse;
  try {
    const body = await readBoundedJsonBody(request, MAX_HISTORY_NOTE_BODY_BYTES);

    const headers: Record<string, string> = {
      "content-type": "application/json",
      [HISTORY_SESSION_REQUEST_HEADER_NAME]: sessionValue,
      "Idempotency-Key": idempotencyKey,
    };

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
