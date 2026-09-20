import { NextResponse, type NextRequest } from "next/server";
import { historyEntryDetailSchema, historyListResponseSchema } from "../../../lib/contracts/history";
import {
  BffError,
  HISTORY_BFF_TIMEOUT_MS,
  callEngine,
  sanitizedEngineErrorBody,
} from "../../../lib/server/engineFetch";
import { MAX_HISTORY_ARTIFACT_BYTES, readBoundedJsonBody } from "../../../lib/server/historyBody";
import {
  HISTORY_SESSION_REQUEST_HEADER_NAME,
  attachHistorySessionCookie,
  resolveHistorySession,
} from "../../../lib/server/historySession";
import { isValidIdempotencyKey } from "../../../lib/server/idempotencyKey";

export const dynamic = "force-dynamic";

/**
 * Same-origin BFF for `GET/POST /api/v1/history`. The browser never
 * calls the engine History routes directly and never sets/reads
 * `X-VSignal-History-Session` itself -- this route owns the anonymous
 * session cookie end to end (see `lib/server/historySession.ts`).
 */

const ALLOWED_LIST_QUERY_PARAMS = ["symbol", "timeframe", "artifact_type", "cursor", "limit"];

function noStoreJson(body: unknown, status: number): NextResponse {
  return NextResponse.json(body, {
    status,
    headers: { "Cache-Control": "no-store" },
  });
}

function bffErrorResponse(error: unknown): NextResponse {
  if (error instanceof BffError) {
    return noStoreJson({ detail: { code: error.code, message: error.message } }, error.httpStatus);
  }
  return noStoreJson(
    { detail: { code: "ENGINE_UPSTREAM_ERROR", message: "an unexpected error occurred" } },
    502,
  );
}

/**
 * Always attaches the session cookie when it was freshly generated for
 * this request, regardless of which branch produced the response --
 * generation happens "when a History operation first needs one" (D99
 * §11), including a first-time read that legitimately finds nothing.
 */
function withSessionCookie(response: NextResponse, sessionValue: string, isNew: boolean): NextResponse {
  if (isNew) attachHistorySessionCookie(response, sessionValue);
  return response;
}

export async function GET(request: NextRequest): Promise<NextResponse> {
  const { value: sessionValue, isNew } = resolveHistorySession(request);
  const incoming = new URL(request.url).searchParams;
  const forwarded = new URLSearchParams();
  for (const key of ALLOWED_LIST_QUERY_PARAMS) {
    const value = incoming.get(key);
    if (value !== null) forwarded.set(key, value);
  }
  const qs = forwarded.toString();

  let response: NextResponse;
  try {
    const { httpStatus, json } = await callEngine(`/api/v1/history${qs ? `?${qs}` : ""}`, {
      method: "GET",
      headers: { [HISTORY_SESSION_REQUEST_HEADER_NAME]: sessionValue },
      timeoutMs: HISTORY_BFF_TIMEOUT_MS,
    });

    if (httpStatus < 200 || httpStatus >= 300) {
      response = noStoreJson({ detail: sanitizedEngineErrorBody(json) }, httpStatus);
    } else {
      const parsed = historyListResponseSchema.safeParse(json);
      response = parsed.success
        ? noStoreJson(parsed.data, 200)
        : noStoreJson(
            { detail: { code: "ENGINE_UPSTREAM_ERROR", message: "engine returned an unexpected shape" } },
            502,
          );
    }
  } catch (error) {
    response = bffErrorResponse(error);
  }
  return withSessionCookie(response, sessionValue, isNew);
}

export async function POST(request: NextRequest): Promise<NextResponse> {
  const { value: sessionValue, isNew } = resolveHistorySession(request);
  const captureToken = request.headers.get("X-VSignal-History-Capture");
  const idempotencyKey = request.headers.get("Idempotency-Key");

  // D100 (Finding 6): reject an obviously-malformed Idempotency-Key
  // before any upstream engine fetch -- the engine still validates it
  // again (defense in depth), but this is the intended same-origin
  // boundary check and avoids wasting an upstream request.
  if (!isValidIdempotencyKey(idempotencyKey)) {
    return withSessionCookie(
      noStoreJson(
        { detail: { code: "INVALID_HISTORY_ARTIFACT", message: "Idempotency-Key must be a UUID" } },
        400,
      ),
      sessionValue,
      isNew,
    );
  }

  let response: NextResponse;
  try {
    const body = await readBoundedJsonBody(request, MAX_HISTORY_ARTIFACT_BYTES);

    const headers: Record<string, string> = {
      "content-type": "application/json",
      [HISTORY_SESSION_REQUEST_HEADER_NAME]: sessionValue,
      "Idempotency-Key": idempotencyKey,
    };
    if (captureToken !== null) headers["X-VSignal-History-Capture"] = captureToken;

    const { httpStatus, json } = await callEngine("/api/v1/history", {
      method: "POST",
      body: JSON.stringify(body),
      headers,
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
    response = bffErrorResponse(error);
  }
  return withSessionCookie(response, sessionValue, isNew);
}
