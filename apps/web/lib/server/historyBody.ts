import { BffError } from "./engineFetch";

/**
 * Bounded streaming JSON body reading for the History BFF routes.
 *
 * Mirrors `boundedBody.ts`'s technique (never materialize an arbitrary
 * unbounded body before enforcing a limit) with History's own error
 * vocabulary. A direct engine caller bypassing this BFF is bounded
 * separately by the engine's own `MAX_HISTORY_ARTIFACT_BYTES`/
 * `MAX_HISTORY_NOTE_BODY_BYTES` (defense in depth, not relied upon here).
 */

/** Frozen (D99 §26): matches the engine's own `MAX_HISTORY_ARTIFACT_BYTES`. */
export const MAX_HISTORY_ARTIFACT_BYTES = 1 * 1024 * 1024;

/** Frozen (D99 §27): matches the engine's own `MAX_HISTORY_NOTE_BODY_BYTES`. */
export const MAX_HISTORY_NOTE_BODY_BYTES = 16 * 1024;

export async function readBoundedJsonBody(request: Request, maxBytes: number): Promise<unknown> {
  const contentLengthHeader = request.headers.get("content-length");
  if (contentLengthHeader !== null) {
    const contentLength = Number(contentLengthHeader);
    if (!Number.isFinite(contentLength) || contentLength < 0 || !Number.isInteger(contentLength)) {
      throw new BffError("INVALID_CONTENT_LENGTH", 400, "invalid Content-Length header");
    }
    if (contentLength > maxBytes) {
      throw new BffError(
        "HISTORY_ARTIFACT_TOO_LARGE",
        413,
        "request body exceeds the maximum allowed size",
      );
    }
    if (contentLength === 0) {
      throw new BffError("INVALID_HISTORY_ARTIFACT", 422, "request body is empty");
    }
  }

  const body = request.body;
  if (!body) {
    throw new BffError("INVALID_HISTORY_ARTIFACT", 422, "request body is empty");
  }

  const reader = body.getReader();
  const chunks: Uint8Array[] = [];
  let total = 0;

  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    if (!value || value.byteLength === 0) continue;
    total += value.byteLength;
    if (total > maxBytes) {
      await reader.cancel();
      throw new BffError(
        "HISTORY_ARTIFACT_TOO_LARGE",
        413,
        "request body exceeds the maximum allowed size",
      );
    }
    chunks.push(value);
  }

  if (total === 0) {
    throw new BffError("INVALID_HISTORY_ARTIFACT", 422, "request body is empty");
  }

  const merged = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    merged.set(chunk, offset);
    offset += chunk.byteLength;
  }

  let text: string;
  try {
    text = new TextDecoder("utf-8", { fatal: true }).decode(merged);
  } catch {
    throw new BffError("INVALID_HISTORY_ARTIFACT", 400, "request body is not valid UTF-8");
  }

  try {
    return JSON.parse(text);
  } catch {
    throw new BffError("INVALID_HISTORY_ARTIFACT", 400, "request body is not valid JSON");
  }
}
